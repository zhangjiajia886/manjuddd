"""导演台四阶段的真实 LLM 执行器：意图解析 → 结构规划 → 分集脚本 → 分镜脚本。

与 FakeStageExecutor 的区别：每个阶段都基于本集信息与小说章节正文，调用真实大模型
产出可读中文成果，写入 ``output_snapshot["result"]``（前端审批时直接展示）。

约束：
- 仅依赖 application 层 ModelGateway 与一个 EpisodeContextProvider 回调取数。
- 上游阶段产出通过 input_snapshot["upstream_outputs"] 传入，保证链路可追溯。
- storyboard 阶段 requires_approval=True，驱动到此停下等待人工审批。
"""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.application.stage_executor import StageResult
from manju.domain.workflow import StageRun

logger = logging.getLogger("manju.workflow")


@dataclass(frozen=True)
class ParsedShot:
    """从分镜阶段模型输出解析出的单个镜头（结构化，可直接建 Shot 与组装台词）。"""

    shot_index: int
    shot_size: str
    description: str
    camera: str
    duration_sec: float
    character: str
    dialogue: str
    emotion: str


# 接口层注入：把解析出的镜头列表落库为 Storyboard 聚合，返回 storyboard_id。
StoryboardPersister = Callable[[str, list["ParsedShot"]], str]


_VALID_SHOT_SIZES = {
    "extreme_wide",
    "wide",
    "medium",
    "close_up",
    "extreme_close_up",
}


def _parse_shot_json(text: str) -> list[ParsedShot]:
    """从模型文本中健壮地解析镜头 JSON 数组。

    兼容三种常见情况：纯 JSON 数组、被 ```json 代码块包裹、前后混入说明文字。
    解析失败或非预期结构时返回空列表，由调用方决定降级行为。
    """
    raw = _extract_json_array(text)
    if raw is None:
        return []
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    shots: list[ParsedShot] = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            continue
        shot_size = str(item.get("shot_size", "medium")).strip().lower()
        if shot_size not in _VALID_SHOT_SIZES:
            shot_size = "medium"
        try:
            duration = float(item.get("duration_sec", 3) or 3)
        except (TypeError, ValueError):
            duration = 3.0
        duration = min(max(duration, 1.0), 10.0)
        try:
            shot_index = int(item.get("shot_index", index) or index)
        except (TypeError, ValueError):
            shot_index = index
        shots.append(
            ParsedShot(
                shot_index=shot_index,
                shot_size=shot_size,
                description=str(item.get("description", "")).strip(),
                camera=str(item.get("camera", "")).strip(),
                duration_sec=duration,
                character=str(item.get("character", "")).strip(),
                dialogue=str(item.get("dialogue", "")).strip(),
                emotion=str(item.get("emotion", "")).strip(),
            )
        )
    return shots


def _extract_json_array(text: str) -> str | None:
    """从可能含代码块或说明文字的文本中抽取首个 JSON 数组子串。"""
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return None


@dataclass(frozen=True)
class EpisodeContext:
    """单集生成所需的上下文素材。"""

    project_title: str
    genre: str
    episode_number: int
    episode_title: str
    synopsis: str
    chapter_text: str


# 接口层注入：按 project_id/episode_id 取本集上下文（含小说章节正文）。
EpisodeContextProvider = Callable[[str | None, str | None], EpisodeContext | None]

# 接口层注入：阶段执行过程中的细粒度节点上报回调。
# 参数：workflow_run_id, stage_name, node（节点标识）, message（中文描述）, detail（附加载荷）。
NodeReporter = Callable[[str, str, str, str, dict[str, object]], None]


