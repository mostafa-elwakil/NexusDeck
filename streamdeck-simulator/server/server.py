"""
NexusDeck Companion Server
Lightweight Python server for system commands, resource monitoring, and application control
Enhanced with security, rate limiting, and improved error handling
"""

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from functools import wraps
from collections import defaultdict
from datetime import datetime, timedelta
import subprocess
import shutil
import psutil
import platform
import os
import json
import re
import secrets
import sys
import time
import threading
import socket  # إضافة المكتبة هنا
import base64

import grid_spans
import audio_control
import desktop_app

app = Flask(__name__)
# CORS enabled with restrictions for security
CORS(app, origins=['http://localhost:*', 'http://127.0.0.1:*', '127.0.0.1',
                   'https://localhost:*', 'https://127.0.0.1:*',
                   'https://nexusdeck', 'https://nexusdeck:*'])

# Server configuration
SERVER_VERSION = '2.4.17'
PORT = int(os.environ.get('NEXUSDECK_PORT') or 8765)  # override for tests/alt port
HOST = '0.0.0.0'


STATE_FILE_NAMES = ('profile_state.json', 'server_settings.json',
                      'profiles_store.json')


def _user_state_dir():
    """Single shared state dir so dev runs and installed copies never diverge.

    Override with NEXUSDECK_DATA_DIR. Default on Windows is a visible folder
    (Documents\\NexusDeck) so settings are findable and backed up; Linux
    keeps the XDG data dir.
    """
    override = (os.environ.get('NEXUSDECK_DATA_DIR') or '').strip()
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if platform.system() == 'Windows':
        docs = os.path.join(os.path.expanduser('~'), 'Documents')
        if os.path.isdir(docs):
            return os.path.join(docs, 'NexusDeck')
        base = os.environ.get('APPDATA') or os.path.expanduser('~')
        return os.path.join(base, 'NexusDeck')
    return os.path.join(os.path.expanduser('~'), '.local', 'share', 'nexusdeck')


def _legacy_state_dirs():
    """Everywhere older builds may have left state files."""
    candidates = []
    if getattr(sys, 'frozen', False):
        candidates.append(os.path.dirname(os.path.abspath(sys.executable)))
    candidates.append(os.path.dirname(os.path.abspath(__file__)))
    if platform.system() == 'Windows':
        appdata = os.environ.get('APPDATA') or ''
        if appdata:
            candidates.append(os.path.join(appdata, 'NexusDeck'))
        # Windows Store Python redirects %APPDATA% per-app; a Store-based
        # run may have written state under its package cache instead.
        local = os.environ.get('LOCALAPPDATA') or ''
        if local:
            packages = os.path.join(local, 'Packages')
            try:
                for entry in os.listdir(packages):
                    if 'PythonSoftwareFoundation' in entry:
                        redirected = os.path.join(
                            packages, entry, 'LocalCache', 'Roaming', 'NexusDeck')
                        candidates.append(redirected)
            except OSError:
                pass
    return candidates


def _migrate_legacy_state(state_dir):
    """One-time copy of state files from old locations (newest wins)."""
    for name in STATE_FILE_NAMES:
        dest = os.path.join(state_dir, name)
        if os.path.exists(dest):
            continue
        best, best_mtime = None, -1.0
        for legacy in _legacy_state_dirs():
            if os.path.abspath(legacy) == os.path.abspath(state_dir):
                continue
            src = os.path.join(legacy, name)
            try:
                mtime = os.path.getmtime(src)
            except OSError:
                continue
            if mtime > best_mtime:
                best, best_mtime = src, mtime
        if best:
            try:
                shutil.copy2(best, dest)
                print(f'[STATE] migrated {name} from {os.path.dirname(best)}')
            except Exception as error:
                print(f'[STATE] migration failed for {name}: {error}')


def _runtime_paths():
    """Resolve resource + writable-state directories (PyInstaller-aware).

    Frozen (PyInstaller onefile/onedir): read-only bundled web UI lives in
    sys._MEIPASS. State (profiles/settings/logs) always lives in the shared
    per-user dir so installed and dev copies can never diverge.
    Dev (python server.py): resources = repo simulator dir.
    """
    if getattr(sys, 'frozen', False):
        resource_dir = sys._MEIPASS
    else:
        resource_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    state_dir = _user_state_dir()
    try:
        os.makedirs(state_dir, exist_ok=True)
    except Exception:
        pass
    _migrate_legacy_state(state_dir)
    return resource_dir, state_dir


RESOURCE_DIR, STATE_DIR = _runtime_paths()
SIMULATOR_DIR = RESOURCE_DIR

def _obs_get_field(obj, *names):
    """Read a field from an obsws-python response regardless of key naming style.

    obsws-python returns AttrDict objects with snake_case keys, but some
    versions/fields may still expose camelCase - try both.
    """
    for name in names:
        if isinstance(obj, dict):
            if name in obj:
                return obj[name]
        else:
            value = getattr(obj, name, None)
            if value is not None:
                return value
    return None


def _obs_disconnect(client):
    """Best-effort disconnect to avoid leaking websocket threads per request."""
    try:
        if client is not None and hasattr(client, 'disconnect'):
            client.disconnect()
    except Exception:
        pass


def _obs_connect(data):
    """Create an obsws-python request client from request data or environment."""
    import obsws_python

    host = data.get('host') or os.getenv('OBS_WS_HOST', '127.0.0.1')
    raw_port = data.get('port') or os.getenv('OBS_WS_PORT', '4455')
    password = data.get('password') or os.getenv('OBS_WS_PASSWORD', '')

    try:
        port = int(raw_port)
    except (TypeError, ValueError):
        raise ValueError('OBS port must be a number')

    return obsws_python.ReqClient(host=host, port=port, password=password, timeout=5)


def execute_obs_action(data):
    """Execute an OBS WebSocket 5 action using obsws-python."""
    try:
        import obsws_python  # noqa: F401 - availability check
    except ImportError:
        return False, 'Install obsws-python (pip install obsws-python) and enable OBS WebSocket 5'

    operation = (data.get('operation') or '').strip()
    if not operation:
        return False, 'OBS operation is required'

    # Validate the operation BEFORE connecting so users get precise errors
    # even when OBS is not reachable.
    supported = {
        'set_scene', 'start_recording', 'stop_recording',
        'toggle_recording', 'set_source_visibility'
    }
    if operation not in supported:
        return False, f'Unsupported OBS operation: {operation}'

    # Validate required fields BEFORE connecting for precise error messages
    if operation == 'set_scene' and not (data.get('scene') or '').strip():
        return False, 'OBS scene name is required'
    if operation == 'set_source_visibility':
        if not (data.get('scene') or '').strip() or not (data.get('source') or '').strip():
            return False, 'OBS scene and source are required'

    client = None
    try:
        client = _obs_connect(data)

        if operation == 'set_scene':
            scene = (data.get('scene') or '').strip()
            if not scene:
                return False, 'OBS scene name is required'
            client.set_current_program_scene(scene)

        elif operation == 'start_recording':
            client.start_record()

        elif operation == 'stop_recording':
            response = client.stop_record()
            output_path = _obs_get_field(response, 'output_path', 'outputPath')
            if output_path:
                return True, f'Recording saved: {output_path}'

        elif operation == 'toggle_recording':
            client.toggle_record()

        elif operation == 'set_source_visibility':
            scene = (data.get('scene') or '').strip()
            source = (data.get('source') or '').strip()
            if not scene or not source:
                return False, 'OBS scene and source are required'
            items = client.get_scene_item_list(scene).scene_items
            item = next(
                (entry for entry in items
                 if _obs_get_field(entry, 'source_name', 'sourceName') == source),
                None
            )
            if item is None:
                return False, f'OBS source not found in scene "{scene}": {source}'
            client.set_scene_item_enabled(
                scene,
                _obs_get_field(item, 'scene_item_id', 'sceneItemId'),
                bool(data.get('visible', True))
            )

        return True, f'OBS {operation} completed'
    except ValueError as error:
        return False, str(error)
    except Exception as error:
        log_request('ERROR', f'OBS: {str(error)}')
        message = str(error)
        lowered = message.lower()
        if any(token in lowered for token in ('timed out', 'timeout', 'connection', 'refused', 'handshake', 'unreachable')):
            return False, ('Cannot reach OBS. Make sure OBS is running and WebSocket is '
                           'enabled (Tools > WebSocket Server Settings, default port 4455).')
        if any(token in lowered for token in ('auth', 'password', '401', '403')):
            return False, 'OBS authentication failed - check the WebSocket password.'
        if 'no source was found' in lowered:
            return False, ('OBS scene/source not found - the name must match exactly. '
                           'Check the OBS Scenes/Sources list for the correct name.')
        return False, f'OBS action failed: {message}'
    finally:
        _obs_disconnect(client)

@app.route('/', methods=['GET'])
def simulator_index():
    """Serve the browser simulator from the companion server root."""
    return send_from_directory(SIMULATOR_DIR, 'index.html')

@app.route('/css/<path:asset_path>', methods=['GET'])
def simulator_css(asset_path):
    return send_from_directory(os.path.join(SIMULATOR_DIR, 'css'), asset_path)

@app.route('/js/<path:asset_path>', methods=['GET'])
def simulator_javascript(asset_path):
    return send_from_directory(os.path.join(SIMULATOR_DIR, 'js'), asset_path)

@app.route('/presets/<path:asset_path>', methods=['GET'])
def simulator_presets(asset_path):
    return send_from_directory(os.path.join(SIMULATOR_DIR, 'presets'), asset_path)


@app.after_request
def _no_cache_static(response):
    """Never cache the web UI shell (index/css/js/presets): on a LAN app
    freshness beats bandwidth, and stale JS/CSS hides real fixes."""
    try:
        path = request.path
    except RuntimeError:
        return response
    if path == '/' or path.startswith(('/css/', '/js/', '/presets/')):
        response.headers['Cache-Control'] = 'no-store, max-age=0'
        response.headers['Pragma'] = 'no-cache'
    return response

# ===== Security Configuration =====
# Rate limiting
rate_limit_store = defaultdict(list)
RATE_LIMIT_REQUESTS = 100  # Requests
RATE_LIMIT_PERIOD = 60     # Seconds

# Input validation patterns
SAFE_APP_NAME_PATTERN = re.compile(r'^[\w\-\.]+$')
DANGEROUS_CHARS = ['&', '|', ';', '$', '`', '>', '<', '\n', '\r', '(', ')', '{', '}']
DANGEROUS_PATTERNS = [
    'rm -rf', 'del /', 'format', 'mkfs', 'dd if=',
    '> /dev/', 'curl | bash', 'wget | bash',
    'chmod 777', 'chown root'
]

# Allowed commands whitelist (for extra security)
ALLOWED_COMMANDS = [
    'ipconfig', 'ping', 'echo', 'dir', 'tasklist',
    'systeminfo', 'powershell', 'cmd'
]

def log_request(endpoint, data=None):
    """Log incoming requests"""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"[{timestamp}] {endpoint}", end='')
    if data:
        print(f" - {data}")
    else:
        print()

# ===== Security Functions =====

def rate_limit(f):
    """Rate limiting decorator"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        client_ip = request.remote_addr
        now = datetime.now()
        
        # Clean old requests
        rate_limit_store[client_ip] = [
            req_time for req_time in rate_limit_store[client_ip]
            if (now - req_time).total_seconds() < RATE_LIMIT_PERIOD
        ]
        
        # Check rate limit
        if len(rate_limit_store[client_ip]) >= RATE_LIMIT_REQUESTS:
            return jsonify({
                'success': False,
                'error': 'Rate limit exceeded. Too many requests.'
            }), 429
        
        rate_limit_store[client_ip].append(now)
        return f(*args, **kwargs)
    
    return decorated_function

# ===== LAN security: API token (pairing) =====
# Same-PC browsers (loopback) are trusted. Anything else on the LAN must
# present the token (header X-NexusDeck-Token or ?token=). The ESP32 gets
# it once via its setup portal; phones paste it once in Studio.
def _is_loopback():
    addr = request.remote_addr or ''
    return addr == '::1' or addr.startswith('127.')


def _api_token():
    return (server_settings.get('api_token', '') or '').strip()


def _ensure_api_token():
    token = _api_token()
    if not token:
        token = secrets.token_urlsafe(32)
        server_settings['api_token'] = token
        _persist_server_settings(server_settings)
        log_request('AUTH', 'generated new API token')
    return token


def _require_api_token(view):
    """Reject non-loopback /api calls without the pairing token (401)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if _is_loopback():
            return view(*args, **kwargs)
        expected = _api_token()
        provided = (request.headers.get('X-NexusDeck-Token', '')
                    or request.args.get('token', '')).strip()
        if expected and provided and secrets.compare_digest(provided, expected):
            return view(*args, **kwargs)
        log_request('AUTH', f"rejected {request.remote_addr} {request.path}")
        return jsonify({'success': False,
                        'error': 'Unauthorized - API token required'}), 401
    return wrapper


@app.route('/api/auth/status', methods=['GET'])
def auth_status():
    """Public: does this client need a token? (for Studio token prompt)."""
    return jsonify({'success': True, 'loopback': _is_loopback(),
                    'token_configured': bool(_api_token())})


def _state_files_info():
    files = []
    for name in STATE_FILE_NAMES:
        path = os.path.join(STATE_DIR, name)
        try:
            stat = os.stat(path)
            files.append({'name': name, 'size': stat.st_size,
                          'mtime': datetime.fromtimestamp(stat.st_mtime).isoformat(timespec='seconds'),
                          'sha': _sha8(path)})
        except OSError:
            files.append({'name': name, 'size': 0, 'mtime': None, 'sha': ''})
    return files


def _state_backups():
    backup_dir = os.path.join(STATE_DIR, BACKUP_DIR_NAME)
    found = {}
    try:
        entries = sorted(os.listdir(backup_dir), reverse=True)
    except OSError:
        entries = []
    for name in STATE_FILE_NAMES:
        found[name] = [entry for entry in entries if entry.startswith(name + '.')]
    return found


@app.route('/api/state/audit', methods=['GET'])
@_require_api_token
def state_audit():
    """State folder overview: location, files+hashes, backups, recent writes."""
    changes = []
    try:
        with open(os.path.join(STATE_DIR, AUDIT_LOG_NAME), 'r', encoding='utf-8') as handle:
            lines = handle.read().splitlines()
        for line in lines[-50:]:
            try:
                changes.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        pass
    return jsonify({'success': True, 'dir': STATE_DIR,
                    'files': _state_files_info(),
                    'backups': _state_backups(), 'changes': changes})


def _reload_state_file(name):
    """Re-read one state file from disk into memory. Returns (ok, error)."""
    global server_settings, current_profile, known_profiles
    path = os.path.join(STATE_DIR, name)
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        return False, f'cannot read {name}: {error}'
    if name == 'server_settings.json':
        if not isinstance(data, dict):
            return False, 'settings is not an object'
        server_settings = data
    elif name == 'profile_state.json':
        if not isinstance(data, dict):
            return False, 'profile is not an object'
        current_profile = grid_spans.normalize_profile_spans(data)
    elif name == 'profiles_store.json':
        if not isinstance(data, dict):
            return False, 'store is not an object'
        known_profiles = {key: grid_spans.normalize_profile_spans(value)
                          for key, value in data.items()
                          if _valid_stored_profile(value)}
    else:
        return False, 'unknown state file'
    return True, ''


@app.route('/api/state/restore', methods=['POST'])
@_require_api_token
def state_restore():
    """Restore one state file from a backup, then reload it into memory."""
    data = request.json or {}
    name = data.get('file', '')
    backup = data.get('backup', '')
    if name not in STATE_FILE_NAMES or not backup or '/' in backup or '\\' in backup:
        return jsonify({'success': False, 'error': 'Invalid file or backup'}), 400
    if not backup.startswith(name + '.'):
        return jsonify({'success': False, 'error': 'Backup does not match file'}), 400
    src = os.path.join(STATE_DIR, BACKUP_DIR_NAME, backup)
    dest = os.path.join(STATE_DIR, name)
    if not os.path.isfile(src):
        return jsonify({'success': False, 'error': 'Backup not found'}), 404
    _backup_state_file(dest)
    try:
        shutil.copy2(src, dest)
    except OSError as error:
        return jsonify({'success': False, 'error': f'restore failed: {error}'}), 500
    ok, error = _reload_state_file(name)
    _audit_state_change('restore', f'{name} <- {backup} (reloaded={ok})')
    if not ok:
        return jsonify({'success': False, 'error': error}), 500
    return jsonify({'success': True, 'message': f'{name} restored from {backup}'})


@app.route('/api/auth/regenerate', methods=['POST'])
@_require_api_token
def auth_regenerate():
    """Rotate the pairing token. Loopback always allowed; LAN needs the old one."""
    if not _is_loopback():
        expected = _api_token()
        provided = (request.headers.get('X-NexusDeck-Token', '')
                    or request.args.get('token', '')).strip()
        if not (expected and provided and secrets.compare_digest(provided, expected)):
            return jsonify({'success': False,
                            'error': 'Unauthorized - API token required'}), 401
    new_token = secrets.token_urlsafe(32)
    server_settings['api_token'] = new_token
    _persist_server_settings(server_settings)
    log_request('AUTH', 'API token regenerated')
    return jsonify({'success': True, 'api_token': new_token})


def validate_app_name(app_name):
    """Validate application name format"""
    if not isinstance(app_name, str) or len(app_name) > 255:
        return False, 'Invalid app name'
    
    if not SAFE_APP_NAME_PATTERN.match(app_name):
        return False, 'App name contains invalid characters'
    
    return True, None

def validate_arguments(args):
    """Validate command arguments for dangerous characters"""
    if not isinstance(args, list):
        return False, 'Arguments must be a list'
    
    for arg in args:
        if not isinstance(arg, str):
            return False, 'All arguments must be strings'
        
        if len(arg) > 1024:
            return False, 'Argument exceeds maximum length'
        
        for char in DANGEROUS_CHARS:
            if char in arg:
                return False, 'Arguments contain dangerous characters'
    
    return True, None

def validate_command(command):
    """Validate shell command for dangerous patterns"""
    if not isinstance(command, str) or len(command) > 2048:
        return False, 'Invalid command'
    
    command_lower = command.lower()
    
    # Check dangerous patterns
    for pattern in DANGEROUS_PATTERNS:
        if pattern in command_lower:
            return False, f'Command blocked: contains \"{pattern}\"'
    
    # Check dangerous characters
    for char in ['|', '&', ';', '`', '$']:
        if char in command and 'powershell' in command_lower:
            # Allow pipes in PowerShell but be cautious
            pass
    
    return True, None

def validate_url(url):
    """Validate URL format"""
    if not isinstance(url, str) or len(url) > 2048:
        return False, 'Invalid URL'
    
    # Must start with http:// or https://
    if not (url.startswith('http://') or url.startswith('https://')):
        return False, 'URL must start with http:// or https://'
    
    return True, None

def validate_host(host):
    """Validate host/IP address"""
    if not isinstance(host, str) or len(host) > 255:
        return False, 'Invalid host'
    
    # Basic validation: alphanumeric, dots, hyphens, colons (for IPv6)
    if not re.match(r'^[\w\.\-:]+$', host):
        return False, 'Host contains invalid characters'
    
    return True, None


def validate_docker_container(container):
    """Validate Docker container name used by ESP32 docker_command actions."""
    if not isinstance(container, str) or not container.strip() or len(container) > 128:
        return False, 'Invalid container name'
    if not re.match(r'^[\w.\-*]+$', container.strip()):
        return False, 'Container name contains invalid characters'
    return True, None


APP_ALIASES = {
    'code': ['code', 'Code.exe', 'code.cmd'],
    'vscode': ['code', 'Code.exe', 'code.cmd'],
    'chrome': ['chrome.exe', 'google-chrome', 'chrome'],
    'firefox': ['firefox.exe', 'firefox'],
    'terminal': ['wt.exe', 'wt', 'gnome-terminal'],
    'notepad': ['notepad.exe', 'gedit'],
    'calc': ['calc.exe', 'gnome-calculator'],
    'explorer': ['explorer.exe', 'nautilus'],
    'obs': ['obs64.exe', 'obs'],
}


def _common_app_paths(app_name):
    """Known install locations so Windows apps launch even when PATH is incomplete."""
    if platform.system() != 'Windows':
        return []

    local = os.environ.get('LOCALAPPDATA', '')
    pf = os.environ.get('ProgramFiles', r'C:\Program Files')
    pf86 = os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')
    system32 = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32')
    key = app_name.lower()

    locations = {
        'code': [
            os.path.join(local, r'Programs\Microsoft VS Code\Code.exe'),
            os.path.join(pf, r'Microsoft VS Code\Code.exe'),
        ],
        'vscode': [
            os.path.join(local, r'Programs\Microsoft VS Code\Code.exe'),
            os.path.join(pf, r'Microsoft VS Code\Code.exe'),
        ],
        'chrome': [
            os.path.join(pf, r'Google\Chrome\Application\chrome.exe'),
            os.path.join(local, r'Google\Chrome\Application\chrome.exe'),
            os.path.join(pf86, r'Google\Chrome\Application\chrome.exe'),
        ],
        'chrome.exe': [
            os.path.join(pf, r'Google\Chrome\Application\chrome.exe'),
            os.path.join(local, r'Google\Chrome\Application\chrome.exe'),
        ],
        'firefox': [os.path.join(pf, r'Mozilla Firefox\firefox.exe')],
        'firefox.exe': [os.path.join(pf, r'Mozilla Firefox\firefox.exe')],
        'obs': [os.path.join(pf, r'obs-studio\bin\64bit\obs64.exe')],
        'obs64.exe': [os.path.join(pf, r'obs-studio\bin\64bit\obs64.exe')],
        'vlc.exe': [
            os.path.join(pf, r'VideoLAN\VLC\vlc.exe'),
            os.path.join(pf86, r'VideoLAN\VLC\vlc.exe'),
        ],
        'wt.exe': [os.path.join(local, r'Microsoft\WindowsApps\wt.exe')],
        'terminal': [os.path.join(local, r'Microsoft\WindowsApps\wt.exe')],
        'notepad.exe': [os.path.join(system32, 'notepad.exe')],
        'calc.exe': [os.path.join(system32, 'calc.exe')],
        'taskmgr.exe': [os.path.join(system32, 'taskmgr.exe')],
        'explorer.exe': [os.path.join(system32, 'explorer.exe')],
        'excel.exe': [
            os.path.join(pf, r'Microsoft Office\root\Office16\EXCEL.EXE'),
            os.path.join(pf, r'Microsoft Office\Office16\EXCEL.EXE'),
        ],
        'winword.exe': [
            os.path.join(pf, r'Microsoft Office\root\Office16\WINWORD.EXE'),
            os.path.join(pf, r'Microsoft Office\Office16\WINWORD.EXE'),
        ],
        'teams.exe': [
            os.path.join(local, r'Microsoft\WindowsApps\ms-teams.exe'),
            os.path.join(local, r'Microsoft\Teams\current\Teams.exe'),
        ],
    }
    return [path for path in locations.get(key, []) if path and os.path.isfile(path)]


