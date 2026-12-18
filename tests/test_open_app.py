"""Regression test: apps must launch from their own folder.

Programs like OBS Studio resolve data files (locale/en-US.ini, ...)
relative to the working directory. Launching obs64.exe with arguments
from the server's folder produced "Failed to find locale/en-US.ini".
Run with:  python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import server


class OpenAppCwdTest(unittest.TestCase):
    def test_popen_uses_exe_directory(self):
        fake_exe = os.path.join('C:\\', 'Program Files', 'obs-studio',
                                'bin', '64bit', 'obs64.exe')
        with mock.patch.object(server, 'resolve_app_executable',
                               return_value=fake_exe), \
             mock.patch('subprocess.Popen') as popen:
            ok, _ = server.execute_open_app('obs64', ['--minimize-to-tray'])
        self.assertTrue(ok)
        _, kwargs = popen.call_args
        self.assertEqual(kwargs.get('cwd'),
                         os.path.dirname(os.path.abspath(fake_exe)))

    def test_exe_without_args_uses_popen_with_cwd(self):
        """No-args exe must NOT go through startfile (inherits server cwd,
        which breaks OBS locale lookup)."""
        fake_exe = os.path.join('C:\\', 'Program Files', 'obs-studio',
                                'bin', '64bit', 'obs64.exe')
        with mock.patch.object(server, 'resolve_app_executable',
                               return_value=fake_exe), \
             mock.patch('subprocess.Popen') as popen, \
             mock.patch.object(os, 'startfile', create=True) as startfile:
            ok, _ = server.execute_open_app('obs64.exe', [])
        self.assertTrue(ok)
        startfile.assert_not_called()
        _, kwargs = popen.call_args
        self.assertEqual(kwargs.get('cwd'),
                         os.path.dirname(os.path.abspath(fake_exe)))

    def test_absolute_exe_path_accepted(self):
        with mock.patch('subprocess.Popen') as popen:
            ok, _ = server.execute_open_app(sys.executable, [])
        self.assertTrue(ok)
        _, kwargs = popen.call_args
        self.assertEqual(kwargs.get('cwd'),
                         os.path.dirname(os.path.abspath(sys.executable)))

    def test_bat_uses_exe_directory(self):
        fake_bat = os.path.join('C:\\', 'tools', 'run.bat')
        with mock.patch.object(server, 'resolve_app_executable',
                               return_value=fake_bat), \
             mock.patch('subprocess.Popen') as popen:
            ok, _ = server.execute_open_app('run', ['arg1'])
        self.assertTrue(ok)
        _, kwargs = popen.call_args
        self.assertEqual(kwargs.get('cwd'),
                         os.path.dirname(os.path.abspath(fake_bat)))


class _FakeProc:
    def __init__(self, **info):
        self.info = {key: info.get(key) for key in ('pid', 'name', 'exe')}
        self._cmdline = info.get('cmdline', [])

    def cmdline(self):
        return self._cmdline


class OpenAppReuseTest(unittest.TestCase):
    def test_running_app_is_focused_and_not_relaunched(self):
        with mock.patch.object(server, 'resolve_app_executable',
                               return_value=r'C:\Program Files\obs-studio\bin\64bit\obs64.exe'), \
             mock.patch.object(server, 'find_running_app_pids',
                               return_value=[4242]), \
             mock.patch.object(server, 'focus_running_app',
                               return_value=True) as focus, \
             mock.patch('subprocess.Popen') as popen:
            ok, message = server.execute_open_app('obs64', [])
        self.assertTrue(ok)
        self.assertIn('already running', message)
        focus.assert_called_once_with([4242])
        popen.assert_not_called()

    def test_running_app_without_window_is_not_relaunched(self):
        with mock.patch.object(server, 'resolve_app_executable',
                               return_value=r'C:\Program Files\obs-studio\bin\64bit\obs64.exe'), \
             mock.patch.object(server, 'find_running_app_pids',
                               return_value=[4242]), \
             mock.patch.object(server, 'focus_running_app',
                               return_value=False), \
             mock.patch('subprocess.Popen') as popen:
            ok, message = server.execute_open_app('obs64', [])
        self.assertTrue(ok)
        self.assertIn('already running', message)
        popen.assert_not_called()

    def test_find_running_pids_skips_chromium_helpers_and_self(self):
        exe = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
        procs = [
            _FakeProc(pid=100, name='chrome.exe', exe=exe,
                      cmdline=[exe, '--type=renderer']),
            _FakeProc(pid=101, name='chrome.exe', exe=exe, cmdline=[exe]),
            _FakeProc(pid=os.getpid(), name='chrome.exe', exe=exe,
                      cmdline=[exe]),
            _FakeProc(pid=102, name='notepad.exe', exe=r'C:\Windows\notepad.exe',
                      cmdline=['notepad.exe']),
        ]
        with mock.patch.object(server.psutil, 'process_iter',
                               return_value=procs):
            pids = server.find_running_app_pids('chrome.exe', exe)
        self.assertEqual(pids, [101])

    def test_process_name_variants_cover_store_alias(self):
        names = server._app_process_name_variants(
            'wt.exe', r'C:\Users\me\AppData\Local\Microsoft\WindowsApps\wt.exe')
        self.assertIn('windowsterminal.exe', names)


class InstalledAppsTest(unittest.TestCase):
    def test_guess_exe_from_icon(self):
        self.assertEqual(
            server._guess_app_exe(f'"{sys.executable}",0', ''),
            os.path.abspath(sys.executable))

    def test_guess_exe_missing_returns_empty(self):
        self.assertEqual(
            server._guess_app_exe(r'C:\Nope\missing.exe,0', ''), '')

    def test_list_returns_sorted_names(self):
        apps = server._list_installed_apps()
        self.assertIsInstance(apps, list)
        names = [app.get('name', '') for app in apps]
        self.assertEqual(names, sorted(names, key=str.lower))
        for app in apps:
            self.assertIn('exe', app)


if __name__ == '__main__':
    unittest.main()
