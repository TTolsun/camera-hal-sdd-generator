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


def guide_paragraphs(spec, sources):
    """Bind each reading stop to one literal source declaration, not a guessed line."""
    guide = spec["guide"]
    _fields(guide, "start story tour next", "clarification")
    if (not re.fullmatch(r"[\w.-]+", spec["id"]) or not isinstance(guide["story"], list)
            or not isinstance(guide["tour"], list) or len(guide["tour"]) < 2):
        raise ValueError("Expected an entry and a continuation")
    seen, covered = set(), set()
    paragraphs = [_text(guide["start"]), _text(spec["scope"])]
    for part in guide["story"]:
        _fields(part, "events text")
        if not isinstance(part["events"], list) or not part["events"]:
            raise ValueError("Missing story links")
        covered.update(part["events"])
        paragraphs.append(_text(part["text"]))
    if covered != {event["id"] for event in spec["events"]}:
        raise ValueError("Story does not cover the execution")
    if "clarification" in guide:
        note = guide["clarification"]
        _fields(note, "text event path quote")
        if not any((e["id"], e["path"], e["quote"]) == (note["event"], note["path"], note["quote"])
                   for e in spec["events"]):
            raise ValueError("Unverified reader clarification")
        paragraphs.append(_text(note["text"]))
    links, stops = [], []
    for i, stop in enumerate(guide["tour"], 1):
        _fields(stop, "path symbol declaration focus")
        path, symbol, line, focus = (_text(stop[k]) for k in ("path", "symbol", "declaration", "focus"))
        if (not re.fullmatch(r"[\w~]+", symbol) or "`" in path or "`" in line or
                not re.search(r"(?<!\w)" + re.escape(symbol) + r"\s*\(", line) or
                re.match(r"(?:return\b|//|/\*|#)", line) or
                re.fullmatch(re.escape(symbol) + r"\s*\([^;]*\)\s*;", line) or
                [s.strip() for s in sources.get(path, "").splitlines()].count(line) != 1 or
                (path, line) in seen):
            raise ValueError(f"Missing, ambiguous or repeated code entry: {path} {symbol}")
        seen.add((path, line))
        anchor = f"code-{spec['id']}-{i}"
        links.append(f"[`{symbol}()`](#{anchor})")
        stops.append(f"**`{path}`** · `{line}`  \n{focus}\n{{: #{anchor}}}")
    paragraphs.extend(["**코드 따라가기**  " + " → ".join(links), *stops, _text(guide["next"])])
    return paragraphs


def project(spec, sources, limit):
    from .figure_preflight import topology
    from .behavior_review import validate
    _fields(spec, "id question scope flow exceptions checks events relations edges terminals",
            "language forks joins traces guide visual visual_checks dependencies uml example_title")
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
    if "dependencies" in spec:
        deps = spec["dependencies"]
        if (not isinstance(deps, list) or not deps or len(deps) != len(set(deps))
                or not set(deps) <= sources.keys() or not spec.get("traces")
                or not spec.get("visual_checks")
                or any(e["path"] not in deps for e in events.values())
                or any(t["path"] not in deps for t in spec.get("guide", {}).get("tour", []))):
            raise ValueError("Incomplete local dependencies or mandatory facts")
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
    notation = None
    if "uml" in spec:
        from .uml_views import plan
        notation = plan(spec, ids)
    graph = ["flowchart TB"]
    paragraphs = [_text(spec["scope"])]
    captions, rules, checks = {}, [], []
    for key in order:
        e = events[key]
        title = f"{e['actor']} · {e['instance']}"
        detail = " ".join([e["when"], e["outcome"], e["exception"], *e["changes"]])
        note = spec.get("guide", {}).get("clarification")
        if note and note["event"] == key:
            detail += " " + _text(note["text"])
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
    if "visual" in spec:
        from .compact_views import select, validate as validate_visual
        visual = spec["visual"]
        validate_visual(spec, visual)
        if "dependencies" in spec:
            from .compact_views import evidence_notes
            if evidence_notes(spec, visual["facts"], sources) != visual["notes"]:
                raise ValueError("Unbound mandatory condition")
        from .design_study.concept_titles import concept
        concept(visual["title"], set())
        def action(key):
            prefix = ""
            if select(spec) == "branch":
                if key in joins:
                    prefix += "모두 끝난 뒤 · "
                if key in forks:
                    prefix += "모든 길로 진행 · "
            return prefix + visual["events"][key]["action"]

        candidate.update(kind=select(spec), title=visual["title"], summary=visual["summary"], notes=visual["notes"],
                         note=" · ".join(visual["notes"]), compact=True,
                         conditions={f"{ids[a]}>{ids[b]}": visual["edges"][f"{a}>{b}"] for a,b in routes},
                         captions={ids[k]: dict(actor=events[k]["actor"], label=action(k),
                                                detail=visual["events"][k]["result"]) for k in order})
        if notation:
            candidate["uml"] = notation
        if "dependencies" in spec:
            for key, event in events.items():
                candidate["captions"][ids[key]]["changes"] = event["changes"]
    if "guide" in spec:
        paragraphs = guide_paragraphs(spec, sources)
    if "dependencies" in spec and "visual" in spec:
        from html import escape
        details = []
        for i in range(len(spec["visual_checks"])):
            fact = spec["visual"]["facts"][f"condition_{i+1}"]
            line = escape(spec["visual"]["notes"][i])
            source = escape(fact["path"] + " · " + fact["quote"])
            details.append(f"<li>{line}<br><code>{source}</code></li>")
        paragraphs.append("<details><summary>조건별 결과와 소스 근거</summary><ul>" +
                          "".join(details) + "</ul></details>")
    block = "\n\n".join([*paragraphs, row["flow"], row["exceptions"], "```mermaid\n"+graph+"\n```"])
    return block, row, candidate


