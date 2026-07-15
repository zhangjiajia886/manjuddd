from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from manju.application.model_governance.gateways import GatewayRequest
from manju.bootstrap.settings import Settings
from manju.infrastructure.ark_adapter import ArkVideoGateway
from manju.infrastructure.bailian_adapter import BailianImageGateway
from manju.infrastructure.comfyui_adapter import ComfyUIImageGateway
from manju.infrastructure.fish_adapter import FishAudioGateway
from manju.infrastructure.jimeng_adapter import JimengImageGateway
from manju.infrastructure.southgrid_adapter import SouthGridGateway


@dataclass(frozen=True)
class ModelTestParamOption:
    value: str
    label: str


@dataclass(frozen=True)
class ModelTestParamField:
    """差异化参数字段元数据，供前端动态渲染表单。"""

    key: str
    label: str
    type: str  # text | number | select
    default: object | None = None
    options: tuple[ModelTestParamOption, ...] = ()
    min: float | None = None
    max: float | None = None
    help: str = ""


@dataclass(frozen=True)
class ModelTestItem:
    id: str
    category: str
    category_label: str
    provider_id: str
    provider_label: str
    model_label: str
    model_id: str | None
    supported: bool
    configured: bool
    ready: bool
    missing_requirements: list[str]
    notes: str = ""
    supports_prompt: bool = True
    supports_reference_image: bool = False
    default_prompt: str = ""
    param_schema: tuple[ModelTestParamField, ...] = ()
    # 预设测试案例：供前端一键填充 prompt（图片类主推修仙/仙侠主题）。
    prompt_presets: tuple[str, ...] = ()
    # 可选模型目录：同一供应商下可切换的具体 model_id（value=model_id，label=展示名）。
    # 为空时前端不渲染下拉，回退到 item.model_id。
    model_options: tuple[ModelTestParamOption, ...] = ()


@dataclass(frozen=True)
class ModelTestRunInput:
    """测试执行入参：均可选，缺省回退各模型默认。"""

    prompt: str | None = None
    reference_image_base64: str | None = None
    params: dict[str, object] = field(default_factory=dict)
    # 可选覆盖模型：用户在模型目录中选定的具体 model_id，缺省回退 item 默认。
    model_id: str | None = None


@dataclass(frozen=True)
class ModelTestRunResult:
    item_id: str
    category: str
    provider_id: str
    succeeded: bool
    latency_ms: float | None
    summary: str
    response_snapshot: dict[str, object]
    error: str | None = None


@dataclass(frozen=True)
class ModelTestHistoryEntry:
    """历史测试记录：留存入参与结果，供回看。"""

    id: str
    item_id: str
    category: str
    provider_id: str
    prompt: str
    params: dict[str, object]
    has_reference_image: bool
    succeeded: bool
    latency_ms: float | None
    summary: str
    response_snapshot: dict[str, object]
    error: str | None
    created_at: str


_DEFAULT_IMAGE_PROMPT = "一只蹲坐在书桌上的黑猫，电影感，写实"
_DEFAULT_VIDEO_PROMPT = "一只黑猫在霓虹夜雨中缓慢回头，电影感短视频"
_DEFAULT_TTS_TEXT = "你好，这是 TTS 可用性测试。"

# 图片类预设测试案例：以修仙/仙侠主题为主，兼顾不同构图与光影。
_IMAGE_PROMPT_PRESETS = (
    "青衣少年御剑破云，脚踏飞剑穿行于云海仙山之间，仙气缭绕，国风水墨，电影级光影",
    "古装女修盘膝于灵泉之上参悟，周身金色符文流转，丹田灵光乍现，唯美仙侠，超写实",
    "上古洞府深处，一柄古剑悬于石台，剑身雷纹涌动，紫气东来，暗调氛围，高细节",
    "雪山之巅白衣剑修独立，长发与衣袂随风起舞，身后万丈金色佛光，仙侠意境，8K 超清",
    "炼丹房内丹炉紫烟升腾，赤色火焰缠绕丹药，老者拂尘轻挥，古典东方仙侠，写实质感",
    "一只蹲坐在书桌上的黑猫，电影感，写实",
)

