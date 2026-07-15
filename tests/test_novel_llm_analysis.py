"""真实 LLM 小说分析链路测试（二期 M-A2 真实化）。

覆盖：
- LLMNovelAnalyzer 经网关产出结构化 payload；解析 ```json 围栏与噪声。
- 解析失败抛错，由 NovelAnalysisService 记为该维度失败。
- LLMProviderFactory 依据 Settings 暴露/隐藏供应商、解析默认模型、构造网关。
- /novels/{id}/analyze 传 provider_id 时走真实分析器；/llm/providers 列表。
"""
from __future__ import annotations

import json

import pytest

from manju.application.model_governance.gateways import GatewayRequest, GatewayResponse
from manju.application.novel.analysis_service import (
    InMemoryNovelAnalysisRepository,
    NovelAnalysisService,
)
from manju.application.novel.analysis_ports import FakeNovelAnalyzer
from manju.application.novel.llm_analyzer import LLMNovelAnalyzer
from manju.bootstrap.settings import Settings
from manju.domain.novel import AnalysisStatus, Novel
from manju.domain.novel_analysis import AnalysisDimension
from manju.infrastructure.llm_provider_factory import LLMProviderFactory


def _novel() -> Novel:
    raw = "\n".join(f"第{i}章 标题{i}\n正文内容{i}" for i in range(1, 13))
    return Novel.create(title="测试小说", author="佚名", raw_content=raw)


class _StubGateway:
    """记录最近一次请求并按维度返回预设 JSON 文本的 Fake 网关。"""

    def __init__(self, text: str) -> None:
        self._text = text
        self.last_request: GatewayRequest | None = None

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        self.last_request = request
        return GatewayResponse(output={"text": self._text}, latency_ms=1.0, cost=0.0)


def test_llm_analyzer_parses_plain_json():
    gw = _StubGateway('{"summary": "强情节都市逆袭", "primary_genre": "都市"}')
    analyzer = LLMNovelAnalyzer(gw, provider_id="aipro", model_id="claude")
    payload = analyzer.analyze_dimension(_novel(), AnalysisDimension.GENRE_POSITIONING)
    assert payload["summary"] == "强情节都市逆袭"
    assert payload["primary_genre"] == "都市"
    # 请求确实携带选定模型与系统/用户消息
    assert gw.last_request is not None
    assert gw.last_request.model_id == "claude"
    messages = gw.last_request.payload["messages"]
    assert messages[0]["role"] == "system"
    assert "JSON" in messages[1]["content"]


def test_llm_analyzer_parses_fenced_json():
    fenced = "```json\n" + json.dumps({"summary": "ok", "tags": ["a"]}) + "\n```"
    analyzer = LLMNovelAnalyzer(_StubGateway(fenced), provider_id="aipro", model_id="m")
    payload = analyzer.analyze_dimension(_novel(), AnalysisDimension.MARKET_SELLING)
    assert payload["summary"] == "ok"


def test_llm_analyzer_extracts_json_from_noise():
    noisy = "分析如下：\n{\"summary\": \"x\"}\n以上。"
    analyzer = LLMNovelAnalyzer(_StubGateway(noisy), provider_id="aipro", model_id="m")
    payload = analyzer.analyze_dimension(_novel(), AnalysisDimension.WORLDVIEW)
    assert payload["summary"] == "x"


def test_llm_analyzer_invalid_json_raises():
    analyzer = LLMNovelAnalyzer(_StubGateway("完全不是 JSON"), provider_id="aipro", model_id="m")
    with pytest.raises(ValueError):
        analyzer.analyze_dimension(_novel(), AnalysisDimension.COMMERCIAL)


def test_service_records_failure_when_model_returns_garbage():
    novel = _novel()
    analyzer = LLMNovelAnalyzer(_StubGateway("noise"), provider_id="aipro", model_id="m")
    service = NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())
    analysis = service.analyze(
        novel, [AnalysisDimension.GENRE_POSITIONING], analyzer=analyzer
    )
    result = analysis.get(AnalysisDimension.GENRE_POSITIONING)
    assert result is not None and result.status.value == "failed"
    assert novel.analysis_status == AnalysisStatus.RUNNING


def test_service_uses_real_analyzer_when_provided():
    novel = _novel()
    gw = _StubGateway(json.dumps({"summary": "真实模型产出"}))
    analyzer = LLMNovelAnalyzer(gw, provider_id="aipro", model_id="claude")
    service = NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())
    analysis = service.analyze(
        novel, [AnalysisDimension.GENRE_POSITIONING], analyzer=analyzer
    )
    result = analysis.get(AnalysisDimension.GENRE_POSITIONING)
    assert result is not None and result.payload["summary"] == "真实模型产出"


# -- LLMProviderFactory --------------------------------------------------------

def test_factory_lists_only_configured_providers():
    settings = Settings(
        bailian_api_key="bk",
        aipro_api_key="k", aipro_base_url="https://x/v1", aipro_default_model="claude-x",
    )
    factory = LLMProviderFactory(settings)
    providers = factory.list_providers()
    ids = [p.provider_id for p in providers]
    # 百炼为主供应商，位列第一（即默认供应商）。
    assert ids[0] == "bailian"
    assert set(ids) == {"bailian", "aipro"}
    assert factory.is_configured("bailian")
    assert not factory.is_configured("unknown")


