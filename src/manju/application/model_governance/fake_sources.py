"""百炼 / 火山 / 视频供应商的 Fake 模型源。

真实适配器位于 infrastructure 层，调用供应商 HTTP API。这些 Fake 产出确定性目录条目，
供本地开发与测试使用。
"""
from collections.abc import Iterable

from manju.application.model_governance.catalog import ModelCatalogEntry
from manju.domain.model_governance.values import Modality


class FakeBailianModelSource:
    """百炼的 Fake 模型源，产出文本模型条目。"""

    provider_id = "bailian"

    def __init__(self, count: int = 3) -> None:
        self._count = count

    def fetch(self) -> Iterable[ModelCatalogEntry]:
        for i in range(self._count):
            yield ModelCatalogEntry(
                model_id=f"qwen-{i}",
                provider_id=self.provider_id,
                modality=Modality.TEXT,
                display_name=f"通义千问 {i}",
                capability_flags=frozenset({"structured_output"}),
            )


class FakeVolcanoModelSource:
    """火山的 Fake 模型源，产出图像模型条目。"""

    provider_id = "volcano"

    def __init__(self, count: int = 3) -> None:
        self._count = count

    def fetch(self) -> Iterable[ModelCatalogEntry]:
        for i in range(self._count):
            yield ModelCatalogEntry(
                model_id=f"doubao-image-{i}",
                provider_id=self.provider_id,
                modality=Modality.IMAGE,
                display_name=f"豆包绘图 {i}",
                capability_flags=frozenset({"reference_image"}),
            )


class FakeVideoModelSource:
    """视频供应商的 Fake 模型源，产出视频模型条目。"""

    provider_id = "kling"

    def __init__(self, count: int = 3) -> None:
        self._count = count

    def fetch(self) -> Iterable[ModelCatalogEntry]:
        for i in range(self._count):
            yield ModelCatalogEntry(
                model_id=f"kling-video-{i}",
                provider_id=self.provider_id,
                modality=Modality.VIDEO,
                display_name=f"可灵视频 {i}",
                capability_flags=frozenset({"async_polling"}),
            )