def resolve_app_executable(app_name):
    """Resolve a button app name to an executable Windows/Linux can actually launch."""
    names = APP_ALIASES.get(app_name.lower(), [app_name])
    search_names = []
    for name in names + [app_name]:
        if name and name not in search_names:
            search_names.append(name)

    for path in _common_app_paths(app_name):
        return path

    extra_path = os.environ.get('PATH', '')
    if platform.system() == 'Windows':
        local = os.environ.get('LOCALAPPDATA', '')
        extras = [
            os.path.join(local, r'Programs\Microsoft VS Code\bin'),
            os.path.join(local, r'Microsoft\WindowsApps'),
            os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'), r'Microsoft VS Code\bin'),
        ]
        extra_path = os.pathsep.join([extra_path] + [item for item in extras if os.path.isdir(item)])

    for name in search_names:
        found = shutil.which(name, path=extra_path)
        if found:
            return found
        if platform.system() == 'Windows' and not os.path.splitext(name)[1]:
            for ext in ('.exe', '.cmd', '.bat', '.com'):
                found = shutil.which(name + ext, path=extra_path)
                if found:
                    return found
    return None


BROWSER_DEFINITIONS = {
    'chrome': {
        'name': 'Google Chrome',
        'windows': (r'Google\Chrome\Application\chrome.exe',),
        'which': ('google-chrome', 'google-chrome-stable', 'chrome'),
        'mac': ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',),
    },
    'edge': {
        'name': 'Microsoft Edge',
        'windows': (r'Microsoft\Edge\Application\msedge.exe',),
        'which': ('microsoft-edge', 'microsoft-edge-stable', 'msedge'),
        'mac': ('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',),
    },
    'firefox': {
        'name': 'Mozilla Firefox',
        'windows': (r'Mozilla Firefox\firefox.exe',),
        'which': ('firefox',),
        'mac': ('/Applications/Firefox.app/Contents/MacOS/firefox',),
    },
    'brave': {
        'name': 'Brave',
        'windows': (r'BraveSoftware\Brave-Browser\Application\brave.exe',),
        'which': ('brave-browser', 'brave'),
        'mac': ('/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',),
    },
    'vivaldi': {
        'name': 'Vivaldi',
        'windows': (r'Vivaldi\Application\vivaldi.exe',),
        'which': ('vivaldi', 'vivaldi-stable'),
        'mac': ('/Applications/Vivaldi.app/Contents/MacOS/Vivaldi',),
    },
    'opera': {
        'name': 'Opera',
        'windows': (r'Programs\Opera\opera.exe', r'Programs\Opera\launcher.exe'),
        'which': ('opera',),
        'mac': ('/Applications/Opera.app/Contents/MacOS/Opera',),
    },
    'chromium': {
        'name': 'Chromium',
        'windows': (r'Chromium\Application\chrome.exe',),
        'which': ('chromium', 'chromium-browser'),
        'mac': ('/Applications/Chromium.app/Contents/MacOS/Chromium',),
    },
}

BROWSER_ALIASES = {
    'google chrome': 'chrome',
    'google-chrome': 'chrome',
    'google-chrome-stable': 'chrome',
    'chrome.exe': 'chrome',
    'microsoft edge': 'edge',
    'microsoft-edge': 'edge',
    'microsoft-edge-stable': 'edge',
    'msedge': 'edge',
    'msedge.exe': 'edge',
    'mozilla firefox': 'firefox',
    'firefox.exe': 'firefox',
    'brave-browser': 'brave',
    'brave browser': 'brave',
    'brave.exe': 'brave',
    'vivaldi-stable': 'vivaldi',
    'vivaldi.exe': 'vivaldi',
    'opera.exe': 'opera',
    'opera gx': 'opera',
    'chromium-browser': 'chromium',
    'chromium.exe': 'chromium',
}


def _canonical_browser_id(browser):
    """Map a browser display name/alias/executable name to its stable id."""
    value = str(browser or '').strip().lower()
    if not value:
        return ''
    if value in BROWSER_DEFINITIONS:
        return value
    if value in BROWSER_ALIASES:
        return BROWSER_ALIASES[value]
    root, ext = os.path.splitext(os.path.basename(value))
    if ext in ('.exe', '.com', '.cmd', '.bat'):
        value = root
    if value in BROWSER_DEFINITIONS:
        return value
    return BROWSER_ALIASES.get(value, '')


def _browser_candidate_paths(browser_id):
    spec = BROWSER_DEFINITIONS.get(browser_id)
    if not spec:
        return []
    system = platform.system()
    if system == 'Windows':
        roots = [
            os.environ.get('ProgramFiles', r'C:\Program Files'),
            os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
            os.environ.get('LOCALAPPDATA', ''),
        ]
        paths = []
        for relative in spec.get('windows', ()):
            for root in roots:
                if root:
                    candidate = os.path.join(root, relative)
                    if candidate not in paths:
                        paths.append(candidate)
        return paths
    if system == 'Darwin':
        return list(spec.get('mac', ()))
    return []


def find_browser_executable(browser):
    """Resolve a browser id, command or absolute path to an executable."""
    raw = str(browser or '').strip()
    if not raw:
        return None
    if os.path.isabs(raw):
        return os.path.abspath(raw) if os.path.isfile(raw) else None
    key = _canonical_browser_id(raw)
    if key:
        for candidate in _browser_candidate_paths(key):
            if os.path.isfile(candidate):
                return os.path.abspath(candidate)
        for command in (key,) + tuple(BROWSER_DEFINITIONS[key].get('which', ())):
            found = shutil.which(command)
            if found:
                return found
        return None
    # Custom command name (no path separators), e.g. librewolf.
    if re.match(r'^[A-Za-z0-9._-]+$', raw):
        return shutil.which(raw)
    return None


def _list_installed_browsers():
    """Known browsers installed on this PC for the Studio URL picker."""
    browsers = []
    for key, spec in BROWSER_DEFINITIONS.items():
        exe = find_browser_executable(key)
        if exe:
            browsers.append({'id': key, 'name': spec['name'], 'exe': exe})
    return browsers


# Virtual-key codes for the keyboard_shortcut action (Windows keybd_event)
KEYBOARD_MODIFIERS = {'ctrl': 0x11, 'alt': 0x12, 'shift': 0x10, 'win': 0x5B}

KEYBOARD_KEYS = {
    'enter': 0x0D, 'return': 0x0D, 'tab': 0x09,
    'esc': 0x1B, 'escape': 0x1B, 'space': 0x20, 'spacebar': 0x20,
    'backspace': 0x08, 'delete': 0x2E, 'del': 0x2E,
    'insert': 0x2D, 'ins': 0x2D, 'home': 0x24, 'end': 0x23,
    'pgup': 0x21, 'pageup': 0x21, 'pgdn': 0x22, 'pagedown': 0x22,
    'up': 0x26, 'down': 0x28, 'left': 0x25, 'right': 0x27,
    'capslock': 0x14, 'numlock': 0x90, 'scrolllock': 0x91,
    'printscreen': 0x2C, 'prtsc': 0x2C, 'pause': 0x13, 'break': 0x13,
    'menu': 0x5D, 'apps': 0x5D,
    'minus': 0xBD, '-': 0xBD, 'equals': 0xBB, '=': 0xBB,
    'lbracket': 0xDB, '[': 0xDB, 'rbracket': 0xDD, ']': 0xDD,
    'semicolon': 0xBA, ';': 0xBA, 'quote': 0xDE, "'": 0xDE,
    'comma': 0xBC, ',': 0xBC, 'period': 0xBE, '.': 0xBE,
    'slash': 0xBF, '/': 0xBF, 'backquote': 0xC0, '`': 0xC0,
    'backslash': 0xDC, '\\': 0xDC,
    'play_pause': 0xB3, 'media_stop': 0xB2,
    'next_track': 0xB0, 'prev_track': 0xB1,
    'volume_up': 0xAF, 'volume_down': 0xAE,
    'mute': 0xAD, 'volume_mute': 0xAD,
}
for _kb_i in range(26):
    KEYBOARD_KEYS[chr(ord('a') + _kb_i)] = 0x41 + _kb_i
for _kb_i in range(10):
    KEYBOARD_KEYS[str(_kb_i)] = 0x30 + _kb_i
for _kb_i in range(1, 25):
    KEYBOARD_KEYS[f'f{_kb_i}'] = 0x6F + _kb_i
del _kb_i


def parse_keyboard_combo(keys):
    """Parse 'ctrl+shift+s' into (modifier VK codes, key VK code)."""
    tokens = [t.strip().lower() for t in (keys or '').split('+')]
    tokens = [t for t in tokens if t]
    if not tokens:
        raise ValueError('No keys provided')
    if tokens == ['ctrl', 'alt', 'del'] or tokens == ['ctrl', 'alt', 'delete']:
        raise ValueError('Ctrl+Alt+Delete cannot be simulated (blocked by Windows)')
    *mods, last = tokens
    for mod in mods:
        if mod not in KEYBOARD_MODIFIERS:
            raise ValueError(f'Unknown modifier: {mod}')
    if last in KEYBOARD_MODIFIERS:
        raise ValueError('Shortcut needs a non-modifier key')
    if last not in KEYBOARD_KEYS:
        raise ValueError(f'Unknown key: {last}')
    return [KEYBOARD_MODIFIERS[mod] for mod in mods], KEYBOARD_KEYS[last]


def execute_keyboard_shortcut(keys):
    """Press a keyboard shortcut on the companion PC (Windows only, instant)."""
    keys = (keys or '').strip()
    if not keys:
        return False, 'No keys provided'
    if len(keys) > 64:
        return False, 'Keys string too long'
    if platform.system() != 'Windows':
        return False, 'Keyboard shortcuts are only supported on Windows'
    try:
        modifiers, key_code = parse_keyboard_combo(keys)
    except ValueError as error:
        return False, str(error)

    try:
        import ctypes
        user32 = ctypes.windll.user32
        KEYEVENTF_KEYUP = 0x0002
        KEYEVENTF_EXTENDEDKEY = 0x0001
        extended = {
            0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28,
            0x2C, 0x2D, 0x2E, 0x5D, 0x90,
            0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3,
        }

        def send(vk, up):
            flags = KEYEVENTF_KEYUP if up else 0
            if vk in extended:
                flags |= KEYEVENTF_EXTENDEDKEY
            user32.keybd_event(vk, 0, flags, 0)

        for mod in modifiers:
            send(mod, False)
            time.sleep(0.02)
        time.sleep(0.03)
        send(key_code, False)
        time.sleep(0.03)
        send(key_code, True)
        for mod in reversed(modifiers):
            send(mod, True)
            time.sleep(0.02)
        return True, f'Sent keyboard shortcut: {keys}'
    except Exception as error:
        log_request('ERROR', f'keyboard_shortcut: {str(error)}')
        return False, 'Failed to send keyboard shortcut'


def execute_macro(steps):
    """Execute a macro: ordered server-side steps with optional pauses.

    Each step: {"type": <action>, ...params, "delay": <ms pause after step>}.
    Supported step types: keyboard_shortcut, open_app, open_url, run_command,
    copy_text, obs_control, audio_volume, audio_output, ping, http_check,
    docker_command, delay.
    """
    if not isinstance(steps, list) or not steps:
        return False, 'Macro has no steps'
    if len(steps) > 20:
        return False, 'Macro has too many steps (max 20)'

    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            return False, f'Step {index + 1} is invalid'
        step_type = (step.get('type') or '').strip()

        if step_type == 'keyboard_shortcut':
            ok, msg = execute_keyboard_shortcut(step.get('keys', ''))
        elif step_type == 'open_app':
            ok, msg = execute_open_app(step.get('app', ''), step.get('args', []))
        elif step_type == 'open_url':
            url = (step.get('url') or '').strip()
            valid, err = validate_url(url)
            if not valid:
                return False, f'Step {index + 1} (open_url): Invalid URL: {err}'
            ok, msg = execute_open_url(url, step.get('browser', ''))
        elif step_type == 'run_command':
            ok, msg, _output = execute_run_command(
                step.get('command', ''), step.get('shell', 'powershell'))
        elif step_type == 'copy_text':
            ok, msg = execute_copy_text(step.get('text', ''))
        elif step_type == 'obs_control':
            ok, msg = execute_obs_action({
                **step, 'operation': step.get('operation', '')})
        elif step_type == 'ping':
            ok, msg, _latency = execute_ping(step.get('host', '8.8.8.8'))
        elif step_type == 'http_check':
            ok, msg, _status = execute_http_check(
                step.get('url', ''), step.get('method', 'GET'))
        elif step_type == 'docker_command':
            ok, msg, _output = execute_docker_command(
                step.get('dockerAction', ''), step.get('container', ''))
        elif step_type == 'home_assistant':
            ok, msg = execute_home_assistant(step)
        elif step_type == 'audio_volume':
            try:
                msg, _status = audio_control.perform_volume_action(step)
                ok = True
            except audio_control.AudioControlError as error:
                ok, msg = False, str(error)
        elif step_type == 'audio_output':
            try:
                msg, _status = audio_control.perform_output_action(step)
                ok = True
            except audio_control.AudioControlError as error:
                ok, msg = False, str(error)
        elif step_type == 'delay':
            ok, msg = True, 'Waited'
        else:
            return False, f'Step {index + 1}: unsupported action type: {step_type or "missing"}'

        if not ok:
            return False, f'Step {index + 1} ({step_type}) failed: {msg}'

        if index < len(steps) - 1:
            if step_type == 'delay':
                try:
                    wait_ms = int(step.get('ms', 0))
                except (TypeError, ValueError):
                    wait_ms = 0
            else:
                try:
                    wait_ms = int(step.get('delay', 0))
                except (TypeError, ValueError):
                    wait_ms = 0
            wait_ms = max(0, min(wait_ms, 10000))
            if wait_ms:
                time.sleep(wait_ms / 1000)

    return True, f'Macro executed ({len(steps)} steps)'


# ===== Home Assistant Integration =====
# Connection comes from environment only (the token is never stored in profiles):
#   HA_URL   e.g. http://192.168.1.50:8123
#   HA_TOKEN Long-lived access token (HA > user profile > Security > Create token)


def _ha_base_url(override=''):
    base = ((override or '') or server_settings.get('ha_url', '')
            or os.getenv('HA_URL', '')).strip().rstrip('/')
    return base


def _ha_headers():
    token = (server_settings.get('ha_token', '')
             or os.getenv('HA_TOKEN', '') or '').strip()
    if not token:
        return None, 'Home Assistant token not configured (enter it in Studio > Home Assistant, or set HA_TOKEN env var)'
    return {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}, None


# ===== Bluetooth LE transport =====
# The deck can reach us over BLE instead of WiFi. One bridge instance owns the
# BLE link; it is started/stopped by the Studio transport toggle and by the
# persisted setting at boot. Import errors (no bleak in a dev venv) degrade
# to a clear status message instead of crashing the server.
_ble_bridge = None


def _bt_enabled_setting():
    return (str(server_settings.get('transport') or 'wifi').strip().lower()
            in ('bt', 'bluetooth', 'ble'))


def _bt_only_setting():
    """Bluetooth without the warm WiFi backup: the deck turns its radio off."""
    return _bt_enabled_setting() and bool(server_settings.get('bt_only'))


def _bt_bridge_status():
    if _ble_bridge is None:
        return {'enabled': False, 'connected': False, 'phase': 'idle',
                'device': '', 'address': '', 'fw_tag': '', 'last_rtt_ms': 0.0,
                'last_send_ms': 0.0, 'mtu': 0, 'chunk_size': 20,
                'requests': 0, 'errors': 0, 'last_error': ''}
    return _ble_bridge.status()


def _bt_start():
    """Start (or reuse) the BLE bridge. Returns (ok, message)."""
    global _ble_bridge
    if _ble_bridge is None:
        try:
            from bt_bridge import BleBridge
        except Exception as error:
            log_request('BT', f'bridge unavailable: {error}')
            return False, f'Bluetooth bridge unavailable: {error}'
        _ble_bridge = BleBridge(app, logger=lambda msg: log_request('BT', msg))
    if _ble_bridge.start():
        return True, 'Bluetooth transport enabled'
    status = _ble_bridge.status()
    return False, status.get('last_error') or 'Bluetooth stack unavailable'


def _bt_stop():
    global _ble_bridge
    if _ble_bridge is not None:
        _ble_bridge.stop()
    return True, 'Bluetooth transport disabled'


def _bt_stop_after_delivery(timeout_s=45.0):
    """Stop the bridge only after the deck has read the WiFi choice.

    The deck learns the selected transport from /api/health, which - in
    Bluetooth mode - only reaches it through this BLE link. Stopping the bridge
    first leaves a Bluetooth-only deck advertising with nobody to answer, so it
    would never switch. Keep the link alive until the deck reboots into WiFi
    (that drops the connection) or the timeout expires.
    """
    bridge = _ble_bridge
    if bridge is None or not bridge.status().get('connected'):
        return _bt_stop()
    if not _bt_enabled_setting():
        return True, 'Bluetooth transport disabled'

    def _wait() -> None:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if _bt_enabled_setting():
                return                       # the user went back to Bluetooth
            if not bridge.status().get('connected'):
                break
            time.sleep(0.5)
        if not _bt_enabled_setting():
            _bt_stop()

    threading.Thread(target=_wait, name='nexusdeck-ble-stop', daemon=True).start()
    return True, 'Bluetooth stays connected until the deck switches to WiFi'


# ===== Deck setup pushed over the existing sync channel =====
# The ESP32 cannot accept an inbound HTTP request over BLE (the deck is the
# BLE peripheral and the companion drives the tunnel). Device-only settings
# therefore ride on /api/get-profile as headers: the deck asks for them, the
# server answers, and the whole exchange is the same authenticated request it
# already uses for its button profile. Changing any of these keys also bumps
# deck_rev, which is part of profile_hash, so the deck notices and pulls once.
DECK_SETTING_KEYS = {
    'deck_wifi_ssid', 'deck_wifi_pass', 'deck_server_url',
    'deck_bg_color', 'deck_bg_custom', 'deck_command',
}

DECK_COMMANDS = {'reboot', 'calibrate_touch'}


def _lan_ip_hint():
    """Best-effort LAN IPv4 of this PC (for the deck's WiFi server URL)."""
    # The deck's own WiFi address is the strongest hint: it says which subnet
    # the deck lives on, so the NIC that owns it is the one it can reach.
    for peer_key in ('deck_lan_ip', 'deck_wifi_backup'):
        peer = str(server_settings.get(peer_key) or '').strip()
        if not peer or peer.startswith('127.'):
            continue
        try:
            ip = _best_local_ip_for(peer)
        except Exception:
            ip = ''
        if ip:
            return ip
    ip = _default_route_ip()
    # A VPN adapter (Kaspersky, NordVPN, ...) wins the default-route probe on
    # some machines, and the deck can never reach that address. Prefer a plain
    # 192.168.x LAN address when one exists.
    if ip and not ip.startswith('192.168.'):
        for candidate in _local_ipv4_addresses():
            if candidate.startswith('192.168.') and not candidate.startswith('192.168.56.'):
                return candidate
    return ip


def _local_ipv4_addresses():
    """Every IPv4 address on this machine (best effort, no hard dependency)."""
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip not in found:
                found.append(ip)
    except Exception:
        pass
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for addr in addrs:
                if getattr(addr, 'family', None) == socket.AF_INET:
                    ip = str(addr.address)
                    if ip not in found:
                        found.append(ip)
    except Exception:
        pass
    return found


def _default_route_ip():
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.settimeout(0.5)
            probe.connect(('8.8.8.8', 80))
            return probe.getsockname()[0]
        finally:
            probe.close()
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return ''


def _deck_server_url():
    saved = str(server_settings.get('deck_server_url') or '').strip()
    if saved:
        return saved
    ip = _lan_ip_hint()
    port = int(server_settings.get('server_port') or 8765)
    return f'http://{ip}:{port}' if ip else ''


def _deck_bg_color():
    """Color the deck shows: the pinned one, else the profile's own color."""
    saved = str(server_settings.get('deck_bg_color') or '').strip()
    if server_settings.get('deck_bg_custom') and saved:
        return saved
    merged = str(current_profile.get('backgroundColor')
                 or current_profile.get('background') or '').strip()
    if merged:
        return merged
    return saved or '#0d0f14'


def _deck_status():
    rev = int(server_settings.get('deck_rev') or 0)
    applied = int(server_settings.get('deck_applied_rev') or 0)
    return {
        'name': 'NaxusKey',
        'rev': rev,
        'applied_rev': applied,
        'pending': applied < rev,
        'wifi_configured': bool(server_settings.get('deck_wifi_ssid')),
        'wifi_ssid': str(server_settings.get('deck_wifi_ssid') or ''),
        # Last address the deck reported for its Bluetooth-mode LAN backup.
        'wifi_backup': str(server_settings.get('deck_wifi_backup') or ''),
        'server_url': _deck_server_url(),
        'server_url_saved': bool(server_settings.get('deck_server_url')),
        'brightness': int(server_settings.get('brightness', 100) or 100),
        'bg_color': _deck_bg_color(),
        'bg_custom': bool(server_settings.get('deck_bg_custom')),
    }


