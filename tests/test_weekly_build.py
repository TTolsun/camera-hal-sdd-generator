import json
import sys

import pytest

from sdd import weekly_build as adapter
from sdd.state_io import json_digest


def test_build_probe_and_trigger(tmp_path):
    script = tmp_path / "ci.py"
    script.write_text("""
import json,sys,hashlib
req=json.load(sys.stdin)
with open("calls","a") as f: f.write(sys.argv[1]+" ")
mode=sys.argv[1]
edges={"x/a.cpp":["x/a.h"]}
reply=dict(status=mode,request_sha256=req["request_sha256"])
if mode in ("ready","stale","bad"):
    reply.update(status="ready",inputs=req["inputs"],build_id="41",dependencies=edges,
                 sha256=hashlib.sha256(json.dumps(edges,sort_keys=True).encode()).hexdigest())
    if mode=="stale":reply["inputs"]["variant"]="other"
    if mode=="bad":reply["sha256"]="bad"
print(json.dumps(reply))
""")
    spec = dict(product="device", variant="v", target="t", toolchain="1")

    def run(mode, trigger=None):
        spec["probe"] = [sys.executable, str(script), mode]
        spec.pop("trigger", None)
        if trigger:
            spec["trigger"] = [sys.executable, str(script), trigger]
        adapter.validate(dict(build=spec, incremental=True))
        return adapter.resolve(tmp_path, spec, {"x": "abcd"}, {"x": ["a.h"]})

    assert run("skip", "ready") is None
    ready = run("ready", "ready")
    assert ready["sha256"] == json_digest(ready["dependencies"])
    assert run("missing", "ready") == run("stale", "ready") == ready
    assert (tmp_path / "calls").read_text() == "skip ready missing ready stale ready "
    for mode, trigger in [("error", "ready"), ("missing", None), ("stale", "stale"), ("bad", "ready")]:
        with pytest.raises(ValueError):
            run(mode, trigger)
    with pytest.raises(ValueError):
        adapter.validate(dict(build=dict(spec, probe="run me"), incremental=True))
