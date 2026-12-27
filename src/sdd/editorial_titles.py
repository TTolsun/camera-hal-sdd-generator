"""Portable bilingual release gate. Only the standard library is needed at the publisher."""
import hashlib
import json
import re
from html.parser import HTMLParser
from urllib.parse import unquote


RULE = """장·절·소제목·그림·메뉴는 구체적인 개념과 관계를 담은 짧은 명사구로 씁니다.
번호, 질문, 지시, 모호한 표현과 제품명 반복은 피합니다. 조건, 부정과 코드 이름은 보존합니다.
메뉴는 탐색어, 장은 독자의 판단 또는 구현 과제, 절은 개념, 소제목은 조건, 그림은 보이는 관계를 드러냅니다.
영어도 같은 범위의 자연스러운 명사구로 씁니다. 질문과 설명은 본문에 둡니다."""
GENERIC = {
    "예외", "확인방법", "정상순서", "제품이하는일", "프로그램이할수있는일", "제품을이루는부분",
    "코드를바꾸기전에", "적용을결정하기전에", "고객사담당자가열장", "개발자가열장",
    "exception", "exceptions", "beforechangingthecode", "beforedecidingtoapply",
    "overview", "summary", "nextsteps", "정리", "다음확인", "확인사항",
}
BAD = re.compile(
    r"[?？!！]|[.。]$|^(?:(?:제\s*)?\d+\s*[장절]|\d+[.)、]\s|(?:chapter|section)\s+\d+)"
    r"|^(?:how|what|why|when|where|who|which|whose|does|did|should|would|could|is|are)\s"
    r"|(?:합니까|습니까|합니다|입니다|할까요|되나요|하는가|한다|된다|할까|하나요|하세요)$"
    r"|(?:^|\s)(?:어떤|어떻게|무엇을|언제|왜)\s", re.I)


def check_title(value, seen, *, english=False):
    key = "".join(value.casefold().split())
    if (not re.search(r"[가-힣A-Za-z]", value) or value.strip() != value
            or re.search(r"[\r\n<>\x00-\x1f]", value) or BAD.search(value)
            or key in GENERIC or key in seen or english and re.search("[가-힣]", value)):
        raise ValueError(f"Expected a distinct concept title: {value!r}")
    seen.add(key)