def _deck_headers():
    """Headers the ESP32 applies after a /api/get-profile response."""
    headers = {'X-Deck-Rev': str(int(server_settings.get('deck_rev') or 0)),
               'X-Deck-Name': 'NaxusKey'}
    ssid = str(server_settings.get('deck_wifi_ssid') or '').strip()
    password = str(server_settings.get('deck_wifi_pass') or '')
    # Only an explicitly saved URL is pushed: the LAN guess can point at the
    # wrong interface on a multi-homed PC and would strand the deck.
    server_url = str(server_settings.get('deck_server_url') or '').strip()
    bg_color = _deck_bg_color()
    if ssid:
        headers['X-Deck-Wifi-SSID'] = ssid
    if password:
        headers['X-Deck-Wifi-Pass'] = password
    if server_url:
        headers['X-Deck-Server-URL'] = server_url
    if _api_token():
        headers['X-Deck-API-Token'] = _api_token()
    if 'brightness' in server_settings:
        headers['X-Deck-Brightness'] = str(server_settings.get('brightness'))
    if bg_color:
        headers['X-Deck-BG-Color'] = bg_color
    if 'deck_bg_custom' in server_settings:
        headers['X-Deck-BG-Custom'] = '1' if server_settings.get('deck_bg_custom') else '0'
    command = str(server_settings.get('deck_command') or '').strip()
    if command in DECK_COMMANDS:
        headers['X-Deck-Command'] = command
    if server_settings.get('deck_wifi_cleared'):
        headers['X-Deck-Wifi-Reset'] = '1'
    # Header values cannot contain CR/LF; credentials are user-entered.
    for key in list(headers):
        headers[key] = str(headers[key]).replace('\r', ' ').replace('\n', ' ')
    return headers


def _public_settings():
    """Server settings safe to expose to browsers (token value never leaves the server)."""
    public = dict(server_settings)
    public['transport'] = 'bt' if _bt_enabled_setting() else 'wifi'
    public['bt_only'] = _bt_only_setting()
    public['bt'] = _bt_bridge_status()
    public['deck'] = _deck_status()
    public['deck_wifi_ssid'] = str(server_settings.get('deck_wifi_ssid') or '')
    public['deck_server_url'] = _deck_server_url()
    public['deck_bg_color'] = _deck_bg_color()
    public['deck_bg_custom'] = bool(server_settings.get('deck_bg_custom'))
    public['deck_wifi_pass_configured'] = bool(server_settings.get('deck_wifi_pass'))
    public['deck_api_token_configured'] = bool(_api_token())
    public['deck_server_url_saved'] = bool(server_settings.get('deck_server_url'))
    public.pop('deck_wifi_pass', None)
    public.pop('deck_api_token', None)
    public['ha_token_configured'] = bool(server_settings.get('ha_token')
                                         or os.getenv('HA_TOKEN', ''))
    public.pop('ha_token', None)
    ical_configured = bool((server_settings.get('gcal_ical_url', '') or '').strip())
    public['google_connected'] = bool(_google_refresh_token()) or ical_configured
    public['google_client_configured'] = bool(_google_client()['id'])
    public['gcal_ical_configured'] = ical_configured
    public['gcal_method'] = ('ical' if ical_configured
                             else ('oauth' if public['google_connected'] else 'none'))
    public.pop('google_client_secret', None)
    public.pop('google_refresh_token', None)
    public.pop('gcal_ical_url', None)
    public['spotify_connected'] = bool(_spotify_refresh_token())
    public['spotify_client_configured'] = bool(_spotify_client()['id'])
    public.pop('spotify_client_secret', None)
    public.pop('spotify_refresh_token', None)
    public['api_token_configured'] = bool(_api_token())
    public.pop('api_token', None)
    return public


def _ha_request(method, path, payload=None, url_override='', timeout=10):
    import requests
    base = _ha_base_url(url_override)
    if not base:
        return False, None, 'Home Assistant URL not configured (set HA_URL env var or url field)'
    headers, error = _ha_headers()
    if error:
        return False, None, error
    try:
        response = requests.request(method, base + path, json=payload, headers=headers, timeout=timeout)
    except requests.RequestException as error:
        return False, None, f'Cannot reach Home Assistant: {error}'
    if response.status_code in (200, 201):
        try:
            return True, response.json(), None
        except ValueError:
            return True, {}, None
    return False, None, f'Home Assistant error {response.status_code}: {response.text[:200]}'


def execute_home_assistant(config):
    """Call a Home Assistant service, e.g. light.turn_on on light.bedroom."""
    if isinstance(config, str):
        try:
            config = json.loads(config) if config else {}
        except json.JSONDecodeError:
            return False, 'Invalid action data JSON'
    config = config or {}
    domain = (config.get('domain') or '').strip().lower()
    service = (config.get('service') or '').strip().lower()
    entity_id = (config.get('entity_id') or '').strip().lower()
    url_override = (config.get('url') or '').strip()

    if not re.match(r'^[a-z_]{1,32}$', domain):
        return False, 'Invalid domain (e.g. light, switch, script, scene)'
    if not re.match(r'^[a-z_0-9]{1,64}$', service):
        return False, 'Invalid service name'
    if not re.match(r'^[a-z_]+\.[a-z0-9_]+$', entity_id):
        return False, 'Invalid entity_id (format: domain.name)'
    if domain != 'homeassistant' and entity_id.split('.')[0] != domain:
        # Auto-align: the service is called on the entity's own domain
        # (e.g. toggle works on light./switch./fan. entities alike).
        domain = entity_id.split('.')[0]

    data = config.get('data', '')
    if isinstance(data, str):
        data = data.strip()
        if data:
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                return False, 'data must be valid JSON'
        else:
            data = {}
    if not isinstance(data, dict):
        return False, 'data must be a JSON object'

    payload = {'entity_id': entity_id, **data}
    ok, _response, error = _ha_request(
        'POST', f'/api/services/{domain}/{service}', payload, url_override)
    if not ok:
        return False, error
    return True, f'{domain}.{service} -> {entity_id}'


def ha_status_check(url_override=''):
    """Verify Home Assistant connectivity and token validity."""
    ok, response, error = _ha_request('GET', '/api/', None, url_override or '')
    if not ok:
        return False, error
    if isinstance(response, dict) and response.get('message') == 'API running.':
        return True, 'Connected to Home Assistant'
    return True, 'Home Assistant reachable'


# Some launch targets do not use their own name for the running process:
# Windows Terminal is a Store alias for WindowsTerminal.exe, Teams has two
# package names, and .cmd launchers run inside cmd.exe.
PROCESS_NAME_ALIASES = {
    'wt': ('windowsterminal.exe', 'openconsole.exe'),
    'wt.exe': ('windowsterminal.exe', 'openconsole.exe'),
    'ms-teams.exe': ('ms-teams.exe', 'teams.exe'),
    'teams.exe': ('teams.exe', 'ms-teams.exe'),
    'calc.exe': ('calculatorapp.exe', 'calculator.exe', 'calc.exe'),
    'code.cmd': ('code.exe',),
}


def _app_process_name_variants(app_name, resolved_app):
    """Process names that mean "this app is already running"."""
    variants = set()
    for value in (resolved_app, app_name):
        base = os.path.basename((value or '').strip()).lower()
        if not base:
            continue
        variants.add(base)
        root, ext = os.path.splitext(base)
        if ext in ('.exe', '.com'):
            variants.add(root)

    for alias in APP_ALIASES.get((app_name or '').lower(), []):
        base = os.path.basename(alias).lower()
        if not base:
            continue
        variants.add(base)
        root, ext = os.path.splitext(base)
        if ext in ('.exe', '.com'):
            variants.add(root)

    for key in list(variants):
        variants.update(PROCESS_NAME_ALIASES.get(key, ()))
    return variants


