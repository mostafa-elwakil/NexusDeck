/**
 * NexusDeck Grid Spans
 * Pure helpers for buttons that span/merge adjacent grid cells.
 *
 * A button stays at its fixed grid index and may carry colSpan/rowSpan
 * (default 1). Cells covered by a span are kept in the buttons array but
 * cleared, so older profiles and the fixed 4x3 firmware grid remain
 * compatible.
 */
(function (root, factory) {
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = factory();
    } else {
        root.GridSpans = factory();
    }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    function emptyButton() {
        return {
            label: '',
            icon: '',
            color: '#1a1a2e',
            action: null
        };
    }

    function toInt(value, fallback) {
        const n = parseInt(value, 10);
        return Number.isFinite(n) ? n : fallback;
    }

    function normalizeGrid(rows, cols) {
        return {
            rows: Math.max(1, Math.min(12, toInt(rows, 3))),
            cols: Math.max(1, Math.min(12, toInt(cols, 4)))
        };
    }

    function spanValue(value) {
        return Math.max(1, toInt(value, 1));
    }

    function rectOverlaps(occupied, cols, row, col, colSpan, rowSpan) {
        for (let r = row; r < row + rowSpan; r++) {
            for (let c = col; c < col + colSpan; c++) {
                if (occupied[r * cols + c] !== -1) return true;
            }
        }
        return false;
    }

    function fillRect(occupied, cols, row, col, colSpan, rowSpan, value) {
        for (let r = row; r < row + rowSpan; r++) {
            for (let c = col; c < col + colSpan; c++) {
                occupied[r * cols + c] = value;
            }
        }
    }

    function hasContent(button) {
        if (!button || typeof button !== 'object') return false;
        return Boolean(
            String(button.label || '').trim()
            || String(button.icon || '').trim()
            || (button.action && typeof button.action === 'object' && Object.keys(button.action).length)
            || (button.widget && typeof button.widget === 'object' && button.widget.type)
        );
    }

    /**
     * Return a canonical buttons array of rows*cols entries.
     * - spans are clamped to the grid and shrunk if they collide with an
     *   earlier anchor (row-major order wins);
     * - covered cells are replaced with empty buttons;
     * - colSpan/rowSpan are only stored when greater than 1.
     */
    function normalizeSpans(buttons, rows, cols) {
        const grid = normalizeGrid(rows, cols);
        const count = grid.rows * grid.cols;
        const source = Array.isArray(buttons) ? buttons : [];
        const occupied = new Array(count).fill(-1);
        const out = [];

        for (let index = 0; index < count; index++) {
            const src = source[index];
            if (occupied[index] !== -1) {
                out.push(emptyButton());
                continue;
            }
            if (!src || typeof src !== 'object') {
                out.push(emptyButton());
                continue;
            }
            const row = Math.floor(index / grid.cols);
            const col = index % grid.cols;
            let colSpan = Math.min(spanValue(src.colSpan), grid.cols - col);
            let rowSpan = Math.min(spanValue(src.rowSpan), grid.rows - row);
            while ((colSpan > 1 || rowSpan > 1)
                && rectOverlaps(occupied, grid.cols, row, col, colSpan, rowSpan)) {
                if (colSpan > 1) colSpan -= 1;
                else rowSpan -= 1;
            }
            const clone = { ...src };
            if (colSpan > 1) clone.colSpan = colSpan;
            else delete clone.colSpan;
            if (rowSpan > 1) clone.rowSpan = rowSpan;
            else delete clone.rowSpan;
            out.push(clone);
            fillRect(occupied, grid.cols, row, col, colSpan, rowSpan, index);
        }
        return out;
    }

    /**
     * Compute effective layout for every grid cell:
     * [{ covered, colSpan, rowSpan, anchor }, ...].
     */
    function spanLayout(buttons, rows, cols) {
        const grid = normalizeGrid(rows, cols);
        const count = grid.rows * grid.cols;
        const source = Array.isArray(buttons) ? buttons : [];
        const occupied = new Array(count).fill(-1);
        const layout = new Array(count);

        for (let index = 0; index < count; index++) {
            if (occupied[index] !== -1) {
                layout[index] = {
                    covered: true,
                    colSpan: 1,
                    rowSpan: 1,
                    anchor: occupied[index]
                };
                continue;
            }
            const src = source[index] && typeof source[index] === 'object' ? source[index] : {};
            const row = Math.floor(index / grid.cols);
            const col = index % grid.cols;
            let colSpan = Math.min(spanValue(src.colSpan), grid.cols - col);
            let rowSpan = Math.min(spanValue(src.rowSpan), grid.rows - row);
            while ((colSpan > 1 || rowSpan > 1)
                && rectOverlaps(occupied, grid.cols, row, col, colSpan, rowSpan)) {
                if (colSpan > 1) colSpan -= 1;
                else rowSpan -= 1;
            }
            fillRect(occupied, grid.cols, row, col, colSpan, rowSpan, index);
            layout[index] = {
                covered: false,
                colSpan,
                rowSpan,
                anchor: index
            };
        }
        return layout;
    }

    function anchorRect(index, layout, cols) {
        const row = Math.floor(index / cols);
        const col = index % cols;
        const info = layout[index];
        return {
            row,
            col,
            rowSpan: info.rowSpan,
            colSpan: info.colSpan,
            rowEnd: row + info.rowSpan,
            colEnd: col + info.colSpan
        };
    }

    function rectsIntersect(a, b) {
        return a.row < b.rowEnd && b.row < a.rowEnd
            && a.col < b.colEnd && b.col < a.colEnd;
    }

    /**
     * Plan resizing/merging the button at index to colSpan x rowSpan.
     * Any other span whose rectangle intersects the target is cleared
     * completely; all cells inside the target rectangle except the anchor
     * are cleared too. Returns normalized buttons + clearedIndices (all
     * cleared cells) and clearedContentIndices (only those that had content).
     */
    function planMerge(buttons, rows, cols, index, colSpan, rowSpan) {
        const grid = normalizeGrid(rows, cols);
        const count = grid.rows * grid.cols;
        if (index < 0 || index >= count) {
            return {
                buttons: normalizeSpans(buttons, grid.rows, grid.cols),
                colSpan: 1,
                rowSpan: 1,
                clearedIndices: [],
                clearedContentIndices: []
            };
        }
        const normalized = normalizeSpans(buttons, grid.rows, grid.cols);
        const layout = spanLayout(normalized, grid.rows, grid.cols);
        const row = Math.floor(index / grid.cols);
        const col = index % grid.cols;
        const clampedColSpan = Math.min(spanValue(colSpan), grid.cols - col);
        const clampedRowSpan = Math.min(spanValue(rowSpan), grid.rows - row);
        const target = {
            row,
            col,
            colSpan: clampedColSpan,
            rowSpan: clampedRowSpan,
            rowEnd: row + clampedRowSpan,
            colEnd: col + clampedColSpan
        };
        const working = normalized.map((button) => ({ ...button }));
        const cleared = new Set();
        const clearedContent = new Set();

        const clearCell = (cellIndex) => {
            if (cellIndex === index) return;
            if (hasContent(working[cellIndex])) clearedContent.add(cellIndex);
            working[cellIndex] = emptyButton();
            cleared.add(cellIndex);
        };

        for (let other = 0; other < count; other++) {
            if (other === index) continue;
            const info = layout[other];
            if (!info || info.covered) continue;
            const rect = anchorRect(other, layout, grid.cols);
            if (!rectsIntersect(rect, target)) continue;
            for (let r = rect.row; r < rect.rowEnd; r++) {
                for (let c = rect.col; c < rect.colEnd; c++) {
                    const cell = r * grid.cols + c;
                    if (cell === index) continue;
                    clearCell(cell);
                }
            }
            if (other !== index && !(rect.row <= row && row < rect.rowEnd
                && rect.col <= col && col < rect.colEnd)) {
                // An intersecting anchor's own cell is always inside target
                // or in its covered cells; clear it above as part of rectangle.
            }
        }
        for (let r = row; r < target.rowEnd; r++) {
            for (let c = col; c < target.colEnd; c++) {
                const cell = r * grid.cols + c;
                if (cell !== index) clearCell(cell);
            }
        }

        const anchor = { ...working[index] };
        if (clampedColSpan > 1) anchor.colSpan = clampedColSpan;
        else delete anchor.colSpan;
        if (clampedRowSpan > 1) anchor.rowSpan = clampedRowSpan;
        else delete anchor.rowSpan;
        working[index] = anchor;

        const finalButtons = normalizeSpans(working, grid.rows, grid.cols);
        return {
            buttons: finalButtons,
            colSpan: clampedColSpan,
            rowSpan: clampedRowSpan,
            clearedIndices: [...cleared].sort((a, b) => a - b),
            clearedContentIndices: [...clearedContent].sort((a, b) => a - b)
        };
    }

    return {
        emptyButton,
        normalizeGrid,
        normalizeSpans,
        spanLayout,
        planMerge,
        hasContent
    };
});
