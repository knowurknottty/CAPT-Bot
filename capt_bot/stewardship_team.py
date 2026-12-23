"""Stewardship crew roster: the six CAPT-Bot stewardship seats.

Companion to the persona packages under ``capt_bot/personas/stewardship/``.
The persona schema (see :mod:`capt_bot.persona_templates`) carries identity,
system prompt, declared tools, and team role — cognition only. It has no
fields for the two things a crew roster also needs:

- an **authority profile** per seat (filesystem scope/root, file mutation,
  shell access, network policy, records-append, execution rights) — the
  declaration a CAPT mission contract is expected to mirror when the seat
  is admitted to governed work;
- a **model family** per seat, so the writer != auditor rotation rule is a
  checkable roster fact instead of a scheduling habit.

Like persona templates, this module grants nothing. Authority profiles are
declarations, not enforcement: execution authority stays in CAPT
HumanApproval and CAPT admission. What this module *does* enforce, in code,
is the crew's internal consistency — :func:`validate_stewardship_team`
fails loudly when the roster contradicts its own invariants.

Design source: ``CAPT-BOT-TEAM-DESIGN.md`` (Inversion Labs stewardship crew
design, 2026-12-22). Model families are flash-class placeholders; the
Captain's real model-to-seat mapping is a later decision and replaces the
labels, never the rotation rule.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import FrozenSet, List, Mapping, Optional, Tuple

from .persona_templates import ManifestError, PersonaTemplateRegistry

# The closed tool allowlist this crew installs against: exactly the tool
# names attested in this codebase (persona tests + BotPreGate risk classes).
STEWARDSHIP_KNOWN_TOOLS: FrozenSet[str] = frozenset({
    "read_file", "write_file", "replace_in_file", "apply_patch",
    "apply_unified_diff", "run_shell", "web_fetch", "web_search",
    "browser_open_url",
})

_WRITE_TOOLS: FrozenSet[str] = frozenset({
    "write_file", "replace_in_file", "apply_patch", "apply_unified_diff",
})
_SHELL_TOOL = "run_shell"
_BYPASS_MODES: FrozenSet[str] = frozenset({"auto-approve"})

_EXPECTED_SEATS: FrozenSet[str] = frozenset({
    "mission-steward", "spec-gate", "worker-bot",
    "verifier-bot", "ledger-keeper", "recon-bot",
})


class NetworkPolicy(str, enum.Enum):
    """How a seat may reach the network. ``CONTRACT_ONLY`` means the frozen
    mission contract's provider policy is the whole allowance;
    ``MISSION_GRANTED`` means only where a mission explicitly grants it."""

    NONE = "none"
    MISSION_GRANTED = "mission-granted"
    CONTRACT_ONLY = "contract-only"


@dataclass(frozen=True)
class AuthorityProfile:
    """Declared authority posture for one seat. A declaration the mission
    contract mirrors at admission time — never a grant by itself."""

    filesystem_scope: str
    filesystem_root: str
    file_mutation: bool
    shell_access: bool
    network_policy: NetworkPolicy
    records_append: bool
    execution_rights: bool


@dataclass(frozen=True)
class SeatDefinition:
    seat_id: str
    tools: FrozenSet[str]
    model_family: str  # placeholder label; the Captain assigns real models
    authority: AuthorityProfile


SEATS: Tuple[SeatDefinition, ...] = (
    SeatDefinition(
        seat_id="mission-steward",
        tools=frozenset({"read_file"}),
        model_family="flash-glm (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="ledger-and-mission-records (read)",
            filesystem_root="$CAPT_LEDGER",
            file_mutation=False,
            shell_access=False,
            network_policy=NetworkPolicy.NONE,
            records_append=True,   # files candidates, triage notes, proposals
            execution_rights=False,
        ),
    ),
    SeatDefinition(
        seat_id="spec-gate",
        tools=frozenset({"read_file"}),
        model_family="flash-deepseek (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="mission-candidates (read)",
            filesystem_root="$MISSION_CANDIDATES",
            file_mutation=False,
            shell_access=False,
            network_policy=NetworkPolicy.NONE,
            records_append=True,   # files verdict artifacts
            execution_rights=False,
        ),
    ),
    SeatDefinition(
        seat_id="worker-bot",
        tools=frozenset({
            "read_file", "write_file", "replace_in_file", "apply_patch",
            "apply_unified_diff", "run_shell",
        }),
        model_family="flash-mimo (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="mission-worktree (read/write)",
            filesystem_root="$MISSION_WORKTREE",
            file_mutation=True,
            shell_access=True,
            network_policy=NetworkPolicy.CONTRACT_ONLY,
            records_append=False,  # evidence harvest is automatic, not self-filed
            execution_rights=True,
        ),
    ),
    SeatDefinition(
        seat_id="verifier-bot",
        tools=frozenset({"read_file", "run_shell"}),
        model_family="flash-deepseek (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="mission-worktree (read)",
            filesystem_root="$MISSION_WORKTREE",
            file_mutation=False,
            shell_access=True,     # runs the checkers; never edits the work
            network_policy=NetworkPolicy.NONE,
            records_append=True,   # files verdicts
            execution_rights=False,
        ),
    ),
    SeatDefinition(
        seat_id="ledger-keeper",
        tools=frozenset({"read_file"}),
        model_family="flash-glm (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="capt-ledger (append/read)",
            filesystem_root="$CAPT_LEDGER",
            file_mutation=False,
            shell_access=False,
            network_policy=NetworkPolicy.NONE,
            records_append=True,
            execution_rights=False,  # record, never decide — by profile
        ),
    ),
    SeatDefinition(
        seat_id="recon-bot",
        tools=frozenset({"read_file", "web_fetch", "web_search"}),
        model_family="flash-minimax (placeholder)",
        authority=AuthorityProfile(
            filesystem_scope="backlog-roots (read)",
            filesystem_root="$BACKLOG_ROOTS",
            file_mutation=False,
            shell_access=False,
            network_policy=NetworkPolicy.MISSION_GRANTED,
            records_append=True,   # files draft candidates
            execution_rights=False,
        ),
    ),
)

SEAT_BY_ID: Mapping[str, SeatDefinition] = {s.seat_id: s for s in SEATS}

_PERSONAS_ROOT = Path(__file__).parent / "personas" / "stewardship"


def personas_root() -> Path:
    """Directory holding the six stewardship persona packages."""
    return _PERSONAS_ROOT


def install_stewardship_team(
    registry: Optional[PersonaTemplateRegistry] = None,
) -> PersonaTemplateRegistry:
    """Install all six stewardship personas into a registry over the crew's
    closed tool allowlist. Personas land disabled + unsurfaced pending
    consent (the registry's own rule); this function never enables or
    surfaces a seat."""
    reg = registry if registry is not None else PersonaTemplateRegistry(
        set(STEWARDSHIP_KNOWN_TOOLS))
    for seat in SEATS:
        reg.install_from_dir(str(_PERSONAS_ROOT / seat.seat_id))
    return reg


def validate_stewardship_team(
    registry: Optional[PersonaTemplateRegistry] = None,
) -> List[str]:
    """Check the roster against the crew's cross-seat invariants. Returns a
    list of violation strings; an empty list means the crew is consistent.

    Invariants enforced:
    - exactly the six expected seats, each defined once, each with a
      model-family label;
    - writer != auditor: worker-bot and verifier-bot sit on different
      model families;
    - a seat whose profile forbids file mutation declares no write tools;
    - a seat whose profile forbids shell access declares no ``run_shell``;
    - execution rights are held by the worker seat only — in particular
      the Ledger Keeper holds none (record, never decide, by profile);
    - no seat runs on an approval-bypass posture;
    - the installed persona templates match the roster's declared tools
      exactly (checked against ``registry``, installing first if needed).
    """
    violations: List[str] = []
    seats = list(SEATS)
    by_id = {s.seat_id: s for s in seats}

    ids = [s.seat_id for s in seats]
    if len(set(ids)) != len(ids):
        violations.append("roster defines a seat id more than once")
    if set(ids) != set(_EXPECTED_SEATS):
        violations.append(
            "roster seats %s != expected %s"
            % (sorted(set(ids)), sorted(_EXPECTED_SEATS)))

    worker = by_id.get("worker-bot")
    verifier = by_id.get("verifier-bot")
    if worker is not None and verifier is not None:
        if worker.model_family == verifier.model_family:
            violations.append(
                "writer != auditor violated: worker-bot and verifier-bot "
                "share model family %r" % worker.model_family)

    for seat in seats:
        if not seat.model_family:
            violations.append("%s: no model family assigned" % seat.seat_id)
        profile = seat.authority
        if not profile.file_mutation:
            bad = sorted(seat.tools & _WRITE_TOOLS)
            if bad:
                violations.append(
                    "%s: file_mutation is False but write tools declared: %s"
                    % (seat.seat_id, ", ".join(bad)))
        if not profile.shell_access and _SHELL_TOOL in seat.tools:
            violations.append(
                "%s: shell_access is False but run_shell declared"
                % seat.seat_id)
        if profile.execution_rights and seat.seat_id != "worker-bot":
            violations.append(
                "%s: execution rights held by a non-worker seat"
                % seat.seat_id)

    keeper = by_id.get("ledger-keeper")
    if keeper is not None and keeper.authority.execution_rights:
        violations.append("ledger-keeper must hold no execution rights")

    reg = registry if registry is not None else install_stewardship_team()
    for seat in seats:
        try:
            template = reg.get(seat.seat_id)
        except ManifestError:
            violations.append(
                "%s: not installed in the registry" % seat.seat_id)
            continue
        if set(template.tools) != set(seat.tools):
            violations.append(
                "%s: installed tools %s != roster declaration %s"
                % (seat.seat_id, sorted(template.tools), sorted(seat.tools)))
        if template.default_mode in _BYPASS_MODES:
            violations.append(
                "%s: bypass posture %r is not permitted on this crew"
                % (seat.seat_id, template.default_mode))
    return violations


__all__ = [
    "STEWARDSHIP_KNOWN_TOOLS",
    "NetworkPolicy",
    "AuthorityProfile",
    "SeatDefinition",
    "SEATS",
    "SEAT_BY_ID",
    "personas_root",
    "install_stewardship_team",
    "validate_stewardship_team",
]
