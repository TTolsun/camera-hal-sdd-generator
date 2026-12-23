LABELS = {
    "ko": dict(start="시작하기", vendor="For Vendors", developer="For Developers"),
    "en": dict(start="Introduction", vendor="For Vendors", developer="For Developers"),
}


def canonical_group(group):
    return {"For Vendor": "For Vendors", "For Developer": "For Developers"}.get(group, group)


def reader_order(groups):
    order = list(dict.fromkeys(map(canonical_group, groups)))
    fixed = [name for name in LABELS["ko"].values() if name in order]
    return fixed + [name for name in order if name not in fixed]