class _BaseLLMStageExecutor:
    """真实 LLM 阶段执行器基类：取上下文 → 组 prompt → 调模型 → 存成果。"""

    stage_name = ""
    requires_approval = False
    _label = ""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        context_provider: EpisodeContextProvider,
        temperature: float = 0.7,
        node_reporter: NodeReporter | None = None,
    ) -> None:
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._context_provider = context_provider
        self._temperature = temperature
        self._node_reporter = node_reporter

    def _report(
        self,
        workflow_run_id: str | None,
        node: str,
        message: str,
        detail: dict[str, object] | None = None,
    ) -> None:
        """向接口层上报一个执行节点（用于前端实时事件流）。无回调或无 run_id 时静默跳过。"""
        if self._node_reporter is None or not workflow_run_id:
            return
        try:
            self._node_reporter(
                workflow_run_id,
                self.stage_name,
                node,
                message,
                detail or {},
            )
        except Exception:  # noqa: BLE001 - 上报失败不应影响主流程
            logger.exception("[%s] 节点上报失败 node=%s", self._label, node)

    def execute(self, stage_run: StageRun, input_snapshot: dict[str, object]) -> StageResult:
        project_id = input_snapshot.get("project_id")
        episode_id = input_snapshot.get("episode_id")
        run_id = input_snapshot.get("workflow_run_id")  # type: ignore[assignment]
        logger.info(
            "[%s] 阶段开始 | stage_run=%s project=%s episode=%s",
            self._label,
            stage_run.id,
            project_id,
            episode_id,
        )
        self._report(run_id, "started", f"{self._label} · 阶段开始")
        ctx = self._context_provider(
            project_id,  # type: ignore[arg-type]
            episode_id,  # type: ignore[arg-type]
        )
        if ctx is None:
            logger.warning(
                "[%s] 取上下文失败 | project=%s episode=%s（项目/剧集/小说缺失）",
                self._label,
                project_id,
                episode_id,
            )
            self._report(run_id, "context_failed", f"{self._label} · 取上下文失败（项目/剧集/小说缺失）")
            return StageResult(
                output_snapshot={"stage_name": self.stage_name},
                error_message="无法获取本集上下文（项目/剧集/小说缺失）",
            )
        logger.info(
            "[%s] 上下文就绪 | 第%d集《%s》正文%d字",
            self._label,
            ctx.episode_number,
            ctx.episode_title,
            len(ctx.chapter_text),
        )
        self._report(
            run_id,
            "context_ready",
            f"{self._label} · 上下文就绪（第{ctx.episode_number}集《{ctx.episode_title}》正文{len(ctx.chapter_text)}字）",
            {"episode_number": ctx.episode_number, "chapter_chars": len(ctx.chapter_text)},
        )
        upstream = input_snapshot.get("upstream_outputs", {}) or {}
        if isinstance(upstream, dict) and upstream:
            logger.info(
                "[%s] 携带上游产出 | 阶段=%s",
                self._label,
                "、".join(upstream.keys()),
            )
        prompt = self._build_prompt(ctx, upstream)  # type: ignore[arg-type]
        request = GatewayRequest(
            call_point_id=f"workflow.{self.stage_name}",
            provider_id=self._provider_id,
            model_id=self._model_id,
            stage_run_id=stage_run.id,
            payload={
                "messages": [
                    {"role": "system", "content": self._system_prompt()},
                    {"role": "user", "content": prompt},
                ],
                "temperature": self._temperature,
            },
        )
        logger.info(
            "[%s] 调用大模型 | provider=%s model=%s prompt=%d字",
            self._label,
            self._provider_id,
            self._model_id,
            len(prompt),
        )
        self._report(
            run_id,
            "llm_calling",
            f"{self._label} · 正在调用大模型生成（{self._model_id}，请求{len(prompt)}字）…",
            {"provider": self._provider_id, "model": self._model_id, "prompt_chars": len(prompt)},
        )
        try:
            response = self._gateway.invoke(request)
        except Exception as exc:  # noqa: BLE001 - 统一转阶段失败，避免整流程崩溃
            logger.exception(
                "[%s] 调用大模型异常 | provider=%s model=%s",
                self._label,
                self._provider_id,
                self._model_id,
            )
            self._report(run_id, "llm_error", f"{self._label} · 大模型调用异常：{exc}")
            return StageResult(
                output_snapshot={"stage_name": self.stage_name},
                error_message=f"大模型调用失败：{exc}",
            )
        text = str(response.output.get("text", "")) if response.output else ""
        if not text.strip():
            logger.warning(
                "[%s] 模型空响应 | latency=%.0fms",
                self._label,
                response.latency_ms,
            )
            self._report(run_id, "llm_empty", f"{self._label} · 模型未返回有效内容")
            return StageResult(
                output_snapshot={"stage_name": self.stage_name},
                error_message="模型未返回有效内容",
            )
        logger.info(
            "[%s] 生成完成 | 产出%d字 latency=%.0fms 需审批=%s",
            self._label,
            len(text.strip()),
            response.latency_ms,
            "是" if self.requires_approval else "否",
        )
        self._report(
            run_id,
            "generated",
            f"{self._label} · 生成完成（产出{len(text.strip())}字，耗时{response.latency_ms / 1000:.1f}秒）",
            {"output_chars": len(text.strip()), "latency_ms": round(response.latency_ms)},
        )
        extra = self._post_process(ctx, text.strip(), run_id, episode_id)  # type: ignore[arg-type]
        return StageResult(
            output_snapshot={
                "stage_name": self.stage_name,
                "label": self._label,
                "result": text.strip(),
                "episode_number": ctx.episode_number,
                "episode_title": ctx.episode_title,
                **extra,
            },
            requires_approval=self.requires_approval,
        )

    def _post_process(
        self,
        ctx: EpisodeContext,
        text: str,
        run_id: str | None,
        episode_id: str | None,
    ) -> dict[str, object]:
        """子类可重写：基于模型输出做额外加工（如落库），返回追加到 output_snapshot 的字段。"""
        return {}

    def _system_prompt(self) -> str:
        return "你是资深竖屏漫剧改编团队成员，输出简洁、专业、可直接使用的中文成果。"

    def _build_prompt(self, ctx: EpisodeContext, upstream: dict) -> str:
        raise NotImplementedError

    @staticmethod
    def _episode_header(ctx: EpisodeContext) -> str:
        return (
            f"项目：《{ctx.project_title}》（{ctx.genre}）\n"
            f"本集：第{ctx.episode_number}集《{ctx.episode_title}》\n"
            f"本集梗概/钩子：{ctx.synopsis or '（无）'}\n"
            f"取材章节正文（节选）：\n{ctx.chapter_text[:3000] or '（无正文）'}"
        )

    @staticmethod
    def _upstream(upstream: dict, stage: str) -> str:
        out = upstream.get(stage) if isinstance(upstream, dict) else None
        if isinstance(out, dict):
            return str(out.get("result", "")).strip()
        return ""