def test_factory_hides_provider_without_key():
    factory = LLMProviderFactory(Settings(bailian_api_key="", aipro_api_key=""))
    assert factory.list_providers() == []
    assert factory.default_provider() is None


def test_factory_resolves_default_model():
    settings = Settings(aipro_api_key="k", aipro_default_model="claude-x")
    factory = LLMProviderFactory(settings)
    assert factory.resolve_model("aipro", None) == "claude-x"
    assert factory.resolve_model("aipro", "gpt-4o") == "gpt-4o"


def test_factory_build_gateway_unconfigured_raises():
    factory = LLMProviderFactory(Settings(bailian_api_key=""))
    with pytest.raises(ValueError):
        factory.build_gateway("bailian")


def test_factory_unknown_provider_raises():
    factory = LLMProviderFactory(Settings())
    with pytest.raises(ValueError):
        factory.build_gateway("does-not-exist")


# -- API 集成：选择供应商走真实分析器 -----------------------------------------

from fastapi.testclient import TestClient  # noqa: E402

from manju.interfaces.api.container import (  # noqa: E402
    Container,
    reset_container,
    set_container,
)
from manju.interfaces.api.main import create_app  # noqa: E402


class _StubAnalyzerContainer(Container):
    """容器子类：build_novel_analyzer 返回固定 JSON 的桩分析器，避免真实网络。"""

    def build_novel_analyzer(self, provider_id, model_id=None):
        if provider_id == "unconfigured":
            raise ValueError("provider is not configured")
        return LLMNovelAnalyzer(
            _StubGateway(json.dumps({"summary": f"{provider_id}:{model_id}"})),
            provider_id=provider_id,
            model_id=model_id or "default-model",
        )


@pytest.fixture()
def stub_client() -> TestClient:
    set_container(_StubAnalyzerContainer())
    yield TestClient(create_app())
    reset_container()


def _upload(client: TestClient) -> dict:
    resp = client.post(
        "/novels",
        json={"title": "雨夜", "author": "佚名", "content": "第1章 初遇\n正文。"},
    )
    assert resp.status_code == 201
    return resp.json()


def test_list_llm_providers_endpoint(stub_client: TestClient):
    resp = stub_client.get("/llm/providers")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_analyze_with_provider_uses_real_analyzer(stub_client: TestClient):
    novel = _upload(stub_client)
    resp = stub_client.post(
        f"/novels/{novel['id']}/analyze",
        json={
            "dimensions": ["genre_positioning"],
            "provider_id": "aipro",
            "model_id": "claude-x",
        },
    )
    assert resp.status_code == 200
    dim = resp.json()["dimensions"][0]
    assert dim["status"] == "completed"
    assert dim["payload"]["summary"] == "aipro:claude-x"


def test_analyze_with_unconfigured_provider_400(stub_client: TestClient):
    novel = _upload(stub_client)
    resp = stub_client.post(
        f"/novels/{novel['id']}/analyze",
        json={"dimensions": ["genre_positioning"], "provider_id": "unconfigured"},
    )
    assert resp.status_code == 400


def test_analyze_without_provider_uses_default_fake(stub_client: TestClient):
    """不传 provider 时回退默认 FakeNovelAnalyzer，保持既有行为。"""
    novel = _upload(stub_client)
    resp = stub_client.post(
        f"/novels/{novel['id']}/analyze", json={"dimensions": ["genre_positioning"]}
    )
    assert resp.status_code == 200
    assert resp.json()["dimensions"][0]["status"] == "completed"


# -- AnalysisJobManager 单元测试（异步任务编排）-------------------------------

from manju.application.novel.analysis_job_manager import (  # noqa: E402
    AnalysisJobManager,
    JobStatus,
)
from manju.application.novel.analysis_service import (  # noqa: E402
    NovelAnalysisService,
)
from manju.application.novel.analysis_ports import FakeNovelAnalyzer  # noqa: E402


def _wait(manager: AnalysisJobManager, job_id: str, tries: int = 200):
    import time

    for _ in range(tries):
        job = manager.get(job_id)
        assert job is not None
        if job.status in (JobStatus.COMPLETED, JobStatus.FAILED):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_job_manager_completes_with_default_analyzer():
    novel = _novel()
    service = NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())
    manager = AnalysisJobManager(service)
    started = manager.start(novel, None, lambda: None)
    assert started.status in (JobStatus.QUEUED, JobStatus.RUNNING)
    assert started.total == 9
    done = _wait(manager, started.job_id)
    assert done.status == JobStatus.COMPLETED
    assert done.completed == 9


def test_job_manager_marks_failed_when_builder_raises():
    novel = _novel()
    service = NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())
    manager = AnalysisJobManager(service)

    def _bad_builder():
        raise ValueError("provider not configured")

    started = manager.start(novel, [AnalysisDimension.GENRE_POSITIONING], _bad_builder)
    done = _wait(manager, started.job_id)
    assert done.status == JobStatus.FAILED
    assert "not configured" in done.error


def test_job_manager_unknown_job_returns_none():
    service = NovelAnalysisService(FakeNovelAnalyzer(), InMemoryNovelAnalysisRepository())
    assert AnalysisJobManager(service).get("nope") is None
