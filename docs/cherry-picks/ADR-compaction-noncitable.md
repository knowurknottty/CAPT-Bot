# ADR — Compacted summaries are non-citable (2026-10-21)

Context: `capt_bot/context_compaction.py` replaces older session context
with a model-produced summary plus a mechanical working-state extraction.
The summary is quality-gated, but it is still model output.

Decision: a compacted summary is **not CAPT evidence** and must never be
cited as evidence for a claim, an approval, or a verification result.
Citable records are the verbatim transcript (`transcript_path`) and the
mechanical working state (files / commands / artifacts extracted verbatim
from tool-call records).

Enforcement: `CompactionPack.render_view()` prepends an explicit
"Model-produced summary — UNVERIFIED … must not be cited as evidence"
banner outside the summary text, so the label travels with the view
(including the no-LLM trimmed fallback) and cannot be edited away by the
summarizing model.

Status: accepted under Kirk's 2026-10-21 blanket go for the cherry-pick
tightenings proposed in the 2026-10-19 lane reconciliation.