class IntentLLMStageExecutor(_BaseLLMStageExecutor):
    stage_name = "intent"
    _label = "意图解析"

    def _build_prompt(self, ctx: EpisodeContext, upstream: dict) -> str:
        return (
            f"{self._episode_header(ctx)}\n\n"
            "请分析本集的创作意图：用 4-6 条要点说明本集的核心看点、目标情绪、"
            "面向观众的吸引点与主题表达。直接输出要点，不要前言。"
        )


class StructureLLMStageExecutor(_BaseLLMStageExecutor):
    stage_name = "structure"
    _label = "结构规划"

    def _build_prompt(self, ctx: EpisodeContext, upstream: dict) -> str:
        intent = self._upstream(upstream, "intent")
        return (
            f"{self._episode_header(ctx)}\n\n"
            f"上游「意图解析」结论：\n{intent or '（无）'}\n\n"
            "请基于意图，规划本集的叙事结构：按「开场钩子 / 铺垫 / 冲突升级 / "
            "高潮 / 集尾悬念」给出每个节拍的一句话内容。"
        )


class EpisodeScriptLLMStageExecutor(_BaseLLMStageExecutor):
    stage_name = "episode_script"
    _label = "分集脚本"

    def _build_prompt(self, ctx: EpisodeContext, upstream: dict) -> str:
        structure = self._upstream(upstream, "structure")
        return (
            f"{self._episode_header(ctx)}\n\n"
            f"上游「结构规划」节拍：\n{structure or '（无）'}\n\n"
            "请据此写出本集分集脚本：分场景给出【场景/地点】【人物】【台词】"
            "【动作与画面提示】，语言精炼、适配竖屏短剧节奏。"
        )


