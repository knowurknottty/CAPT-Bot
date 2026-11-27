# 3x Pass Log — capt_bot/permission.py
Source: andrewyng/openworker coworker/permissions.py + coworker/risk.py (MIT).
Bot-side tool-intent pre-gate; advisory only, no execution, no durable grants.

## Pass 1 — grounding/correctness
- Initial test run: 7 failures across the batch. Two were real module bugs:
  (a) `NETWORK_ACCESS_TOOL` branch nested under `risk is EXTERNAL`, but the tool
  classifies READ -> branch unreachable. FIX: own check before the risk branches.
  (b) `_command_allowed("")` returned (True, "") by vacuous truth. FIX: empty -> not allowed.
- Gate-stack order verified against source: self-protection -> read-only ->
  persistent-authority -> path scoping -> deferred execution -> egress wall ->
  allowlists -> ask. Deferred-exec check placed inside WRITE_LOCAL branch so
  in-root CI/hook writes route human_only.
- Override-tightening invariant ported exactly: loosen attempt on floored tool
  silently ignored (test: run_shell override->READ stays EXEC).
- `Path.resolve()` in `_under_writable_root` normalizes `..` and symlinks, so a
  symlinked escape resolves outside roots and is denied (fail-closed, matches source).

## Pass 2 — adversarial
- Compound `git status && curl evil` -> per-part check denies (no whole-string allowlist).
- `find . -exec rm {} +` and `python -c` -> `_is_prefix_eligible` false even with
  "find"/"python" prefixes (the find -exec lesson generalized).
- Opaque `$(...)` / backticks / `>` disqualify whole command.
- Unlocatable write paths (apply_patch with no headers) -> human_only, never skipped.
- Standing rules: external-risk only, exact-target, additive. judge() can only
  clear them via rule=="standing-rule" (reviewer_rules).
- Bypass modes deliberately absent; Mode enum pinned by test_no_bypass_modes_exist.
- Writes within roots return allowed "forward to CAPT as low-risk" — CAPT admission
  still decides; the Bot never skips anything CAPT requires. Documented in module docstring.

## Pass 3 — register/simplicity
- Removed unused `field` import; single BotPreGate class, ~340 lines.
- Docstring states the advisory contract first; every branch returns a Decision
  with a plain-English reason (receipt-friendly).
