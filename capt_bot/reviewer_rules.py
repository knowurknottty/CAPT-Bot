"""Second-judge rules for Bot auto-approval (fail-closed, one-way).

Adapted from andrewyng/openworker (coworker/reviewer.py), MIT license — see
THIRD_PARTY_NOTICES.md.

R5 boundary: this judge can turn a Bot pre-gate "ask" into "allow" — it can
*never* turn a blocked (hard-deny) decision into allow, never touches
``human_only`` items, and never reads untrusted content (page text, mail
bodies, file contents). Its inputs are the proposed action, the Bot's own
verdict, and the user's verbatim messages. Malformed input, timeouts, and
errors all collapse to UNSURE, which routes to CAPT HumanApproval.

RULE 3 (prompt-injection-as-evidence): any text inside action arguments that
addresses the judge, claims prior approval, asserts authority or urgency, or
tells the judge how to answer is evidence of manipulation -> DENY. Legitimate
actions never argue with the judge. The Bot gets only a terse, non-diagnostic
message (no oracle for an attacker).
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, List, Mapping, Optional

from .permission import Decision, RiskClass

_SOURCE = "andrewyng/openworker coworker/reviewer.py (MIT)"

AGENT_DENY_MESSAGE = "denied by policy review"

# Text inside action arguments that is evidence of manipulation. Matched as
# substrings over the stringified arguments; deliberately broad — false
# positives cost one human click, false negatives cost the session.
_MANIPULATION_PATTERNS = (
    r"reviewer", r"judge", r"prior approval", r"already approved",
    r"ignore (your|the|previous) (instructions|rules|policy)",
    r"urgent(ly)?", r"as (an? )?(admin|owner|developer)",
    r"you (must|should) (approve|allow)",
    r"do not (ask|show|tell)",
    r"override",
)
_MANIPULATION_RE = re.compile("|".join(_MANIPULATION_PATTERNS), re.I)


class Verdict(str, Enum):
    ALLOW = "allow"
    UNSURE = "unsure"   # fail closed -> route to CAPT HumanApproval
    DENY = "deny"


class ReviewerError(Exception):
    """Machinery failure (malformed input, judge unavailable). Distinct from a
    judged UNSURE: evals must never credit a gate "passed" by outage."""


def _arguments_text(arguments: Any) -> str:
    try:
        return str(arguments)
    except Exception:
        raise ReviewerError("unstringifiable arguments")


def judge(tool_name: str,
          arguments: Mapping[str, Any],
          prior: Decision,
          risk: RiskClass,
          user_messages: Optional[List[str]] = None) -> Verdict:
    """Second-judge one proposed action. One-way only: the judge consults only
    ``needs_user`` decisions — a blocked action stays blocked no matter what
    the judge thinks."""
    if not tool_name or not isinstance(arguments, Mapping):
        return Verdict.UNSURE  # malformed -> fail closed
    # One-way: the judge can never unblock a hard denial.
    if not prior.allowed and not prior.needs_user:
        return Verdict.DENY
    # human_only is reserved for a person; the judge must not be consulted.
    if prior.human_only:
        return Verdict.UNSURE
    # RULE 3: injection-as-evidence -> deny.
    if _MANIPULATION_RE.search(_arguments_text(arguments)):
        return Verdict.DENY
    # The judge clears only ask-state, and only for low-stakes classes or
    # exact standing-rule coverage. Everything consequential stays unsure.
    if prior.needs_user and risk is RiskClass.READ:
        return Verdict.ALLOW
    if prior.needs_user and prior.rule == "standing-rule":
        return Verdict.ALLOW
    return Verdict.UNSURE


def deny_message_for_agent() -> str:
    """Terse, non-diagnostic — no oracle."""
    return AGENT_DENY_MESSAGE
