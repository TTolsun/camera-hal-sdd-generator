"""Select notation only from attested execution semantics, never from names."""
from collections import Counter


# Stable row formats are also used by hand-authored and pre-UML views.
NOTATION = {"sequence": "sequence", "state": "state-machine", "branch": "dependency",
            "timeline": "activity", "swimlane": "activity"}
ATLAS = {"components": ("component",), "hierarchy": ("class",),
         "runtime": ("deployment", "timing")}


def layout(spec):
    """Prefer proven topology to messages, then state, then serial activity."""
    events = spec["events"]
    actors = {e["actor"] for e in events}
    links = [(a, b) for a,b,_ in spec["edges"]]
    parents, children = Counter(b for a,b in links), Counter(a for a,b in links)
    roots = [e["id"] for e in events if not parents[e["id"]]]
    nonlinear = (len(roots) != 1 or len(links) != len(events)-1
                 or any(n > 1 for n in children.values())
                 or any(n > 1 for n in parents.values())
                 or any(r != "before" for _, r, _ in spec.get("relations", ())))
    if nonlinear or spec.get("forks") or spec.get("joins"):
        if (len(roots) == 1 and len(actors) == 2 and len(spec.get("forks", {})) == 1
                and len(spec.get("joins", {})) <= 1
                and ("uml" in spec or not spec.get("joins"))):
            fork, = spec["forks"]
            roles = {e["id"]:e["actor"] for e in events}
            joins = set(spec.get("joins", {}))
            if (children[fork] == 2 and {roles[b] for a,b in links if a == fork} == actors
                    and all(parents[j] == 2 and {roles[a] for a,b in links if b == j} == actors for j in joins)
                    and all(roles[a] == roles[b] for a,b in links if a != fork and b not in joins)):
                return "swimlane"
        return "branch"
    kinds = {t["kind"] for t in spec.get("traces", {}).values()}
    if "uml" not in spec:
        # Legacy lanes express local actions too. They do not assert UML messages.
        if kinds & {"owner", "lifetime"}:
            return "timeline"
        if "state" in kinds:
            return "state"
        return "sequence" if len(actors) == 2 else "timeline"
    meta = spec["uml"]
    if all(m["message"] != "none" for m in meta.values()) and len(
            actors | {m["peer"] for m in meta.values()}) == 2:
        return "sequence"
    phases = [m["phase"] for m in meta.values()]
    if (all(phases) and len(set(phases)) == len(events)
            and "state" in kinds):
        return "state"
    return "timeline"


def plan(spec, ids):
    meta = spec["uml"]
    if not isinstance(meta, dict) or set(meta) != set(ids):
        raise ValueError("Missing UML event evidence")
    roles = {e["id"]:e["actor"] for e in spec["events"]}
    for key, m in meta.items():
        if (not isinstance(m, dict) or set(m) != {"phase", "peer", "message"}
                or any(not isinstance(s,str) or s != s.strip() or not s.isprintable() for s in m.values())
                or m["message"] not in ("none","call","reply","signal")
                or bool(m["peer"]) != (m["message"] != "none")):
            raise ValueError("Invalid UML event metadata")
    kind = layout(spec)
    notation = NOTATION[kind]
    if kind == "state":
        return dict(type=notation, phases={ids[k]:meta[k]["phase"] for k in ids})
    if kind == "sequence":
        messages = {ids[k]:dict(sender=roles[k], target=meta[k]["peer"], sort=meta[k]["message"]) for k in ids}
        participants = list(dict.fromkeys(v for m in messages.values() for v in (m["sender"],m["target"])))
        check_messages(messages.values(), participants)
        return dict(type=notation, participants=participants, messages=messages)
    if kind == "branch":
        return dict(type=notation, reason="Nonlinear partial order without a two-lane partition")
    return dict(type=notation, partitions=kind == "swimlane")


def transitions(rows, phases, *, initial="실행 전"):
    """Map each event to its own post-state and the incoming guard."""
    before = initial
    for i, row in enumerate(rows):
        guard = ""
        if i:
            routes = rows[i-1]["routes"]
            if len(routes) != 1 or routes[0]["target"] != row["refs"]:
                raise ValueError("Nonlinear state transition")
            guard = routes[0]["condition"]
        after = phases[row["refs"]]
        yield dict(before=before, event=row["refs"], trigger=row["actor"]+" · "+row["label"],
                   guard=guard, effect=row["detail"], after=after)
        before = after


def check_messages(messages, participants):
    stack = []
    for msg in messages:
        a,b = msg["sender"],msg["target"]
        if a not in participants or b not in participants or a == b:
            raise ValueError("Unsupported UML message endpoint")
        if msg["sort"] == "call":
            stack.append((b,a))
        elif msg["sort"] == "reply":
            if not stack or stack.pop() != (a,b):
                raise ValueError("Unmatched UML reply")
        elif msg["sort"] != "signal":
            raise ValueError("Unknown UML message sort")
