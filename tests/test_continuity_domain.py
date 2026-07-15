"""连续性治理测试：动作/情绪承接检查与 ContinuityReport。"""
from manju.domain.continuity import (
    ContinuityChecker,
    ContinuityIssueType,
    ContinuityRuleSet,
)
from manju.domain.storyboard import CameraPlan, Scene, ShotSize, Storyboard


def _storyboard() -> Storyboard:
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="雨夜巷口", time_of_day="night")
    sb.add_shot(
        scene_id=scene.id, duration_sec=4, dramatic_purpose="建立",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
        action_out="女主转身离开", emotion_out="suspense",
    )
    sb.add_shot(
        scene_id=scene.id, duration_sec=3, dramatic_purpose="承接",
        camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP),
        action_in="女主转身离开", emotion_in="suspense",
    )
    return sb


def test_continuous_storyboard_passes() -> None:
    report = ContinuityChecker().check(_storyboard())
    assert report.passed is True
    assert report.has_blocking is False


def test_action_break_detected() -> None:
    sb = _storyboard()
    sb.shots[1].action_in = "完全无关的动作"

    report = ContinuityChecker().check(sb)

    assert report.passed is False
    action_issues = report.issues_of(ContinuityIssueType.ACTION)
    assert len(action_issues) == 1
    assert action_issues[0].shot_id == sb.shots[1].id


def test_emotion_break_detected() -> None:
    sb = _storyboard()
    sb.shots[1].emotion_in = "joy"

    report = ContinuityChecker().check(sb)

    emotion_issues = report.issues_of(ContinuityIssueType.EMOTION)
    assert len(emotion_issues) == 1


def test_action_break_can_be_blocking() -> None:
    sb = _storyboard()
    sb.shots[1].action_in = "断裂"

    report = ContinuityChecker().check(
        sb, ContinuityRuleSet(action_break_is_blocking=True)
    )

    assert report.has_blocking is True


def test_missing_action_out_does_not_false_positive() -> None:
    sb = _storyboard()
    sb.shots[0].action_out = ""  # 上一镜头未声明承接，不应报错
    sb.shots[1].action_in = "任意"

    report = ContinuityChecker().check(sb)

    assert report.issues_of(ContinuityIssueType.ACTION) == []


def test_disabled_rules_skip_checks() -> None:
    sb = _storyboard()
    sb.shots[1].action_in = "断裂"
    sb.shots[1].emotion_in = "joy"

    report = ContinuityChecker().check(
        sb,
        ContinuityRuleSet(require_action_chain=False, require_emotion_chain=False),
    )

    assert report.passed is True


def _same_scene_storyboard() -> Storyboard:
    """同一 Scene 内两镜头，带地点与服装锚点，用于地点/服装连续性测试。"""
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(location="教室", time_of_day="day")
    sb.add_shot(
        scene_id=scene.id, duration_sec=4, dramatic_purpose="建立",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
        location="教室", character_ids=("c-1",), costumes={"c-1": "校服"},
    )
    sb.add_shot(
        scene_id=scene.id, duration_sec=3, dramatic_purpose="承接",
        camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP),
        location="教室", character_ids=("c-1",), costumes={"c-1": "校服"},
    )
    return sb


def test_location_continuity_passes_when_consistent() -> None:
    report = ContinuityChecker().check(_same_scene_storyboard())
    assert report.issues_of(ContinuityIssueType.LOCATION) == []


def test_location_drift_detected_within_scene() -> None:
    sb = _same_scene_storyboard()
    sb.shots[1].location = "操场"

    # 禁用 scene_anchor 以隔离测试「同场相邻镜头地点漂移」规则
    report = ContinuityChecker().check(
        sb, ContinuityRuleSet(require_scene_location_anchor=False)
    )

    location_issues = report.issues_of(ContinuityIssueType.LOCATION)
    assert len(location_issues) == 1
    assert location_issues[0].shot_id == sb.shots[1].id


def test_costume_continuity_passes_when_consistent() -> None:
    report = ContinuityChecker().check(_same_scene_storyboard())
    assert report.issues_of(ContinuityIssueType.COSTUME) == []


def test_costume_break_detected_within_scene() -> None:
    sb = _same_scene_storyboard()
    sb.shots[1].costumes = {"c-1": "便装"}

    report = ContinuityChecker().check(sb)

    costume_issues = report.issues_of(ContinuityIssueType.COSTUME)
    assert len(costume_issues) == 1
    assert costume_issues[0].shot_id == sb.shots[1].id


