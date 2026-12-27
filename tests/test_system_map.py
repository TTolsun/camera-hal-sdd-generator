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
    plan["now"] = {"vendors": "contract"}
    assert "(contract.md) | — |" in guide_bundle(model, tmp_path, plan, titles)["markdown"]
    plan["now"] = {"developers": "contract"}
    assert "| — | [장치 구성](contract.md)" in guide_bundle(model, tmp_path, plan, titles)["markdown"]
    plan["now"] = {"unknown": "contract"}
    with pytest.raises(ValueError, match="roles"):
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


@pytest.mark.parametrize("defect", [
    None, "missing", "extra", "changed", "unreviewed", "excluded", "unassigned",
    "direction", "condition", "translation", "lost-view", "wrong-view", "unbound", "reordered",
])
def test_independent_scope(tmp_path, model, defect):
    from copy import deepcopy
    from sdd.map_scope import verify_scope

    root = tmp_path / "design"
    root.mkdir()
    page = root / "interface"
    page.write_bytes(b"review")
    items = {v: dict(file="interface", allowed=["view"], view=v,
                     relations=deepcopy(model["edges"])) for v in model["diagrams"]}
    inventory = dict(files={"interface": sha256(b"review").hexdigest()},
                     views=list(items), items=items, order={k: ["setup"] for k in items})
    decisions = {v: dict(status="reviewed", mode="view", chapter="now",
                         reason="Entry route") for v in items}
    edge = model["edges"]["setup"]
    if defect == "missing":
        page.unlink()
    elif defect == "extra":
        (root / "new").write_bytes(b"new")
    elif defect == "changed":
        page.write_bytes(b"revised")
    elif defect == "unreviewed":
        decisions["grid"]["status"] = "pending"
    elif defect == "excluded":
        decisions["grid"]["mode"] = "exclude"
    elif defect == "unassigned":
        decisions["grid"].pop("chapter")
    elif defect == "direction":
        edge.update(source="device", target="client")
    elif defect == "condition":
        edge.update(kind="optional")
    elif defect == "translation":
        edge["label"]["en"] = "Always enabled"
    elif defect == "lost-view":
        del model["diagrams"]["grid"]
        del decisions["grid"]
    elif defect == "wrong-view":
        items["grid"]["view"] = "steps"
    elif defect == "reordered":
        model["edges"]["reverse"] = dict(edge, source="device", target="client")
        items["steps"]["relations"]["reverse"] = model["edges"]["reverse"]
        inventory["order"]["steps"].append("reverse")
        model["diagrams"]["steps"]["edges"].insert(0, "reverse")
    elif defect == "unbound":
        model["diagrams"]["grid"]["edges"].append("unknown")
    args = root, inventory, decisions, model, ["now", "later"]
    if defect is None:
        verify_scope(*args)
    else:
        with pytest.raises(ValueError):
            verify_scope(*args)


def test_grouped_map_preserves_feedback(tmp_path, model):
    steps = model["diagrams"]["steps"]
    model["edges"]["feedback"] = dict(model["edges"]["setup"], source="device",
                                      target="client", kind="event")
    model["legend"]["event"] = dict(ko="통지", en="Event")
    steps["edges"] = ["setup", "feedback"]
    steps["groups"] = [
        dict(title=dict(ko="제어", en="Control path"), edges=["setup"]),
        dict(title=dict(ko="결과", en="Results"), edges=["feedback"]),
    ]
    views = project(model, tmp_path, ["now", "later"])["steps"]
    for lang, heading in [("ko", "결과"), ("en", "Results")]:
        svg = views[lang]["svg"]
        assert heading in svg and "v1&gt;v2" in svg and "v2&gt;v1" in svg
    steps["groups"].reverse()
    with pytest.raises(ValueError, match="groups"):
        project(model, tmp_path, ["now", "later"])


def test_design_source_and_view_deleted_together(tmp_path, model):
    from sdd.map_scope import verify_scope

    root = tmp_path / "spec"
    root.mkdir()
    source = root / "introduction.rst"
    source.write_bytes(b"Camera Stack")
    item = dict(file=source.name, allowed=["view"], view="stack",
                relations=model["edges"])
    inventory = dict(files={source.name: sha256(source.read_bytes()).hexdigest()},
                     items={"camera-stack": item}, views=["stack", "grid", "steps"])
    decision = dict(status="reviewed", mode="view", chapter="now", reason="Entry routes")
    decisions = {"camera-stack": decision}
    args = root, inventory, decisions, model, ["now", "later"]
    with pytest.raises(ValueError, match="anchors"):
        verify_scope(*args)
    source.unlink()
    with pytest.raises(ValueError, match="design inputs"):
        verify_scope(*args)


