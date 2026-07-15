"""连续性治理领域模型（Continuity Context）。

对应实施计划第 28 节。AI 漫剧的质量失败多发生在镜头之间的不连续：角色变脸、
服装变化、场景漂移、光线跳变、动作接不上、情绪断裂、跳轴。本模块把连续性
表达为可检查的领域规则，产出 ContinuityReport，blocking 问题可阻断下游生成。

设计要点：
- 连续性检查是纯领域逻辑，输入为 Storyboard，输出为 ContinuityReport。
- 不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from manju.domain.storyboard import Storyboard


class ContinuitySeverity(StrEnum):
    """连续性问题严重度。"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    BLOCKING = "blocking"


class ContinuityIssueType(StrEnum):
    """连续性问题类型。"""

    CHARACTER = "character"
    COSTUME = "costume"
    LOCATION = "location"
    LIGHTING = "lighting"
    ACTION = "action"
    EMOTION = "emotion"
    CAMERA_AXIS = "camera_axis"


@dataclass(frozen=True)
class ContinuityIssue:
    """单条连续性问题。"""

    shot_id: str
    issue_type: ContinuityIssueType
    severity: ContinuitySeverity
    description: str
    suggested_fix: str = ""

    @property
    def blocking(self) -> bool:
        return self.severity == ContinuitySeverity.BLOCKING


@dataclass
class ContinuityReport:
    """连续性报告：汇总某个 Storyboard 的全部连续性问题。"""

    id: str
    storyboard_id: str
    issues: list[ContinuityIssue] = field(default_factory=list)

    @classmethod
    def create(cls, storyboard_id: str) -> "ContinuityReport":
        return cls(id=str(uuid4()), storyboard_id=storyboard_id)

    def add_issue(self, issue: ContinuityIssue) -> None:
        self.issues.append(issue)

    @property
    def passed(self) -> bool:
        """无任何问题即通过。"""
        return not self.issues

    @property
    def has_blocking(self) -> bool:
        """是否存在阻断下游生成的问题。"""
        return any(issue.blocking for issue in self.issues)

    def issues_of(self, issue_type: ContinuityIssueType) -> list[ContinuityIssue]:
        return [i for i in self.issues if i.issue_type == issue_type]


@dataclass(frozen=True)
class ContinuityContext:
    """连续性上下文值对象：喂给镜头生成的承接锚点。

    与作为检查产物的 ContinuityReport 不同，ContinuityContext 表达"从上一镜头
    承接而来、需要在本镜头保持一致"的连续性约束，供 ShotPrompt 组装生成上下文：
    - carried_action：需承接的上一镜头收尾动作。
    - carried_emotion：需承接的上一镜头收尾情绪。
    - location：当前所处地点，保证场景不漂移。
    - lighting：光线氛围，保证光照不跳变。
    """

    carried_action: str = ""
    carried_emotion: str = ""
    location: str = ""
    lighting: str = ""

    @classmethod
    def from_adjacent_shots(cls, previous, current) -> "ContinuityContext":  # noqa: ANN001
        """由相邻两个 Shot 推导承接上下文：取上一镜头收尾、当前镜头光线。"""
        return cls(
            carried_action=previous.action_out,
            carried_emotion=previous.emotion_out,
            lighting=current.lighting_plan.mood,
        )

    @property
    def is_empty(self) -> bool:
        return not (self.carried_action or self.carried_emotion or self.location or self.lighting)


@dataclass(frozen=True)
class ContinuityRuleSet:
    """连续性规则集合：控制启用哪些检查与严重度。

    require_emotion_chain：相邻镜头 emotion_out 必须承接下一镜头 emotion_in。
    require_action_chain：相邻镜头 action_out 必须承接下一镜头 action_in。
    require_location_chain：同一 Scene 内相邻镜头地点不应漂移。
    require_costume_chain：同一 Scene 内相邻镜头同角色服装不应变化。
    require_scene_location_anchor：每个镜头地点应锚定其所属 Scene 的权威地点。
    require_character_roster：每个镜头出场角色必须属于所属 Scene 的角色名册。
    action_break_is_blocking：动作断裂是否视为阻断级问题。
    costume_break_is_blocking：服装断裂是否视为阻断级问题。
    """

    require_action_chain: bool = True
    require_emotion_chain: bool = True
    require_location_chain: bool = True
    require_costume_chain: bool = True
    require_scene_location_anchor: bool = True
    require_character_roster: bool = True
    action_break_is_blocking: bool = False
    costume_break_is_blocking: bool = False


