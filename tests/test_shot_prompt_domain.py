import pytest

from manju.domain.character import (
    Character,
    CharacterRole,
    CharacterVisualBible,
    Costume,
)
from manju.domain.continuity import ContinuityContext
from manju.domain.shot_prompt import ShotPrompt, ShotPromptBuilder


def _protagonist_with_bible() -> Character:
    character = Character.create(
        project_id="project-1", name="林天", role=CharacterRole.PROTAGONIST
    )
    character.set_visual_bible(
        CharacterVisualBible(
            face_anchor="剑眉星目", hair="黑色短发", body_type="瘦高",
            visual_keywords=("冷峻",),
        )
    )
    return character


def test_shot_prompt_requires_shot_id_and_base_prompt() -> None:
    with pytest.raises(ValueError, match="shot_id is required"):
        ShotPrompt(shot_id="", base_prompt="x")
    with pytest.raises(ValueError, match="base_prompt is required"):
        ShotPrompt(shot_id="shot-1", base_prompt="")


def test_builder_attaches_visual_bible_for_protagonist() -> None:
    character = _protagonist_with_bible()
    builder = ShotPromptBuilder()

    prompt = builder.build(
        shot_id="shot-1", base_prompt="林天站在天台", character=character
    )

    assert prompt.visual_bible is character.visual_bible
    keywords = prompt.render_keywords()
    assert "剑眉星目" in keywords
    assert "冷峻" in keywords


def test_builder_rejects_protagonist_without_bible() -> None:
    character = Character.create(
        project_id="project-1", name="林天", role=CharacterRole.PROTAGONIST
    )
    builder = ShotPromptBuilder()

    with pytest.raises(ValueError, match="must have a CharacterVisualBible"):
        builder.build(shot_id="shot-1", base_prompt="x", character=character)


def test_builder_includes_registered_reference_assets() -> None:
    character = _protagonist_with_bible()
    asset = character.add_reference_asset(artifact_id="artifact-1")
    builder = ShotPromptBuilder()

    prompt = builder.build(
        shot_id="shot-1", base_prompt="x", character=character,
        reference_assets=(asset,),
    )

    assert prompt.has_reference is True
    assert prompt.reference_asset_ids == (asset.id,)


def test_builder_rejects_unregistered_reference_asset() -> None:
    character = _protagonist_with_bible()
    other = Character.create(project_id="project-1", name="别人")
    foreign_asset = other.add_reference_asset(artifact_id="artifact-9")
    builder = ShotPromptBuilder()

    with pytest.raises(ValueError, match="registered CharacterReferenceAsset"):
        builder.build(
            shot_id="shot-1", base_prompt="x", character=character,
            reference_assets=(foreign_asset,),
        )


def test_builder_includes_costume_and_continuity_keywords() -> None:
    character = _protagonist_with_bible()
    builder = ShotPromptBuilder()
    continuity = ContinuityContext(carried_action="握紧拳头", lighting="冷蓝夜色")

    prompt = builder.build(
        shot_id="shot-1", base_prompt="x", character=character,
        costumes=(Costume(name="黑色风衣", description="长款"),),
        continuity=continuity,
    )

    keywords = prompt.render_keywords()
    assert "黑色风衣" in keywords
    assert "握紧拳头" in keywords
    assert "冷蓝夜色" in keywords


def test_continuity_context_from_adjacent_shots() -> None:
    from manju.domain.storyboard import CameraPlan, ShotSize, Storyboard, LightingPlan

    sb = Storyboard.create(episode_id="episode-1")
    scene = sb.add_scene(location="天台", time_of_day="夜")
    prev = sb.add_shot(
        scene_id=scene.id, duration_sec=3, dramatic_purpose="对峙",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM), action_out="举枪",
        emotion_out="紧张",
    )
    curr = sb.add_shot(
        scene_id=scene.id, duration_sec=3, dramatic_purpose="反击",
        camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP),
        lighting_plan=LightingPlan(mood="高对比"),
    )

    ctx = ContinuityContext.from_adjacent_shots(prev, curr)

    assert ctx.carried_action == "举枪"
    assert ctx.carried_emotion == "紧张"
    assert ctx.lighting == "高对比"
    assert ctx.is_empty is False


def test_continuity_context_empty_detection() -> None:
    assert ContinuityContext().is_empty is True
