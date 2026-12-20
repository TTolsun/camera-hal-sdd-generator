import json

import pytest

from sdd.design_study.checkpoint import inventory
from sdd.design_study.reuse import digest


def checkpoint(root):
    (root / "a.json").write_text('{"source_commit":"abc"}')
    d = root / "a"
    d.mkdir()
    (d / "article.md").write_bytes(b"article")
    for key, data in dict(draft=dict(sections=[]), knowledge={}, evaluation=dict(passed=True)).items():
        (d / (key + ".json")).write_text(json.dumps(data))
    return dict(source="abc", base="v1", verified=dict(a=dict(folder="a", sha256=digest(b"article"))),
                cross_checks=dict(a=dict(passed=False)))


def test_inventory(tmp_path):
    state = checkpoint(tmp_path)
    assert inventory(tmp_path, state)["pending"] == ["a"]
    (tmp_path / "a/article.md").write_bytes(b"other")
    with pytest.raises(ValueError, match="changed manuscript"):
        inventory(tmp_path, state)
