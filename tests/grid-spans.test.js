/**
 * Tests for merged/spanning grid button layout helpers.
 * Run with:  node --test tests/grid-spans.test.js
 */
const { describe, it } = require('node:test');
const assert = require('node:assert/strict');

const GridSpans = require('../streamdeck-simulator/js/grid-spans.js');

function contentButton(label) {
    return { label, icon: '', color: '#112233', action: { type: 'open_url', url: 'https://example.com' } };
}

describe('normalizeGrid', () => {
    it('clamps to sensible bounds and falls back', () => {
        assert.deepEqual(GridSpans.normalizeGrid(3, 4), { rows: 3, cols: 4 });
        assert.deepEqual(GridSpans.normalizeGrid(0, 99), { rows: 1, cols: 12 });
        assert.deepEqual(GridSpans.normalizeGrid('x', null), { rows: 3, cols: 4 });
    });
});

describe('normalizeSpans', () => {
    it('pads the fixed grid, keeps spans and clears covered cells', () => {
        const source = [
            { ...contentButton('Wide'), colSpan: 2, rowSpan: 2 },
            contentButton('Stale covered'),
            contentButton('Next'),
        ];
        const out = GridSpans.normalizeSpans(source, 3, 4);
        assert.equal(out.length, 12);
        assert.equal(out[0].colSpan, 2);
        assert.equal(out[0].rowSpan, 2);
        assert.equal(out[0].label, 'Wide');
        for (const covered of [1, 4, 5]) {
            assert.equal(out[covered].label, '');
            assert.equal(out[covered].icon, '');
            assert.equal(out[covered].action, null);
            assert.equal(out[covered].colSpan, undefined);
            assert.equal(out[covered].rowSpan, undefined);
        }
        assert.equal(out[2].label, 'Next');
        assert.equal(out[3].label, '');
    });

    it('clamps spans to the grid edges and strips span 1 fields', () => {
        const out = GridSpans.normalizeSpans([
            { label: 'A', colSpan: 1, rowSpan: 1 },
            { label: 'B' },
            { label: 'C', colSpan: 9 },
        ], 3, 4);
        assert.equal(out[0].colSpan, undefined);
        assert.equal(out[0].rowSpan, undefined);
        assert.equal(out[2].colSpan, 2);
        assert.equal(out[2].rowSpan, undefined);
    });

    it('shrinks an overlapping later anchor in row-major order', () => {
        const source = new Array(12).fill(null).map((_, i) => ({ label: `B${i}` }));
        source[1].colSpan = 2;
        source[1].rowSpan = 2; // covers 1,2,5,6
        source[4].colSpan = 3; // row1 col0..2 overlaps 5,6
        const out = GridSpans.normalizeSpans(source, 3, 4);
        assert.equal(out[1].colSpan, 2);
        assert.equal(out[1].rowSpan, 2);
        assert.equal(out[4].colSpan, undefined);
        assert.equal(out[4].rowSpan, undefined);
        assert.equal(out[4].label, 'B4');
        assert.equal(out[5].label, '');
        assert.equal(out[6].label, '');
    });
});

describe('spanLayout', () => {
    it('marks covered cells with their anchor', () => {
        const buttons = GridSpans.normalizeSpans([
            { ...contentButton('Big'), colSpan: 2, rowSpan: 2 },
        ], 3, 4);
        const layout = GridSpans.spanLayout(buttons, 3, 4);
        assert.equal(layout.length, 12);
        assert.deepEqual(layout[0], { covered: false, colSpan: 2, rowSpan: 2, anchor: 0 });
        for (const index of [1, 4, 5]) {
            assert.equal(layout[index].covered, true);
            assert.equal(layout[index].anchor, 0);
        }
        assert.equal(layout[2].covered, false);
        assert.equal(layout[2].colSpan, 1);
    });
});