# 视频类预设：仙侠动态镜头。
_VIDEO_PROMPT_PRESETS = (
    "白衣剑修御剑腾空，剑气纵横劈开云海，镜头环绕仰拍，仙侠电影感短视频",
    "女修指尖凝聚灵力光球缓缓升起，周身符文流转，唯美慢镜头，仙侠氛围",
    "一只黑猫在霓虹夜雨中缓慢回头，电影感短视频",
)

_TTS_PROMPT_PRESETS = (
    "你好，这是 TTS 可用性测试。",
    "仙路漫漫，唯有心诚者可窥天机。",
    "欢迎来到漫剧世界，让我们一起开启这段旅程。",
)

# 百炼/DashScope 文生图精选模型目录（可迭代扩充；非声称全部）。
# 百炼无稳定的公开「列出全部模型」REST，故内置主流可选 model_id。
_BAILIAN_IMAGE_MODELS = (
    ModelTestParamOption(value="wan2.2-t2i-flash", label="通义万相 2.2 文生图 Flash（快）"),
    ModelTestParamOption(value="wan2.2-t2i-plus", label="通义万相 2.2 文生图 Plus（高质）"),
    ModelTestParamOption(value="wanx2.1-t2i-turbo", label="通义万相 2.1 Turbo"),
    ModelTestParamOption(value="wanx2.1-t2i-plus", label="通义万相 2.1 Plus"),
    ModelTestParamOption(value="wanx2.0-t2i-turbo", label="通义万相 2.0 Turbo"),
    ModelTestParamOption(value="flux-schnell", label="FLUX schnell（快）"),
    ModelTestParamOption(value="flux-dev", label="FLUX dev"),
    ModelTestParamOption(value="flux-merged", label="FLUX merged"),
)

# 百炼图生图（处理参考图）精选模型。
_BAILIAN_I2I_MODELS = (
    ModelTestParamOption(value="wanx2.1-imageedit", label="通义万相图像编辑（图生图）"),
)

# ARK（豆包）视频精选模型。
_ARK_VIDEO_MODELS = (
    ModelTestParamOption(value="doubao-seedance-1-0-pro-250528", label="Seedance 1.0 Pro"),
    ModelTestParamOption(value="doubao-seedance-1-0-lite-t2v-250428", label="Seedance 1.0 Lite 文生视频"),
    ModelTestParamOption(value="doubao-seedance-1-0-lite-i2v-250428", label="Seedance 1.0 Lite 图生视频"),
)

_IMAGE_SIZE_OPTIONS = (
    ModelTestParamOption(value="1024*1024", label="1024×1024（方图）"),
    ModelTestParamOption(value="1280*720", label="1280×720（横屏）"),
    ModelTestParamOption(value="720*1280", label="720×1280（竖屏）"),
)

_BAILIAN_IMAGE_PARAMS = (
    ModelTestParamField(
        key="size", label="尺寸", type="select",
        default="1024*1024", options=_IMAGE_SIZE_OPTIONS,
    ),
    ModelTestParamField(
        key="n", label="生成数量", type="number", default=1, min=1, max=4,
    ),
)

_JIMENG_IMAGE_PARAMS = (
    ModelTestParamField(
        key="width", label="宽", type="number", default=1024, min=512, max=2048,
    ),
    ModelTestParamField(
        key="height", label="高", type="number", default=1024, min=512, max=2048,
    ),
)

_ARK_VIDEO_PARAMS = (
    ModelTestParamField(
        key="ratio", label="画面比例", type="select", default="16:9",
        options=(
            ModelTestParamOption(value="16:9", label="16:9 横屏"),
            ModelTestParamOption(value="9:16", label="9:16 竖屏"),
            ModelTestParamOption(value="1:1", label="1:1 方形"),
        ),
    ),
)

