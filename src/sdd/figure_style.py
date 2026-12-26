"""Shared process and map drawing palette and line measurement."""
import unicodedata

INK, ACCENT, MUTED = "#0a0a0a", "#c22e09", "#52565c"
SOFT, LINE, DARK = "#fafafa", "#d4dad8", "#0a0a0a"


def _measure(s, size):
    return size * sum(1 if unicodedata.east_asian_width(c) in "WF" else
                      .88 if c.isupper() else .63 for c in s)


def _wrap(value, width, size):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a non-empty figure label")
    rows, line = [], ""
    for word in value.split():
        if line and _measure(line + " " + word, size) > width:
            rows.append(line)
            line = ""
        if _measure(word, size) > width:
            raise ValueError(f"Shorten the figure label: {word}")
        line = (line + " " + word).strip()
    return rows + [line]
