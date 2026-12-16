"""Export the book using the site's normal page and complete-document downloads."""
from pathlib import Path
import re

from ..full_document import publish
from ..site_paths import owned_path


def reading_order(ko, en):
    """URLs keep their consecutive IDs even when a new chapter is inserted midway."""
    names = list(ko)
    expected = {"index.md", *(f"chapter-{i:02}.md" for i in range(1, len(names)))}
    if len(names) < 2 or names[0] != "index.md" or set(names) != expected or names != list(en):
        raise ValueError("두 언어의 목차와 장 순서가 일치해야 합니다.")
    return names


def build_downloads(root: Path, cfg, ko: dict[str, str], en: dict[str, str], commit: str) -> None:
    """Use the final rendered HTML, never the unformatted chapter text, for both editions."""
    if not cfg.site.full_document:
        return
    if not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", commit):
        raise ValueError("설계서 다운로드에는 분석한 커밋의 전체 해시가 필요합니다.")
    names = reading_order(ko, en)
    # publish() also accepts a monolingual site. This book requires both
    # editions, and neither may be missing pages when menus are installed.
    for prefix in ("", "en/"):
        for name in names:
            path = owned_path(root, prefix + name.removesuffix(".md") + ".html")
            if not path.is_file():
                raise ValueError(f"설계서 페이지가 없습니다. {path}")
    publish(root, [("", "", name) for name in names], site_title=cfg.site.title,
            source_commit=commit, public_url=cfg.site.public_url, pdf_downloads=cfg.site.pdf_downloads)
