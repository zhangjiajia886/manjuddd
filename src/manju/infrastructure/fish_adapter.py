"""Fish Audio TTS 适配器。

Fish Audio（https://api.fish.audio）提供文本转语音：POST /v1/tts，返回音频字节。
本适配器位于 infrastructure 层，向上实现 ModelGateway Port，输出以 base64 承载
音频，并附带音频格式与字节数。

约束：API Key 由构造参数（来自 Settings）传入，绝不硬编码或写入返回快照。
"""
import base64
import time

from manju.application.model_governance.gateways import (
    GatewayRequest,
    GatewayResponse,
)
from manju.infrastructure.http_client import request_bytes

PROVIDER_ID = "fish"


class FishAudioGateway:
    """Fish Audio TTS 网关：POST /v1/tts，返回音频二进制。

    payload 约定：text（必填），可选 reference_id（音色）、format（mp3/wav 等）。
    输出包含 audio_base64、audio_format、byte_size。
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.fish.audio",
        default_voice: str = "",
        timeout: float = 120.0,
    ) -> None:
        if not api_key:
            raise ValueError("FishAudioGateway requires an api_key")
        self._api_key = api_key
        self._base = base_url.rstrip("/")
        self._default_voice = default_voice
        self._timeout = timeout

    def invoke(self, request: GatewayRequest) -> GatewayResponse:
        raw = dict(request.payload)
        raw.pop("task", None)
        text = raw.pop("text", None) or raw.pop("prompt", "")
        reference_id = raw.pop("reference_id", None) or self._default_voice
        audio_format = raw.pop("format", "mp3")
        payload: dict[str, object] = {"text": str(text), "format": audio_format, **raw}
        if reference_id:
            payload["reference_id"] = reference_id

        started = time.perf_counter()
        audio_bytes, content_type = request_bytes(
            f"{self._base}/v1/tts", "POST", self._api_key, payload=payload,
            timeout=self._timeout, provider=PROVIDER_ID,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return GatewayResponse(
            output={
                "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
                "audio_format": audio_format,
                "content_type": content_type,
                "byte_size": len(audio_bytes),
            },
            latency_ms=latency_ms,
            cost=0.0,
        )
