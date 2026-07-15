"""模型测试中心「AI 生成 prompt」应用层组件。

把用户的简短意图/关键词，用已配置的文本大模型扩写为高质量的绘图/视频提示词，
返回多条候选供前端选用。仅依赖 ModelGateway Port，不感知具体供应商。

约束：
- 输出为一个 JSON 字符串数组；解析失败时按行回退，保证总能给出候选。
- 与分集生成一致，system prompt 约束模型只产出提示词、不加解释。
"""
from __future__ import annotations

import json

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway

CALL_POINT_ID = "prompt_suggest"

_CATEGORY_GUIDE = {
    "image": "面向 AI 文生图/图生图，突出主体、构图、光影、风格、画质关键词",
    "video": "面向 AI 文生视频，突出主体动作、运镜、节奏、氛围、时长感",
    "tts": "面向语音合成，产出自然口语化的中文朗读文本，不加画面描述",
}


class PromptSuggestionGenerator:
    """用文本大模型把简短意图扩写为多条高质量提示词候选。"""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        temperature: float = 0.9,
    ) -> None:
        if not model_id:
            raise ValueError("PromptSuggestionGenerator requires a model_id")
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._temperature = temperature

    def generate(
        self, intent: str, category: str = "image", count: int = 3
    ) -> list[str]:
        """按意图生成 ``count`` 条提示词候选。intent 为空时也可产出主题联想。"""
        count = max(1, min(count, 6))
        guide = _CATEGORY_GUIDE.get(category, _CATEGORY_GUIDE["image"])
        system = (
            "你是资深 AIGC 提示词工程师，服务于竖屏漫剧的图像/视频/语音生成。"
            f"当前任务：{guide}。"
            "请根据用户意图创作提示词，要求具体、可直接用于生成，中文为主。"
        )
        user = (
            f"用户意图：{intent.strip() or '（未提供，请围绕修仙/仙侠漫剧主题联想）'}\n"
            f"请产出 {count} 条不同风格的提示词。"
            "【输出要求】只输出一个 JSON 字符串数组，形如 "
            '["提示词1","提示词2"]，不要包含任何解释或 Markdown 代码块标记。'
        )
        request = GatewayRequest(
            call_point_id=CALL_POINT_ID,
            provider_id=self._provider_id,
            model_id=self._model_id,
            payload={
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": self._temperature,
            },
        )
        response = self._gateway.invoke(request)
        text = str(response.output.get("text", "")) if response.output else ""
        return _parse_suggestions(text, count)


def _parse_suggestions(text: str, count: int) -> list[str]:
    """解析模型输出为字符串列表：优先 JSON 数组，失败按非空行回退。"""
    cleaned = text.strip()
    parsed = _try_json_array(cleaned)
    if parsed is None:
        # 回退：逐行取非空文本，去掉可能的序号/符号前缀。
        parsed = [
            line.strip().lstrip("-*0123456789.、) 　")
            for line in cleaned.splitlines()
            if line.strip()
        ]
    result = [s for s in (str(x).strip() for x in parsed) if s]
    if not result:
        raise ValueError("模型未返回可用的提示词")
    return result[:count]


def _try_json_array(text: str) -> list[object] | None:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        value = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, list) else None
