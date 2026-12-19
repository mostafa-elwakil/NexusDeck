"""Cross-platform system audio control for NexusDeck.

Windows uses Core Audio through pycaw/comtypes (volume, mute, active output
devices and default output switching). Linux uses the first working CLI
backend among pactl (PulseAudio/PipeWire), wpctl (PipeWire/wireplumber) and
amixer (ALSA fallback for volume/mute). All operations return plain dicts and
raise AudioControlError subclasses with user-facing messages.
"""
import json
import platform
import re
import shutil
import subprocess
import threading

_LOCK = threading.RLock()
_LINUX_BACKEND_ORDER = ('pactl', 'wpctl', 'amixer')


class AudioControlError(Exception):
    """Base error for audio operations."""


class AudioValidationError(AudioControlError):
    """Invalid caller input (level, device id, operation)."""


class AudioUnavailableError(AudioControlError):
    """No supported audio backend / device on this machine."""


def _coerce_level(value):
    if isinstance(value, bool):
        raise AudioValidationError('Volume level must be a number between 0 and 100')
    try:
        number = float(str(value).strip().rstrip('%'))
    except (TypeError, ValueError):
        raise AudioValidationError('Volume level must be a number between 0 and 100')
    if number != number or number < 0 or number > 100:  # NaN or out of range
        raise AudioValidationError('Volume level must be between 0 and 100')
    return int(round(number))


def _coerce_steps(value, default=10):
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        raise AudioValidationError('Volume step must be between 1 and 50')
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        raise AudioValidationError('Volume step must be between 1 and 50')
    if number < 1 or number > 50:
        raise AudioValidationError('Volume step must be between 1 and 50')
    return number


def _run_command(args, timeout=6):
    """Run a CLI tool and return stdout; raises AudioUnavailableError."""
    try:
        process = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError:
        raise AudioUnavailableError(f'{args[0]} is not installed')
    except subprocess.TimeoutExpired:
        raise AudioUnavailableError(f'{args[0]} timed out')
    except Exception as error:
        raise AudioUnavailableError(str(error))
    if process.returncode != 0:
        message = (process.stderr or process.stdout or '').strip()
        raise AudioUnavailableError(message or f'{args[0]} failed')
    return process.stdout or ''


# ---------------------------------------------------------------------------
# Windows (pycaw / Core Audio)
# ---------------------------------------------------------------------------

def _windows_imports():
    try:
        import comtypes
        try:
            comtypes.CoInitialize()
        except Exception:
            pass
        from pycaw.pycaw import AudioUtilities, AudioDeviceState
        from pycaw.constants import ERole
    except Exception as error:  # pragma: no cover - exercised on Windows only
        raise AudioUnavailableError(
            'Windows audio control needs pycaw and comtypes installed '
            f'({error})'
        )
    return AudioUtilities, AudioDeviceState, ERole


def _windows_status():
    AudioUtilities, AudioDeviceState, _ = _windows_imports()
    speaker = AudioUtilities.GetSpeakers()
    if speaker is None:
        raise AudioUnavailableError('No active audio output device found')
    default_id = str(speaker.id or '')
    devices = []
    seen = set()
    for device in AudioUtilities.GetAllDevices():
        try:
            if device.state != AudioDeviceState.Active:
                continue
            device_id = str(device.id or '')
            # Render endpoints are {0.0.0.<guid>}; capture endpoints are 0.0.1.
            if not device_id.startswith('{0.0.0.'):
                continue
            if device_id in seen:
                continue
            seen.add(device_id)
            devices.append({
                'id': device_id,
                'name': str(device.FriendlyName or 'Audio output'),
                'is_default': device_id == default_id,
            })
        except Exception:
            continue
    if default_id and default_id not in seen:
        devices.insert(0, {
            'id': default_id,
            'name': str(speaker.FriendlyName or 'Audio output'),
            'is_default': True,
        })
    endpoint = speaker.EndpointVolume
    if endpoint is None:
        raise AudioUnavailableError('Default audio output has no volume control')
    volume = int(round(float(endpoint.GetMasterVolumeLevelScalar()) * 100))
    volume = max(0, min(100, volume))
    muted = bool(endpoint.GetMute())
    return {
        'supported': True,
        'platform': 'Windows',
        'backend': 'windows',
        'volume': volume,
        'muted': muted,
        'output_device': default_id,
        'output_name': str(speaker.FriendlyName or ''),
        'devices': devices,
        'error': None,
    }


