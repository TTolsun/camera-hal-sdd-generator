import json

import pytest

from sdd.chapter_lifecycle import apply_bookmarks, next_review, reconcile
from sdd.site_build import MANIFEST, verify_site, write_manifest


def plan():
    return {
        "previous": {"index.html": ["old"], "device.html": ["setup"], "logs.html": []},
        "current": {"index.html": ["start", "driver"], "new.html": []},
        "decisions": {
            "index.html": dict(action="keep", target="index.html", moves={"old": "start"}),
            "device.html": dict(action="merge", target="index.html", default="start",
                                reason="The driver is chosen at startup", moves={"setup": "driver"}),
            "logs.html": dict(action="remove", target="index.html", default="start",
                              reason="Troubleshooting is outside the introductory task"),
        },
    }


@pytest.mark.parametrize("edit", [
    lambda p: p["decisions"].pop("logs.html"),
    lambda p: p["decisions"]["device.html"].update(reason="   "),
    lambda p: p["decisions"]["device.html"].update(target="logs.html"),
    lambda p: p["decisions"]["device.html"].update(target="../index.html"),
    lambda p: p["decisions"]["device.html"].update(moves={}),
    lambda p: p["decisions"]["logs.html"].update(default="unknown"),
    lambda p: p["decisions"]["index.html"].update(action="remove"),
    lambda p: p["current"]["index.html"].append("old"),
])
def test_reject_unreviewed_or_broken_plan(edit):
    data = plan()
    edit(data)
    with pytest.raises(ValueError):
        reconcile(**data)


def test_next_review_preserves_old_routes_and_includes_new_pages():
    data = plan()
    following = next_review(**data)
    assert following["previous"]["index.html"] == ["start", "driver", "old"]
    assert following["decisions"]["new.html"]["action"] == "keep"
    routes, aliases = reconcile(**data)
    assert reconcile(current=data["current"], **following) == (routes, {**aliases, "new.html": {}})


def test_verify_both_languages_before_adding_bookmarks(tmp_path):
    (tmp_path / "en").mkdir()
    text = '<article><h2 id="start">Start</h2><h3 id="driver">Device</h3></article>'
    for folder in (tmp_path, tmp_path / "en"):
        (folder / "index.html").write_text(text, encoding="utf8")
        (folder / "new.html").write_text("<article>New</article>", encoding="utf8")
    en = tmp_path / "en/index.html"
    en.write_text(text.replace("driver", "missing"), encoding="utf8")
    paths = [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.html")]
    manifest = dict(schema=1, engine={})
    write_manifest(tmp_path, manifest, paths)
    with pytest.raises(ValueError, match="destination"):
        apply_bookmarks(tmp_path, **plan())
    assert (tmp_path / "index.html").read_text() == text
    assert not (tmp_path / "device.html").exists()
    en.write_text(text, encoding="utf8")
    write_manifest(tmp_path, manifest, paths)
    apply_bookmarks(tmp_path, **plan())
    assert verify_site(tmp_path)["html_pages"] == 8
    for folder in (tmp_path, tmp_path / "en"):
        assert 'id="old"' in (folder / "index.html").read_text()
        assert '["setup", "driver"]' in (folder / "device.html").read_text(encoding="utf8")
        assert "index.html#start" in (folder / "logs.html").read_text(encoding="utf8")
    assert "en/logs.html" in json.loads((tmp_path / MANIFEST).read_bytes())["outputs"]
