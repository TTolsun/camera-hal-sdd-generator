"""Build a customer guide and the original engineering chapter from one model."""
import re

from .design_study.concept_titles import concept


def chapter_titles(template, model, site_title):
    """Remove a repeated SDD name at word boundaries before review and hashing."""
    if "edition" not in model or not template.startswith("# "):
        return template, model
    site = site_title.strip()
    product = re.sub(r"(?i)\s+SDD$", "", site)

    def topic(title):
        for prefix in dict.fromkeys((site, product)):
            if not prefix:
                continue
            if title == prefix:
                raise ValueError("A chapter title needs a topic after the site name")
            if title.startswith(prefix + " "):
                return title[len(prefix):].lstrip()
        return title

    first, newline, body = template.partition("\n")
    edition = model["edition"]
    return ("# " + topic(first[2:]) + newline + body,
            dict(model, edition=dict(edition, vendor=topic(edition["vendor"]))))


def pages(article, model):
    from .design_study.reader_groups import LABELS
    edition = model["edition"]
    title = edition["vendor"]
    headings = edition["headings"]
    sections = model["sections"]
    if set(headings) != {s["id"] for s in sections} or not article.startswith("# "):
        raise ValueError("Expected a vendor heading for every scenario and a chapter title")
    titles = set()
    concept(title, titles)
    developer = article.splitlines()[0][2:]
    concept(developer, titles)
    seen = set()
    for heading in re.findall(r"^#{2,6} (.+)$", article, re.M):
        concept(heading, seen)
    figure_titles = set()
    intro = edition["introduction"]
    if not isinstance(intro, str) or not intro.strip() or len(intro.splitlines()) != 1:
        raise ValueError("Expected a vendor introduction")
    required = edition.get("vendor_conditions", {})
    if not isinstance(required, dict) or set(required) - set(headings):
        raise ValueError("Unknown vendor condition section")
    lines = ["# " + title, intro]
    seen = set()
    for section in sections:
        heading = headings[section["id"]]
        concept(heading, seen)
        concept(section["question"], figure_titles)
        guide = section["guide"]
        lines.extend(["## " + heading, guide["start"], section["scope"],
                      section["flow"]])
        if section["id"] in required:
            selected = required[section["id"]]
            checks = [v["focus"] for v in section.get("visual_checks", [])]
            notes = section.get("visual", {}).get("notes", [])
            if (not isinstance(selected, list) or not selected or len(notes) != len(checks)
                    or any(not isinstance(k, str) or checks.count(k) != 1 for k in selected)
                    or len(set(selected)) != len(selected)):
                raise ValueError("Missing or ambiguous vendor condition")
            lines.extend("**연동 조건**  " + notes[checks.index(k)] for k in selected)
        # The closing design consequence may carry a caller obligation
        # (e.g. how long a borrowed input must remain valid).
        if not guide["story"]:
            raise ValueError("Missing design explanation")
        consequence = guide["story"][-1]["text"]
        if consequence not in (guide["start"], section["flow"], section["exceptions"], guide["next"]):
            lines.append(consequence)
        if "clarification" in guide:
            lines.append(guide["clarification"]["text"])
        lines.extend([section["exceptions"], guide["next"]])
    labels = LABELS["ko"]
    lines.append(f"[{developer}](developer.md)")
    return [(labels["vendor"], "vendor.md", "\n\n".join(lines) + "\n"),
            (labels["developer"], "developer.md", article)]


def write_pages(root, projected):
    from .state_io import replace_text, save
    sections = []
    for group, path, body in projected:
        replace_text(root/"pages"/path, body)
        sections.append(dict(id=path[:-3], group=group, kind="manual", offline_search=True,
                             title=body.splitlines()[0][2:], output=path))
    save(root/"sections.yaml", dict(sections=sections))
