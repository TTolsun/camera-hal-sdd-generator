"""Protect the location and kind of an answer through bilingual rendering."""
from hashlib import sha256
import json

import pytest

from sdd import editorial
from sdd.reader_checks import check_edition


PAGE = """<article><h2 id="start">Start</h2>
<p>Use <code>map()</code>. Keep memory.</p>
<h3 id="pic">Example</h3>
<pre><svg><g><title>Signal</title><text>Signal</text></g>
<text>Check</text><text>status.</text></svg></pre>
<p><a href="next.html#done">Next</a></p>
<div><table><tr><td>Queue</td><td>A, <code>B</code></td></tr></table></div>
<h2 id="other">Other</h2><p>map() Signal Check status.</p>
<ul><li><strong id="term-fd">fd</strong> File Descriptor
<small><a href="#term-file">See file</a></small></li>
<li><strong id="term-file">File</strong> An open file</li></ul></article>"""

RULES = [
    dict(section="start.html#start", kind="prose", both=["map()", "Keep memory."]),
    dict(section="start.html#pic", kind="figure", ko=["Signal", "Check status."],
         en=["Signal", "Check status."], exclude=["3000"]),
    dict(section="start.html#pic", kind="table", both=["Queue | A, B"]),
    dict(section="start.html#pic", kind="prose", links=["next.html#done"]),
    dict(section="start.html#term-fd", kind="term", both=["File Descriptor"], links=["#term-file"]),
]


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "en").mkdir()
    for base in (tmp_path, tmp_path / "en"):
        (base / "start.html").write_text(PAGE, "utf8")
        (base / "next.html").write_text('<article><h2 id="done">Done</h2></article>', "utf8")
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps(RULES), "utf8")
    return rules


def test_profile_is_bound_to_checked_input(tmp_path, profile):
    data = dict(inputs={}, engine={})
    check_edition(tmp_path, profile, data)
    assert data["inputs"]["reader_checks"] == sha256(profile.read_bytes()).hexdigest()
    assert set(data["engine"]) == {"reader_markup.py", "reader_checks.py"}
    profile.write_text(json.dumps(RULES[:-1]), "utf8")
    with pytest.raises(ValueError, match="changed"):
        check_edition(tmp_path, profile, data)


@pytest.mark.parametrize("old,new", [
    ("<code>map()", "<code>MAP()"),
    ("Keep memory.", '<a href="#">Keep memory.</a>'),
    ("<g>", "<g hidden>"),
    ("</g>", "</g></svg></pre><pre><svg>"),
    ("<text>status.", "<text>3000 status."),
    ("<text>status.", "<text>"),
    ("<td>Queue", '<td aria-hidden="true">Queue'),
    ("<code>B", "<code>C"),
    ('<p><a href="next', '<h3 id="moved">Moved</h3><p><a href="next'),
    ("<small>", "<small hidden>"),
    ("File Descriptor", "<span hidden>File Descriptor</span>"),
    ('id="pic"', 'id="pic" hidden'),
    ("<article>", '<div id="pic"></div><article>'),
])
def test_one_language_regression_blocks_publication(tmp_path, profile, old, new):
    data = dict(inputs={}, engine={})
    (tmp_path / "en/start.html").write_text(PAGE.replace(old, new), "utf8")
    with pytest.raises(ValueError):
        check_edition(tmp_path, profile, data)
    assert data == dict(inputs={}, engine={})


def test_target_must_be_a_visible_section_in_the_same_language(tmp_path, profile):
    (tmp_path / "next.html").write_text('<article><span id="done">Old bookmark</span></article>', "utf8")
    with pytest.raises(ValueError, match="done"):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))


@pytest.mark.parametrize("changes", [
    {"section": "../start.html#start"}, {"kind": "unknown"}, {"ko": ["A"]},
    {"both": [""]}, {"both": "A"}, {"missing": True}, {"links": ["../a.html#b"]},
])
def test_invalid_rules_stop_the_build(tmp_path, profile, changes):
    profile.write_text(json.dumps([{**RULES[0], **changes}]), "utf8")
    with pytest.raises(ValueError):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))


def test_checks_are_taught_before_generation_and_during_review():
    for stage, phrase in [("기획", "한 프레임"), ("기술", "장치 큐"), ("교정", "로그 원문"),
                          ("그림", "실측"), ("독자", "반환 조건"), ("번역", "diagnostic strings"),
                          ("영문 대조", "recovery links")]:
        assert phrase in editorial.guidance(stage)


def test_private_project_names_and_visible_relative_links(tmp_path, profile):
    profile.write_text(json.dumps([
        dict(section="client/session.v2.html#setup", kind="prose", links=["../terms/vocab.html#entry"]),
        dict(section="terms/vocab.html#entry", kind="term", links=["#owner"], both=["Owner"]),
    ]), "utf8")
    for base in (tmp_path, tmp_path / "en"):
        (base / "client").mkdir()
        (base / "terms").mkdir()
        (base / "client/session.v2.html").write_text(
            '<article><h2 id="setup">Open</h2><p><span><a href="../terms/vocab.html#entry">'
            'Meaning</a></span></p></article>', "utf8")
        (base / "terms/vocab.html").write_text(
            '<article><h2 id="owner">Return</h2><ul><li><strong id="entry">Owner</strong>'
            '<small><a href="#owner">Details</a></small></li></ul></article>', "utf8")
    check_edition(tmp_path, profile, dict(inputs={}, engine={}))
    page = tmp_path / "en/client/session.v2.html"
    page.write_text(page.read_text("utf8").replace("<span>", "<span hidden>"), "utf8")
    with pytest.raises(ValueError, match="Lost link in en"):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))


@pytest.mark.parametrize("target", ["../start.html#start", "en/start.html#start", "//host/page.html",
                                     "/start.html", "https://host/page.html", "%2e%2e/start.html"])
def test_links_must_stay_inside_language_tree(tmp_path, profile, target):
    rule = dict(section="start.html#pic", kind="prose", links=[target])
    profile.write_text(json.dumps([rule]), "utf8")
    (tmp_path / "start.html").write_text(PAGE.replace("next.html#done", target), "utf8")
    with pytest.raises(ValueError, match="reader link|language root"):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))


def test_korean_only_is_explicit_and_cannot_mask_missing_translation(tmp_path, profile):
    korean = dict(section="start.html#start", kind="prose", ko=["map()"])
    profile.write_text(json.dumps(dict(languages=["ko"], checks=[korean])), "utf8")
    with pytest.raises(ValueError, match="bilingual site"):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))
    (tmp_path / "en").rename(tmp_path / "draft")
    check_edition(tmp_path, profile, dict(inputs={}, engine={}))
    profile.write_text(json.dumps(RULES), "utf8")
    with pytest.raises(ValueError, match="en/start.html"):
        check_edition(tmp_path, profile, dict(inputs={}, engine={}))
