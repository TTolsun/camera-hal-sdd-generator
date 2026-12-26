from hashlib import sha256

import pytest

from sdd.system_map import chapter_rows, evidence_changes, project
from sdd.editorial_titles import inventory, verify_titles, fingerprint


@pytest.fixture
def model(tmp_path):
    (tmp_path / "sample.txt").write_text("outside\nreviewed\n")
    label = dict(ko="장치 설정", en="Device setup")
    node = dict(name=label, role=label)
    link = dict(source="client", target="device", label=label, proof=["window"], kind="control")
    figure = dict(title=label, note=label, edges=["setup"], proof=dict(note=["window"]))
    source = dict(path="sample.txt", start=2, end=2, sha256=sha256(b"reviewed").hexdigest())
    return dict(nodes=dict(client=node, device=node), topics=dict(now="client", later="device"),
                edges=dict(setup=link), legend=dict(control=label), sources=dict(window=source),
                diagrams=dict(grid=dict(**figure, positions=dict(client=[0, 0], device=[1, 0])),
                              steps=figure))


def test_reviewed_maps(tmp_path, model):
    chapters = ["now", "later"]
    result = project(model, tmp_path, chapters)
    assert list(chapter_rows(model, chapters, {"now": ["intro"]}, "en")) == [["Device setup", "intro"]]
    for name, kind in [("grid", "structure"), ("steps", "trace")]:
        for item in result[name].values():
            assert f'data-view="{kind}"' in item["svg"] and "v1&gt;v2" in item["svg"]
            assert "sample.txt" not in str(item)
    (tmp_path / "sample.txt").write_text("other\nreviewed\n")
    assert project(model, tmp_path, chapters) == result
    (tmp_path / "sample.txt").write_text("other\nchanged\n")
    assert evidence_changes(tmp_path, model["sources"], model["edges"]) == ["setup"]
    with pytest.raises(ValueError, match="setup"):
        project(model, tmp_path, chapters)


@pytest.mark.parametrize("section,key,field,value", [
    ("edges", "setup", "kind", "unknown"),
    ("edges", "setup", "target", "absent"),
    ("edges", "setup", "proof", []),
    ("edges", "setup", "proof", ["missing"]),
    ("nodes", "client", "name", {"ko": "장치", "en": "장치"}),
    ("sources", "window", "path", "../other"),
    ("diagrams", "grid", "positions", {"client": [0, 0], "device": [0, 0]}),
    ("diagrams", "steps", "edges", ["setup", "setup"]),
])
def test_invalid_map(tmp_path, model, section, key, field, value):
    model[section][key][field] = value
    with pytest.raises(ValueError):
        project(model, tmp_path, model["topics"])


def test_unmapped_chapter(tmp_path, model):
    with pytest.raises(ValueError, match="chapter"):
        project(model, tmp_path, ["now", "later", "missing"])


def test_release_checks_directions_and_text(tmp_path, model):
    result = project(model, tmp_path, model["topics"])
    for lang, base in [("ko", tmp_path), ("en", tmp_path / "en")]:
        (base / "download/pages").mkdir(parents=True)
        (base / "download/pages/index.md").write_text("# Reader guide")
        svg = result["grid"][lang]["svg"]
        page = base / "index.html"
        page.write_text('<aside id="sidebar"><a href="index.html">Reader guide</a></aside>'
                        f'<h1>Reader guide</h1><article>{svg}</article>', "utf8")
    digest = fingerprint(inventory(tmp_path))
    original = page.read_text("utf8")
    page.write_text(original.replace("v1&gt;v2", "v2&gt;v1"), "utf8")
    with pytest.raises(ValueError, match="bilingual"):
        inventory(tmp_path)
    page.write_text(original.replace(">Device setup<", ">Other action<"), "utf8")
    with pytest.raises(ValueError, match="inventory"):
        verify_titles(tmp_path, digest)


def test_bundle_shows_only_complete_pairs(tmp_path, model):
    from sdd.system_map import guide_bundle

    pair = dict(ko="장치 구성", en="Device layout")
    model["table"] = dict(component=pair, tableLead=pair)
    for diagram in model["diagrams"].values():
        diagram.update(lead=pair, lesson=pair)
        diagram["proof"].update(lead=["window"], lesson=["window"])
    plan = dict(now=["contract", "trace"], later=["future-a", "future-b"])
    titles = dict(contract=dict(menu=pair), trace=dict(menu=pair))
    bundle = guide_bundle(model, tmp_path, plan, titles)
    assert "future" not in str(bundle) and "sample.txt" not in str(bundle)
    assert "(contract.md)" in bundle["markdown"] and "(trace.md)" in bundle["markdown"]
    assert len(bundle["views"]) == len(bundle["localized_figures"]) == 2
    del titles["trace"]
    with pytest.raises(ValueError, match="Incomplete"):
        guide_bundle(model, tmp_path, plan, titles)


def test_prose_only_and_unbound_windows(tmp_path, model):
    model["sources"]["unused"] = dict(model["sources"]["window"])
    with pytest.raises(ValueError, match="Unbound.*unused"):
        project(model, tmp_path, model["topics"])
    model["diagrams"]["steps"]["proof"] = {"note": ["unused"]}
    model["sources"]["unused"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="steps.note"):
        project(model, tmp_path, model["topics"])
    del model["diagrams"]["steps"]["proof"]
    with pytest.raises(ValueError, match="Missing map evidence: steps.note"):
        project(model, tmp_path, model["topics"])
