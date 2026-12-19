"""Tests for merged/spanning grid buttons (shared server normalization)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'streamdeck-simulator', 'server'))

import grid_spans
import server


def _empty(label=''):
    return {'label': label, 'icon': '', 'color': '#112233', 'action': None}


class NormalizeTest(unittest.TestCase):
    def test_span_clamped_cleared_and_defaults_removed(self):
        profile = {
            'name': 'Spans', 'rows': 3, 'cols': 4,
            'buttons': [
                {**_empty('Wide'), 'colSpan': 2, 'rowSpan': 2, 'action': {'type': 'audio_volume'}},
                _empty('Stale'),
                _empty('Next'),
            ],
        }
        normalized = grid_spans.normalize_profile_spans(profile)
        buttons = normalized['buttons']
        self.assertEqual(len(buttons), 12)
        self.assertEqual(buttons[0]['colSpan'], 2)
        self.assertEqual(buttons[0]['rowSpan'], 2)
        for covered in (1, 4, 5):
            self.assertEqual(buttons[covered]['label'], '')
            self.assertIsNone(buttons[covered]['action'])
            self.assertNotIn('colSpan', buttons[covered])
            self.assertNotIn('rowSpan', buttons[covered])
        self.assertEqual(buttons[2]['label'], 'Next')
        self.assertNotIn('colSpan', buttons[2])
        self.assertNotIn('rowSpan', buttons[2])

    def test_edges_clamped_and_overlap_shrunk(self):
        buttons = [_empty(f'B{i}') for i in range(12)]
        buttons[1]['colSpan'] = 2
        buttons[1]['rowSpan'] = 2  # covers 1,2,5,6
        buttons[4]['colSpan'] = 3  # row 1 col 0..2 overlaps 5,6
        buttons[2]['colSpan'] = 9  # covered -> cleared
        normalized = grid_spans.normalize_profile_spans({
            'rows': 3, 'cols': 4, 'buttons': buttons})
        out = normalized['buttons']
        self.assertEqual(out[1]['colSpan'], 2)
        self.assertEqual(out[1]['rowSpan'], 2)
        self.assertNotIn('colSpan', out[4])
        self.assertNotIn('rowSpan', out[4])
        self.assertEqual(out[2]['label'], '')

    def test_last_cell_span_clamped_to_one(self):
        buttons = [_empty(f'B{i}') for i in range(12)]
        buttons[11]['colSpan'] = 4
        buttons[11]['rowSpan'] = 3
        out = grid_spans.normalize_profile_spans({'rows': 3, 'cols': 4, 'buttons': buttons})['buttons']
        self.assertNotIn('colSpan', out[11])
        self.assertNotIn('rowSpan', out[11])
        self.assertEqual(out[11]['label'], 'B11')

    def test_layout_marks_covered_anchor(self):
        buttons = [_empty(f'B{i}') for i in range(12)]
        buttons[0]['colSpan'] = 2
        buttons[0]['rowSpan'] = 2
        layout = grid_spans.span_layout(buttons, 3, 4)
        self.assertEqual(layout[0], {
            'covered': False, 'colSpan': 2, 'rowSpan': 2, 'anchor': 0})
        for index in (1, 4, 5):
            self.assertTrue(layout[index]['covered'])
            self.assertEqual(layout[index]['anchor'], 0)
        self.assertFalse(layout[2]['covered'])


class ServerSpanIntegrationTest(unittest.TestCase):
    def test_set_profile_normalizes_and_get_profile_returns_spans(self):
        original = server.current_profile
        try:
            with mock.patch.object(server, '_persist_profile', lambda p: None), \
                 mock.patch.object(server, '_persist_profiles_store', lambda: None), \
                 mock.patch.object(server, 'known_profiles', {}):
                client = server.app.test_client()
                response = client.post('/api/set-profile', json={
                    'name': 'SpanTest',
                    'buttons': [
                        {'label': 'Big', 'icon': '', 'color': '#ff0000',
                         'colSpan': 2, 'rowSpan': 1, 'action': None},
                        {'label': 'Stale', 'icon': '', 'color': '#0000ff', 'action': None},
                    ],
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(server.current_profile['buttons'][0]['colSpan'], 2)
                self.assertEqual(server.current_profile['buttons'][1]['label'], '')
                self.assertEqual(len(server.current_profile['buttons']), 12)
                fetched = client.get('/api/get-profile').get_json()
                self.assertEqual(fetched['buttons'][0]['colSpan'], 2)
                self.assertEqual(fetched['buttons'][1]['label'], '')
        finally:
            server.current_profile = original

    def test_list_all_profiles_normalizes_spans(self):
        custom = {
            'name': 'StoreSpan',
            'buttons': [
                {'label': 'Big', 'colSpan': 2, 'rowSpan': 1},
                {'label': 'Stale'},
            ],
        }
        with mock.patch.object(server, 'known_profiles', {'StoreSpan': custom}), \
             mock.patch.object(server, 'current_profile', {'name': 'Other', 'buttons': []}):
            profiles = server._list_all_profiles()
        match = next(p for p in profiles if p.get('name') == 'StoreSpan')
        self.assertEqual(match['buttons'][0]['colSpan'], 2)
        self.assertEqual(match['buttons'][1].get('label', ''), '')


if __name__ == '__main__':
    unittest.main()