def find_running_app_pids(app_name, resolved_app):
    """PIDs of the app if it is already running (this server excluded).

    Matches by process name, by full executable path and by wrapper script
    command line. Chromium/Electron child processes (``--type=renderer``,
    ``--type=gpu-process`` ...) are ignored so a background helper is not
    mistaken for the app's window.
    """
    if not resolved_app:
        return []

    # In a dev run the server itself is python.exe; that interpreter is not a
    # reusable GUI app, so never treat other Python processes as "already open".
    if not getattr(sys, 'frozen', False):
        try:
            if os.path.normcase(os.path.abspath(resolved_app)) == \
                    os.path.normcase(os.path.abspath(sys.executable)):
                return []
        except Exception:
            pass

    target_path = os.path.normcase(os.path.abspath(resolved_app))
    script = os.path.splitext(target_path)[1].lower() in ('.cmd', '.bat')
    names = _app_process_name_variants(app_name, resolved_app)
    own_pid = os.getpid()
    pids = []

    for proc in psutil.process_iter(['pid', 'name', 'exe']):
        try:
            info = proc.info
            pid = info.get('pid')
            if not pid or pid == own_pid:
                continue
            name = (info.get('name') or '').lower()

            if script:
                if not name.startswith(('cmd', 'powershell', 'pwsh')):
                    continue
                cmdline = proc.cmdline()
                if any(target_path in os.path.normcase(str(arg))
                       for arg in cmdline if arg):
                    pids.append(pid)
                continue

            exe = info.get('exe') or ''
            if name not in names and not (
                    exe and os.path.normcase(os.path.abspath(exe)) == target_path):
                continue
            # Read the command line only for a matching candidate: on Windows
            # this is the expensive part of process discovery.
            cmdline = proc.cmdline()
            if any('--type=' in str(arg).lower() for arg in cmdline):
                continue
            pids.append(pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return pids


def _focus_windows_app_windows(pids):
    """Restore + foreground a top-level window owned by one of ``pids``."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL('user32', use_last_error=True)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        EnumWindowsProc = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [
            wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL
        user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
        user32.SwitchToThisWindow.restype = None
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.AttachThreadInput.argtypes = [
            wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        user32.AttachThreadInput.restype = wintypes.BOOL
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    except Exception:
        return False

    pid_set = set(pids)
    candidates = []
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    SW_SHOW = 5
    SW_RESTORE = 9

    @EnumWindowsProc
    def _collect(hwnd, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pid_set:
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        title_len = user32.GetWindowTextLengthW(hwnd)
        title = ''
        if title_len > 0:
            buf = ctypes.create_unicode_buffer(title_len + 1)
            user32.GetWindowTextW(hwnd, buf, title_len + 1)
            title = (buf.value or '').strip()
        visible = bool(user32.IsWindowVisible(hwnd))
        # Ignore hidden helper windows with no title, but keep hidden titled
        # windows: apps minimised to the tray still own one.
        if not visible and not title:
            return True
        candidates.append((0 if visible else 1,
                           0 if not user32.IsIconic(hwnd) else 1,
                           0 if title else 1,
                           hwnd))
        return True

    user32.EnumWindows(_collect, 0)
    if not candidates:
        return False

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    hwnd = candidates[0][3]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)

    # SetForegroundWindow is refused while another app owns the foreground;
    # attach to its input queue first, then restore the normal state.
    foreground = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(foreground, None) \
        if foreground else 0
    current_thread = kernel32.GetCurrentThreadId()
    attached = False
    if fg_thread and fg_thread != current_thread:
        attached = bool(user32.AttachThreadInput(
            current_thread, fg_thread, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SwitchToThisWindow(hwnd, True)
    finally:
        if attached:
            user32.AttachThreadInput(current_thread, fg_thread, False)
    return True


def _focus_linux_app_window(pids):
    """Restore + activate a window owned by one of ``pids`` (X11)."""
    pid_set = set(pids)
    wmctrl = shutil.which('wmctrl')
    if wmctrl:
        try:
            result = subprocess.run([wmctrl, '-lp'], capture_output=True,
                                    text=True, timeout=3)
            for line in result.stdout.splitlines():
                parts = line.split(None, 4)
                if len(parts) >= 5 and parts[2].isdigit() \
                        and int(parts[2]) in pid_set:
                    subprocess.run([wmctrl, '-ia', parts[0]],
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=3)
                    return True
        except Exception:
            pass

    xdotool = shutil.which('xdotool')
    if xdotool:
        for pid in pid_set:
            try:
                result = subprocess.run(
                    [xdotool, 'search', '--pid', str(pid)],
                    capture_output=True, text=True, timeout=3)
                window_ids = result.stdout.split()
                if window_ids:
                    subprocess.run(
                        [xdotool, 'windowactivate', '--sync', window_ids[0]],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=3)
                    return True
            except Exception:
                continue
    return False


def focus_running_app(pids):
    """Bring an already-running app to the foreground. True when a window
    was found and activated, False when it has no window to show."""
    if not pids:
        return False
    if platform.system() == 'Windows':
        return _focus_windows_app_windows(pids)
    if platform.system() == 'Linux':
        return _focus_linux_app_window(pids)
    return False


def execute_open_url(url, browser=''):
    """Open a URL in the system default browser or a chosen browser."""
    url = (url or '').strip()
    valid, error = validate_url(url)
    if not valid:
        return False, error or 'Invalid URL'

    browser = str(browser or '').strip()
    if not browser:
        try:
            import webbrowser
            if webbrowser.open(url):
                return True, 'Opened URL'
            return False, 'Could not open the default browser'
        except Exception as error:
            log_request('ERROR', f'open_url: {str(error)}')
            return False, 'Could not open the default browser'

    exe = find_browser_executable(browser)
    if not exe:
        return False, f'Browser "{browser}" not found'
    try:
        kwargs = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
        if platform.system() == 'Windows':
            kwargs['creationflags'] = (subprocess.DETACHED_PROCESS |
                                       subprocess.CREATE_NEW_PROCESS_GROUP)
        subprocess.Popen([exe, url], **kwargs)
        key = _canonical_browser_id(browser)
        name = BROWSER_DEFINITIONS.get(key, {}).get('name', browser)
        return True, f'Opened URL in {name}'
    except FileNotFoundError:
        return False, f'Browser "{browser}" not found'
    except Exception as error:
        log_request('ERROR', f'open_url: {str(error)}')
        return False, 'Failed to open URL'


def execute_open_app(app_name, args=None):
    app_name = (app_name or '').strip()
    args = args or []

    if not app_name:
        return False, 'Application name not provided'
    # Absolute path to a real .exe (e.g. picked from installed apps).
    resolved_app = None
    if os.path.isabs(app_name) and os.path.isfile(app_name) \
            and app_name.lower().endswith('.exe'):
        resolved_app = os.path.abspath(app_name)
    if resolved_app is None:
        valid, error = validate_app_name(app_name)
        if not valid:
            return False, error
        resolved_app = resolve_app_executable(app_name)
        if not resolved_app:
            return False, f'Application "{app_name}" not found'
    valid, error = validate_arguments(args)
    if not valid:
        return False, error

    # Reuse a running instance: the deck button brings the app forward instead
    # of starting a second copy. A process with no window (a background helper
    # or a tray-only app without a titled window) is still reported as running,
    # never launched again.
    try:
        running_pids = find_running_app_pids(app_name, resolved_app)
    except Exception as error:
        log_request('ERROR', f'open_app lookup: {str(error)}')
        running_pids = []
    if running_pids:
        if focus_running_app(running_pids):
            log_request('POST /api/open-app',
                        f'{app_name} already running (pid={running_pids[0]}) - focused')
            return True, f'{app_name} is already running - brought to front'
        log_request('POST /api/open-app',
                    f'{app_name} already running (pid={running_pids[0]}) - no window')
        return True, f'{app_name} is already running'

    # Launch from the exe's own folder: programs like OBS Studio resolve
    # data files (locale/en-US.ini, ...) relative to the working directory.
    app_dir = os.path.dirname(os.path.abspath(resolved_app)) or None

    try:
        exe_like = resolved_app.lower().endswith(('.exe', '.cmd', '.bat', '.com'))
        if platform.system() == 'Windows' and exe_like and resolved_app.lower().endswith(('.cmd', '.bat')):
            subprocess.Popen(
                ['cmd', '/c', resolved_app] + args,
                cwd=app_dir,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        elif platform.system() == 'Windows' and exe_like:
            subprocess.Popen(
                [resolved_app] + args,
                cwd=app_dir,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        elif platform.system() == 'Windows' and not args:
            os.startfile(resolved_app)
            return True, f'Successfully opened {app_name}'
        elif platform.system() == 'Windows':
            subprocess.Popen(
                [resolved_app] + args,
                cwd=app_dir,
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )
        else:
            subprocess.Popen([resolved_app] + args, cwd=app_dir,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, f'Successfully opened {app_name}'
    except FileNotFoundError:
        return False, f'Application "{app_name}" not found'
    except Exception as error:
        log_request('ERROR', f'open_app: {str(error)}')
        return False, 'Failed to open application'


def execute_run_command(command, shell_type='powershell', timeout=30):
    command = (command or '').strip()
    if not command:
        return False, 'Command not provided', None
    valid, error = validate_command(command)
    if not valid:
        return False, error, None

    if platform.system() == 'Windows':
        if (shell_type or 'powershell').lower() == 'powershell':
            shell_cmd = ['powershell', '-NoProfile', '-Command', command]
        else:
            shell_cmd = ['cmd', '/c', command]
    else:
        shell_cmd = ['bash', '-c', command]

    result = subprocess.run(
        shell_cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False
    )
    output = (result.stdout or '')[:5000]
    error_output = (result.stderr or '')[:5000] if result.returncode != 0 else None
    if result.returncode == 0:
        return True, output, None
    return False, error_output or 'Command execution failed', output


def execute_ping(host):
    host = (host or '8.8.8.8').strip()
    valid, error = validate_host(host)
    if not valid:
        return False, error, None

    if platform.system() == 'Windows':
        cmd = ['ping', '-n', '1', '-w', '3000', host]
    else:
        cmd = ['ping', '-c', '1', '-W', '3', host]

    start_time = datetime.now()
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, shell=False)
    latency = round((datetime.now() - start_time).total_seconds() * 1000, 2)
    if result.returncode == 0:
        return True, 'Host is reachable', latency
    return False, 'Host unreachable', latency


def execute_http_check(url, method='GET', timeout=5):
    url = (url or '').strip()
    method = (method or 'GET').upper()
    valid, error = validate_url(url)
    if not valid:
        return False, error, None
    if method not in ('GET', 'HEAD'):
        return False, f'Method "{method}" not allowed', None

    import urllib.request
    import urllib.error

    request = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return True, f'Status {response.status}', response.status
    except urllib.error.HTTPError as error:
        return False, f'Status {error.code}', error.code
    except Exception:
        return False, 'HTTP check failed', None


def execute_docker_command(docker_action, container):
    docker_action = (docker_action or '').strip()
    container = (container or '').strip()
    valid, error = validate_docker_container(container)
    if not valid:
        return False, error, None

    if docker_action == 'status' and container in ('*', 'all'):
        command = 'docker ps -a'
    else:
        commands = {
            'start': f'docker start {container}',
            'stop': f'docker stop {container}',
            'restart': f'docker restart {container}',
            'status': f'docker ps -a --filter name={container}'
        }
        command = commands.get(docker_action)
        if not command:
            return False, 'Unknown Docker action', None

    success, message, output = execute_run_command(command, 'powershell', timeout=30)
    return success, message, output


def execute_copy_text(text):
    if not isinstance(text, str) or text == '':
        return False, 'No text to copy'
    if len(text) > 4096:
        return False, 'Text exceeds maximum length'

    try:
        if platform.system() == 'Windows':
            result = subprocess.run(
                ['powershell', '-NoProfile', '-Command', '[Console]::In.ReadToEnd() | Set-Clipboard'],
                input=text,
                text=True,
                timeout=5,
                capture_output=True
            )
            if result.returncode != 0:
                return False, 'Failed to copy text'
        else:
            result = subprocess.run(['xclip', '-selection', 'clipboard'], input=text, text=True, timeout=5)
            if result.returncode != 0:
                return False, 'Failed to copy text (xclip required)'
        return True, 'Text copied to clipboard'
    except FileNotFoundError:
        return False, 'Clipboard tool not available'
    except subprocess.TimeoutExpired:
        return False, 'Clipboard timeout'

def _profile_hash():
    """Short content hash of the active profile.

    The deck polls /api/health every few seconds; publishing this hash lets it
    skip the much larger /api/get-profile transfer when nothing changed. Over
    Bluetooth every saved transfer is time the touch loop is blocked.
    """
    try:
        import hashlib
        # Include the device-settings revision (and the LAN token, which is
        # pushed to the deck) so a settings change makes the hash differ and
        # the deck pulls the new profile + headers on its next sync.
        payload = {
            'profile': current_profile,
            'deck': {
                'rev': int(server_settings.get('deck_rev') or 0),
                'wifi_ssid': server_settings.get('deck_wifi_ssid') or '',
                'wifi_pass': server_settings.get('deck_wifi_pass') or '',
                'server_url': _deck_server_url(),
                'api_token': _api_token(),
                'brightness': server_settings.get('brightness'),
                'bg_color': server_settings.get('deck_bg_color') or '',
                'bg_custom': bool(server_settings.get('deck_bg_custom')),
                'command': server_settings.get('deck_command') or '',
                'wifi_cleared': bool(server_settings.get('deck_wifi_cleared')),
            },
        }
        blob = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                          separators=(',', ':')).encode('utf-8')
        return hashlib.sha256(blob).hexdigest()[:16]
    except Exception:
        return ''


@app.route('/api/health', methods=['GET'])
@rate_limit
def health_check():
    """Health check endpoint"""
    log_request('GET /api/health')

    # Remember where the deck sits on the LAN. A multi-homed PC (VPN, WSL,
    # Docker adapters) otherwise advertises an address the deck cannot reach,
    # and a deck whose saved URL went stale would need the setup portal again.
    # BLE-tunnelled calls come from loopback and are ignored on purpose.
    if request.headers.get('X-NexusDeck-Client') == 'esp32':
        _record_esp32_seen()
        peer = (request.remote_addr or '').strip()
        if peer and not peer.startswith('127.') and \
                server_settings.get('deck_lan_ip') != peer:
            server_settings['deck_lan_ip'] = peer
            _persist_server_settings(server_settings)

    # The deck reports which device-settings revision it has applied. Publish
    # that for the Studio, so "Save to deck" can show pending vs applied.
    try:
        seen_rev = int(request.headers.get('X-Deck-Settings-Rev', '-1'))
    except (TypeError, ValueError):
        seen_rev = -1
    current_rev = int(server_settings.get('deck_rev') or 0)
    if seen_rev == current_rev and \
            int(server_settings.get('deck_applied_rev') or 0) != current_rev:
        server_settings['deck_applied_rev'] = current_rev
        # The one-shot command (reboot / touch calibration) travelled with that
        # revision; drop it so a later settings change does not replay it.
        server_settings.pop('deck_command', None)
        server_settings.pop('deck_wifi_cleared', None)
        _persist_server_settings(server_settings)

    # Bluetooth is the primary pipe, so the deck keeps its WiFi link warm as a
    # backup and reports that address on every health call. The Studio shows it
    # so "Bluetooth only" never looks like "no network at all".
    backup = str(request.headers.get('X-Deck-Wifi-Backup') or '').strip()
    if request.headers.get('X-NexusDeck-Client') == 'esp32' and backup:
        backup = '' if backup == '0' else backup
        if server_settings.get('deck_wifi_backup') != backup:
            server_settings['deck_wifi_backup'] = backup
            _persist_server_settings(server_settings)

    return jsonify({
        'status': 'ok',
        'server': 'NexusDeck Companion Server',
        'version': SERVER_VERSION,
        'platform': platform.system(),
        'timestamp': datetime.now().isoformat(),
        # The deck reads this to switch transports (WiFi <-> Bluetooth).
        'transport': 'bt' if _bt_enabled_setting() else 'wifi',
        # True when the deck should abandon WiFi entirely and run on BLE only.
        'bt_only': _bt_only_setting(),
        # LAN address the deck should use for its WiFi backup; the deck adopts it
        # only when it sits on its own subnet.
        'server_url': _deck_server_url(),
        'profile_hash': _profile_hash(),
        'deck': _deck_status(),
        'bt': _bt_bridge_status()
    })

_installed_apps_cache = {'at': 0.0, 'apps': None}
_INSTALLED_APPS_TTL = 600


def _guess_app_exe(display_icon, install_location):
    """Best-effort exe path from Uninstall registry values."""
    text = str(display_icon or '').strip().strip('"')
    if ',' in text:
        text = text.split(',')[0].strip().strip('"')
    if text.lower().endswith('.exe') and os.path.isfile(text):
        return os.path.abspath(text)
    location = str(install_location or '').strip().strip('"')
    if location.lower().endswith('.exe') and os.path.isfile(location):
        return os.path.abspath(location)
    return ''


def _list_installed_apps():
    """Installed Windows programs from the Uninstall registry (name + exe)."""
    apps = {}
    if platform.system() != 'Windows':
        return []
    try:
        import winreg
    except ImportError:
        return []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'),
        (winreg.HKEY_CURRENT_USER, r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'),
    ]
    for hive, subkey in roots:
        try:
            key = winreg.OpenKey(hive, subkey)
        except OSError:
            continue
        index = 0
        while True:
            try:
                subname = winreg.EnumKey(key, index)
            except OSError:
                break
            index += 1
            try:
                with winreg.OpenKey(key, subname) as item:
                    def reg_value(name):
                        try:
                            return winreg.QueryValueEx(item, name)[0]
                        except OSError:
                            return ''
                    display_name = str(reg_value('DisplayName') or '').strip()
                    if not display_name or display_name in apps:
                        continue
                    apps[display_name] = _guess_app_exe(
                        reg_value('DisplayIcon'), reg_value('InstallLocation'))
            except OSError:
                continue
    return [{'name': name, 'exe': exe}
            for name, exe in sorted(apps.items(), key=lambda item: item[0].lower())]


def _music_dir():
    path = os.path.join(STATE_DIR, 'music')
    try:
        os.makedirs(path, exist_ok=True)
    except Exception:
        pass
    return path


def _list_music_tracks():
    music_dir = _music_dir()
    try:
        names = [name for name in os.listdir(music_dir)
                 if name.lower().endswith('.mp3')
                 and os.path.isfile(os.path.join(music_dir, name))]
    except OSError:
        names = []
    return sorted(names, key=str.lower)[:50]


@app.route('/api/music/tracks', methods=['GET'])
@rate_limit
@_require_api_token
def music_tracks():
    """MP3 names in the music folder for the ESP32 player."""
    log_request('GET /api/music/tracks')
    return jsonify({'success': True, 'tracks': _list_music_tracks()})


@app.route('/music/<path:filename>', methods=['GET'])
@_require_api_token
def music_file(filename):
    """Stream one MP3 to the ESP32 (no directory traversal)."""
    name = os.path.basename(filename or '')
    if not name.lower().endswith('.mp3'):
        return jsonify({'success': False, 'error': 'Only .mp3 files'}), 400
    music_dir = _music_dir()
    for listed in _list_music_tracks():
        if listed == name:
            log_request('GET /music', name)
            return send_from_directory(music_dir, name, mimetype='audio/mpeg')
    return jsonify({'success': False, 'error': 'Track not found'}), 404


_page_cache = {'key': None, 'jpeg': None}


@app.route('/api/page-image', methods=['GET'])
@rate_limit
@_require_api_token
def page_image():
    """Rendered 320x240 JPEG of a profile for the ESP32 (rich graphics)."""
    from flask import Response
    name = (request.args.get('name') or '').strip()
    target = None
    if name:
        for candidate in _list_all_profiles():
            if candidate.get('name') == name:
                target = candidate
                break
        if target is None:
            return jsonify({'success': False, 'error': 'Profile not found'}), 404
    else:
        target = current_profile
    try:
        import page_render
        key = f"{target.get('name')}:{len(json.dumps(target, ensure_ascii=False))}"
        if _page_cache['key'] != key:
            _page_cache['jpeg'] = page_render.render_profile_page(target)
            _page_cache['key'] = key
        return Response(_page_cache['jpeg'], mimetype='image/jpeg')
    except Exception as error:
        log_request('ERROR', f'page render: {error}')
        return jsonify({'success': False, 'error': 'Render failed'}), 500


@app.route('/api/audio/status', methods=['GET'])
@rate_limit
@_require_api_token
def audio_status():
    """Current PC master volume, mute state and active output devices."""
    log_request('GET /api/audio/status')
    status = audio_control.get_status()
    return jsonify({'success': True, **status})


def _audio_error_response(error):
    status = 503 if isinstance(error, audio_control.AudioUnavailableError) else 400
    return jsonify({'success': False, 'error': str(error)}), status


@app.route('/api/audio/volume', methods=['POST'])
@rate_limit
@_require_api_token
def audio_set_volume():
    """Set master volume (level 0-100 / delta) or mute state."""
    log_request('POST /api/audio/volume')
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'success': False, 'error': 'JSON object body required'}), 400
    try:
        if 'level' in data:
            status = audio_control.set_volume(data.get('level'))
            message = f'Volume set to {status.get("volume")}%'
        elif 'delta' in data:
            status = audio_control.change_volume(data.get('delta'))
            message = f'Volume {status.get("volume")}%'
        elif 'muted' in data:
            raw_muted = data.get('muted')
            if isinstance(raw_muted, str):
                muted = raw_muted.strip().lower() in ('1', 'true', 'yes', 'on')
            else:
                muted = bool(raw_muted)
            status = audio_control.set_muted(muted)
            message = 'Muted' if muted else 'Unmuted'
        elif data.get('toggle_mute') or data.get('toggleMute'):
            status = audio_control.toggle_muted()
            message = 'Muted' if status.get('muted') else 'Unmuted'
        else:
            return jsonify({
                'success': False,
                'error': 'Provide level, delta, muted or toggle_mute'
            }), 400
    except audio_control.AudioControlError as error:
        return _audio_error_response(error)
    return jsonify({'success': True, 'message': message, **status})


@app.route('/api/audio/output', methods=['POST'])
@rate_limit
@_require_api_token
def audio_set_output():
    """Switch the default audio output device."""
    log_request('POST /api/audio/output')
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'success': False, 'error': 'JSON object body required'}), 400
    try:
        if 'device_id' in data:
            status = audio_control.set_output(
                data.get('device_id'), data.get('device_name'))
            message = f'Output: {status.get("output_name") or "switched"}'
        elif str(data.get('operation') or '').lower() in ('next', 'previous', 'prev'):
            status = audio_control.cycle_output(data.get('operation'))
            message = f'Output: {status.get("output_name") or "switched"}'
        else:
            return jsonify({
                'success': False,
                'error': 'Provide device_id or operation (next/previous)'
            }), 400
    except audio_control.AudioControlError as error:
        return _audio_error_response(error)
    return jsonify({'success': True, 'message': message, **status})


@app.route('/api/installed-apps', methods=['GET'])
@rate_limit
@_require_api_token
def installed_apps():
    """Programs installed on this PC for the Studio open_app picker."""
    log_request('GET /api/installed-apps')
    now = time.time()
    cached = _installed_apps_cache['apps']
    if cached is not None and now - _installed_apps_cache['at'] < _INSTALLED_APPS_TTL:
        return jsonify({'success': True, 'apps': cached, 'cached': True})
    apps = _list_installed_apps()
    _installed_apps_cache['at'] = now
    _installed_apps_cache['apps'] = apps
    return jsonify({'success': True, 'apps': apps, 'cached': False})


@app.route('/api/browsers', methods=['GET'])
@rate_limit
@_require_api_token
def installed_browsers():
    """Browsers installed on this PC for the Studio open_url picker."""
    log_request('GET /api/browsers')
    return jsonify({'success': True, 'browsers': _list_installed_browsers()})


@app.route('/api/system-stats', methods=['GET'])
@rate_limit
@_require_api_token
def get_system_stats():
    """Get current system resource usage"""
    log_request('GET /api/system-stats')

    try:
        # Non-blocking CPU sample: this endpoint is also tunnelled through the
        # synchronous BLE bridge, where a 1 s sleep stalls every queued deck
        # request (a tap's execute-action waits behind it). interval=None
        # returns the usage since the previous call instead of sleeping.
        cpu_percent = psutil.cpu_percent(interval=None)

        # Get memory usage
        memory = psutil.virtual_memory()
        ram_percent = memory.percent

        # Get disk usage - Fixed for Windows compatibility
        if platform.system() == 'Windows':
            disk = psutil.disk_usage('C:\\')
        else:
            disk = psutil.disk_usage('/')
        disk_percent = disk.percent

        return jsonify({
            'success': True,
            'cpu': round(cpu_percent, 1),
            'ram': round(ram_percent, 1),
            'disk': round(disk_percent, 1),
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        log_request('ERROR', f'get_system_stats: {str(e)}')
        return jsonify({
            'success': False,
            'error': 'Failed to retrieve system stats'
        }), 500

@app.route('/api/obs-control', methods=['POST'])
@rate_limit
@_require_api_token
def obs_control():
    """Control OBS through its OBS WebSocket 5 server."""
    data = request.get_json(silent=True) or {}
    success, message = execute_obs_action(data)
    return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

@app.route('/api/obs-status', methods=['POST'])
@rate_limit
@_require_api_token
def obs_status():
    """Check OBS WebSocket connectivity and current recording state."""
    data = request.get_json(silent=True) or {}

    try:
        import obsws_python  # noqa: F401 - availability check
    except ImportError:
        return jsonify({
            'success': False,
            'connected': False,
            'error': 'obsws-python is not installed (pip install obsws-python)'
        }), 503

    client = None
    try:
        client = _obs_connect(data)
        version = client.get_version()
        record = client.get_record_status()
        return jsonify({
            'success': True,
            'connected': True,
            'obs_version': _obs_get_field(version, 'obs_version', 'obsVersion') or 'unknown',
            'websocket_version': _obs_get_field(version, 'obs_web_socket_version', 'obsWebSocketVersion') or '',
            'recording': bool(_obs_get_field(record, 'output_active', 'outputActive')),
            'message': 'OBS connected'
        })
    except ValueError as error:
        return jsonify({'success': False, 'connected': False, 'error': str(error)}), 400
    except Exception as error:
        log_request('ERROR', f'OBS status: {str(error)}')
        return jsonify({
            'success': False,
            'connected': False,
            'error': 'Cannot reach OBS. Is it running with WebSocket enabled (Tools > WebSocket Server Settings)?'
        }), 503
    finally:
        _obs_disconnect(client)

@app.route('/api/open-app', methods=['POST'])
@rate_limit
@_require_api_token
def open_application():
    """Open an application"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400
    
    app_name = data.get('app', '').strip()
    args = data.get('args', [])

    log_request('POST /api/open-app', f'app={app_name}')

    success, message = execute_open_app(app_name, args)
    status = 200 if success else 400
    return jsonify({
        'success': success,
        'app': app_name,
        'message': message if success else None,
        'error': None if success else message
    }), status

@app.route('/api/keypress', methods=['POST'])
@rate_limit
@_require_api_token
def keypress():
    """Send a keyboard shortcut (e.g. {"keys": "ctrl+c"})"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400

    keys = (data.get('keys') or '').strip()

    log_request('POST /api/keypress', f'keys={keys}')

    success, message = execute_keyboard_shortcut(keys)
    status = 200 if success else 400
    return jsonify({
        'success': success,
        'keys': keys,
        'message': message if success else None,
        'error': None if success else message
    }), status

@app.route('/api/ha-control', methods=['POST'])
@rate_limit
@_require_api_token
def ha_control():
    """Call a Home Assistant service (token comes from server env, never the client)"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400

    log_request('POST /api/ha-control',
                f'{data.get("domain")}.{data.get("service")} -> {data.get("entity_id")}')

    success, message = execute_home_assistant(data)
    status = 200 if success else 400
    return jsonify({
        'success': success,
        'message': message if success else None,
        'error': None if success else message
    }), status

@app.route('/api/ha-status', methods=['POST'])
@rate_limit
@_require_api_token
def ha_status():
    """Check Home Assistant connectivity and token validity"""
    data = request.json or {}
    url = (data.get('url') or '').strip() if isinstance(data, dict) else ''

    log_request('POST /api/ha-status')

    success, message = ha_status_check(url)
    status = 200 if success else 400
    return jsonify({
        'success': success,
        'message': message if success else None,
        'error': None if success else message
    }), status

@app.route('/api/run-command', methods=['POST'])
@rate_limit
@_require_api_token
def run_command():
    """Execute a shell command"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400
    
    command = data.get('command', '').strip()
    shell_type = data.get('shell', 'powershell')

    log_request('POST /api/run-command', f'shell={shell_type}')

    if not command:
        return jsonify({
            'success': False,
            'error': 'Command not provided'
        }), 400

    # Validate command for dangerous patterns
    valid, error = validate_command(command)
    if not valid:
        return jsonify({
            'success': False,
            'error': error
        }), 400

    try:
        # Select shell - use array form to avoid shell injection
        if platform.system() == 'Windows':
            if shell_type.lower() == 'powershell':
                shell_cmd = ['powershell', '-NoProfile', '-Command', command]
            else:
                shell_cmd = ['cmd', '/c', command]
        else:
            shell_cmd = ['bash', '-c', command]

        # Execute command with timeout
        result = subprocess.run(
            shell_cmd,
            capture_output=True,
            text=True,
            timeout=30,
            shell=False  # Explicit: don't use shell
        )

        # Limit output size
        output = result.stdout[:5000]  # Max 5KB output
        error_output = result.stderr[:5000] if result.returncode != 0 else None

        return jsonify({
            'success': result.returncode == 0,
            'output': output,
            'error': error_output,
            'returncode': result.returncode
        })
    except subprocess.TimeoutExpired:
        return jsonify({
            'success': False,
            'error': 'Command execution timeout (30s limit)'
        }), 408
    except Exception as e:
        log_request('ERROR', f'run_command: {str(e)}')
        return jsonify({
            'success': False,
            'error': 'Failed to execute command'
        }), 500

@app.route('/api/ping', methods=['POST'])
@rate_limit
@_require_api_token
def ping_host():
    """Ping a host and return latency"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400
    
    host = data.get('host', '8.8.8.8').strip()

    log_request('POST /api/ping', f'host={host}')

    # Validate host
    valid, error = validate_host(host)
    if not valid:
        return jsonify({
            'success': False,
            'error': error
        }), 400

    try:
        # Build ping command based on platform
        if platform.system() == 'Windows':
            cmd = ['ping', '-n', '1', '-w', '3000', host]
        else:
            cmd = ['ping', '-c', '1', '-W', '3', host]

        start_time = datetime.now()
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5,
            shell=False
        )
        end_time = datetime.now()

        latency = (end_time - start_time).total_seconds() * 1000

        return jsonify({
            'success': result.returncode == 0,
            'host': host,
            'latency': round(latency, 2),
            'message': 'Host is reachable' if result.returncode == 0 else 'Host unreachable'
        })
    except subprocess.TimeoutExpired:
        return jsonify({
            'success': False,
            'error': 'Ping timeout (5s)',
            'latency': None
        }), 408
    except Exception as e:
        log_request('ERROR', f'ping_host: {str(e)}')
        return jsonify({
            'success': False,
            'error': 'Failed to ping host',
            'latency': None
        }), 500

@app.route('/api/http-proxy', methods=['POST'])
@rate_limit
@_require_api_token
def http_proxy():
    """HTTP proxy to bypass CORS restrictions"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400
    
    url = data.get('url', '').strip()
    method = data.get('method', 'GET').upper()

    log_request('POST /api/http-proxy', f'url={url}')

    if not url:
        return jsonify({
            'success': False,
            'error': 'URL not provided'
        }), 400

    # Validate URL
    valid, error = validate_url(url)
    if not valid:
        return jsonify({
            'success': False,
            'error': error
        }), 400

    try:
        import requests

        # Only allow GET and POST
        if method not in ['GET', 'POST']:
            return jsonify({
                'success': False,
                'error': f'Method "{method}" not allowed'
            }), 400

        # Make request with timeout
        if method == 'GET':
            response = requests.get(url, timeout=10)
        else:  # POST
            response = requests.post(url, json=data.get('body'), timeout=10)

        # Limit response size
        response_text = response.text[:5000]  # Max 5KB

        return jsonify({
            'success': True,
            'status': response.status_code,
            'body': response_text,
            'headers': dict(list(response.headers.items())[:10])  # Limit headers
        })
    except requests.exceptions.Timeout:
        return jsonify({
            'success': False,
            'error': 'HTTP request timeout (10s)'
        }), 408
    except requests.exceptions.ConnectionError:
        return jsonify({
            'success': False,
            'error': 'Connection error'
        }), 503
    except Exception as e:
        log_request('ERROR', f'http_proxy: {str(e)}')
        return jsonify({
            'success': False,
            'error': 'Failed to make HTTP request'
        }), 500

# ===== ESP32 Integration Endpoints =====

# Profile persistence: survive server restarts so the ESP32 device keeps
# its buttons even when the companion server is restarted.
CURRENT_DIR = STATE_DIR
PROFILE_STATE_FILE = os.path.join(CURRENT_DIR, 'profile_state.json')
SETTINGS_DB_FILE = os.path.join(CURRENT_DIR, 'server_settings.json')


def _load_server_settings():
    try:
        if os.path.exists(SETTINGS_DB_FILE):
            with open(SETTINGS_DB_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {
        "esp32_ip": "",
        "server_port": 8765,
        "auto_sync": True,
        "devices": []
    }


AUDIT_LOG_NAME = 'state_changes.log'
BACKUP_DIR_NAME = 'backups'
BACKUP_KEEP = 8


def _state_caller():
    """Who triggered this write (endpoint + IP), for the audit trail."""
    try:
        return f'{request.remote_addr} {request.method} {request.path}'
    except RuntimeError:
        return 'internal (boot/import)'


def _audit_state_change(kind, detail=''):
    """Append one JSON line per state write so nothing changes silently."""
    try:
        entry = json.dumps({'at': datetime.now().isoformat(timespec='seconds'),
                            'kind': kind, 'detail': detail,
                            'by': _state_caller()}, ensure_ascii=False)
        with open(os.path.join(STATE_DIR, AUDIT_LOG_NAME), 'a', encoding='utf-8') as handle:
            handle.write(entry + '\n')
    except Exception:
        pass


def _backup_state_file(path):
    """Snapshot the previous version before overwriting (keep newest N)."""
    try:
        if not os.path.exists(path):
            return None
        backup_dir = os.path.join(STATE_DIR, BACKUP_DIR_NAME)
        os.makedirs(backup_dir, exist_ok=True)
        base = os.path.basename(path)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        dest = os.path.join(backup_dir, f'{base}.{stamp}.bak')
        counter = 1
        while os.path.exists(dest):
            counter += 1
            dest = os.path.join(backup_dir, f'{base}.{stamp}-{counter}.bak')
        shutil.copy2(path, dest)
        siblings = sorted(f for f in os.listdir(backup_dir)
                          if f.startswith(base + '.'))
        for stale in siblings[:-BACKUP_KEEP]:
            try:
                os.remove(os.path.join(backup_dir, stale))
            except OSError:
                pass
        return os.path.basename(dest)
    except Exception:
        return None


def _sha8(path):
    try:
        import hashlib
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(65536), b''):
                digest.update(chunk)
        return digest.hexdigest()[:8]
    except OSError:
        return ''


def _atomic_write_json(path, data, indent=None):
    """Write JSON atomically: a crash/restart mid-write can never leave a
    truncated file behind (which would boot back into defaults)."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except Exception:
        pass
    tmp = f'{path}.tmp.{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as file_handle:
        json.dump(data, file_handle, ensure_ascii=False, indent=indent)
        file_handle.flush()
        os.fsync(file_handle.fileno())
    os.replace(tmp, path)


def _persist_server_settings(settings):
    try:
        _backup_state_file(SETTINGS_DB_FILE)
        _atomic_write_json(SETTINGS_DB_FILE, settings, indent=2)
        _audit_state_change('settings', f"keys={sorted(settings.keys())}")
    except Exception as error:
        log_request('ERROR', f'persist settings: {str(error)}')


server_settings = _load_server_settings()


