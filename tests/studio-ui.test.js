/**
 * Tests for StudioUI pure helpers (no DOM needed).
 * Run with:  node --test tests/studio-ui.test.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');

const StudioUI = require('../streamdeck-simulator/js/studio-ui.js');

function makeCtx(names) {
    return {
        profiles: { profiles: names.map((name) => ({ name })) },
        escapeHtml: (value) => String(value ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;'),
    };
}

describe('profileOptions', () => {
    it('lists profiles with the current one selected', () => {
        const html = StudioUI.prototype.profileOptions.call(
            makeCtx(['Media Control', 'OBS Studio']), 'OBS Studio');
        assert.ok(html.includes('value="OBS Studio" selected'));
        assert.ok(html.includes('value="Media Control"'));
    });

    it('dedupes repeated names', () => {
        const html = StudioUI.prototype.profileOptions.call(
            makeCtx(['A', 'B', 'A']), '');
        assert.equal((html.match(/<option/g) || []).length, 2);
    });

    it('handles no profiles', () => {
        const html = StudioUI.prototype.profileOptions.call(makeCtx([]), '');
        assert.equal(html, '');
    });
});

describe('suggestLabelIcon', () => {
    const suggest = (action) => StudioUI.prototype.suggestLabelIcon.call({}, action);

    it('names apps and picks known icons', () => {
        assert.deepEqual(suggest({ type: 'open_app', app: 'obs64.exe' }),
            { label: 'Obs64', icon: '🎥' });
        assert.deepEqual(suggest({ type: 'open_app', app: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe' }),
            { label: 'Chrome', icon: '🌐' });
    });

    it('uses domains for urls', () => {
        assert.deepEqual(suggest({ type: 'open_url', url: 'https://www.youtube.com/watch?v=1' }),
            { label: 'youtube.com', icon: '🌐' });
    });

    it('names profiles and cycles', () => {
        assert.deepEqual(suggest({ type: 'switch_profile', name: 'Media Control' }),
            { label: 'Media Control', icon: '🔄' });
        assert.deepEqual(suggest({ type: 'switch_profile', name: '' }),
            { label: 'Switch Profile', icon: '🔄' });
    });

    it('summarizes commands, shortcuts and entities', () => {
        assert.deepEqual(suggest({ type: 'run_command', command: 'notepad notes.txt' }),
            { label: 'notepad', icon: '⌨️' });
        assert.deepEqual(suggest({ type: 'keyboard_shortcut', keys: 'ctrl+shift+t' }),
            { label: 'ctrl+shift+t', icon: '⌨️' });
        assert.deepEqual(suggest({ type: 'home_assistant', entity_id: 'light.living_room' }),
            { label: 'Living Room', icon: '🏠' });
    });

    it('labels obs operations', () => {
        assert.deepEqual(suggest({ type: 'obs_control', operation: 'start_recording' }),
            { label: 'Start Rec', icon: '⏺️' });
        assert.deepEqual(suggest({ type: 'obs_control', operation: 'set_scene', scene: 'Game' }),
            { label: 'Game', icon: '🎬' });
    });

    it('labels calendar and music', () => {
        assert.deepEqual(suggest({ type: 'calendar' }),
            { label: 'Calendar', icon: '📅' });
        assert.deepEqual(suggest({ type: 'music' }),
            { label: 'Music', icon: '🎵' });
    });

    it('labels audio volume and output actions', () => {
        assert.deepEqual(suggest({ type: 'audio_volume', operation: 'volume_up' }),
            { label: 'Volume +', icon: '🔊' });
        assert.deepEqual(suggest({ type: 'audio_volume', operation: 'set', level: 35 }),
            { label: 'Volume 35%', icon: '🔊' });
        assert.deepEqual(suggest({ type: 'audio_volume', operation: 'toggle_mute' }),
            { label: 'Mute Toggle', icon: '🔇' });
        assert.deepEqual(suggest({ type: 'audio_output', operation: 'next' }),
            { label: 'Next Output', icon: '🎧' });
        assert.deepEqual(suggest({ type: 'audio_output', operation: 'set', device_name: 'Headphones' }),
            { label: 'Audio: Headphones', icon: '🎧' });
    });

    it('falls back safely', () => {
        assert.deepEqual(suggest(null), { label: '', icon: '' });
        assert.deepEqual(suggest({ type: 'macro' }), { label: 'Macro', icon: '⚙️' });
    });
});

describe('profileNames', () => {
    it('dedupes and drops empties', () => {
        const names = StudioUI.prototype.profileNames.call(
            makeCtx(['B', 'A', 'B', '']));
        assert.deepEqual(names, ['B', 'A']);
    });

    it('handles missing manager', () => {
        assert.deepEqual(
            StudioUI.prototype.profileNames.call({}), []);
    });
});

describe('timer duration helpers', () => {
    const parse = (text, fallback) =>
        StudioUI.prototype.parseDurationMmSs.call({}, text, fallback);
    const format = (total) =>
        StudioUI.prototype.formatDurationMmSs.call({}, total);

    it('parses mm:ss', () => {
        assert.equal(parse('05:00', 300), 300);
        assert.equal(parse('1:30', 300), 90);
        assert.equal(parse('00:45', 300), 45);
    });

    it('falls back on garbage', () => {
        assert.equal(parse('', 300), 300);
        assert.equal(parse('abc', 300), 300);
        assert.equal(parse('00:00', 300), 300);
        assert.equal(parse('5:99', 300), 300);
    });

    it('formats mm:ss', () => {
        assert.equal(format(300), '05:00');
        assert.equal(format(90), '01:30');
        assert.equal(format(0), '00:00');
    });
});

describe('keyComboFromEvent', () => {
    const combo = (event) => StudioUI.prototype.keyComboFromEvent.call({}, event);

    it('builds ctrl+shift+s', () => {
        assert.deepEqual(
            combo({ key: 'S', ctrlKey: true, shiftKey: true }),
            { combo: 'ctrl+shift+s' });
    });

    it('handles win+l and function keys', () => {
        assert.deepEqual(combo({ key: 'l', metaKey: true }), { combo: 'win+l' });
        assert.deepEqual(combo({ key: 'F5' }), { combo: 'f5' });
    });

    it('maps special and media keys', () => {
        assert.deepEqual(combo({ key: ' ' }), { combo: 'space' });
        assert.deepEqual(combo({ key: 'ArrowUp', altKey: true }), { combo: 'alt+up' });
        assert.deepEqual(combo({ key: 'MediaPlayPause' }), { combo: 'play_pause' });
        assert.deepEqual(combo({ key: 'Enter', ctrlKey: true }), { combo: 'ctrl+enter' });
    });

    it('stays armed on pure modifiers, cancels on bare Esc', () => {
        assert.deepEqual(combo({ key: 'Control', ctrlKey: true }),
            { armed: true, hint: 'ctrl' });
        assert.equal(combo({ key: 'Escape' }), null);
        assert.equal(combo({ key: 'Dead' }), null);
    });
});

describe('footer status pills', () => {
    function makePill(extra = {}) {
        const classes = new Set();
        const icon = { textContent: '' };
        const label = { textContent: '' };
        return Object.assign({
            dataset: {},
            title: '',
            textContent: '',
            classList: {
                toggle(name, on) {
                    if (on) classes.add(name); else classes.delete(name);
                },
                remove(name) { classes.delete(name); },
                add(name) { classes.add(name); },
                contains(name) { return classes.has(name); },
            },
            querySelector(selector) {
                if (selector === '.connection-icon') return icon;
                if (selector === '.connection-label') return label;
                return null;
            },
            icon,
            label,
            classes,
        }, extra);
    }

    function withDocument(pill, fn) {
        const previous = global.document;
        global.document = { getElementById: (id) => (id === pill.id ? pill : null) };
        try {
            fn();
        } finally {
            if (previous === undefined) delete global.document;
            else global.document = previous;
        }
    }

    const connection = (ctx) => {
        const pill = makePill({ id: 'connection-status' });
        withDocument(pill, () => StudioUI.prototype.updateConnectionStatus.call(ctx));
        return pill;
    };

    it('shows Bluetooth as connected when the BLE link is up', () => {
        const pill = connection({
            actions: { serverAvailable: true },
            esp32Connected: false,
            transportInfo: {
                mode: 'bt_only',
                bt: { connected: true, device: 'NaxusKey', last_rtt_ms: 2.2 },
                deck: {},
            },
        });
        assert.equal(pill.dataset.link, 'bt');
        assert.equal(pill.label.textContent, 'Bluetooth · connected · 2 ms');
        assert.ok(pill.classList.contains('is-online'));
    });

    it('shows searching when Bluetooth is selected but not linked', () => {
        const pill = connection({
            actions: { serverAvailable: true },
            esp32Connected: false,
            transportInfo: {
                mode: 'bt_only',
                bt: { connected: false, last_error: '' },
                deck: {},
            },
        });
        assert.equal(pill.label.textContent, 'Bluetooth · searching');
        assert.ok(pill.classList.contains('is-offline'));
    });

    it('never calls a Bluetooth-only deck ESP32 stale', () => {
        const pill = makePill({ id: 'esp32-status' });
        const ctx = {
            actions: { serverAvailable: true },
            esp32Connected: true,
            transportInfo: { mode: 'bt_only', bt: { connected: true }, deck: {} },
            updateConnectionStatus() {},
        };
        withDocument(pill, () => StudioUI.prototype.updateEsp32Status.call(ctx, {
            connected: true,
            last_sync: '2026-12-25T12:00:00',
            seconds_ago: 120,
            seconds_since_seen: 3,
            profile_name: 'DevOps Dashboard',
        }));
        assert.ok(pill.classList.contains('is-online'));
        assert.ok(pill.textContent.startsWith('ESP32 synced'));
        assert.ok(!pill.textContent.includes('stale'));
    });

    it('shows the WiFi fallback when Bluetooth dropped', () => {
        const pill = connection({
            actions: { serverAvailable: true },
            esp32Connected: true,
            transportInfo: {
                mode: 'bt',
                bt: { connected: false },
                deck: { wifi_backup: '192.168.1.20' },
            },
        });
        assert.equal(pill.dataset.link, 'wifi');
        assert.equal(pill.label.textContent, 'WiFi backup · connected');
        assert.ok(pill.classList.contains('is-online'));
    });
});
