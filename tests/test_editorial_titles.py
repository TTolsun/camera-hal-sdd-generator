from pathlib import Path
import pytest

from sdd.edition_review import apply_titles, evidence_index, reviewed_digest
from sdd.editorial_titles import check_title, markdown_titles, verify_titles
from sdd.design_study.concept_titles import concept


@pytest.mark.parametrize("title", ["제품이 하는 일", "예외", "cam은 어떤 후보를 수락합니까",
                                  "How to check", "When buffers arrive", "Chapter 4 Limits"])
def test_questions_and_empty_labels(title):
    with pytest.raises(ValueError):
        check_title(title, set())


def test_identifier_and_anchors():
    for title in ["3A 제어", "가져오기 실패와 memoryType_", "UVC buffer ownership"]:
        check_title(title, set())
        concept(title, set())
    assert list(markdown_titles('## <a id="d1-a"></a>memoryType\\_\n~~~text\n# hide\n~~~')) == [
        ("h2", "memoryType_")]


def test_preserve_addresses_and_literals():
    source = "# OLD\n## Other {#stable}\n~~~text\n# literal\n~~~\n"
    titles = {"@": dict(ko="연동 조건", en="Integration conditions"),
              "stable": dict(ko="다중 출력", en="Multiple outputs")}
    text, section, _, _ = apply_titles(source, {}, [], [], titles, [], {})
    assert text == source.replace("OLD", "연동 조건").replace("Other", "다중 출력")
    assert section["title"] == "연동 조건"
    with pytest.raises(ValueError):
        apply_titles(source.replace("stable", "lost"), {}, [], [], titles, [], {})


def test_changed_source_and_transitive_prerequisites(tmp_path):
    f = tmp_path / "device.cc"
    f.write_text("contract\nimplementation\n")
    plan = {"a": dict(depends=[]), "b": dict(depends=["a"]), "c": dict(depends=["b"])}
    pages = {"driver": dict(topic="a", contract="buffer lifetime", sources=["device.cc:1-1"])}
    old = evidence_index(tmp_path, plan, pages)
    f.write_text("contract\nother\n")
    assert not evidence_index(tmp_path, plan, pages, old)["affected"]
    f.write_text("changed\nother\n")
    assert evidence_index(tmp_path, plan, pages, old)["affected"] == [
        ["a", "direct"], ["b", "prerequisite"], ["c", "prerequisite"]]
    with pytest.raises(ValueError):
        evidence_index(tmp_path, {"a": dict(depends=["b"])}, pages)


def test_published_title_gate(tmp_path):
    titles = {"index": {"@": dict(ko="제품 연동", en="Integration"),
                        "device": dict(ko="장치 구성", en="Device layout")}}
    for lang, root in [("ko", tmp_path), ("en", tmp_path / "en")]:
        folder = root / "download/pages"
        folder.mkdir(parents=True)
        title, label = [p[lang] for p in titles["index"].values()]
        (root / "index.html").write_text(
            f'<aside id="sidebar"><a href="index.html">{title}</a></aside>'
            f'<aside class="page-toc"><a href="#device">{label}</a></aside>'
            f'<details class="mobile-toc"><a href="#device">{label}</a></details>'
            f'<h1>{title}</h1><article><h2 id="device">{label}</h2>'
            f'<svg data-view="branch" aria-label="{label}"></svg></article>', "utf8")
        (folder / "index.md").write_text(f"# {title}\n## {label}", "utf8")
    links = {"index": ["device"]}
    digest = reviewed_digest(tmp_path, titles, links)
    verify_titles(tmp_path, digest)
    html = tmp_path / "en/index.html"
    html.write_text(html.read_text("utf8").replace('label="Device layout"', 'label="Output layout"'), "utf8")
    with pytest.raises(ValueError, match="disagree"):
        reviewed_digest(tmp_path, titles, links)
    with pytest.raises(ValueError, match="inventory"):
        verify_titles(tmp_path, digest)
    (folder / "index.md").write_text("# Different")
    with pytest.raises(ValueError, match="drift"):
        verify_titles(tmp_path, digest)