def _load_persisted_profile():
    """Load the last synced profile from disk (fallback: OBS-ready default)."""
    try:
        if os.path.exists(PROFILE_STATE_FILE):
            with open(PROFILE_STATE_FILE, 'r', encoding='utf-8') as file_handle:
                data = json.load(file_handle)
                if isinstance(data, dict) and 'buttons' in data:
                    return grid_spans.normalize_profile_spans(data)
    except Exception as error:
        log_request('ERROR', f'load persisted profile: {str(error)}')

    # Fallback default: OBS Studio profile so a fresh install is useful
    return {
        "name": "OBS Studio",
        "size": "cyd",
        "rows": 3,
        "cols": 4,
        "buttons": [
            {"label": "OBS", "icon": "🎥", "color": "#302e31", "action": {"type": "open_app", "app": "obs64.exe"}},
            {"label": "Scene: Game", "icon": "🎮", "color": "#2496ed", "action": {"type": "obs_control", "operation": "set_scene", "scene": "Game"}},
            {"label": "Scene: Chat", "icon": "💬", "color": "#6264a7", "action": {"type": "obs_control", "operation": "set_scene", "scene": "Chatting"}},
            {"label": "Scene: Desktop", "icon": "🖥️", "color": "#007acc", "action": {"type": "obs_control", "operation": "set_scene", "scene": "Desktop"}},
            {"label": "Camera On", "icon": "📷", "color": "#1db954", "action": {"type": "obs_control", "operation": "set_source_visibility", "scene": "Game", "source": "Camera", "visible": True}},
            {"label": "Camera Off", "icon": "🚫", "color": "#3e1a1a", "action": {"type": "obs_control", "operation": "set_source_visibility", "scene": "Game", "source": "Camera", "visible": False}},
            {"label": "Start Rec", "icon": "⏺️", "color": "#ff0000", "action": {"type": "obs_control", "operation": "start_recording"}},
            {"label": "Stop Rec", "icon": "⏹️", "color": "#8a1a1a", "action": {"type": "obs_control", "operation": "stop_recording"}},
            {"label": "Rec Toggle", "icon": "⏯️", "color": "#ea4335", "action": {"type": "obs_control", "operation": "toggle_recording"}},
            {"label": "Scene", "icon": "🖥️", "color": "#1a2e3e", "action": {"type": "obs_control", "operation": "set_scene", "scene": "Scene"}},
            {"label": "Pause Rec", "icon": "⏸️", "color": "#8a6a1a", "action": {"type": "obs_control", "operation": "toggle_recording"}},
            {"label": "Stop Only", "icon": "⏹️", "color": "#5a1a1a", "action": {"type": "obs_control", "operation": "stop_recording"}}
        ]
    }


def _persist_profile(profile):
    """Save the current profile to disk (best-effort, atomic)."""
    try:
        _backup_state_file(PROFILE_STATE_FILE)
        _atomic_write_json(PROFILE_STATE_FILE, profile)
        if isinstance(profile, dict):
            _audit_state_change('profile', f"name={profile.get('name', '')} "
                                           f"buttons={len(profile.get('buttons', []))}")
    except Exception as error:
        log_request('ERROR', f'persist profile: {str(error)}')


current_profile = _load_persisted_profile()

# ESP32 device sync tracking. `last_seen` moves on every health poll from the
# deck (including over the BLE tunnel); `last_sync` only moves when the deck
# pulls /api/get-profile, which it skips while the profile hash is unchanged.
esp32_device_state = {
    'last_sync': None,
    'last_seen': None,
    'profile_name': None,
    'button_count': 0,
}


def _record_esp32_sync(profile):
    """Track the last time the ESP32 hardware pulled the active profile."""
    now = datetime.now().isoformat()
    esp32_device_state['last_sync'] = now
    esp32_device_state['last_seen'] = now
    esp32_device_state['profile_name'] = profile.get('name')
    esp32_device_state['button_count'] = len(profile.get('buttons') or [])


def _record_esp32_seen():
    """Track that the deck is alive even when no profile pull is needed."""
    esp32_device_state['last_seen'] = datetime.now().isoformat()


