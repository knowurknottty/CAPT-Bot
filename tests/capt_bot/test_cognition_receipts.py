def test_session_provenance_records_and_matches():
    from capt_bot.cognition_receipts import SessionProvenance
    prov = SessionProvenance()
    prov.record("write_file", {"path": "deploy.sh"}, {"ok": True}, step=3)
    match = prov.match("run_shell", {"command": "bash deploy.sh"}, step=5)
    assert match is not None
    assert match.render() == "deploy.sh was created by the agent 2 steps ago"


def test_session_provenance_ignores_failed_calls():
    from capt_bot.cognition_receipts import SessionProvenance
    prov = SessionProvenance()
    prov.record("write_file", {"path": "x.sh"}, {"ok": False}, step=1)
    assert prov.match("run_shell", {"command": "bash x.sh"}, step=2) is None


def test_session_provenance_resets_with_session():
    from capt_bot.cognition_receipts import SessionProvenance
    prov = SessionProvenance()
    prov.record("write_file", {"path": "x.sh"}, {"ok": True}, step=1)
    prov.reset()
    assert prov.match("run_shell", {"command": "bash x.sh"}, step=2) is None


def test_redaction_hides_secrets_at_any_depth():
    from capt_bot.cognition_receipts import sanitize_args
    clean = sanitize_args({"path": "/ws/a.txt", "nested": {"api_key": "sk-live-123"},
                           "headers": {"Authorization": "Bearer xyz"}})
    assert clean["path"] == "/ws/a.txt"
    assert clean["nested"]["api_key"] == "[redacted]"
    assert clean["headers"]["Authorization"] == "[redacted]"
    # A key that is itself a secret name redacts its whole subtree.
    assert sanitize_args({"auth": {"user": "kirk"}})["auth"] == "[redacted]"


def test_redaction_replaces_content_keys_in_previews():
    from capt_bot.cognition_receipts import result_preview
    preview = result_preview({"ok": True, "output": "super secret stdout" * 50})
    assert "super secret" not in preview
    assert "[redacted body]" in preview
    assert len(preview) <= 300


def test_redaction_stops_at_max_depth():
    from capt_bot.cognition_receipts import sanitize_args
    deep = {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": "x"}}}}}}}}
    clean = sanitize_args(deep)
    # Seven levels deep: the value at depth 7 collapses to [nested].
    assert clean["a"]["b"]["c"]["d"]["e"]["f"]["g"] == "[nested]"


def test_cognition_receipt_renders_fixed_vocabulary():
    from capt_bot.cognition_receipts import CognitionReceipt
    receipt = CognitionReceipt(session_id="s1", step=4, tool="run_shell",
                               risk_class="exec", decision_reason="prefix-allowed command",
                               provenance_lines=["deploy.sh was created by the agent 2 steps ago"],
                               preview="exit 0")
    text = receipt.render()
    assert "step 4" in text and "risk exec" in text and "2 steps ago" in text
