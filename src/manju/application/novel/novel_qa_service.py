"""小说知识库 RAG 流式问答服务（二期）。

把「片段检索」升级为「检索增强生成（RAG）」：先在小说原著语义库检索 top-k
相关片段，拼接为受限上下文，再用流式 LLM 网关逐块生成回答。

设计要点：
- 只依赖 application 层 Port（NovelKnowledgeService + StreamingLLMGateway），
  具体供应商网关由 infrastructure 注入，保持依赖方向向内。
- 先产出「检索来源」事件，再逐块产出「增量回答」事件，最后产出「结束」事件，
  由接口层转成 SSE 帧，前端可同时渲染打字机回答与可展开的引用片段。
- 提示词显式约束模型「仅依据给定原文作答、不知道就直说」，降低臆造。
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from manju.application.model_governance.gateways import (
    GatewayRequest,
    StreamingLLMGateway,
)
from manju.application.novel.novel_knowledge_service import (
    NovelKnowledgeHit,
    NovelKnowledgeService,
)

_SYSTEM_PROMPT = (
    "你是小说原著问答助手。请仅依据下面提供的「原著片段」回答用户问题，"
    "用简体中文、条理清晰地作答。若片段中没有足够信息，请直接说明"
    "「原著片段中未提及」，不要编造情节。可在回答中引用片段所属章节。"
)


@dataclass(frozen=True)
class QAStreamEvent:
    """问答流事件：sources（检索来源）/ delta（增量文本）/ done / error。"""

    type: str
    sources: tuple[NovelKnowledgeHit, ...] | None = None
    text: str | None = None
    message: str | None = None


class NovelKnowledgeQAService:
    """RAG 流式问答：检索原著片段 + 流式生成回答。"""

    def __init__(self, knowledge_service: NovelKnowledgeService) -> None:
        self._knowledge = knowledge_service

    def ask_stream(
        self,
        novel_id: str,
        question: str,
        gateway: StreamingLLMGateway,
        provider_id: str,
        model_id: str,
        top_k: int = 5,
    ) -> Iterator[QAStreamEvent]:
        """检索 + 流式问答，逐事件产出。

        先产出 sources 事件（即便无命中也产出，便于前端区分「无原著依据」），
        随后逐块产出 delta，最后 done。网关异常转为 error 事件，避免中断整流。
        """
        question = question.strip()
        if not question:
            yield QAStreamEvent(type="error", message="问题不能为空")
            return

        hits = tuple(self._knowledge.search(novel_id, question, top_k))
        yield QAStreamEvent(type="sources", sources=hits)

        if not hits:
            yield QAStreamEvent(
                type="delta",
                text="原著知识库中未检索到相关片段，请先将本小说加入知识库，或更换提问。",
            )
            yield QAStreamEvent(type="done")
            return

        request = GatewayRequest(
            call_point_id="novel.knowledge.qa",
            provider_id=provider_id,
            model_id=model_id,
            payload={
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": self._build_user_prompt(question, hits)},
                ],
                "temperature": 0.3,
            },
        )
        try:
            for piece in gateway.stream(request):
                yield QAStreamEvent(type="delta", text=piece)
        except Exception as exc:  # noqa: BLE001 - 网络/供应商错误统一转事件
            yield QAStreamEvent(type="error", message=str(exc))
            return
        yield QAStreamEvent(type="done")

    @staticmethod
    def _build_user_prompt(
        question: str, hits: tuple[NovelKnowledgeHit, ...]
    ) -> str:
        blocks = []
        for idx, hit in enumerate(hits, start=1):
            blocks.append(
                f"【片段{idx}·第{hit.chapter_number}章 {hit.chapter_title}】\n{hit.snippet}"
            )
        context = "\n\n".join(blocks)
        return f"原著片段如下：\n\n{context}\n\n请回答问题：{question}"
