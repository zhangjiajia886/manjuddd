"""Novel 聚合 —— 全局独立原料库的核心领域模型。

小说是与 Project 平级的全局独立聚合：一本小说可被多个项目引用（通过 novel_id）。
本模块只负责「上传录入 + 切章 + 章节维护」与两个独立状态标记（分析 / 知识库入库），
分析与向量化由各自的应用服务驱动，互不前置依赖。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class AnalysisStatus(StrEnum):
    NOT_STARTED = "not_started"
    RUNNING = "running"
    COMPLETED = "completed"


class KnowledgeStatus(StrEnum):
    NOT_INDEXED = "not_indexed"
    INDEXING = "indexing"
    INDEXED = "indexed"


class ChapterSplitStrategy(StrEnum):
    AUTO = "auto"      # 按「第N章 / Chapter N」标题正则切分
    SINGLE = "single"  # 整篇作为单章


# 识别「第1章 / 第一章 / Chapter 1」等章节标题行。
_CHAPTER_PATTERN = re.compile(
    r"^[ \t]*(?:第[ \t]*[0-9零一二三四五六七八九十百千]+[ \t]*[章回节卷]"
    r"|chapter[ \t]+\d+)[ \t]*[:：\.、\uff0e]*[ \t]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass
class NovelChapter:
    id: str
    chapter_number: int
    title: str
    content: str

    @property
    def word_count(self) -> int:
        return len(self.content.replace("\n", "").replace(" ", ""))


@dataclass(frozen=True)
class NovelSummary:
    """小说列表读模型：仅含展示所需轻量字段，不含章节正文。

    用于列表页查询——避免为渲染标题/章节数/字数而载入整本正文（可达数 MB）。
    """

    id: str
    title: str
    author: str
    chapter_count: int
    word_count: int
    analysis_status: AnalysisStatus
    knowledge_status: KnowledgeStatus
    created_at: datetime | None = None
    genre: str = ""
    tags: list[str] = field(default_factory=list)
    description: str = ""

    @classmethod
    def from_novel(cls, novel: "Novel") -> "NovelSummary":
        return cls(
            id=novel.id,
            title=novel.title,
            author=novel.author,
            chapter_count=novel.chapter_count,
            word_count=novel.word_count,
            analysis_status=novel.analysis_status,
            knowledge_status=novel.knowledge_status,
            created_at=novel.created_at,
            genre=novel.genre,
            tags=list(novel.tags),
            description=novel.description,
        )


@dataclass
class Novel:
    id: str
    title: str
    author: str
    chapters: list[NovelChapter] = field(default_factory=list)
    analysis_status: AnalysisStatus = AnalysisStatus.NOT_STARTED
    knowledge_status: KnowledgeStatus = KnowledgeStatus.NOT_INDEXED
    created_at: datetime | None = None
    # 检索元数据：由专业分析完成后自动从报告提取填充，供列表搜索/筛选。
    genre: str = ""
    tags: list[str] = field(default_factory=list)
    description: str = ""

    def __post_init__(self) -> None:
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        author: str = "",
        raw_content: str = "",
        split_strategy: ChapterSplitStrategy = ChapterSplitStrategy.AUTO,
    ) -> "Novel":
        novel = cls(id=str(uuid4()), title=title, author=author)
        novel.chapters = novel._split_chapters(raw_content, split_strategy)
        return novel

    def apply_metadata(
        self,
        *,
        genre: str = "",
        tags: list[str] | None = None,
        description: str = "",
    ) -> None:
        """写入检索元数据（分析完成后自动提取）。仅覆盖非空值，避免清空已有信息。"""
        if genre:
            self.genre = genre
        if tags:
            # 去重保序，限制数量避免膨胀。
            seen: dict[str, None] = {}
            for t in tags:
                tag = t.strip()
                if tag and tag not in seen:
                    seen[tag] = None
            self.tags = list(seen)[:12]
        if description:
            self.description = description

    @property
    def chapter_count(self) -> int:
        return len(self.chapters)

    @property
    def word_count(self) -> int:
        return sum(chapter.word_count for chapter in self.chapters)

    # -- 章节切分 ----------------------------------------------------------
    def _split_chapters(
        self, raw_content: str, strategy: ChapterSplitStrategy
    ) -> list[NovelChapter]:
        text = (raw_content or "").strip()
        if not text:
            return []
        if strategy == ChapterSplitStrategy.SINGLE:
            return [self._make_chapter(1, self.title or "全文", text)]

        matches = list(_CHAPTER_PATTERN.finditer(text))
        if not matches:
            # 没有任何章节标记，整篇作为单章。
            return [self._make_chapter(1, self.title or "全文", text)]

        chapters: list[NovelChapter] = []
        # 首个章节标题之前的内容（如有）作为序章。
        preface = text[: matches[0].start()].strip()
        if preface:
            chapters.append(self._make_chapter(1, "序", preface))

        for index, match in enumerate(matches):
            heading_title = (match.group(1) or "").strip()
            body_start = match.end()
            body_end = (
                matches[index + 1].start()
                if index + 1 < len(matches)
                else len(text)
            )
            body = text[body_start:body_end].strip()
            number = len(chapters) + 1
            title = heading_title or f"第{number}章"
            chapters.append(self._make_chapter(number, title, body))
        return chapters

    @staticmethod
    def _make_chapter(number: int, title: str, content: str) -> NovelChapter:
        return NovelChapter(
            id=str(uuid4()),
            chapter_number=number,
            title=title,
            content=content,
        )

    # -- 章节维护（A2 章节管理）-------------------------------------------
    def rename_chapter(self, chapter_id: str, new_title: str) -> NovelChapter:
        chapter = self._find_chapter(chapter_id)
        if not new_title.strip():
            raise ValueError("chapter title cannot be empty")
        chapter.title = new_title.strip()
        return chapter

    def merge_chapters(self, first_id: str, second_id: str) -> NovelChapter:
        first = self._find_chapter(first_id)
        second = self._find_chapter(second_id)
        if first.id == second.id:
            raise ValueError("cannot merge a chapter into itself")
        first.content = f"{first.content}\n\n{second.content}".strip()
        self.chapters.remove(second)
        self._renumber()
        return first

    def reorder_chapters(self, ordered_ids: list[str]) -> None:
        if sorted(ordered_ids) != sorted(c.id for c in self.chapters):
            raise ValueError("ordered_ids must be a permutation of existing chapters")
        by_id = {c.id: c for c in self.chapters}
        self.chapters = [by_id[cid] for cid in ordered_ids]
        self._renumber()

    # -- 状态流转 ----------------------------------------------------------
    def mark_analysis_running(self) -> None:
        self.analysis_status = AnalysisStatus.RUNNING

    def mark_analysis_completed(self) -> None:
        self.analysis_status = AnalysisStatus.COMPLETED

    def mark_knowledge_indexing(self) -> None:
        self.knowledge_status = KnowledgeStatus.INDEXING

    def mark_knowledge_indexed(self) -> None:
        self.knowledge_status = KnowledgeStatus.INDEXED

    # -- 内部 --------------------------------------------------------------
    def _find_chapter(self, chapter_id: str) -> NovelChapter:
        for chapter in self.chapters:
            if chapter.id == chapter_id:
                return chapter
        raise ValueError("chapter not found")

    def _renumber(self) -> None:
        for index, chapter in enumerate(self.chapters, start=1):
            chapter.chapter_number = index
