"""Opt-in pytest plugin for disjoint, reproducible CI file partitions."""
import hashlib

import pytest


def pytest_addoption(parser):
    parser.addoption('--ci-part', default='1/1', help='One-based part/total')


def assigned_part(filename, total):
    # Keep module fixtures together and ignore runner-specific directory prefixes.
    # Keep the two evaluation-heavy modules apart and off the publication runner.
    if total == 3:
        if filename == 'test_evaluate_pipeline.py':
            return 3
        if filename == 'test_pipeline_cli.py':
            return 1
    return 1 + int(hashlib.sha256(filename.encode()).hexdigest(), 16) % total


def pytest_configure(config):
    try:
        part, total = map(int, config.getoption('--ci-part').split('/'))
        if not 1 <= part <= total:
            raise ValueError
    except ValueError:
        raise pytest.UsageError('--ci-part requires 1 <= part <= total') from None
    config.ci_partition = part, total


def pytest_ignore_collect(collection_path, config):
    # Avoid importing and parametrizing the other runners' modules in every worker.
    part, total = config.ci_partition
    if total > 1 and collection_path.suffix == '.py' and collection_path.name != 'conftest.py':
        if assigned_part(collection_path.name, total) != part:
            return True
    return None