describe('planMerge', () => {
    it('merges adjacent cells and reports cleared content', () => {
        const buttons = new Array(12).fill(null).map(() => GridSpans.emptyButton());
        buttons[0] = contentButton('Main');
        buttons[1] = contentButton('Side');
        const plan = GridSpans.planMerge(buttons, 3, 4, 0, 2, 1);
        assert.equal(plan.colSpan, 2);
        assert.equal(plan.rowSpan, 1);
        assert.deepEqual(plan.clearedIndices, [1]);
        assert.deepEqual(plan.clearedContentIndices, [1]);
        assert.equal(plan.buttons[0].label, 'Main');
        assert.equal(plan.buttons[0].colSpan, 2);
        assert.equal(plan.buttons[1].label, '');
    });

    it('clears a whole intersecting merged button', () => {
        const buttons = new Array(12).fill(null).map((_, i) => ({
            ...GridSpans.emptyButton(),
            label: `B${i}`,
        }));
        buttons[1].colSpan = 2;
        buttons[1].rowSpan = 2; // cells 1,2,5,6
        const plan = GridSpans.planMerge(buttons, 3, 4, 0, 2, 1);
        assert.deepEqual(plan.clearedIndices, [1, 2, 5, 6]);
        // Covered cells 2, 5 and 6 were already empty.
        assert.deepEqual(plan.clearedContentIndices, [1]);
        const layout = GridSpans.spanLayout(plan.buttons, 3, 4);
        assert.equal(layout[1].covered, true);
        assert.equal(layout[1].anchor, 0);
        assert.equal(layout[2].covered, false);
        assert.equal(layout[5].covered, false);
        assert.equal(plan.buttons[0].colSpan, 2);
    });

    it('does not count empty covered cells as content to lose', () => {
        const buttons = new Array(12).fill(null).map(() => GridSpans.emptyButton());
        buttons[0].label = 'Main';
        const plan = GridSpans.planMerge(buttons, 3, 4, 0, 2, 2);
        assert.deepEqual(plan.clearedIndices, [1, 4, 5]);
        assert.deepEqual(plan.clearedContentIndices, []);
    });

    it('splits back to 1x1 and restores empty covered cells', () => {
        const buttons = new Array(12).fill(null).map(() => GridSpans.emptyButton());
        buttons[0] = { ...contentButton('Main'), colSpan: 2, rowSpan: 2 };
        const plan = GridSpans.planMerge(buttons, 3, 4, 0, 1, 1);
        assert.equal(plan.colSpan, 1);
        assert.equal(plan.rowSpan, 1);
        assert.equal(plan.buttons[0].colSpan, undefined);
        assert.equal(plan.buttons[0].rowSpan, undefined);
        assert.equal(plan.buttons[1].label, '');
        assert.equal(plan.buttons[4].label, '');
        assert.equal(plan.buttons[5].label, '');
        const layout = GridSpans.spanLayout(plan.buttons, 3, 4);
        assert.equal(layout[1].covered, false);
        assert.equal(layout[4].covered, false);
    });

    it('clamps an out-of-bounds resize request', () => {
        const buttons = new Array(12).fill(null).map(() => GridSpans.emptyButton());
        const plan = GridSpans.planMerge(buttons, 3, 4, 10, 4, 3);
        assert.equal(plan.colSpan, 2);
        assert.equal(plan.rowSpan, 1);
        assert.equal(plan.buttons[10].colSpan, 2);
    });
});

describe('hasContent', () => {
    it('recognizes labels, icons, actions and widgets', () => {
        assert.equal(GridSpans.hasContent(GridSpans.emptyButton()), false);
        assert.equal(GridSpans.hasContent({ label: 'X' }), true);
        assert.equal(GridSpans.hasContent({ icon: '🔊' }), true);
        assert.equal(GridSpans.hasContent({ action: { type: 'audio_volume' } }), true);
        assert.equal(GridSpans.hasContent({ widget: { type: 'clock' } }), true);
        assert.equal(GridSpans.hasContent({ action: {} }), false);
        assert.equal(GridSpans.hasContent(null), false);
    });
});
