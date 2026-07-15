"""小说知识库应用服务（二期 M-A3）。

把小说原著切块、向量化并写入**独立命名空间**的向量索引，提供语义检索。
与 C 域漫剧知识库（/knowledge）完全隔离：独立向量索引实例 + 独立 collection 命名。
用途：分析时引用原著、生成阶段回原著查证情节/设定。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from manju.application.knowledge.ingestion_ports import TextEmbedder
from manju.application.vector_index import VectorIndex, VectorRecord
from manju.domain.novel import Novel


@dataclass(frozen=True)
class NovelKnowledgeHit:
    """小说知识库检索命中：所属章节 + 文本片段 + 相似度。"""

    chunk_id: str
    chapter_number: int
    chapter_title: str
    snippet: str
    score: float


class NovelChunkStrategy:
    BY_CHAPTER = "by_chapter"   # 每章一块
    BY_PARAGRAPH = "by_paragraph"  # 按段落切块


# 单块最大字符数：embedding 模型（text-embedding-v3）单条约 8192 token 上限，
# 中文最坏 1 字≈2 token，按 1500 字封顶可安全留余量，超长章节会二次切分成多块。
_MAX_CHUNK_CHARS = 1500


class NovelKnowledgeService:
    def __init__(
        self,
        vector_index: VectorIndex,
        embedder: TextEmbedder,
    ) -> None:
        self._index = vector_index
        self._embedder = embedder

    @staticmethod
    def _collection(novel_id: str) -> str:
        # 独立命名空间，前缀区别于漫剧知识库。
        return f"novel-knowledge:{novel_id}"

    def index(
        self,
        novel: Novel,
        strategy: str = NovelChunkStrategy.BY_CHAPTER,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> int:
        """切块 + 向量化 + 写入索引，返回写入的块数，并更新小说入库状态。

        on_progress(done_chapters, total_chapters) 在每处理完一章后回调，供异步
        任务上报增量进度。向量按批次（每章一批）写入索引，避免一次性堆积上万条。
        """
        novel.mark_knowledge_indexing()
        total = len(novel.chapters)
        count = 0
        for done, chapter in enumerate(novel.chapters, start=1):
            blocks = self._split(chapter.content, strategy)
            records: list[VectorRecord] = []
            if blocks:
                # 整章一次批量向量化：相比逐块 embed 大幅减少 HTTP 往返（长篇关键）。
                vectors = self._embedder.embed_batch(blocks)
                for block_idx, (block, vector) in enumerate(zip(blocks, vectors)):
                    chunk_id = f"{chapter.id}:{block_idx}"
                    records.append(
                        VectorRecord(
                            id=chunk_id,
                            vector=vector,
                            metadata={
                                "chapter_number": chapter.chapter_number,
                                "chapter_title": chapter.title,
                                "snippet": block,
                            },
                        )
                    )
            if records:
                count += self._index.upsert(self._collection(novel.id), records)
            if on_progress is not None:
                on_progress(done, total)
        novel.mark_knowledge_indexed()
        return count

    def search(
        self, novel_id: str, query: str, top_k: int = 5
    ) -> list[NovelKnowledgeHit]:
        query_vector = self._embedder.embed(query)
        hits = self._index.search(self._collection(novel_id), query_vector, top_k)
        results: list[NovelKnowledgeHit] = []
        for hit in hits:
            meta = hit.metadata or {}
            results.append(
                NovelKnowledgeHit(
                    chunk_id=hit.id,
                    chapter_number=int(meta.get("chapter_number", 0)),
                    chapter_title=str(meta.get("chapter_title", "")),
                    snippet=str(meta.get("snippet", "")),
                    score=hit.score,
                )
            )
        return results

    def delete_index(self, novel_id: str) -> int:
        """删除该小说知识库的全部向量（小说删除时清理），返回删除数量。"""
        return self._index.delete_collection(self._collection(novel_id))

    @staticmethod
    def _split(content: str, strategy: str) -> list[str]:
        text = content.strip()
        if not text:
            return []
        if strategy == NovelChunkStrategy.BY_PARAGRAPH:
            raw_blocks = [p.strip() for p in text.split("\n\n") if p.strip()]
        else:
            raw_blocks = [text]
        # 任何策略产出的块都强制按上限二次切分，防止超长章节触发 embedding 400。
        blocks: list[str] = []
        for block in raw_blocks:
            blocks.extend(NovelKnowledgeService._enforce_limit(block))
        return blocks

    @staticmethod
    def _enforce_limit(block: str) -> list[str]:
        """把过长文本切成不超过 ``_MAX_CHUNK_CHARS`` 的子块。

        优先在换行/中文句末标点等自然边界断开，保持语义连贯；找不到边界时硬切。
        """
        if len(block) <= _MAX_CHUNK_CHARS:
            return [block]
        pieces: list[str] = []
        rest = block
        boundaries = "\n。！？!?；;"
        while len(rest) > _MAX_CHUNK_CHARS:
            window = rest[:_MAX_CHUNK_CHARS]
            cut = max(window.rfind(ch) for ch in boundaries)
            # 边界过于靠前（<半窗）则放弃，直接硬切，避免碎块。
            if cut < _MAX_CHUNK_CHARS // 2:
                cut = _MAX_CHUNK_CHARS - 1
            piece = rest[: cut + 1].strip()
            if piece:
                pieces.append(piece)
            rest = rest[cut + 1 :]
        tail = rest.strip()
        if tail:
            pieces.append(tail)
        return pieces
