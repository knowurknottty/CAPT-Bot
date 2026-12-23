"""Bot-cognition receipts: fixed-vocabulary, content-free, separately inspectable.

Adapted from andrewyng/openworker (coworker/provenance.py, coworker/audit.py),
MIT license — see THIRD_PARTY_NOTICES.md.

Two pieces:

1. :class:`SessionProvenance` — runtime-only record of which files this session
   created, rendered as one fixed-vocabulary line ("created by the agent 2
   steps ago"). Evaporates with the session; never persisted, never evidence.

2. The redaction engine — secret-aware sanitizers for Bot *display* surfaces
   (operator views, standup cards). It protects what the Bot *shows*, not what
   CAPT *stores*. CAPT's EventStore remains the only durable record.

R5 §4.10: receipts stay separately inspectable from the human-facing answer by
staying fixed-vocabulary and content-free — never file contents, never
outside-authored text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

_SOURCE = "andrewyng/openworker coworker/provenance.py + coworker/audit.py (MIT)"

# -- runtime-only session file provenance ---------------------------------------

_SCRIPT_SUFFIXES = (".py", ".sh", ".js", ".ts", ".rb", ".pl", ".php", ".ps1")


@dataclass(frozen=True)
class FileOriginMatch:
    path: str
    steps_ago: int

    def render(self) -> str:
        when = "just now" if self.steps_ago <= 0 else "%d steps ago" % self.steps_ago
        return "%s was created by the agent %s" % (self.path, when)


class SessionProvenance:
    """Which files this session created. Runtime-only by design: a restart
    starts clean rather than inheriting stale provenance."""

    def __init__(self) -> None:
        self._origins: Dict[str, int] = {}  # canonical path -> step created

    def record(self, tool_name: str, arguments: Mapping[str, Any],
               result: Mapping[str, Any], step: int) -> None:
        """Note a created file after a *successful* call. Failed calls must
        not be recorded; a later write over the same path wins."""
        if not result.get("ok", True):
            return
        path = arguments.get("path") or arguments.get("file")
        if tool_name in ("write_file", "replace_in_file", "apply_patch",
                         "apply_unified_diff", "create_file") and path:
            self._origins[str(path)] = step

    def match(self, tool_name: str, arguments: Mapping[str, Any],
              step: int) -> Optional[FileOriginMatch]:
        """The most recently created path a *proposed* shell call names, or None."""
        if tool_name != "run_shell":
            return None
        command = str(arguments.get("command", ""))
        best: Optional[Tuple[str, int]] = None
        for path, created_step in self._origins.items():
            if path and path in command:
                if best is None or created_step > best[1]:
                    best = (path, created_step)
        if best is None:
            return None
        return FileOriginMatch(path=best[0], steps_ago=max(0, step - best[1]))

    def reset(self) -> None:
        self._origins.clear()


# -- display-layer redaction -----------------------------------------------------

# Substring-matched at *every* nesting level -> [redacted].
_SECRET_SUBSTRINGS = (
    "token", "secret", "password", "passwd", "api_key", "apikey", "auth",
    "credential", "bearer", "private_key", "client_secret", "session_key",
    "access_key",
)
# Keys whose values are bodies/previews -> [redacted body]; content never rides
# along in a receipt.
_CONTENT_KEYS = (
    "content", "body", "output", "stdout", "stderr", "text", "snippet",
    "result", "message",
)
_MAX_DEPTH = 6
_MAX_STR = 500
_PREVIEW_CHARS = 300


def _redact_value(key: str, value: Any, depth: int) -> Any:
    key_l = key.lower()
    if any(s in key_l for s in _SECRET_SUBSTRINGS):
        return "[redacted]"
    if key_l in _CONTENT_KEYS:
        return "[redacted body]"
    return _sanitize(value, depth + 1)


def _sanitize(value: Any, depth: int = 0) -> Any:
    if depth > _MAX_DEPTH:
        return "[nested]"
    if isinstance(value, Mapping):
        return {str(k): _redact_value(str(k), v, depth) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(v, depth + 1) for v in value]
    if isinstance(value, str):
        return value if len(value) <= _MAX_STR else value[:_MAX_STR] + "…"
    return value


def sanitize_args(arguments: Mapping[str, Any]) -> Dict[str, Any]:
    """Redacted copy of tool arguments for display. Never log raw secrets."""
    return _sanitize(dict(arguments))


def sanitize_result(result: Mapping[str, Any]) -> Dict[str, Any]:
    """Redacted copy of a tool result for display."""
    return _sanitize(dict(result))


def result_preview(result: Mapping[str, Any]) -> str:
    """300-char redacted preview — for triage ("who ran what"), never for
    replaying content."""
    clean = _sanitize(dict(result))
    text = str(clean.get("preview", clean))[:_PREVIEW_CHARS]
    return re.sub(r"\s+", " ", text)


# -- cognition receipts ----------------------------------------------------------

@dataclass
class CognitionReceipt:
    """One inspectable receipt line for a Bot-cognition step. Fixed
    vocabulary; carries provenance facts and a redacted preview, never raw
    content. Attached to the turn's receipt surface, separate from the
    human-facing answer."""
    session_id: str
    step: int
    tool: str
    risk_class: str
    decision_reason: str
    provenance_lines: List[str] = field(default_factory=list)
    preview: str = ""

    def render(self) -> str:
        lines = [
            "step %d · tool %s · risk %s" % (self.step, self.tool, self.risk_class),
            "decision: %s" % self.decision_reason,
        ]
        lines.extend("provenance: %s" % p for p in self.provenance_lines)
        if self.preview:
            lines.append("preview: %s" % self.preview)
        return "\n".join(lines)