class _Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.headings, self.figures, self.menu = [], [], []
        self.sidebar = self.article = self.capture = None
        self.maps = []
        self.route = None
        self.in_route = False
        self.drawings = []
        self.in_drawing = False
        self.section = ""
        self.map_content = None
        self.tocs = {}
        self.toc = None
        self.feed(path.read_text("utf8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.article and tag == "p" and "chapter-route" in a.get("class", "").split():
            if self.route is not None:
                raise ValueError("Duplicate chapter route")
            self.route = []
            self.in_route = True
        if self.in_route and tag == "a":
            self.route.append(a.get("href", ""))
        if self.article and tag in ("h2", "h3"):
            self.section = a.get("id", "")
        if self.article and tag == "svg" and "data-view" in a:
            self.in_drawing = True
            self.drawings.append([self.section, a["data-view"], []])
        if self.in_drawing and tag == "g" and "data-refs" in a:
            self.drawings[-1][2].append(a["data-refs"])
        if self.article and tag == "svg" and a.get("data-view") in ("structure", "trace"):
            self.map_content = []
            self.maps.append(dict(kind=a["data-view"], links=[]))
        if self.map_content is not None:
            self.map_content.append((tag, attrs))
            if tag == "g" and "data-refs" in a:
                self.maps[-1]["links"].append(a["data-refs"])
            if tag == "path":
                self.maps[-1]["links"].append((a.get("stroke"), a.get("stroke-dasharray")))
        if a.get("id") == "sidebar":
            self.sidebar = tag
        for container, name in (("aside", "page-toc"), ("details", "mobile-toc")):
            if tag == container and name in (a.get("class") or "").split():
                if name in self.tocs:
                    raise ValueError(f"Duplicate {name}")
                self.toc = (tag, name)
                self.tocs[name] = []
        if self.toc and tag == "a":
            self.capture = [tag, unquote(a.get("href", "")), ""]
        if tag == "article":
            self.article = True
        if tag == "h1" or self.article and tag in ("h2", "h3", "h4", "h5", "h6"):
            self.capture = [tag, a.get("id", ""), ""]
        if self.sidebar and tag in ("a", "summary"):
            self.capture = [tag, a.get("href", ""), ""]
        if self.article and tag == "svg" and "data-view" in a:
            self.figures.append(a.get("aria-label", ""))

    def handle_data(self, data):
        if self.map_content is not None:
            self.map_content.append(data)
        if self.capture:
            self.capture[2] += data

    def handle_endtag(self, tag):
        if tag == "p":
            self.in_route = False
        if tag == "svg":
            self.in_drawing = False
        if self.map_content is not None:
            self.map_content.append("/" + tag)
            if tag == "svg":
                if not any(isinstance(ref, str) and ">" in ref for ref in self.maps[-1]["links"]):
                    raise ValueError("Missing map relationships")
                self.maps[-1]["digest"] = fingerprint(self.map_content)
                self.map_content = None
        if self.toc and tag == self.toc[0]:
            self.toc = None
        if tag == self.sidebar:
            self.sidebar = None
        if tag == "article":
            self.article = False
        if self.capture and self.capture[0] == tag:
            self.capture[2] = self.capture[2].strip()
            if self.toc and tag == "a":
                self.tocs[self.toc[1]].append(self.capture[1:])
            else:
                (self.menu if tag in ("a", "summary") else self.headings).append(self.capture)
            self.capture = None


def markdown_titles(text):
    fence = None
    for line in text.splitlines():
        if fence:
            if re.fullmatch(re.escape(fence) + fence[0] + r"*\s*", line):
                fence = None
        elif start := re.match(r"(```+|~~~+)", line):
            fence = start[1]
        elif heading := re.match(r"^(#{1,6}) +(.+?)(?: +\{#[^}]+\})?$", line):
            label = re.sub(r'^<a id="[^"]+"></a>', "", heading[2])
            yield "h" + str(len(heading[1])), re.sub(r"\\([_*\[\]])", r"\1", label)


def check_reader_overlap(entries):
    """Compare whole navigation names, keeping shared technical terms usable."""
    seen = {}
    for role, kind, text in entries:
        name = text.casefold().strip()
        if kind == "section":
            name = re.sub(r"^(?:외부|external)\s+", "", name)
        key = "".join(name.split())
        other, original = seen.setdefault(key, (role, text))
        if other != role:
            raise ValueError(f"Reader menu overlap: {other} {original!r} / {role} {text!r}")


def _reader_entries(menu):
    role = None
    for tag, _, text in menu:
        if tag == "summary" and text in ("For Vendors", "For Developers"):
            role = text
        elif role:
            yield role, "section" if tag == "summary" else "label", text


def check_navigation_page(page, documents):
    """Document links belong in the sidebar. Both TOCs follow the article."""
    links = [url for tag, url, _ in page.menu if tag == "a"]
    if sorted(links) != sorted(documents):
        raise ValueError("Expected one sidebar link per document and no fragments")
    check_reader_overlap(_reader_entries(page.menu))
    expected = [["#" + key, label] for level, key, label in page.headings if level != "h1"]
    if any(not key[1:] for key, _ in expected) or len({k for k, _ in expected}) != len(expected):
        raise ValueError("Missing or duplicate section ID")
    for name in ("page-toc", "mobile-toc"):
        if page.tocs.get(name, []) != expected:
            raise ValueError(f"Section links or labels differ in {name}")


def inventory(root, *, check_navigation=True, redirects=()):
    """Read the rendered edition, not the writer's draft. Anchor order is significant."""
    result = {}
    for lang, base in (("ko", root), ("en", root / "en")):
        pages = {}
        documents = set()
        paths = sorted(p for p in base.glob("*.html") if p.name not in redirects)
        for path in paths:
            page = _Page(path)
            if check_navigation:
                try:
                    check_navigation_page(page, [p.name for p in paths])
                except ValueError as error:
                    raise ValueError(f"{path}: {error}") from error
            if not page.headings or page.headings[0][0] != "h1":
                raise ValueError(f"Missing title in {path}")
            seen = set()
            try:
                for level, _, value in page.headings:
                    check_title(value, documents if level == "h1" else seen, english=lang == "en")
                figures = set()
                for title in page.figures:
                    check_title(title, figures, english=lang == "en")
                for _, _, title in page.menu:
                    check_title(title, set(), english=lang == "en")
            except ValueError as error:
                raise ValueError(f"{path}: {error}") from error
            download = base / "download" / "pages" / (path.stem + ".md")
            projected = [(level, value) for level, _, value in page.headings]
            if list(markdown_titles(download.read_text("utf8"))) != projected:
                raise ValueError(f"Download title drift: {path}")
            pages[path.name] = dict(headings=page.headings, figures=page.figures, menu=page.menu)
            if page.maps:
                pages[path.name]["maps"] = page.maps
            if page.route is not None:
                if (len(page.route) != 2 or not page.route[1].startswith("#")
                        or sum(d[0] == page.route[1][1:] for d in page.drawings) != 1):
                    raise ValueError(f"Invalid chapter illustration route: {path}")
                pages[path.name].update(route=page.route, drawings=page.drawings,
                                        article=fingerprint(path.read_text("utf8").split("<article>", 1)[-1]
                                                            .split("</article>", 1)[0]))
        targets = {f"{name}#{anchor}" for name, p in pages.items() if p.get("maps")
                   for _, anchor, label in p["headings"] if label in p["figures"]}
        for name, p in pages.items():
            if "route" in p and p["route"][0] not in targets:
                raise ValueError(f"Invalid overview illustration route: {name}")
        result[lang] = pages
    def shape(pages):
        return {key: ([h[:2] for h in p["headings"]], len(p["figures"]),
                      [m[:2] for m in p["menu"]],
                      [(m["kind"], m["links"]) for m in p.get("maps", [])],
                      p.get("route"), p.get("drawings"))
                for key, p in pages.items()}
    if not result["ko"] or shape(result["ko"]) != shape(result["en"]):
        raise ValueError("Different bilingual title locations")
    return result


def fingerprint(titles):
    return hashlib.sha256(json.dumps(titles, sort_keys=True).encode()).hexdigest()


def verify_titles(root, expected, redirects=()):
    if fingerprint(inventory(root, redirects=redirects)) != expected:
        raise ValueError("Title inventory differs from the reviewed edition")
