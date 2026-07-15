import pytest

from manju.domain.storyboard import (
    CameraPlan,
    ShotSize,
    Storyboard,
    StoryboardStatus,
)


def build_storyboard_with_two_shots() -> Storyboard:
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="雨夜巷口", time_of_day="night", characters=("female_lead",))
    sb.add_shot(
        scene_id=scene.id,
        duration_sec=4,
        dramatic_purpose="建立悬念",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
    )
    sb.add_shot(
        scene_id=scene.id,
        duration_sec=3,
        dramatic_purpose="角色反应",
        camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP),
    )
    return sb


def test_shot_index_is_continuous_and_unique() -> None:
    sb = build_storyboard_with_two_shots()
    assert [s.shot_index for s in sb.shots] == [1, 2]


def test_total_duration_within_platform_limit() -> None:
    sb = build_storyboard_with_two_shots()
    sb.ensure_within_duration(max_duration_sec=60)

    with pytest.raises(ValueError, match="exceeds platform limit"):
        sb.ensure_within_duration(max_duration_sec=5)


def test_locked_shot_cannot_be_overwritten() -> None:
    sb = build_storyboard_with_two_shots()
    shot = sb.shots[0]
    sb.lock_shot(shot.id)

    with pytest.raises(ValueError, match="Locked shot cannot rewrite prompt"):
        shot.rewrite_prompt(image_prompt="new prompt")
    with pytest.raises(ValueError, match="Locked shot cannot overwrite image"):
        shot.attach_image("artifact-1")


def test_reorder_shots_reassigns_index() -> None:
    sb = build_storyboard_with_two_shots()
    first, second = sb.shots[0].id, sb.shots[1].id
    sb.reorder_shots([second, first])

    assert sb.shots[0].id == second
    assert sb.shots[0].shot_index == 1
    assert sb.shots[1].shot_index == 2


def test_reorder_shots_must_include_every_shot() -> None:
    sb = build_storyboard_with_two_shots()
    with pytest.raises(ValueError, match="exactly once"):
        sb.reorder_shots([sb.shots[0].id])


def test_storyboard_can_be_approved() -> None:
    sb = build_storyboard_with_two_shots()
    sb.approve()
    assert sb.status == StoryboardStatus.APPROVED


def test_empty_storyboard_cannot_be_approved() -> None:
    sb = Storyboard.create(episode_id="ep-1")
    with pytest.raises(ValueError, match="without shots"):
        sb.approve()
