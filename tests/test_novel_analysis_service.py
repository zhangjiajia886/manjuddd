"""小说分析应用服务测试（二期 M-A2）。"""
from manju.application.novel.analysis_ports import FakeNovelAnalyzer
from manju.application.novel.analysis_service import (
    InMemoryNovelAnalysisRepository,
    NovelAnalysisService,
)
from manju.domain.novel import AnalysisStatus, Novel
from manju.domain.novel_analysis import AnalysisDimension


def _novel() -> Novel:
    raw = "\n".join(f"第{i}章 标题{i}\n正文内容{i}" for i in range(1, 13))
    return Novel.create(title="测试小说", author="佚名", raw_content=raw)


def _service() -> NovelAnalysisService:
    return NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())


def test_full_analysis_completes_all_dimensions():
    novel = _novel()
    service = _service()
    analysis = service.analyze(novel)
    assert len(analysis.completed_dimensions) == 9
    assert analysis.is_complete
    assert novel.analysis_status == AnalysisStatus.COMPLETED


def test_partial_analysis_is_incremental():
    novel = _novel()
    service = _service()
    analysis = service.analyze(novel, [AnalysisDimension.GENRE_POSITIONING])
    assert len(analysis.completed_dimensions) == 1
    assert not analysis.is_complete
    assert novel.analysis_status == AnalysisStatus.RUNNING

    # 再补其余维度，合并进同一份报告。
    service.analyze(novel, [d for d in AnalysisDimension.all() if d != AnalysisDimension.GENRE_POSITIONING])
    report = service.get_report(novel.id)
    assert report is not None and report.is_complete
    assert novel.analysis_status == AnalysisStatus.COMPLETED


def test_episode_adaptation_produces_chapter_ranges():
    novel = _novel()
    service = _service()
    analysis = service.analyze(novel, [AnalysisDimension.EPISODE_ADAPTATION])
    suggestions = analysis.episode_suggestions()
    assert len(suggestions) >= 1
    first = suggestions[0]
    assert first["episode_number"] == 1
    assert first["source_chapter_range"][0] == 1
    # 末集覆盖到最后一章
    assert suggestions[-1]["source_chapter_range"][1] == novel.chapter_count


def test_single_dimension_failure_does_not_abort_others():
    class FlakyAnalyzer(FakeNovelAnalyzer):
        def analyze_dimension(self, novel, dimension):
            if dimension == AnalysisDimension.COMMERCIAL:
                raise RuntimeError("模型超时")
            return super().analyze_dimension(novel, dimension)

    novel = _novel()
    service = NovelAnalysisService(FlakyAnalyzer(), InMemoryNovelAnalysisRepository())
    analysis = service.analyze(novel)
    assert len(analysis.completed_dimensions) == 8
    assert not analysis.is_complete
    commercial = analysis.get(AnalysisDimension.COMMERCIAL)
    assert commercial is not None and commercial.error == "模型超时"
