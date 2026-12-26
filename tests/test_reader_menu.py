import pytest

from sdd.reader_menu import plan_menu, project
from sdd.export_site import _navigation_html


def chapter(slug):
    return dict(slug=slug, title=slug, vendor="install", developer="debug")


def write(prompt, data, schema):
    return {key: dict(section="설정", label="찾기 " + key) for key in data["requested"]}


def translate(prompt, data, schema):
    return {k: v.replace("설정", "Setup").replace("찾기", "Find")
            for k, v in data["missing"].items()}


def test_projection_and_incremental_menu():
    plan = dict(chapters=[chapter("first"), chapter("next")], start=["overview"])
    menu = plan_menu(plan, write, translate)
    assert len(menu["changed"]) == 4
    assert plan_menu(plan, None, None, menu)["changed"] == []
    sections = [dict(id="index", group="시작하기", nav_links=["obsolete"]),
                dict(id="first-vendors", group="For Vendors", title="Full title")]
    rows, strings = project(plan, menu, sections)
    assert "nav_links" not in rows[0] and sections[0]["nav_links"] == ["obsolete"]
    assert rows[1]["title"] == "Full title" and "nav_label" not in sections[1]
    assert strings == {"설정": "Setup", "찾기 first-vendors": "Find first-vendors"}
    plan["published"] = {"first-developers": dict(title="New title")}
    assert plan_menu(plan, write, translate, menu)["changed"] == ["first-developers"]
    with pytest.raises(ValueError, match="Stale"):
        project(plan, menu, sections)


def test_projection_validates_roles_and_topics():
    plan = dict(chapters=list(map(chapter, "abc")))
    menu = plan_menu(plan, write, translate)
    with pytest.raises(ValueError, match="Wrong reader"):
        project(plan, menu, [dict(id="a-vendors", group="For Developers")])
    menu["ko"]["b-vendors"]["section"] = "다른 주제"
    with pytest.raises(ValueError, match="Non-contiguous"):
        project(plan, menu, [])
    menu["ko"]["c-vendors"]["section"] = "다른 주제"
    with pytest.raises(ValueError, match="boundaries"):
        project(plan, menu, [])


def test_feedback_targets_only_selected_label():
    plan = dict(chapters=[chapter("first")])
    menu = plan_menu(plan, write, translate)
    key = "first-vendors"
    plan["feedback"] = {key: "제품 이름 사용"}

    def revise(prompt, data, schema):
        assert "feedback" in prompt
        assert data["book"][key]["feedback"] == plan["feedback"][key]
        assert data["previous"] == {key: menu["ko"][key]}
        assert data["requested"] == [key]
        return {key: dict(section="설정", label="Camera")}

    result = plan_menu(plan, revise, None, menu)
    assert result["en"][key]["label"] == "Camera"
    assert plan_menu(plan, None, None, result)["changed"] == []


def test_short_labels_without_legacy_section_links():
    row = dict(nav_label="A & B", nav_section="Setup", _menu_headings=[("test", "A < B")])
    nav = "".join(_navigation_html([("Start", "Long", "index.md")], {"index.md": row},
                                   "index.md", "index.html"))
    assert "A &amp; B" in nav and "Long" not in nav
    assert 'href="index.html"' in nav and "#" not in nav
