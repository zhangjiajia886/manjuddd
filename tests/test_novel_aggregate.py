"""Novel 聚合领域测试：切章规则与章节维护。"""
from manju.domain.novel import (
    AnalysisStatus,
    ChapterSplitStrategy,
    KnowledgeStatus,
    Novel,
)


def test_auto_split_by_chapter_headings():
    raw = (
        "第1章 初遇\n少年走进雨夜。\n"
        "第2章 线索\n他发现了一封信。\n"
        "第3章 真相\n谜底揭晓。"
    )
    novel = Novel.create(title="测试小说", author="佚名", raw_content=raw)
    assert novel.chapter_count == 3
    assert novel.chapters[0].title == "初遇"
    assert novel.chapters[1].title == "线索"
    assert "雨夜" in novel.chapters[0].content
    assert novel.chapters[0].chapter_number == 1
    assert novel.chapters[2].chapter_number == 3


def test_auto_split_keeps_preface_before_first_heading():
    raw = "这是一段没有章节号的引子。\n第1章 开始\n正文开始。"
    novel = Novel.create(title="带序", raw_content=raw)
    assert novel.chapter_count == 2
    assert novel.chapters[0].title == "序"
    assert "引子" in novel.chapters[0].content
    assert novel.chapters[1].title == "开始"


def test_no_heading_falls_back_to_single_chapter():
    raw = "纯文本没有任何章节标记，全部归为一章。"
    novel = Novel.create(title="单章小说", raw_content=raw)
    assert novel.chapter_count == 1
    assert novel.chapters[0].chapter_number == 1


def test_single_strategy_forces_one_chapter():
    raw = "第1章 A\n甲\n第2章 B\n乙"
    novel = Novel.create(
        title="强制单章", raw_content=raw, split_strategy=ChapterSplitStrategy.SINGLE
    )
    assert novel.chapter_count == 1


def test_empty_content_yields_no_chapters():
    novel = Novel.create(title="空", raw_content="")
    assert novel.chapter_count == 0
    assert novel.word_count == 0


def test_default_statuses():
    novel = Novel.create(title="状态", raw_content="第1章\n内容")
    assert novel.analysis_status == AnalysisStatus.NOT_STARTED
    assert novel.knowledge_status == KnowledgeStatus.NOT_INDEXED
    novel.mark_analysis_completed()
    novel.mark_knowledge_indexed()
    assert novel.analysis_status == AnalysisStatus.COMPLETED
    assert novel.knowledge_status == KnowledgeStatus.INDEXED


def test_rename_chapter():
    novel = Novel.create(title="改名", raw_content="第1章 旧\n内容")
    chapter_id = novel.chapters[0].id
    novel.rename_chapter(chapter_id, "新标题")
    assert novel.chapters[0].title == "新标题"


def test_merge_chapters_renumbers():
    raw = "第1章 A\n甲\n第2章 B\n乙\n第3章 C\n丙"
    novel = Novel.create(title="合并", raw_content=raw)
    first_id = novel.chapters[0].id
    second_id = novel.chapters[1].id
    novel.merge_chapters(first_id, second_id)
    assert novel.chapter_count == 2
    assert "甲" in novel.chapters[0].content and "乙" in novel.chapters[0].content
    assert [c.chapter_number for c in novel.chapters] == [1, 2]


def test_reorder_chapters():
    raw = "第1章 A\n甲\n第2章 B\n乙\n第3章 C\n丙"
    novel = Novel.create(title="重排", raw_content=raw)
    ids = [c.id for c in novel.chapters]
    novel.reorder_chapters([ids[2], ids[0], ids[1]])
    assert novel.chapters[0].title == "C"
    assert [c.chapter_number for c in novel.chapters] == [1, 2, 3]


def test_word_count_excludes_whitespace():
    novel = Novel.create(title="字数", raw_content="第1章\n一 二 三\n四五")
    assert novel.chapters[0].word_count == 5
