"""Grid span normalization shared by the server, page renderer and tests.

Buttons keep their fixed grid index and may carry optional ``colSpan`` and
``rowSpan`` (>= 1). Covered cells are replaced with empty buttons in row-major
normalization so overlaps are impossible and old profiles remain valid.
"""
import copy


def _clamp_int(value, fallback, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = fallback
    return max(low, min(high, number))


def normalize_grid(rows, cols):
    return (
        _clamp_int(rows, 3, 1, 12),
        _clamp_int(cols, 4, 1, 12),
    )


def empty_button():
    return {
        'label': '',
        'icon': '',
        'color': '#1a1a2e',
        'action': None,
    }


def _span_value(value):
    return max(1, _clamp_int(value, 1, 1, 12))


def _rect_overlaps(occupied, cols, row, col, col_span, row_span):
    for r in range(row, row + row_span):
        for c in range(col, col + col_span):
            if occupied[r * cols + c] != -1:
                return True
    return False


def _fill_rect(occupied, cols, row, col, col_span, row_span, value):
    for r in range(row, row + row_span):
        for c in range(col, col + col_span):
            occupied[r * cols + c] = value


def has_content(button):
    if not isinstance(button, dict):
        return False
    if str(button.get('label') or '').strip():
        return True
    if str(button.get('icon') or '').strip():
        return True
    action = button.get('action')
    if isinstance(action, dict) and action:
        return True
    widget = button.get('widget')
    if isinstance(widget, dict) and widget.get('type'):
        return True
    return False


def normalize_profile_spans(profile):
    """Return a copy of *profile* with valid, non-overlapping spans."""
    if not isinstance(profile, dict):
        return profile
    copied = copy.deepcopy(profile)
    buttons = copied.get('buttons')
    if not isinstance(buttons, list):
        return copied
    rows, cols = normalize_grid(copied.get('rows', 3), copied.get('cols', 4))
    occupied = [-1] * (rows * cols)
    out = []
    # Preserve any extra buttons beyond the grid untouched (rare legacy data).
    extras = buttons[rows * cols:]
    count = rows * cols
    for index in range(min(len(buttons), count)):
        source = buttons[index]
        if occupied[index] != -1:
            out.append(empty_button())
            continue
        if not isinstance(source, dict):
            out.append(empty_button())
            continue
        row, col = divmod(index, cols)
        col_span = min(_span_value(source.get('colSpan')), cols - col)
        row_span = min(_span_value(source.get('rowSpan')), rows - row)
        while (col_span > 1 or row_span > 1) and _rect_overlaps(
                occupied, cols, row, col, col_span, row_span):
            if col_span > 1:
                col_span -= 1
            else:
                row_span -= 1
        clone = copy.deepcopy(source)
        if col_span > 1:
            clone['colSpan'] = col_span
        else:
            clone.pop('colSpan', None)
        if row_span > 1:
            clone['rowSpan'] = row_span
        else:
            clone.pop('rowSpan', None)
        out.append(clone)
        _fill_rect(occupied, cols, row, col, col_span, row_span, index)
    while len(out) < count:
        out.append(empty_button())
    copied['buttons'] = out + extras
    return copied


def span_layout(buttons, rows, cols):
    """Per-cell layout: [{covered, colSpan, rowSpan, anchor}, ...]."""
    rows, cols = normalize_grid(rows, cols)
    count = rows * cols
    source = buttons if isinstance(buttons, list) else []
    occupied = [-1] * count
    layout = []
    for index in range(count):
        if occupied[index] != -1:
            layout.append({
                'covered': True,
                'colSpan': 1,
                'rowSpan': 1,
                'anchor': occupied[index],
            })
            continue
        source_button = source[index] if index < len(source) and isinstance(source[index], dict) else {}
        row, col = divmod(index, cols)
        col_span = min(_span_value(source_button.get('colSpan')), cols - col)
        row_span = min(_span_value(source_button.get('rowSpan')), rows - row)
        while (col_span > 1 or row_span > 1) and _rect_overlaps(
                occupied, cols, row, col, col_span, row_span):
            if col_span > 1:
                col_span -= 1
            else:
                row_span -= 1
        _fill_rect(occupied, cols, row, col, col_span, row_span, index)
        layout.append({
            'covered': False,
            'colSpan': col_span,
            'rowSpan': row_span,
            'anchor': index,
        })
    return layout
