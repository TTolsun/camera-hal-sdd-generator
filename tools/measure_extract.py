"""Measure one real libclang extraction. Use a disposable analysis configuration."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

import psutil
from clang.cindex import Index

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sdd import config, extract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    cfg = config.load(args.config)
    if extract.structure_backend(cfg) != "libclang":
        parser.error("set tools.clang_uml to none in the benchmark config")
    start = time.perf_counter()
    with patch.object(Index, "parse", autospec=True, side_effect=Index.parse) as calls:
        result = extract.run(cfg).to_dict()
    elapsed = time.perf_counter() - start
    memory = psutil.Process().memory_info()
    result["meta"].pop("generated_at", None)
    digest = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    if sys.platform == "win32":
        peak = memory.peak_wset
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform != "darwin":
            peak *= 1024
    print(json.dumps(dict(seconds=round(elapsed, 4), peak_bytes=peak,
                          parse_calls=calls.call_count, facts_sha256=digest,
                          units=result["meta"]["translation_units"])))


if __name__ == "__main__":
    main()