def compile_article(template, model, sources, limit):
    from .figure_preflight import diagrams
    _fields(model, "version sections", "overview edition")
    if "edition" in model:
        from .behavior_edition import pages
        pages(template, model)
    markers = list(re.finditer(r"^<!-- reader-overview -->$", template, re.M))
    if len(markers) != int("overview" in model):
        raise ValueError("Expected one matching reader overview")
    if markers:
        if markers[0].start() > template.find("<!-- behavior:"):
            raise ValueError("Overview must precede all sections")
        template = template.replace(markers[0][0], _text(model["overview"]))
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
        return [(row["id"], row["checks"], row["relations"], row.get("traces", {}), row.get("uml"),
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


def carry(model, approved, manifest):
    if not approved:
        return model
    old = approved
    sections = {s["id"]: s for s in old["behavior_model"]["sections"]}
    pending = []
    for current in model["sections"]:
        original = sections.get(current["id"], {})
        deps = current.get("dependencies")
        if (deps and {k:v for k,v in original.items() if k != "visual"} == current
                and all(old["evidence_sha"].get(k) == manifest["evidence_sha"][k] for k in deps)):
            current["visual"] = original["visual"]
            print("Verified previous projection", current["id"], flush=True)
        else:
            pending.append(current)
    return dict(model, sections=pending)


def run(args):
    from .config import load
    from .design_study.analysis import corpus
    if not args.config:
        raise ValueError("Explicit --config required")
    manifest = read_json(args.evidence)
    if (not isinstance(manifest, dict) or not isinstance(manifest.get("source_commit"), str)
            or not isinstance(manifest.get("ranges"), dict) or not isinstance(manifest.get("evidence_sha"), dict)):
        raise ValueError("Expected source_commit, ranges and evidence_sha")
    ranges = manifest["ranges"]
    sources = corpus(args.repo, manifest["source_commit"], list(ranges), "source", windows=ranges)
    if manifest["evidence_sha"] != {k: text_digest(v) for k, v in sources.items()}:
        raise ValueError("Source fingerprint mismatch")
    template = args.template.read_text("utf8")
    plan = getattr(args, "draft_plan", None)
    previous = getattr(args, "reuse_drafts", None)
    if previous and not plan:
        raise ValueError("--reuse-drafts requires --draft-plan")
    config = load(Path(args.config).resolve())
    limit = config.visuals.max_nodes
    if args.out.exists():
        raise ValueError("Use a new behavior output directory")
    try:
        if plan:
            from .behavior_draft import draft
            model = draft(read_json(plan), sources, limit, args.config, args.out/"drafts", project,
                          args.repo, manifest["source_commit"], previous, getattr(args, "jobs", 1))
        else:
            model = read_json(args.model)
        feedback = getattr(args, "visual_feedback", None)
        fields = getattr(args, "visual_fields", None)
        if fields and not feedback:
            raise ValueError("--visual-fields requires --visual-feedback")
        if feedback and plan:
            raise ValueError("Use --model with the rejected visual input")
        compact = feedback or getattr(args, "compact", False) or (plan and "edition" in model)
        if compact:
            from .compact_views import compose
            base = model
            if feedback:
                # Revalidate the graph even when old labels fail newer wording rules.
                base = dict(model, sections=[{k: v for k, v in section.items() if k != "visual"}
                                             for section in model["sections"]])
            # Vendor conditions reference notes that are not available until compose().
            if "vendor_conditions" in base.get("edition", {}):
                base = dict(base, edition={k:v for k,v in base["edition"].items() if k != "vendor_conditions"})
            compile_article(template, base, sources, limit)
            pending = carry(model, getattr(args, "approved", None), manifest)
            if pending["sections"]:
                compose(pending, sources, args.config, args.out/"compact", previous, feedback,
                        read_json(fields) if fields else None, jobs=getattr(args, "jobs", 1))
        if "edition" in model:
            from .behavior_edition import chapter_titles
            template, model = chapter_titles(template, model, config.site.title)
        article, _ = compile_article(template, model, sources, limit)
    except (TypeError, KeyError, AttributeError) as error:
        raise ValueError(f"Malformed behavior model: {error}") from error
    args.out.mkdir(parents=True, exist_ok=bool(plan or compact))
    if plan or compact or "edition" in model:
        save(args.out/"model.json", model)
    replace_text(args.out/"article.md", article)
    save(args.out/"input.json", dict(manifest, article_sha=text_digest(article),
                                    behavior_template=template, behavior_model=model))
    return 0
