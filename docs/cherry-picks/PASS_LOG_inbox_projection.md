# 3x Pass Log — capt_bot/inbox_projection.py
Source: andrewyng/openworker coworker/inbox.py + coworker/inbox_routing.py (MIT).
Unattended-run approval-inbox as a Bot-owned *projection* over CAPT HumanApproval.

## Pass 1 — grounding/correctness
- Idempotent submit on (session_id, tool_call_id) returns existing pending item.
- apply_capt_decision: first-responder-wins, repeat -> False; approval vocabulary
  bounded to allow/deny/always (ValueError otherwise).
- Fixed: promote_to_inbox flipped resolved items too -> now pending-only.

## Pass 2 — adversarial
- Resolution after resolution is a no-op: the Bot cannot re-decide a CAPT decision.
- `note_recommendation` never changes state: advisory verdict attached, item stays pending.
- parse_reply_intent: leading-word only; "disallow" and "I cannot approve this yet"
  -> None (safe default = deny recommendation). Fixed emoji `\b` bug
  (👍 is non-word char; `\b` after it never matches) with separate emoji alternative.
- No durable store: in-memory dicts; projection views are disposable (R5 4.2).
- route_for precedence session override > default; bindings are channel labels only,
  no delivery machinery, no authority.

## Pass 3 — register/simplicity
- InboxItem dataclass, one projection class, one module-level parser; ~180 lines.