class ContinuityChecker:
    """连续性检查服务：对 Storyboard 逐镜头校验承接关系，产出报告。

    覆盖：动作承接、情绪承接两类相邻时序规则；同一 Scene 内的地点（LocationContinuity）
    与服装（CostumeContinuity）一致性；以及基于 Scene 资产的镜头级校验——镜头地点锚定
    所属 Scene 权威地点（SceneContinuity）、镜头出场角色须属于 Scene 角色名册
    （CharacterContinuity）。角色视觉身份锁定（跨 Character 聚合）属另一层关注点，不在此处。
    """

    def check(
        self,
        storyboard: Storyboard,
        rule_set: ContinuityRuleSet | None = None,
    ) -> ContinuityReport:
        rules = rule_set or ContinuityRuleSet()
        report = ContinuityReport.create(storyboard.id)
        scenes_by_id = {scene.id: scene for scene in storyboard.scenes}
        shots = storyboard.shots
        # 镜头级校验：地点锚定所属 Scene、出场角色属于 Scene 名册
        for shot in shots:
            scene = scenes_by_id.get(shot.scene_id)
            if scene is None:
                continue
            if rules.require_scene_location_anchor:
                self._check_scene_anchor(shot, scene, report)
            if rules.require_character_roster:
                self._check_character_roster(shot, scene, report)
        # 相邻镜头校验：动作/情绪承接，以及同场地点/服装一致性
        for previous, current in zip(shots, shots[1:]):
            if rules.require_action_chain:
                self._check_action(previous, current, rules, report)
            if rules.require_emotion_chain:
                self._check_emotion(previous, current, report)
            # 地点与服装连续性仅在同一 Scene 内校验，避免跨场景换景/换装误报
            if current.scene_id == previous.scene_id:
                if rules.require_location_chain:
                    self._check_location(previous, current, report)
                if rules.require_costume_chain:
                    self._check_costume(previous, current, rules, report)
        return report

    @staticmethod
    def _check_scene_anchor(shot, scene, report) -> None:  # noqa: ANN001
        # 仅当镜头与 Scene 都声明地点且不一致才报错，避免对未填写镜头误报
        if shot.location and scene.location and shot.location != scene.location:
            report.add_issue(
                ContinuityIssue(
                    shot_id=shot.id,
                    issue_type=ContinuityIssueType.LOCATION,
                    severity=ContinuitySeverity.HIGH,
                    description=(
                        f"Shot {shot.shot_index} 地点 '{shot.location}' "
                        f"未锚定所属场景权威地点 '{scene.location}'"
                    ),
                    suggested_fix=f"将镜头地点设为 '{scene.location}'",
                )
            )

    @staticmethod
    def _check_character_roster(shot, scene, report) -> None:  # noqa: ANN001
        # Scene 未声明名册时不约束；否则镜头出场角色必须是名册子集
        if not scene.characters:
            return
        roster = set(scene.characters)
        for character_id in shot.character_ids:
            if character_id not in roster:
                report.add_issue(
                    ContinuityIssue(
                        shot_id=shot.id,
                        issue_type=ContinuityIssueType.CHARACTER,
                        severity=ContinuitySeverity.HIGH,
                        description=(
                            f"Shot {shot.shot_index} 出场角色 {character_id} "
                            f"不在所属场景角色名册中"
                        ),
                        suggested_fix=f"将角色 {character_id} 加入场景名册，或从镜头移除",
                    )
                )

    @staticmethod
    def _check_action(previous, current, rules, report) -> None:  # noqa: ANN001
        # 仅当上一镜头声明了 action_out 时才要求承接，避免对未填写镜头误报
        if previous.action_out and current.action_in != previous.action_out:
            severity = (
                ContinuitySeverity.BLOCKING
                if rules.action_break_is_blocking
                else ContinuitySeverity.HIGH
            )
            report.add_issue(
                ContinuityIssue(
                    shot_id=current.id,
                    issue_type=ContinuityIssueType.ACTION,
                    severity=severity,
                    description=(
                        f"Shot {current.shot_index} action_in 未承接上一镜头 action_out"
                    ),
                    suggested_fix=f"将 action_in 设为 '{previous.action_out}'",
                )
            )

    @staticmethod
    def _check_emotion(previous, current, report) -> None:  # noqa: ANN001
        if previous.emotion_out and current.emotion_in != previous.emotion_out:
            report.add_issue(
                ContinuityIssue(
                    shot_id=current.id,
                    issue_type=ContinuityIssueType.EMOTION,
                    severity=ContinuitySeverity.MEDIUM,
                    description=(
                        f"Shot {current.shot_index} emotion_in 未承接上一镜头 emotion_out"
                    ),
                    suggested_fix=f"将 emotion_in 设为 '{previous.emotion_out}'",
                )
            )

    @staticmethod
    def _check_location(previous, current, report) -> None:  # noqa: ANN001
        # 仅当两镜头都声明地点且不同才报漂移，避免对未填写镜头误报
        if previous.location and current.location and current.location != previous.location:
            report.add_issue(
                ContinuityIssue(
                    shot_id=current.id,
                    issue_type=ContinuityIssueType.LOCATION,
                    severity=ContinuitySeverity.HIGH,
                    description=(
                        f"Shot {current.shot_index} 地点 '{current.location}' "
                        f"与同场上一镜头 '{previous.location}' 不一致"
                    ),
                    suggested_fix=f"将地点设为 '{previous.location}'",
                )
            )

    @staticmethod
    def _check_costume(previous, current, rules, report) -> None:  # noqa: ANN001
        severity = (
            ContinuitySeverity.BLOCKING
            if rules.costume_break_is_blocking
            else ContinuitySeverity.HIGH
        )
        # 对两镜头共同出场角色，逐一比对服装；仅在双方都声明且不同才报错
        for character_id, costume in current.costumes.items():
            prev_costume = previous.costumes.get(character_id)
            if prev_costume and costume and costume != prev_costume:
                report.add_issue(
                    ContinuityIssue(
                        shot_id=current.id,
                        issue_type=ContinuityIssueType.COSTUME,
                        severity=severity,
                        description=(
                            f"Shot {current.shot_index} 角色 {character_id} 服装 "
                            f"'{costume}' 与同场上一镜头 '{prev_costume}' 不一致"
                        ),
                        suggested_fix=f"将角色 {character_id} 服装设为 '{prev_costume}'",
                    )
                )
