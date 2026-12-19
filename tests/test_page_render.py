"""Tests for server-side page rendering (OpenDeck-style JPEG pages).
Run with:  python -m unittest discover -s tests -t . -v
"""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import server
import page_render


class RenderTest(unittest.TestCase):
    def test_jpeg_size_and_magic(self):
        profile = {'name': 'Test', 'backgroundColor': '#1a1a2e',
                   'buttons': [{'label': 'OBS', 'icon': '🎥',
                                'color': '#302e31',
                                'action': {'type': 'open_app'}}] * 12}
        jpeg = page_render.render_profile_page(profile)
        self.assertTrue(jpeg[:2] == b'\xff\xd8')
        from PIL import Image
        image = Image.open(io.BytesIO(jpeg))
        self.assertEqual(image.size, (320, 240))

    def test_arabic_and_empty_profile(self):
        profile = {'name': 'تست عربي', 'buttons': [
            {'label': 'القاهرة', 'icon': '', 'color': 'not-a-color',
             'action': {}}]}
        jpeg = page_render.render_profile_page(profile)
        self.assertTrue(jpeg[:2] == b'\xff\xd8')

    def test_icon_mapping(self):
        self.assertEqual(page_render.ICON_TEXT.get('🎥'), 'OBS')
        self.assertEqual(page_render.BUTTON_W, 75)
        self.assertEqual(page_render.BUTTON_H, 68)

    def test_spanning_button_fills_merged_area(self):
        buttons = [{'label': '', 'icon': '', 'color': '#1a1a2e', 'action': None}
                   for _ in range(12)]
        buttons[0] = {'label': 'Wide', 'icon': '', 'color': '#ff0000',
                      'action': None, 'colSpan': 2, 'rowSpan': 2}
        buttons[1] = {'label': 'STALE', 'icon': 'X', 'color': '#00ff00',
                      'action': {'type': 'open_url'}}
        profile = {'name': 'Spans', 'backgroundColor': '#000000', 'buttons': buttons}
        jpeg = page_render.render_profile_page(profile)
        self.assertTrue(jpeg[:2] == b'\xff\xd8')
        from PIL import Image
        image = Image.open(io.BytesIO(jpeg)).convert('RGB')
        # Second cell of the first row is covered by the 2x2 red button.
        r, g, b = image.getpixel((120, 50))
        self.assertGreater(r, 190)
        self.assertLess(g, 80)
        self.assertLess(b, 80)


class PageImageEndpointTest(unittest.TestCase):
    def test_current_profile_image(self):
        with mock.patch.object(server, 'current_profile',
                               {'name': 'X', 'buttons': []}):
            client = server.app.test_client()
            response = client.get('/api/page-image')
            self.assertEqual(response.status_code, 200)
            self.assertIn('image/jpeg', response.content_type)
            self.assertTrue(response.data[:2] == b'\xff\xd8')

    def test_unknown_profile_404(self):
        client = server.app.test_client()
        response = client.get('/api/page-image?name=Nope-Nope-Nope')
        self.assertEqual(response.status_code, 404)

    def test_named_profile(self):
        with mock.patch.object(server, '_list_all_profiles',
                               return_value=[{'name': 'P', 'buttons': []}]):
            client = server.app.test_client()
            response = client.get('/api/page-image?name=P')
            self.assertEqual(response.status_code, 200)


if __name__ == '__main__':
    unittest.main()
