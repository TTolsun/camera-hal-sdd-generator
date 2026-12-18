from types import SimpleNamespace

from sdd.usage import summarize


def test_usage_does_not_double_count_cached_tokens_or_invent_missing_usage():
    def sample(runner, tag):
        usage = dict(input_tokens=50, cached_input_tokens=40, output_tokens=3)
        provider = dict(runner=runner, provider=dict(usage=usage, completion_event="turn.completed"))
        return SimpleNamespace(request=dict(system="rules", user="q"),
                               receipt=dict(cli_call=True, request_sha256="same",
                                            tag=tag, provider=provider))
    result = summarize([sample("codex", "write"), sample("hermes", "check")])
    assert result["totals"] == dict(calls=2, measured=1, unmeasured=1,
                                    input_tokens=50, output_tokens=3, system_chars=10,
                                    user_chars=2, repeated_system_chars=5, repeated_requests=1)
    assert "input_tokens" not in result["by_tag"]["check"]
