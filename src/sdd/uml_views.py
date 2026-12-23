"""Select notation only from attested execution semantics, never from names."""
from collections import Counter


def layout(spec):
    events = spec["events"]
    actors = {e["actor"] for e in events}
    links = [(a, b) for a,b,_ in spec["edges"]]
    parents, children = Counter(b for a,b in links), Counter(a for a,b in links)
    roots = [e["id"] for e in events if not parents[e["id"]]]
    if len(roots) != 1 or spec.get("forks") or spec.get("joins"):
        if (len(roots) == 1 and len(actors) == 2 and len(spec.get("forks", {})) == 1
                and len(spec.get("joins", {})) <= 1):
            fork, = spec["forks"]
            roles = {e["id"]:e["actor"] for e in events}
            joins = set(spec.get("joins", {}))
            if (children[fork] == 2 and {roles[b] for a,b in links if a == fork} == actors
                    and all(parents[j] == 2 and {roles[a] for a,b in links if b == j} == actors for j in joins)
                    and all(roles[a] == roles[b] for a,b in links if a != fork and b not in joins)):
                return "swimlane"
        return "branch"
    meta = spec["uml"]
    if all(m["message"] != "none" for m in meta.values()) and len(
            actors | {m["peer"] for m in meta.values()}) == 2:
        return "sequence"
    phases = [m["phase"] for m in meta.values()]
    if (all(phases) and len(set(phases)) == len(events)
            and any(t["kind"] == "state" for t in spec.get("traces", {}).values())):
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
    if kind == "state":
        return dict(type="state-machine", phases={ids[k]:meta[k]["phase"] for k in ids})
    if kind == "sequence":
        messages = {ids[k]:dict(sender=roles[k], target=meta[k]["peer"], sort=meta[k]["message"]) for k in ids}
        participants = list(dict.fromkeys(v for m in messages.values() for v in (m["sender"],m["target"])))
        check_messages(messages.values(), participants)
        return dict(type="sequence", participants=participants, messages=messages)
    if kind == "branch":
        return dict(type="dependency", reason="Nonlinear partial order without a two-lane partition")
    return dict(type="activity", partitions=kind == "swimlane")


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
