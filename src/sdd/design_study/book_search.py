"""Build a unified reader index for each collection without altering its source index."""
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit

from .. import site_config
from ..site_paths import owned_path


_SCRIPT = re.compile(r'(<script defer src=")(?:\.{1,2}/)*assets/(?:combined-)?site\.js(?:\?[^"]*)?(">)')


def _version(data):
    return sha256(data).hexdigest()[:12]


def _merged(collections, destination):
    # Each index uses its own language root. Preserve fragments (including
    # encoded heading IDs) and any symbol metadata without round-tripping HTML.
    rows, terms = [], set()
    for directory, entries in collections:
        for item in entries:
            url = urlsplit(item["url"])
            if url.scheme or url.netloc or url.path.startswith("/") or not url.path:
                raise ValueError(f"Invalid relative search link: {item['url']}")
            target = posixpath.normpath(posixpath.join(directory, url.path))
            if (not target.endswith(".html") or target.startswith("../") or "\\" in target
                    or any(unquote(part) in {".", ".."} for part in target.split("/"))):
                raise ValueError(f"Search link leaves the site: {target}")
            link = url._replace(path=posixpath.relpath(target, destination)).geturl()
            # Book pages already include terms from the parent glossary.
            if url.fragment.startswith("term-"):
                if link in terms:
                    continue
                terms.add(link)
            rows.append(dict(item, url=link))
    # Search displays the first 100 results. Keep chapter headings ahead of
    # the much larger symbol inventory when their match ranks are equal.
    rows.sort(key=lambda row: row.get("kind") == "symbol")
    return json.dumps(rows, ensure_ascii=False).encode("utf-8")


def combine_search(stage: Path, legacy: dict[str, list[str]], new_pages: list[str]) -> None:
    """Point only mounted reader pages at the new viewer and merged indexes."""
    script = (Path(__file__).parents[1] / "site_assets/site.js").read_bytes()
    version = _version(script)
    for root in (stage, stage / "book"):
        owned_path(root, "assets/combined-site.js").write_bytes(script)
    for language, prefix in (("ko", ""), ("en", "en/")):
        directories = [prefix or ".", "book/" + prefix]
        collections = [(directory, json.loads((stage / directory / "assets/search.json")
                                               .read_text(encoding="utf-8"))) for directory in directories]
        for directory, pages, assets in zip(directories, (legacy[language], new_pages), (".", "book"), strict=True):
            data = _merged(collections, directory)
            owned_path(stage, f"{directory}/assets/combined-search.json").write_bytes(data)
            for page in pages:
                path = owned_path(stage / directory, page)
                document = path.read_text(encoding="utf-8")
                config, slot = site_config.read(document, page)
                config["searchIndex"] = "assets/combined-search.json?v=" + _version(data)
                document = site_config.replace(document, slot, config)
                src = posixpath.relpath(f"{assets}/assets/combined-site.js", posixpath.dirname(f"{directory}/{page}"))
                document, count = _SCRIPT.subn(lambda m: f"{m[1]}{src}?v={version}{m[2]}", document)
                if count != 1:
                    raise ValueError(f"Expected a single viewer script on {page}")
                path.write_text(document, encoding="utf-8", newline="\n")
