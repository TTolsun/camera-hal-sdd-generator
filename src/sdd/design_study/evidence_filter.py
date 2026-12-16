"""Shared exclusions before tracked evidence enters a design study prompt."""
import re

from ..matching import match_any


_SENSITIVE = re.compile(
    r"(?:^|[/_.-])(?:secrets?|credentials?|passwords?|tokens?|private[-_]?keys?|"
    r"auth|kubeconfig|env|settings|deploy(?:ment)?|vault)(?:[/_.-]|$)|"
    r"(?:^|[/_.-])(?:local|config|private|production)(?:[_.-][^/]*)?\.ya?ml$", re.I)
_CREDENTIAL = re.compile(
    r"-----BEGIN [\w ]*PRIVATE KEY-----|(?:password|passwd|secret|api[_-]?key|access[_-]?token|"
    r"private[_-]?key|authorization|client[_-]?secret|token|access[_-]?key)['\"]?\s*[:=]|"
    r"://[^\s/@]+:[^\s/@]+@", re.I)


def skip_path(path, exclude, *, supported=True):
    name = str(path)
    if (re.search(r"[\\:\x00-\x1f]", name) or any(part.startswith(".") for part in path.parts)
            or match_any(name, exclude)):
        return "excluded"
    if not supported:
        return "unsupported"
    if _SENSITIVE.search(name):
        return "sensitive"
    return None


def skip_text(text):
    if not text.strip() or re.search(r"[\x00-\x08\x0e-\x1f\x7f]", text):
        return "binary_or_empty"
    if _CREDENTIAL.search(text):
        return "sensitive"
    return None
