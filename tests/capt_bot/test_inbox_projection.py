import pytest


def _proj():
    from capt_bot.inbox_projection import ApprovalInboxProjection
    return ApprovalInboxProjection()


def test_submit_and_idempotent_add():
    proj = _proj()
    a = proj.submit("approval", "s1", "Run tests?", tool_call_id="tc1")
    b = proj.submit("approval", "s1", "Run tests?", tool_call_id="tc1")
    assert a.id == b.id
    assert a.state == "pending"


def test_apply_capt_decision_first_responder_wins():
    proj = _proj()
    item = proj.submit("approval", "s1", "Deploy?", tool_call_id="tc2")
    assert proj.apply_capt_decision(item.id, "allow", by="kirk")
    assert not proj.apply_capt_decision(item.id, "deny", by="kirk")
    assert proj.item(item.id).state == "resolved"
    assert proj.item(item.id).resolved_by == "kirk"


def test_approval_resolution_vocabulary_is_bounded():
    proj = _proj()
    item = proj.submit("approval", "s1", "Deploy?")
    with pytest.raises(ValueError, match="resolution"):
        proj.apply_capt_decision(item.id, "maybe", by="kirk")


def test_recommendation_is_advisory_not_a_grant():
    proj = _proj()
    item = proj.submit("approval", "s1", "Deploy?")
    proj.note_recommendation(item.id, "allow: low risk, within roots")
    assert proj.item(item.id).state == "pending"
    assert "low risk" in proj.item(item.id).recommendation


def test_promote_to_inbox_on_disconnect():
    proj = _proj()
    proj.submit("approval", "s1", "A?")
    proj.submit("question", "s1", "Q?")
    assert proj.promote_to_inbox("s1") == 2
    assert all(i.visibility == "inbox" for i in proj.pending("s1"))


def test_route_precedence_session_override_over_default():
    proj = _proj()
    assert proj.route_for("s9") == "default"
    proj.set_session_override("s9", "night-ops")
    assert proj.route_for("s9") == "night-ops"


def test_parse_reply_intent_leading_word_only():
    from capt_bot.inbox_projection import parse_reply_intent
    assert parse_reply_intent("approve this please") == "allow"
    assert parse_reply_intent("👍 ship it") == "allow"
    assert parse_reply_intent("deny for now") == "deny"
    # Not substring matching: "disallow" must not parse as allow.
    assert parse_reply_intent("please disallow that") is None
    assert parse_reply_intent("I cannot approve this yet") is None


def test_promote_to_inbox_touches_pending_only():
    proj = _proj()
    item = proj.submit("approval", "s1", "A?")
    proj.apply_capt_decision(item.id, "allow", by="kirk")
    assert proj.promote_to_inbox("s1") == 0
    assert proj.item(item.id).visibility == "inline"
