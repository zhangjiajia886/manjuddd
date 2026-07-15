"""分镜导演上下文（Storyboard Context）领域模型。

承载分镜表的导演语言表达：场次、镜头、景别、机位、运动、表演、构图、
光线、节奏与台词。Shot 是最小创作与重跑单元。

设计要点：
- Storyboard 是聚合根，内含 Scene 与 Shot。
- Shot index 在同一 Storyboard 内必须连续且唯一。
- 已锁定 Shot 不允许普通重跑覆盖 Prompt、图片或视频。
- 本模块不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4


class ShotSize(StrEnum):
    EXTREME_WIDE = "extreme_wide"
    WIDE = "wide"
    MEDIUM = "medium"
    CLOSE_UP = "close_up"
    EXTREME_CLOSE_UP = "extreme_close_up"


class CameraAngle(StrEnum):
    EYE_LEVEL = "eye_level"
    LOW_ANGLE = "low_angle"
    HIGH_ANGLE = "high_angle"
    OVER_SHOULDER = "over_shoulder"
    POV = "pov"


class CameraMovement(StrEnum):
    STATIC = "static"
    PUSH_IN = "push_in"
    PULL_OUT = "pull_out"
    PAN = "pan"
    TILT = "tilt"
    TRACKING = "tracking"
    HANDHELD = "handheld"


class StoryboardStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


@dataclass(frozen=True)
class CameraPlan:
    """机位计划值对象：景别、机位角度、镜头运动。"""

    shot_size: ShotSize
    camera_angle: CameraAngle = CameraAngle.EYE_LEVEL
    camera_movement: CameraMovement = CameraMovement.STATIC


@dataclass(frozen=True)
class PerformancePlan:
    """表演计划值对象：角色动作、表情、情绪与表演节奏。"""

    action: str = ""
    expression: str = ""
    emotion: str = ""


@dataclass(frozen=True)
class CompositionPlan:
    """构图计划值对象：主体位置与前中后景。"""

    subject_position: str = "center"
    foreground: str = ""
    background: str = ""


@dataclass(frozen=True)
class LightingPlan:
    """光线计划值对象：光线方向、色温、明暗氛围。"""

    key_light: str = ""
    color_temperature: str = ""
    mood: str = ""


@dataclass(frozen=True)
class RhythmPlan:
    """节奏计划值对象：镜头节奏类型、停留时长占比与剪辑点提示。

    用于在分镜阶段表达镜头的剪辑节奏意图，指导后续视频生成与合成的时长与切点。
    """

    pace: str = "medium"
    hold_ratio: float = 1.0
    cut_on: str = ""

    def __post_init__(self) -> None:
        if not 0.0 < self.hold_ratio <= 1.0:
            raise ValueError("RhythmPlan.hold_ratio must be within (0, 1]")


@dataclass(frozen=True)
class Scene:
    """场次实体：承载地点、时间、出场角色与戏剧目标。"""

    id: str
    index: int
    location: str
    time_of_day: str
    characters: tuple[str, ...] = ()
    dramatic_goal: str = ""


@dataclass
class Shot:
    """镜头实体：最小创作与重跑单元。

    锁定后不允许普通重跑覆盖 Prompt、图片或视频引用。
    """

    id: str
    scene_id: str
    shot_index: int
    duration_sec: float
    dramatic_purpose: str
    camera_plan: CameraPlan
    performance_plan: PerformancePlan = field(default_factory=PerformancePlan)
    composition_plan: CompositionPlan = field(default_factory=CompositionPlan)
    lighting_plan: LightingPlan = field(default_factory=LightingPlan)
    rhythm_plan: RhythmPlan = field(default_factory=RhythmPlan)
    location: str = ""
    character_ids: tuple[str, ...] = ()
    costumes: dict[str, str] = field(default_factory=dict)
    action_in: str = ""
    action_out: str = ""
    emotion_in: str = ""
    emotion_out: str = ""
    image_prompt: str = ""
    video_prompt: str = ""
    image_artifact_id: str | None = None
    video_artifact_id: str | None = None
    locked: bool = False

    def rewrite_prompt(self, image_prompt: str = "", video_prompt: str = "") -> None:
        if self.locked:
            raise ValueError("Locked shot cannot rewrite prompt")
        if image_prompt:
            self.image_prompt = image_prompt
        if video_prompt:
            self.video_prompt = video_prompt

    def attach_image(self, artifact_id: str) -> None:
        if self.locked:
            raise ValueError("Locked shot cannot overwrite image")
        self.image_artifact_id = artifact_id

    def attach_video(self, artifact_id: str) -> None:
        if self.locked:
            raise ValueError("Locked shot cannot overwrite video")
        self.video_artifact_id = artifact_id

    def lock(self) -> None:
        self.locked = True


@dataclass
class Storyboard:
    """分镜表聚合根：某一集的一个分镜版本。

    维护 Scene 与 Shot 集合，保证 Shot index 连续唯一，
    并约束总时长不超过平台时长上限。
    """

    id: str
    episode_id: str
    version: int = 1
    status: StoryboardStatus = StoryboardStatus.DRAFT
    scenes: list[Scene] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)

    @classmethod
    def create(cls, episode_id: str, version: int = 1) -> "Storyboard":
        return cls(id=str(uuid4()), episode_id=episode_id, version=version)

    def add_scene(
        self,
        location: str,
        time_of_day: str,
        characters: tuple[str, ...] = (),
        dramatic_goal: str = "",
    ) -> Scene:
        scene = Scene(
            id=str(uuid4()),
            index=len(self.scenes) + 1,
            location=location,
            time_of_day=time_of_day,
            characters=characters,
            dramatic_goal=dramatic_goal,
        )
        self.scenes.append(scene)
        return scene

    def add_shot(
        self,
        scene_id: str,
        duration_sec: float,
        dramatic_purpose: str,
        camera_plan: CameraPlan,
        **kwargs: object,
    ) -> Shot:
        shot = Shot(
            id=str(uuid4()),
            scene_id=scene_id,
            shot_index=len(self.shots) + 1,
            duration_sec=duration_sec,
            dramatic_purpose=dramatic_purpose,
            camera_plan=camera_plan,
            **kwargs,  # type: ignore[arg-type]
        )
        self.shots.append(shot)
        return shot

    def reorder_shots(self, ordered_shot_ids: list[str]) -> None:
        if sorted(ordered_shot_ids) != sorted(s.id for s in self.shots):
            raise ValueError("reorder_shots must include every shot exactly once")
        by_id = {s.id: s for s in self.shots}
        self.shots = [by_id[sid] for sid in ordered_shot_ids]
        for position, shot in enumerate(self.shots, start=1):
            shot.shot_index = position

    def total_duration_sec(self) -> float:
        return sum(shot.duration_sec for shot in self.shots)

    def ensure_within_duration(self, max_duration_sec: int) -> None:
        if self.total_duration_sec() > max_duration_sec:
            raise ValueError("Storyboard total duration exceeds platform limit")

    def lock_shot(self, shot_id: str) -> Shot:
        shot = self._shot(shot_id)
        shot.lock()
        return shot

    def approve(self) -> None:
        if not self.shots:
            raise ValueError("Cannot approve storyboard without shots")
        self.status = StoryboardStatus.APPROVED

    def _shot(self, shot_id: str) -> Shot:
        for shot in self.shots:
            if shot.id == shot_id:
                return shot
        raise ValueError("Shot not found")
