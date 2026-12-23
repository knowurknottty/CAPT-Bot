import pytest

_SKILL = """---
name: code-review
description: Review diffs for correctness and style.
allowed-tools: [read_file, run_shell]
---
# Code review

1. Read the diff.
2. Check style.
"""


def test_parse_skill_md():
    from capt_bot.skill_packaging import parse_skill_md
    draft = parse_skill_md(_SKILL, source="test")
    assert draft.name == "code-review"
    assert draft.allowed_tools == ("read_file", "run_shell")
    assert draft.instructions.startswith("# Code review")
    assert draft.source == "test"


def test_invalid_name_fails_loudly():
    from capt_bot.skill_packaging import parse_skill_md, SkillPackagingError
    bad = _SKILL.replace("name: code-review", "name: ../evil")
    with pytest.raises(SkillPackagingError):
        parse_skill_md(bad)


def test_discovery_is_best_effort_and_catalog_is_progressive(tmp_path):
    from capt_bot.skill_packaging import SkillPackager
    good = tmp_path / "code-review"
    good.mkdir()
    (good / "SKILL.md").write_text(_SKILL)
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "SKILL.md").write_text("not a manifest at all")
    packager = SkillPackager([str(tmp_path), "/nonexistent-dir"])
    catalog = packager.catalog()
    assert len(catalog) == 1
    assert catalog[0].startswith("code-review: ")
    # Full body only on demand.
    assert "Check style" in packager.load_skill("code-review").instructions


def test_effective_is_any_off_wins(tmp_path):
    from capt_bot.skill_packaging import SkillPackager
    good = tmp_path / "code-review"
    good.mkdir()
    (good / "SKILL.md").write_text(_SKILL)
    packager = SkillPackager([str(tmp_path)])
    assert packager.effective([]) and not packager.effective(["code-review"])


def test_staged_upload_requires_human_confirm():
    from capt_bot.skill_packaging import StagedUploads, SkillPackagingError
    uploads = StagedUploads()
    staged = uploads.stage_upload({"bundle/SKILL.md": _SKILL,
                                   "bundle/__MACOSX/junk": "x"})
    assert staged.preview()["name"] == "code-review"
    with pytest.raises(SkillPackagingError, match="human approver"):
        uploads.confirm_upload(staged.token, approver_kind="model")
    draft = uploads.confirm_upload(staged.token, approver_kind="human")
    # Confirm lands a draft payload — inert until the Skill Workshop's evidence
    # chain promotes it. Never active from here.
    assert draft.name == "code-review" and draft.source == "upload"


def test_staged_upload_rejects_unsafe_paths():
    from capt_bot.skill_packaging import StagedUploads, SkillPackagingError
    uploads = StagedUploads()
    with pytest.raises(SkillPackagingError, match="unsafe"):
        uploads.stage_upload({"../SKILL.md": _SKILL})
    with pytest.raises(SkillPackagingError, match="exactly one"):
        uploads.stage_upload({"a/SKILL.md": _SKILL, "b/SKILL.md": _SKILL})
