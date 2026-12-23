import pytest

GOOD_SUMMARY = """## 1. Primary request and intent
Build a deploy script.

## 2. Key concepts
Why: automate deploys.

## 3. Artifacts
deploy.sh

## 4. Errors and corrections
None.

## 5. User messages
"build a deploy script"

## 6. Pending tasks
Test the script.

## 7. Current work
Script written.

## 8. Next step
Run it, then verify the deploy log shows a clean exit and archive the log
alongside the release notes for the operator to inspect later.
"""


def _messages(n=10):
    msgs = [{"role": "user", "content": "build a deploy script " + "x" * 50}]
    for i in range(n - 1):
        msgs.append({"role": "assistant" if i % 2 else "user",
                     "content": "message %d " % i + "y" * 50})
    return msgs


def _records():
    return [
        {"tool": "write_file", "arguments": {"path": "deploy.sh"}, "result": {"ok": True}},
        {"tool": "run_shell", "arguments": {"command": "bash deploy.sh"}, "result": {"ok": True}},
    ]


def test_compact_builds_view_without_touching_inputs():
    from capt_bot.context_compaction import compact
    messages = _messages()
    before = [dict(m) for m in messages]
    pack = compact(messages, _records(), GOOD_SUMMARY, trigger_chars=200_000)
    assert messages == before  # input untouched
    assert pack.working_state.files_written == ["deploy.sh"]
    assert pack.working_state.commands == ["bash deploy.sh"]
    # First user message pinned whole.
    assert pack.user_messages[0]["content"].startswith("build a deploy script")
    view = pack.render_view()
    assert view[0]["role"] == "system"
    assert "Compacted session context" in view[0]["content"]


def test_render_view_carries_unverified_banner():
    from capt_bot.context_compaction import compact
    pack = compact(_messages(), _records(), GOOD_SUMMARY, trigger_chars=200_000)
    content = pack.render_view()[0]["content"]
    assert "UNVERIFIED" in content
    assert "not CAPT evidence" in content
    assert "must not be cited" in content
    # Banner is rendered by the view, so the trimmed fallback carries it too.
    from capt_bot.context_compaction import trim_state
    assert "UNVERIFIED" in trim_state(_messages(20)).render_view()[0]["content"]


def test_bad_summary_is_refused():
    from capt_bot.context_compaction import compact
    with pytest.raises(ValueError, match="compaction refused"):
        compact(_messages(), _records(), "too short", trigger_chars=200_000)
    with pytest.raises(ValueError, match="compaction refused"):
        compact(_messages(), _records(), "", trigger_chars=200_000)


def test_quality_gate_checks_sections_and_anchor():
    from capt_bot.context_compaction import quality_problems
    assert quality_problems(GOOD_SUMMARY) == []
    problems = quality_problems("## 1. Primary request and intent\n" + "x" * 500)
    assert any("section markers" in p for p in problems)


def test_dropped_count_is_reported_honestly():
    from capt_bot.context_compaction import extract_user_messages
    messages = [{"role": "user", "content": "mandate " + "x" * 100}] + [
        {"role": "user", "content": "m%d " % i + "y" * 100} for i in range(20)]
    kept, dropped = extract_user_messages(messages, trigger_chars=1000)
    assert kept[0]["content"].startswith("mandate")
    assert dropped > 0 and len(kept) + dropped == 21


def test_trim_fallback_marks_itself():
    from capt_bot.context_compaction import trim_state
    pack = trim_state(_messages(20))
    assert pack.trimmed is True
    assert len(pack.tail_messages) == 18


def test_extract_user_messages_handles_duplicate_dicts():
    from capt_bot.context_compaction import extract_user_messages
    dup = {"role": "user", "content": "same " + "x" * 10}
    messages = [dup, {"role": "assistant", "content": "ack"}, dup]
    kept, dropped = extract_user_messages(messages, trigger_chars=10_000)
    assert len(kept) == 2 and dropped == 0
