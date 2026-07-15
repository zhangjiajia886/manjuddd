"""SceneAsset 聚合：项目级可复用的场景实体。

对应 `0714学完漫剧后的首次设计.md` 第 2.5 节。与 ``storyboard.py`` 内的
``Scene``（分镜内的镜头分组场次）不同，本聚合是**从小说提取、项目级可复用**的
场景资产：持有场景设定、关联的场景 prompt（SCENE 类 PromptAsset）与生成的场景图产物。

命名用 ``SceneAsset`` 以彻底消除与 ``storyboard.Scene`` 的歧义。

本模块只表达领域概念与不变量，不依赖框架、ORM 或模型 SDK。
"""
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4


@dataclass
class SceneAsset:
    """场景资产聚合根：一个可被多个分镜复用的场景实体。"""

    id: str
    project_id: str
    name: str
    description: str = ""
    prompt_asset_id: str | None = None      # 关联的 SCENE 类 PromptAsset（逻辑身份）
    image_artifact_id: str | None = None    # 生成的场景图产物
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("SceneAsset.name is required")
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        project_id: str,
        name: str,
        description: str = "",
    ) -> "SceneAsset":
        if not project_id:
            raise ValueError("SceneAsset.project_id is required")
        return cls(
            id=str(uuid4()),
            project_id=project_id,
            name=name,
            description=description,
        )

    def attach_prompt(self, prompt_asset_id: str) -> None:
        """关联场景 prompt 实体（记录其逻辑身份）。"""
        if not prompt_asset_id:
            raise ValueError("prompt_asset_id is required")
        self.prompt_asset_id = prompt_asset_id

    def attach_image(self, image_artifact_id: str) -> None:
        """关联生成的场景图产物。"""
        if not image_artifact_id:
            raise ValueError("image_artifact_id is required")
        self.image_artifact_id = image_artifact_id
