"""百炼（DashScope）真实联调测试。

默认跳过。设置 BAILIAN_LIVE=1 且配置 BAILIAN_API_KEY 后运行：

    BAILIAN_LIVE=1 BAILIAN_API_KEY=sk-xxx python -m pytest tests/test_bailian_live.py -q
"""
import os

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure.bailian_adapter import (
    BailianImageGateway,
    BailianLLMGateway,
)

pytestmark = pytest.mark.skipif(
    os.getenv("BAILIAN_LIVE") != "1",
    reason="set BAILIAN_LIVE=1 to run live bailian integration test",
)


def _api_key() -> str:
    key = os.getenv("BAILIAN_API_KEY", "")
    if not key:
        pytest.skip("BAILIAN_API_KEY not set")
    return key


def test_live_llm_chat() -> None:
    gateway = BailianLLMGateway(api_key=_api_key())
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="story.intent.analysis", provider_id="bailian",
            model_id=os.getenv("BAILIAN_LLM_MODEL", "qwen-plus"),
            payload={"prompt": "只回复两个字：成功"},
        )
    )
    assert result.output["text"]


def test_live_image_synthesis() -> None:
    gateway = BailianImageGateway(api_key=_api_key())
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="shot.image.generate", provider_id="bailian",
            model_id=os.getenv("BAILIAN_IMAGE_MODEL", "wanx2.1-t2i-turbo"),
            payload={"prompt": "一只可爱的橘猫", "size": "1024*1024", "n": 1},
        )
    )
    assert result.output["image_urls"]
    assert result.output["image_urls"][0].startswith("http")
