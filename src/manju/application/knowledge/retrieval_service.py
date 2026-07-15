"""KnowledgeRetrievalService——受 KnowledgePolicy 约束的知识检索用例。

RAG 的核心治理点：Agent 不能自由检索知识，必须经由绑定到 Stage 的 KnowledgePolicy。
本服务据此约束检索：
- approved_only：默认仅审定来源的块可命中（未审核知识不会进入结果）。
- allowed_tags：仅返回包含策略所需标签的块。
- top_k：限制返回命中数。
检索基于向量索引召回 chunk_id，再回连到内存中的 KnowledgeChunk 做策略过滤，
最终产出 KnowledgeCitation，并记录一条 KnowledgeUsage 以便溯源。
"""
from manju.application.knowledge.ingestion_ports import TextEmbedder
from manju.application.knowledge.ingestion_service import KNOWLEDGE_COLLECTION
from manju.application.vector_index import VectorIndex
from manju.domain.knowledge import (
    KnowledgeChunk,
    KnowledgeCitation,
    KnowledgePolicy,
    KnowledgeSource,
    KnowledgeUsage,
)


class KnowledgeRetrievalService:
    """知识检索服务：按 KnowledgePolicy 召回、过滤并记录使用。"""

    def __init__(self, embedder: TextEmbedder, vector_index: VectorIndex) -> None:
        self._embedder = embedder
        self._vector_index = vector_index

    def search(
        self,
        policy: KnowledgePolicy,
        query: str,
        sources: list[KnowledgeSource],
    ) -> list[KnowledgeCitation]:
        """按策略检索并返回引用列表（不记录使用，仅取结果）。"""
        index = self._build_chunk_index(policy, sources)
        if not index:
            return []

        query_vector = self._embedder.embed(query)
        hits = self._vector_index.search(
            KNOWLEDGE_COLLECTION, query_vector, top_k=policy.top_k
        )

        citations: list[KnowledgeCitation] = []
        required_tags = policy.required_tag_names()
        for hit in hits:
            chunk = index.get(hit.id)
            if chunk is None:
                continue
            if not chunk.matches_tags(required_tags):
                continue
            citations.append(KnowledgeCitation.from_chunk(chunk, score=hit.score))
        return citations

    def search_and_record(
        self,
        policy: KnowledgePolicy,
        query: str,
        sources: list[KnowledgeSource],
        stage_run_id: str,
    ) -> KnowledgeUsage:
        """按策略检索并记录一条 KnowledgeUsage，返回使用记录。"""
        citations = self.search(policy, query, sources)
        return KnowledgeUsage.record(
            stage_run_id=stage_run_id,
            policy_id=policy.id,
            query=query,
            citations=tuple(citations),
        )

    def keyword_search(
        self,
        policy: KnowledgePolicy,
        query: str,
        sources: list[KnowledgeSource],
    ) -> list[KnowledgeCitation]:
        """关键词检索：按 query 子串匹配命中块文本，受同一策略约束。

        与向量检索互补：向量召回语义相近内容，关键词检索精确命中含特定词的块。
        命中块的相关度按出现次数归一为分数，仍受 approved_only / allowed_tags / top_k 约束。
        """
        normalized = query.strip().lower()
        if not normalized:
            return []
        index = self._build_chunk_index(policy, sources)
        required_tags = policy.required_tag_names()

        scored: list[tuple[float, KnowledgeChunk]] = []
        for chunk in index.values():
            if not chunk.matches_tags(required_tags):
                continue
            occurrences = chunk.text.lower().count(normalized)
            if occurrences == 0:
                continue
            score = occurrences / max(len(chunk.text), 1)
            scored.append((score, chunk))

        scored.sort(key=lambda item: (item[0], item[1].index), reverse=True)
        return [
            KnowledgeCitation.from_chunk(chunk, score=score)
            for score, chunk in scored[: policy.top_k]
        ]

    @staticmethod
    def _build_chunk_index(
        policy: KnowledgePolicy,
        sources: list[KnowledgeSource],
    ) -> dict[str, KnowledgeChunk]:
        """构建受策略审核约束的可见块索引（chunk_id -> chunk）。

        approved_only 为真时，仅审定来源的块可见，未审核知识被排除。
        """
        index: dict[str, KnowledgeChunk] = {}
        for source in sources:
            if policy.approved_only and not source.is_approved:
                continue
            for chunk in source.chunks:
                index[chunk.id] = chunk
        return index
