"""即梦（Jimeng）真实联调测试。

默认跳过。设置 JIMENG_LIVE=1 且配置 JIMENG_AK / JIMENG_SK 后运行：

    JIMENG_LIVE=1 JIMENG_AK=... JIMENG_SK=... python -m pytest tests/test_jimeng_live.py -q
"""
import os

import pytest

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure.jimeng_adapter import JimengImageGateway

pytestmark = pytest.mark.skipif(
    os.getenv("JIMENG_LIVE") != "1",
    reason="set JIMENG_LIVE=1 to run live jimeng integration test",
)


def test_live_image_submit_and_poll() -> None:
    ak = os.getenv("JIMENG_AK", "")
    sk = os.getenv("JIMENG_SK", "")
    if not ak or not sk:
        pytest.skip("JIMENG_AK / JIMENG_SK not set")

    gateway = JimengImageGateway(
        access_key=ak,
        secret_key=sk,
        region=os.getenv("JIMENG_REGION", "cn-north-1"),
        host=os.getenv("JIMENG_HOST", "visual.volcengineapi.com"),
        req_key=os.getenv("JIMENG_LEGACY_REQ_KEY", "jimeng_high_aes_general_v21_L"),
        poll_interval=3,
        max_poll_seconds=120,
    )
    result = gateway.invoke(
        GatewayRequest(
            call_point_id="shot.image.generate",
            provider_id="jimeng",
            model_id="jimeng",
            payload={"prompt": "一只可爱的橘猫", "width": 768, "height": 1024},
        )
    )
    data = result.output["raw"].get("data", {})
    # 账号可能返回 URL 或 base64，至少应产出其中之一
    assert result.output["image_urls"] or data.get("binary_data_base64")
