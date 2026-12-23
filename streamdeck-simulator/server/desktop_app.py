"""Native desktop window shell for NexusDeck.

The companion server already ships a complete HTML/CSS/JS Studio + deck UI.
This module hosts that same UI inside a real desktop window instead of a
browser tab:

* Windows: pywebview with the Edge WebView2 runtime (bundled in the release
  executable) - a native WinForms window with the NexusDeck icon.
* Linux: pywebview when available (GTK/WebKit2), otherwise a dedicated
  Chromium/Chrome/Edge ``--app=`` window, which has no tabs or address bar.
* Last resort: the system default browser (only if no desktop shell exists).

External links (GitHub, OAuth logins, downloads) are opened in the user's
normal browser through the exposed ``open_external`` JS API, so the desktop
window never navigates away from the local Studio UI.
"""

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

_ALLOWED_URL_PREFIXES = ('http://', 'https://', 'mailto:')


def _open_external_url(url):
    """Open a URL in the user's default browser / mail client."""
    if sys.platform == 'win32' and hasattr(os, 'startfile'):
        os.startfile(url)  # noqa: S606 - intentional shell-less open
        return True
    return bool(webbrowser.open(url))


class DesktopAPI:
    """Bridge exposed to JavaScript as ``window.pywebview.api``."""

    def open_external(self, url):
        """Open an external http(s)/mailto link in the system browser."""
        target = str(url or '').strip()
        if not target or not target.lower().startswith(_ALLOWED_URL_PREFIXES):
            return False
        try:
            return bool(_open_external_url(target))
        except Exception:
            try:
                return bool(webbrowser.open(target))
            except Exception:
                return False

    def is_desktop(self):
        """Let the frontend detect that it runs inside the desktop shell."""
        return True


def _pick_icon(icon):
    """Return a usable icon path or None (frozen exe falls back to its own)."""
    if icon and os.path.isfile(icon):
        return icon
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        # pywebview extracts the icon embedded in the executable itself when
        # no external .ico file is supplied.
        return None
    return icon if icon and os.path.isfile(icon) else None


def run_desktop_window(url, title='NexusDeck', icon=None, storage_path=None,
                       width=1440, height=900, debug=False, watchdog_url=None):
    """Show ``url`` in the native desktop window and block until it closes.

    Raises RuntimeError when pywebview is unavailable or its WebView backend
    fails to start; callers can then fall back to ``open_app_window()``.
    """
    try:
        import webview
    except Exception as error:  # pragma: no cover - platform dependent
        raise RuntimeError(f'pywebview is not available: {error}') from error

    if storage_path:
        try:
            os.makedirs(storage_path, exist_ok=True)
        except OSError:
            storage_path = None

    # Keep in-app export/download links working (WebView2 shows a Save As
    # dialog); external http(s) links still go to the system browser.
    try:
        webview.settings['ALLOW_DOWNLOADS'] = True
        webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    except Exception:
        pass

    window = webview.create_window(
        title,
        url,
        width=int(width),
        height=int(height),
        min_size=(1024, 640),
        resizable=True,
        background_color='#0f1420',
        text_select=True,
        zoomable=True,
        js_api=DesktopAPI(),
    )
    if window is None:  # pragma: no cover - defensive
        raise RuntimeError('pywebview could not create the window')

    start_kwargs = {
        'private_mode': False,
        'storage_path': storage_path,
        'debug': bool(debug),
    }
    if sys.platform == 'win32':
        start_kwargs['gui'] = 'edgechromium'
    picked_icon = _pick_icon(icon)
    if picked_icon:
        start_kwargs['icon'] = picked_icon

    if watchdog_url:
        def _watch_server():
            import urllib.request
            while True:
                time.sleep(2.0)
                try:
                    with urllib.request.urlopen(watchdog_url, timeout=1.5) as resp:
                        if getattr(resp, 'status', 200) == 200:
                            continue
                except Exception:
                    pass
                try:
                    window.destroy()
                except Exception:
                    pass
                return

        threading.Thread(target=_watch_server, name='nexusdeck-window-watchdog',
                         daemon=True).start()

    try:
        webview.start(**start_kwargs)
    except Exception as error:  # pragma: no cover - GUI backend dependent
        raise RuntimeError(f'desktop window failed to start: {error}') from error


def _browser_candidates():
    """Known Chromium-based executables that support ``--app=`` windows."""
    found = []
    if sys.platform == 'win32':
        roots = [
            os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'),
            os.environ.get('PROGRAMFILES', r'C:\Program Files'),
            os.environ.get('LOCALAPPDATA', ''),
        ]
        for root in roots:
            if not root:
                continue
            found.extend([
                os.path.join(root, 'Microsoft', 'Edge', 'Application', 'msedge.exe'),
                os.path.join(root, 'Google', 'Chrome', 'Application', 'chrome.exe'),
                os.path.join(root, 'Chromium', 'Application', 'chrome.exe'),
            ])
        for name in ('msedge', 'chrome'):
            path = shutil.which(name)
            if path:
                found.append(path)
    elif sys.platform == 'darwin':
        found.extend([
            '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
            '/Applications/Chromium.app/Contents/MacOS/Chromium',
        ])
    else:
        for name in ('microsoft-edge', 'microsoft-edge-stable', 'google-chrome',
                     'google-chrome-stable', 'chromium', 'chromium-browser'):
            path = shutil.which(name)
            if path:
                found.append(path)
    return found


def open_app_window(url, storage_path=None, width=1440, height=900):
    """Fallback desktop window via Chromium/Edge ``--app=`` (no tabs)."""
    profile_dir = os.path.join(storage_path or os.path.expanduser('~'),
                               'app-window')
    try:
        os.makedirs(profile_dir, exist_ok=True)
    except OSError:
        profile_dir = None
    args_extra = [
        f'--app={url}',
        f'--window-size={int(width)},{int(height)}',
        '--no-first-run',
        '--no-default-browser-check',
    ]
    if profile_dir:
        args_extra.append(f'--user-data-dir={profile_dir}')
    for exe in _browser_candidates():
        if not exe or not os.path.isfile(exe):
            continue
        try:
            subprocess.Popen(
                [exe] + args_extra,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=(sys.platform != 'win32'),
            )
            return True
        except Exception:
            continue
    return False


def open_browser_window(url):
    """Last-resort fallback when no desktop shell can start."""
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False
