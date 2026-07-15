"""§7.1 Infrastructure 职责边界守护测试。

声明：Infrastructure 只实现 Provider Adapter、Secret 读取、HTTP 签名与轮询。
本测试机器化固化该边界，防止业务/编排逻辑泄漏进适配器层：

1. Provider Adapter：实现 Gateway Port（具备 invoke），构造时读取 api_key/secret，
   缺失即拒绝；绝不硬编码密钥。
2. 职责不越界：adapter 模块不得依赖 domain 聚合或 application 服务（仅允许依赖
   Gateway Port、模型目录/Modality 值对象与 infra 内部 HTTP/签名工具）。
3. HTTP 签名：volc_sign 不持有密钥状态，AK/SK 逐次传入并产出鉴权头。
4. 轮询：异步图片网关具备提交+轮询直至完成的能力。
"""
import ast
import inspect
from pathlib import Path

import pytest

import manju.infrastructure as infra_pkg
from manju.infrastructure.ark_adapter import ArkVideoGateway
from manju.infrastructure.bailian_adapter import BailianImageGateway, BailianLLMGateway
from manju.infrastructure.comfyui_adapter import ComfyUIImageGateway
from manju.infrastructure.volc_sign import build_signed_headers

_INFRA_DIR = Path(infra_pkg.__file__).parent
_ADAPTER_FILES = sorted(_INFRA_DIR.glob("*_adapter.py")) + [
    _INFRA_DIR / "openai_compat.py",
]

# adapter 层允许依赖的 manju 子模块前缀（Gateway Port、目录/Modality 值对象、infra 内部工具）
_ALLOWED_IMPORT_PREFIXES = (
    "manju.application.model_governance.gateways",
    "manju.application.model_governance.catalog",
    "manju.application.vector_index",
    "manju.domain.model_governance.values",  # 仅 Modality 等值对象
    "manju.infrastructure.",
)


def _manju_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("manju"):
            modules.append(node.module)
        elif isinstance(node, ast.Import):
            modules.extend(a.name for a in node.names if a.name.startswith("manju"))
    return modules


@pytest.mark.parametrize("path", _ADAPTER_FILES, ids=lambda p: p.name)
def test_adapter_imports_stay_within_boundary(path: Path) -> None:
    for module in _manju_imports(path):
        assert module.startswith(_ALLOWED_IMPORT_PREFIXES), (
            f"{path.name} 越界依赖 {module}：adapter 不应依赖 domain 聚合或 application 服务"
        )


def test_adapter_does_not_import_domain_aggregates() -> None:
    """显式断言：没有适配器导入领域聚合或应用编排服务。"""
    forbidden = ("manju.domain.storyboard", "manju.domain.workflow", "manju.domain.character")
    for path in _ADAPTER_FILES:
        for module in _manju_imports(path):
            assert not module.startswith(forbidden), f"{path.name} 不应依赖 {module}"


def test_llm_gateway_implements_port() -> None:
    gateway = BailianLLMGateway(api_key="k-1")
    assert hasattr(gateway, "invoke")
    assert callable(gateway.invoke)


def test_gateway_requires_secret_from_constructor() -> None:
    with pytest.raises(ValueError, match="api_key"):
        BailianLLMGateway(api_key="")
    with pytest.raises(ValueError, match="api_key"):
        BailianImageGateway(api_key="")


def test_image_gateways_support_polling() -> None:
    """异步图片/视频网关具备提交+轮询能力（_submit / _poll）。"""
    for gateway_cls in (BailianImageGateway, ArkVideoGateway, ComfyUIImageGateway):
        assert hasattr(gateway_cls, "_poll"), f"{gateway_cls.__name__} 缺少轮询能力"
        assert hasattr(gateway_cls, "_submit"), f"{gateway_cls.__name__} 缺少提交能力"


def test_volc_sign_is_stateless_and_produces_auth_header() -> None:
    """火山签名不持有密钥状态，AK/SK 逐次传入并产出鉴权头。"""
    # 签名函数为纯函数（无类状态），参数包含 access_key/secret_key
    params = inspect.signature(build_signed_headers).parameters
    assert "access_key" in params
    assert "secret_key" in params

    headers = build_signed_headers(
        access_key="AK", secret_key="SK", host="visual.volcengineapi.com",
        region="cn-north-1", service="cv", action="CVProcess", version="2022-08-31",
        query={}, body=b"{}",
    )
    assert headers["Authorization"].startswith("HMAC-SHA256 Credential=AK/")
    assert "X-Date" in headers and "X-Content-Sha256" in headers


def test_volc_sign_is_deterministic_for_fixed_time() -> None:
    """同输入同时间戳产出同签名（可复现）。"""
    from datetime import UTC, datetime

    fixed = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    common = dict(
        access_key="AK", secret_key="SK", host="h", region="cn-north-1",
        service="cv", action="A", version="V", query={"k": "v"}, body=b"{}",
    )
    a = build_signed_headers(**common, now=fixed)
    b = build_signed_headers(**common, now=fixed)
    assert a["Authorization"] == b["Authorization"]
