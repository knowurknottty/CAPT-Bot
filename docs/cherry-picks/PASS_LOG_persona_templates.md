# 3x Pass Log — capt_bot/persona_templates.py
Source: andrewyng/openworker coworker/personas/ (MIT).
Bot cognitive persona templates: identity + system prompt + closed tool allowlist.

## Pass 1 — grounding/correctness
- Strict parse: missing frontmatter, bad YAML, empty body, bad id/name, unknown
  tools, oversized approval_guidance -> ManifestError (fail loudly).
- Registry: install lands disabled+unsurfaced pending consent; set_enabled(True)
  implies surfaced; capability growth on re-install forces disabled.

## Pass 2 — adversarial
- Permission-bypass modes (bypass-approvals, dangerously-bypass-approvals) rejected
  at parse: they have no cognition-only meaning. auto-approve accepted as a
  stored posture string only — nothing in this system executes on it.
- `connectors: "all"` not supported; recommends are labels (kind/ref/reason/tier),
  never grants. approval_guidance is designer context, never an access grant.
- tools validated against the operator-supplied closed allowlist; manifest cannot
  reference a tool the operator never declared.

## Pass 3 — register/simplicity
- One parser, one registry, small dataclasses; ~200 lines. Registry is in-memory;
  durable Bot identity lives in CAPT aggregates, stated in the class docstring.

## Addendum — Skill-Workshop boundary note (2026-10-21, Kirk blanket go)

- Module docstring now states the boundary explicitly: persona templates
  are local, operator-installed manifests only; no remote marketplace
  fetch, no Skill-Workshop import path, and installing/enabling a persona
  never installs or enables skills (skill_packaging governs skills under
  its own consent rules). Docstring-only change; parser behavior unchanged.
