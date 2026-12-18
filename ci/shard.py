"""Opt-in pytest plugin for disjoint, reproducible CI file partitions."""
import hashlib

import pytest


def pytest_addoption(parser):
    parser.addoption('--ci-part', default='1/1', help='One-based part/total')


def assigned_part(filename, total):
    # Keep module fixtures together and ignore runner-specific directory prefixes.
    return 1 + int(hashlib.sha256(filename.encode()).hexdigest(), 16) % total


def pytest_collection_modifyitems(config, items):
    try:
        part, total = map(int, config.getoption('--ci-part').split('/'))
        if not 1 <= part <= total:
            raise ValueError
    except ValueError:
        raise pytest.UsageError('--ci-part requires 1 <= part <= total') from None
    if total == 1:
        return
    selected, others = [], []
    for item in items:
        target = selected if assigned_part(item.path.name, total) == part else others
        target.append(item)
    config.hook.pytest_deselected(items=others)
    items[:] = selected
