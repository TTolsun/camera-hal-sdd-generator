from copy import deepcopy

import pytest

from sdd.chapter_illustrations import compile_illustration


def example():
    rows = [["X", "submit", "First"], ["Y", "submit", "Second"],
            ["Y", "ready", "Deferred"], ["X", "ready", "Head"],
            ["X", "notify", "Release X"], ["Y", "notify", "Release Y"]]
    part = dict(kind="order", title="Queue", note="One stream", rows=rows)
    return {"ko": part, "en": deepcopy(part)}


def test_out_of_order_work_with_ordered_notifications():
    for fig in compile_illustration(example()).values():
        assert fig["view"]["lanes"] == ["X", "Y"]
        assert fig["svg"].count("data-refs=") == 6
        assert fig["svg"].index("Deferred") < fig["svg"].index("Head")
        assert fig["svg"].index("Release X") < fig["svg"].index("Release Y")


@pytest.mark.parametrize("indices", [
    [0, 1, 2, 3, 5, 4], [0, 1, 2, 4, 3, 5], [0, 1, 2, 3, 4],
    [0, 1, 1, 2, 3, 4, 5], [0, 1, 2, 2, 3, 4, 5], [0, 2, 1, 3, 4, 5],
])
def test_invalid_order(indices):
    data = example()
    for part in data.values():
        part["rows"] = [part["rows"][i] for i in indices]
    with pytest.raises(ValueError, match="FIFO"):
        compile_illustration(data)


def test_translation_cannot_reorder_work():
    data = example()
    rows = data["en"]["rows"]
    rows[2], rows[3] = rows[3], rows[2]
    with pytest.raises(ValueError, match="FIFO"):
        compile_illustration(data)
