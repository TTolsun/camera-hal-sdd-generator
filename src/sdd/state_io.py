"""Atomic JSON state persistence without workflow dependencies."""
import hashlib
import json
import tempfile
import time
from pathlib import Path


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def json_digest(value):
    """Preserve the sorted UTF-8 JSON encoding used in existing review records."""
    return text_digest(json.dumps(value, ensure_ascii=False, sort_keys=True))


def read_json(path):
    return json.loads(path.read_bytes())


def save(path, data, *, indent=2, sort_keys=False, newline=None, before_replace=None):
    """Replace one complete JSON file; callers own read/modify/write locking."""
    text = json.dumps(data, ensure_ascii=False, indent=indent, sort_keys=sort_keys) + "\n"
    replace_text(path, text, newline=newline, before_replace=before_replace)


def replace_text(path, text, *, newline=None, before_replace=None):
    """Atomically replace one UTF-8 file beside its destination."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        # Exclusive creation isolates overlapping saves and stale temporary files.
        # Keep the file beside its destination for a same-filesystem replacement.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline=newline,
                                         prefix=f".{path.name}.", suffix=".tmp",
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        # Windows readers/scanners can briefly deny an otherwise valid atomic
        # replacement. Retry the same prepared file; never delete the old state.
        delays = (0, .01, .025, .05, .1, .2, .4)
        for index, delay in enumerate(delays):
            if delay:
                time.sleep(delay)
            try:
                if before_replace is not None:
                    before_replace()
                temporary.replace(path)
                return
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or index == len(delays) - 1:
                    raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
