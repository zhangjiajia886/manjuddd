"""图片知识入库链路的应用层 Port 与 Fake 实现。

定义 OCR 文本识别、图像嵌入两个抽象 Port，并提供本地开发与测试用的 Fake 实现。
真实实现（云 OCR / 多模态嵌入模型）位于 infrastructure，按 Port 注入，保持领域纯净。
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OCRResult:
    """OCR 识别结果：识别文本与可选元数据。"""

    text: str
    metadata: dict[str, object] | None = None


class OCRPort(Protocol):
    """OCR Port：把图片原始字节识别为文本。"""

    def recognize(self, raw: bytes, image_type: str) -> OCRResult:
        ...


class ImageEmbedder(Protocol):
    """图像嵌入 Port：把图片（可结合 OCR 文本）编码为向量。"""

    model: str
    dim: int

    def embed(self, raw: bytes, ocr_text: str = "") -> tuple[float, ...]:
        ...


class FakeOCR:
    """Fake OCR：按 UTF-8 解码字节作为识别文本，供本地与测试使用。

    真实图片字节解码通常得到乱码，这里仅为打通链路；测试可传入文本字节模拟识别结果。
    """

    def recognize(self, raw: bytes, image_type: str) -> OCRResult:
        text = raw.decode("utf-8", errors="ignore")
        return OCRResult(text=text, metadata={"image_type": image_type})


class FakeImageEmbedder:
    """Fake 图像嵌入：基于图片字节与 OCR 文本的确定性向量，便于离线检索与测试。

    同一输入始终得到同一向量；语义无关，仅用于打通以图搜图链路与单测。
    """

    def __init__(self, dim: int = 16, model: str = "fake-image-embed-v1") -> None:
        if dim <= 0:
            raise ValueError("dim must be positive")
        self.dim = dim
        self.model = model

    def embed(self, raw: bytes, ocr_text: str = "") -> tuple[float, ...]:
        buckets = [0.0] * self.dim
        for byte in raw:
            buckets[byte % self.dim] += 1.0
        for token in ocr_text.split():
            buckets[self._stable_bucket(token)] += 1.0
        return tuple(buckets)

    def _stable_bucket(self, token: str) -> int:
        acc = 0
        for ch in token:
            acc = (acc * 31 + ord(ch)) % 1_000_000_007
        return acc % self.dim
