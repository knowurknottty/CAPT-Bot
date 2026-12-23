import pytest


def _gate(**kw):
    from capt_bot.permission import BotPreGate, Mode
    return BotPreGate(workspace_root="/ws", writable_roots=["/ws"], mode=Mode.INTERACTIVE, **kw)


def test_read_is_always_forwarded():
    from capt_bot.permission import RiskClass
    gate = _gate()
    d = gate.evaluate("read_file", {"path": "/ws/a.txt"})
    assert d.allowed and not d.needs_user
    assert d.reason == "low risk"


def test_read_only_modes_deny_consequential():
    from capt_bot.permission import BotPreGate, Mode
    for mode in (Mode.DISCUSS, Mode.PLAN):
        gate = BotPreGate(workspace_root="/ws", mode=mode)
        d = gate.evaluate("write_file", {"path": "/ws/a.txt"})
        assert not d.allowed and not d.needs_user, mode


def test_persistent_authority_tools_are_human_only():
    gate = _gate()
    for tool in ("save_skill", "create_scheduled_task", "update_scheduled_task",
                 "delete_scheduled_task"):
        d = gate.evaluate(tool, {})
        assert not d.allowed and d.needs_user and d.human_only, tool


def test_write_outside_roots_fails_closed_to_human():
    gate = _gate()
    d = gate.evaluate("write_file", {"path": "/etc/passwd"})
    assert not d.allowed and d.needs_user and d.human_only


def test_write_inside_roots_forwards():
    gate = _gate()
    d = gate.evaluate("write_file", {"path": "/ws/notes.md"})
    assert d.allowed and not d.needs_user


def test_deferred_execution_files_are_human_only():
    gate = _gate()
    d = gate.evaluate("write_file", {"path": "/ws/.git/hooks/pre-commit"})
    assert not d.allowed and d.human_only


def test_command_prefix_matching_is_parsed_word_based():
    gate = _gate(allowed_commands=["git status", "git diff"])
    assert gate.evaluate("run_shell", {"command": "git status -s"}).allowed
    d = gate.evaluate("run_shell", {"command": "git statusfoo"})
    assert not d.allowed and d.needs_user


def test_compound_commands_checked_part_by_part():
    gate = _gate(allowed_commands=["git status", "git diff"])
    assert gate.evaluate("run_shell", {"command": "git status && git diff"}).allowed
    d = gate.evaluate("run_shell", {"command": "git status && rm -rf /"})
    assert not d.allowed


def test_opaque_constructs_disqualify():
    gate = _gate(allowed_commands=["git status"])
    d = gate.evaluate("run_shell", {"command": "git status $(whoami)"})
    assert not d.allowed


def test_arg_executors_and_inline_code_never_prefix_eligible():
    gate = _gate(allowed_commands=["find", "python"])
    assert not gate.evaluate("run_shell", {"command": "find . -exec rm {} +"}).allowed
    assert not gate.evaluate("run_shell", {"command": 'python -c "import os"'}).allowed


def test_egress_wall_and_enrichment_as_egress():
    gate = _gate(allowed_domains=["example.com"])
    assert gate.evaluate("web_fetch", {"url": "https://example.com/x"}).allowed
    d = gate.evaluate("web_fetch", {"url": "https://evil.example/x"})
    assert not d.allowed and d.needs_user and d.site == "evil.example"


def test_third_party_mcp_tools_floor_at_external():
    from capt_bot.permission import classify, RiskClass
    assert classify("mcp__x__do", {"category": "mcp"}) is RiskClass.EXTERNAL
    assert classify("mcp__x__do") is RiskClass.EXTERNAL


def test_overrides_may_tighten_never_loosen():
    from capt_bot.permission import classify, RiskClass
    tightened = classify("read_file", overrides=lambda n: RiskClass.EXEC)
    assert tightened is RiskClass.EXEC
    still_exec = classify("run_shell", overrides=lambda n: RiskClass.READ)
    assert still_exec is RiskClass.EXEC


def test_network_request_validation():
    from capt_bot.permission import network_request_hosts
    good, bad = network_request_hosts({"hosts": ["api.example.com", "*.wild.com", "1.2.3.4"]})
    assert good == ["api.example.com"]
    assert len(bad) == 2
    good, bad = network_request_hosts({"hosts": ["h%d.example.com" % i for i in range(9)]})
    assert len(good) == 5 and len(bad) == 4


def test_network_access_tool_is_human_only():
    gate = _gate()
    d = gate.evaluate("request_network_access", {"hosts": ["api.example.com"]})
    assert not d.allowed and d.human_only and d.network_hosts == ("api.example.com",)


def test_run_grants_clear_at_run_end():
    gate = _gate()
    gate.recommend_tool_for_run("web_fetch")
    assert gate.evaluate("web_fetch", {"url": "https://x.example/"}, {}).allowed
    gate.end_run()
    assert gate.run_allow_tools == set()


def test_no_bypass_modes_exist():
    from capt_bot.permission import Mode
    names = {m.value for m in Mode}
    assert "bypass-approvals" not in names and "dangerously-bypass-approvals" not in names


def test_empty_command_is_not_allowed():
    gate = _gate(allowed_commands=["git status"])
    d = gate.evaluate("run_shell", {"command": "   "})
    assert not d.allowed and d.needs_user
