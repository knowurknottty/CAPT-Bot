import pytest

KNOWN = {"read_file", "write_file", "run_shell", "web_fetch"}

_MANIFEST = """---
id: research-lead
name: research-lead
team: lead
tools: [read_file, web_fetch]
default_permission_mode: interactive
approval_guidance: Prefer read-first investigation.
recommends:
  - kind: connector
    ref: github
    reason: repo access
    tier: core
version: "1.0"
---
You are a research lead. Investigate read-first.
"""


def _parse(text=_MANIFEST):
    from capt_bot.persona_templates import parse_persona_manifest
    return parse_persona_manifest(text, KNOWN, source="test")


def test_parse_valid_manifest():
    t = _parse()
    assert t.id == "research-lead" and t.team == "lead"
    assert t.tools == ("read_file", "web_fetch")
    assert t.system_prompt.startswith("You are a research lead")
    assert t.recommends[0].ref == "github" and t.recommends[0].tier == "core"


def test_missing_frontmatter_fails_loudly():
    from capt_bot.persona_templates import parse_persona_manifest, ManifestError
    with pytest.raises(ManifestError):
        parse_persona_manifest("no frontmatter here", KNOWN)


def test_bypass_modes_are_rejected_at_parse():
    from capt_bot.persona_templates import parse_persona_manifest, ManifestError
    bad = _MANIFEST.replace("default_permission_mode: interactive",
                            "default_permission_mode: bypass-approvals")
    with pytest.raises(ManifestError, match="no cognition-only meaning"):
        parse_persona_manifest(bad, KNOWN)


def test_unknown_tools_rejected_against_closed_allowlist():
    from capt_bot.persona_templates import parse_persona_manifest, ManifestError
    bad = _MANIFEST.replace("tools: [read_file, web_fetch]", "tools: [run_shell, nuke_db]")
    with pytest.raises(ManifestError, match="closed allowlist"):
        parse_persona_manifest(bad, KNOWN)


def test_registry_install_lands_disabled_pending_consent(tmp_path):
    from capt_bot.persona_templates import PersonaTemplateRegistry
    (tmp_path / "manifest.md").write_text(_MANIFEST)
    reg = PersonaTemplateRegistry(KNOWN)
    t = reg.install_from_dir(str(tmp_path))
    states = reg.states()[t.id]
    assert states["enabled"] is False and states["surfaced"] is False
    summary = reg.consent_summary(t.id)
    assert summary["tools"] == ["read_file", "web_fetch"]
    reg.set_enabled(t.id, True)
    assert reg.states()[t.id]["surfaced"] is True


def test_capability_growth_forces_reconsent(tmp_path):
    from capt_bot.persona_templates import PersonaTemplateRegistry
    (tmp_path / "manifest.md").write_text(_MANIFEST)
    reg = PersonaTemplateRegistry(KNOWN)
    t = reg.install_from_dir(str(tmp_path))
    reg.set_enabled(t.id, True)
    grown = _MANIFEST.replace("tools: [read_file, web_fetch]",
                              "tools: [read_file, web_fetch, run_shell]")
    (tmp_path / "manifest.md").write_text(grown)
    reg.install_from_dir(str(tmp_path))
    assert reg.states()[t.id]["enabled"] is False


def test_approval_guidance_is_designer_context_not_a_grant():
    t = _parse()
    assert t.approval_guidance == "Prefer read-first investigation."
    # Guidance carries no mode/tool authority: team stays staffing-only.
    assert t.team == "lead"
