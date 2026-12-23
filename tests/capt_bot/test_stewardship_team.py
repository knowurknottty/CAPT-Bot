"""Stewardship crew roster: six persona seats, installed disabled, validated
against the crew's cross-seat invariants (writer != auditor, profile/tool
consistency, Ledger Keeper holds no execution rights, no bypass posture)."""
import dataclasses

import pytest

from capt_bot.persona_templates import PersonaTemplateRegistry
from capt_bot import stewardship_team as st

EXPECTED_IDS = {
    "mission-steward", "spec-gate", "worker-bot",
    "verifier-bot", "ledger-keeper", "recon-bot",
}

WRITE_TOOLS = {"write_file", "replace_in_file", "apply_patch", "apply_unified_diff"}


@pytest.fixture()
def registry():
    return st.install_stewardship_team()


def test_all_six_seats_install(registry):
    assert {t.id for t in registry.list()} == EXPECTED_IDS
    assert {s.seat_id for s in st.SEATS} == EXPECTED_IDS


def test_install_lands_disabled_and_unsurfaced(registry):
    states = registry.states()
    assert set(states) == EXPECTED_IDS
    for seat_id, state in states.items():
        assert state["enabled"] is False, seat_id
        assert state["surfaced"] is False, seat_id
        assert state["default"] is False, seat_id


def test_install_uses_the_closed_allowlist(registry):
    assert registry.known_tools == set(st.STEWARDSHIP_KNOWN_TOOLS)
    for template in registry.list():
        assert set(template.tools) <= set(st.STEWARDSHIP_KNOWN_TOOLS)


def test_consent_summaries_list_exactly_the_declared_tools(registry):
    for seat in st.SEATS:
        summary = registry.consent_summary(seat.seat_id)
        assert summary["id"] == seat.seat_id
        assert sorted(summary["tools"]) == sorted(seat.tools)
        assert summary["recommends"] == []


def test_team_roles_are_staffing_only(registry):
    assert registry.get("mission-steward").team == "lead"
    assert registry.get("worker-bot").team == "worker"
    for seat_id in EXPECTED_IDS - {"mission-steward", "worker-bot"}:
        assert registry.get(seat_id).team is None


def test_no_seat_on_a_bypass_posture(registry):
    for template in registry.list():
        assert template.default_mode in ("interactive", "plan")
        assert template.default_mode != "auto-approve"


def test_validate_stewardship_team_is_clean(registry):
    assert st.validate_stewardship_team(registry) == []
    assert st.validate_stewardship_team() == []


def test_worker_and_verifier_model_families_differ():
    worker = st.SEAT_BY_ID["worker-bot"]
    verifier = st.SEAT_BY_ID["verifier-bot"]
    assert worker.model_family != verifier.model_family
    assert worker.model_family and verifier.model_family


def test_profile_tool_consistency():
    for seat in st.SEATS:
        profile = seat.authority
        if not profile.file_mutation:
            assert not (set(seat.tools) & WRITE_TOOLS), seat.seat_id
        if not profile.shell_access:
            assert "run_shell" not in seat.tools, seat.seat_id
        if seat.seat_id != "worker-bot":
            assert profile.execution_rights is False, seat.seat_id


def test_ledger_keeper_holds_no_execution_rights():
    keeper = st.SEAT_BY_ID["ledger-keeper"]
    assert keeper.authority.execution_rights is False
    assert keeper.authority.records_append is True
    assert "run_shell" not in keeper.tools
    assert not (set(keeper.tools) & WRITE_TOOLS)


def test_validation_catches_a_family_collision(monkeypatch, registry):
    broken = tuple(
        dataclasses.replace(s, model_family=st.SEAT_BY_ID["worker-bot"].model_family)
        if s.seat_id == "verifier-bot" else s
        for s in st.SEATS
    )
    monkeypatch.setattr(st, "SEATS", broken)
    violations = st.validate_stewardship_team(registry)
    assert any("writer != auditor" in v for v in violations)


def test_persona_packages_live_under_the_personas_root():
    root = st.personas_root()
    for seat_id in EXPECTED_IDS:
        assert (root / seat_id / "manifest.md").is_file(), seat_id
