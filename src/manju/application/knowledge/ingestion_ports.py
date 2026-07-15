"""知识入库链路的应用层 Port 与 Fake 实现。

定义文档文本抽取、语义切块、文本嵌入三个抽象 Port，并提供本地开发与测试用的
Fake 实现。真实实现（OCR / PDF 解析 / 嵌入模型）位于 infrastructure，按 Port 注入。
"""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ExtractedDocument:
    """文本抽取结果：纯文本与可选的来源元数据。"""

    text: str
    metadata: dict[str, object] | None = None


class TextExtractor(Protocol):
    """文本抽取 Port：把上传的原始字节解析为纯文本。"""

    def extract(self, raw: bytes, doc_type: str) -> ExtractedDocument:
        ...


class TextChunker(Protocol):
    """语义切块 Port：把长文本切成可检索的小块。"""

    def split(self, text: str) -> list[str]:
        ...


class TextEmbedder(Protocol):
    """文本嵌入 Port：把文本编码为向量。"""

    model: str
    dim: int

    def embed(self, text: str) -> tuple[float, ...]:
        ...

    def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """批量编码：一次处理多条文本，显著降低 HTTP 往返（长篇入库关键）。"""
        ...


class FakeTextExtractor:
    """Fake 文本抽取：直接按 UTF-8 解码字节，供本地与测试使用。"""

    def extract(self, raw: bytes, doc_type: str) -> ExtractedDocument:
        text = raw.decode("utf-8", errors="ignore")
        return ExtractedDocument(text=text, metadata={"doc_type": doc_type})


class ParagraphChunker:
    """段落切块器：按空行切分段落，过滤空白块。

    max_chars 控制单块最大长度，超长段落按字符窗口再切，保证块粒度可控。
    """

    def __init__(self, max_chars: int = 500) -> None:
        if max_chars <= 0:
            raise ValueError("max_chars must be positive")
        self._max_chars = max_chars

    def split(self, text: str) -> list[str]:
        chunks: list[str] = []
        for block in text.split("\n\n"):
            stripped = block.strip()
            if not stripped:
                continue
            if len(stripped) <= self._max_chars:
                chunks.append(stripped)
            else:
                for start in range(0, len(stripped), self._max_chars):
                    chunks.append(stripped[start : start + self._max_chars])
        return chunks


class FakeTextEmbedder:
    """Fake 文本嵌入：基于词哈希的确定性向量，便于离线相似度检索与测试。

    同一文本始终得到同一向量；语义无关，仅用于打通链路与单测。

    分词策略（关键）：中文无空格，若直接 ``str.split()`` 会把整段当成单个 token，
    向量几乎不含可区分信息、检索结果近乎随机。故这里：
    - CJK 字符：按相邻字符组成重叠 bigram（如「线索旧信」→「线索」「索旧」「旧信」），
      并保留单字 unigram 兜底，使近义/共字片段得到更高相似度；
    - ASCII：按非字母数字边界切词并小写。
    维度默认放大到 256，降低哈希碰撞，提升离线检索区分度。
    """

    def __init__(self, dim: int = 256, model: str = "fake-embed-v2") -> None:
        if dim <= 0:
            raise ValueError("dim must be positive")
        self.dim = dim
        self.model = model

    def embed(self, text: str) -> tuple[float, ...]:
        buckets = [0.0] * self.dim
        for token in self._tokenize(text):
            buckets[self._stable_bucket(token)] += 1.0
        return tuple(buckets)

    def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        return [self.embed(t) for t in texts]

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        tokens: list[str] = []
        cjk_run: list[str] = []
        ascii_run: list[str] = []

        def flush_cjk() -> None:
            if not cjk_run:
                return
            chars = cjk_run.copy()
            cjk_run.clear()
            # 单字 unigram + 相邻 bigram
            tokens.extend(chars)
            for i in range(len(chars) - 1):
                tokens.append(chars[i] + chars[i + 1])

        def flush_ascii() -> None:
            if not ascii_run:
                return
            tokens.append("".join(ascii_run).lower())
            ascii_run.clear()

        for ch in text:
            if "\u4e00" <= ch <= "\u9fff":  # 基本 CJK 统一表意文字
                flush_ascii()
                cjk_run.append(ch)
            elif ch.isalnum():
                flush_cjk()
                ascii_run.append(ch)
            else:
                flush_cjk()
                flush_ascii()
        flush_cjk()
        flush_ascii()
        return tokens

    def _stable_bucket(self, token: str) -> int:
        acc = 0
        for ch in token:
            acc = (acc * 31 + ord(ch)) % 1_000_000_007
        return acc % self.dim
