"""Lossless slices of unified diffs, with separate context for continuations."""
import json
import re


def _cost(text):
    return len(json.dumps(text, ensure_ascii=False)) - 2


def _split(text, room):
    # Prefer complete hunks. Within one hunk keep complete lines, then
    # elements of a long data row. Never escape or strip the source twice.
    start = 0
    while start < len(text):
        hi = min(start + room, len(text))
        if _cost(text[start:hi]) > room:
            lo = start
            while lo + 1 < hi:
                mid = (lo + hi) // 2
                if _cost(text[start:mid]) <= room:
                    lo = mid
                else:
                    hi = mid
            hi = lo
        if hi == start:
            raise ValueError("Single file fragment exceeds comparison budget")
        if hi != len(text):
            for delimiter in ("\n@@ ", "\n", ",", " "):
                boundary = text.rfind(delimiter, start, hi)
                if boundary > start and boundary >= start + (hi - start) // 2:
                    hi = boundary + 1
                    break
        yield text[start:hi]
        start = hi


def chunks(delta, budget):
    """Concatenating the results must reproduce the original diff exactly."""
    room = budget - 2
    chunk, size = "", 0
    for patch in re.split(r"(?m)(?=^diff --git )", delta):
        if not patch:
            continue
        n = _cost(patch)
        if chunk and size + n > room:
            yield chunk
            chunk, size = "", 0
        if n > room:
            if patch.startswith("diff --git ") and _cost(patch.partition("\n")[0]) >= room:
                raise ValueError("Single file header exceeds comparison budget")
            yield from _split(patch, room)
        else:
            chunk += patch
            size += n
    if chunk:
        yield chunk


def located(delta, budget, start=0, end=None):
    """Retain original offsets even when rechecking a subset at a smaller budget."""
    end = len(delta) if end is None else end
    for part in chunks(delta[start:end], budget):
        stop = start + len(part)
        context = {}
        if not ((start == 0 or delta.startswith("diff --git ", start))
                and (stop == len(delta) or delta.startswith("diff --git ", stop))):
            file_at = delta.rfind("\ndiff --git ", 0, start + len("diff --git "))
            file_at = file_at + 1 if file_at >= 0 else 0
            hunk = delta.rfind("\n@@ ", file_at, start + 1)
            line = delta.rfind("\n", file_at, start) + 1
            context["fragment"] = dict(
                file=delta[file_at:].partition("\n")[0],
                start=start, stop=stop, line=delta.count("\n", 0, start) + 1,
                column=start - line, prefix=delta[line:line + 1],
                hunk=delta[hunk + 1:hunk + 201].split("\n")[0] if hunk >= 0 else "",
                preceding=delta[max(file_at, start - 240):start],
                following=delta[stop:stop + 240] if not delta.startswith("diff --git ", stop) else "",
                continues=stop < len(delta) and delta[stop - 1] != "\n")
        yield start, part, context
        start = stop
    if start != end:
        raise ValueError("Incomplete patch coverage")
