import hashlib
import json

import pytest

from sdd import reader_edition, site_build, visual_audit


COMMIT = "a" * 40


def save(path, data):
    data.setdefault("build_id", hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest())
    path.write_text(json.dumps(data), encoding="utf-8")


def mount(root, broken=None, **overrides):
    book = root / "book"
    book.mkdir()
    (root / "index.html").write_text('<a id="guide" href="book/index.html#part">Book</a>')
    (book / "index.html").write_text('<a id="part" href="../index.html#guide">Home</a>')
    if broken:
        path = root / broken
        path.write_text(path.read_text().replace("#", "#broken-"))
    (book / "file.pdf").write_bytes(b"download")
    (root / reader_edition.REPORT).write_text("{}")
    child = {"schema": 1, "source_commit": COMMIT,
             "outputs": {p.name: site_build.digest(p) for p in book.iterdir()}}
    save(book / site_build.MANIFEST, {**child, **overrides})
    outputs = {rel: site_build.digest(root / rel)
               for rel in [site_build.BOOK_MANIFEST, "index.html", reader_edition.REPORT]}
    parent = {"schema": 1, "outputs": outputs, "inputs": {"design_book": {"source_commit": COMMIT}}}
    save(root / site_build.MANIFEST, parent)
    return parent


@pytest.mark.parametrize("manifest", [True, False])
def test_independent_book(tmp_path, monkeypatch, manifest):
    parent = mount(tmp_path)
    calls = []
    monkeypatch.setattr(reader_edition, "verify", lambda root, pages: calls.append(set(pages)))
    monkeypatch.setattr(visual_audit, "verify_published", lambda root, data: calls.append(data))
    assert site_build.verify_site(tmp_path, manifest)["html_pages"] == 2
    assert calls == [{"index.html"}] + ([parent] if manifest else [])


@pytest.mark.parametrize("file", ["index.html", "book/index.html"])
@pytest.mark.parametrize("manifest", [True, False])
def test_cross_edition_anchor(tmp_path, file, manifest):
    mount(tmp_path, broken=file)
    with pytest.raises(RuntimeError, match="Missing anchor"):
        site_build.verify_site(tmp_path, manifest=manifest)


@pytest.mark.parametrize("name", ["file.pdf", "index.html", "site-manifest.json"])
def test_child_integrity(tmp_path, name):
    mount(tmp_path)
    (tmp_path / "book" / name).write_bytes(b"edited")
    with pytest.raises(RuntimeError, match="book/" + name):
        site_build.verify_site(tmp_path)


@pytest.mark.parametrize("changes, message", [
    ({"schema": 2}, "schema"),
    ({"build_id": "0" * 64}, "build ID"),
    ({"source_commit": "b" * 40}, "source commit"),
    ({"outputs": {}}, "outputs"),
    ({"outputs": {"../index.html": "x"}}, "Unsafe site"),
])
def test_invalid_book(tmp_path, changes, message):
    mount(tmp_path, **changes)
    with pytest.raises(RuntimeError, match=message):
        site_build.verify_site(tmp_path)


def test_ordinary_build_preserves_mounted_book(tmp_path, tmp_cfg):
    root = tmp_path / "mounted"
    root.mkdir()
    mount(root)
    before = {p: site_build.digest(p) for p in root.rglob("*") if p.is_file()}
    with pytest.raises(RuntimeError, match="separate staging directory"):
        site_build.build_site(tmp_cfg, root, lambda *_: pytest.fail("unexpected render"), None)
    assert before == {p: site_build.digest(p) for p in root.rglob("*") if p.is_file()}
