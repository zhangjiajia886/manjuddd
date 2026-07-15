import pytest

from manju.domain.character import (
    Character,
    CharacterProfile,
    CharacterReferenceAsset,
    CharacterRole,
    CharacterVisualBible,
    Costume,
    VisualIdentityStatus,
    VoiceProfile,
)


def _protagonist() -> Character:
    return Character.create(
        project_id="project-1", name="林天", role=CharacterRole.PROTAGONIST
    )


def _visual_bible() -> CharacterVisualBible:
    return CharacterVisualBible(
        face_anchor="剑眉星目", hair="黑色短发", body_type="瘦高",
        visual_keywords=("冷峻", "少年感"),
    )


def test_create_character_defaults_to_draft() -> None:
    character = _protagonist()
    assert character.is_protagonist is True
    assert character.visual_identity_status == VisualIdentityStatus.DRAFT
    assert character.has_visual_bible is False


def test_profile_requires_personality_and_appearance() -> None:
    with pytest.raises(ValueError, match="personality is required"):
        CharacterProfile(personality="", appearance="高")
    with pytest.raises(ValueError, match="appearance is required"):
        CharacterProfile(personality="冷静", appearance="")


def test_visual_bible_requires_face_anchor() -> None:
    with pytest.raises(ValueError, match="face_anchor is required"):
        CharacterVisualBible(face_anchor="", hair="x", body_type="y")


def test_reference_asset_must_reference_artifact() -> None:
    with pytest.raises(ValueError, match="must reference an Artifact"):
        CharacterReferenceAsset.create(character_id="c-1", artifact_id="")


def test_protagonist_without_visual_bible_cannot_enter_shot_prompt() -> None:
    character = _protagonist()
    with pytest.raises(ValueError, match="must have a CharacterVisualBible"):
        character.ensure_ready_for_shot_prompt()


def test_protagonist_with_visual_bible_passes_shot_prompt_gate() -> None:
    character = _protagonist()
    character.set_visual_bible(_visual_bible())
    character.ensure_ready_for_shot_prompt()  # 不抛异常即通过


def test_supporting_character_without_bible_can_enter_shot_prompt() -> None:
    character = Character.create(
        project_id="project-1", name="路人甲", role=CharacterRole.SUPPORTING
    )
    character.ensure_ready_for_shot_prompt()  # 配角不强制视觉圣经


def test_lock_visual_identity_requires_bible_and_reference() -> None:
    character = _protagonist()
    with pytest.raises(ValueError, match="without a CharacterVisualBible"):
        character.lock_visual_identity()

    character.set_visual_bible(_visual_bible())
    with pytest.raises(ValueError, match="without a reference asset"):
        character.lock_visual_identity()

    character.add_reference_asset(artifact_id="artifact-1")
    character.lock_visual_identity()
    assert character.is_visual_identity_locked is True


def test_locked_visual_identity_cannot_be_modified() -> None:
    character = _protagonist()
    character.set_visual_bible(_visual_bible())
    character.add_reference_asset(artifact_id="artifact-1")
    character.lock_visual_identity()

    with pytest.raises(ValueError, match="Locked visual identity"):
        character.set_visual_bible(_visual_bible())
    with pytest.raises(ValueError, match="Locked visual identity"):
        character.add_reference_asset(artifact_id="artifact-2")


def test_add_costume_and_voice_profile() -> None:
    character = _protagonist()
    character.add_costume(Costume(name="校服", description="蓝白校服"))
    character.set_voice_profile(VoiceProfile(timbre="少年音", speed="fast"))

    assert character.costumes[0].name == "校服"
    assert character.voice_profile.timbre == "少年音"


def test_costume_requires_name() -> None:
    with pytest.raises(ValueError, match="Costume.name is required"):
        Costume(name="", description="x")


def test_voice_profile_requires_timbre() -> None:
    with pytest.raises(ValueError, match="timbre is required"):
        VoiceProfile(timbre="")
