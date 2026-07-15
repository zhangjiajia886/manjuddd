from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from manju.application.model_governance.gateways import GatewayRequest
from manju.infrastructure.ark_adapter import ArkVideoGateway
from manju.infrastructure.bailian_adapter import BailianImageGateway
from manju.infrastructure.comfyui_adapter import ComfyUIImageGateway
from manju.infrastructure.fish_adapter import FishAudioGateway
from manju.infrastructure.jimeng_adapter import JimengImageGateway


def _load_env_local() -> None:
    path = Path(__file__).resolve().parents[1] / ".env.local"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def _print_result(kind: str, ok: bool, payload: dict[str, Any]) -> int:
    print(json.dumps({"kind": kind, "ok": ok, **payload}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


def test_tts() -> int:
    fish_api_key = _env("FISH_API_KEY") or _env("fish_api_key")
    fish_api_url = _env("FISH_API_URL") or _env("fish_api_url") or "https://api.fish.audio"
    fish_voice = _env("FISH_DEFAULT_VOICE") or _env("fish_default_voice")
    southgrid_host = _env("SOUTHGRID_TTS_HOST") or _env("southgrid_tts_host")
    southgrid_model = _env("SOUTHGRID_TTS_MODEL") or _env("southgrid_tts_model")
    southgrid_api_key = _env("SOUTHGRID_TTS_API_KEY") or _env("southgrid_tts_api_key") or _env("LLM_API_KEY") or _env("llm_api_key")
    southgrid_custcode = _env("SOUTHGRID_TTS_CUSTCODE") or _env("southgrid_tts_custcode") or _env("LLM_CUSTCODE") or _env("llm_custcode")
    southgrid_componentcode = _env("SOUTHGRID_TTS_COMPONENTCODE") or _env("southgrid_tts_componentcode") or _env("LLM_COMPONENTCODE") or _env("llm_componentcode")

    if fish_api_key:
        gateway = FishAudioGateway(
            api_key=fish_api_key,
            base_url=fish_api_url,
            default_voice=fish_voice,
        )
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="audio.tts.generate",
                provider_id="fish",
                model_id="fish-tts",
                payload={"text": "你好，这是 TTS 可用性测试。"},
            )
        )
        output = response.output
        return _print_result(
            "tts",
            bool(output.get("audio_base64")),
            {
                "provider": "fish",
                "byte_size": output.get("byte_size"),
                "content_type": output.get("content_type"),
                "latency_ms": response.latency_ms,
            },
        )

    if southgrid_host and southgrid_model and southgrid_api_key and southgrid_custcode and southgrid_componentcode:
        from manju.infrastructure.southgrid_adapter import SouthGridGateway

        gateway = SouthGridGateway(
            host=southgrid_host,
            api_key=southgrid_api_key,
            custcode=southgrid_custcode,
            componentcode=southgrid_componentcode,
        )
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="audio.tts.generate",
                provider_id="southgrid",
                model_id=southgrid_model,
                payload={"input": "你好，这是 TTS 可用性测试。"},
            )
        )
        return _print_result(
            "tts",
            True,
            {
                "provider": "southgrid",
                "latency_ms": response.latency_ms,
                "response_keys": sorted(response.output.keys()),
            },
        )

    return _print_result(
        "tts",
        False,
        {"error": "未找到可用的 TTS 配置（Fish 或 SouthGrid）"},
    )


