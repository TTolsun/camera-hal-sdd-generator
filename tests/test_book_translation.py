import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study.__main__ import save
from sdd.design_study.architecture_view import render
from sdd.design_study.book_translation import translate


CFG = NS(agent=object(), visuals=NS(max_nodes=5))
REVIEW = NS(agent=object())
TEXT = """# 처리 흐름

<a id="chapter-01"></a>
## 전달

값을 보냅니다.

```mermaid
flowchart TB
  v1["제어 <br/>입력"]
  v2["API"]
  v1 -->|"uint32#95;t로 보낸다"| v2
```

| 번호 | 조건 |
| --- | --- |
| 1 | A &#124; B와 C &amp; D |

다음 장으로 → [장치](#chapter-02)
"""
EN = {"처리 흐름": "Processing", "전달": "Delivery", "값을 보냅니다.": "Send a value.",
      "제어 입력": "Control input", "uint32_t로 보낸다": 'send "uint32_t"',
      "번호": "Number", "조건": "Condition", "A | B와 C & D": "A | B and C & D",
      "다음 장으로": "Next chapter", "장치": "Device"}


def test_changed_slot_review_checks_full_context_and_can_reject_memory(tmp_path):
    from sdd.design_study.book_translation import _slots
    fields, _ = _slots(TEXT, 5)
    memory = {k: [v, EN[v]] for k, v in fields.items()}
    memory["heading_1"][1] = "Incorrect"
    new = TEXT.replace("값을 보냅니다.", "값을 반환합니다.")
    calls = []

    def caller(profile, directory):
        def ask(system, payload, schema):
            if profile is CFG.agent:
                assert payload["article"] == new
                calls.append(len(payload["fields"]))
                return {k: EN.get(v, "Return a value.") for k, v in payload["fields"].items()}
            assert payload["original"] == new and "Return a value." in payload["translation"]
            calls.append("review")
            return dict(issues=["Fix"] if "Incorrect" in payload["translation"] else [], rationale="확인")
        return ask

    result = translate(new, CFG, REVIEW, tmp_path / "en", caller, save, memory=memory)
    assert calls == [1, "review", len(fields), "review"]
    assert result.startswith("# Processing")


def test_review_repair_keeps_structure_and_independent_call_history(tmp_path):
    out = tmp_path / "translated"
    calls = []

    def caller(profile, directory):
        def ask(system, payload, schema):
            calls.append(directory.relative_to(out).as_posix())
            if profile is CFG.agent:
                fields = payload["fields"]
                assert set(fields) == set(schema["required"])
                result = {k: EN[v] for k, v in fields.items()}
                if directory.parent.name == "1":
                    result["heading_1"] = "Incorrect"
                else:
                    assert payload["previous"]["heading_1"] == "Incorrect"
                    assert payload["issues"] == ["Fix title"]
                return result
            assert profile is REVIEW.agent and payload["original"] == TEXT
            return dict(rationale="확인", issues=["Fix title"] if "Incorrect" in payload["translation"] else [])
        return ask

    article = translate(TEXT, CFG, REVIEW, out, caller, save)
    assert calls == ["1/translation", "1/review", "2/translation", "2/review"]
    assert article.startswith('# Processing\n\n<a id="chapter-01"></a>\n## Delivery')
    assert 'v1["Control input"]' in article and 'v2["API"]' in article
    assert 'v1 -->|"send #34;uint32#95;t#34;"| v2' in article
    assert "| 1 | A &#124; B and C &amp; D |" in article
    assert article.endswith("Next chapter → [Device](#chapter-02)\n")
    assert (out / "article.md").read_bytes() == article.encode()
    assert json.loads((out / "1/review.json").read_text(encoding="utf-8"))["issues"]


def test_generated_architecture(tmp_path):
    original = render(dict(purpose="촬영", components=[
        dict(name="접수", responsibility="입력 받기"), dict(name="출력", responsibility="결과 보내기")],
        relations=[dict(source=1, target=2, contract="전달", condition="성공")],
        gaps=[dict(question="속도", reason="미측정")]), 4)

    def caller(agent, directory):
        if agent is CFG.agent:
            return lambda system, data, schema: {key: f"Text {i}" for i, key in enumerate(data["fields"])}
        return lambda *_: dict(issues=[], rationale="ok")

    article = translate(original, CFG, REVIEW, tmp_path / "en", caller, save)
    assert article.count("|") == original.count("|")
    assert article.count("## ") == 2 and 'v1 -->|"Text' in article and '"| v2' in article


@pytest.mark.parametrize("bad", ["", "하나", "value\n# Title", "A\u2028B", "___", "~~~", "* list",
                                "<img src=x>", "&lt;script&gt;", "[x](http://example.org)", "`code`", "| row |"])
def test_invalid_translation_never_reaches_reader(tmp_path, bad):
    def caller(agent, directory):
        assert agent is CFG.agent
        return lambda *_: {"paragraph_1": bad}

    out = tmp_path / "en"
    with pytest.raises(ValueError):
        translate("설계", CFG, REVIEW, out, caller, save, rounds=1)
    assert not (out / "article.md").exists()
    assert (out / "1/review.json").exists()


@pytest.mark.parametrize("response", [{}, {"paragraph_1": "Test", "extra": "Injected"}])
def test_all_slots_required(tmp_path, response):
    with pytest.raises(ValueError):
        translate("설계", CFG, REVIEW, tmp_path / "en", lambda *_: lambda *_: response, save, rounds=1)


def test_node_budget_checked_before_translation(tmp_path):
    with pytest.raises(ValueError, match="노드 한도"):
        translate(TEXT, NS(visuals=NS(max_nodes=1)), REVIEW, tmp_path / "en",
                  lambda *_: pytest.fail("must not invoke CLI"), save)


def test_transport_failure_propagates(tmp_path):
    def caller(*args):
        raise RuntimeError("CLI failed")

    with pytest.raises(RuntimeError, match="CLI failed"):
        translate(TEXT, CFG, REVIEW, tmp_path / "en", caller, save)


def test_repeated_rejection_is_not_published(tmp_path):
    def caller(agent, directory):
        if agent is CFG.agent:
            return lambda *_: dict(paragraph_1="Design")
        return lambda *_: dict(issues=["Incorrect"], rationale="Incomplete")

    out = tmp_path / "en"
    with pytest.raises(ValueError):
        translate("설계", CFG, REVIEW, out, caller, save)
    assert (out / "3/review.json").exists() and not (out / "article.md").exists()
