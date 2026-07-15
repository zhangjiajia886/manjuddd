"""§21 分镜族(Storyboard)与角色(Character)持久化往返测试。

路径 Y:scenes/shots 及各 plan 值对象、profile/visual_bible/voice_profile 值对象与
reference_assets/costumes 子项随聚合 JSON 整存。
验证显式列 + 子项整存的存取往返、子实体/值对象完整重建、upsert 更新。
"""
from manju.domain.character import (
    Character,
    CharacterProfile,
    CharacterRole,
    CharacterVisualBible,
    Costume,
    VisualIdentityStatus,
    VoiceProfile,
)
from manju.domain.storyboard import (
    CameraAngle,
    CameraMovement,
    CameraPlan,
    CompositionPlan,
    LightingPlan,
    PerformancePlan,
    RhythmPlan,
    ShotSize,
    Storyboard,
    StoryboardStatus,
)
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


# --- Storyboard -------------------------------------------------------------

def test_storyboard_round_trip_with_scenes_and_shots() -> None:
    uow = build_uow()
    sb = Storyboard.create(episode_id="ep-1", version=2)
    scene = sb.add_scene(
        location="末世废墟",
        time_of_day="黄昏",
        characters=("c-1", "c-2"),
        dramatic_goal="主角登场",
    )
    sb.add_shot(
        scene_id=scene.id,
        duration_sec=3.5,
        dramatic_purpose="建立空间",
        camera_plan=CameraPlan(
            shot_size=ShotSize.WIDE,
            camera_angle=CameraAngle.LOW_ANGLE,
            camera_movement=CameraMovement.PUSH_IN,
        ),
        performance_plan=PerformancePlan(action="缓步走入", expression="冷峻", emotion="警惕"),
        composition_plan=CompositionPlan(subject_position="left", foreground="碎石"),
        lighting_plan=LightingPlan(key_light="侧逆光", color_temperature="暖", mood="压抑"),
        image_prompt="废墟全景",
    )
    with uow:
        uow.storyboards.add(sb)
        uow.commit()
    with uow:
        got = uow.storyboards.get(sb.id)
        assert got is not None
        assert got.episode_id == "ep-1"
        assert got.version == 2
        assert got.status == StoryboardStatus.DRAFT
        assert len(got.scenes) == 1
        gs = got.scenes[0]
        assert gs.location == "末世废墟"
        assert gs.characters == ("c-1", "c-2")
        assert gs.dramatic_goal == "主角登场"
        assert len(got.shots) == 1
        shot = got.shots[0]
        assert shot.scene_id == scene.id
        assert shot.shot_index == 1
        assert shot.duration_sec == 3.5
        assert shot.camera_plan.shot_size == ShotSize.WIDE
        assert shot.camera_plan.camera_angle == CameraAngle.LOW_ANGLE
        assert shot.camera_plan.camera_movement == CameraMovement.PUSH_IN
        assert shot.performance_plan.action == "缓步走入"
        assert shot.performance_plan.emotion == "警惕"
        assert shot.composition_plan.subject_position == "left"
        assert shot.composition_plan.foreground == "碎石"
        assert shot.lighting_plan.key_light == "侧逆光"
        assert shot.lighting_plan.mood == "压抑"
        assert shot.image_prompt == "废墟全景"
        assert shot.locked is False


def test_storyboard_upsert_and_find_by_shot() -> None:
    uow = build_uow()
    sb = Storyboard.create(episode_id="ep-2")
    scene = sb.add_scene(location="教室", time_of_day="白天")
    shot = sb.add_shot(
        scene_id=scene.id, duration_sec=2.0, dramatic_purpose="对话",
        camera_plan=CameraPlan(shot_size=ShotSize.MEDIUM),
    )
    with uow:
        uow.storyboards.add(sb)
        uow.commit()
    # 锁定该 shot 后再次保存,验证 upsert
    shot.lock()
    with uow:
        uow.storyboards.add(sb)
        uow.commit()
    with uow:
        found = uow.storyboards.find_by_shot(shot.id)
        assert found is not None
        loaded_sb, loaded_shot = found
        assert loaded_sb.id == sb.id
        assert loaded_shot.locked is True
        assert uow.storyboards.find_by_shot("missing") is None


def test_storyboard_list_all() -> None:
    uow = build_uow()
    sb1 = Storyboard.create(episode_id="ep-a")
    sb2 = Storyboard.create(episode_id="ep-b")
    with uow:
        uow.storyboards.add(sb1)
        uow.storyboards.add(sb2)
        uow.commit()
    with uow:
        all_sb = uow.storyboards.list_all()
        assert {s.id for s in all_sb} == {sb1.id, sb2.id}