def _best_local_ip_for(peer: str) -> str:
    """IP of the NIC that can actually reach the ESP32.

    socket.gethostbyname(hostname) is unreliable on multi-homed Windows
    (VPN/WSL/Docker adapters) and can report an IP the ESP32 cannot reach,
    which made the firmware save/restart in a loop (looks like a screen
    freeze). Connect a UDP socket to the client and read the local address.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.settimeout(1.0)
            s.connect((peer, 9))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return ''


@app.route('/api/get-profile', methods=['GET'])
@_require_api_token
def get_profile():
    """Get current profile for ESP32 synchronization"""
    log_request('GET /api/get-profile')

    client = (request.headers.get('X-NexusDeck-Client') or '').strip().lower()
    if client == 'esp32':
        _record_esp32_sync(current_profile)
        esp32_ip = request.remote_addr
        if esp32_ip and server_settings.get('esp32_ip') != esp32_ip:
            server_settings['esp32_ip'] = esp32_ip
            _persist_server_settings(server_settings)

    # جلب الـ IP الخاص بالجهاز (نفس شبكة الـ ESP32 إن أمكن)
    local_ip = _best_local_ip_for(request.remote_addr)

    response = jsonify(grid_spans.normalize_profile_spans(current_profile))
    # إضافة الـ IP في الـ Header أو إرساله كجزء من البروفايل
    response.headers['X-Server-IP'] = local_ip
    response.headers['X-Profile-Hash'] = _profile_hash()
    # Device-only setup (WiFi credentials, server URL, brightness, background,
    # one-shot commands) travels with the profile pull. Only the deck gets it,
    # never a browser preview or a LAN caller.
    if client == 'esp32':
        for key, value in _deck_headers().items():
            response.headers[key] = value
    return response


# ===== Google Calendar (OAuth on the server, ESP only displays) =====
# The ESP32 cannot do OAuth, so the companion holds the tokens (like the
# HA token: values never leave the server) and serves plain event lists.
GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token'
GOOGLE_EVENTS_URL = 'https://www.googleapis.com/calendar/v3/calendars/primary/events'
GOOGLE_SCOPE = 'https://www.googleapis.com/auth/calendar.readonly'

_google_oauth_states = {}  # state -> expiry timestamp (CSRF protection)
_google_access = {'token': None, 'expiry': 0.0}
_google_events_cache = {'at': 0.0, 'events': None}
_GOOGLE_EVENTS_TTL = 60


def _google_client():
    return {
        'id': (server_settings.get('google_client_id', '')
               or os.getenv('GOOGLE_CLIENT_ID', '') or '').strip(),
        'secret': (server_settings.get('google_client_secret', '')
                   or os.getenv('GOOGLE_CLIENT_SECRET', '') or '').strip(),
    }


def _google_refresh_token():
    return (server_settings.get('google_refresh_token', '') or '').strip()


def _google_redirect_uri():
    return f'{request.host_url.rstrip("/")}/api/google/callback'


def _google_fetch_access_token():
    """Valid access token, refreshing transparently. Returns (token, error)."""
    import requests
    import time as time_module
    if _google_access['token'] and time_module.time() < _google_access['expiry'] - 30:
        return _google_access['token'], None
    client = _google_client()
    refresh = _google_refresh_token()
    if not client['id'] or not client['secret']:
        return None, 'Google client ID/secret not configured (Studio > System > Google Calendar)'
    if not refresh:
        return None, 'Google account not connected (Studio > System > Google Calendar > Connect)'
    try:
        response = requests.post(GOOGLE_TOKEN_URL, data={
            'client_id': client['id'],
            'client_secret': client['secret'],
            'refresh_token': refresh,
            'grant_type': 'refresh_token',
        }, timeout=15)
    except Exception as error:
        return None, f'Token refresh failed: {error}'
    if response.status_code != 200:
        return None, 'Google authorization expired - reconnect (Studio > System > Google Calendar)'
    data = response.json()
    _google_access['token'] = data.get('access_token')
    _google_access['expiry'] = time_module.time() + int(data.get('expires_in', 3600))
    if not _google_access['token']:
        return None, 'Google did not return an access token'
    return _google_access['token'], None


def _google_event_display(start):
    """Pre-format an event start for the CYD screen (it has no clock)."""
    from datetime import datetime as datetime_cls
    date_only = start.get('date')
    date_time = start.get('dateTime')
    try:
        if date_only:
            day = datetime_cls.strptime(date_only, '%Y-%m-%d').date()
            today = datetime_cls.now().date()
            delta = (day - today).days
            if delta == 0:
                return 'Today', day.isoformat()
            if delta == 1:
                return 'Tmrw', day.isoformat()
            return day.strftime('%d %b'), day.isoformat()
        if date_time:
            moment = datetime_cls.fromisoformat(date_time.replace('Z', '+00:00'))
            now = datetime_cls.now(moment.tzinfo)
            label = moment.strftime('%H:%M')
            if moment.date() == now.date():
                return label, moment.isoformat()
            if (moment.date() - now.date()).days == 1:
                return f'Tmrw {label}', moment.isoformat()
            return moment.strftime('%d %b %H:%M'), moment.isoformat()
    except (ValueError, TypeError):
        pass
    return '', ''


def _google_events(limit=10):
    """Normalized upcoming events. Returns (events, error)."""
    import requests
    import time as time_module
    from datetime import datetime as datetime_cls, timezone
    cached = _google_events_cache['events']
    if cached is not None and time_module.time() - _google_events_cache['at'] < _GOOGLE_EVENTS_TTL:
        return list(cached)[:limit], None
    token, error = _google_fetch_access_token()
    if error:
        return None, error
    try:
        now_utc = datetime_cls.now(timezone.utc).isoformat()
        response = requests.get(GOOGLE_EVENTS_URL, params={
            'singleEvents': 'true',
            'orderBy': 'startTime',
            'timeMin': now_utc,
            'maxResults': str(max(1, min(limit, 25))),
        }, headers={'Authorization': f'Bearer {token}'}, timeout=15)
    except Exception as error:
        return None, f'Calendar request failed: {error}'
    if response.status_code != 200:
        return None, 'Google Calendar request failed - reconnect if it persists'
    events = []
    for item in response.json().get('items', []):
        when, _ = _google_event_display(item.get('start', {}))
        end_when, _ = _google_event_display(item.get('end', {}))
        description = (item.get('description') or '').strip().replace('\r', '')
        events.append({
            'summary': (item.get('summary') or '(no title)').strip(),
            'when': when,
            'end': end_when,
            'location': (item.get('location') or '').strip(),
            'description': description[:200],
        })
    _google_events_cache['at'] = time_module.time()
    _google_events_cache['events'] = events
    return list(events)[:limit], None


# ===== Calendar via secret iCal URL (no Cloud Console needed) =====
# Google Calendar > Settings > Integrate calendar > "Secret address in
# iCal format". Paste it in Studio and events flow with zero OAuth setup.
_ICAL_WINDOW_DAYS = 60
_ICAL_MAX_OCCURRENCES = 60


def _ical_unescape(text):
    return (text or '').replace('\\N', '\n').replace('\\n', '\n').replace('\\,', ',') \
        .replace('\\;', ';').replace('\\\\', '\\').strip()


def _ical_parse_datetime(value, params):
    """Parse an ICS date value into date/datetime (aware when possible)."""
    from datetime import datetime as datetime_cls
    value = (value or '').strip()
    if not value:
        return None
    if params.get('VALUE') == 'DATE' or (len(value) == 8 and 'T' not in value):
        try:
            return datetime_cls.strptime(value[:8], '%Y%m%d').date()
        except ValueError:
            return None
    tzinfo = None
    tzid = params.get('TZID')
    if value.endswith('Z'):
        from datetime import timezone
        tzinfo = timezone.utc
        value = value[:-1]
    elif tzid:
        try:
            from zoneinfo import ZoneInfo
            tzinfo = ZoneInfo(tzid)
        except Exception:
            tzinfo = None
    for fmt in ('%Y%m%dT%H%M%S', '%Y%m%dT%H%M'):
        try:
            parsed = datetime_cls.strptime(value[:15] if len(value) > 14 else value, fmt)
            return parsed.replace(tzinfo=tzinfo) if tzinfo else parsed
        except ValueError:
            continue
    return None


def _ical_parse_rrule(value):
    rule = {}
    for part in (value or '').split(';'):
        if '=' in part:
            key, _, val = part.partition('=')
            rule[key.strip().upper()] = val.strip()
    return rule


def _ical_aware(moment, reference):
    """Compare datetimes safely: naive wall time = server-local time."""
    from datetime import datetime as datetime_cls
    if isinstance(moment, datetime_cls) and moment.tzinfo is None:
        moment = moment.astimezone()
    if isinstance(reference, datetime_cls) and reference.tzinfo is None:
        reference = reference.astimezone()
    return moment, reference


def _ical_expand(start, rule):
    """Occurrence start datetimes for simple DAILY/WEEKLY/MONTHLY rules."""
    from datetime import timedelta
    from datetime import datetime as datetime_cls
    freq = rule.get('FREQ', '').upper()
    if freq not in ('DAILY', 'WEEKLY', 'MONTHLY'):
        return [start]
    try:
        interval = max(1, int(rule.get('INTERVAL', '1')))
    except ValueError:
        interval = 1
    try:
        count = int(rule.get('COUNT', '0')) or None
    except ValueError:
        count = None
    until = None
    if rule.get('UNTIL'):
        until = _ical_parse_datetime(rule['UNTIL'], {})
        if isinstance(until, datetime_cls) and start.tzinfo and not until.tzinfo:
            until = until.replace(tzinfo=start.tzinfo)
    step = {'DAILY': timedelta(days=interval),
            'WEEKLY': timedelta(weeks=interval),
            'MONTHLY': None}[freq]
    occurrences = []
    current = start
    guard = 0
    while guard < _ICAL_MAX_OCCURRENCES:
        guard += 1
        if until is not None and current > until:
            break
        occurrences.append(current)
        if count is not None and len(occurrences) >= count:
            break
        if freq == 'MONTHLY':
            month = current.month + interval
            year = current.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            try:
                current = current.replace(year=year, month=month)
            except ValueError:
                break
        else:
            current = current + step
    return occurrences


def _ical_parse_events(ics_text):
    """Parse ICS into (sort_key, summary, location, start_dict) occurrences."""
    from datetime import datetime as datetime_cls, timedelta
    text = (ics_text or '').replace('\r\n', '\n').replace('\r', '\n')
    unfolded = []
    for line in text.split('\n'):
        if line[:1] in (' ', '\t') and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    events = []
    in_event = False
    props = {}
    for line in unfolded:
        if line == 'BEGIN:VEVENT':
            in_event = True
            props = {}
        elif line == 'END:VEVENT':
            if in_event:
                events.append(props)
            in_event = False
        elif in_event and ':' in line:
            head, _, val = line.partition(':')
            parts = head.split(';')
            name = parts[0].upper()
            params = {}
            for extra in parts[1:]:
                if '=' in extra:
                    key, _, pval = extra.partition('=')
                    params[key.upper()] = pval
            props.setdefault(name, []).append((params, val))
    now = datetime_cls.now().astimezone()
    occurrences = []
    for props in events:
        starts = props.get('DTSTART', [])
        if not starts:
            continue
        params, raw_start = starts[0]
        start = _ical_parse_datetime(raw_start, params)
        if start is None:
            continue
        ends = props.get('DTEND', [])
        end = _ical_parse_datetime(ends[0][1], ends[0][0]) if ends else None
        summary = _ical_unescape(props.get('SUMMARY', [(None, '')])[0][1])
        location = _ical_unescape(props.get('LOCATION', [(None, '')])[0][1])
        description = _ical_unescape(props.get('DESCRIPTION', [(None, '')])[0][1])[:200]
        excluded = set()
        for ex_params, ex_val in props.get('EXDATE', []):
            for piece in ex_val.split(','):
                parsed = _ical_parse_datetime(piece, ex_params)
                if parsed is not None:
                    excluded.add(parsed)
        overridden = set()
        for rec_params, rec_val in props.get('RECURRENCE-ID', []):
            parsed = _ical_parse_datetime(rec_val, rec_params)
            if parsed is not None:
                overridden.add(parsed)
        starts_list = [start]
        rrules = props.get('RRULE', [])
        if rrules and not isinstance(start, datetime_cls):
            pass  # all-day recurrence unsupported, keep single
        elif rrules:
            starts_list = _ical_expand(start, _ical_parse_rrule(rrules[0][1]))
        duration = None
        if isinstance(start, datetime_cls) and isinstance(end, datetime_cls):
            duration = end - start
        for occurrence in starts_list:
            if occurrence in excluded or occurrence in overridden:
                continue
            if isinstance(occurrence, datetime_cls):
                occ_end = occurrence + duration if duration else occurrence + timedelta(hours=1)
                occ_cmp, now_cmp = _ical_aware(occurrence, now)
                end_cmp, now_cmp = _ical_aware(occ_end, now_cmp)
                if end_cmp < now_cmp - timedelta(minutes=60):
                    continue
                if occ_cmp > now_cmp + timedelta(days=_ICAL_WINDOW_DAYS):
                    continue
                end_label, _ = _google_event_display({'dateTime': end_cmp.isoformat()})
                occurrences.append((occ_cmp, summary, location, occurrence,
                                    end_label, description))
            else:
                if occurrence < now.date() or occurrence > (now + timedelta(days=_ICAL_WINDOW_DAYS)).date():
                    continue
                multi_end = ''
                if end and not isinstance(end, datetime_cls):
                    try:
                        last_day = end - timedelta(days=1)  # DTEND is exclusive
                        if last_day > occurrence:
                            multi_end, _ = _google_event_display(
                                {'date': last_day.isoformat()})
                    except (ValueError, TypeError, AttributeError):
                        multi_end = ''
                occurrences.append((datetime_cls.combine(
                    occurrence, datetime_cls.min.time()).astimezone(),
                    summary, location, occurrence, multi_end, description))
    occurrences.sort(key=lambda item: item[0])
    return occurrences


def _ical_events(ical_url, limit=10):
    """Fetch a secret iCal feed and normalize upcoming events."""
    import requests
    import time as time_module
    cached = _google_events_cache['events']
    if cached is not None and time_module.time() - _google_events_cache['at'] < _GOOGLE_EVENTS_TTL:
        return list(cached)[:limit], None
    try:
        response = requests.get(ical_url, timeout=20,
                                headers={'User-Agent': 'NexusDeck/1.0'})
    except Exception as error:
        return None, f'Calendar feed failed: {error}'
    if response.status_code != 200:
        return None, 'Calendar feed unreachable (check the iCal URL)'
    from datetime import datetime as datetime_cls
    normalized = []
    for _, summary, location, original, end_label, description in _ical_parse_events(response.text):
        if isinstance(original, datetime_cls):
            start = {'dateTime': original.isoformat()}
        else:
            start = {'date': original.isoformat()}
        when, _ = _google_event_display(start)
        normalized.append({'summary': summary or '(no title)',
                           'when': when, 'end': end_label,
                           'location': location, 'description': description})
    _google_events_cache['at'] = time_module.time()
    _google_events_cache['events'] = normalized
    return list(normalized)[:limit], None


def _calendar_events(limit=10):
    """Upcoming events: secret iCal URL first (no setup), OAuth fallback."""
    ical_url = (server_settings.get('gcal_ical_url', '') or '').strip()
    if ical_url:
        return _ical_events(ical_url, limit)
    return _google_events(limit)


@app.route('/api/google/status', methods=['GET'])
@_require_api_token
def google_status():
    """Connection state for Studio (no secrets exposed)."""
    ical_configured = bool((server_settings.get('gcal_ical_url', '') or '').strip())
    oauth = bool(_google_refresh_token())
    return jsonify({
        'success': True,
        'connected': oauth or ical_configured,
        'method': 'ical' if ical_configured else ('oauth' if oauth else 'none'),
        'client_configured': bool(_google_client()['id']),
    })


@app.route('/api/google/auth-url', methods=['GET'])
@_require_api_token
def google_auth_url():
    """Consent URL for the Connect flow (opened in the browser)."""
    import secrets
    import time as time_module
    from urllib.parse import urlencode
    client = _google_client()
    if not client['id']:
        return jsonify({'success': False,
                        'error': 'Set the Google client ID first (Studio > System > Google Calendar)'}), 400
    state = secrets.token_urlsafe(24)
    _google_oauth_states[state] = time_module.time() + 600
    params = urlencode({
        'client_id': client['id'],
        'redirect_uri': _google_redirect_uri(),
        'response_type': 'code',
        'scope': GOOGLE_SCOPE,
        'access_type': 'offline',
        'prompt': 'consent',
        'state': state,
    })
    return jsonify({'success': True, 'url': f'{GOOGLE_AUTH_URL}?{params}'})


@app.route('/api/google/callback')
def google_callback():
    """OAuth landing page: Google redirects here, we store the refresh token."""
    import requests
    import time as time_module
    code = (request.args.get('code') or '').strip()
    state = (request.args.get('state') or '').strip()
    error = request.args.get('error') or ''
    expiry = _google_oauth_states.pop(state, 0)
    if error:
        return _oauth_callback_page(False, f'Google refused: {error}')
    if not state or expiry < time_module.time():
        return _oauth_callback_page(False, 'Expired or unknown login attempt - try Connect again')
    if not code:
        return _oauth_callback_page(False, 'No authorization code received')
    client = _google_client()
    try:
        response = requests.post(GOOGLE_TOKEN_URL, data={
            'client_id': client['id'],
            'client_secret': client['secret'],
            'code': code,
            'redirect_uri': _google_redirect_uri(),
            'grant_type': 'authorization_code',
        }, timeout=15)
    except Exception as error:
        return _oauth_callback_page(False, f'Token exchange failed: {error}')
    if response.status_code != 200:
        return _oauth_callback_page(False, 'Google rejected the code - check client ID/secret')
    data = response.json()
    refresh = (data.get('refresh_token') or '').strip()
    if not refresh:
        return _oauth_callback_page(False, 'Google gave no refresh token - remove app access and Connect again')
    global server_settings
    server_settings['google_refresh_token'] = refresh
    _persist_server_settings(server_settings)
    _google_access['token'] = data.get('access_token')
    _google_access['expiry'] = time_module.time() + int(data.get('expires_in', 3600))
    _google_events_cache['events'] = None
    return _oauth_callback_page(True, 'Google Calendar connected - you can close this tab')


def _oauth_callback_page(success, message):
    color = '#28a745' if success else '#dc3545'
    title = 'Connected' if success else 'Failed'
    safe = (message or '').replace('&', '&amp;').replace('<', '&lt;')
    return (f'<!doctype html><html><body style="font-family:sans-serif;text-align:center;padding:60px">'
            f'<h1 style="color:{color}">NexusDeck: {title}</h1><p>{safe}</p>'
            f'</body></html>')


@app.route('/api/google/disconnect', methods=['POST'])
@_require_api_token
def google_disconnect():
    """Forget the Google tokens on this PC."""
    global server_settings
    server_settings.pop('google_refresh_token', None)
    _persist_server_settings(server_settings)
    _google_access['token'] = None
    _google_access['expiry'] = 0.0
    _google_events_cache['events'] = None
    return jsonify({'success': True, 'message': 'Google Calendar disconnected'})


@app.route('/api/google/events', methods=['GET'])
@_require_api_token
def google_events():
    """Upcoming events for the ESP32 screen and the web simulator."""
    try:
        limit = int(request.args.get('limit', '10'))
    except (TypeError, ValueError):
        limit = 10
    events, error = _calendar_events(limit)
    if error:
        return jsonify({'success': False, 'error': error}), 400
    return jsonify({'success': True, 'events': events})


# ===== Spotify (OAuth on server, ESP shows + controls playback) =====
# Needs Spotify Premium + an active Spotify app (phone/PC): the API drives
# YOUR devices, audio comes from them, the ESP is the remote + display.
SPOTIFY_AUTH_URL = 'https://accounts.spotify.com/authorize'
SPOTIFY_TOKEN_URL = 'https://accounts.spotify.com/api/token'
SPOTIFY_API_BASE = 'https://api.spotify.com/v1'
SPOTIFY_SCOPE = ('user-read-playback-state user-modify-playback-state '
                 'user-read-currently-playing')

_spotify_oauth_states = {}
_spotify_access = {'token': None, 'expiry': 0.0}


def _spotify_client():
    return {
        'id': (server_settings.get('spotify_client_id', '')
               or os.getenv('SPOTIFY_CLIENT_ID', '') or '').strip(),
        'secret': (server_settings.get('spotify_client_secret', '')
                   or os.getenv('SPOTIFY_CLIENT_SECRET', '') or '').strip(),
    }


def _spotify_refresh_token():
    return (server_settings.get('spotify_refresh_token', '') or '').strip()


def _spotify_redirect_uri():
    return f'{request.host_url.rstrip("/")}/api/spotify/callback'


def _spotify_fetch_access_token():
    import requests
    import time as time_module
    if _spotify_access['token'] and time_module.time() < _spotify_access['expiry'] - 30:
        return _spotify_access['token'], None
    client = _spotify_client()
    refresh = _spotify_refresh_token()
    if not client['id'] or not client['secret']:
        return None, 'Spotify client ID/secret not configured (Studio > System > Spotify)'
    if not refresh:
        return None, 'Spotify not connected (Studio > System > Spotify > Connect)'
    try:
        response = requests.post(SPOTIFY_TOKEN_URL, data={
            'grant_type': 'refresh_token',
            'refresh_token': refresh,
            'client_id': client['id'],
            'client_secret': client['secret'],
        }, timeout=15)
    except Exception as error:
        return None, f'Token refresh failed: {error}'
    if response.status_code != 200:
        return None, 'Spotify authorization expired - reconnect (Studio > System > Spotify)'
    data = response.json()
    _spotify_access['token'] = data.get('access_token')
    _spotify_access['expiry'] = time_module.time() + int(data.get('expires_in', 3600))
    if not _spotify_access['token']:
        return None, 'Spotify did not return an access token'
    return _spotify_access['token'], None


def _spotify_api(method, path, **kwargs):
    """Authenticated Spotify request. Returns (ok, data_or_error)."""
    import requests
    token, error = _spotify_fetch_access_token()
    if error:
        return False, error
    try:
        response = requests.request(
            method, f'{SPOTIFY_API_BASE}{path}',
            headers={'Authorization': f'Bearer {token}'},
            timeout=15, **kwargs)
    except Exception as error:
        return False, f'Spotify request failed: {error}'
    if response.status_code == 204:
        return True, {}
    if response.status_code == 404:
        return False, 'No active Spotify device - open Spotify on phone/PC first'
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code != 200:
        message = ''
        if isinstance(data, dict):
            message = ((data.get('error') or {}).get('message')
                       if isinstance(data.get('error'), dict)
                       else data.get('error')) or ''
        return False, message or 'Spotify request failed'
    return True, data


def _spotify_now():
    """Current playback normalized for the ESP screen. (payload, error)."""
    ok, data = _spotify_api('GET', '/me/player/currently-playing')
    if not ok:
        return None, data
    item = (data or {}).get('item') or {}
    artists = item.get('artists') or []
    return {
        'playing': bool((data or {}).get('is_playing')),
        'track': (item.get('name') or '').strip(),
        'artist': ', '.join(a.get('name', '') for a in artists if a.get('name')).strip(),
        'album': ((item.get('album') or {}).get('name') or '').strip(),
        'progress_ms': (data or {}).get('progress_ms') or 0,
        'duration_ms': item.get('duration_ms') or 0,
    }, None


@app.route('/api/spotify/status', methods=['GET'])
@_require_api_token
def spotify_status():
    return jsonify({
        'success': True,
        'connected': bool(_spotify_refresh_token()),
        'client_configured': bool(_spotify_client()['id']),
    })


@app.route('/api/spotify/auth-url', methods=['GET'])
@_require_api_token
def spotify_auth_url():
    import secrets
    import time as time_module
    from urllib.parse import urlencode
    client = _spotify_client()
    if not client['id']:
        return jsonify({'success': False,
                        'error': 'Set the Spotify client ID first (Studio > System > Spotify)'}), 400
    state = secrets.token_urlsafe(24)
    _spotify_oauth_states[state] = time_module.time() + 600
    params = urlencode({
        'client_id': client['id'],
        'redirect_uri': _spotify_redirect_uri(),
        'response_type': 'code',
        'scope': SPOTIFY_SCOPE,
        'state': state,
    })
    return jsonify({'success': True, 'url': f'{SPOTIFY_AUTH_URL}?{params}'})


@app.route('/api/spotify/callback')
def spotify_callback():
    import base64
    import requests
    import time as time_module
    code = (request.args.get('code') or '').strip()
    state = (request.args.get('state') or '').strip()
    error = request.args.get('error') or ''
    expiry = _spotify_oauth_states.pop(state, 0)
    if error:
        return _oauth_callback_page(False, f'Spotify refused: {error}')
    if not state or expiry < time_module.time():
        return _oauth_callback_page(False, 'Expired login attempt - try Connect again')
    if not code:
        return _oauth_callback_page(False, 'No authorization code received')
    client = _spotify_client()
    basic = base64.b64encode(f"{client['id']}:{client['secret']}".encode()).decode()
    try:
        response = requests.post(SPOTIFY_TOKEN_URL, data={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': _spotify_redirect_uri(),
        }, headers={'Authorization': f'Basic {basic}'}, timeout=15)
    except Exception as error:
        return _oauth_callback_page(False, f'Token exchange failed: {error}')
    if response.status_code != 200:
        return _oauth_callback_page(False, 'Spotify rejected the code - check client ID/secret')
    data = response.json()
    refresh = (data.get('refresh_token') or '').strip()
    if not refresh:
        return _oauth_callback_page(False, 'Spotify gave no refresh token - try again')
    global server_settings
    server_settings['spotify_refresh_token'] = refresh
    _persist_server_settings(server_settings)
    _spotify_access['token'] = data.get('access_token')
    _spotify_access['expiry'] = time_module.time() + int(data.get('expires_in', 3600))
    return _oauth_callback_page(True, 'Spotify connected - you can close this tab')


@app.route('/api/spotify/disconnect', methods=['POST'])
@_require_api_token
def spotify_disconnect():
    global server_settings
    server_settings.pop('spotify_refresh_token', None)
    _persist_server_settings(server_settings)
    _spotify_access['token'] = None
    _spotify_access['expiry'] = 0.0
    return jsonify({'success': True, 'message': 'Spotify disconnected'})


@app.route('/api/spotify/now', methods=['GET'])
@_require_api_token
def spotify_now():
    payload, error = _spotify_now()
    if error:
        return jsonify({'success': False, 'error': error}), 400
    return jsonify({'success': True, 'now': payload})


@app.route('/api/settings', methods=['GET', 'POST'])
@_require_api_token
def handle_settings():
    global server_settings
    log_request(f'{request.method} /api/settings')
    if request.method == 'POST':
        data = request.json or {}
        if not isinstance(data, dict):
            return jsonify({'success': False, 'error': 'Invalid settings data'}), 400
        allowed = {'ha_url', 'ha_token', 'server_port', 'auto_sync',
                   'home_city', 'home_country', 'home_lat', 'home_lon',
                   'prayer_method', 'clock_analog', 'show_temp',
                   'show_prayer', 'show_date', 'brightness', 'home_slots',
                   'google_client_id', 'google_client_secret',
                   'gcal_ical_url', 'spotify_client_id', 'spotify_client_secret',
                   'render_pages', 'transport', 'bt_only'} | DECK_SETTING_KEYS
        deck_changed = False
        for key, value in data.items():
            if key == 'home_slots' and isinstance(value, list):
                cleaned = [str(item).strip() for item in value[:4]
                           if isinstance(item, str)]
                server_settings[key] = cleaned
            elif key in allowed and isinstance(value, (str, int, bool)):
                if isinstance(value, str):
                    value = value.strip()
                if key == 'deck_wifi_ssid' and not value:
                    # An explicitly empty SSID means "forget this network".
                    if server_settings.pop('deck_wifi_ssid', None) is not None:
                        server_settings['deck_wifi_cleared'] = True
                        deck_changed = True
                    server_settings.pop('deck_wifi_pass', None)
                    continue
                if key == 'deck_wifi_pass' and not value:
                    # Blank password alone means "keep the saved one".
                    continue
                if key == 'deck_server_url' and value:
                    if not value.startswith(('http://', 'https://')):
                        value = 'http://' + value
                    if value.count(':') < 2:
                        value = value.rstrip('/') + ':8765'
                if key == 'deck_bg_color' and value:
                    value = str(value).strip()
                    if not value.startswith('#'):
                        value = '#' + value
                    if len(value) != 7:
                        continue
                if key == 'deck_command' and value not in DECK_COMMANDS:
                    continue
                if key == 'brightness' and isinstance(value, (int, float)):
                    value = max(10, min(100, int(value)))
                server_settings[key] = value
                if key in DECK_SETTING_KEYS or key == 'brightness':
                    deck_changed = True
        if data.get('deck_bg_custom') is False:
            # Following the profile again: a pinned color would only confuse the
            # Studio picker, the profile color wins from now on.
            server_settings.pop('deck_bg_color', None)
        if not server_settings.get('ha_url'):
            server_settings.pop('ha_url', None)
        if not server_settings.get('ha_token'):
            server_settings.pop('ha_token', None)
        if deck_changed:
            server_settings['deck_rev'] = int(server_settings.get('deck_rev') or 0) + 1
        _persist_server_settings(server_settings)
        bt_message = None
        if 'transport' in data:
            if _bt_enabled_setting():
                _, bt_message = _bt_start()
            else:
                _, bt_message = _bt_stop_after_delivery()
        reply = {'success': True, 'settings': _public_settings()}
        if bt_message:
            reply['message'] = bt_message
        return jsonify(reply)
    return jsonify({'success': True, 'settings': _public_settings()})


# ===== Bluetooth LE transport endpoints =====
@app.route('/api/bt/status', methods=['GET'])
@rate_limit
@_require_api_token
def bt_status():
    """Live state of the BLE link (used by the Studio transport toggle)."""
    log_request('GET /api/bt/status')
    return jsonify({'success': True,
                    'transport': 'bt' if _bt_enabled_setting() else 'wifi',
                    'bt_only': _bt_only_setting(),
                    'deck': _deck_status(),
                    'bt': _bt_bridge_status()})


@app.route('/api/bt/connect', methods=['POST'])
@rate_limit
@_require_api_token
def bt_connect():
    """Start the BLE bridge without changing the selected transport."""
    global server_settings
    log_request('POST /api/bt/connect')
    ok, message = _bt_start()
    return jsonify({'success': ok, 'message': message, 'bt': _bt_bridge_status()}), (200 if ok else 500)


@app.route('/api/bt/disconnect', methods=['POST'])
@rate_limit
@_require_api_token
def bt_disconnect():
    log_request('POST /api/bt/disconnect')
    ok, message = _bt_stop()
    return jsonify({'success': ok, 'message': message, 'bt': _bt_bridge_status()})


# ===== System: run in background (autostart at login) =====
AUTOSTART_LNK_NAME = 'NexusDeck.lnk'
SYSTEMD_UNIT_NAME = 'nexusdeck-companion.service'


def _server_launch_target():
    """Executable + args used to (re)launch this server (frozen exe or dev)."""
    if getattr(sys, 'frozen', False):
        return os.path.abspath(sys.executable), []
    return sys.executable, [os.path.abspath(__file__)]


def _autostart_windows_lnk():
    appdata = os.environ.get('APPDATA') or os.path.expanduser('~')
    startup = os.path.join(appdata, 'Microsoft', 'Windows', 'Start Menu',
                           'Programs', 'Startup')
    return os.path.join(startup, AUTOSTART_LNK_NAME)


def _run_powershell(script, timeout=20):
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    return subprocess.run(['powershell', '-NoProfile', '-EncodedCommand', encoded],
                          capture_output=True, text=True, timeout=timeout)


def autostart_supported():
    system = platform.system()
    if system == 'Windows':
        return True, 'Windows Startup folder (runs at logon)'
    if system == 'Linux':
        if shutil.which('systemctl'):
            return True, 'systemd user service (runs at login)'
        return False, 'systemctl not found (non-systemd system?)'
    return False, f'Unsupported platform: {system}'


def autostart_enabled():
    system = platform.system()
    if system == 'Windows':
        return os.path.exists(_autostart_windows_lnk())
    if system == 'Linux':
        try:
            result = subprocess.run(
                ['systemctl', '--user', 'is-enabled', SYSTEMD_UNIT_NAME],
                capture_output=True, text=True, timeout=10)
            return result.stdout.strip() == 'enabled'
        except Exception:
            return False
    return False


def _ps_string(value):
    """PowerShell single-quoted literal (backslashes stay literal)."""
    return "'" + str(value).replace("'", "''") + "'"


def set_autostart_windows(enabled):
    lnk = _autostart_windows_lnk()
    if not enabled:
        try:
            if os.path.exists(lnk):
                os.remove(lnk)
        except Exception as error:
            return False, f'Could not remove startup shortcut: {error}'
        return True, 'Removed from Windows startup'
    exe, args = _server_launch_target()
    try:
        os.makedirs(os.path.dirname(lnk), exist_ok=True)
    except Exception as error:
        return False, f'Could not access Startup folder: {error}'
    # Background launches start minimized (no console popup at logon)
    arg_str = ' '.join(f'"{a}"' for a in list(args) + ['--minimized'])
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut({_ps_string(lnk)}); "
        f"$sc.TargetPath = {_ps_string(exe)}; "
        f"$sc.Arguments = {_ps_string(arg_str)}; "
        f"$sc.WorkingDirectory = {_ps_string(os.path.dirname(exe))}; "
        "$sc.Description = 'NexusDeck Companion (background)'; "
        "$sc.Save(); Write-Output 'OK'"
    )
    try:
        result = _run_powershell(ps_script)
    except Exception as error:
        return False, f'Shortcut creation failed: {error}'
    if result.returncode == 0 and os.path.exists(lnk):
        return True, 'Added to Windows startup (runs in background at logon)'
    err = (result.stderr or '').strip()[:300]
    return False, f'Shortcut creation failed{": " + err if err else ""}'


def _systemd_unit_dir():
    return os.path.join(os.path.expanduser('~'), '.config', 'systemd', 'user')


def set_autostart_linux(enabled):
    unit_path = os.path.join(_systemd_unit_dir(), SYSTEMD_UNIT_NAME)
    if not enabled:
        for cmd in (['systemctl', '--user', 'disable', SYSTEMD_UNIT_NAME],
                    ['systemctl', '--user', 'daemon-reload']):
            try:
                subprocess.run(cmd, capture_output=True, timeout=15)
            except Exception:
                pass
        try:
            if os.path.exists(unit_path):
                os.remove(unit_path)
        except Exception as error:
            return False, f'Could not remove service file: {error}'
        return True, 'Background service disabled and removed'
    exe, args = _server_launch_target()
    parts = [exe] + list(args) + ['--minimized']
    exec_start = ' '.join(f'"{p}"' if ' ' in p else p for p in parts)
    unit = (
        '[Unit]\n'
        'Description=NexusDeck Companion Server\n'
        'After=network-online.target\n'
        'Wants=network-online.target\n'
        '\n'
        '[Service]\n'
        'Type=simple\n'
        f'ExecStart={exec_start}\n'
        'Restart=on-failure\n'
        'RestartSec=5\n'
        '\n'
        '[Install]\n'
        'WantedBy=default.target\n'
    )
    try:
        os.makedirs(_systemd_unit_dir(), exist_ok=True)
        with open(unit_path, 'w', encoding='utf-8') as f:
            f.write(unit)
        reload_result = subprocess.run(
            ['systemctl', '--user', 'daemon-reload'],
            capture_output=True, text=True, timeout=15)
        if reload_result.returncode != 0:
            return False, 'systemd daemon-reload failed (is a user session running?)'
        enable_result = subprocess.run(
            ['systemctl', '--user', 'enable', SYSTEMD_UNIT_NAME],
            capture_output=True, text=True, timeout=15)
        if enable_result.returncode != 0:
            err = (enable_result.stderr or '').strip()[:300]
            return False, f'systemctl enable failed{": " + err if err else ""}'
    except Exception as error:
        return False, f'Could not install service: {error}'
    return True, 'Background service installed (starts automatically at login)'


def set_autostart(enabled):
    system = platform.system()
    if system == 'Windows':
        return set_autostart_windows(enabled)
    if system == 'Linux':
        return set_autostart_linux(enabled)
    return False, f'Unsupported platform: {system}'


@app.route('/api/system/autostart', methods=['GET', 'POST'])
@rate_limit
@_require_api_token
def system_autostart():
    """Query or toggle 'run in background at login' for this computer."""
    log_request(f'{request.method} /api/system/autostart')
    if request.method == 'GET':
        supported, via = autostart_supported()
        return jsonify({
            'success': True,
            'supported': supported,
            'via': via,
            'platform': platform.system(),
            'enabled': autostart_enabled() if supported else False
        })
    data = request.json or {}
    enabled = bool(data.get('enabled', False))
    supported, via = autostart_supported()
    if not supported:
        return jsonify({'success': False, 'error': via}), 400
    success, message = set_autostart(enabled)
    return jsonify({
        'success': success,
        'enabled': autostart_enabled() if success else autostart_enabled(),
        'message': message if success else None,
        'error': None if success else message
    }), (200 if success else 400)


@app.route('/api/system/exit', methods=['POST'])
@rate_limit
@_require_api_token
def system_exit():
    """Shut the companion server down (local control from the web UI)."""
    log_request('POST /api/system/exit')
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return jsonify({'success': True, 'message': 'Server shutting down'})


# Home-page info cache: coords, (temp, ts), (key, timings, ts)
_home_cache = {'coords': None, 'coords_for': '', 'temp': (None, 0), 'prayer': (None, None, 0)}

PRAYER_ORDER = ['Fajr', 'Sunrise', 'Dhuhr', 'Asr', 'Maghrib', 'Isha']
PRAYER_SHORT = {'Fajr': 'FAJR', 'Sunrise': 'SHURUQ', 'Dhuhr': 'DHUHR',
                'Asr': 'ASR', 'Maghrib': 'MAGHRIB', 'Isha': 'ISHA'}


def _home_coords():
    """Resolve (lat, lon) from manual settings or city geocoding."""
    try:
        lat = float(server_settings.get('home_lat', ''))
        lon = float(server_settings.get('home_lon', ''))
        if -90 <= lat <= 90 and -180 <= lon <= 180 and (lat != 0 or lon != 0):
            return lat, lon, None
    except (TypeError, ValueError):
        pass
    city = (server_settings.get('home_city', '') or '').strip()
    country = (server_settings.get('home_country', '') or '').strip()
    if not city:
        return None, None, 'Home city not configured (set home_city via /api/settings)'
    key = f'{city}|{country}'.lower()
    if _home_cache.get('coords_for') == key and _home_cache.get('coords'):
        lat, lon = _home_cache['coords']
        return lat, lon, None
    import requests
    try:
        params = {'name': city, 'count': 1, 'language': 'en', 'format': 'json'}
        if country:
            params['country'] = country
        results = requests.get(
            'https://geocoding-api.open-meteo.com/v1/search',
            params=params, timeout=10).json().get('results') or []
        if not results:
            return None, None, f'City not found: {city}'
        lat, lon = float(results[0]['latitude']), float(results[0]['longitude'])
    except requests.RequestException as error:
        return None, None, f'Geocoding failed: {error}'
    _home_cache['coords'] = (lat, lon)
    _home_cache['coords_for'] = key
    return lat, lon, None


def _home_temperature(lat, lon):
    cached, ts = _home_cache.get('temp', (None, 0))
    if cached is not None and time.time() - ts < 600:
        return cached, None
    import requests
    try:
        current = requests.get(
            'https://api.open-meteo.com/v1/forecast',
            params={'latitude': lat, 'longitude': lon, 'current': 'temperature_2m'},
            timeout=10).json().get('current', {})
        temp = current.get('temperature_2m')
        if temp is None:
            return None, 'Temperature unavailable'
    except requests.RequestException as error:
        return None, f'Weather request failed: {error}'
    _home_cache['temp'] = (temp, time.time())
    return temp, None


def _home_next_prayer():
    city = (server_settings.get('home_city', '') or '').strip()
    country = (server_settings.get('home_country', '') or '').strip()
    if not city:
        return None, None, 'Home city not configured'
    try:
        method = int(server_settings.get('prayer_method', 5))
    except (TypeError, ValueError):
        method = 5
    if method < 0 or method > 15:
        method = 5
    today = datetime.now().strftime('%Y-%m-%d')
    key = f'{city}|{country}|{method}|{today}'
    cached = _home_cache.get('prayer')
    if cached and cached[0] == key and time.time() - cached[2] < 21600:
        timings = cached[1]
    else:
        import requests
        try:
            params = {'city': city, 'country': country or ' ', 'method': method}
            timings = requests.get(
                'https://api.aladhan.com/v1/timingsByCity',
                params=params, timeout=10).json().get('data', {}).get('timings')
            if not timings:
                return None, None, 'Prayer timings unavailable'
        except requests.RequestException as error:
            return None, None, f'Prayer request failed: {error}'
        _home_cache['prayer'] = (key, timings, time.time())
    now = datetime.now().strftime('%H:%M')
    for name in PRAYER_ORDER:
        moment = (timings.get(name) or '')[:5]
        if len(moment) == 5 and moment >= now:
            return PRAYER_SHORT[name], moment, None
    moment = (timings.get('Fajr') or '')[:5] or '--:--'
    return 'FAJR', moment, None


@app.route('/api/home-info', methods=['GET'])
@_require_api_token
def home_info():
    """Aggregated ESP32 home-page data: server time/date, outside temp, next prayer."""
    log_request('GET /api/home-info')
    now = datetime.now()
    lat, lon, geo_error = _home_coords()
    temp, temp_error = (None, geo_error)
    if lat is not None:
        temp, temp_error = _home_temperature(lat, lon)
    prayer_name, prayer_time, prayer_error = _home_next_prayer()
    try:
        brightness = int(server_settings.get('brightness', 100))
    except (TypeError, ValueError):
        brightness = 100
    brightness = max(10, min(brightness, 100))
    return jsonify({
        'success': True,
        'time': now.strftime('%H:%M:%S'),
        'date': now.strftime('%a %d %b').upper(),
        'temp_c': temp,
        'temp_error': temp_error,
        'next_prayer': prayer_name,
        'next_prayer_time': prayer_time,
        'prayer_error': prayer_error,
        'city': (server_settings.get('home_city', '') or ''),
        'clock_analog': bool(server_settings.get('clock_analog', True)),
        'show_temp': bool(server_settings.get('show_temp', True)),
        'show_prayer': bool(server_settings.get('show_prayer', True)),
        'show_date': bool(server_settings.get('show_date', True)),
        'render_pages': bool(server_settings.get('render_pages', False)),
        'brightness': brightness
    })


@app.route('/api/ha-entities', methods=['GET'])
@rate_limit
@_require_api_token
def ha_entities():
    """List Home Assistant entities (trimmed), optionally filtered by domain."""
    log_request('GET /api/ha-entities')

    domain = (request.args.get('domain') or '').strip().lower()
    ok, states, error = _ha_request('GET', '/api/states', None, '', timeout=15)
    if not ok:
        return jsonify({'success': False, 'error': error}), 400
    if not isinstance(states, list):
        return jsonify({'success': False, 'error': 'Unexpected Home Assistant response'}), 502

    entities = []
    for state in states:
        if not isinstance(state, dict):
            continue
        entity_id = state.get('entity_id', '')
        if not entity_id or '.' not in entity_id:
            continue
        if domain and not entity_id.startswith(domain + '.'):
            continue
        attributes = state.get('attributes') if isinstance(state.get('attributes'), dict) else {}
        entities.append({
            'entity_id': entity_id,
            'state': state.get('state', 'unknown'),
            'name': attributes.get('friendly_name', entity_id)
        })

    entities.sort(key=lambda item: item['entity_id'])
    return jsonify({'success': True, 'count': len(entities), 'entities': entities})



@app.route('/api/device-status', methods=['GET'])
@rate_limit
@_require_api_token
def device_status():
    """Report companion + ESP32 hardware sync status for the web UI."""
    log_request('GET /api/device-status')

    last_sync = esp32_device_state.get('last_sync')
    last_seen = esp32_device_state.get('last_seen')
    now = datetime.now()
    seconds_ago = None
    connected = False

    if last_sync:
        try:
            sync_time = datetime.fromisoformat(last_sync)
            seconds_ago = round((now - sync_time).total_seconds(), 1)
            connected = seconds_ago <= 20
        except ValueError:
            seconds_ago = None

    # The deck only pulls /api/get-profile when the profile hash changes, so
    # a live deck can go a long time without a sync. Its periodic health poll
    # (WiFi or BLE tunnel) is the real liveness signal.
    seconds_since_seen = None
    if last_seen:
        try:
            seen_time = datetime.fromisoformat(last_seen)
            seconds_since_seen = round((now - seen_time).total_seconds(), 1)
            if seconds_since_seen <= 45:
                connected = True
        except ValueError:
            seconds_since_seen = None

    bt_linked = False
    if _bt_enabled_setting():
        bt_linked = bool(_bt_bridge_status().get('connected'))
        if bt_linked:
            connected = True

    return jsonify({
        'success': True,
        'esp32': {
            'connected': connected,
            'last_sync': last_sync,
            'seconds_ago': seconds_ago,
            'last_seen': last_seen,
            'seconds_since_seen': seconds_since_seen,
            'profile_name': esp32_device_state.get('profile_name'),
            'button_count': esp32_device_state.get('button_count', 0),
            'bt_linked': bt_linked,
        },
        'profile_name': current_profile.get('name'),
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/set-profile', methods=['POST'])
@_require_api_token
def set_profile():
    """Update current profile from web interface"""
    global current_profile
    data = request.json

    log_request('POST /api/set-profile')

    if not data or 'buttons' not in data:
        return jsonify({
            'success': False,
            'error': 'Invalid profile data'
        }), 400

    data = grid_spans.normalize_profile_spans(data)
    current_profile = data
    _persist_profile(current_profile)
    # Remember every pushed profile by name so a later switch by name
    # opens the customized version, not the pristine preset file.
    if _valid_stored_profile(current_profile):
        known_profiles[current_profile['name']] = current_profile
        _persist_profiles_store()

    return jsonify({
        'success': True,
        'message': 'Profile updated'
    })


@app.route('/api/set-background', methods=['POST'])
@_require_api_token
def set_background():
    """Update ESP32 deck background color on the active profile."""
    global current_profile
    data = request.json or {}
    color = (data.get('backgroundColor') or data.get('color') or '').strip()

    log_request('POST /api/set-background', f'color={color}')

    if not re.match(r'^#[0-9a-fA-F]{6}$', color):
        return jsonify({
            'success': False,
            'error': 'backgroundColor must be a hex color like #000000'
        }), 400

    normalized = grid_spans.normalize_profile_spans(current_profile)
    normalized['backgroundColor'] = color
    current_profile = normalized
    _persist_profile(current_profile)
    if _valid_stored_profile(current_profile):
        known_profiles[current_profile['name']] = current_profile
        _persist_profiles_store()

    return jsonify({
        'success': True,
        'backgroundColor': color
    })

@app.route('/api/set-esp-ip', methods=['POST'])
@_require_api_token
def set_esp_ip():
    data = request.json
    esp_ip = data.get('ip')
    # حفظ الـ IP في ملف مؤقت أو في الذاكرة
    with open(os.path.join(STATE_DIR, 'esp_ip.txt'), 'w') as f:
        f.write(esp_ip)
    return jsonify({'success': True})


PROFILES_STORE_FILE = os.path.join(STATE_DIR, 'profiles_store.json')


def _valid_stored_profile(profile):
    return (isinstance(profile, dict) and isinstance(profile.get('name'), str)
            and profile.get('name') and isinstance(profile.get('buttons'), list))


def _load_profiles_store():
    """All customized profiles remembered by name (survive restarts)."""
    try:
        if os.path.exists(PROFILES_STORE_FILE):
            with open(PROFILES_STORE_FILE, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                return {name: grid_spans.normalize_profile_spans(profile)
                        for name, profile in data.items()
                        if _valid_stored_profile(profile)}
    except Exception:
        pass
    return {}


def _persist_profiles_store():
    try:
        _backup_state_file(PROFILES_STORE_FILE)
        _atomic_write_json(PROFILES_STORE_FILE, known_profiles)
        _audit_state_change('store', f"profiles={sorted(known_profiles.keys())}")
    except Exception as error:
        log_request('ERROR', f'persist profiles store: {str(error)}')


known_profiles = _load_profiles_store()
if _valid_stored_profile(current_profile):
    known_profiles.setdefault(current_profile['name'], current_profile)
    _persist_profiles_store()


# ===== WLED-style LED presets (server-managed, synced to the ESP32) =====
LED_PRESETS_FILE = os.path.join(STATE_DIR, 'led_presets.json')
LED_PRESET_MODES = ('off', 'solid', 'rainbow', 'breathe', 'chase', 'test', 'pixel',
                    'twinkle', 'confetti', 'comet', 'marquee', 'fire', 'gradient')


def _load_led_presets():
    """Presets {name: {mode, color, brightness, index}} for the WS2812B matrix."""
    if os.path.exists(LED_PRESETS_FILE):
        try:
            with open(LED_PRESETS_FILE, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _persist_led_presets(presets):
    try:
        _atomic_write_json(LED_PRESETS_FILE, presets)
        _audit_state_change('led-preset', f"presets={sorted(presets.keys())}")
    except Exception as error:
        log_request('ERROR', f'persist led presets: {error}')


@app.route('/api/led-presets', methods=['GET'])
@_require_api_token
def list_led_presets():
    """WLED-style presets + current master state; the ESP32 pulls this on every sync."""
    log_request('GET /api/led-presets')
    presets = _load_led_presets()
    items = [
        dict({'name': name}, **{key: value for key, value in cfg.items()
                                if key in ('mode', 'color', 'brightness', 'index')})
        for name, cfg in sorted(presets.items())
    ]
    state = _load_led_state()
    return jsonify({'success': True, 'presets': items, 'current': state,
                    'rev': state.get('rev', 0),
                    'update': _update_payload()})


# ===== LED master state (whole-strip control from the web Studio) =====
LED_STATE_FILE = os.path.join(STATE_DIR, 'led_state.json')


def _load_led_state():
    try:
        if os.path.exists(LED_STATE_FILE):
            with open(LED_STATE_FILE, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {'power': True, 'mode': 'solid', 'color': '#008080',
            'brightness': 40, 'index': 0, 'rev': 0}


def _persist_led_state(state):
    try:
        _backup_state_file(LED_STATE_FILE)
        _atomic_write_json(LED_STATE_FILE, state)
        _audit_state_change('led-state', f"mode={state.get('mode')} rev={state.get('rev')}")
    except Exception as error:
        log_request('ERROR', f'persist led state: {error}')


@app.route('/api/led-state', methods=['POST'])
@_require_api_token
def update_led_state():
    """Whole-strip master state from the Studio light panel (device applies on rev change)."""
    data = request.json or {}
    log_request('POST /api/led-state',
                f"power={data.get('power')} mode={data.get('mode')} rev={data.get('rev')}")
    state = _load_led_state()
    mode = str(data.get('mode') or state.get('mode') or 'solid').strip().lower()
    if mode not in LED_PRESET_MODES:
        return jsonify({'success': False,
                        'error': f'mode must be one of: {", ".join(LED_PRESET_MODES)}'}), 400
    try:
        brightness = int(data.get('brightness', state.get('brightness', 40)))
        index = int(data.get('index', state.get('index', 0)))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'brightness/index must be numbers'}), 400
    state.update({
        'power': bool(data.get('power', state.get('power', True))),
        'mode': mode,
        'color': str(data.get('color') or state.get('color') or '#008080')[:9],
        'brightness': max(0, min(brightness, 255)),
        'index': max(0, min(index, 63)),
        'rev': int(state.get('rev', 0)) + 1,
    })
    _persist_led_state(state)
    return jsonify({'success': True, 'message': 'LED state updated',
                    'rev': state['rev']})


app.add_url_rule('/api/led-state', 'update_led_state', update_led_state,
                 methods=['POST'])


# ===== Update check (GitHub Releases; cached, probed by companion + device + Studio) =====
UPDATE_REPO = os.environ.get('NEXUSDECK_UPDATE_REPO', 'mostafa-elwakil/NexusDeck')
UPDATE_CACHE_FILE = os.path.join(STATE_DIR, 'update_cache.json')
UPDATE_CHECK_TTL = 6 * 3600  # seconds between real GitHub probes
UPDATE_ERROR_TTL = 15 * 60  # retry sooner after an offline / failed probe
UPDATE_DOWNLOAD_PATTERNS = {
    'Windows': (re.compile(r'^NexusDeck-Setup-.*-windows-x64\.exe$', re.I),
                re.compile(r'^NexusDeck-.*-windows-x64\.zip$', re.I)),
    'Linux': (re.compile(r'^NexusDeck-.*-linux-x64\.tar\.gz$', re.I),),
}


def _load_update_cache():
    try:
        if os.path.exists(UPDATE_CACHE_FILE):
            with open(UPDATE_CACHE_FILE, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
            if isinstance(data, dict) and 'tag' in data:
                return data
    except Exception:
        pass
    return {}


def _persist_update_cache(cache):
    try:
        _atomic_write_json(UPDATE_CACHE_FILE, cache)
    except Exception as error:
        log_request('ERROR', f'persist update cache: {error}')


def _version_key(version):
    """'2.4.10' sorts numerically after '2.4.9' (compares int parts)."""
    try:
        parts = []
        for part in str(version).strip().lstrip('vV').split('.'):
            match = re.match(r'^(\d+)', part)
            if match:
                parts.append(int(match.group(1)))
        return tuple(parts)
    except (AttributeError, ValueError):
        return ()


def _release_page_url():
    return f'https://github.com/{UPDATE_REPO}/releases/latest'


def _pick_release_asset(release, system=None):
    """Pick the right download asset for this OS; None falls back to release page."""
    assets = release.get('assets') or []
    system = system or platform.system()
    for pattern in UPDATE_DOWNLOAD_PATTERNS.get(system, ()):
        matches = [asset for asset in assets
                   if pattern.match(str(asset.get('name') or ''))
                   and asset.get('browser_download_url')]
        if matches:
            # Prefer the fixed "-latest-" asset so the URL stays stable.
            latest = [asset for asset in matches
                      if '-latest-' in str(asset.get('name') or '').lower()]
            pick = (latest or matches)[0]
            return str(pick.get('browser_download_url'))
    return ''


def _probe_github_release():
    import requests
    response = requests.get(
        f'https://api.github.com/repos/{UPDATE_REPO}/releases/latest',
        headers={'Accept': 'application/vnd.github+json',
                 'User-Agent': f'NexusDeckCompanion/{SERVER_VERSION}'},
        timeout=10)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    release = response.json()
    tag = str(release.get('tag_name') or '').strip().lstrip('vV')
    if not tag:
        return None
    release_url = str(release.get('html_url') or _release_page_url())
    download_url = _pick_release_asset(release) or release_url
    return {
        'tag': tag,
        'version': tag,
        'name': str(release.get('name') or ''),
        'notes': str(release.get('body') or '')[:400],
        'url': download_url,
        'release_url': release_url,
        'checked_at': int(time.time()),
        'status': 'ok',
        'error': '',
    }


def _update_payload(force=False):
    """Current update info from cache; probes GitHub when the cache is stale."""
    def _base(available, info=None):
        info = info or {}
        latest = info.get('version') or info.get('tag') or SERVER_VERSION
        if info.get('status') == 'error':
            status = 'offline'
        elif available:
            status = 'update-available'
        else:
            status = 'up-to-date'
        return {
            'available': bool(available),
            'latest': latest,
            'current': SERVER_VERSION,
            'name': info.get('name', ''),
            'notes': info.get('notes', ''),
            'url': info.get('url', ''),
            'release_url': info.get('release_url') or _release_page_url(),
            'checked_at': int(info.get('checked_at', 0) or 0),
            'status': status,
            'error': info.get('error', ''),
        }

    cache = _load_update_cache()
    ttl = UPDATE_ERROR_TTL if cache.get('status') == 'error' else UPDATE_CHECK_TTL
    fresh = (int(cache.get('checked_at') or 0) > time.time() - ttl)
    if fresh and not force:
        return _base(_version_key(cache.get('tag', '')) > _version_key(SERVER_VERSION), cache)
    try:
        info = _probe_github_release()
        if info is None:  # repo without releases yet: long negative cache
            info = {'tag': SERVER_VERSION, 'version': SERVER_VERSION,
                    'name': '', 'notes': '', 'url': '',
                    'release_url': _release_page_url(),
                    'checked_at': int(time.time()),
                    'status': 'no-releases', 'error': ''}
        else:
            info = dict(info)
            info.setdefault('checked_at', int(time.time()))
            info.setdefault('name', '')
            info.setdefault('notes', '')
            info.setdefault('url', '')
            info.setdefault('release_url', _release_page_url())
            info['error'] = ''
        _persist_update_cache(info)
        return _base(_version_key(info.get('tag', '')) > _version_key(SERVER_VERSION), info)
    except Exception as error:
        message = str(error) or error.__class__.__name__
        log_request('ERROR', f'update probe: {message}')
        # Short negative cache so a flaky/offline connection does not slow the
        # device's 3 s sync loop with a doomed probe every cycle, while still
        # recovering within minutes once the network is back. Keep the last
        # known release info so a previously detected update stays visible.
        previous = _load_update_cache()
        info = {
            'tag': previous.get('tag') or SERVER_VERSION,
            'version': previous.get('version') or previous.get('tag') or SERVER_VERSION,
            'name': previous.get('name', ''),
            'notes': previous.get('notes', ''),
            'url': previous.get('url', ''),
            'release_url': previous.get('release_url') or _release_page_url(),
            'checked_at': int(time.time()),
            'status': 'error',
            'error': message[:200],
        }
        _persist_update_cache(info)
        available = _version_key(info.get('tag', '')) > _version_key(SERVER_VERSION)
        return _base(available, info)


@app.route('/api/update-check', methods=['GET'])
def update_check():
    """Latest GitHub release vs the running SERVER_VERSION (cached 6 h)."""
    force = request.args.get('force') == '1'
    log_request('GET /api/update-check', f"force={force}")
    return jsonify({'success': True, 'update': _update_payload(force)})


_update_last_notice = {'version': '', 'error': ''}


def _check_update_in_background():
    """Probe GitHub from the companion itself (startup + every 6 h)."""
    payload = _update_payload()
    if payload.get('available'):
        version = str(payload.get('latest') or '')
        if version and version != _update_last_notice['version']:
            _update_last_notice['version'] = version
            _update_last_notice['error'] = ''
            target = payload.get('url') or payload.get('release_url') or ''
            print(f"[UPDATE] NexusDeck v{version} is available (running v{SERVER_VERSION})"
                  + (f' - {target}' if target else ''), flush=True)
    elif payload.get('error'):
        message = str(payload.get('error') or '')
        if message != _update_last_notice['error']:
            _update_last_notice['error'] = message
            print(f'[UPDATE] GitHub check failed: {message}', flush=True)
    else:
        _update_last_notice['version'] = ''
        _update_last_notice['error'] = ''
    return payload


def _start_update_watcher():
    """Daemon thread: the companion checks GitHub even when no browser is open."""
    def _loop():
        time.sleep(5)  # let the server/network come up first
        while True:
            try:
                payload = _check_update_in_background()
            except Exception as error:
                log_request('ERROR', f'update watcher: {error}')
                payload = {'status': 'offline'}
            delay = UPDATE_ERROR_TTL if payload.get('status') == 'offline' else UPDATE_CHECK_TTL
            time.sleep(delay)

    thread = threading.Thread(target=_loop, name='nexusdeck-update-watch',
                              daemon=True)
    thread.start()
    return thread


def update_led_presets():
    """Save or delete a named preset ('save' | 'delete')."""
    data = request.json or {}
    log_request('POST /api/led-presets', f"op={data.get('op')} name={data.get('name')}")
    op = str(data.get('op') or '').strip().lower()
    name = str(data.get('name') or '').strip()[:32]
    if not name:
        return jsonify({'success': False, 'error': 'Preset name required'}), 400
    presets = _load_led_presets()
    if op == 'delete':
        if name not in presets:
            return jsonify({'success': False, 'error': f'Unknown preset: {name}'}), 404
        presets.pop(name, None)
        _persist_led_presets(presets)
        return jsonify({'success': True, 'message': f'Deleted preset: {name}',
                        'count': len(presets)})
    if op != 'save':
        return jsonify({'success': False, 'error': "op must be 'save' or 'delete'"}), 400
    mode = str(data.get('mode') or 'solid').strip().lower()
    if mode not in LED_PRESET_MODES:
        return jsonify({'success': False,
                        'error': f'mode must be one of: {", ".join(LED_PRESET_MODES)}'}), 400
    try:
        brightness = int(data.get('brightness') or 40)
        index = int(data.get('index') or 0)
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'brightness/index must be numbers'}), 400
    presets[name] = {
        'mode': mode,
        'color': str(data.get('color') or '#008080')[:9],
        'brightness': max(0, min(brightness, 255)),
        'index': max(0, min(index, 63)),
    }
    _persist_led_presets(presets)
    return jsonify({'success': True, 'message': f'Saved preset: {name}',
                    'count': len(presets)})


app.add_url_rule('/api/led-presets', 'update_led_presets', update_led_presets,
                 methods=['POST'])


def _list_all_profiles():
    """Ordered profile list: remembered customizations override same-named
    presets, then remaining presets sorted by filename. The live current
    profile always wins so a switch by name never opens a stale default."""
    presets_dir = os.path.join(SIMULATOR_DIR, 'presets')
    preset_files = sorted([f for f in os.listdir(presets_dir) if f.endswith('.json')]) if os.path.exists(presets_dir) else []

    all_profiles = []
    for pf in preset_files:
        try:
            with open(os.path.join(presets_dir, pf), 'r', encoding='utf-8') as f:
                all_profiles.append(grid_spans.normalize_profile_spans(json.load(f)))
        except Exception:
            pass

    for name, profile in known_profiles.items():
        normalized = grid_spans.normalize_profile_spans(profile)
        for index, existing in enumerate(all_profiles):
            if existing.get('name') == name:
                all_profiles[index] = normalized
                break
        else:
            all_profiles.append(normalized)

    current_name = current_profile.get('name', '')
    if current_name and _valid_stored_profile(current_profile):
        normalized_current = grid_spans.normalize_profile_spans(current_profile)
        for index, existing in enumerate(all_profiles):
            if existing.get('name') == current_name:
                all_profiles[index] = normalized_current
                break
        else:
            all_profiles.insert(0, normalized_current)
    return all_profiles


@app.route('/api/profiles', methods=['GET'])
@_require_api_token
def list_profiles():
    """Ordered profile names for the ESP32 home page (P1-P4 buttons)."""
    log_request('GET /api/profiles')
    profiles = _list_all_profiles()
    names = [p.get('name', '') for p in profiles]
    configured = server_settings.get('home_slots', '')
    if isinstance(configured, str):
        try:
            configured = json.loads(configured)
        except ValueError:
            configured = []
    if not isinstance(configured, list):
        configured = []
    slots = []
    for i in range(4):
        name = configured[i].strip() if i < len(configured) and isinstance(configured[i], str) else ''
        slots.append(name if name else (names[i] if i < len(names) else ''))
    return jsonify({
        'success': True,
        'current': current_profile.get('name', ''),
        'profiles': names,
        'slots': slots
    })


@app.route('/api/execute-action', methods=['POST'])
@rate_limit
@_require_api_token
def execute_action():
    """Execute action triggered from ESP32 or web interface"""
    data = request.json
    if not data:
        return jsonify({
            'success': False,
            'error': 'No JSON data provided'
        }), 400
    
    action_type = data.get('actionType', '').strip()
    action_data = data.get('actionData', '{}')

    if isinstance(action_data, str):
        try:
            action_config = json.loads(action_data) if action_data else {}
        except json.JSONDecodeError:
            return jsonify({
                'success': False,
                'error': 'Invalid action data JSON'
            }), 400
    else:
        action_config = action_data or {}

    log_request('POST /api/execute-action', f'type={action_type}')

    if not action_type:
        return jsonify({
            'success': False,
            'error': 'Action type not provided'
        }), 400

    try:
        if action_type == 'open_url':
            url = action_config.get('url', '').strip()
            valid, error = validate_url(url)
            if not valid:
                return jsonify({'success': False, 'error': f'Invalid URL: {error}'}), 400
            success, message = execute_open_url(url, action_config.get('browser', ''))
            return jsonify({
                'success': success,
                'message': message,
                'error': None if success else message
            }), (200 if success else 400)

        elif action_type == 'open_app':
            success, message = execute_open_app(action_config.get('app', ''), action_config.get('args', []))
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type == 'keyboard_shortcut':
            success, message = execute_keyboard_shortcut(action_config.get('keys', ''))
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type == 'macro':
            success, message = execute_macro(action_config.get('steps', []))
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type == 'home_assistant':
            success, message = execute_home_assistant(action_config)
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type == 'run_command':
            success, message, output = execute_run_command(
                action_config.get('command', ''),
                action_config.get('shell', 'powershell')
            )
            return jsonify({
                'success': success,
                'message': message if success else None,
                'output': output if success else message,
                'error': None if success else message
            }), (200 if success else 400)

        elif action_type == 'obs_control':
            success, message = execute_obs_action({
                **action_config,
                'operation': action_config.get('operation', '')
            })
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type == 'ping':
            success, message, latency = execute_ping(action_config.get('host', '8.8.8.8'))
            return jsonify({
                'success': success,
                'message': message,
                'latency': latency,
                'error': None if success else message
            }), (200 if success else 400)

        elif action_type == 'spotify':
            operation = (action_config.get('operation', '')
                         if isinstance(action_config, dict) else '').strip()
            if operation == 'now':
                payload, error = _spotify_now()
                if error:
                    return jsonify({'success': False, 'error': error}), 400
                track = payload.get('track') or 'Nothing playing'
                artist = payload.get('artist') or ''
                message = f"{track} - {artist}".strip(' -')
                return jsonify({'success': True, 'message': message, 'now': payload})
            paths = {'play': ('PUT', '/me/player/play'),
                     'pause': ('PUT', '/me/player/pause'),
                     'next': ('POST', '/me/player/next'),
                     'previous': ('POST', '/me/player/previous'),
                     'toggle': (None, None)}
            if operation == 'toggle':
                current, error = _spotify_now()
                if error:
                    return jsonify({'success': False, 'error': error}), 400
                operation = 'pause' if current.get('playing') else 'play'
            if operation not in paths:
                return jsonify({'success': False,
                                'error': f'Unknown spotify operation: {operation}'}), 400
            method, api_path = paths[operation]
            ok, result = _spotify_api(method, api_path)
            if not ok:
                return jsonify({'success': False, 'error': result}), 400
            return jsonify({'success': True, 'message': f'Spotify: {operation}'})

        elif action_type == 'audio_volume':
            try:
                message, status = audio_control.perform_volume_action(action_config)
            except audio_control.AudioControlError as error:
                return _audio_error_response(error)
            return jsonify({
                'success': True,
                'message': message,
                'audio': status,
            })

        elif action_type == 'audio_output':
            try:
                message, status = audio_control.perform_output_action(action_config)
            except audio_control.AudioControlError as error:
                return _audio_error_response(error)
            return jsonify({
                'success': True,
                'message': message,
                'audio': status,
            })

        elif action_type == 'calendar':
            events, error = _calendar_events(5)
            if error:
                return jsonify({'success': False, 'error': error}), 400
            first = events[0] if events else None
            message = (f"{first['when']} - {first['summary']}" if first
                       else 'No upcoming events')
            return jsonify({'success': True, 'message': message, 'events': events})

        elif action_type == 'http_check':
            success, message, status = execute_http_check(
                action_config.get('url', ''),
                action_config.get('method', 'GET')
            )
            return jsonify({
                'success': success,
                'message': message,
                'status': status,
                'error': None if success else message
            }), (200 if success else 400)

        elif action_type == 'switch_profile':
            global current_profile
            # Check if specific profile name was requested in actionData
            target_name = action_config.get('name', '').strip().lower()

            all_profiles = _list_all_profiles()

            new_profile = None
            if target_name:
                # Try to find specific profile
                for p in all_profiles:
                    if p.get('name', '').lower() == target_name:
                        new_profile = p
                        break
                if not new_profile:
                    print(f"DEBUG: Profile '{target_name}' not found")
            
            if not new_profile:
                # Cycle to next
                current_name = current_profile.get('name', '')
                curr_idx = 0
                for idx, p in enumerate(all_profiles):
                    if p.get('name', '') == current_name:
                        curr_idx = idx
                        break
                next_idx = (curr_idx + 1) % len(all_profiles) if all_profiles else 0
                new_profile = all_profiles[next_idx] if all_profiles else current_profile
                print(f"DEBUG: Cycling to next profile: {new_profile.get('name')}")
            
            current_profile = grid_spans.normalize_profile_spans(new_profile)
            _persist_profile(current_profile)
            return jsonify({'success': True, 'message': f'Switched to profile: {current_profile.get("name")}'})

        elif action_type == 'docker_command':
            success, message, output = execute_docker_command(
                action_config.get('dockerAction', ''),
                action_config.get('container', '')
            )
            return jsonify({
                'success': success,
                'message': message if success else None,
                'output': output if success else message,
                'error': None if success else message
            }), (200 if success else 400)

        elif action_type == 'copy_text':
            success, message = execute_copy_text(action_config.get('text', ''))
            return jsonify({'success': success, 'message': message, 'error': None if success else message}), (200 if success else 400)

        elif action_type in ('custom', 'navigate', 'widget'):
            return jsonify({
                'success': False,
                'error': f'Action type "{action_type}" can only run in the browser simulator'
            }), 400

        elif action_type == 'ws2812':
            return jsonify({
                'success': True,
                'message': 'WS2812 LED command runs on the ESP32 (tap the button on the device)'
            }), 200

        return jsonify({
            'success': False,
            'error': f'Unsupported action type: {action_type}'
        }), 400

    except json.JSONDecodeError:
        return jsonify({
            'success': False,
            'error': 'Invalid action data JSON'
        }), 400
    except subprocess.TimeoutExpired:
        return jsonify({
            'success': False,
            'error': 'Action timeout (10s)'
        }), 408
    except Exception as e:
        log_request('ERROR', f'execute_action: {str(e)}')
        return jsonify({
            'success': False,
            'error': 'Action execution failed'
        }), 500

@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors"""
    return jsonify({
        'success': False,
        'error': 'Endpoint not found'
    }), 404

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    log_request('ERROR', f'Internal error: {str(error)}')
    return jsonify({
        'success': False,
        'error': 'Internal server error'
    }), 500

