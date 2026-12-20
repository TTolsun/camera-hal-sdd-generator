"""libcamera-only Linux adapter for the trusted probe/trigger JSON protocol."""
import configparser
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

OPTIONS = dict(werror="false", test="false", documentation="disabled", cam="disabled",
               qcam="disabled", pycamera="disabled", **{"lc-compliance": "disabled"})
TARGET = "src/libcamera/libcamera.so.0.8.0"
PROFILE = dict(product="libcamera", variant="native", target=TARGET, toolchain="clang-21.1.8-meson-1.10.1-ninja-1.13.2")


def run(root, *args):
    return subprocess.check_output(args, cwd=root, text=True, encoding="utf8")


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def current(build, sha):
    """Ignore only libcamera's always-run version generator and its two downstream steps."""
    lib = build / TARGET
    if not lib.is_file():
        return False
    with lib.open("rb") as stream:
        if stream.read(4) != b"\x7fELF":
            return False
    if not (build / "build.ninja").is_file():
        return False
    root = build.parent
    if (run(root, "git", "rev-parse", "HEAD").strip() != sha
            or run(root, "git", "status", "--porcelain", "--untracked-files=normal").strip()):
        return False
    info = build / "meson-info"
    details = json.loads((info / "meson-info.json").read_text())
    compiler = json.loads((info / "intro-compilers.json").read_text())["host"]
    settings = configparser.ConfigParser()
    settings.read(build / "meson-private/cmd_line.txt")
    if (details["directories"] != dict(source=str(root), build=str(build), info=str(info))
            or details["meson_version"]["full"] != "1.10.1"
            or any(compiler[k]["id"] != "clang" or compiler[k]["version"] != "21.1.8"
                   for k in ("c", "cpp"))
            or dict(settings["options"]) != OPTIONS
            or sha[:8] not in (build / "src/libcamera/version.cpp").read_text()):
        return False
    dry = run(build, "ninja", "-n", TARGET)
    steps = [re.sub(r"^\[\d+/\d+\] ", "", s) for s in dry.splitlines()]
    if steps not in (["ninja: no work to do."], [
            "Generating src/libcamera/version.cpp with a custom command",
            f"Compiling C++ object {TARGET}.p/meson-generated_.._version.cpp.o",
            f"Linking target {TARGET}"]):
        return False
    # A stale link or version object can have the same dry-run output as a clean build.
    version = build / (TARGET + ".p/meson-generated_.._version.cpp.o")
    return ((build / "src/libcamera/version.cpp").stat().st_mtime_ns <= version.stat().st_mtime_ns
            <= lib.stat().st_mtime_ns)


def artifact(build, sha):
    if not current(build, sha):
        return None
    objects = set(re.findall(r'\[label="([^"]+\.o)"\]', run(build, "ninja", "-t", "graph", TARGET)))
    if not objects:
        return None
    edges = {}
    for block in run(build, "ninja", "-t", "deps").strip().split("\n\n"):
        row, *deps = block.splitlines()
        obj = row.split(": #deps ")[0]
        if obj not in objects:
            continue
        if not row.endswith("(VALID)") or (build / obj).stat().st_mtime_ns > (build / TARGET).stat().st_mtime_ns:
            return None
        objects.remove(obj)
        paths = [s.strip()[3:] for s in deps if s.strip().startswith("../")]
        if paths and paths[0].endswith((".cpp", ".c", ".cc")):
            headers = {p for p in paths[1:] if p.endswith((".h", ".hpp"))}
            if headers:
                edges.setdefault(paths[0], set()).update(headers)
    if objects or not edges:
        return None
    graph = {k: sorted(v) for k, v in edges.items()}
    binary = hashlib.sha256((build / TARGET).read_bytes()).hexdigest()
    return dict(build_id=binary, dependencies=graph, sha256=digest(graph))


def find(roots, sha):
    for root in roots:
        try:
            result = artifact(root / "build", sha)
        except (FileNotFoundError, KeyError, json.JSONDecodeError, subprocess.CalledProcessError):
            continue
        if result:
            return result
    return None


def ensure(request, trigger, native, cache):
    inputs = request["inputs"]
    key = digest(inputs)
    sha = inputs["pins"]["source"]
    if (request["request_sha256"] != key or not re.fullmatch("[a-f0-9]{40}", sha)
            or inputs != dict(PROFILE, pins={"source": sha})):
        raise ValueError("Unexpected build profile or commit")
    for tool, expected in [("clang++", "21.1.8"), ("clang", "21.1.8"),
                           ("meson", "1.10.1"), ("ninja", "1.13.2")]:
        if run(None, tool, "-dumpversion" if tool.startswith("clang") else "--version").strip() != expected:
            raise ValueError("Unexpected toolchain: " + tool)
    folder = cache / key

    def probe():
        return find([*sorted(folder.glob("run-*"), reverse=True), native], sha)

    data = probe()
    if not data and trigger:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = probe()
            if not data:
                source = Path(run(None, "wslpath", "-u", request["repo"]).strip())
                if not source.is_absolute() or not source.is_dir():
                    raise ValueError("Local Git repository required")
                root = Path(tempfile.mkdtemp(dir=folder, prefix="run-"))
                run(root, "git", "clone", "--no-hardlinks", "--no-checkout", str(source), ".")
                run(root, "git", "checkout", "--detach", sha)
                subprocess.run(["meson", "setup", "build", *[f"-D{k}={v}" for k, v in OPTIONS.items()]],
                               cwd=root, env=dict(os.environ, CC="clang", CXX="clang++"),
                               stdout=sys.stderr, check=True)
                subprocess.run(["ninja", "-C", "build", "-j2", TARGET], cwd=root,
                               stdout=sys.stderr, check=True)
                data = artifact(root / "build", sha)
                if not data:
                    raise ValueError("Post-build verification failed")
    if data:
        if "indexed" in request:
            indexed = set(request["indexed"])
            filtered = {unit: [h for h in headers if h in indexed]
                        for unit, headers in data["dependencies"].items() if unit in indexed}
            graph = {unit: headers for unit, headers in filtered.items() if headers}
            if not graph:
                raise ValueError("No indexed compiler evidence")
            data.update(dependencies=graph, sha256=digest(graph))
        return dict(status="ready", inputs=inputs, request_sha256=key, **data)
    return dict(status="missing", request_sha256=key)


if __name__ == "__main__":
    mode, directory = sys.argv[1:]
    if mode not in ("probe", "trigger"):
        raise ValueError("Expected probe or trigger")
    print(json.dumps(ensure(json.load(sys.stdin), mode == "trigger", Path(directory).expanduser(),
                            Path.home() / ".cache/sdd-libcamera")))
