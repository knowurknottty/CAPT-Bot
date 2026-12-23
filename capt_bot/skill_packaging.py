"""Skill packaging: SKILL.md discovery, staged upload, draft landing.

Adapted from andrewyng/openworker (coworker/skills/), MIT license — see
THIRD_PARTY_NOTICES.md.

This module owns *packaging only*: discovering SKILL.md folders (progressive
disclosure — catalog lines first, full body on demand), validating names, and
staging uploads behind a human confirm. It produces :class:`SkillDraft`
payloads for the CAPT-Bot Skill Workshop's ``idea``/``draft`` stage.

It never activates a skill. Activation belongs to the Skill Workshop lifecycle
(idea -> draft -> review -> sandbox -> test -> red_team -> shadow -> approved ->
active) with its evidence chain, in ``capt_runtime``. A draft that arrives here
is inert until the Workshop's evidence gates and CAPT authority promote it.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Mapping, Optional

import yaml

_SOURCE = "andrewyng/openworker coworker/skills/ (MIT)"

_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# Archive junk that must never land.
_JUNK_NAMES = {"__MACOSX", ".DS_Store", "Thumbs.db"}


class SkillPackagingError(ValueError):
    """A skill package is malformed or unsafe."""


@dataclass
class SkillDraft:
    """A parsed, inert skill payload. Draft stage only — not active."""
    name: str
    description: str
    instructions: str = ""          # full body — loaded on demand
    allowed_tools: tuple = ()
    path: Optional[str] = None
    source: str = ""                # e.g. "upload", "repo", "authored"


def parse_skill_md(text: str, source: str = "", path: Optional[str] = None) -> SkillDraft:
    """Parse one SKILL.md: YAML frontmatter (name, description, optional
    allowed-tools) + markdown body. Strict: invalid packages raise."""
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.M)
    if len(parts) < 3:
        raise SkillPackagingError("SKILL.md must have YAML frontmatter between --- markers")
    try:
        front = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise SkillPackagingError("frontmatter is not valid YAML: %s" % exc) from exc
    if not isinstance(front, dict):
        raise SkillPackagingError("frontmatter must be a mapping")
    name = str(front.get("name", ""))
    if not _NAME_RE.match(name):
        raise SkillPackagingError("invalid skill name: %r" % name)
    description = str(front.get("description", ""))
    if not description:
        raise SkillPackagingError("skill description must not be empty")
    allowed = front.get("allowed-tools", front.get("allowed_tools", [])) or []
    if not isinstance(allowed, list) or any(not isinstance(t, str) for t in allowed):
        raise SkillPackagingError("allowed-tools must be a list of tool names")
    return SkillDraft(name=name, description=description, instructions=parts[2].strip(),
                      allowed_tools=tuple(allowed), path=path, source=source)


class SkillPackager:
    """Best-effort SKILL.md discovery across dirs. Progressive disclosure:
    :meth:`catalog` injects name+description lines only; :meth:`load_skill`
    pulls the full body on demand. One unreadable or malformed folder costs
    only that skill, never the whole dir."""

    def __init__(self, dirs: List[str]) -> None:
        self._dirs = [Path(d) for d in dirs]
        self._skills: Dict[str, SkillDraft] = {}
        self.rescan()

    def rescan(self) -> None:
        self._skills = {}
        for directory in self._dirs:
            try:
                if not directory.is_dir():
                    continue
                entries = sorted(directory.iterdir())
            except OSError:
                continue
            for entry in entries:
                if not entry.is_dir():
                    continue
                manifest = entry / "SKILL.md"
                try:
                    if not manifest.is_file():
                        continue
                    draft = parse_skill_md(manifest.read_text(), source="repo",
                                           path=str(entry))
                except (OSError, SkillPackagingError):
                    continue
                self._skills.setdefault(draft.name, draft)

    def catalog(self) -> List[str]:
        """Progressive-disclosure catalog lines: name + description only."""
        return ["%s: %s" % (s.name, s.description) for s in
                sorted(self._skills.values(), key=lambda s: s.name)]

    def load_skill(self, name: str) -> SkillDraft:
        self.rescan()
        try:
            return self._skills[name]
        except KeyError:
            raise SkillPackagingError("unknown skill: %s" % name) from None

    def effective(self, disabled: List[str]) -> List[SkillDraft]:
        """Any-off-wins: a disabled name is never resurrected by another source."""
        off = set(disabled)
        return [s for s in sorted(self._skills.values(), key=lambda s: s.name)
                if s.name not in off]


@dataclass
class StagedSkill:
    """An uploaded skill awaiting human confirm. Parse -> preview -> confirm."""
    token: str
    draft: SkillDraft
    files: tuple
    staged_at: float = field(default_factory=time.time)

    def preview(self) -> Mapping[str, str]:
        return {"name": self.draft.name, "description": self.draft.description,
                "files": ", ".join(self.files),
                "instructions_head": self.draft.instructions[:240]}


class StagedUploads:
    """Staged (parse -> preview -> confirm) uploads. Confirm requires a human
    approver kind; the confirmed draft lands as a Skill Workshop draft payload,
    never as an active skill."""

    def __init__(self) -> None:
        self._staged: Dict[str, StagedSkill] = {}

    def stage_upload(self, files: Mapping[str, str]) -> StagedSkill:
        """Stage an upload from {relative_path: content}. Enforces exactly one
        SKILL.md, strips archive junk, rejects unsafe paths, never follows
        symlinks (paths are virtual here)."""
        names = [n for n in files if Path(n).name not in _JUNK_NAMES
                 and "__MACOSX" not in Path(n).parts]
        for name in names:
            if ".." in Path(name).parts or Path(name).is_absolute():
                raise SkillPackagingError("unsafe archive path: %s" % name)
        manifests = [n for n in names if Path(n).name == "SKILL.md"]
        if len(manifests) != 1:
            raise SkillPackagingError("upload must contain exactly one SKILL.md")
        draft = parse_skill_md(files[manifests[0]], source="upload")
        staged = StagedSkill(token=uuid.uuid4().hex, draft=draft, files=tuple(names))
        self._staged[staged.token] = staged
        return staged

    def confirm_upload(self, token: str, approver_kind: str) -> SkillDraft:
        """Human approver confirms exactly what was staged. Returns the draft
        payload for the Skill Workshop; activation still requires the Workshop's
        evidence chain."""
        if approver_kind != "human":
            raise SkillPackagingError("skill upload confirm requires a human approver")
        try:
            staged = self._staged.pop(token)
        except KeyError:
            raise SkillPackagingError("unknown or expired staged upload") from None
        return staged.draft

    def discard(self, token: str) -> None:
        self._staged.pop(token, None)