def _minimize_own_console():
    """Minimize this process's console window (Windows, `--minimized` flag).

    Used for background/autostart launches so no console window pops up.
    Safe no-op on other platforms or on failure.
    """
    try:
        if platform.system() != 'Windows':
            return
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
    except Exception:
        pass


_INSTANCE_LOCK = None


def _ensure_single_instance():
    """Exit if another server already holds the port.

    Prevents stacked duplicates (autostart + manual launch) from racing
    over the same state files.
    """
    global _INSTANCE_LOCK
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(('127.0.0.1', PORT))
    except OSError:
        message = (f"Another NexusDeck server is already running on port {PORT} - exiting.")
        print(message)
        try:
            # GUI pop-up only for the frozen exe: a modal dialog inside
            # tests / console runs would block forever waiting for a click.
            if platform.system() == 'Windows' and getattr(sys, 'frozen', False):
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    0, message + "\n\nDouble-click NexusDeck again to reopen its window.",
                    "NexusDeck", 0x40)
        except Exception:
            pass
        sys.exit(1)
    _INSTANCE_LOCK = sock


def _redirect_output_to_log():
    """Windowed frozen builds have no console (sys.stdout is None).

    Redirect all prints to companion.log next to the executable so the
    server never crashes on print() and logs stay inspectable.
    Returns True when redirected.
    """
    try:
        if not getattr(sys, 'frozen', False):
            return False
        if sys.stdout is not None and sys.stderr is not None:
            return False
        log_path = os.path.join(STATE_DIR, 'companion.log')
        log_file = open(log_path, 'a', encoding='utf-8', errors='replace')
        sys.stdout = log_file
        sys.stderr = log_file
        return True
    except Exception:
        return False


