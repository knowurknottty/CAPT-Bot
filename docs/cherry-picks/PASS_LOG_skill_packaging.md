# 3x Pass Log — capt_bot/skill_packaging.py
Source: andrewyng/openworker coworker/skills/ (MIT).
SKILL.md discovery (progressive disclosure) + staged upload -> draft payload.

## Pass 1 — grounding/correctness
- Strict SKILL.md parse; name regex + 64-char bound; description required.
- Discovery best-effort: one bad folder costs only that skill; missing dirs -> no skills.
- Fixed: confirm_upload popped the token before checking approver_kind, so a
  rejected confirm destroyed the staged upload -> validate first, pop after.

## Pass 2 — adversarial
- Staged upload: exactly one SKILL.md enforced; `..` and absolute paths rejected;
  archive junk stripped. Symlinks never followed (virtual paths).
- confirm requires approver_kind == "human"; anything else raises and the stage
  survives. Confirmed drafts are *inert payloads* for the Skill Workshop draft
  stage — this module has no activation path; activation needs the Workshop's
  evidence chain (sandbox/test/red_team/shadow/approved).
- effective(): any-off-wins; a disable cannot be resurrected by another source.

## Pass 3 — register/simplicity
- parse + packager + staged uploads; ~200 lines. No DB, folder-is-truth.
