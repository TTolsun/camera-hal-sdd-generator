"""Shared CLI requests and JSON records for independent design studies."""
import json

from ..llm import Agent


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def caller(profile, directory):
    agent = Agent(profile, directory)

    def ask(system, payload, schema):
        user = json.dumps(payload, ensure_ascii=False)
        return json.loads(agent.chat(system, user, "study", response_schema=schema))

    return ask
