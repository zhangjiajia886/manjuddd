import re

from manju.application.agent_orchestration.types import (
    HermesIntent,
    ResolvedEntities,
)

_SHOT_PATTERNS = (
    re.compile(r"第\s*(\d+)\s*镜"),
    re.compile(r"shot[\s_-]*(\d+)", re.IGNORECASE),
)
_EPISODE_PATTERNS = (
    re.compile(r"第\s*(\d+)\s*集"),
    re.compile(r"episode[\s_-]*(\d+)", re.IGNORECASE),
)

_RERUN_SHOT_KEYWORDS = ("脸崩", "重画", "重跑", "重新生成", "rerun")
_IMAGE_KEYWORDS = ("脸", "图", "画", "image")


class IntentClassifier:
    def classify(self, user_input: str) -> HermesIntent:
        text = user_input.lower()
        has_shot = any(pattern.search(user_input) for pattern in _SHOT_PATTERNS)
        is_rerun = any(keyword.lower() in text for keyword in _RERUN_SHOT_KEYWORDS)
        is_image = any(keyword.lower() in text for keyword in _IMAGE_KEYWORDS)

        if is_rerun and has_shot and is_image:
            return HermesIntent.RERUN_SHOT_IMAGE
        if is_rerun:
            return HermesIntent.RERUN_STAGE
        if any(keyword in text for keyword in ("新建项目", "创建项目", "create project")):
            return HermesIntent.CREATE_PROJECT
        if any(keyword in text for keyword in ("剧本", "台词", "script")):
            return HermesIntent.GENERATE_SCRIPT
        if any(keyword in text for keyword in ("审批", "通过", "approve")):
            return HermesIntent.APPROVE_ARTIFACT
        if any(keyword in text for keyword in ("比较模型", "对比模型", "compare model")):
            return HermesIntent.COMPARE_MODEL
        return HermesIntent.UNKNOWN


class EntityResolver:
    def resolve(
        self,
        user_input: str,
        context: dict[str, object] | None = None,
    ) -> ResolvedEntities:
        context = context or {}
        shot_number = self._extract(user_input, _SHOT_PATTERNS)
        episode_number = self._extract(user_input, _EPISODE_PATTERNS)

        return ResolvedEntities(
            project_id=context.get("project_id"),
            episode_id=context.get("episode_id")
            or (f"episode-{episode_number}" if episode_number else None),
            shot_id=context.get("shot_id") or (f"shot-{shot_number}" if shot_number else None),
            artifact_id=context.get("artifact_id"),
            stage_name=context.get("stage_name"),
        )

    def _extract(self, user_input: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
        for pattern in patterns:
            match = pattern.search(user_input)
            if match:
                return match.group(1)
        return None
