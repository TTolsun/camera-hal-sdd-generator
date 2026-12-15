import json
from types import SimpleNamespace as NS

import pytest

from sdd.design_study.__main__ import save
from sdd.design_study.origin_story import compose, load_story, _hash


ARTICLE = "# 처리\n\n## 요청\n\n요청이 남습니다.\n\n## 결론\n\n큐를 봅니다.\n"
SCOPE = dict(chapter=1, goal="순서", question="왜 기다리나?")
HISTORY = "history/" + "b" * 40
SOURCES = {"queue.cpp": "if (busy) return;"}
RECORDS = {HISTORY: "Sharing led to races. Wait until released.", "design/a.md": "Unused."}


def claim(file, quote):
    return [dict(claim="근거", evidence=[dict(file=file, quote=quote)])]


EVIDENCE = dict(problem=claim(HISTORY, "Sharing led to races"), options=[],
                choice=claim(HISTORY, "Wait until released"), current=claim("queue.cpp", "if (busy) return;"),
                limits=claim("design/a.md", "Unused"))
DRAFT = dict(after="요청", corrections=[], heading="경합을 막는 조건", paragraphs=["공유했습니다.", "반환을 기다립니다."],
             visual_reason="두 경우의 차이", nodes=["사용 중", "대기"],
             edges=[dict(start=1, end=2, label="보류")], citations=[1, 2, 3])


@pytest.fixture
def setup(tmp_path_factory):
    root = tmp_path_factory.mktemp("s")
    cfg = NS(agent=NS(max_input_chars=96000), visuals=NS(max_nodes=2), style_dir=root)
    review = NS(agent=NS(max_input_chars=96000))
    (root / "README.md").write_text("1. 자연스럽게", encoding="utf-8")
    save(root / "records.json", RECORDS)
    calls = []

    def run(article=ARTICLE, evidence=EVIDENCE, draft=DRAFT, reject=0, scope=SCOPE):
        save(root / "analysis.json", dict(input=_hash([SOURCES, RECORDS, SCOPE]), decision=evidence))

        def caller(agent, folder):
            folder.mkdir()

            def ask(system, payload, schema):
                nonlocal reject
                calls.append(payload)
                result = draft
                if folder.name == "review":
                    assert agent is review.agent
                    reject -= 1
                    result = dict(issues=["조건을 확인하세요."] if reject >= 0 else [], rationale="대조")
                else:
                    assert agent is cfg.agent and "자연스럽게" in system
                save(folder / "001_study.response.md", result)
                (folder / "001_study.md").write_text(system + "\n<!-- user -->\n" +
                    json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                return result
            return ask
        return compose(cfg, review, root, scope, article, SOURCES, RECORDS, evidence, caller, save)
    return root, calls, run, cfg


def test_retry_then_verified_reuse(setup):
    root, calls, run, _ = setup
    revised, records = run(reject=1)
    assert records == [HISTORY]
    assert revised.index("## 요청") < revised.index("## 경합") < revised.index("mermaid") < revised.index("## 결론")
    assert calls[2]["feedback"] == ["조건을 확인하세요."]
    assert calls[2]["previous"] == DRAFT
    assert calls[-1]["revised"] == revised and calls[-1]["original"] == ARTICLE
    assert calls[-1]["excerpts"][HISTORY] == RECORDS[HISTORY]
    assert run() == load_story(root, ARTICLE, 2) == (revised, records)
    assert len(calls) == 4
    run(scope=dict(SCOPE, revision="중복을 줄이세요."))
    assert len(calls) == 6 and calls[-1]["scope"]["revision"] == "중복을 줄이세요."


def test_insert_after_corrected_heading(setup):
    _, _, run, _ = setup
    article = ARTICLE.replace("## 요청", "## 요청が")
    revised, _ = run(article, draft=dict(DRAFT, after="요청が", corrections=["이"]))
    assert revised.index("## 요청이") < revised.index("## 경합") < revised.index("## 결론")


def test_reviewed_omission_and_kana_repair(setup):
    _, calls, run, _ = setup
    article = '# 제목\n\n## 그림\n\n요청が 남습니다.\n\n잠금을 보유しない 규칙\n'
    revised, records = run(article, {k: [] for k in EVIDENCE},
                           dict(corrections=["이", "하지 않는"], omission="근거 부족"))
    assert revised == article.replace("が", "이").replace("しない", "하지 않는")
    assert not records and calls[0]["kana"] == ["が", "しない"]
    assert calls[-1]["draft"]["omission"] == "근거 부족"


@pytest.mark.parametrize("name", ["review.json", "review/001_study.response.md", "review/001_study.md",
                                  "generation/001_study.response.md", "draft.json", "sources.json"])
def test_tampering_blocks_reuse(setup, name):
    root, _, run, _ = setup
    run()
    target = root / "story-1" / name
    if name == "review/001_study.md":
        target.write_text("system\n<!-- user -->\n{}", encoding="utf-8")
    else:
        save(target, {})
    with pytest.raises(ValueError):
        run()


def test_rejection_and_budget_do_not_publish(setup):
    root, calls, run, cfg = setup
    cfg.agent.max_input_chars = 5
    with pytest.raises(ValueError, match="한도"):
        run()
    assert not calls
    cfg.agent.max_input_chars = 96000
    with pytest.raises(ValueError, match="통과"):
        run(reject=6)
    assert len(calls) == 12 and not (root / "story.json").exists()


@pytest.mark.parametrize("bad", [dict(citations=[1, 2, 4]), dict(nodes=["A", "B", "C"]), dict(after="없는 절")])
def test_bad_story_does_not_reach_judge(setup, bad):
    root, calls, run, _ = setup
    with pytest.raises(ValueError):
        run(draft=dict(DRAFT, **bad))
    assert all("revised" not in call for call in calls)
    assert not (root / "story.json").exists()