_TTS_PARAMS = (
    ModelTestParamField(
        key="speed", label="语速", type="number", default=1.0, min=0.5, max=2.0,
        help="1.0 为正常语速",
    ),
)


class ModelTestService:
    # 历史留存上限（每模型），避免内存无界增长。
    _HISTORY_LIMIT = 50

    def __init__(self, settings_provider: Callable[[], Settings]) -> None:
        self._settings_provider = settings_provider
        # 进程内历史：item_id -> 最新在前的记录列表。
        self._history: dict[str, list[ModelTestHistoryEntry]] = {}

    def list_items(self) -> list[ModelTestItem]:
        settings = self._settings_provider()
        return [
            self._fish_tts(settings),
            self._southgrid_tts(settings),
            self._bailian_image(settings),
            self._jimeng_image(settings),
            self._comfyui_image(settings),
            self._ark_video(settings),
            self._bailian_video_placeholder(),
        ]

    def get_item(self, item_id: str) -> ModelTestItem:
        for item in self.list_items():
            if item.id == item_id:
                return item
        raise ValueError(f"unknown model test item: {item_id}")

    def history(self, item_id: str) -> list[ModelTestHistoryEntry]:
        return list(self._history.get(item_id, []))

    def run(
        self, item_id: str, run_input: ModelTestRunInput | None = None
    ) -> ModelTestRunResult:
        run_input = run_input or ModelTestRunInput()
        item = self.get_item(item_id)
        if not item.supported:
            return self._record(
                item,
                run_input,
                ModelTestRunResult(
                    item_id=item.id,
                    category=item.category,
                    provider_id=item.provider_id,
                    succeeded=False,
                    latency_ms=None,
                    summary="当前仓库未实现该模型测试能力",
                    response_snapshot={},
                    error=item.notes or "unsupported",
                ),
            )
        if not item.ready:
            return self._record(
                item,
                run_input,
                ModelTestRunResult(
                    item_id=item.id,
                    category=item.category,
                    provider_id=item.provider_id,
                    succeeded=False,
                    latency_ms=None,
                    summary="缺少必要配置，未执行真实测试",
                    response_snapshot={},
                    error=", ".join(item.missing_requirements) or "not configured",
                ),
            )
        settings = self._settings_provider()
        runner = {
            "tts.fish": lambda: self._run_fish_tts(settings, run_input),
            "tts.southgrid": lambda: self._run_southgrid_tts(settings, run_input),
            "image.bailian": lambda: self._run_bailian_image(settings, run_input),
            "image.jimeng": lambda: self._run_jimeng_image(settings, run_input),
            "image.comfyui": lambda: self._run_comfyui_image(settings, run_input),
            "video.ark": lambda: self._run_ark_video(settings, run_input),
        }.get(item_id)
        if runner is None:
            raise ValueError(f"no runner for item: {item_id}")
        return self._record(item, run_input, runner())

    # -- 入参解析辅助 ------------------------------------------------------
    @staticmethod
    def _prompt(run_input: ModelTestRunInput, default: str) -> str:
        text = (run_input.prompt or "").strip()
        return text or default

    @staticmethod
    def _param(
        run_input: ModelTestRunInput, key: str, default: object
    ) -> object:
        value = run_input.params.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            return default
        return value

    @staticmethod
    def _model_id(run_input: ModelTestRunInput, default: str | None) -> str | None:
        """选定模型优先，缺省回退各模型默认 model_id。"""
        chosen = (run_input.model_id or "").strip()
        return chosen or default

    def _record(
        self,
        item: ModelTestItem,
        run_input: ModelTestRunInput,
        result: ModelTestRunResult,
    ) -> ModelTestRunResult:
        """把本次测试入参与结果留存到进程内历史（最新在前，按上限截断）。"""
        entry = ModelTestHistoryEntry(
            id=str(uuid4()),
            item_id=item.id,
            category=item.category,
            provider_id=item.provider_id,
            prompt=self._prompt(run_input, item.default_prompt),
            params=dict(run_input.params),
            has_reference_image=bool(run_input.reference_image_base64),
            succeeded=result.succeeded,
            latency_ms=result.latency_ms,
            summary=result.summary,
            response_snapshot=dict(result.response_snapshot),
            error=result.error,
            created_at=datetime.now(UTC).isoformat(),
        )
        bucket = self._history.setdefault(item.id, [])
        bucket.insert(0, entry)
        del bucket[self._HISTORY_LIMIT :]
        return result

    @staticmethod
    def _is_set(value: str) -> bool:
        return bool(str(value or "").strip())

    def _fish_tts(self, s: Settings) -> ModelTestItem:
        missing = []
        if not self._is_set(s.fish_api_key):
            missing.append("fish_api_key")
        return ModelTestItem(
            id="tts.fish",
            category="tts",
            category_label="TTS",
            provider_id="fish",
            provider_label="Fish Audio",
            model_label="Fish TTS",
            model_id="fish-tts",
            supported=True,
            configured=not missing,
            ready=not missing,
            missing_requirements=missing,
            notes="官方测试流程：最小文本转语音请求",
            default_prompt=_DEFAULT_TTS_TEXT,
            param_schema=_TTS_PARAMS,
            prompt_presets=_TTS_PROMPT_PRESETS,
        )

    def _southgrid_tts(self, s: Settings) -> ModelTestItem:
        missing = [
            key for key, ok in {
                "southgrid_tts_host": self._is_set(s.southgrid_tts_host),
                "southgrid_tts_model": self._is_set(s.southgrid_tts_model),
                "llm_api_key": self._is_set(s.llm_api_key),
                "llm_custcode": self._is_set(s.llm_custcode),
                "llm_componentcode": self._is_set(s.llm_componentcode),
            }.items() if not ok
        ]
        return ModelTestItem(
            id="tts.southgrid",
            category="tts",
            category_label="TTS",
            provider_id="southgrid",
            provider_label="SouthGrid",
            model_label="SouthGrid TTS",
            model_id=s.southgrid_tts_model or None,
            supported=True,
            configured=not missing,
            ready=not missing,
            missing_requirements=missing,
            notes="官方测试流程：predict 网关最小 input 请求",
            default_prompt=_DEFAULT_TTS_TEXT,
            param_schema=_TTS_PARAMS,
            prompt_presets=_TTS_PROMPT_PRESETS,
        )

    def _bailian_image(self, s: Settings) -> ModelTestItem:
        missing = []
        if not self._is_set(s.bailian_api_key):
            missing.append("bailian_api_key")
        return ModelTestItem(
            id="image.bailian",
            category="image",
            category_label="图片生成",
            provider_id="bailian",
            provider_label="Bailian",
            model_label="百炼图片",
            model_id=s.bailian_image_model,
            supported=True,
            configured=not missing,
            ready=not missing,
            missing_requirements=missing,
            notes="官方测试流程：text2image 异步提交 + 轮询；上传参考图则走图生图",
            default_prompt=_DEFAULT_IMAGE_PROMPT,
            param_schema=_BAILIAN_IMAGE_PARAMS,
            prompt_presets=_IMAGE_PROMPT_PRESETS,
            supports_reference_image=True,
            model_options=_BAILIAN_IMAGE_MODELS,
        )

    def _jimeng_image(self, s: Settings) -> ModelTestItem:
        missing = [
            key for key, ok in {
                "jimeng_enabled": s.jimeng_enabled,
                "jimeng_ak": self._is_set(s.jimeng_ak),
                "jimeng_sk": self._is_set(s.jimeng_sk),
            }.items() if not ok
        ]
        return ModelTestItem(
            id="image.jimeng",
            category="image",
            category_label="图片生成",
            provider_id="jimeng",
            provider_label="Jimeng",
            model_label="即梦图片",
            model_id="jimeng_high_aes_general_v21_L",
            supported=True,
            configured=not missing,
            ready=not missing,
            missing_requirements=missing,
            notes="官方测试流程：Visual 异步提交 + 轮询",
            default_prompt=_DEFAULT_IMAGE_PROMPT,
            param_schema=_JIMENG_IMAGE_PARAMS,
            prompt_presets=_IMAGE_PROMPT_PRESETS,
        )

    def _comfyui_image(self, s: Settings) -> ModelTestItem:
        missing = [
            key for key, ok in {
                "comfyui_enabled": s.comfyui_enabled,
                "comfyui_url": self._is_set(s.comfyui_url),
            }.items() if not ok
        ]
        return ModelTestItem(
            id="image.comfyui",
            category="image",
            category_label="图片生成",
            provider_id="comfyui",
            provider_label="ComfyUI",
            model_label="ComfyUI 工作流",
            model_id=None,
            supported=True,
            configured=not missing,
            ready=False,
            missing_requirements=missing + ["workflow_json"],
            notes="需要页面粘贴测试 workflow JSON",
            default_prompt=_DEFAULT_IMAGE_PROMPT,
            prompt_presets=_IMAGE_PROMPT_PRESETS,
        )

    def _ark_video(self, s: Settings) -> ModelTestItem:
        missing = [
            key for key, ok in {
                "ark_api_key": self._is_set(s.ark_api_key),
                "ark_video_model": self._is_set(s.ark_video_model),
            }.items() if not ok
        ]
        return ModelTestItem(
            id="video.ark",
            category="video",
            category_label="视频生成",
            provider_id="ark",
            provider_label="ARK",
            model_label="ARK 视频",
            model_id=s.ark_video_model or None,
            supported=True,
            configured=not missing,
            ready=not missing,
            missing_requirements=missing,
            notes="官方测试流程：异步提交 + 轮询 video_url",
            default_prompt=_DEFAULT_VIDEO_PROMPT,
            supports_reference_image=True,
            param_schema=_ARK_VIDEO_PARAMS,
            prompt_presets=_VIDEO_PROMPT_PRESETS,
            model_options=_ARK_VIDEO_MODELS,
        )

    def _bailian_video_placeholder(self) -> ModelTestItem:
        return ModelTestItem(
            id="video.bailian",
            category="video",
            category_label="视频生成",
            provider_id="bailian",
            provider_label="Bailian",
            model_label="百炼视频",
            model_id=None,
            supported=False,
            configured=False,
            ready=False,
            missing_requirements=["adapter_not_implemented"],
            notes="当前仓库未实现百炼视频适配器",
        )

    def _run_fish_tts(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        gateway = FishAudioGateway(
            api_key=s.fish_api_key,
            base_url=s.fish_api_url or "https://api.fish.audio",
            default_voice=s.fish_default_voice,
        )
        text = self._prompt(run_input, _DEFAULT_TTS_TEXT)
        payload: dict[str, object] = {"text": text}
        speed = self._param(run_input, "speed", None)
        if speed is not None:
            payload["speed"] = speed
        started = time.perf_counter()
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="audio.tts.generate",
                provider_id="fish",
                model_id="fish-tts",
                payload=payload,
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return ModelTestRunResult(
            item_id="tts.fish",
            category="tts",
            provider_id="fish",
            succeeded=bool(response.output.get("audio_base64")),
            latency_ms=latency_ms,
            summary="Fish TTS 测试完成",
            response_snapshot=dict(response.output),
        )

    def _run_southgrid_tts(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        gateway = SouthGridGateway(
            host=s.southgrid_tts_host,
            api_key=s.llm_api_key,
            custcode=s.llm_custcode,
            componentcode=s.llm_componentcode,
        )
        text = self._prompt(run_input, _DEFAULT_TTS_TEXT)
        started = time.perf_counter()
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="audio.tts.generate",
                provider_id="southgrid",
                model_id=s.southgrid_tts_model,
                payload={"input": text},
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return ModelTestRunResult(
            item_id="tts.southgrid",
            category="tts",
            provider_id="southgrid",
            succeeded=True,
            latency_ms=latency_ms,
            summary="SouthGrid TTS 测试完成",
            response_snapshot=dict(response.output),
        )

    def _run_bailian_image(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        gateway = BailianImageGateway(
            api_key=s.bailian_api_key,
            dashscope_base=s.bailian_dashscope_base,
        )
        ref = run_input.reference_image_base64
        payload: dict[str, object] = {
            "prompt": self._prompt(run_input, _DEFAULT_IMAGE_PROMPT),
            "size": self._param(run_input, "size", "1024*1024"),
            "n": int(self._param(run_input, "n", 1)),
        }
        # 有参考图 = 图生图：注入 base_image 并固定用图像编辑模型。
        # 文生图下拉（run_input.model_id）不适用于 i2i 端点，故此处忽略。
        if ref:
            payload["reference_image"] = ref
            model_id = _BAILIAN_I2I_MODELS[0].value
            summary = "百炼图生图测试完成"
        else:
            model_id = self._model_id(run_input, s.bailian_image_model)
            summary = "百炼图片测试完成"
        started = time.perf_counter()
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="image.generate",
                provider_id="bailian",
                model_id=model_id,
                payload=payload,
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return ModelTestRunResult(
            item_id="image.bailian",
            category="image",
            provider_id="bailian",
            succeeded=bool(response.output.get("image_urls")),
            latency_ms=latency_ms,
            summary=summary,
            response_snapshot=dict(response.output),
        )

    def _run_jimeng_image(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        gateway = JimengImageGateway(
            access_key=s.jimeng_ak,
            secret_key=s.jimeng_sk,
            host=s.jimeng_host,
            region=s.jimeng_region,
            req_key=s.jimeng_legacy_req_key or "jimeng_high_aes_general_v21_L",
        )
        payload: dict[str, object] = {
            "prompt": self._prompt(run_input, _DEFAULT_IMAGE_PROMPT),
        }
        width = self._param(run_input, "width", None)
        height = self._param(run_input, "height", None)
        if width is not None:
            payload["width"] = int(width)
        if height is not None:
            payload["height"] = int(height)
        started = time.perf_counter()
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="image.generate",
                provider_id="jimeng",
                model_id="jimeng-image",
                payload=payload,
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return ModelTestRunResult(
            item_id="image.jimeng",
            category="image",
            provider_id="jimeng",
            succeeded=bool(response.output.get("image_urls") or response.output.get("binary_data_base64")),
            latency_ms=latency_ms,
            summary="即梦图片测试完成",
            response_snapshot=dict(response.output),
        )

    def _run_comfyui_image(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        raise ValueError("ComfyUI 测试需要 workflow JSON，当前页面版本暂未支持")

    def _run_ark_video(
        self, s: Settings, run_input: ModelTestRunInput
    ) -> ModelTestRunResult:
        gateway = ArkVideoGateway(
            api_key=s.ark_api_key,
            base_url=s.ark_base_url or "https://ark.cn-beijing.volces.com/api/v3",
        )
        payload: dict[str, object] = {
            "prompt": self._prompt(run_input, _DEFAULT_VIDEO_PROMPT),
            "ratio": self._param(run_input, "ratio", "16:9"),
        }
        # 参考图（图生视频）：有则作为首帧图传入，网关透传。
        if run_input.reference_image_base64:
            payload["first_frame_image"] = run_input.reference_image_base64
        started = time.perf_counter()
        response = gateway.invoke(
            GatewayRequest(
                call_point_id="video.generate",
                provider_id="ark",
                model_id=self._model_id(run_input, s.ark_video_model),
                payload=payload,
            )
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        return ModelTestRunResult(
            item_id="video.ark",
            category="video",
            provider_id="ark",
            succeeded=bool(response.output.get("video_url")),
            latency_ms=latency_ms,
            summary="ARK 视频测试完成",
            response_snapshot=dict(response.output),
        )
