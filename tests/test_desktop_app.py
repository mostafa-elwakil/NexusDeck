"""Tests for the native desktop shell selection and link bridge."""
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import desktop_app
import server


class DesktopApiTest(unittest.TestCase):
    def test_external_links_allow_web_and_mailto(self):
        api = desktop_app.DesktopAPI()
        with mock.patch.object(desktop_app, '_open_external_url', return_value=True) as opener:
            for url in ('https://example.com/', 'http://localhost:8765/x', 'mailto:a@b.c'):
                self.assertTrue(api.open_external(url))
        self.assertEqual(opener.call_count, 3)

    def test_external_links_reject_unsafe_schemes(self):
        api = desktop_app.DesktopAPI()
        with mock.patch.object(desktop_app, '_open_external_url', return_value=True) as opener:
            for url in ('', '   ', 'javascript:alert(1)', 'file:///etc/passwd',
                        'blob:http://localhost/abc', 'data:text/html,hi'):
                self.assertFalse(api.open_external(url))
        opener.assert_not_called()

    def test_reports_desktop_mode(self):
        self.assertTrue(desktop_app.DesktopAPI().is_desktop())


class LaunchModeTest(unittest.TestCase):
    def test_headless_flags(self):
        self.assertTrue(server._is_headless_launch(['--minimized']))
        self.assertTrue(server._is_headless_launch(['--headless']))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('NEXUSDECK_HEADLESS', None)
            self.assertFalse(server._is_headless_launch([]))
        with mock.patch.dict(os.environ, {'NEXUSDECK_HEADLESS': '1'}):
            self.assertTrue(server._is_headless_launch([]))

    def test_browser_flag(self):
        self.assertTrue(server._wants_browser(['--browser']))
        self.assertFalse(server._wants_browser(['--minimized']))

    def test_desktop_url_prefers_trusted_https(self):
        with mock.patch.object(server, 'PORT', 8765), \
             mock.patch.object(server, '_https_works', return_value=True):
            self.assertEqual(server._desktop_target_url(443), 'https://nexusdeck/')
            self.assertEqual(server._desktop_target_url(8443), 'https://nexusdeck:8443/')
        with mock.patch.object(server, 'PORT', 8765), \
             mock.patch.object(server, '_https_works', return_value=False):
            self.assertEqual(server._desktop_target_url(443), 'http://localhost:8765/')
            self.assertEqual(server._desktop_target_url(8443), 'http://localhost:8765/')
            self.assertEqual(server._desktop_target_url(None), 'http://localhost:8765/')

    def test_desktop_url_unknown_instance_only_uses_default_https(self):
        with mock.patch.object(server, 'PORT', 8765), \
             mock.patch.object(server, '_default_https_enabled', return_value=True), \
             mock.patch.object(server, '_https_primary_works', return_value=True):
            self.assertEqual(server._desktop_target_url(), 'https://nexusdeck/')
        with mock.patch.object(server, 'PORT', 18765), \
             mock.patch.object(server, '_https_primary_works', return_value=True):
            self.assertEqual(server._desktop_target_url(), 'http://localhost:18765/')


class _ProbeHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - stdlib naming
        if self.path == '/api/health':
            body = b'{"status":"ok","server":"NexusDeck Companion Server"}'
            self.send_response(200)
        elif self.path == '/':
            body = b'<!DOCTYPE html><html><head><title>NexusDeck Studio</title></head></html>'
            self.send_response(200)
        else:
            body = b'{"error":"Endpoint not found","success":false}'
            self.send_response(404)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ProbeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = HTTPServer(('127.0.0.1', 0), _ProbeHandler)
        cls.base = f'http://127.0.0.1:{cls.httpd.server_port}'
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_health_and_ui_probes(self):
        self.assertTrue(server._probe_health(self.base + '/api/health'))
        self.assertTrue(server._probe_ui(self.base + '/'))
        self.assertFalse(server._probe_ui(self.base + '/missing'))
        # An API-only server (missing UI assets) must not be treated as usable.
        self.assertFalse(server._probe_ui(self.base + '/api/health'))


if __name__ == '__main__':
    unittest.main()
