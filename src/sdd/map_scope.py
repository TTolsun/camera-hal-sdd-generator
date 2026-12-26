"""Compare private review decisions to independently frozen design inputs."""
from hashlib import sha256
from pathlib import Path


def verify_scope(root, inventory, decisions, model, chapters):
    """Require full input coverage and exact reviewed bilingual relationships."""
    root = Path(root).resolve()
    files = inventory["files"]
    actual = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Linked review input: {path}")
        if path.is_file():
            actual[path.relative_to(root).as_posix()] = sha256(path.read_bytes()).hexdigest()
    if not files or actual != files:
        changed = sorted(k for k in actual.keys() | files.keys() if actual.get(k) != files.get(k))
        raise ValueError(f"Changed design inputs: {changed}")

    required = inventory["items"]
    if not required or required.keys() != decisions.keys():
        raise ValueError("Review decisions must match the independent inventory")
    if {spec["file"] for spec in required.values()} != files.keys():
        raise ValueError("Every design input needs a disposition")
    if list(model["diagrams"]) != inventory["views"]:
        raise ValueError("Missing, reordered or unexpected map anchors")
    order = inventory.get("order", {})
    if set(order) != set(inventory["views"]) or any(
            order[k] != view["edges"] for k, view in model["diagrams"].items()):
        raise ValueError("Missing or reordered map relationships")
    covered = set()
    for key, spec in required.items():
        decision = decisions[key]
        if spec["file"] not in files or decision.get("status") != "reviewed":
            raise ValueError(f"Unreviewed input: {key}")
        reason = decision.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"Missing review reason: {key}")
        mode = decision.get("mode")
        if (not isinstance(spec["allowed"], list) or mode not in spec["allowed"]
                or mode not in {"exclude", "chapter", "view"}):
            raise ValueError(f"Invalid disposition: {key}")
        if mode == "exclude":
            continue
        if decision.get("chapter") not in chapters:
            raise ValueError(f"Unassigned topic: {key}")
        if mode == "chapter":
            continue
        view = spec["view"]
        if view not in model["diagrams"] or not spec["relations"]:
            raise ValueError(f"Missing view for {key}")
        for name, expected in spec["relations"].items():
            edge = model["edges"].get(name)
            if (name not in model["diagrams"][view]["edges"] or not edge
                    or not {"source", "target", "kind", "label", "proof"} <= expected.keys()
                    or any(edge.get(k) != value for k, value in expected.items())):
                raise ValueError(f"Review relationship: {key}/{view}/{name}")
            covered.add((view, name))
    projected = {(v, e) for v, spec in model["diagrams"].items() for e in spec["edges"]}
    if projected != covered:
        raise ValueError(f"Unreviewed relationships: {sorted(projected - covered)}")


def verify_requirements(model, requirements, source=None):
    """Check reviewed projections independently of the authoring inventory."""
    from .editorial_titles import fingerprint

    views = requirements["views"]
    if not views or list(views) != list(model["diagrams"]):
        raise ValueError("Changed required map views or order")
    if not requirements["baseline"] or model.get("baseline") != requirements["baseline"]:
        raise ValueError("Changed map baseline")
    files = requirements["files"]
    for key, expected in views.items():
        if expected["source"].partition("#")[0] not in files:
            raise ValueError(f"Unbound design input: {key}")
        diagram = model["diagrams"][key]
        edges = [model["edges"][e] for e in diagram["edges"]]
        routes = [e["source"] + ">" + e["target"] for e in edges]
        if not routes or routes != expected["relations"]:
            raise ValueError(f"Changed required map relations: {key}")
        if fingerprint([diagram, edges]) != expected["digest"]:
            raise ValueError(f"Review changed view: {key}")
    if fingerprint([model[k] for k in ("nodes", "legend", "sources", "topics", "table")]) != requirements["shared"]:
        raise ValueError("Review changed map components or evidence")
    if source is not None:
        root = Path(source).resolve()
        for key, digest in files.items():
            path = (root / key).resolve()
            if (not path.is_relative_to(root) or not path.is_file()
                    or sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != digest):
                raise ValueError(f"Review changed design input: {key}")
