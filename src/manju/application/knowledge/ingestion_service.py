"""KnowledgeIngestionService——知识文档入库用例。

编排入库链路：文本抽取 → 语义切块 → 文本嵌入 → 构建 KnowledgeSource 聚合并写入
向量索引。入库后的来源处于 DRAFT，需经人工审核（approve）方可被检索。

服务只依赖应用层 Port（TextExtractor / TextChunker / TextEmbedder / VectorIndex），
具体实现由 infrastructure 注入，保持领域纯净与可测试。
"""
from manju.application.knowledge.ingestion_ports import (
    TextChunker,
    TextEmbedder,
    TextExtractor,
)
from manju.application.vector_index import VectorIndex, VectorRecord
from manju.domain.knowledge import (
    DocumentType,
    KnowledgeEmbedding,
    KnowledgeSource,
    KnowledgeTag,
)

KNOWLEDGE_COLLECTION = "knowledge_chunks"


class KnowledgeIngestionService:
    """知识入库服务：把上传文档转为可检索的 KnowledgeSource。"""

    def __init__(
        self,
        extractor: TextExtractor,
        chunker: TextChunker,
        embedder: TextEmbedder,
        vector_index: VectorIndex,
    ) -> None:
        self._extractor = extractor
        self._chunker = chunker
        self._embedder = embedder
        self._vector_index = vector_index

    def ingest(
        self,
        title: str,
        doc_type: DocumentType,
        raw: bytes,
        tags: tuple[KnowledgeTag, ...] = (),
    ) -> KnowledgeSource:
        """抽取、切块、嵌入并构建知识来源，同时写入向量索引。

        切块为空（文档无有效文本）时拒绝入库，避免产生空来源。
        """
        source = KnowledgeSource.create(title=title, doc_type=doc_type, tags=tags)
        self.ingest_into(source, raw, tags=tags)
        return source

    def ingest_into(
        self,
        source: KnowledgeSource,
        raw: bytes,
        tags: tuple[KnowledgeTag, ...] = (),
    ) -> KnowledgeSource:
        """把内容入库到既有 DRAFT 来源：抽取、切块、嵌入并追加切块与向量。

        切块为空（文档无有效文本）时拒绝入库，避免追加空内容。
        """
        document = self._extractor.extract(raw, str(source.doc_type))
        pieces = self._chunker.split(document.text)
        if not pieces:
            raise ValueError("document produced no chunks")

        chunk_tags = tags or source.tags
        records: list[VectorRecord] = []
        for piece in pieces:
            vector = self._embedder.embed(piece)
            chunk = source.add_chunk(piece, tags=chunk_tags)
            chunk.attach_embedding(
                KnowledgeEmbedding(
                    vector_id=chunk.id,
                    model=self._embedder.model,
                    dim=self._embedder.dim,
                )
            )
            records.append(
                VectorRecord(
                    id=chunk.id,
                    vector=vector,
                    metadata={"source_id": source.id, "chunk_index": chunk.index},
                )
            )

        self._vector_index.upsert(KNOWLEDGE_COLLECTION, records)
        return source
