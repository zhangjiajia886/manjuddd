"""小说分析领域模型测试（二期 M-A2）。"""
from manju.domain.novel_analysis import (
    AnalysisDimension,
    DimensionResult,
    DimensionStatus,
    NovelAnalysis,
)


def test_dimension_enum_has_nine():
    assert len(AnalysisDimension.all()) == 9


def test_dimension_result_complete_and_fail():
    r = DimensionResult(dimension=AnalysisDimension.GENRE_POSITIONING)
    assert r.status == DimensionStatus.PENDING
    r.complete({"genre": "都市悬疑"})
    assert r.status == DimensionStatus.COMPLETED
    assert r.payload["genre"] == "都市悬疑"
    assert r.generated_at is not None

    r2 = DimensionResult(dimension=AnalysisDimension.COMMERCIAL)
    r2.fail("模型超时")
    assert r2.status == DimensionStatus.FAILED
    assert r2.error == "模型超时"


def test_analysis_upsert_and_completed_dimensions():
    analysis = NovelAnalysis(novel_id="n1")
    r = DimensionResult(dimension=AnalysisDimension.CHARACTERS)
    r.complete({"characters": []})
    analysis.upsert(r)
    assert analysis.get(AnalysisDimension.CHARACTERS) is r
    assert AnalysisDimension.CHARACTERS in analysis.completed_dimensions
    assert not analysis.is_complete


def test_analysis_is_complete_when_all_nine_done():
    analysis = NovelAnalysis(novel_id="n1")
    for dim in AnalysisDimension.all():
        r = DimensionResult(dimension=dim)
        r.complete({})
        analysis.upsert(r)
    assert analysis.is_complete


def test_episode_suggestions_extracted_from_dimension():
    analysis = NovelAnalysis(novel_id="n1")
    r = DimensionResult(dimension=AnalysisDimension.EPISODE_ADAPTATION)
    r.complete(
        {
            "episodes": [
                {"episode_number": 1, "title": "初遇", "source_chapter_range": [1, 3]},
                {"episode_number": 2, "title": "线索", "source_chapter_range": [4, 6]},
            ]
        }
    )
    analysis.upsert(r)
    suggestions = analysis.episode_suggestions()
    assert len(suggestions) == 2
    assert suggestions[0]["episode_number"] == 1


def test_episode_suggestions_empty_when_not_analyzed():
    analysis = NovelAnalysis(novel_id="n1")
    assert analysis.episode_suggestions() == []