def test_shot_all_nondefault_fields_round_trip() -> None:
    """全字段非默认值往返:锁死 Shot 易遗漏字段的序列化映射回归。

    action_in/out、emotion_in/out、video_prompt、image/video_artifact_id 这些字段
    在其它测试里取默认空值,无法暴露映射遗漏。此处全部赋非默认值,确保任何一处
    映射缺失都会被捕获(对应此前 knowledge_sources 静默丢字段同类风险)。
    """
    uow = build_uow()
    sb = Storyboard.create(episode_id="ep-full")
    scene = sb.add_scene(location="天台", time_of_day="夜晚")
    sb.add_shot(
        scene_id=scene.id,
        duration_sec=4.2,
        dramatic_purpose="情绪爆发",
        camera_plan=CameraPlan(shot_size=ShotSize.CLOSE_UP),
        action_in="转身",
        action_out="掩面",
        emotion_in="平静",
        emotion_out="崩溃",
        image_prompt="特写泪眼",
        video_prompt="缓慢推近的特写",
        image_artifact_id="img-art-1",
        video_artifact_id="vid-art-1",
        rhythm_plan=RhythmPlan(pace="slow", hold_ratio=0.6, cut_on="action"),
        location="天台",
        character_ids=("c-1", "c-2"),
        costumes={"c-1": "风衣", "c-2": "制服"},
    )
    with uow:
        uow.storyboards.add(sb)
        uow.commit()
    with uow:
        got = uow.storyboards.get(sb.id)
        shot = got.shots[0]
        assert shot.action_in == "转身"
        assert shot.action_out == "掩面"
        assert shot.emotion_in == "平静"
        assert shot.emotion_out == "崩溃"
        assert shot.image_prompt == "特写泪眼"
        assert shot.video_prompt == "缓慢推近的特写"
        assert shot.image_artifact_id == "img-art-1"
        assert shot.video_artifact_id == "vid-art-1"
        assert shot.camera_plan.shot_size == ShotSize.CLOSE_UP
        assert shot.rhythm_plan.pace == "slow"
        assert shot.rhythm_plan.hold_ratio == 0.6
        assert shot.rhythm_plan.cut_on == "action"
        assert shot.location == "天台"
        assert shot.character_ids == ("c-1", "c-2")
        assert shot.costumes == {"c-1": "风衣", "c-2": "制服"}


# --- Character --------------------------------------------------------------

def test_character_round_trip_full_identity() -> None:
    uow = build_uow()
    ch = Character.create(project_id="p-1", name="林夏", role=CharacterRole.PROTAGONIST)
    ch.set_profile(CharacterProfile(
        personality="坚毅", appearance="短发利落", age_range="20-25", background="孤儿"
    ))
    ch.set_visual_bible(CharacterVisualBible(
        face_anchor="anchor-1", hair="黑色短发", body_type="纤细",
        visual_keywords=("冷色调", "锐利眼神"),
    ))
    ch.set_voice_profile(VoiceProfile(timbre="清亮", speed="fast", language="zh"))
    ch.add_costume(Costume(name="战斗服", description="深灰夹克", scene_scope="动作戏"))
    ch.add_reference_asset(artifact_id="art-1", description="正面参考")
    ch.lock_visual_identity()
    with uow:
        uow.characters.add(ch)
        uow.commit()
    with uow:
        got = uow.characters.get(ch.id)
        assert got is not None
        assert got.name == "林夏"
        assert got.role == CharacterRole.PROTAGONIST
        assert got.visual_identity_status == VisualIdentityStatus.LOCKED
        assert got.profile.personality == "坚毅"
        assert got.profile.age_range == "20-25"
        assert got.visual_bible.face_anchor == "anchor-1"
        assert got.visual_bible.visual_keywords == ("冷色调", "锐利眼神")
        assert got.voice_profile.timbre == "清亮"
        assert got.voice_profile.speed == "fast"
        assert len(got.costumes) == 1
        assert got.costumes[0].name == "战斗服"
        assert got.costumes[0].scene_scope == "动作戏"
        assert len(got.reference_assets) == 1
        assert got.reference_assets[0].artifact_id == "art-1"
        assert got.reference_assets[0].character_id == ch.id


def test_character_minimal_round_trip() -> None:
    """无 profile/bible/voice 的最小角色,空值对象应正确还原为 None。"""
    uow = build_uow()
    ch = Character.create(project_id="p-2", name="路人甲", role=CharacterRole.EXTRA)
    with uow:
        uow.characters.add(ch)
        uow.commit()
    with uow:
        got = uow.characters.get(ch.id)
        assert got.profile is None
        assert got.visual_bible is None
        assert got.voice_profile is None
        assert got.reference_assets == []
        assert got.costumes == []
        assert got.visual_identity_status == VisualIdentityStatus.DRAFT


def test_character_list_for_project() -> None:
    uow = build_uow()
    c1 = Character.create(project_id="proj-X", name="A", role=CharacterRole.SUPPORTING)
    c2 = Character.create(project_id="proj-X", name="B", role=CharacterRole.SUPPORTING)
    c3 = Character.create(project_id="proj-Y", name="C", role=CharacterRole.SUPPORTING)
    with uow:
        uow.characters.add(c1)
        uow.characters.add(c2)
        uow.characters.add(c3)
        uow.commit()
    with uow:
        rows = uow.characters.list_for_project("proj-X")
        assert {c.id for c in rows} == {c1.id, c2.id}


def test_character_get_missing() -> None:
    uow = build_uow()
    with uow:
        assert uow.characters.get("nope") is None
