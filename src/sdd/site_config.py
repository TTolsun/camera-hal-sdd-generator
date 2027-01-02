"""Read and replace the single site configuration without reserializing page HTML."""
from html.parser import HTMLParser
import json
from pathlib import Path


def viewer_script() -> bytes:
    """Keep the reader self-contained for mounted books and refreshed editions."""
    assets = Path(__file__).with_name("site_assets")
    return (assets / "diagram-style.js").read_bytes() + b"\n" + (assets / "site.js").read_bytes()


def encode(settings: dict) -> str:
    return json.dumps(settings, ensure_ascii=False).replace('<', '\\u003c')


def script(settings: dict) -> str:
    return f'<script id="site-config" type="application/json">{encode(settings)}</script>'


class _ConfigParser(HTMLParser):
    def __init__(self, document, page):
        super().__init__()
        self.page = page
        self.document = document
        self.start = self.end = None

    def _offset(self):
        line, column = self.getpos()
        return len(self.document) - len(self.document.split('\n', line - 1)[-1]) + column

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get('id') != 'site-config':
            return
        if (self.start is not None or tag != 'script'
                or attributes.get('type') != 'application/json'):
            raise ValueError(f'{self.page}: invalid or duplicate site-config')
        self.start = self._offset() + len(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == 'script' and self.start is not None and self.end is None:
            self.end = self._offset()


def read(document: str, page: str) -> tuple[dict, slice]:
    parser = _ConfigParser(document, page)
    parser.feed(document)
    parser.close()
    if parser.start is None or parser.end is None:
        raise ValueError(f'{page}: missing or incomplete site-config')
    body = slice(parser.start, parser.end)
    settings = json.loads(document[body])
    if not isinstance(settings, dict):
        raise ValueError(f'{page}: site-config must contain a JSON object')
    return settings, body


def replace(document: str, body: slice, settings: dict) -> str:
    return document[:body.start] + encode(settings) + document[body.stop:]
