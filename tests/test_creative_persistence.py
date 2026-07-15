"""创作域统一持久化（ORM 全栈）落库往返与「重启不丢」测试。

覆盖本次接线的关键面：
- 小说/分析/向量 ORM 仓储经同一 ``SQLAlchemyUnitOfWork`` 的线程局部 session 落库，
  另起指向同一 SQLite 文件的引擎（模拟进程重启）后仍能读回。
- 合成域三类「游离 dict」（compose_jobs / final_videos / shot_dialogues）的 ORM
  dict 风格仓储往返与重启恢复。
- 后台线程的裸调用（无 with 块）自动提交契约（小说/分析/向量/合成 store）。
- Container 在 ``creative_persistence_enabled`` 开启时统一接管创作域，重建容器
  （模拟重启）后数据完整恢复。
"""
from manju.application.knowledge.ingestion_ports import FakeTextEmbedder
from manju.application.novel.analysis_ports import FakeNovelAnalyzer
from manju.application.novel.analysis_service import NovelAnalysisService
from manju.application.novel.novel_knowledge_service import (
    NovelChunkStrategy,
    NovelKnowledgeService,
)
from manju.domain.composition import ComposeJob, FinalVideo
from manju.domain.novel import AnalysisStatus, Novel
from manju.infrastructure.database import Base, build_engine, build_session_factory
from manju.infrastructure.sqlalchemy_composition_repositories import (
    SQLAlchemyComposeJobStore,
    SQLAlchemyFinalVideoStore,
    SQLAlchemyShotDialogueStore,
)
from manju.infrastructure.sqlalchemy_novel_repositories import (
    SQLAlchemyNovelAnalysisRepository,
    SQLAlchemyVectorIndex,
)
from manju.infrastructure.sqlalchemy_uow import SQLAlchemyUnitOfWork


def _url(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'creative.sqlite3'}"


def _build_uow(url: str) -> SQLAlchemyUnitOfWork:
    """新建指向给定库的 UoW；首次创建建表。模拟重启时复用同一 url 另起一个。"""
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    return SQLAlchemyUnitOfWork(build_session_factory(engine))


def _novel() -> Novel:
    raw = (
        "第1章 雨夜\n少年走进雨夜遇见神秘人。\n"
        "第2章 线索\n他发现了一封旧信揭开秘密。\n"
        "第3章 真相\n谜底终于揭晓真相大白。"
    )
    return Novel.create(title="ORM持久化", author="作者甲", raw_content=raw)


# --- 小说 ORM 仓储：裸调用自动提交 + 重启恢复 -------------------------------

