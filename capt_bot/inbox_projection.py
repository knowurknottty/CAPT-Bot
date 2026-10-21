"""Unattended-run approval-inbox projection (Bot-owned view).

Adapted from andrewyng/openworker (coworker/inbox.py, coworker/inbox_routing.py),
MIT license — see THIRD_PARTY_NOTICES.md. Ported as a *projection* over CAPT
HumanApproval state, not a second authority.

R5 boundary: the Bot owns the surface, grouping, and presentation of pending
human decisions. It never grants anything. :meth:`apply_capt_decision` records a
decision that CAPT HumanApproval already made; the Bot's own judgment travels
as a *recommendation* attached to the item. Store is in-memory: projection
views are disposable derived state (R5 §4.2), never durable truth.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

_SOURCE = "andrewyng/openworker coworker/inbox.py + coworker/inbox_routing.py (MIT)"

KINDS = {"approval", "question", "notification", "directory", "plan", "tool", "connector"}
STATES = {"pending", "resolved"}
APPROVAL_RESOLUTIONS = {"allow", "deny", "always"}
VISIBILITIES = {"inline", "inbox"}


@dataclass
class InboxItem:
    id: str
    session_id: str
    kind: str
    title: str
    body: str = ""
    state: str = "pending"
    resolution: str = ""
    resolved_by: str = ""
    resolved_at: float = 0.0
    visibility: str = "inline"   # inline = attended session answers in place;
                                 # inbox = unattended -> cross-session list
    tool_call_id: str = ""       # idempotency key: (session_id, tool_call_id)
    options: Tuple[str, ...] = ()
    allow_text: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    recommendation: str = ""     # Bot advisory verdict, never a grant
    created_at: float = field(default_factory=time.time)


_LEADING_ALLOW = re.compile(r"^\s*(?:approve|approved|yes|allow|ok)\b|^\s*(?:👍|✅)", re.I)
_LEADING_DENY = re.compile(r"^\s*(?:deny|denied|no|reject)\b|^\s*(?:👎|❌)", re.I)


def parse_reply_intent(text: str) -> Optional[str]:
    """Extract allow/deny from a channel reply's *leading word only* — not
    substring matching, so "disallow" is not misread as allow. Anything else
    returns None; callers map None to a deny *recommendation* (safe default)."""
    if _LEADING_ALLOW.match(text):
        return "allow"
    if _LEADING_DENY.match(text):
        return "deny"
    return None


class ApprovalInboxProjection:
    """Bot-owned view over CAPT HumanApproval requests."""

    def __init__(self) -> None:
        self._items: Dict[str, InboxItem] = {}
        self._bindings: Dict[str, str] = {}          # inbox name -> channel label
        self._session_override: Dict[str, str] = {}  # session_id -> inbox name

    # -- registration ---------------------------------------------------------
    def submit(self, kind: str, session_id: str, title: str, body: str = "",
               tool_call_id: str = "", visibility: str = "inline",
               options: Optional[List[str]] = None,
               allow_text: str = "", data: Optional[Mapping[str, Any]] = None) -> InboxItem:
        """Register a pending human decision. Idempotent on
        (session_id, tool_call_id): a duplicate submit returns the existing
        pending item instead of parking a second one."""
        if kind not in KINDS:
            raise ValueError("unknown inbox kind: %s" % kind)
        if visibility not in VISIBILITIES:
            raise ValueError("unknown visibility: %s" % visibility)
        if tool_call_id:
            for item in self._items.values():
                if (item.session_id == session_id and item.tool_call_id == tool_call_id
                        and item.state == "pending"):
                    return item
        item = InboxItem(
            id=uuid.uuid4().hex, session_id=session_id, kind=kind, title=title,
            body=body, visibility=visibility, tool_call_id=tool_call_id,
            options=tuple(options or ()), allow_text=allow_text,
            data=dict(data or {}))
        self._items[item.id] = item
        return item

    def note_recommendation(self, item_id: str, recommendation: str) -> InboxItem:
        """Attach the Bot's advisory verdict to an item. Advisory only."""
        item = self._require(item_id)
        item.recommendation = recommendation
        return item

    def apply_capt_decision(self, item_id: str, resolution: str, by: str) -> bool:
        """Record a decision CAPT HumanApproval already made. First responder
        wins; repeat calls are no-ops returning False. This is a projection
        write of someone else's decision, never a grant the Bot mints."""
        item = self._require(item_id)
        if item.state != "pending":
            return False
        if item.kind == "approval" and resolution not in APPROVAL_RESOLUTIONS:
            raise ValueError("approval resolution must be one of %s" % sorted(APPROVAL_RESOLUTIONS))
        item.state = "resolved"
        item.resolution = resolution
        item.resolved_by = by
        item.resolved_at = time.time()
        return True

    def promote_to_inbox(self, session_id: str) -> int:
        """Flip a session's inline items to inbox visibility (anti-stall: the
        last viewer disconnected, so a pending decision must surface in the
        cross-session list rather than wait invisibly on a dead socket)."""
        count = 0
        for item in self._items.values():
            if (item.session_id == session_id and item.state == "pending"
                    and item.visibility == "inline"):
                item.visibility = "inbox"
                count += 1
        return count

    # -- reads ----------------------------------------------------------------
    def _require(self, item_id: str) -> InboxItem:
        try:
            return self._items[item_id]
        except KeyError:
            raise ValueError("unknown inbox item: %s" % item_id) from None

    def item(self, item_id: str) -> InboxItem:
        return self._require(item_id)

    def pending(self, session_id: Optional[str] = None,
                inbox: Optional[str] = None) -> List[InboxItem]:
        items = [i for i in self._items.values() if i.state == "pending"]
        if session_id is not None:
            items = [i for i in items if i.session_id == session_id]
        if inbox is not None:
            items = [i for i in items if self.route_for(i.session_id) == inbox]
        return sorted(items, key=lambda i: i.created_at)

    # -- routing (hints only; never authority) ---------------------------------
    def set_binding(self, name: str, channel: str) -> None:
        self._bindings[name] = channel

    def set_session_override(self, session_id: str, name: str) -> None:
        self._session_override[session_id] = name

    def route_for(self, session_id: str) -> str:
        """Which named queue a session's items surface in. A routing hint,
        not a permission grant."""
        return self._session_override.get(session_id, "default")

    def binding_for(self, name: str) -> Optional[str]:
        return self._bindings.get(name)
