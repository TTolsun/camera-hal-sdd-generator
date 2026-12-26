"""Compile parallel drafts, preserving section, table and event correspondence."""
import re

from .chapter_illustrations import compile_illustration


def chapter_pair(ko, en, prefix):
    strings, titles, links, views, localized = {}, {}, [], [], []

    def unit(a, b):
        if (not all(isinstance(t, str) and t.strip() == t and t
                    and not re.search(r"[\r\n<>|\[\]`]", t) for t in (a, b))
                or re.search("[가-힣]", b) or strings.setdefault(a, b) != b):
            raise ValueError(f"Invalid or conflicting translation: {a!r}, {b!r}")
        return a

    def title(anchor, a, b):
        if anchor in titles:
            raise ValueError(f"Duplicate chapter anchor: {anchor}")
        titles[anchor] = dict(ko=a, en=b)
        return unit(a, b)

    def table(rows):
        return "| " + " | ".join(rows) + " |"

    parts = ["# " + title("@", ko["title"], en["title"]), unit(ko["intro"], en["intro"])]
    title("menu", ko["menu"], en["menu"])
    if not re.fullmatch("[a-z0-9-]+", prefix) or not ko["sections"]:
        raise ValueError("Expected chapter prefix and sections")
    for a, b in zip(ko["sections"], en["sections"], strict=True):
        key = a["id"]
        if key != b["id"] or not re.fullmatch("[a-z0-9-]+", key):
            raise ValueError("Changed chapter section")
        heading = title(key, a["heading"], b["heading"])
        parts.append(f"## {heading} {{#{key}}}")
        parts.extend(unit(x, y) for x, y in zip(a["body"], b["body"], strict=True))
        rows = [[unit(x, y) for x, y in zip(r, s, strict=True)]
                for r, s in zip(a["table"], b["table"], strict=True)]
        if rows:
            if len(rows) < 2 or len(rows[0]) < 2 or any(len(r) != len(rows[0]) for r in rows):
                raise ValueError("Incomplete table")
            rows.insert(1, ["---"] * len(rows[0]))
            parts.append("\n".join(map(table, rows)))
        left, right = a["figure"], b["figure"]
        if left is None and right is None:
            continue
        if not left or not right or left.get("groups") != right.get("groups"):
            raise ValueError("Changed chapter figure")
        pair = dict(ko=left, en=right)
        if "groups" in left:
            for figure in (left, right):
                joins = [i for i, n in enumerate(figure["groups"][:-1], 1) if n > 1]
                if (figure["kind"] != "timeline" or figure.get("joins", []) != joins
                        or any(type(i) is not int for i in figure.get("joins", []))):
                    raise ValueError("Review every common continuation after alternatives")
            pair["groups"] = left["groups"]
        images = compile_illustration(pair)
        anchor = f"fig-{prefix}-{key}"
        links.append(anchor)
        views.append(images["ko"]["view"])
        localized.append(images["en"]["svg"])
        label = title(anchor, left["title"], right["title"])
        parts.extend([f"### {label} {{#{anchor}}}", "~~~mermaid\n" + images["ko"]["graph"] + "\n~~~"])
    return dict(article="\n\n".join(parts)+"\n", strings=strings, titles=titles,
                links=links, views=views, localized=localized)
