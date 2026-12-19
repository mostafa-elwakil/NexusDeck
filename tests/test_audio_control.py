"""Tests for cross-platform audio control (Windows pycaw + Linux CLI backends).

Run with:  python -m unittest discover -s tests -t . -v
Linux tools are mocked so the suite runs on Windows and WSL hosts alike.
"""
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import audio_control
import server


def _completed(args, stdout='', returncode=0, stderr=''):
    return subprocess.CompletedProcess(args, returncode, stdout, stderr)


def _patch_linux(available, run_impl):
    return [
        mock.patch.object(audio_control.platform, 'system', return_value='Linux'),
        mock.patch.object(audio_control.shutil, 'which',
                          side_effect=lambda name: f'/usr/bin/{name}' if name in available else None),
        mock.patch.object(audio_control.subprocess, 'run', side_effect=run_impl),
    ]


class ValidationTest(unittest.TestCase):
    def test_volume_level_validation(self):
        self.assertEqual(audio_control._coerce_level('42'), 42)
        self.assertEqual(audio_control._coerce_level('50%'), 50)
        for bad in (-1, 101, 'abc', None, True, float('nan')):
            with self.assertRaises(audio_control.AudioValidationError):
                audio_control._coerce_level(bad)

    def test_delta_and_step_validation(self):
        self.assertEqual(audio_control._coerce_steps(None), 10)
        self.assertEqual(audio_control._coerce_steps('15'), 15)
        for bad in (0, 51, 'x', True):
            with self.assertRaises(audio_control.AudioValidationError):
                audio_control._coerce_steps(bad)
        for bad in (0, 101, 'x', True):
            with self.assertRaises(audio_control.AudioValidationError):
                audio_control.change_volume(bad)

    def test_unknown_operations_rejected(self):
        with self.assertRaises(audio_control.AudioValidationError):
            audio_control.perform_volume_action({'operation': 'explode'})
        with self.assertRaises(audio_control.AudioValidationError):
            audio_control.perform_output_action({'operation': 'explode'})


class PactlTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.default_sink = 'alsa_output.speakers'
        self.sink_mute = True
        self.sink_volume = '35%'
        self.sinks_json = [
            {'name': 'alsa_output.hdmi', 'description': 'HDMI Output',
             'mute': False, 'volume': {'front-left': {'value_percent': '40%'}}},
            {'name': 'alsa_output.speakers', 'description': 'Speakers',
             'mute': True, 'volume': {'front-left': {'value_percent': self.sink_volume}}},
        ]

        def run(args, **kwargs):
            self.calls.append(args)
            if args[:2] == ['pactl', 'get-default-sink']:
                return _completed(args, self.default_sink + '\n')
            if args[:4] == ['pactl', '-f', 'json', 'list']:
                payload = json.loads(json.dumps(self.sinks_json))
                payload[1]['mute'] = self.sink_mute
                payload[1]['volume']['front-left']['value_percent'] = self.sink_volume
                return _completed(args, json.dumps(payload))
            if args[:2] == ['pactl', 'set-default-sink']:
                self.default_sink = args[2]
                return _completed(args)
            return _completed(args)

        self.patchers = _patch_linux({'pactl'}, run)
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in self.patchers:
            patcher.stop()

    def test_status_lists_active_sinks(self):
        status = audio_control.get_status()
        self.assertTrue(status['supported'])
        self.assertEqual(status['backend'], 'pactl')
        self.assertEqual(status['platform'], 'Linux')
        self.assertEqual(status['volume'], 35)
        self.assertTrue(status['muted'])
        self.assertEqual(status['output_device'], 'alsa_output.speakers')
        self.assertEqual(status['output_name'], 'Speakers')
        self.assertEqual([d['id'] for d in status['devices']],
                         ['alsa_output.hdmi', 'alsa_output.speakers'])
        self.assertTrue(status['devices'][1]['is_default'])
        self.assertFalse(status['devices'][0]['is_default'])

    def test_set_volume_mute_and_output(self):
        status = audio_control.set_volume(64)
        self.assertTrue(status['supported'])
        self.assertIn(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '64%'], self.calls)

        audio_control.set_muted(False)
        self.assertIn(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', '0'], self.calls)

        audio_control.toggle_muted()
        self.assertIn(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', '0'], self.calls)

        self.default_sink = 'alsa_output.speakers'
        audio_control.set_output('alsa_output.hdmi')
        self.assertIn(['pactl', 'set-default-sink', 'alsa_output.hdmi'], self.calls)

    def test_cycle_output_wraps_and_unknown_device_rejected(self):
        self.default_sink = 'alsa_output.speakers'
        audio_control.cycle_output('next')
        self.assertIn(['pactl', 'set-default-sink', 'alsa_output.hdmi'], self.calls)
        with self.assertRaises(audio_control.AudioValidationError):
            audio_control.set_output('missing-sink')

    def test_text_parser(self):
        raw = (
            "Sink #0\n"
            "\tState: RUNNING\n"
            "\tName: alsa_output.pci.analog-stereo\n"
            "\tDescription: Built-in Audio Analog Stereo\n"
            "\tMute: no\n"
            "\tVolume: front-left: 12000 /  18% / -41.0 dB,   front-right: 12000 /  18% / -41.0 dB\n"
            "Sink #1\n"
            "\tName: bluez_output.aa.1\n"
            "\tDescription: WH-1000XM5\n"
            "\tMute: yes\n"
            "\tVolume: mono: 32768 / 100% / 0.0 dB\n"
        )
        sinks = audio_control._pactl_parse_text_sinks(raw)
        self.assertEqual(len(sinks), 2)
        self.assertEqual(sinks[0]['id'], 'alsa_output.pci.analog-stereo')
        self.assertEqual(sinks[0]['name'], 'Built-in Audio Analog Stereo')
        self.assertEqual(sinks[0]['volume'], 18)
        self.assertFalse(sinks[0]['muted'])
        self.assertEqual(sinks[1]['volume'], 100)
        self.assertTrue(sinks[1]['muted'])

    def test_perform_actions(self):
        self.sink_mute = False
        message, status = audio_control.perform_volume_action({'operation': 'up', 'step': 5})
        self.assertTrue(message.startswith('Volume'))
        self.assertTrue(status['supported'])
        message, status = audio_control.perform_output_action({'operation': 'next'})
        self.assertTrue(message.startswith('Output:'))


class WpctlTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.default_sink = '46'
        self.volume = '0.40'
        self.muted = True
        self.status_text = (
            'Audio\n'
            ' ├─ Devices:\n'
            ' │      45. Built-in Audio Analog Stereo   [vol: 0.50]\n'
            ' ├─ Sinks:\n'
            ' │  *   46. Built-in Audio Analog Stereo   [vol: 0.40]\n'
            ' │      47. HDMI Audio                      [vol: 1.00]\n'
            ' ├─ Sources:\n'
            ' │      48. Mic\n'
        )

        def run(args, **kwargs):
            self.calls.append(args)
            if args == ['wpctl', 'status']:
                lines = []
                for line in self.status_text.splitlines():
                    stripped = line.strip()
                    if stripped.endswith(':') and 'Sinks' in stripped:
                        lines.append(line)
                        continue
                    if stripped.endswith(':') and 'Sources' in stripped:
                        lines.append(line)
                        continue
                    if '.' in stripped and 'Built-in Audio' in stripped and '45.' not in stripped:
                        marker = '*' if f' {self.default_sink}.' in stripped else ' '
                        if stripped.startswith('*') or '│  *' in line:
                            line = line.replace('*', ' ')
                        line = line.replace('│  ', f'│  {marker} ', 1)
                    lines.append(line)
                return _completed(args, '\n'.join(lines) + '\n')
            if args[:2] == ['wpctl', 'get-volume']:
                suffix = ' [MUTED]' if self.muted else ''
                return _completed(args, f'Volume: {self.volume}{suffix}\n')
            if args[:2] == ['wpctl', 'set-default']:
                self.default_sink = args[2]
                return _completed(args)
            return _completed(args)

        self.patchers = _patch_linux({'wpctl'}, run)
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in self.patchers:
            patcher.stop()

    def test_status_parses_sinks_and_muted(self):
        status = audio_control.get_status()
        self.assertTrue(status['supported'])
        self.assertEqual(status['backend'], 'wpctl')
        self.assertEqual(status['volume'], 40)
        self.assertTrue(status['muted'])
        self.assertEqual(status['output_device'], '46')
        self.assertEqual(status['output_name'], 'Built-in Audio Analog Stereo')
        self.assertEqual([d['id'] for d in status['devices']], ['46', '47'])

    def test_volume_and_output_commands(self):
        audio_control.set_volume(55)
        self.assertIn(['wpctl', 'set-volume', '46', '55%'], self.calls)
        audio_control.set_muted(False)
        self.assertIn(['wpctl', 'set-mute', '46', '0'], self.calls)
        audio_control.cycle_output('next')
        self.assertIn(['wpctl', 'set-default', '47'], self.calls)


class AmixerTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.volume = 75
        self.muted = False

        def run(args, **kwargs):
            self.calls.append(args)
            if args[:2] == ['amixer', 'get']:
                state = 'off' if self.muted else 'on'
                return _completed(
                    args,
                    "Simple mixer control 'Master',0\n"
                    f"  Front Left: Playback 120 [{self.volume}%] [-10.00dB] [{state}]\n"
                    f"  Front Right: Playback 120 [{self.volume}%] [-10.00dB] [{state}]\n",
                )
            if args[:3] == ['amixer', '-q', 'set']:
                if args[4] == 'mute':
                    self.muted = True
                elif args[4] == 'unmute':
                    self.muted = False
                else:
                    self.volume = int(args[4].rstrip('%'))
                return _completed(args)
            return _completed(args, returncode=1, stderr='no such control')

        self.patchers = _patch_linux({'amixer'}, run)
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in self.patchers:
            patcher.stop()

    def test_status_and_controls(self):
        status = audio_control.get_status()
        self.assertTrue(status['supported'])
        self.assertEqual(status['backend'], 'amixer')
        self.assertEqual(status['volume'], 75)
        self.assertFalse(status['muted'])
        self.assertEqual(status['output_device'], 'amixer:Master')
        self.assertEqual(len(status['devices']), 1)

        status = audio_control.set_volume(30)
        self.assertEqual(status['volume'], 30)
        self.assertIn(['amixer', '-q', 'set', 'Master', '30%'], self.calls)

        status = audio_control.set_muted(True)
        self.assertTrue(status['muted'])
        self.assertIn(['amixer', '-q', 'set', 'Master', 'mute'], self.calls)

    def test_output_switch_rejected_with_clear_error(self):
        # Selecting the current device is a no-op; actually switching devices
        # is unsupported by the ALSA fallback and must explain why.
        status = audio_control.set_output('amixer:Master')
        self.assertEqual(status['backend'], 'amixer')
        with self.assertRaises(audio_control.AudioValidationError):
            audio_control._amixer_set_output('amixer:Master')


class UnavailableTest(unittest.TestCase):
    def test_no_linux_backend_is_unavailable_not_crash(self):
        patchers = _patch_linux(set(), lambda *a, **k: _completed(a))
        for patcher in patchers:
            patcher.start()
        try:
            status = audio_control.get_status()
            self.assertFalse(status['supported'])
            self.assertIn('No Linux audio backend found', status['error'])
            with self.assertRaises(audio_control.AudioUnavailableError):
                audio_control.set_volume(50)
        finally:
            for patcher in patchers:
                patcher.stop()

    def test_pactl_failure_falls_back_to_amixer(self):
        def run(args, **kwargs):
            if args[0] == 'pactl':
                return _completed(args, returncode=1, stderr='Connection refused')
            if args[:2] == ['amixer', 'get']:
                return _completed(
                    args,
                    "Simple mixer control 'PCM',0\n"
                    "  Mono: Playback 64 [50%] [-20.00dB] [on]\n",
                )
            return _completed(args, returncode=1, stderr='nope')

        available = set()
        def which(name):
            return f'/usr/bin/{name}' if name in available else None
        patchers = _patch_linux(available, run)
        # First call sees pactl and amixer; _amixer_control probes Master then PCM.
        available.update({'pactl', 'amixer'})
        for patcher in patchers:
            patcher.start()
        try:
            # First backend failure should fall through to the next available one.
            status = audio_control.get_status()
            self.assertTrue(status['supported'])
            self.assertEqual(status['backend'], 'amixer')
            self.assertEqual(status['volume'], 50)
        finally:
            for patcher in patchers:
                patcher.stop()


class FakeState:
    Active = object()
    Disabled = object()


class FakeEndpoint:
    def __init__(self, owner):
        self.owner = owner
        self.scalar_calls = []
        self.mute_calls = []

    def GetMasterVolumeLevelScalar(self):
        return self.owner.volume / 100.0

    def SetMasterVolumeLevelScalar(self, scalar, context):
        self.scalar_calls.append((scalar, context))
        self.owner.volume = int(round(scalar * 100))

    def GetMute(self):
        return self.owner.muted

    def SetMute(self, value, context):
        self.mute_calls.append((value, context))
        self.owner.muted = bool(value)


class FakeDevice:
    def __init__(self, name, device_id, state, volume=0, muted=False):
        self.FriendlyName = name
        self.id = device_id
        self.state = state
        self.volume = volume
        self.muted = muted
        self.EndpointVolume = FakeEndpoint(self)


class FakeERole:
    eConsole = 'console'
    eMultimedia = 'multimedia'
    eCommunications = 'communications'


class WindowsPycawTest(unittest.TestCase):
    def setUp(self):
        self.speaker = FakeDevice(
            'Speakers', '{0.0.0.00000000}.{spk}', FakeState.Active, volume=42)
        self.usb = FakeDevice(
            'USB Headset', '{0.0.0.00000000}.{usb}', FakeState.Active, volume=80)
        self.inactive = FakeDevice(
            'Old Speakers', '{0.0.0.00000000}.{old}', FakeState.Disabled)
        self.capture = FakeDevice(
            'Microphone', '{0.0.1.00000000}.{mic}', FakeState.Active)
        self.default_calls = []
        self.speaker_ref = self.speaker

        class FakeAudioUtilities:
            @staticmethod
            def GetSpeakers():
                return self_outer.speaker_ref

            @staticmethod
            def GetAllDevices():
                return [self_outer.speaker, self_outer.usb,
                        self_outer.inactive, self_outer.capture]

            @staticmethod
            def SetDefaultDevice(device_id, roles=None):
                self_outer.default_calls.append((device_id, list(roles or [])))

        self_outer = self
        self.audio_utilities = FakeAudioUtilities

    def _modules(self):
        pycaw = types.ModuleType('pycaw')
        pycaw.__path__ = []
        pycaw_pycaw = types.ModuleType('pycaw.pycaw')
        pycaw_pycaw.AudioUtilities = self.audio_utilities
        pycaw_pycaw.AudioDeviceState = FakeState
        pycaw_constants = types.ModuleType('pycaw.constants')
        pycaw_constants.ERole = FakeERole
        comtypes = types.ModuleType('comtypes')
        comtypes.CoInitialize = lambda: None
        pycaw.pycaw = pycaw_pycaw
        return {
            'comtypes': comtypes,
            'pycaw': pycaw,
            'pycaw.pycaw': pycaw_pycaw,
            'pycaw.constants': pycaw_constants,
        }

    def test_status_volume_mute_and_output_switch(self):
        with mock.patch.object(audio_control.platform, 'system', return_value='Windows'), \
             mock.patch.dict(sys.modules, self._modules()):
            status = audio_control.get_status()
            self.assertTrue(status['supported'])
            self.assertEqual(status['backend'], 'windows')
            self.assertEqual(status['platform'], 'Windows')
            self.assertEqual(status['volume'], 42)
            self.assertFalse(status['muted'])
            self.assertEqual(status['output_device'], '{0.0.0.00000000}.{spk}')
            self.assertEqual(status['output_name'], 'Speakers')
            ids = [d['id'] for d in status['devices']]
            self.assertEqual(ids, ['{0.0.0.00000000}.{spk}', '{0.0.0.00000000}.{usb}'])
            self.assertTrue(status['devices'][0]['is_default'])

            status = audio_control.set_volume(50)
            self.assertEqual(status['volume'], 50)
            self.assertEqual(self.speaker.EndpointVolume.scalar_calls[-1][0], 0.5)

            status = audio_control.set_muted(True)
            self.assertTrue(status['muted'])
            self.assertEqual(self.speaker.EndpointVolume.mute_calls[-1][0], 1)

            audio_control.set_output('{0.0.0.00000000}.{usb}')
            self.assertEqual(self.default_calls[-1][0], '{0.0.0.00000000}.{usb}')
            self.assertEqual(self.default_calls[-1][1],
                             ['console', 'multimedia', 'communications'])

            # Next cycles speaker -> usb.
            audio_control.cycle_output('next')
            self.assertEqual(self.default_calls[-1][0], '{0.0.0.00000000}.{usb}')

    def test_change_volume_program_actions(self):
        with mock.patch.object(audio_control.platform, 'system', return_value='Windows'), \
             mock.patch.dict(sys.modules, self._modules()):
            message, status = audio_control.perform_volume_action(
                {'operation': 'down', 'step': 12})
            self.assertEqual(status['volume'], 30)
            self.assertIn('Volume', message)
            message, status = audio_control.perform_volume_action(
                {'operation': 'set', 'level': 70})
            self.assertEqual(status['volume'], 70)
            message, status = audio_control.perform_volume_action(
                {'operation': 'toggle_mute'})
            self.assertTrue(status['muted'])
            self.assertEqual(message, 'Muted')


class ServerAudioRoutesTest(unittest.TestCase):
    STATUS = {
        'supported': True, 'platform': 'Windows', 'backend': 'windows',
        'volume': 40, 'muted': False,
        'output_device': 'dev-a', 'output_name': 'Speakers',
        'devices': [
            {'id': 'dev-a', 'name': 'Speakers', 'is_default': True},
            {'id': 'dev-b', 'name': 'Headphones', 'is_default': False},
        ],
        'error': None,
    }

    def setUp(self):
        self.client = server.app.test_client()

    def test_status_endpoint(self):
        with mock.patch.object(audio_control, 'get_status', return_value=dict(self.STATUS)):
            response = self.client.get('/api/audio/status')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertEqual(data['volume'], 40)
        self.assertEqual(data['backend'], 'windows')

    def test_volume_endpoints_and_validation(self):
        with mock.patch.object(audio_control, 'set_volume', return_value=dict(self.STATUS, volume=70)) as set_volume:
            response = self.client.post('/api/audio/volume', json={'level': 70})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['volume'], 70)
        set_volume.assert_called_once_with(70)

        with mock.patch.object(audio_control, 'toggle_muted', return_value=dict(self.STATUS, muted=True)):
            response = self.client.post('/api/audio/volume', json={'toggle_mute': True})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['message'], 'Muted')

        with mock.patch.object(audio_control, 'set_muted', return_value=dict(self.STATUS, muted=False)) as set_muted:
            response = self.client.post('/api/audio/volume', json={'muted': 'false'})
        self.assertEqual(response.status_code, 200)
        set_muted.assert_called_once_with(False)

        response = self.client.post('/api/audio/volume', json={})
        self.assertEqual(response.status_code, 400)
        response = self.client.post('/api/audio/volume', data='[]', content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_volume_errors_map_to_http_codes(self):
        with mock.patch.object(audio_control, 'set_volume',
                               side_effect=audio_control.AudioValidationError('bad level')):
            response = self.client.post('/api/audio/volume', json={'level': 200})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()['error'], 'bad level')

        with mock.patch.object(audio_control, 'set_volume',
                               side_effect=audio_control.AudioUnavailableError('no backend')):
            response = self.client.post('/api/audio/volume', json={'level': 50})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.get_json()['success'])

    def test_output_endpoint(self):
        status = dict(self.STATUS, output_device='dev-b', output_name='Headphones')
        with mock.patch.object(audio_control, 'set_output', return_value=status) as set_output:
            response = self.client.post('/api/audio/output',
                                        json={'device_id': 'dev-b', 'device_name': 'Headphones'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['output_name'], 'Headphones')
        set_output.assert_called_once_with('dev-b', 'Headphones')

        with mock.patch.object(audio_control, 'cycle_output', return_value=status) as cycle:
            response = self.client.post('/api/audio/output', json={'operation': 'next'})
        self.assertEqual(response.status_code, 200)
        cycle.assert_called_once_with('next')

        response = self.client.post('/api/audio/output', json={})
        self.assertEqual(response.status_code, 400)

    def test_execute_action_audio_actions_and_macro(self):
        with mock.patch.object(audio_control, 'perform_volume_action',
                               return_value=('Volume 50%', dict(self.STATUS, volume=50))) as action:
            response = self.client.post('/api/execute-action', json={
                'actionType': 'audio_volume',
                'actionData': json.dumps({'type': 'audio_volume', 'operation': 'set', 'level': 50}),
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['message'], 'Volume 50%')
        action.assert_called_once()
        self.assertEqual(action.call_args[0][0]['level'], 50)

        with mock.patch.object(audio_control, 'perform_output_action',
                               return_value=('Output: Headphones', self.STATUS)):
            response = self.client.post('/api/execute-action', json={
                'actionType': 'audio_output',
                'actionData': json.dumps({'type': 'audio_output', 'operation': 'next'}),
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['message'], 'Output: Headphones')

        with mock.patch.object(audio_control, 'perform_volume_action',
                               return_value=('Muted', dict(self.STATUS, muted=True))):
            response = self.client.post('/api/execute-action', json={
                'actionType': 'macro',
                'actionData': json.dumps({'steps': [
                    {'type': 'audio_volume', 'operation': 'mute'},
                ]}),
            })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()['success'])


if __name__ == '__main__':
    unittest.main()
