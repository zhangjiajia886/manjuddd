"""小说分析应用服务（二期 M-A2）。

编排：取小说 → 逐维度调用分析器 → 写入 NovelAnalysis → 更新小说分析状态。
分析由用户手动发起，支持指定维度子集（增量/重跑）。
"""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from manju.application.novel.analysis_ports import NovelAnalyzer
from manju.domain.novel import Novel
from manju.domain.novel_analysis import (
    AnalysisDimension,
    DimensionResult,
    DimensionStatus,
    NovelAnalysis,
)

_MAX_PARALLEL_DIMENSIONS = 9


class NovelAnalysisRepository:
    """分析报告仓储 Port（内存实现见下）。"""

    def add(self, analysis: NovelAnalysis) -> None: ...  # pragma: no cover
    def get(self, novel_id: str) -> NovelAnalysis | None: ...  # pragma: no cover


class InMemoryNovelAnalysisRepository:
    def __init__(self) -> None:
        self._items: dict[str, NovelAnalysis] = {}

    def add(self, analysis: NovelAnalysis) -> None:
        self._items[analysis.novel_id] = analysis

    def get(self, novel_id: str) -> NovelAnalysis | None:
        return self._items.get(novel_id)

    def delete(self, novel_id: str) -> None:
        self._items.pop(novel_id, None)

    def clear(self) -> None:
        self._items.clear()


class NovelAnalysisService:
    def __init__(
        self,
        analyzer: NovelAnalyzer,
        repository: InMemoryNovelAnalysisRepository,
        novel_repository: "NovelRepository | None" = None,
    ) -> None:
        self._analyzer = analyzer
        self._repo = repository
        # 持久化模式下，仓储 get() 返回的是反序列化出的新对象，对 novel 的状态
        # 变更不会自动落库；注入 novel 仓储后在状态流转处显式写回。内存模式不传，
        # 靠对象引用共享，行为不变。
        self._novel_repo = novel_repository

    def _persist_novel(self, novel: Novel) -> None:
        if self._novel_repo is not None:
            self._novel_repo.add(novel)

    def remove_sessions(self) -> None:
        """释放本服务所持仓储的线程局部 session（后台任务线程结束调用）。

        持久化态下分析报告仓储与小说仓储绑定 scoped_session；后台线程结束须释放
        本线程会话，防止陈旧身份映射累积与连接泄漏。内存态仓储无此方法，安全跳过。
        """
        for repo in (self._repo, self._novel_repo):
            release = getattr(repo, "remove_session", None)
            if callable(release):
                release()

    def analyze(
        self,
        novel: Novel,
        dimensions: list[AnalysisDimension] | None = None,
        analyzer: NovelAnalyzer | None = None,
        on_progress: Callable[[NovelAnalysis], None] | None = None,
    ) -> NovelAnalysis:
        """对指定维度（缺省全量）发起分析，结果合并进已有报告。

        可传入 analyzer 覆盖默认分析器（如按本次请求选定的真实模型构造的分析器）。
        on_progress 在每个维度完成（成功或失败）后回调，传入当前报告快照，
        供异步任务上报增量进度。
        """
        active_analyzer = analyzer or self._analyzer
        targets = dimensions or AnalysisDimension.all()
        analysis = self._repo.get(novel.id) or NovelAnalysis(novel_id=novel.id)

        novel.mark_analysis_running()
        self._persist_novel(novel)
        # 各维度调用相互独立（仅读取 novel），并行执行以缩短整体耗时；
        # 每完成一个维度立即 upsert 进同一报告对象，让轮询可见增量进度。
        self._run_dimensions(novel, targets, active_analyzer, analysis, on_progress)

        self._repo.add(analysis)
        if analysis.is_complete:
            self._apply_metadata(novel, analysis)
            novel.mark_analysis_completed()
        self._persist_novel(novel)
        return analysis

    @staticmethod
    def _apply_metadata(novel: Novel, analysis: NovelAnalysis) -> None:
        """从分析报告自动提取检索元数据写回小说（供列表搜索/筛选）。

        取①题材定位维度的结构化字段：primary_genre→分类、tags+sub_genres→标签、
        summary→简介。维度缺失或字段为空时静默跳过，不覆盖已有元数据。
        """
        result = analysis.get(AnalysisDimension.GENRE_POSITIONING)
        if result is None or result.status != DimensionStatus.COMPLETED:
            return
        payload = result.payload or {}
        genre = str(payload.get("primary_genre", "") or "")
        description = str(payload.get("summary", "") or "")
        tags: list[str] = []
        for key in ("tags", "sub_genres"):
            value = payload.get(key)
            if isinstance(value, list):
                tags.extend(str(t) for t in value)
        novel.apply_metadata(genre=genre, tags=tags, description=description)

    def _run_dimensions(
        self,
        novel: Novel,
        targets: list[AnalysisDimension],
        analyzer: NovelAnalyzer,
        analysis: NovelAnalysis,
        on_progress: Callable[[NovelAnalysis], None] | None,
    ) -> None:
        def _one(dimension: AnalysisDimension) -> DimensionResult:
            result = DimensionResult(dimension=dimension)
            try:
                payload = analyzer.analyze_dimension(novel, dimension)
                result.complete(payload)
            except Exception as exc:  # noqa: BLE001 - 单维度失败不影响其它维度
                result.fail(str(exc))
            return result

        def _record(result: DimensionResult) -> None:
            analysis.upsert(result)
            # 增量落库：持久化模式下让 /analysis 轮询可见进度，并保证后台
            # 任务中途中断时已完成维度不丢失。
            self._repo.add(analysis)
            if on_progress is not None:
                on_progress(analysis)

        if len(targets) <= 1:
            for dimension in targets:
                _record(_one(dimension))
            return

        workers = min(len(targets), _MAX_PARALLEL_DIMENSIONS)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_one, dim): dim for dim in targets}
            for future in as_completed(futures):
                _record(future.result())

    def get_report(self, novel_id: str) -> NovelAnalysis | None:
        return self._repo.get(novel_id)
