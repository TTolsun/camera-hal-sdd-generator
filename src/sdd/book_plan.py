"""Place each concept once. Bind role-specific decisions to actual reviewed sections."""
import re

from .editorial_titles import fingerprint


def _key(text):
    if not isinstance(text, str) or not (key := "".join(c for c in text.casefold() if c.isalnum())):
        raise ValueError("Missing concept or reader task")
    return key


def validate_plan(plan, inventory):
    """Inventory is independently supplied in reading order, including planned topics."""
    if not inventory or list(plan) != list(inventory):
        raise ValueError("Changed book scope or reading order")
    seen, concepts, pages = set(), set(), set()
    for topic, spec in plan.items():
        concept = _key(spec["concept"])
        if concept in concepts:
            raise ValueError(f"Repeated concept: {topic}")
        concepts.add(concept)
        deps = spec["depends"]
        if set(deps) - seen or len(set(deps)) != len(deps):
            raise ValueError(f"Invalid prerequisite: {topic}")
        seen.add(topic)
        tasks = spec["tasks"]
        if (not tasks or spec["owner"] not in tasks or tasks.keys() != set(inventory[topic])
                or len(tasks) != len(inventory[topic])
                or pages.intersection(tasks) or any(not re.fullmatch("[a-zA-Z0-9_-]+", p) for p in tasks)):
            raise ValueError(f"Invalid ownership: {topic}")
        pages.update(tasks)
        if len({_key(t) for t in tasks.values()}) != len(tasks):
            raise ValueError(f"Duplicate reader task: {topic}")
        _key(spec["counter"])


def review_keys(plan, inventory, published, articles, evidence):
    """Propagate changed evidence and prerequisites to dependent reviews."""
    validate_plan(plan, inventory)
    if not published or set(published) - plan.keys() or evidence.keys() != set(published):
        raise ValueError("Unexpected review scope")
    expected = {p for topic in published for p in plan[topic]["tasks"]}
    if articles.keys() != expected:
        raise ValueError("Missing or unexpected reader page")
    keys = {}
    for topic, spec in plan.items():
        if topic not in published:
            continue
        if set(spec["depends"]) - keys.keys() or not evidence[topic]:
            raise ValueError(f"Missing evidence or unpublished prerequisite: {topic}")
        records = {p: articles[p] for p in spec["tasks"]}
        for page, record in records.items():
            if (record.keys() != {"ko", "en"} or not all(record.values())
                    or _key(record["ko"]) == _key(record["en"])):
                raise ValueError(f"Missing distinct bilingual content: {page}")
        for lang in ("ko", "en"):
            if len({_key(v[lang]) for v in records.values()}) != len(records):
                raise ValueError(f"Duplicated article: {topic}/{lang}")
        keys[topic] = fingerprint([spec, records, evidence[topic], [keys[t] for t in spec["depends"]]])
    return keys


def repeated_passages(articles, min_length=80):
    """Locate repeated prose within and across chapters. Never remove it automatically."""
    from .document_health import paragraphs

    if min_length < 1:
        raise ValueError("Expected a positive paragraph threshold")
    groups = {}
    for page, versions in articles.items():
        for lang, text in versions.items():
            for n, block in enumerate(paragraphs(text), 1):
                # A reused explanation may have a different lead-in or a new exception.
                sentences = re.split(r"(?<=[.!?])\s+", block)
                for passage in ([block, *sentences] if len(sentences) > 1 else sentences):
                    if len(passage) >= min_length:
                        groups.setdefault((lang, fingerprint(passage)), []).append(
                            dict(page=page, paragraph=n))
    return [dict(language=lang, digest=digest, pages=sorted({p["page"] for p in locations}),
                 locations=locations)
            for (lang, digest), locations in sorted(groups.items()) if len(locations) > 1]


def cross_reference(target, anchor, labels, titles):
    """Build a local section link and its translation unit without exposing evidence."""
    if (not all(re.fullmatch("[a-zA-Z0-9_-]+", s) for s in (target, anchor))
            or anchor == "menu" or anchor not in titles.get(target, {})):
        raise ValueError("Missing reading destination")
    if (set(labels) != {"ko", "en"} or re.search("[가-힣]", labels["en"])
            or any(not v.strip() or re.search(r"[\r\n<>\[\]|`]", v) for v in labels.values())):
        raise ValueError("Invalid reading link")
    return f'[{labels["ko"]}]({target}.md#{anchor})', {labels["ko"]: labels["en"]}
