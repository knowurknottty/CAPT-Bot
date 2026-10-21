# 3x Pass Log — capt_bot/cognition_receipts.py
Source: andrewyng/openworker coworker/provenance.py + coworker/audit.py (MIT).
Runtime-only session provenance + display-layer redaction + fixed-vocabulary receipts.

## Pass 1 — grounding/correctness
- record() skips failed calls; later write wins; reset() clears (restart starts clean).
- match() only for run_shell, newest-created path wins; render() fixed vocabulary.
- Redaction: secret substrings at every depth -> [redacted]; content keys ->
  [redacted body]; depth > 6 -> [nested]; strings truncated at 500; preview at 300.
- Fixed test-side errors: `auth` key is itself a secret substring so its whole
  subtree redacts (correct, now asserted); depth test off-by-one corrected.

## Pass 2 — adversarial
- Receipts carry provenance facts + redacted preview only: no file contents, no
  outside-authored text, so receipts stay R5 4.10-separable from the human answer.
- Provenance is runtime-only: if it were persisted it would blur into CAPT evidence;
  the module has no persistence path by construction.
- result_preview is triage-only ("who ran what"), explicitly not for replaying content.

## Pass 3 — register/simplicity
- Flat functions + two small classes; ~190 lines. Redaction constants named,
  policies stated in one place.