def test_novel_orm_roundtrip_survives_restart(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    # 裸调用（无 with 块）：模拟后台上传线程，应自动提交落库。
    _build_uow(url).novels.add(novel)

    # 另起指向同一库的 UoW = 模拟进程重启。
    reborn = _build_uow(url)
    loaded = reborn.novels.get(novel.id)
    assert loaded is not None
    assert loaded.title == "ORM持久化"
    assert loaded.chapter_count == 3
    assert loaded.chapters[1].title == "线索"
    summaries = reborn.novels.list_summaries()
    assert [s.id for s in summaries] == [novel.id]
    assert summaries[0].word_count > 0


def test_novel_orm_delete(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    uow = _build_uow(url)
    uow.novels.add(novel)
    uow.novels.delete(novel.id)
    assert _build_uow(url).novels.get(novel.id) is None


def test_analysis_orm_roundtrip_survives_restart(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    uow = _build_uow(url)
    service = NovelAnalysisService(
        FakeNovelAnalyzer(),
        SQLAlchemyNovelAnalysisRepository(uow.session_registry),
        novel_repository=uow.novels,
    )
    analysis = service.analyze(novel)
    assert analysis.is_complete

    reborn = _build_uow(url)
    reloaded = SQLAlchemyNovelAnalysisRepository(reborn.session_registry).get(novel.id)
    assert reloaded is not None
    assert reloaded.is_complete
    # 分析完成状态写回小说仓储。
    assert reborn.novels.get(novel.id).analysis_status == AnalysisStatus.COMPLETED


def test_vector_index_orm_roundtrip_and_search(tmp_path):
    url = _url(tmp_path)
    novel = _novel()
    uow = _build_uow(url)
    service = NovelKnowledgeService(
        SQLAlchemyVectorIndex(uow.session_registry), FakeTextEmbedder()
    )
    count = service.index(novel, NovelChunkStrategy.BY_CHAPTER)
    assert count == 3

    reborn = _build_uow(url)
    reopened = NovelKnowledgeService(
        SQLAlchemyVectorIndex(reborn.session_registry), FakeTextEmbedder()
    )
    hits = reopened.search(novel.id, "线索 旧信", top_k=3)
    assert len(hits) >= 1
    assert hits[0].snippet


# --- 合成域三类 dict 风格 ORM 仓储：往返 + 重启恢复 -------------------------

def test_compose_job_store_roundtrip_survives_restart(tmp_path):
    url = _url(tmp_path)
    uow = _build_uow(url)
    store = SQLAlchemyComposeJobStore(uow.session_registry)

    job = ComposeJob.create(episode_id="ep-1")
    job.add_intermediate("art-voice-1")
    job.start()
    job.complete(artifact_id="art-final-1", duration_sec=42.0)
    store[job.id] = job  # 裸下标写入应自动提交

    reborn = SQLAlchemyComposeJobStore(_build_uow(url).session_registry)
    loaded = reborn.get(job.id)
    assert loaded is not None
    assert loaded.episode_id == "ep-1"
    assert loaded.intermediate_artifact_ids == ["art-voice-1"]
    assert loaded.final_video is not None
    assert loaded.final_video.artifact_id == "art-final-1"
    assert loaded.final_video.version == 1
    assert job.id in reborn
    assert reborn.get("missing") is None


def test_final_video_store_roundtrip_survives_restart(tmp_path):
    url = _url(tmp_path)
    uow = _build_uow(url)
    store = SQLAlchemyFinalVideoStore(uow.session_registry)

    fv = FinalVideo.create(episode_id="ep-1", artifact_id="art-1", duration_sec=30.5)
    store[fv.id] = fv

    reborn = SQLAlchemyFinalVideoStore(_build_uow(url).session_registry)
    loaded = reborn.get(fv.id)
    assert loaded is not None
    assert loaded.episode_id == "ep-1"
    assert loaded.artifact_id == "art-1"
    assert loaded.duration_sec == 30.5


def test_shot_dialogue_store_roundtrip_survives_restart(tmp_path):
    url = _url(tmp_path)
    uow = _build_uow(url)
    store = SQLAlchemyShotDialogueStore(uow.session_registry)

    store["shot-1"] = ("主角", "我来了", "坚定")

    reborn = SQLAlchemyShotDialogueStore(_build_uow(url).session_registry)
    assert reborn.get("shot-1") == ("主角", "我来了", "坚定")
    assert "shot-1" in reborn
    assert reborn.get("shot-x", ("", "", "")) == ("", "", "")


# --- 端到端：Container 统一接管创作域，重建容器（模拟重启）后数据不丢 ---------

def _enable_creative_persistence(monkeypatch, tmp_path):
    """让 Container 装配走创作域 ORM 持久化，后端用 tmp 下的 SQLite 文件。"""
    import manju.bootstrap.settings as settings_module
    from manju.interfaces.api import container as container_module

    base = settings_module.Settings()
    object.__setattr__(base, "creative_persistence_enabled", True)
    object.__setattr__(base, "creative_persistence_backend", "sqlite")
    object.__setattr__(
        base, "creative_persistence_sqlite_path", str(tmp_path / "e2e.sqlite3")
    )
    monkeypatch.setattr(settings_module, "get_settings", lambda: base)
    return container_module


def _build_container(container_module):
    """新建并装配一个 Container（不经全局单例），模拟一次进程内启动。"""
    container = container_module.Container()
    assert container_module._apply_creative_persistence(container) is True
    return container


def test_container_creative_persistence_survives_restart(monkeypatch, tmp_path):
    container_module = _enable_creative_persistence(monkeypatch, tmp_path)

    # —— 第一次「启动」：通过容器写入小说 + 合成任务 + 镜头台词 ——
    c1 = _build_container(container_module)
    novel = _novel()
    with c1.uow:
        c1.uow.novels.add(novel)
        c1.uow.commit()

    job = ComposeJob.create(episode_id="ep-9")
    job.start()
    job.complete(artifact_id="art-final-9", duration_sec=12.0)
    c1.compose_jobs[job.id] = job
    c1.shot_dialogues["shot-9"] = ("旁白", "夜色降临", "平静")
    c1.uow.remove()

    # —— 第二次「启动」：重建容器指向同一库 ——
    c2 = _build_container(container_module)
    loaded_novel = c2.uow.novels.get(novel.id)
    assert loaded_novel is not None
    assert loaded_novel.title == "ORM持久化"

    loaded_job = c2.compose_jobs.get(job.id)
    assert loaded_job is not None
    assert loaded_job.final_video.artifact_id == "art-final-9"

    assert c2.shot_dialogues.get("shot-9") == ("旁白", "夜色降临", "平静")
    c2.uow.remove()

