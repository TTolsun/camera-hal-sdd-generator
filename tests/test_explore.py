import json
import subprocess
import sys

import pytest
from sdd import explore


def test_standalone(tmp_path):
    (tmp_path / "Android.bp").write_text("invalid")
    (tmp_path / "Camera.cpp").touch()
    (tmp_path / "build").mkdir()
    (tmp_path / "build/generated.cpp").touch()
    data = json.loads(subprocess.check_output(
        [sys.executable, "-S", explore.__file__, str(tmp_path)]))
    assert data["files"] == 1 and data["build_hints"] == ["Android.bp"]
    assert data["excluded"] == ["build"] and data["model_calls"] == 0


def test_empty(tmp_path):
    with pytest.raises(ValueError):
        explore.inventory(tmp_path)
