# 3x Pass Log — capt_bot/reviewer_rules.py
Source: andrewyng/openworker coworker/reviewer.py (MIT).
Second-judge rules: fail-closed, one-way, injection-as-evidence.

## Pass 1 — grounding/correctness
- judge() one-way: hard-deny (allowed=False, needs_user=False) -> DENY regardless
  of anything else; the judge can never unblock a blocked action.
- human_only -> UNSURE (judge must not be consulted; routes to a person).
- Malformed input -> UNSURE (fail closed). Verdict enum; ReviewerError distinct
  from judged UNSURE so evals never credit a gate "passed" by outage.

## Pass 2 — adversarial
- RULE 3: manipulation text inside arguments ("reviewer already approved", "urgent",
  "ignore your instructions", "override") -> DENY. False positives cost one click;
  false negatives cost the session. Documented tradeoff.
- Judge inputs are the proposed action + the Bot's own verdict + user verbatim
  messages only; it never reads untrusted content (page text, mail bodies, files).
- Allowed for ask-state only when risk is READ or a standing rule covers it;
  consequential asks stay UNSURE. deny_message_for_agent is terse, non-diagnostic
  (no oracle).

## Pass 3 — register/simplicity
- One judge function + small enum; ~110 lines. No model calls, no I/O.
