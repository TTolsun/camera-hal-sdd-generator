"""Shared CLI requests and JSON records for independent design studies."""
import json

from ..cli_agent import build_prompt, select_prompt
from ..editorial import is_example
from ..llm import Agent
from ..state_io import save as save


def fit_example(system, payload, schema, profile, *, full=False):
    """Drop only a known optional suffix, before receipt checks and CLI dispatch."""
    limit = getattr(profile, "max_input_chars", None)
    base, sep, last = system.rpartition("\n")
    if limit and sep and is_example(last):
        user = json.dumps(payload, ensure_ascii=False)
        wire = build_prompt(system, user, schema) if full else select_prompt(system, user, schema)[0]
        if len(wire) > limit:
            return base
    return system


def caller(profile, directory):
    agent = Agent(profile, directory)

    def ask(system, payload, schema):
        system = fit_example(system, payload, schema, profile)
        user = json.dumps(payload, ensure_ascii=False)
        return json.loads(agent.chat(system, user, "study", response_schema=schema))

    return ask
