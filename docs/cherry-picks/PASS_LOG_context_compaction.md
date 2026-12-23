# 3x Pass Log — capt_bot/context_compaction.py
Source: andrewyng/openworker coworker/compaction.py (MIT).
Session context compaction producing a view only; input transcript untouched.

## Pass 1 — grounding/correctness
- extract_working_state: mechanical, most-recent-first, verbatim from tool records.
- extract_user_messages: first message pinned whole; newest-first to 8% budget;
  dropped count reported honestly.
- quality_problems refuses empty / <400 chars / missing anchor / <4 section markers;
  compact() raises on a bad summary (retry, never accept a bad memory).
- render_view: system block + pinned-first user messages + verbatim tail.
- Fixed test-side: GOOD_SUMMARY was 380 chars -> lengthened past the 400 floor.

## Pass 2 — adversarial
- Fixed: extract_user_messages used messages.index(m) -> O(n^2) and mis-ordered
  duplicate identical dicts -> index-based tracking now.
- compact() never mutates inputs (test pins input equality); trim_state fallback
  is marked trimmed=True and honest about being model-less.
- A compaction pack that rewrote durable state would be a governance violation;
  this module returns a fresh view object and has no write path to anything durable.

## Pass 3 — register/simplicity
- Pure functions + one dataclass; ~190 lines. Budgets are named constants.

## Addendum — tightenings (2026-10-21, Kirk blanket go)

- Pass 1 (correctness): `render_view()` now prepends an explicit
  "Model-produced summary — UNVERIFIED … not CAPT evidence … must not be
  cited" banner outside the summary text; module docstring states the
  non-citability rule; ADR-compaction-noncitable.md records the decision.
- Pass 2 (adversarial): banner is rendered by the view layer, not stored in
  `summary_text`, so a summarizing model cannot remove it; the trimmed
  no-LLM fallback renders through the same path and carries it too (test
  asserts both). OBSERVED inconsistency flagged, NOT changed: persona
  `_VALID_MODES` still contains "auto-approve" although its comment claims
  auto-approve modes are rejected at parse — a 4th tightening candidate,
  left for Kirk's pick.
- Pass 3 (register): one banner string, one docstring paragraph, one ADR;
  no new abstractions. New test: test_render_view_carries_unverified_banner.
