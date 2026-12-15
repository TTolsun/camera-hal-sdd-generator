import hashlib
import io
import json
from types import SimpleNamespace
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from sdd import publication
from sdd.site_build import BOOK_MANIFEST, MANIFEST, digest, verify_site


def save(root, **fields):
    data = {"schema": 1, **fields}
    data["build_id"] = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    (root / MANIFEST).write_text(json.dumps(data), encoding="utf-8")


def site(root, label, mounted=True):
    root.mkdir()
    (root / "index.html").write_text(label)
    outputs = {"index.html": digest(root / "index.html")}
    inputs = {}
    if mounted:
        book = root / "book"
        book.mkdir()
        (book / "index.html").write_text(label)
        (book / f"{label}.pdf").write_bytes(label.encode())
        inputs["design_book"] = {"source_commit": "a" * 40}
        save(book, **inputs["design_book"], outputs={p.name: digest(p) for p in book.iterdir()})
        outputs[BOOK_MANIFEST] = digest(root / BOOK_MANIFEST)
    save(root, outputs=outputs, inputs=inputs)
    return root


@pytest.mark.parametrize("mounted", [False, True])
def test_mount_and_update(tmp_path, mounted):
    out = site(tmp_path / "out", "old", mounted)
    stage = site(tmp_path / "stage", "new")
    (out / "book").mkdir(exist_ok=True)
    (out / "book/manual.txt").write_text("manual")
    publication.copy_site(stage, out)
    publication.copy_site(stage, out)
    verify_site(out)
    assert (out / "book/manual.txt").read_text() == "manual"
    assert not (out / "book/old.pdf").exists()
    assert (out / "book/new.pdf").read_bytes() == b"new"
    ordinary = site(tmp_path / "ordinary", "legacy", False)
    with pytest.raises(RuntimeError, match="Mount"):
        publication.copy_site(ordinary, out)
    verify_site(out)


@pytest.mark.parametrize("stop", ["book/new.pdf", BOOK_MANIFEST, MANIFEST])
def test_resume_mounted_update(tmp_path, monkeypatch, stop):
    out = site(tmp_path / "out", "old")
    stage = site(tmp_path / "stage", "new")
    replace = Path.replace

    def interrupt(path, target):
        if target == out / stop:
            raise OSError("interrupted")
        return replace(path, target)

    with monkeypatch.context() as context:
        context.setattr(Path, "replace", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            publication.copy_site(stage, out)
    publication.copy_site(stage, out)
    verify_site(out)
    assert not (out / "book/old.pdf").exists()


@pytest.mark.parametrize("name", ["book/old.pdf", "book/new.pdf", BOOK_MANIFEST])
def test_protect_edited_book_before_copy(tmp_path, name):
    out = site(tmp_path / "out", "old")
    stage = site(tmp_path / "stage", "new")
    (out / name).write_text("manual")
    with pytest.raises(RuntimeError):
        publication.copy_site(stage, out)
    assert (out / "index.html").read_text() == "old"
    assert (out / name).read_text() == "manual"


def test_remote_verifies_actual_book_files(tmp_path, monkeypatch):
    stage = site(tmp_path / "stage", "new")
    remote = site(tmp_path / "remote", "new")

    def fetch(request, timeout):
        return io.BytesIO((remote / urlsplit(request.full_url).path.lstrip("/")).read_bytes())

    monkeypatch.setattr(publication.urllib.request, "urlopen", fetch)
    elapsed = 0

    def advance(seconds):
        nonlocal elapsed
        elapsed += seconds

    # Keep the last retry from expiring midway through a file read on slow hosts.
    monkeypatch.setattr(publication, "time", SimpleNamespace(monotonic=lambda: elapsed, sleep=advance))
    publication.verify_remote(stage, "https://example.org")
    (remote / "book/new.pdf").write_text("stale")
    with pytest.raises(RuntimeError, match="book/new.pdf"):
        publication.verify_remote(stage, "https://example.org", timeout=0.1, interval=0.01)
