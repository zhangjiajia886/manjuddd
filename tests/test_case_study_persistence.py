"""§21 CaseStudy 成功案例库持久化往返测试。

CaseStudy 与 failure_cases（失败复盘）正反对应,沉淀优秀产出供学习复用。
路径 Y:highlights（CaseHighlight 值对象列表）与 tags 随聚合 JSON 整存。
验证显式列 + 子项整存的往返、分类/项目维度查询、评分边界与 upsert。
"""
import pytest

from manju.domain.case_study import CaseHighlight, CaseStudy, CaseStudyCategory
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def build_uow() -> SQLAlchemyUnitOfWork:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def test_case_study_round_trip_with_highlights() -> None:
    uow = build_uow()
    cs = CaseStudy.create(
        title="末世废墟开场镜头",
        category=CaseStudyCategory.STORYBOARD,
        summary="低机位推进配合冷色调,营造压抑氛围",
        project_id="p-1",
        episode_id="ep-1",
        workflow_run_id="wr-1",
        rating=5,
        tags=("末世", "氛围", "开场"),
    )
    cs.add_highlight("构图", "前景碎石强化纵深")
    cs.add_highlight("光线", "侧逆光勾勒轮廓")
    with uow:
        uow.case_studies.add(cs)
        uow.commit()
    with uow:
        got = uow.case_studies.get(cs.id)
        assert got is not None
        assert got.title == "末世废墟开场镜头"
        assert got.category == CaseStudyCategory.STORYBOARD
        assert got.summary == "低机位推进配合冷色调,营造压抑氛围"
        assert got.project_id == "p-1"
        assert got.episode_id == "ep-1"
        assert got.workflow_run_id == "wr-1"
        assert got.rating == 5
        assert got.tags == ("末世", "氛围", "开场")
        assert len(got.highlights) == 2
        assert got.highlights[0].aspect == "构图"
        assert got.highlights[0].note == "前景碎石强化纵深"
        assert got.highlights[1].aspect == "光线"
        assert got.created_at is not None


def test_case_study_minimal_round_trip() -> None:
    """最小案例:无关联、无亮点、无标签,默认 rating=0。"""
    uow = build_uow()
    cs = CaseStudy.create(title="一个标题", category=CaseStudyCategory.WORKFLOW)
    with uow:
        uow.case_studies.add(cs)
        uow.commit()
    with uow:
        got = uow.case_studies.get(cs.id)
        assert got.project_id is None
        assert got.episode_id is None
        assert got.workflow_run_id is None
        assert got.rating == 0
        assert got.highlights == []
        assert got.tags == ()


def test_case_study_list_by_category_and_project() -> None:
    uow = build_uow()
    a = CaseStudy.create(title="A", category=CaseStudyCategory.IMAGE, project_id="proj-X")
    b = CaseStudy.create(title="B", category=CaseStudyCategory.IMAGE, project_id="proj-Y")
    c = CaseStudy.create(title="C", category=CaseStudyCategory.VIDEO, project_id="proj-X")
    with uow:
        uow.case_studies.add(a)
        uow.case_studies.add(b)
        uow.case_studies.add(c)
        uow.commit()
    with uow:
        images = uow.case_studies.list_by_category(CaseStudyCategory.IMAGE)
        assert {x.id for x in images} == {a.id, b.id}
        proj_x = uow.case_studies.list_for_project("proj-X")
        assert {x.id for x in proj_x} == {a.id, c.id}
        assert {x.id for x in uow.case_studies.list_all()} == {a.id, b.id, c.id}


def test_case_study_upsert_updates_rating_and_highlights() -> None:
    uow = build_uow()
    cs = CaseStudy.create(title="可升级案例", category=CaseStudyCategory.FULL_EPISODE)
    with uow:
        uow.case_studies.add(cs)
        uow.commit()
    cs.update_rating(4)
    cs.add_highlight("节奏", "高潮前留白")
    with uow:
        uow.case_studies.add(cs)
        uow.commit()
    with uow:
        got = uow.case_studies.get(cs.id)
        assert got.rating == 4
        assert len(got.highlights) == 1
        assert got.highlights[0].aspect == "节奏"


def test_case_study_rating_out_of_range_rejected() -> None:
    with pytest.raises(ValueError):
        CaseStudy.create(title="越界", category=CaseStudyCategory.IMAGE, rating=6)


def test_case_study_blank_title_rejected() -> None:
    with pytest.raises(ValueError):
        CaseStudy.create(title="  ", category=CaseStudyCategory.IMAGE)


def test_case_highlight_blank_aspect_rejected() -> None:
    with pytest.raises(ValueError):
        CaseHighlight(aspect="")


def test_case_study_get_missing() -> None:
    uow = build_uow()
    with uow:
        assert uow.case_studies.get("nope") is None
