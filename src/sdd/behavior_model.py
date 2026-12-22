"""Compile a bounded execution scenario to prose, a route graph and review obligations."""
from collections import Counter
from graphlib import TopologicalSorter, CycleError
from pathlib import Path
import re

from .mermaid_text import label
from .state_io import read_json, replace_text, save, text_digest


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or value != value.strip():
        raise ValueError("Expected a nonempty single line in behavior model")
    return value


def _fields(record, required, optional=""):
    if not isinstance(record, dict):
        raise ValueError("Expected a behavior record")
    missing = set(required.split()) - record.keys()
    unknown = record.keys() - set((required+" "+optional).split())
    if missing or unknown:
        raise ValueError(f"Behavior fields missing {sorted(missing)}, unknown {sorted(unknown)}")


def _triples(values):
    if not isinstance(values, list) or any(not isinstance(v, list) or len(v) != 3 for v in values):
        raise ValueError("Expected a list of triples")
    for items in values:
        yield tuple(_text(item) for item in items)


def _order(events, edges):
    parents = {key: set() for key in events}
    routes = {}
    for start, end, condition in _triples(edges):
        if start not in events or end not in events or (start, end) in routes:
            raise ValueError("Unknown or duplicate execution edge")
        routes[start, end] = _text(condition)
        parents[end].add(start)
    try:
        order = list(TopologicalSorter(parents).static_order())
    except CycleError as error:
        raise ValueError("Cyclic execution order; use distinct event instances") from error
    ancestors = {}
    for key in order:
        ancestors[key] = parents[key].union(*(ancestors[p] for p in parents[key]))
    return routes, ancestors, order


def _trace(spec, events, ancestors):
    """Validate linear ownership / state changes within this execution only."""
    for resource, trace in spec.get("traces", {}).items():
        _text(resource)
        _fields(trace, "kind initial final steps")
        if trace["kind"] not in ("owner", "state", "lifetime"):
            raise ValueError("Unknown trace kind")
        value = _text(trace["initial"])
        last = None
        if not trace["steps"]:
            raise ValueError("Empty transition trace")
        for key, before, after in _triples(trace["steps"]):
            if key not in events or (last is not None and last not in ancestors[key]):
                raise ValueError(f"Unordered transitions for {resource}")
            if before != value:
                raise ValueError(f"Incorrect prior {trace['kind']} for {resource}")
            value, last = _text(after), key
            events[key]["changes"].append(f"{resource} · {before} → {after}")
        if value != _text(trace["final"]):
            raise ValueError(f"Unresolved final {trace['kind']} for {resource}")


def project(spec, sources, limit):
    from .figure_preflight import topology
    from .behavior_review import validate
    _fields(spec, "id question scope flow exceptions checks events relations edges terminals",
            "language forks joins traces")
    if not isinstance(spec["checks"], list) or not spec["checks"]:
        raise ValueError("Missing independent scenario checks")
    if not isinstance(spec["terminals"], dict) or not isinstance(spec.get("traces", {}), dict):
        raise ValueError("Expected terminal and transition maps")
    if not isinstance(spec["events"], list) or not 2 <= len(spec["events"]) <= limit:
        raise ValueError(f"Invalid behavior node limit ({limit})")
    events = {}
    for event in spec["events"]:
        _fields(event, "id actor instance when outcome exception path quote")
        key = _text(event["id"])
        if key in events:
            raise ValueError(f"Duplicate event {key}")
        for field in ("actor", "instance", "when", "outcome", "exception", "path", "quote"):
            _text(event[field])
        if event["quote"] not in sources.get(event["path"], ""):
            raise ValueError(f"Unverified source for event {key}")
        events[key] = dict(event, changes=[])
    routes, ancestors, order = _order(events, spec["edges"])
    if not spec["relations"]:
        raise ValueError("Declare the expected event relations independently of the graph")
    for a, relation, b in _triples(spec["relations"]):
        if a == b or a not in events or b not in events:
            raise ValueError("Unknown or identical event instances")
        if relation == "before":
            if a not in ancestors[b]:
                raise ValueError(f"Missing precedence {a} → {b}")
        elif relation in ("parallel", "unknown"):
            if a in ancestors[b] or b in ancestors[a]:
                raise ValueError(f"False order between {a} and {b}")
        else:
            raise ValueError("Unknown execution relation")
    _trace(spec, events, ancestors)
    forks = {key for key, count in Counter(a for a, _ in routes).items() if count > 1}
    joins = {key for key, count in Counter(b for _, b in routes).items() if count > 1}
    if spec.get("forks", {}) != dict.fromkeys(forks, "all") or spec.get("joins", {}) != dict.fromkeys(joins, "all"):
        raise ValueError("Specify all fork and join points; separate mutually exclusive scenarios")
    for key in forks:
        children = [b for a, b in routes if a == key]
        if any(a in ancestors[b] for a in children for b in children):
            raise ValueError("Ordered successors cannot form an independent fork")
    markers = {"ko": ("모든 경로 진행 · 선후 미정", "모든 선행 조건 충족 후"),
               "en": ("All paths proceed in unspecified order", "After all incoming events")}
    fork, join = markers[spec.get("language", "ko")]
    ids = {key: f"v{i}" for i, key in enumerate(order, 1)}
    graph = ["flowchart TB"]
    paragraphs = [_text(spec["scope"])]
    captions, rules, checks = {}, [], []
    for key in order:
        e = events[key]
        title = f"{e['actor']} · {e['instance']}"
        detail = " ".join([e["when"], e["outcome"], e["exception"], *e["changes"]])
        if key in joins:
            title = join + " · " + title
        if key in forks:
            detail += " " + fork
        captions[ids[key]] = dict(label=title, detail=detail)
        paragraphs.append(f"**{title}**  \n{detail}")
        graph.append(f'  {ids[key]}["{label(title + " · " + detail)}"]')
        checks.append(f"{title} · {detail}")
        rules.append(dict(check=f"check_{len(checks)}", refs=[ids[key]], actor=title,
                          when=e["when"], outcome=e["outcome"], exception=e["exception"]))
    for (start, end), condition in routes.items():
        graph.append(f'  {ids[start]} -->|"{label(condition)}"| {ids[end]}')
    graph = "\n".join(graph)
    shape = topology(graph)
    if set(shape["terminals"]) != {ids[k] for k in spec["terminals"]}:
        raise ValueError("Wrong execution terminals")
    row = dict(scope=spec["scope"], flow=_text(spec["flow"]), exceptions=_text(spec["exceptions"]),
               terminals={ids[k]: _text(v) for k, v in spec["terminals"].items()},
               checks=checks + [_text(x) for x in spec["checks"]], rules=rules, model=spec)
    validate(row, shape)
    candidate = dict(title=_text(spec["question"]), note=row["exceptions"], summary=row["scope"] + " " + row["flow"],
                     captions=captions)
    block = "\n\n".join([*paragraphs, row["flow"], row["exceptions"], "```mermaid\n"+graph+"\n```"])
    return block, row, candidate


