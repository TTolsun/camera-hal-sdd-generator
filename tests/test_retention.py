import pytest

from sdd.design_study.retention import articles, memory


def test_prior_prose(tmp_path):
    with pytest.raises(ValueError):
        articles(tmp_path)
    (tmp_path / "a.md").write_text("# 1\n```abc```\n## 분석 기준 커밋\n123", encoding="utf8")
    def ask(system, payload, schema):
        assert payload == {"a.md": "# 1"}
        return {"a.md": dict(question="Q", checks=["A?"])}
    assert memory(tmp_path, tmp_path, ask, lambda *a: None, 512)["a.md"]["checks"] == ["A?"]
    with pytest.raises(ValueError):
        memory(tmp_path, tmp_path, ask, lambda *a: None, 50)