def _tls_cert_paths():
    return (os.path.join(STATE_DIR, 'nexusdeck.crt'),
            os.path.join(STATE_DIR, 'nexusdeck.key'))


def _ensure_tls_cert():
    """Self-signed cert for CN=nexusdeck (+localhost/LAN IPs). Returns (crt, key) or (None, None)."""
    crt_path, key_path = _tls_cert_paths()
    if os.path.exists(crt_path) and os.path.exists(key_path):
        return crt_path, key_path
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID
    except ImportError:
        print('[TLS] cryptography package missing (pip install cryptography)')
        return None, None
    import socket as socket_module
    from datetime import datetime, timedelta
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    names = [x509.DNSName('nexusdeck'), x509.DNSName('localhost'),
             x509.IPAddress(__import__('ipaddress').IPv4Address('127.0.0.1'))]
    try:
        hostname = socket_module.gethostname()
        for info in socket_module.getaddrinfo(hostname, None, socket_module.AF_INET):
            try:
                ip = info[4][0]
                if not ip.startswith('127.'):
                    names.append(x509.IPAddress(__import__('ipaddress').IPv4Address(ip)))
            except ValueError:
                pass
    except OSError:
        pass
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'nexusdeck')])
    now = datetime.utcnow()
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(issuer)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now).not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(names), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    try:
        with open(crt_path, 'wb') as handle:
            handle.write(cert.public_bytes(serialization.Encoding.PEM))
        with open(key_path, 'wb') as handle:
            handle.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()))
    except OSError as error:
        print(f'[TLS] cannot write cert: {error}')
        return None, None
    print(f'[TLS] generated self-signed cert {crt_path}')
    print('[TLS] first visit warns NET::ERR_CERT_AUTHORITY_INVALID: '
          'Advanced > Proceed, or trust it (tools/trust-cert.ps1 as admin)')
    return crt_path, key_path


def _default_https_enabled():
    """https://nexusdeck/ is the primary UI now; disable with NEXUSDECK_HTTPS=0."""
    raw = (os.environ.get('NEXUSDECK_HTTPS', '') or '').strip().lower()
    return raw not in ('0', 'false', 'no', 'off')


def _maybe_start_https():
    """Start an HTTPS listener alongside plain HTTP (ESP32 keeps using HTTP).

    Returns the HTTPS port or None. ON by default (https://nexusdeck/),
    disable with NEXUSDECK_HTTPS=0; optional NEXUSDECK_HTTPS_PORT
    (default 443, falls back to 8443).
    """
    if not _default_https_enabled():
        return None
    crt_path, key_path = _ensure_tls_cert()
    if not crt_path:
        return None
    try:
        wanted = int(os.environ.get('NEXUSDECK_HTTPS_PORT', '443') or 443)
    except ValueError:
        wanted = 443
    from werkzeug.serving import run_simple
    for port in [wanted] + ([8443] if wanted != 8443 else []):
        try:
            thread = threading.Thread(
                target=run_simple,
                kwargs={'hostname': HOST, 'port': port, 'application': app,
                        'ssl_context': (crt_path, key_path),
                        'threaded': True, 'use_reloader': False},
                daemon=True, name='nexusdeck-https')
            thread.start()
            import time as time_module
            time_module.sleep(1.0)
            if thread.is_alive():
                print(f'[TLS] HTTPS on https://nexusdeck{"" if port == 443 else ":" + str(port)}/ '
                      f'(HTTP stays on :{PORT} for the ESP32)')
                return port
        except OSError as error:
            print(f'[TLS] port {port} unavailable ({error}); '
                  + ('run as admin for :443' if port == 443 else 'trying next'))
            continue
    print('[TLS] no HTTPS port available')
    return None



# ===== Desktop shell (native window instead of browser) =====
def _probe_text(url, timeout=1.5, context=None, marker=''):
    """GET url (bypassing system proxies) and return its body if marker matches."""
    try:
        import urllib.request
        handlers = [urllib.request.ProxyHandler({})]
        if context is not None:
            handlers.append(urllib.request.HTTPSHandler(context=context))
        opener = urllib.request.build_opener(*handlers)
        with opener.open(url, timeout=timeout) as response:
            if getattr(response, 'status', 200) != 200:
                return ''
            body = response.read(8192).decode('utf-8', 'ignore')
            if marker and marker not in body:
                return ''
            return body
    except Exception:
        return ''


def _probe_health(url, timeout=1.5, context=None):
    """Return the health JSON text if a NexusDeck server answers at url."""
    return _probe_text(url, timeout=timeout, context=context, marker='NexusDeck')


def _probe_ui(url, timeout=1.5, context=None):
    """True when NexusDeck's Studio UI (not just the API) is served at url."""
    return bool(_probe_text(url, timeout=timeout, context=context,
                            marker='<title>NexusDeck'))


def _https_works(port=443):
    """True when the HTTPS URL on port is reachable with a trusted cert."""
    try:
        import ssl
        context = ssl.create_default_context()
        host = 'nexusdeck' if port == 443 else f'nexusdeck:{port}'
        return bool(_probe_health(f'https://{host}/api/health', timeout=2.5,
                                  context=context))
    except Exception:
        return False


def _https_primary_works():
    return _https_works(443)


_HTTPS_UNSET = object()


def _desktop_target_url(https_port=_HTTPS_UNSET):
    """Pick the same-origin URL the browser UI normally uses.

    Prefer https://nexusdeck/ only when our own HTTPS listener is up and its
    certificate is trusted (keeps OAuth redirect URIs on the registered host);
    otherwise fall back to plain HTTP on localhost.
    """
    if https_port is _HTTPS_UNSET:
        # Unknown instance; only use HTTPS when the default port is in play.
        if PORT == 8765 and _default_https_enabled() and _https_primary_works():
            return 'https://nexusdeck/'
        return f'http://localhost:{PORT}/'
    if https_port:
        if _https_works(https_port):
            suffix = '' if https_port == 443 else f':{https_port}'
            return f'https://nexusdeck{suffix}/'
    return f'http://localhost:{PORT}/'


def _existing_instance_url():
    """Return the running instance URL, or None when the port is free/broken."""
    base = f'http://127.0.0.1:{PORT}'
    if not _probe_health(base + '/api/health', timeout=1.2):
        return None
    if not _probe_ui(base + '/', timeout=1.5):
        return None
    return _desktop_target_url()


def _is_headless_launch(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if '--minimized' in args or '--headless' in args:
        return True
    env = (os.environ.get('NEXUSDECK_HEADLESS') or '').strip().lower()
    return env in ('1', 'true', 'yes', 'on')


def _wants_browser(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    return '--browser' in args


def _start_http_server_thread():
    """Run the Flask app in a daemon thread so the main thread can host the GUI."""
    from werkzeug.serving import make_server
    httpd = make_server(HOST, PORT, app, threaded=True)
    thread = threading.Thread(target=httpd.serve_forever,
                              name='nexusdeck-http', daemon=True)
    thread.start()
    deadline = time.time() + 12.0
    while time.time() < deadline:
        if _probe_health(f'http://127.0.0.1:{PORT}/api/health', timeout=1.0):
            return httpd, thread
        time.sleep(0.15)
    raise RuntimeError('HTTP server did not become ready in time')


def _desktop_storage_path():
    path = os.path.join(STATE_DIR, 'window')
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def _desktop_icon_path():
    for candidate in (
        os.path.join(RESOURCE_DIR, 'assets', 'nexusdeck.ico'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'nexusdeck.ico'),
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _keep_server_alive(thread):
    """Keep the companion server running after its window closes."""
    try:
        while thread.is_alive():
            thread.join(1.0)
    except KeyboardInterrupt:
        print('\n\n✋ Server stopped by user')


def _run_desktop_client(url):
    """Open a desktop window attached to an already-running companion."""
    try:
        desktop_app.run_desktop_window(
            url,
            title='NexusDeck',
            icon=_desktop_icon_path(),
            storage_path=_desktop_storage_path(),
            watchdog_url=f'http://127.0.0.1:{PORT}/api/health',
        )
        return 'closed'
    except Exception as error:
        print(f'[DESKTOP] native window unavailable: {error}')
    if desktop_app.open_app_window(url, storage_path=_desktop_storage_path()):
        print('[DESKTOP] opened dedicated app window (Chromium --app)')
        return 'app-window'
    print('[DESKTOP] no desktop shell available; opening default browser')
    desktop_app.open_browser_window(url)
    return 'browser'


def _run_desktop_server(url, http_thread):
    """Host the native window in this process; server thread keeps running."""
    try:
        desktop_app.run_desktop_window(
            url,
            title='NexusDeck',
            icon=_desktop_icon_path(),
            storage_path=_desktop_storage_path(),
        )
        print('[DESKTOP] window closed - companion server keeps running in the background')
        _keep_server_alive(http_thread)
        return
    except Exception as error:
        print(f'[DESKTOP] native window unavailable: {error}')
    if desktop_app.open_app_window(url, storage_path=_desktop_storage_path()):
        print('[DESKTOP] opened dedicated app window (Chromium --app)')
        _keep_server_alive(http_thread)
        return
    print('[DESKTOP] no desktop shell available; opening default browser')
    desktop_app.open_browser_window(url)
    _keep_server_alive(http_thread)


if __name__ == '__main__':
    _redirect_output_to_log()
    # Installer hook: create the self-signed cert + key, then exit.
    # Used by setup.iss so https://nexusdeck/ is trusted BEFORE first launch.
    if '--ensure-cert' in sys.argv[1:]:
        _crt, _key = _ensure_tls_cert()
        sys.exit(0 if _crt else 1)
    if '--minimized' in sys.argv[1:]:
        _minimize_own_console()
    # Make console output encoding-safe on Windows (prevents UnicodeEncodeError
    # with cp1252/cp850 consoles or redirected output when printing emojis)
    for _stream in (sys.stdout, sys.stderr):
        try:
            if _stream and hasattr(_stream, 'reconfigure'):
                _stream.reconfigure(errors='replace')
        except Exception:
            pass

    headless = _is_headless_launch()
    force_browser = _wants_browser()

    # If NexusDeck is already serving (e.g. autostart in the background or a
    # window was closed to the background), attach a new desktop window to it
    # instead of failing with "port in use".
    existing_url = _existing_instance_url()
    if existing_url:
        if headless:
            print(f"[NexusDeck] already running at {existing_url} - nothing to do")
            sys.exit(0)
        if force_browser:
            import webbrowser
            webbrowser.open(existing_url)
            sys.exit(0)
        print(f"[DESKTOP] NexusDeck is already running - opening window for {existing_url}")
        _run_desktop_client(existing_url)
        sys.exit(0)

    print("=" * 70)
    print(f"NexusDeck Companion Server v{SERVER_VERSION}")
    print("=" * 70)
    print(f"Platform: {platform.system()} {platform.release()}")
    print(f"Python: {platform.python_version()}")
    print(f"Server URL: http://localhost:{PORT}")
    print(f"Rate Limit: {RATE_LIMIT_REQUESTS} requests per {RATE_LIMIT_PERIOD}s")
    print("=" * 70)
    print("⚙️  Security Features Enabled:")
    print("  ✅ Rate Limiting (100 req/min per IP)")
    print("  ✅ CORS Restricted (localhost only)")
    print("  ✅ Input Validation & Sanitization")
    print("  ✅ Command Injection Protection")
    print("  ✅ Output Size Limits (5KB max)")
    print("  ✅ Timeout Protection (30s max)")
    print("=" * 70)
    print("Press Ctrl+C to stop the server")
    print("=" * 70)

    _ensure_single_instance()
    _ensure_api_token()
    _start_update_watcher()
    if _bt_enabled_setting():
        _ok, _message = _bt_start()
        print(f'[BT] {_message}')
    https_port = _maybe_start_https()
    print(f'[STATE] dir={STATE_DIR}')
    for info in _state_files_info():
        print(f"[STATE] {info['name']} size={info['size']} "
              f"mtime={info['mtime']} sha={info['sha']}")
    try:
        audit_path = os.path.join(STATE_DIR, AUDIT_LOG_NAME)
        with open(audit_path, 'r', encoding='utf-8') as handle:
            audit_lines = handle.read().splitlines()
        if len(audit_lines) > 500:
            with open(audit_path, 'w', encoding='utf-8') as handle:
                handle.write('\n'.join(audit_lines[-400:]) + '\n')
    except OSError:
        pass

    if headless:
        print('[MODE] background server (no window)')
        try:
            app.run(host=HOST, port=PORT, debug=False, threaded=True)
        except KeyboardInterrupt:
            print("\n\n✋ Server stopped by user")
        except Exception as e:
            print(f"\n\n❌ Server error: {e}")
        sys.exit(0)

    desktop_url = _desktop_target_url(https_port)

    if force_browser:
        import webbrowser
        print(f'[MODE] browser ({desktop_url})')
        threading.Timer(2.0, lambda: webbrowser.open(desktop_url)).start()
        try:
            app.run(host=HOST, port=PORT, debug=False, threaded=True)
        except KeyboardInterrupt:
            print("\n\n✋ Server stopped by user")
        except Exception as e:
            print(f"\n\n❌ Server error: {e}")
        sys.exit(0)

    # Default: native desktop window (the Flask server runs in a daemon
    # thread; the GUI owns the main thread, which WebView2/WinForms requires).
    print(f'[MODE] desktop window ({desktop_url})')
    try:
        _httpd, _http_thread = _start_http_server_thread()
    except Exception as error:
        print(f'[DESKTOP] could not start server thread: {error}')
        sys.exit(1)
    _run_desktop_server(desktop_url, _http_thread)
    sys.exit(0)
