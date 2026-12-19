from types import SimpleNamespace

from sdd.usage import summarize


def test_claude_counts_cache_inputs_once_and_thinking_within_output():
    from sdd.cli_agent import failed_status
    assert failed_status("You've hit your session limit") == "usage-limit"
    usage = dict(input_tokens=3, cache_creation_input_tokens=11, cache_read_input_tokens=20,
                 output_tokens=10, output_tokens_details=dict(thinking_tokens=4),
                 iterations=[dict(input_tokens=3)])
    provider = dict(runner="claude", provider=dict(usage=usage))
    row = SimpleNamespace(request=dict(system="rules", user="q"),
                          receipt=dict(cli_call=True, request_sha256="hash", tag="study", provider=provider))
    totals = summarize([row])["totals"]
    assert totals["input_tokens"] == 34 and totals["output_tokens"] == 10
    assert totals["cache_read_input_tokens"] == 20 and totals["cache_creation_input_tokens"] == 11
    assert totals["thinking_tokens"] == 4
    usage["cache_read_input_tokens"] = -1
    assert summarize([row])["totals"]["unmeasured"] == 1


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
