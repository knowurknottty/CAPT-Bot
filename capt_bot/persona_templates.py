"""Bot cognitive persona templates (cognition-owned, no authority).

Adapted from andrewyng/openworker (coworker/personas/), MIT license — see
THIRD_PARTY_NOTICES.md.

A persona template is a named cognitive posture: identity + system prompt +
declared tool allowlist + team role. It shapes *how the Bot thinks and talks*;
it grants nothing. Execution authority stays in CAPT HumanApproval and CAPT
admission regardless of what a template declares.

Hard lines carried over from the source, made stricter:
- manifests parse strictly; anything invalid raises :class:`ManifestError`
  (a third-party template must fail loudly);
- permission-bypass modes are *rejected at parse time* — they have no
  cognition-only meaning;
- tool references must exist in the operator-supplied closed tool allowlist;
- capability growth on re-install forces a disable until re-consent (never a
  silent upgrade).

Skill-Workshop boundary (tightening, 2026-10-21): persona templates are
local, operator-installed manifests only. There is no remote marketplace
fetch and no Skill-Workshop import path in this module, and installing or
enabling a persona never installs, fetches, or enables skills — skill
packaging lives in ``skill_packaging`` under its own consent rules.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

import yaml

_SOURCE = "andrewyng/openworker coworker/personas/ (MIT)"

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# Cognition postures only. Bypass/auto-approve modes are rejected at parse.
_VALID_MODES = {"discuss", "plan", "interactive", "custom", "auto-approve"}
_VALID_TEAM = {"lead", "worker", None}
_VALID_TIERS = {"core", "optional"}
_MAX_APPROVAL_GUIDANCE = 2400


class ManifestError(ValueError):
    """A persona template manifest is malformed or references unknown values."""


@dataclass
class Recommendation:
    kind: str            # "connector" | "mcp"
    ref: str
    reason: str = ""
    tier: str = "optional"


@dataclass
class PersonaTemplate:
    id: str
    name: str
    system_prompt: str
    icon: str = ""
    tagline: str = ""
    description: str = ""
    tools: Tuple[str, ...] = ()       # must exist in the closed tool allowlist
    team: Optional[str] = None        # "lead" | "worker" — board staffing only
    approval_guidance: str = ""       # designer context, NEVER an access grant
    default_mode: str = "interactive"  # cognition posture only
    recommends: Tuple[Recommendation, ...] = ()
    version: str = ""                 # informational provenance, never authoritative
    source: str = ""


def parse_persona_manifest(text: str, known_tools: Set[str],
                           source: str = "") -> PersonaTemplate:
    """Parse a YAML-frontmatter + markdown-body persona template. Strict:
    invalid manifests raise ManifestError rather than producing a broken
    template. Cognition-only: modes that clear approvals are rejected."""
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.M)
    if len(parts) < 3:
        raise ManifestError("manifest must have YAML frontmatter between --- markers")
    try:
        front = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise ManifestError("frontmatter is not valid YAML: %s" % exc) from exc
    if not isinstance(front, dict):
        raise ManifestError("frontmatter must be a mapping")
    body = parts[2].strip()
    if not body:
        raise ManifestError("manifest body (system prompt) must not be empty")

    pid = str(front.get("id", ""))
    if not _ID_RE.match(pid):
        raise ManifestError("invalid persona id: %r" % pid)
    name = str(front.get("name", ""))
    if not _NAME_RE.match(name):
        raise ManifestError("invalid persona name: %r" % name)

    tools = front.get("tools", []) or []
    if not isinstance(tools, list) or any(not isinstance(t, str) for t in tools):
        raise ManifestError("tools must be a list of tool names")
    unknown = [t for t in tools if t not in known_tools]
    if unknown:
        raise ManifestError("tools not in the closed allowlist: %s" % ", ".join(unknown))

    team = front.get("team")
    if team not in _VALID_TEAM:
        raise ManifestError("team must be one of lead|worker (or absent)")
    mode = str(front.get("default_permission_mode", "interactive"))
    if mode not in _VALID_MODES:
        raise ManifestError(
            "default_permission_mode %r has no cognition-only meaning here "
            "(approval-bypassing modes are rejected)" % mode)

    guidance = str(front.get("approval_guidance", "") or "")
    if len(guidance) > _MAX_APPROVAL_GUIDANCE:
        raise ManifestError("approval_guidance exceeds %d chars" % _MAX_APPROVAL_GUIDANCE)

    recs: List[Recommendation] = []
    for raw in front.get("recommends", []) or []:
        if not isinstance(raw, dict) or raw.get("kind") not in ("connector", "mcp"):
            raise ManifestError("recommends entries need kind connector|mcp")
        tier = raw.get("tier", "optional")
        if tier not in _VALID_TIERS:
            raise ManifestError("recommends tier must be core|optional")
        recs.append(Recommendation(kind=raw["kind"], ref=str(raw.get("ref", "")),
                                   reason=str(raw.get("reason", "")), tier=tier))

    return PersonaTemplate(
        id=pid, name=name, system_prompt=body,
        icon=str(front.get("icon", "")), tagline=str(front.get("tagline", "")),
        description=str(front.get("description", "")),
        tools=tuple(tools), team=team, approval_guidance=guidance,
        default_mode=mode, recommends=tuple(recs),
        version=str(front.get("version", "") or ""), source=source)


class PersonaTemplateRegistry:
    """Install/enable/surface lifecycle for persona templates. In-memory:
    durable Bot identity state belongs to CAPT aggregates, not this registry.
    """

    def __init__(self, known_tools: Set[str]) -> None:
        self.known_tools = known_tools
        self._snapshots: Dict[str, PersonaTemplate] = {}
        self._enabled: Dict[str, bool] = {}
        self._surfaced: Dict[str, bool] = {}
        self._default: Optional[str] = None

    def install_from_dir(self, path: str) -> PersonaTemplate:
        """Snapshot a template from a directory (manifest.md + optional skills).
        Re-install of a template whose capability set grew forces disabled
        until re-consent — never a silent upgrade."""
        manifest_path = Path(path) / "manifest.md"
        if not manifest_path.is_file():
            raise ManifestError("no manifest.md in %s" % path)
        template = parse_persona_manifest(manifest_path.read_text(),
                                          self.known_tools, source=path)
        previous = self._snapshots.get(template.id)
        grown = previous is not None and self._capability_set(template) > self._capability_set(previous)
        self._snapshots[template.id] = template
        if previous is None:
            # Third-party installs land disabled + unsurfaced pending consent.
            self._enabled[template.id] = False
            self._surfaced[template.id] = False
        elif grown:
            self._enabled[template.id] = False
        return template

    @staticmethod
    def _capability_set(template: PersonaTemplate) -> Set[str]:
        caps = {"tool:%s" % t for t in template.tools}
        caps |= {"%s:%s" % (r.kind, r.ref) for r in template.recommends}
        if template.team:
            caps.add("team:%s" % template.team)
        return caps

    def consent_summary(self, template_id: str) -> Mapping[str, Any]:
        t = self._require(template_id)
        return {
            "id": t.id, "name": t.name, "tagline": t.tagline,
            "tools": list(t.tools),
            "team": t.team,
            "default_mode": t.default_mode,
            "recommends": [{"kind": r.kind, "ref": r.ref, "reason": r.reason,
                            "tier": r.tier} for r in t.recommends],
            "approval_guidance": t.approval_guidance,
        }

    def set_enabled(self, template_id: str, enabled: bool) -> None:
        self._require(template_id)
        self._enabled[template_id] = enabled
        if enabled:
            # Never "enabled but invisible".
            self._surfaced[template_id] = True

    def set_default(self, template_id: str) -> None:
        self._require(template_id)
        self._default = template_id

    def get(self, template_id: str) -> PersonaTemplate:
        return self._require(template_id)

    def list(self) -> List[PersonaTemplate]:
        return [self._snapshots[k] for k in sorted(self._snapshots)]

    def states(self) -> Dict[str, Dict[str, Any]]:
        return {k: {"enabled": self._enabled.get(k, False),
                    "surfaced": self._surfaced.get(k, False),
                    "default": k == self._default}
                for k in self._snapshots}

    def _require(self, template_id: str) -> PersonaTemplate:
        try:
            return self._snapshots[template_id]
        except KeyError:
            raise ManifestError("unknown persona template: %s" % template_id) from None