def test_navigation_inherits_document_title(tmp_path):
    for root in (tmp_path, tmp_path / "en"):
        (root / "download/pages").mkdir(parents=True)
        (root / "download/pages/index.md").write_text("# Device layout")
        (root / "index.html").write_text(
            '<aside id="sidebar"><summary>Setup</summary><a href="index.html">Old label</a></aside>'
            '<h1>Device layout</h1>')
    titles = {"index": {"@": dict(ko="Device layout", en="Device layout")}}
    with pytest.raises(ValueError, match="groups"):
        reviewed_digest(tmp_path, titles, {"index": []})
    with pytest.raises(ValueError, match="entry"):
        reviewed_digest(tmp_path, titles, {"index": []}, [dict(ko="Setup", en="Setup")])


def test_extension_protects_reused_pages_and_internal_links(tmp_path):
    from shutil import copytree
    from sdd.edition_review import verify_extension

    old, new = tmp_path / "old", tmp_path / "new"

    def write(base, name, title, anchor="start", body="example", node="source"):
        (base / "download/pages").mkdir(parents=True, exist_ok=True)
        (base / name).write_text(
            '<aside id="sidebar"><a href="index.html">Device setup</a>'
            '<a href="extra.html">Buffer lifetime</a></aside>'
            f'<aside class="page-toc"><a href="#{anchor}">Device layout</a></aside>'
            f'<details class="mobile-toc"><a href="#{anchor}">Device layout</a></details>'
            f'<h1>{title}</h1><article><h2 id="{anchor}">Device layout</h2>'
            f'<p>{body}</p><svg data-view="branch" aria-label="Device layout">{node}</svg></article>')
        (base / "download/pages" / name.replace(".html", ".md")).write_text(
            f"# {title}\n## Device layout\n{body}")

    for base in (old, old / "en"):
        write(base, "index.html", "Device setup")
        path = base / "index.html"
        path.write_text(path.read_text().replace('href="extra.html"', 'href="index.html#start"'))
    copytree(old, new)
    for base in (new, new / "en"):
        write(base, "index.html", "Device setup")
        write(base, "extra.html", "Buffer lifetime")
    with pytest.raises(ValueError, match="scope"):
        verify_extension(old, new, [])
    assert verify_extension(old, new, ["extra.html"]) == ["extra.html"]
    for edit in [dict(body="changed"), dict(node="unexpected")]:
        write(new / "en", "index.html", "Device setup", **edit)
        with pytest.raises(ValueError, match="Unreviewed"):
            verify_extension(old, new, ["extra.html"])
    write(new / "en", "index.html", "Device setup", anchor="new")
    write(new, "index.html", "Device setup", anchor="new")
    with pytest.raises(ValueError, match="anchor"):
        verify_extension(old, new, ["extra.html", "index.html"])


@pytest.mark.parametrize("bad,reason", [
    ('href="index.html#device"', "sidebar"),
    ('href="#device"', "sidebar"),
    ('href="other.html"', "sidebar"),
    ('class="missing"', "page-toc"),
    ('href="#gone"', "mobile-toc"),
    ('>Wrong label<', "mobile-toc"),
])
def test_document_navigation_and_both_contents(tmp_path, bad, reason):
    from sdd.editorial_titles import _Page, check_navigation_page

    page = tmp_path / "index.html"
    menu = '<aside id="sidebar"><a href="index.html">Guide</a></aside>'
    link = '<a href="#device">Device layout</a>'
    right = f'<aside class="page-toc">{link}</aside>'
    mobile = f'<details class="mobile-toc">{link}</details>'
    body = '<article><h2 id="device">Device layout</h2><a href="#device">Jump</a></article>'

    def check():
        page.write_text(menu + mobile + body + right, "utf8")
        check_navigation_page(_Page(page), [page.name])

    check()
    if reason == "sidebar":
        menu = menu.replace('href="index.html"', bad)
    elif reason == "page-toc":
        right = right.replace('class="page-toc"', bad)
    else:
        mobile = mobile.replace('href="#device"' if bad.startswith("href") else ">Device layout<", bad)
    with pytest.raises(ValueError, match=reason):
        check()


def test_rendered_reader_categories_cannot_repeat_with_external_prefix(tmp_path):
    from sdd.editorial_titles import _Page, check_navigation_page

    path = tmp_path / "index.html"
    path.write_text('<aside id="sidebar"><details><summary>For Vendors</summary>'
                    '<details><summary>Platform 연동</summary><a href="v.html">앱 연결</a></details>'
                    '</details><details><summary>For Developers</summary>'
                    '<details><summary>외부 Platform 연동</summary><a href="d.html">공유 풀</a>'
                    '</details></details></aside>', "utf8")
    with pytest.raises(ValueError, match="Reader menu overlap"):
        check_navigation_page(_Page(path), ["v.html", "d.html"])