def compile_article(template, model, sources, limit):
    from .figure_preflight import diagrams
    _fields(model, "version sections")
    if type(model["version"]) is not int or model.get("version") != 1 or not isinstance(model.get("sections"), list) or not model["sections"]:
        raise ValueError("Expected behavior model version 1 with sections")
    sections = iter(model["sections"])
    baseline = {}
    def expand(match):
        spec = next(sections, None)
        if not spec or spec["id"] != match[1] or match[1] in seen:
            raise ValueError("Mismatched behavior section")
        seen.add(match[1])
        block, row, _ = project(spec, sources, limit)
        baseline[f"figure_{len(baseline)+1}"] = row
        return block
    seen = set()
    article = re.sub(r"^<!-- behavior:([\w.-]+) -->$", expand, template, flags=re.M)
    if len(baseline) != len(model["sections"]) or len(diagrams(article, limit)) != len(baseline):
        raise ValueError("Every diagram needs a matching behavior section")
    return article, baseline


def check_revision(previous, current):
    """Require a new independent baseline for changes in execution obligations."""
    def obligations(model):
        if not model:
            return None
        return [(row["id"], row["checks"], row["relations"], row.get("traces", {}),
                 [(e["id"], e["instance"]) for e in row["events"]]) for row in model["sections"]]
    if obligations(previous) != obligations(current):
        raise ValueError("Changed execution obligations require a fresh baseline without review reuse")


def bind(article, manifest, sources, limit):
    try:
        expected, baseline = compile_article(manifest["behavior_template"], manifest["behavior_model"], sources, limit)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Malformed behavior model: {error}") from error
    if expected != article:
        raise ValueError("Article differs from behavior projection")
    return baseline


def run(args):
    from .config import load
    from .design_study.analysis import corpus
    if not args.config:
        raise ValueError("Explicit --config required")
    manifest = read_json(args.evidence)
    ranges = manifest["ranges"]
    sources = corpus(args.repo, manifest["source_commit"], list(ranges), "source", windows=ranges)
    if manifest["evidence_sha"] != {k: text_digest(v) for k, v in sources.items()}:
        raise ValueError("Source fingerprint mismatch")
    template = args.template.read_text("utf8")
    model = read_json(args.model)
    limit = load(Path(args.config).resolve()).visuals.max_nodes
    try:
        article, _ = compile_article(template, model, sources, limit)
    except (TypeError, KeyError, AttributeError) as error:
        raise ValueError(f"Malformed behavior model: {error}") from error
    if args.out.exists():
        raise ValueError("Use a new behavior output directory")
    args.out.mkdir(parents=True)
    replace_text(args.out/"article.md", article)
    save(args.out/"input.json", dict(manifest, article_sha=text_digest(article),
                                    behavior_template=template, behavior_model=model))
    return 0
