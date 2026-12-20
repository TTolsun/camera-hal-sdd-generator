"""Shared CLI requests and JSON records for independent design studies."""
import json

from ..llm import Agent
from ..state_io import save as save


def caller(profile, directory):
    agent = Agent(profile, directory)

    def ask(system, payload, schema):
        user = json.dumps(payload, ensure_ascii=False)
        return json.loads(agent.chat(system, user, "study", response_schema=schema))

    return ask