class StoryboardLLMStageExecutor(_BaseLLMStageExecutor):
    stage_name = "storyboard"
    _label = "分镜脚本"
    requires_approval = True

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        context_provider: EpisodeContextProvider,
        temperature: float = 0.7,
        node_reporter: NodeReporter | None = None,
        storyboard_persister: StoryboardPersister | None = None,
        shot_count: int = 30,
    ) -> None:
        super().__init__(
            gateway=gateway,
            provider_id=provider_id,
            model_id=model_id,
            context_provider=context_provider,
            temperature=temperature,
            node_reporter=node_reporter,
        )
        self._persister = storyboard_persister
        self._shot_count = shot_count

    def _build_prompt(self, ctx: EpisodeContext, upstream: dict) -> str:
        script = self._upstream(upstream, "episode_script")
        return (
            f"{self._episode_header(ctx)}\n\n"
            f"上游「分集脚本」：\n{script or '（无）'}\n\n"
            f"请把脚本拆解为恰好 {self._shot_count} 个分镜镜头，并严格以 JSON 数组输出，"
            "不要任何额外说明或 Markdown 代码块标记。每个镜头为一个对象，字段如下：\n"
            "{\n"
            '  "shot_index": 镜号(从1开始的整数),\n'
            '  "shot_size": 景别(extreme_wide/wide/medium/close_up/extreme_close_up 之一),\n'
            '  "description": "画面内容描述",\n'
            '  "camera": "运镜说明",\n'
            '  "duration_sec": 时长秒数(数字, 建议2-5),\n'
            '  "character": "本镜说话角色名(无台词留空字符串)",\n'
            '  "dialogue": "本镜台词或旁白(无则留空字符串)",\n'
            '  "emotion": "情绪(可留空)"\n'
            "}\n"
            f"务必输出 {self._shot_count} 个镜头，且为合法 JSON 数组。"
        )

    def _post_process(
        self,
        ctx: EpisodeContext,
        text: str,
        run_id: str | None,
        episode_id: str | None,
    ) -> dict[str, object]:
        """解析模型输出的镜头 JSON，构建 Storyboard 聚合并落库，返回可供合成的镜头摘要。"""
        if not episode_id:
            logger.warning("[%s] 缺少 episode_id，跳过分镜落库", self._label)
            return {}
        shots = _parse_shot_json(text)
        if not shots:
            logger.warning("[%s] 未能解析出结构化镜头，跳过落库（仅保留文本成果）", self._label)
            self._report(run_id, "storyboard_parse_failed", f"{self._label} · 未能解析结构化镜头，仅保留文本")
            return {}
        if self._persister is None:
            logger.warning("[%s] 未注入分镜落库器，跳过落库", self._label)
            return {"shot_count": len(shots)}
        storyboard_id = self._persister(episode_id, shots)
        logger.info(
            "[%s] 分镜已落库 | storyboard=%s 镜头数=%d",
            self._label,
            storyboard_id,
            len(shots),
        )
        self._report(
            run_id,
            "storyboard_persisted",
            f"{self._label} · 已生成 {len(shots)} 个结构化镜头并落库，可批量合成",
            {"storyboard_id": storyboard_id, "shot_count": len(shots)},
        )
        return {"storyboard_id": storyboard_id, "shot_count": len(shots)}
