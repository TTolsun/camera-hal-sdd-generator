"""Replay a first-parent history against the preceding bilingual manuscript."""
from . import edition_decisions, source_git
from .edition_update import paragraphs, propose, revised_chapters
from .editorial import READER_GOALS
from .state_io import json_digest


def history(source, base, head):
    base, head = (source_git.resolve_commit(source, rev) for rev in (base, head))
    commits = source_git.commits_between(source, base, head)
    if not commits or source_git.resolve_commit(source, commits[0] + "^1") != base:
        raise ValueError("Expected a nonempty first-parent interval")
    return list(zip([base, *commits[:-1]], commits))


def routes(chapters, paths):
    """Fingerprint complete reviewed sections, including both languages and links."""
    if set(paths) != set(READER_GOALS):
        raise ValueError("Need all five reading tasks")
    sections = {f"{slug}.html#{s['id']}": (page["intro"], s) for slug, page in chapters.items() for s in page["sections"]}
    result = {}
    for goal, task in paths.items():
        if not task["steps"]:
            raise ValueError(f"Missing steps: {goal}")
        result[goal] = json_digest([task, *[sections[s["section"]] for s in task["steps"]]])
    return result


def measure(chapters):
    pairs = list(paragraphs(chapters).values())
    return dict(chapters=len(chapters), pairs=len(pairs),
                ko=sum(len(p[0]) for p in pairs), en=sum(len(p[1]) for p in pairs))


def advance(chapters, pair, report, paths, *, recheck=None):
    """Neither an invalid proposal nor a changed reading route can advance the chain."""
    if (report["base"], report["head"]) != pair:
        raise ValueError("Wrong source interval")
    if report["status"] == "revise" and report.get("check", {}).get("status") != "pass":
        raise ValueError("Missing or failed revision review")
    result = revised_chapters(chapters, report)
    if routes(chapters, paths) != routes(result, paths):
        # A caller can render and independently check a changed answer. A
        # receipt must identify this exact source, manuscript and all tasks.
        expected = dict(head=pair[1], manuscript=json_digest(result), routes=routes(result, paths))
        if recheck is None or recheck(pair[1], result, paths) != expected or json_digest(result) != expected["manuscript"]:
            raise ValueError("Reading task changed: recheck both rendered editions")
    rows = paragraphs(result)
    for key in report["paragraphs"]:
        for lang in (0, 1):
            normalized = [" ".join(p[lang].split()).casefold() for p in rows.values()]
            if normalized.count(" ".join(rows[key][lang].split()).casefold()) > 1:
                raise ValueError(f"Duplicate passage: {key}")
    if report["status"] == "revise":
        edition_decisions.verify(report)
    return result


def replay(source, base, head, chapters, paths, agent_for, *, windows=(), recheck=None, reviewer_for=None):
    """Yield each result before continuing. A hold must never become the next input."""
    routes(chapters, paths)
    for pair in history(source, base, head):
        reviewer = reviewer_for(pair[1]) if reviewer_for else None
        report = propose(source, *pair, chapters, agent_for(pair[1]), windows=windows, reviewer=reviewer)
        if report["status"] == "review":
            yield report, None
            return
        try:
            chapters = advance(chapters, pair, report, paths, recheck=recheck)
        except ValueError as exc:
            yield dict(report, status="review", reason=str(exc), paragraphs=[], edits={}), None
            return
        yield dict(report, output=json_digest(chapters), size=measure(chapters)), chapters