def test_unjustified_exclusion(tmp_path, model):
    from sdd.map_scope import verify_scope

    files = {"sample.txt": sha256((tmp_path / "sample.txt").read_bytes()).hexdigest()}
    inventory = dict(files=files, views=list(model["diagrams"]), order={k: ["setup"] for k in model["diagrams"]},
                     items={"logo": dict(file="sample.txt", allowed=["exclude"])})
    decisions = {"logo": dict(status="reviewed", mode="exclude", reason=" ")}
    with pytest.raises(ValueError, match="reason"):
        verify_scope(tmp_path, inventory, decisions, model, ["now", "later"])


def test_libcamera_guide_requirements():
    import json
    from pathlib import Path
    from sdd.map_scope import verify_requirements

    folder = Path(__file__).resolve().parents[1] / "examples/libcamera/system-map"
    model = json.loads((folder / "model.json").read_bytes())
    spec = json.loads((folder / "requirements.json").read_bytes())
    assert list(spec["views"]) == [
        "stack", "architecture", "objects", "discovery", "frame", "feedback",
    ]
    assert spec["views"]["stack"]["source"] == "Documentation/introduction.rst#camera-stack"
    verify_requirements(model, spec)
    edge = model["edges"]["feedback-isp-stats"]
    edge["kind"] = "data"
    with pytest.raises(ValueError, match="changed view"):
        verify_requirements(model, spec)
    del model["diagrams"]["stack"]
    with pytest.raises(ValueError, match="views"):
        verify_requirements(model, spec)


def test_failure_branch_is_not_a_later_capture_step():
    from sdd.map_drawing import trace_rows

    links = [("app", "validate", "control"), ("validate", "apply", "control"),
             ("validate", "failed", "event")]
    assert list(trace_rows(links, [2])) == [
        (1, links[0], 1), (1, links[2], None), (2, links[1], 2),
    ]
    with pytest.raises(ValueError, match="terminal"):
        list(trace_rows(links, [0]))

def test_layered_component_map(tmp_path, model):
    figure = model["diagrams"]["grid"]
    del figure["positions"]
    title = dict(ko="사용자 공간", en="User space")
    layers = dict(focus="device", bands=[[0, title]], frames=[["client", "device"]],
                  boxes=dict(client=[0, 24, 260], device=[1, 24, 768]))
    figure["layers"] = layers
    views = project(model, tmp_path, ["now", "later"])["grid"]
    for lang, item in views.items():
        assert title[lang] in item["svg"]
        for ref in ("v1", "v2", "v1&gt;v2"):
            assert item["svg"].count(f'data-refs="{ref}"') == 1
    for invalid in (
        dict(boxes=dict(client=[0, 24, 260])),
        dict(boxes=dict(client=[0, 24, 260], device=[0, 240, 768])),
        dict(boxes=dict(client=[1, 24, 260], device=[0, 24, 768])),
        dict(bands=[]), dict(lanes={"setup": [120, 330]}),
        dict(frames=[["client"], ["client"]]), dict(related=["absent"]),
        dict(bands=[[0, title], [1, title]]),
        dict(lanes={"absent": [24, 260]}), dict(focus="absent"),
    ):
        figure["layers"] = {**layers, **invalid}
        with pytest.raises(ValueError, match="layer"):
            project(model, tmp_path, ["now", "later"])

def test_layer_spacing_follows_wrapped_relation(tmp_path, model):
    from xml.etree import ElementTree

    figure = model["diagrams"]["grid"]
    del figure["positions"]
    figure["layers"] = dict(focus="device", bands=[[0, dict(ko="공간", en="Space")]],
                            frames=[], boxes=dict(client=[0, 24, 260], device=[1, 24, 768]))

    def spacing(label):
        model["edges"]["setup"]["label"] = dict(ko="설정", en=label)
        svg = project(model, tmp_path, ["now", "later"])["grid"]["en"]["svg"]
        root = ElementTree.fromstring(svg)
        def box(key):
            return root.find(f".//{{*}}g[@data-refs='{key}']/{{*}}rect")
        return int(box("v2").get("y")) - int(box("v1").get("y")) - int(box("v1").get("height"))

    assert spacing("Setup") < spacing("Configure the device status") <= 102


def test_layer_heights_follow_names_and_notes_stay_secondary(tmp_path, model):
    from xml.etree import ElementTree
    from sdd.figure_style import MUTED

    figure = model["diagrams"]["grid"]
    del figure["positions"]
    figure["layers"] = dict(focus="device", bands=[[0, dict(ko="공간", en="Space")]],
                            frames=[], boxes=dict(client=[0, 24, 260], device=[1, 24, 768]))
    del model["diagrams"]["steps"]
    model["nodes"]["client"] = dict(model["nodes"]["client"], name=dict(
        ko="장치", en="Camera configuration manager"))
    views = project(model, tmp_path, ["now", "later"])["grid"]
    for lang, height in (("ko", "44"), ("en", "56")):
        root = ElementTree.fromstring(views[lang]["svg"])
        assert root.find(".//{*}g[@data-refs='v1']/{*}rect").get("height") == height
        assert root.find(".//{*}g[@data-refs='v2']/{*}rect").get("height") == "44"
        assert root[-1].get("fill") == MUTED
        assert root[-1].get("font-weight") == "400"
