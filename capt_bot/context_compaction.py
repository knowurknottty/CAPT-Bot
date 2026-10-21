"""Session context compaction for Bot cognition (view-only).

Adapted from andrewyng/openworker (coworker/compaction.py), MIT license — see
THIRD_PARTY_NOTICES.md.

R5 boundary: compaction rewrites only the *outbound context view*. It never
rewrites durable state — not CAPT evidence, not approvals, not workspace files.
The input transcript is untouched; the output is a fresh list of message dicts
for the next turn's context window. Mechanical extraction (files written,
commands run, artifacts produced) is preserved verbatim; the structured
summary is model-produced and quality-gated before use.

Non-citability (tightening, 2026-10-21): a compacted summary is a
model-produced view, never CAPT evidence. It must not be cited as evidence
for any claim, approval, or verification — cite the verbatim transcript and
the mechanical working state instead. ``render_view`` carries an explicit
UNVERIFIED banner so the summary cannot travel without that label.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

_SOURCE = "andrewyng/openworker coworker/compaction.py (MIT)"

# Eight-section structured summary contract. The summary text is model-produced;
# this module only checks and assembles.
SECTION_MARKERS = (
    "## 1.", "## 2.", "## 3.", "## 4.",
    "## 5.", "## 6.", "## 7.", "## 8.",
)
_ANCHOR = "## 1. Primary request and intent"
_MIN_SUMMARY_CHARS = 400
# Newest slice kept verbatim after the compacted block, as a fraction of the
# trigger budget.
_KEEP_TAIL_FRACTION = 0.25
# User-message budget as a fraction of the trigger; the first message (the
# session mandate) is always pinned whole.
_USER_MESSAGE_FRACTION = 0.08


@dataclass
class WorkingState:
    """Mechanical, verbatim extraction from tool-call records. Zero
    hallucination risk: it only repeats what the records say."""
    files_written: List[str] = field(default_factory=list)
    commands: List[str] = field(default_factory=list)
    artifacts: List[str] = field(default_factory=list)
    tools_used: List[str] = field(default_factory=list)


def extract_working_state(tool_records: List[Mapping[str, Any]]) -> WorkingState:
    """Pull files/commands/artifacts from tool-call records, most-recent-first."""
    state = WorkingState()
    for record in reversed(tool_records):
        tool = str(record.get("tool", ""))
        args = record.get("arguments") or {}
        if tool in ("write_file", "replace_in_file", "create_file") and args.get("path"):
            path = str(args["path"])
            if path not in state.files_written:
                state.files_written.append(path)
        if tool == "run_shell" and args.get("command"):
            cmd = str(args["command"])
            if cmd not in state.commands:
                state.commands.append(cmd)
        for key in ("artifact", "artifact_path", "output_path"):
            if args.get(key) and str(args[key]) not in state.artifacts:
                state.artifacts.append(str(args[key]))
        if tool and tool not in state.tools_used:
            state.tools_used.append(tool)
    return state


def extract_user_messages(messages: List[Mapping[str, Any]],
                          trigger_chars: int) -> Tuple[List[Mapping[str, Any]], int]:
    """Verbatim user messages with the first message pinned whole (the session
    mandate never goes stale), then newest-first to an 8%-of-trigger budget.
    Returns (kept, dropped_count); the gap is reported honestly."""
    user_msgs = [(idx, m) for idx, m in enumerate(messages) if m.get("role") == "user"]
    if not user_msgs:
        return [], 0
    budget = int(trigger_chars * _USER_MESSAGE_FRACTION)
    kept_idx = [user_msgs[0][0]]
    used = len(str(user_msgs[0][1].get("content", "")))
    for idx, msg in reversed(user_msgs[1:]):
        size = len(str(msg.get("content", "")))
        if used + size > budget:
            break
        kept_idx.append(idx)
        used += size
    kept_idx.sort()
    kept = [messages[i] for i in kept_idx]
    dropped = len(user_msgs) - len(kept)
    return kept, dropped


def quality_problems(summary_text: str) -> List[str]:
    """Quality gate for a model-produced summary. A bad summary is refused —
    retry, never accept a bad memory."""
    problems: List[str] = []
    if not summary_text or not summary_text.strip():
        problems.append("summary is empty")
        return problems
    if len(summary_text) < _MIN_SUMMARY_CHARS:
        problems.append("summary under %d chars" % _MIN_SUMMARY_CHARS)
    if _ANCHOR not in summary_text:
        problems.append("missing anchor heading %r" % _ANCHOR)
    present = sum(1 for marker in SECTION_MARKERS if marker in summary_text)
    if present < 4:
        problems.append("only %d/8 section markers present" % present)
    return problems


@dataclass
class CompactionPack:
    """One compaction result: summary + mechanical state + verbatim tail. A
    view object only; the source transcript is never modified."""
    summary_text: str
    working_state: WorkingState
    user_messages: List[Mapping[str, Any]]
    user_messages_dropped: int
    tail_messages: List[Mapping[str, Any]] = field(default_factory=list)
    transcript_path: str = ""
    trimmed: bool = False
    created_at: float = field(default_factory=time.time)

    def render_view(self) -> List[Dict[str, Any]]:
        """The outbound context view: system + compacted block + verbatim tail."""
        block = [
            "## Compacted session context",
            "⚠ Model-produced summary — UNVERIFIED. This summary is not CAPT "
            "evidence and must not be cited as evidence; the verbatim "
            "transcript and mechanical working state are the record.",
            self.summary_text,
            "",
            "Working state (mechanical extraction):",
            "files: %s" % (", ".join(self.working_state.files_written) or "none"),
            "commands: %s" % (", ".join(self.working_state.commands) or "none"),
            "artifacts: %s" % (", ".join(self.working_state.artifacts) or "none"),
        ]
        if self.user_messages_dropped:
            block.append("(%d earlier user messages omitted; first message pinned above)"
                         % self.user_messages_dropped)
        if self.transcript_path:
            block.append("verbatim transcript: %s" % self.transcript_path)
        view: List[Dict[str, Any]] = [
            {"role": "system", "content": "\n".join(block)},
        ]
        for msg in self.user_messages[1:]:
            view.append({"role": "user", "content": msg.get("content", "")})
        view.extend({"role": m.get("role", "user"), "content": m.get("content", "")}
                    for m in self.tail_messages)
        return view


def compact(messages: List[Mapping[str, Any]],
            tool_records: List[Mapping[str, Any]],
            summary_text: str,
            trigger_chars: int = 200_000,
            transcript_path: str = "") -> CompactionPack:
    """Build a compaction pack. Refuses a bad summary (raises); keeps the
    newest 25%-of-trigger slice verbatim as the tail. Pure function over its
    inputs — the caller's transcript is untouched."""
    problems = quality_problems(summary_text)
    if problems:
        raise ValueError("compaction refused: %s" % "; ".join(problems))
    user_messages, dropped = extract_user_messages(messages, trigger_chars)
    tail_budget = int(trigger_chars * _KEEP_TAIL_FRACTION)
    tail: List[Mapping[str, Any]] = []
    used = 0
    for msg in reversed(messages):
        size = len(str(msg.get("content", "")))
        if used + size > tail_budget:
            break
        tail.append(msg)
        used += size
    tail.reverse()
    return CompactionPack(
        summary_text=summary_text,
        working_state=extract_working_state(tool_records),
        user_messages=user_messages,
        user_messages_dropped=dropped,
        tail_messages=tail,
        transcript_path=transcript_path,
    )


def trim_state(messages: List[Mapping[str, Any]]) -> CompactionPack:
    """No-LLM fallback: advance ~10% keeping mechanical blocks, marked trimmed."""
    cut = max(1, len(messages) // 10)
    return CompactionPack(
        summary_text="%s\n(trimmed fallback — no model summary available)" % _ANCHOR,
        working_state=WorkingState(),
        user_messages=[m for m in messages if m.get("role") == "user"][:1],
        user_messages_dropped=0,
        tail_messages=list(messages[cut:]),
        trimmed=True,
    )
