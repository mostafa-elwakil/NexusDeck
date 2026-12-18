"""Tests for the GitHub Releases update check (/api/update-check + sync payload).
Run with:  python -m unittest discover -s tests -t . -v
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import server


def _bump(version):
    """Next patch version, so the 'newer release' test never goes stale."""
    parts = [int(part) for part in version.split('.')]
    parts[-1] += 1
    return '.'.join(str(part) for part in parts)


class UpdateCheckTest(unittest.TestCase):
    def setUp(self):
        server.app.config['TESTING'] = True
        self.client = server.app.test_client()
        self.tmp = tempfile.mkdtemp()
        patcher = mock.patch.object(
            server, 'UPDATE_CACHE_FILE', os.path.join(self.tmp, 'update_cache.json'))
        patcher.start()
        self.patchers = [patcher]

    def tearDown(self):
        for patcher in self.patchers:
            patcher.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _patch_probe(self, result):
        probe = mock.patch.object(server, '_probe_github_release',
                                  return_value=result)
        started = probe.start()
        self.patchers.append(probe)
        return started

    def test_newer_release_detected_and_cached(self):
        newer = _bump(server.SERVER_VERSION)
        probe = self._patch_probe({
            'tag': newer, 'version': newer, 'name': f'v{newer}',
            'notes': 'fixes', 'url': 'https://example.com/setup.exe',
            'checked_at': int(server.time.time())})
        data = self.client.get('/api/update-check').get_json()
        self.assertTrue(data['success'])
        self.assertTrue(data['update']['available'])
        self.assertEqual(data['update']['latest'], newer)
        self.assertEqual(data['update']['url'], 'https://example.com/setup.exe')
        self.assertEqual(probe.call_count, 1)
        # fresh cache: no second probe
        self.client.get('/api/update-check')
        self.assertEqual(probe.call_count, 1)

    def test_same_version_not_flagged(self):
        self._patch_probe({
            'tag': server.SERVER_VERSION, 'version': server.SERVER_VERSION,
            'name': '', 'notes': '', 'url': '',
            'checked_at': int(server.time.time())})
        data = self.client.get('/api/update-check').get_json()
        self.assertFalse(data['update']['available'])
        self.assertEqual(data['update']['current'], server.SERVER_VERSION)

    def test_no_releases_negative_cache(self):
        probe = self._patch_probe(None)
        data = self.client.get('/api/update-check').get_json()
        self.assertFalse(data['update']['available'])
        self.assertEqual(probe.call_count, 1)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, 'update_cache.json')))
        # negative cache: still a single probe on the next call
        self.client.get('/api/update-check')
        self.assertEqual(probe.call_count, 1)

    def test_force_ignores_fresh_cache(self):
        probe = self._patch_probe({
            'tag': server.SERVER_VERSION, 'version': server.SERVER_VERSION,
            'name': '', 'notes': '', 'url': '',
            'checked_at': int(server.time.time())})
        self.client.get('/api/update-check')
        self.assertEqual(probe.call_count, 1)
        self.client.get('/api/update-check?force=1')
        # force bypassed the fresh cache and re-probed
        self.assertEqual(probe.call_count, 2)

    def test_numeric_version_ordering(self):
        self.assertGreater(server._version_key('2.4.10'), server._version_key('2.4.9'))
        self.assertGreater(server._version_key('2.5.0'), server._version_key('2.4.99'))
        self.assertEqual(server._version_key('2.4'), server._version_key('2.4'))

    def test_update_included_in_led_presets_payload(self):
        self._patch_probe(None)
        data = self.client.get('/api/led-presets').get_json()
        self.assertIn('update', data)
        self.assertFalse(data['update']['available'])

    def test_asset_picker_prefers_latest_windows_installer(self):
        release = {
            'assets': [
                {'name': 'firmware-esp32-2432S028-latest.bin',
                 'browser_download_url': 'https://example.com/fw.bin'},
                {'name': f'NexusDeck-Setup-v{server.SERVER_VERSION}-windows-x64.exe',
                 'browser_download_url': 'https://example.com/versioned.exe'},
                {'name': 'NexusDeck-Setup-latest-windows-x64.exe',
                 'browser_download_url': 'https://example.com/latest.exe'},
            ]
        }
        self.assertEqual(server._pick_release_asset(release, 'Windows'),
                         'https://example.com/latest.exe')

    def test_asset_picker_uses_linux_tarball(self):
        release = {
            'assets': [
                {'name': 'NexusDeck-Setup-latest-windows-x64.exe',
                 'browser_download_url': 'https://example.com/latest.exe'},
                {'name': f'NexusDeck-v{server.SERVER_VERSION}-linux-x64.tar.gz',
                 'browser_download_url': 'https://example.com/linux.tar.gz'},
            ]
        }
        self.assertEqual(server._pick_release_asset(release, 'Linux'),
                         'https://example.com/linux.tar.gz')

    def test_asset_picker_falls_back_when_platform_has_no_asset(self):
        release = {'assets': []}
        self.assertEqual(server._pick_release_asset(release, 'Darwin'), '')

    def test_probe_normalizes_release_and_uses_platform_asset(self):
        newer = _bump(server.SERVER_VERSION)
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            'tag_name': f'v{newer}',
            'name': f'NexusDeck v{newer}',
            'body': 'release notes',
            'html_url': 'https://github.com/mostafa-elwakil/NexusDeck/releases/tag/v' + newer,
            'assets': [
                {'name': 'NexusDeck-Setup-latest-windows-x64.exe',
                 'browser_download_url': 'https://example.com/setup.exe'},
                {'name': f'NexusDeck-v{newer}-linux-x64.tar.gz',
                 'browser_download_url': 'https://example.com/linux.tar.gz'},
            ],
        }
        with mock.patch('requests.get', return_value=response) as get, \
             mock.patch.object(server.platform, 'system', return_value='Windows'):
            info = server._probe_github_release()
        self.assertEqual(info['tag'], newer)
        self.assertEqual(info['version'], newer)
        self.assertEqual(info['url'], 'https://example.com/setup.exe')
        self.assertIn('/releases/tag/', info['release_url'])
        self.assertEqual(info['status'], 'ok')
        self.assertEqual(response.json.call_count, 1)
        self.assertIn('api.github.com/repos/', get.call_args.args[0])

    def test_offline_probe_keeps_known_update_and_uses_short_retry_cache(self):
        newer = _bump(server.SERVER_VERSION)
        with mock.patch.object(server, '_probe_github_release',
                               return_value={'tag': newer, 'version': newer,
                                             'name': '', 'notes': '', 'url': 'https://example.com/setup.exe',
                                             'checked_at': int(server.time.time())}):
            first = server._update_payload(force=True)
        self.assertTrue(first['available'])

        probe = mock.patch.object(server, '_probe_github_release',
                                  side_effect=OSError('network down'))
        started = probe.start()
        self.patchers.append(probe)
        offline = server._update_payload(force=True)
        self.assertTrue(offline['available'])
        self.assertEqual(offline['latest'], newer)
        self.assertEqual(offline['status'], 'offline')
        self.assertIn('network down', offline['error'])
        self.assertEqual(offline['url'], 'https://example.com/setup.exe')
        self.assertEqual(started.call_count, 1)

        # Within the short error TTL the cache answers without a new probe.
        server._update_payload()
        self.assertEqual(started.call_count, 1)

        # After the short error TTL the probe is retried even though 6 h
        # have not passed since the last successful check.
        import json
        cache_path = os.path.join(self.tmp, 'update_cache.json')
        with open(cache_path, 'r', encoding='utf-8') as handle:
            cache = json.load(handle)
        cache['checked_at'] = int(server.time.time()) - server.UPDATE_ERROR_TTL - 5
        with open(cache_path, 'w', encoding='utf-8') as handle:
            json.dump(cache, handle)
        server._update_payload()
        self.assertEqual(started.call_count, 2)


if __name__ == '__main__':
    unittest.main()
