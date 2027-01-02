"""A live fragment or a search match must not substitute for an explanation."""
from pathlib import Path

import pytest

from sdd import glossary
from sdd.config import load
from sdd.editorial import READER_GOALS
from sdd.reading_paths import reading_samples
from sdd.spelling import Spelling


@pytest.fixture
def book(tmp_path):
    (tmp_path / "en").mkdir()
    for base in (tmp_path, tmp_path / "en"):
        (base / "start.html").write_text(
            '<article><h2 id="submit">Start</h2><p>Submit a request.</p>'
            '<p><a href="end.html#return">Result</a></p></article>', encoding="utf8")
        (base / "end.html").write_text(
            '<article><h2 id="return">End</h2><p>Call <span class="code-unit">'
            '<code>receive</code></span> before reuse.</p></article>', encoding="utf8")
    return {goal: dict(question=dict(ko="반환은 언제인가요?", en="When does it return?"), steps=[
        dict(section="start.html#submit", ko=["Submit"], en=["Submit"]),
        dict(section="end.html#return", ko=["Call receive"], en=["Call receive"]),
    ]) for goal in READER_GOALS}


def test_two_language_samples_include_prose_but_no_answer_keys(tmp_path, book):
    samples = reading_samples(tmp_path, book)
    assert set(samples) == {"ko", "en"}
    assert set(samples["ko"]) == set(READER_GOALS)
    task = samples["en"]["frame"]
    assert set(task) == {"question", "passages"}
    assert task["passages"]["end.html#return"] == ["Call receive before reuse."]


@pytest.mark.parametrize("body", [
    '<p>Only the link remains.</p>',
    '<p><a href="#return">Call receive</a></p>',
    '<p><span hidden>Call receive</span></p>',
    '<p style="color:red; display: none !important">Call receive</p>',
    '<h2 id="other">More</h2><p>Call receive</p>',
    '<pre><svg><text>Call receive</text></svg></pre>',
])
def test_old_url_without_the_answer_fails_in_either_language(tmp_path, book, body):
    (tmp_path / "en/end.html").write_text(
        '<article><h2 id="return">Call receive</h2>' + body + '</article>', encoding="utf8")
    with pytest.raises(ValueError, match="Recheck answer in en"):
        reading_samples(tmp_path, book)


def test_lost_navigation_and_coverage(tmp_path, book):
    p = tmp_path / "start.html"
    p.write_text(p.read_text("utf8").replace("#return", "#gone"), encoding="utf8")
    with pytest.raises(ValueError, match="Lost link"):
        reading_samples(tmp_path, book)
    del book["design"]
    with pytest.raises(ValueError, match="reader goals"):
        reading_samples(tmp_path, book)


def test_hidden_article_cannot_prove_navigation(tmp_path, book):
    path = tmp_path / "start.html"
    path.write_text('<main aria-hidden="true">' + path.read_text("utf8") + '</main>', encoding="utf8")
    with pytest.raises(ValueError, match="Hidden article"):
        reading_samples(tmp_path, book)


def test_first_korean_definition_survives_technical_spelling():
    config = load(Path(__file__).parents[1] / "examples/libcamera/sdd.yaml")
    terms = glossary.load(config)
    spell = Spelling(terms.terms, terms.exceptions, terms.forms)
    for text in ("요청 객체인 Request는", "촬영 요청을 Request라고 합니다.", "버퍼를 Buffer라고 부릅니다."):
        assert spell.text(text) == text
    assert spell.text("버퍼를 준비합니다.") == "Buffer를 준비합니다."
    assert "객체" in next(t.definition for t in terms.terms if t.term == "Stream")
