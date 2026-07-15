import pytest

from manju.domain.story import (
    CreativeIntent,
    DramaticStructure,
    EpisodeScript,
    ScriptStatus,
    StructureBeat,
)


def build_intent() -> CreativeIntent:
    return CreativeIntent(
        genre="玄幻",
        selling_points=("逆袭", "热血"),
        target_audience="18-30 男性",
        tone="爽感",
        platform="douyin",
    )


def build_structure() -> DramaticStructure:
    return DramaticStructure(
        beats=(
            StructureBeat(index=1, name="开场", purpose="建立悬念", emotion="suspense"),
            StructureBeat(index=2, name="冲突", purpose="制造对立", emotion="anger"),
        ),
        hook="3 秒一个钩子",
    )


def test_creative_intent_requires_selling_points() -> None:
    with pytest.raises(ValueError, match="selling point"):
        CreativeIntent(
            genre="玄幻",
            selling_points=(),
            target_audience="x",
            tone="y",
            platform="douyin",
        )


def test_dramatic_structure_beat_index_must_be_continuous() -> None:
    with pytest.raises(ValueError, match="continuous"):
        DramaticStructure(
            beats=(StructureBeat(index=2, name="x", purpose="p", emotion="e"),),
            hook="h",
        )


def test_episode_script_add_beat_and_lock() -> None:
    script = EpisodeScript.create(
        episode_id="ep-1",
        creative_intent=build_intent(),
        structure=build_structure(),
    )

    beat = script.add_beat(summary="女主登场", emotion_in="calm", emotion_out="shock")
    beat.add_dialogue(character="female_lead", text="你终于来了。", emotion="suspense")

    assert beat.index == 1
    assert script.beats[0].dialogue_lines[0].text == "你终于来了。"

    script.lock()
    assert script.status == ScriptStatus.LOCKED

    with pytest.raises(ValueError, match="Locked script cannot add beat"):
        script.add_beat(summary="x", emotion_in="a", emotion_out="b")


def test_locked_script_without_beats_cannot_lock() -> None:
    script = EpisodeScript.create(
        episode_id="ep-1",
        creative_intent=build_intent(),
        structure=build_structure(),
    )
    with pytest.raises(ValueError, match="without beats"):
        script.lock()
