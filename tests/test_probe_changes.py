"""Exercise actual commits, flags, and callbacks without populating release facts."""
from dataclasses import replace
import json
import subprocess
from types import SimpleNamespace

import pytest

from sdd import probe


def test_probe_across_product_changes(tmp_cfg, tmp_path, capsys):
    root = tmp_path / "example"
    root.mkdir()
    db = tmp_path / "units.json"
    cfg = replace(tmp_cfg, source_root=root, compile_commands=db)
    header = root / "common.h"
    unit = root / "camera.cpp"
    options = root / "Android.bp"
    header.write_text("void done(); void retry();")
    unit.write_text('#include "common.h"\nvoid flush() { done(); }')
    (root / "worker.cpp").write_text('#include "common.h"\nvoid worker() {}')
    options.write_text("// normal")

    def git(*args):
        subprocess.run(["git", "-C", str(root), "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", *args], check=True,
                       capture_output=True)

    def commit():
        git("add", ".")
        git("commit", "-qm", "fixture")

    def database(flag):
        entries = [dict(directory=str(root), file=str(root / path),
                        arguments=["clang++", flag, str(root / path)])
                   for path in ["camera.cpp", "worker.cpp"]]
        db.write_text(json.dumps(entries), encoding="utf8")
        return entries

    def check(base, units, target):
        args = SimpleNamespace(since=base, unit=None, find="flush")
        assert probe.run(cfg, args) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["units"] == units
        if units:
            assert result["definitions"] == probe.preview(cfg, entries, "flush")
            assert result["definitions"][0]["calls"][0]["callee_name"] == target
        else:
            assert not result["definitions"]

    git("init", "-q")
    commit()
    entries = database("-DALT=0")
    check("HEAD", 0, None)
    unit.write_text('#include "common.h"\nvoid flush() { retry(); }')
    with pytest.raises(ValueError):
        check("HEAD", 1, "retry")
    commit()
    check("HEAD~1", 1, "retry")
    header.write_text("void done(); void retry(); void slow();")
    commit()
    check("HEAD~1", 2, "retry")
    unit.write_text('#include "common.h"\n#if ALT\n#define CB slow\n#else\n#define CB done\n#endif\n'
                    'void flush() { CB(); }')
    commit()
    check("HEAD~1", 1, "done")
    options.write_text("// product B")
    entries = database("-DALT=1")
    commit()
    check("HEAD~1", 2, "slow")
    assert not cfg.facts_path.exists()