def _windows_set_volume(level):
    AudioUtilities, _, _ = _windows_imports()
    speaker = AudioUtilities.GetSpeakers()
    if speaker is None or speaker.EndpointVolume is None:
        raise AudioUnavailableError('No active audio output device found')
    speaker.EndpointVolume.SetMasterVolumeLevelScalar(float(level) / 100.0, None)
    return _windows_status()


def _windows_set_muted(muted):
    AudioUtilities, _, _ = _windows_imports()
    speaker = AudioUtilities.GetSpeakers()
    if speaker is None or speaker.EndpointVolume is None:
        raise AudioUnavailableError('No active audio output device found')
    speaker.EndpointVolume.SetMute(1 if muted else 0, None)
    return _windows_status()


def _windows_set_output(device_id):
    AudioUtilities, _, ERole = _windows_imports()
    setter = getattr(AudioUtilities, 'SetDefaultDevice', None)
    if setter is None:
        raise AudioUnavailableError(
            'Installed pycaw is too old for output switching (update pycaw)'
        )
    try:
        setter(device_id, [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    except Exception as error:
        raise AudioValidationError(f'Could not switch output device: {error}')
    return _windows_status()


# ---------------------------------------------------------------------------
# Linux: pactl (PulseAudio / PipeWire pulse)
# ---------------------------------------------------------------------------

def _pactl_run(args):
    return _run_command(['pactl'] + args)


def _pactl_parse_text_sinks(raw):
    sinks = []
    for block in re.split(r'(?m)^\s*Sink #\d+\s*$', raw):
        name_match = re.search(r'(?m)^\s*Name:\s*(.+?)\s*$', block)
        if not name_match:
            continue
        name = name_match.group(1).strip()
        desc_match = re.search(r'(?m)^\s*Description:\s*(.+?)\s*$', block)
        mute_match = re.search(r'(?m)^\s*Mute:\s*(yes|no)\s*$', block, re.I)
        volume_match = re.search(r'(?m)^\s*Volume:.*?(\d+)%', block)
        sinks.append({
            'id': name,
            'name': desc_match.group(1).strip() if desc_match else name,
            'is_default': False,
            'muted': bool(mute_match and mute_match.group(1).lower() == 'yes'),
            'volume': int(volume_match.group(1)) if volume_match else 0,
        })
    return sinks


def _pactl_sinks():
    default_name = _pactl_run(['get-default-sink']).strip()
    sinks = None
    try:
        raw_json = _pactl_run(['-f', 'json', 'list', 'sinks'])
        parsed = json.loads(raw_json)
        if isinstance(parsed, list):
            sinks = []
            for entry in parsed:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get('name') or '').strip()
                if not name:
                    continue
                volume = 0
                volumes = entry.get('volume')
                if isinstance(volumes, dict) and volumes:
                    first = next(iter(volumes.values()))
                    if isinstance(first, dict):
                        percent = first.get('value_percent')
                        if isinstance(percent, str) and percent.strip().endswith('%'):
                            try:
                                volume = int(float(percent.strip().rstrip('%')))
                            except ValueError:
                                volume = 0
                        elif isinstance(first.get('value'), (int, float)):
                            volume = int(round(first['value'] / 65536.0 * 100))
                sinks.append({
                    'id': name,
                    'name': str(entry.get('description') or name),
                    'is_default': False,
                    'muted': bool(entry.get('mute')),
                    'volume': max(0, min(100, volume)),
                })
    except Exception:
        sinks = None
    if not sinks:
        sinks = _pactl_parse_text_sinks(_pactl_run(['list', 'sinks']))
    if not sinks:
        raise AudioUnavailableError('No PulseAudio/PipeWire output sinks found')
    for sink in sinks:
        sink['is_default'] = sink['id'] == default_name
    if not any(sink['is_default'] for sink in sinks):
        sinks[0]['is_default'] = True
    return sinks


def _pactl_status():
    sinks = _pactl_sinks()
    default = next((sink for sink in sinks if sink['is_default']), sinks[0])
    return {
        'supported': True,
        'platform': 'Linux',
        'backend': 'pactl',
        'volume': default['volume'],
        'muted': default['muted'],
        'output_device': default['id'],
        'output_name': default['name'],
        'devices': [
            {'id': s['id'], 'name': s['name'], 'is_default': s['is_default']}
            for s in sinks
        ],
        'error': None,
    }


def _pactl_set_volume(level):
    _pactl_run(['set-sink-volume', '@DEFAULT_SINK@', f'{level}%'])
    return _pactl_status()


def _pactl_set_muted(muted):
    _pactl_run(['set-sink-mute', '@DEFAULT_SINK@', '1' if muted else '0'])
    return _pactl_status()


def _pactl_set_output(device_id):
    _pactl_run(['set-default-sink', device_id])
    return _pactl_status()


# ---------------------------------------------------------------------------
# Linux: wpctl (PipeWire / wireplumber)
# ---------------------------------------------------------------------------

def _wpctl_status():
    raw = _run_command(['wpctl', 'status'])
    devices = []
    in_sinks = False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.endswith(':') and 'Sinks' in stripped:
            in_sinks = True
            continue
        if in_sinks and stripped.endswith(':') and 'Sinks' not in stripped:
            break
        if not in_sinks:
            continue
        match = re.match(r'^[^\d*]*(\*)?\s*(\d+)\.\s+(.+?)\s*$', line)
        if not match:
            continue
        is_default = bool(match.group(1))
        device_id = match.group(2)
        name = re.sub(r'\s*\[vol:.*$', '', match.group(3)).strip()
        devices.append({
            'id': device_id,
            'name': name or f'Sink {device_id}',
            'is_default': is_default,
        })
    if not devices:
        raise AudioUnavailableError('No PipeWire output sinks found')
    if not any(device['is_default'] for device in devices):
        devices[0]['is_default'] = True
    default = next(device for device in devices if device['is_default'])
    volume_raw = _run_command(['wpctl', 'get-volume', default['id']])
    volume_match = re.search(r'Volume:\s*([0-9.]+)', volume_raw)
    volume = int(round(float(volume_match.group(1)) * 100)) if volume_match else 0
    muted = 'MUTED' in volume_raw.upper()
    return {
        'supported': True,
        'platform': 'Linux',
        'backend': 'wpctl',
        'volume': max(0, min(100, volume)),
        'muted': muted,
        'output_device': default['id'],
        'output_name': default['name'],
        'devices': devices,
        'error': None,
    }


def _wpctl_default_id(status):
    default = next(
        (device for device in status.get('devices') or [] if device.get('is_default')),
        None,
    )
    if not default:
        raise AudioUnavailableError('No PipeWire output sink found')
    return default['id']


def _wpctl_set_volume(level):
    current = _wpctl_status()
    _run_command(['wpctl', 'set-volume', _wpctl_default_id(current), f'{level}%'])
    return _wpctl_status()


def _wpctl_set_muted(muted):
    current = _wpctl_status()
    _run_command(['wpctl', 'set-mute', _wpctl_default_id(current), '1' if muted else '0'])
    return _wpctl_status()


def _wpctl_set_output(device_id):
    _run_command(['wpctl', 'set-default', str(device_id)])
    return _wpctl_status()


# ---------------------------------------------------------------------------
# Linux: amixer (ALSA fallback: volume/mute only)
# ---------------------------------------------------------------------------

def _amixer_control():
    for control in ('Master', 'PCM', 'Speaker', 'Headphone', 'Digital'):
        try:
            _run_command(['amixer', 'get', control])
            return control
        except AudioControlError:
            continue
    try:
        raw = _run_command(['amixer', 'scontrols'])
    except AudioControlError:
        raw = ''
    match = re.search(r"Simple mixer control '([^']+)'", raw)
    if match:
        return match.group(1)
    raise AudioUnavailableError('No ALSA mixer control found (install amixer)')


def _amixer_status():
    control = _amixer_control()
    raw = _run_command(['amixer', 'get', control])
    volume_matches = re.findall(r'\[(\d+)%\]', raw)
    volume = int(volume_matches[-1]) if volume_matches else 0
    if re.search(r'\[off\]', raw, re.I):
        muted = True
    elif re.search(r'\[on\]', raw, re.I):
        muted = False
    else:
        muted = False
    return {
        'supported': True,
        'platform': 'Linux',
        'backend': 'amixer',
        'volume': max(0, min(100, volume)),
        'muted': muted,
        'output_device': f'amixer:{control}',
        'output_name': f'System default ({control})',
        'devices': [{
            'id': f'amixer:{control}',
            'name': f'System default ({control})',
            'is_default': True,
        }],
        'error': None,
    }


def _amixer_set_volume(level):
    control = _amixer_control()
    _run_command(['amixer', '-q', 'set', control, f'{level}%'])
    return _amixer_status()


def _amixer_set_muted(muted):
    control = _amixer_control()
    _run_command(['amixer', '-q', 'set', control, 'mute' if muted else 'unmute'])
    return _amixer_status()


def _amixer_set_output(_device_id):
    raise AudioValidationError(
        'Switching output devices needs PulseAudio/PipeWire (pactl or wpctl); '
        'the ALSA amixer backend only controls the current device'
    )


_LINUX_BACKENDS = {
    'pactl': {
        'status': _pactl_status,
        'set_volume': _pactl_set_volume,
        'set_muted': _pactl_set_muted,
        'set_output': _pactl_set_output,
    },
    'wpctl': {
        'status': _wpctl_status,
        'set_volume': _wpctl_set_volume,
        'set_muted': _wpctl_set_muted,
        'set_output': _wpctl_set_output,
    },
    'amixer': {
        'status': _amixer_status,
        'set_volume': _amixer_set_volume,
        'set_muted': _amixer_set_muted,
        'set_output': _amixer_set_output,
    },
}


def _linux_dispatch(operation, *args):
    errors = []
    found = False
    for name in _LINUX_BACKEND_ORDER:
        if not shutil.which(name):
            continue
        found = True
        try:
            return _LINUX_BACKENDS[name][operation](*args)
        except AudioValidationError:
            raise
        except (AudioControlError, AudioUnavailableError) as error:
            errors.append(f'{name}: {error}')
    if not found:
        raise AudioUnavailableError(
            'No Linux audio backend found (install pulseaudio-utils, '
            'wireplumber or alsa-utils)'
        )
    raise AudioUnavailableError('Linux audio unavailable — ' + '; '.join(errors))


def _unsupported_status(system):
    return {
        'supported': False,
        'platform': system,
        'backend': None,
        'volume': None,
        'muted': None,
        'output_device': None,
        'output_name': None,
        'devices': [],
        'error': f'Audio control is not supported on {system or "this system"}',
    }


def get_status():
    """Return the current system audio state (never raises)."""
    with _LOCK:
        system = platform.system()
        try:
            if system == 'Windows':
                return _windows_status()
            if system == 'Linux':
                return _linux_dispatch('status')
            raise AudioUnavailableError(f'Audio control is not supported on {system}')
        except AudioControlError as error:
            payload = _unsupported_status(system)
            payload['error'] = str(error)
            return payload
        except Exception as error:  # corrupt COM/CLI state must not 500
            payload = _unsupported_status(system)
            payload['error'] = f'Audio control failed: {error}'
            return payload


def _dispatch(operation, *args):
    system = platform.system()
    try:
        if system == 'Windows':
            if operation == 'status':
                return _windows_status()
            if operation == 'set_volume':
                return _windows_set_volume(*args)
            if operation == 'set_muted':
                return _windows_set_muted(*args)
            if operation == 'set_output':
                return _windows_set_output(*args)
        elif system == 'Linux':
            return _linux_dispatch(operation, *args)
    except AudioControlError:
        raise
    except Exception as error:
        raise AudioUnavailableError(f'Audio control failed: {error}')
    raise AudioUnavailableError(f'Audio control is not supported on {system}')


def _require_status():
    status = get_status()
    if not status.get('supported'):
        raise AudioUnavailableError(status.get('error') or 'Audio control unavailable')
    return status


def set_volume(level):
    level = _coerce_level(level)
    with _LOCK:
        return _dispatch('set_volume', level)


def set_muted(muted):
    with _LOCK:
        return _dispatch('set_muted', bool(muted))


def toggle_muted():
    with _LOCK:
        status = _require_status()
        return _dispatch('set_muted', not bool(status.get('muted')))


def change_volume(delta):
    if isinstance(delta, bool):
        raise AudioValidationError('Volume delta must be a number')
    try:
        delta_value = int(round(float(delta)))
    except (TypeError, ValueError):
        raise AudioValidationError('Volume delta must be a number')
    if delta_value == 0 or abs(delta_value) > 100:
        raise AudioValidationError('Volume delta must be between -100 and 100')
    with _LOCK:
        status = _require_status()
        current = status.get('volume')
        if current is None:
            current = 0
        target = max(0, min(100, int(current) + delta_value))
        return _dispatch('set_volume', target)


def _find_device(status, device_id=None, device_name=None):
    devices = status.get('devices') or []
    wanted_id = str(device_id or '').strip()
    wanted_name = str(device_name or '').strip().casefold()
    if wanted_id:
        match = next((d for d in devices if str(d.get('id')) == wanted_id), None)
        if match:
            return match
    if wanted_name:
        match = next(
            (d for d in devices if str(d.get('name') or '').strip().casefold() == wanted_name),
            None,
        )
        if match:
            return match
    return None


def set_output(device_id=None, device_name=None):
    with _LOCK:
        status = _require_status()
        device = _find_device(status, device_id, device_name)
        if device is None:
            raise AudioValidationError('Output device not found')
        if device.get('is_default'):
            return status
        return _dispatch('set_output', device['id'])


def cycle_output(direction='next'):
    with _LOCK:
        status = _require_status()
        devices = status.get('devices') or []
        if len(devices) <= 1:
            return status
        current_id = status.get('output_device')
        current_index = next(
            (i for i, d in enumerate(devices) if str(d.get('id')) == str(current_id)),
            0,
        )
        step = -1 if str(direction).lower() in ('previous', 'prev', 'back') else 1
        target = devices[(current_index + step) % len(devices)]
        if target.get('is_default'):
            return status
        return _dispatch('set_output', target['id'])


def _describe_volume(status):
    if status.get('muted'):
        return 'Muted'
    volume = status.get('volume')
    return f'Volume {volume}%' if volume is not None else 'Volume updated'


def perform_volume_action(config):
    """Execute an audio_volume deck action config; returns (message, status)."""
    config = config if isinstance(config, dict) else {}
    operation = str(config.get('operation') or 'toggle_mute').strip().lower()
    if operation in ('up', 'volume_up', 'increase'):
        steps = _coerce_steps(config.get('step'), 10)
        status = change_volume(steps)
        message = _describe_volume(status)
    elif operation in ('down', 'volume_down', 'decrease'):
        steps = _coerce_steps(config.get('step'), 10)
        status = change_volume(-steps)
        message = _describe_volume(status)
    elif operation == 'set':
        status = set_volume(config.get('level'))
        message = f'Volume set to {status.get("volume")}%'
    elif operation in ('mute', 'unmute', 'toggle_mute', 'mute_toggle', 'toggle'):
        if operation == 'mute':
            status = set_muted(True)
        elif operation == 'unmute':
            status = set_muted(False)
        else:
            status = toggle_muted()
        message = 'Muted' if status.get('muted') else f'Unmuted · Volume {status.get("volume")}%'
    else:
        raise AudioValidationError(f'Unknown audio volume operation: {operation}')
    return message, status


def perform_output_action(config):
    """Execute an audio_output deck action config; returns (message, status)."""
    config = config if isinstance(config, dict) else {}
    operation = str(config.get('operation') or 'next').strip().lower()
    if operation in ('next', 'previous', 'prev'):
        status = cycle_output('previous' if operation in ('previous', 'prev') else 'next')
        if len(status.get('devices') or []) <= 1:
            message = 'Only one output device available'
        else:
            message = f'Output: {status.get("output_name") or "switched"}'
    elif operation in ('set', 'select'):
        status = set_output(config.get('device_id'), config.get('device_name'))
        message = f'Output: {status.get("output_name") or "switched"}'
    else:
        raise AudioValidationError(f'Unknown audio output operation: {operation}')
    return message, status