def test_image(provider: str = "auto") -> int:
    bailian_api_key = _env("BAILIAN_API_KEY") or _env("bailian_api_key")
    bailian_image_model = _env("BAILIAN_IMAGE_MODEL") or _env("bailian_image_model") or "wanx2.1-t2i-turbo"
    bailian_dashscope_base = _env("BAILIAN_DASHSCOPE_BASE") or _env("bailian_dashscope_base") or "https://dashscope.aliyuncs.com"
    if provider in {"auto", "bailian"} and bailian_api_key:
        gateway = BailianImageGateway(
            api_key=bailian_api_key,
            dashscope_base=bailian_dashscope_base,
        )
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="image.generate",
                provider_id="bailian",
                model_id=bailian_image_model,
                payload={"prompt": "一只蹲坐在书桌上的黑猫，电影感，写实", "size": "1024*1024", "n": 1},
            )
        )
        output = response.output
        return _print_result(
            "image",
            bool(output.get("image_urls")),
            {
                "provider": "bailian",
                "model": bailian_image_model,
                "latency_ms": response.latency_ms,
                "image_url_count": len(output.get("image_urls", [])),
            },
        )

    if provider in {"auto", "jimeng"} and (_env("JIMENG_ENABLED") or _env("jimeng_enabled")).lower() in {"1", "true", "yes", "on"}:
        ak = _env("JIMENG_AK") or _env("jimeng_ak")
        sk = _env("JIMENG_SK") or _env("jimeng_sk")
        host = _env("JIMENG_HOST") or _env("jimeng_host") or "visual.volcengineapi.com"
        region = _env("JIMENG_REGION") or _env("jimeng_region") or "cn-north-1"
        req_key = _env("JIMENG_LEGACY_REQ_KEY") or _env("jimeng_legacy_req_key") or "jimeng_high_aes_general_v21_L"
        gateway = JimengImageGateway(
            access_key=ak,
            secret_key=sk,
            host=host,
            region=region,
            req_key=req_key,
        )
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="image.generate",
                provider_id="jimeng",
                model_id="jimeng-image",
                payload={"prompt": "一只蹲坐在书桌上的黑猫，电影感，写实"},
            )
        )
        output = response.output
        ok = bool(output.get("image_urls") or output.get("binary_data_base64"))
        return _print_result(
            "image",
            ok,
            {
                "provider": "jimeng",
                "latency_ms": response.latency_ms,
                "image_url_count": len(output.get("image_urls", [])),
                "base64_count": len(output.get("binary_data_base64", [])),
            },
        )

    comfyui_enabled = (_env("COMFYUI_ENABLED") or _env("comfyui_enabled")).lower() in {"1", "true", "yes", "on"}
    comfyui_url = _env("COMFYUI_URL") or _env("comfyui_url")
    comfyui_workflow = _env("COMFYUI_WORKFLOW_JSON") or _env("comfyui_workflow_json")
    if comfyui_enabled and comfyui_url and comfyui_workflow:
        gateway = ComfyUIImageGateway(base_url=comfyui_url)
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="image.generate",
                provider_id="comfyui",
                model_id="comfyui-workflow",
                payload={"workflow": json.loads(comfyui_workflow)},
            )
        )
        output = response.output
        return _print_result(
            "image",
            bool(output.get("image_filenames")),
            {
                "provider": "comfyui",
                "latency_ms": response.latency_ms,
                "image_filenames": output.get("image_filenames", []),
            },
        )

    return _print_result(
        "image",
        False,
        {"error": "未找到可用的图片模型配置（Bailian、Jimeng 或 ComfyUI+workflow）"},
    )


def test_video() -> int:
    api_key = _env("ARK_API_KEY") or _env("ark_api_key")
    model = _env("ARK_VIDEO_MODEL") or _env("ark_video_model")
    base_url = _env("ARK_BASE_URL") or _env("ark_base_url") or "https://ark.cn-beijing.volces.com/api/v3"
    if not api_key or not model:
        return _print_result("video", False, {"error": "未找到可用的视频模型配置；当前仓库仅实现 ARK 视频适配器，未实现百炼视频适配器"})

    gateway = ArkVideoGateway(api_key=api_key, base_url=base_url)
    response = gateway.invoke(
        GatewayRequest(
            call_point_id="video.generate",
            provider_id="ark",
            model_id=model,
            payload={"prompt": "一只黑猫在霓虹夜雨中缓慢回头，电影感短视频"},
        )
    )
    output = response.output
    return _print_result(
        "video",
        bool(output.get("video_url")),
        {
            "provider": "ark",
            "latency_ms": response.latency_ms,
            "video_url": output.get("video_url", ""),
        },
    )


def main() -> int:
    _load_env_local()
    parser = argparse.ArgumentParser(description="Smoke test real TTS / image / video model adapters")
    parser.add_argument("kind", choices=["tts", "image", "video", "all"])
    parser.add_argument("--provider", choices=["auto", "bailian", "jimeng", "ark"], default="auto")
    args = parser.parse_args()

    runners = {
        "tts": test_tts,
        "image": lambda: test_image(args.provider),
        "video": test_video,
    }

    if args.kind != "all":
        return runners[args.kind]()

    codes = [runner() for runner in runners.values()]
    return 0 if all(code == 0 for code in codes) else 1


if __name__ == "__main__":
    sys.exit(main())
