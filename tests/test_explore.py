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

def test_lookup(tmp_path):
    (tmp_path / "a.cpp").write_text("// flush\nflush(); flush();\nflushExtra();")
    (tmp_path / "b.cpp").write_bytes(b"\xff")
    result = explore.locate(tmp_path, ["a.cpp", "b.cpp"], ["flush", "none"], 1)
    assert result["matching_lines"] == {"flush": 2, "none": 0}
    assert result["non_utf8"] == ["b.cpp"] and result["omitted"] == 1
    assert result["hits"] == [dict(name="flush", file="a.cpp", line=1)]
    with pytest.raises(ValueError):
        explore.locate(tmp_path, [], ["a.*"], 1)


def test_interface_and_vendor_build_without_project_profile(tmp_path):
    for name in ("IDevice.aidl", "driver.ipp", "board.gni", "BUILD.bazel", "compile_commands.json"):
        (tmp_path / name).touch()
    files, hints, _ = explore.inventory(tmp_path)
    assert files == ["IDevice.aidl", "driver.ipp"]
    assert hints == ["BUILD.bazel", "board.gni", "compile_commands.json"]