def test_costume_break_can_be_blocking() -> None:
    sb = _same_scene_storyboard()
    sb.shots[1].costumes = {"c-1": "便装"}

    report = ContinuityChecker().check(sb, ContinuityRuleSet(costume_break_is_blocking=True))

    assert report.has_blocking is True


def test_costume_break_across_scenes_not_flagged() -> None:
    """跨 Scene 换装是合理的，不应报错。"""
    sb = _same_scene_storyboard()
    scene2 = sb.add_scene(location="家中", time_of_day="night")
    sb.add_shot(
        scene_id=scene2.id, duration_sec=3, dramatic_purpose="转场",
        camera_plan=CameraPlan(shot_size=ShotSize.WIDE),
        location="家中", character_ids=("c-1",), costumes={"c-1": "睡衣"},
    )

    report = ContinuityChecker().check(sb)

    assert report.issues_of(ContinuityIssueType.COSTUME) == []
    assert report.issues_of(ContinuityIssueType.LOCATION) == []


def test_location_and_costume_checks_can_be_disabled() -> None:
    sb = _same_scene_storyboard()
    sb.shots[1].location = "操场"
    sb.shots[1].costumes = {"c-1": "便装"}

    report = ContinuityChecker().check(
        sb,
        ContinuityRuleSet(
            require_location_chain=False,
            require_costume_chain=False,
            require_scene_location_anchor=False,
        ),
    )

    assert report.issues_of(ContinuityIssueType.LOCATION) == []
    assert report.issues_of(ContinuityIssueType.COSTUME) == []


# --- SceneContinuity / CharacterContinuity（基于 Scene 资产的镜头级校验） ---------

def _roster_storyboard() -> Storyboard:
    """带角色名册的场景：Scene 权威地点=咖啡馆，名册=(c-1, c-2)。"""
    sb = Storyboard.create(episode_id="ep-1")
    scene = sb.add_scene(
        location="咖啡馆", time_of_day="day", characters=("c-1", "c-2"),
    )
    sb.add_shot(
        scene_id=scene.id, duration_sec=4, dramatic_purpose="对话",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
        location="咖啡馆", character_ids=("c-1",),
    )
    return sb


def test_scene_anchor_passes_when_shot_matches_scene_location() -> None:
    report = ContinuityChecker().check(_roster_storyboard())
    assert report.issues_of(ContinuityIssueType.LOCATION) == []


def test_scene_anchor_detected_when_shot_location_off_scene() -> None:
    sb = _roster_storyboard()
    sb.shots[0].location = "天台"  # 偏离所属场景权威地点

    report = ContinuityChecker().check(sb)

    location_issues = report.issues_of(ContinuityIssueType.LOCATION)
    assert len(location_issues) == 1
    assert "未锚定" in location_issues[0].description


def test_scene_anchor_can_be_disabled() -> None:
    sb = _roster_storyboard()
    sb.shots[0].location = "天台"

    report = ContinuityChecker().check(
        sb, ContinuityRuleSet(require_scene_location_anchor=False)
    )

    assert report.issues_of(ContinuityIssueType.LOCATION) == []


def test_character_roster_passes_when_subset() -> None:
    report = ContinuityChecker().check(_roster_storyboard())
    assert report.issues_of(ContinuityIssueType.CHARACTER) == []


def test_character_roster_detected_for_unlisted_character() -> None:
    sb = _roster_storyboard()
    sb.shots[0].character_ids = ("c-1", "c-99")  # c-99 不在名册

    report = ContinuityChecker().check(sb)

    character_issues = report.issues_of(ContinuityIssueType.CHARACTER)
    assert len(character_issues) == 1
    assert "c-99" in character_issues[0].description


def test_character_roster_not_enforced_when_scene_has_no_roster() -> None:
    sb = _roster_storyboard()
    # 清空 Scene 名册：不约束出场角色
    sb.scenes[0] = Scene(
        id=sb.scenes[0].id, index=sb.scenes[0].index,
        location=sb.scenes[0].location, time_of_day=sb.scenes[0].time_of_day,
        characters=(),
    )
    sb.shots[0].character_ids = ("c-99",)

    report = ContinuityChecker().check(sb)

    assert report.issues_of(ContinuityIssueType.CHARACTER) == []


def test_character_roster_can_be_disabled() -> None:
    sb = _roster_storyboard()
    sb.shots[0].character_ids = ("c-99",)

    report = ContinuityChecker().check(
        sb, ContinuityRuleSet(require_character_roster=False)
    )

    assert report.issues_of(ContinuityIssueType.CHARACTER) == []
