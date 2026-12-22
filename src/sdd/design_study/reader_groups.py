LABELS = {
    "ko": dict(start="시작하기", vendor="For Vendor", developer="For Developer"),
    "en": dict(start="Introduction", vendor="For Vendor", developer="For Developer"),
}


def reader_order(groups):
    """Keep the canonical reader pair ordered even with older site profiles."""
    order = list(dict.fromkeys(groups))
    for labels in LABELS.values():
        vendor, developer = labels["vendor"], labels["developer"]
        if vendor in order and developer in order:
            first, second = order.index(developer), order.index(vendor)
            if first < second:
                order[first], order[second] = vendor, developer
    return order
