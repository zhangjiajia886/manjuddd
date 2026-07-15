"""按目标集数生成漫剧分集方案的应用层生成器。

与小说分析⑥维度的差异：分集数量是**项目级商业参数**（制片方决定要做多少集），
因此本生成器以「目标集数」为硬约束，确定性地把全书章节切成 N 段（覆盖全书、
不重叠），再分批调真实 LLM 为每段基于真实章节内容创作单集标题与集尾钩子。

约束：
- 仅依赖 application 层 ModelGateway Port，不感知具体供应商（infrastructure 注入）。
- 章节切分在代码内确定性完成，LLM 只负责创作文本，保证「设几集就出几集」。
- 单批调用失败由上层捕获为任务失败；批量切分避免单次输出过长被模型截断。
"""
from __future__ import annotations

import json
from collections.abc import Callable

from manju.application.model_governance.gateways import GatewayRequest, ModelGateway
from manju.domain.novel import Novel
from manju.domain.project import EpisodeSuggestion

CALL_POINT_ID = "episode_plan"

_SYSTEM_PROMPT = (
    "你是资深短剧/漫剧改编策划，服务于竖屏漫剧（漫画分镜短剧）的剧本改编。"
    "你需要把一部长篇小说按制片方指定的集数改编成连续剧集，"
    "为每一集创作吸引人的标题与「集尾钩子」（结尾留悬念、制造强期待）。"
    "请严格依据提供的章节内容创作，不要编造原文没有的人物或情节。"
)


class EpisodePlanGenerator:
    """按目标集数生成分集方案：确定性切章 + 分批 LLM 创作标题/钩子。"""

    def __init__(
        self,
        gateway: ModelGateway,
        provider_id: str,
        model_id: str,
        batch_size: int = 15,
        max_content_chars_per_batch: int = 6000,
        temperature: float = 0.7,
    ) -> None:
        if not model_id:
            raise ValueError("EpisodePlanGenerator requires a model_id")
        self._gateway = gateway
        self._provider_id = provider_id
        self._model_id = model_id
        self._batch_size = max(1, batch_size)
        self._max_content_chars_per_batch = max_content_chars_per_batch
        self._temperature = temperature

    def generate(
        self,
        novel: Novel,
        target_episode_count: int,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> list[EpisodeSuggestion]:
        """生成恰好 ``target_episode_count`` 集的分集建议。

        on_progress(completed, total) 在每批完成后回调，供后台任务上报进度。
        """
        if target_episode_count <= 0:
            raise ValueError("target_episode_count must be positive")
        if novel.chapter_count == 0:
            raise ValueError("source novel has no chapters")

        ranges = _split_chapter_ranges(novel.chapter_count, target_episode_count)
        suggestions: list[EpisodeSuggestion] = []
        total = len(ranges)
        for start in range(0, total, self._batch_size):
            batch = ranges[start : start + self._batch_size]
            batch_numbers = list(range(start + 1, start + len(batch) + 1))
            suggestions.extend(self._generate_batch(novel, batch_numbers, batch))
            if on_progress is not None:
                on_progress(min(start + self._batch_size, total), total)
        return suggestions

    def _generate_batch(
        self,
        novel: Novel,
        episode_numbers: list[int],
        ranges: list[tuple[int, int]],
    ) -> list[EpisodeSuggestion]:
        prompt = self._build_prompt(novel, episode_numbers, ranges)
        request = GatewayRequest(
            call_point_id=CALL_POINT_ID,
            provider_id=self._provider_id,
            model_id=self._model_id,
            payload={
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": self._temperature,
            },
        )
        response = self._gateway.invoke(request)
        text = str(response.output.get("text", "")) if response.output else ""
        items = _parse_json_array(text)
        if items is None:
            raise ValueError("模型未返回可解析的分集 JSON 数组")
        by_number = {
            int(item.get("episode_number", 0)): item
            for item in items
            if isinstance(item, dict)
        }
        result: list[EpisodeSuggestion] = []
        for number, chapter_range in zip(episode_numbers, ranges):
            item = by_number.get(number, {})
            title = str(item.get("title", "")).strip() or f"第{number}集"
            hook = str(item.get("hook", "")).strip()
            result.append(
                EpisodeSuggestion(
                    episode_number=number,
                    title=title,
                    source_chapter_range=chapter_range,
                    hook=hook,
                )
            )
        return result

    def _build_prompt(
        self,
        novel: Novel,
        episode_numbers: list[int],
        ranges: list[tuple[int, int]],
    ) -> str:
        per_episode = max(
            120, self._max_content_chars_per_batch // max(1, len(ranges))
        )
        lines: list[str] = [
            f"小说：《{novel.title}》 作者：{novel.author or '佚名'}",
            f"全书共 {novel.chapter_count} 章，本项目需改编为连续剧集。",
            "",
            "请为下列每一集创作标题与集尾钩子。每集已给定取材章节范围与该范围的内容摘要，"
            "标题与钩子必须贴合对应章节的真实情节：",
            "",
        ]
        for number, (start, end) in zip(episode_numbers, ranges):
            digest = self._range_digest(novel, start, end, per_episode)
            lines.append(f"【第{number}集 · 取材第{start}-{end}章】")
            lines.append(digest)
            lines.append("")
        lines.append(
            "【输出要求】只输出一个 JSON 数组，不要包含任何解释或 Markdown 代码块标记。"
            "数组每个元素形如："
            '{"episode_number": 1, "title": "单集标题", "hook": "集尾钩子"}，'
            f"且必须覆盖第 {episode_numbers[0]} 到 {episode_numbers[-1]} 集，集号与上面一致。"
        )
        return "\n".join(lines)

    def _range_digest(
        self, novel: Novel, start: int, end: int, budget: int
    ) -> str:
        """取该集对应章节范围的内容摘要（首章开头 + 末章开头），控制在预算内。"""
        chapters = [
            c for c in novel.chapters if start <= c.chapter_number <= end
        ]
        if not chapters:
            return "（无章节内容）"
        picks = [chapters[0]] if len(chapters) == 1 else [chapters[0], chapters[-1]]
        per = max(80, budget // len(picks))
        parts: list[str] = []
        for chapter in picks:
            text = chapter.content.strip().replace("\n", " ")[:per]
            parts.append(f"第{chapter.chapter_number}章《{chapter.title}》：{text}")
        return "\n".join(parts)


def _split_chapter_ranges(
    chapter_count: int, episode_count: int
) -> list[tuple[int, int]]:
    """把 1..chapter_count 章确定性地切成 episode_count 段（闭区间，覆盖全书不重叠）。

    章数多于集数时尽量均分、余数前置分摊；章数少于集数时，靠后的若干集会与
    前一集复用同一章节范围，以保证产出恰好 episode_count 集。
    """
    if episode_count <= 0:
        raise ValueError("episode_count must be positive")
    if chapter_count <= 0:
        raise ValueError("chapter_count must be positive")

    if chapter_count >= episode_count:
        base, remainder = divmod(chapter_count, episode_count)
        ranges: list[tuple[int, int]] = []
        cursor = 1
        for i in range(episode_count):
            size = base + (1 if i < remainder else 0)
            ranges.append((cursor, cursor + size - 1))
            cursor += size
        return ranges

    # 章数不足集数：每集至少覆盖 1 章，超出部分复用最后一章。
    ranges = [(i, i) for i in range(1, chapter_count + 1)]
    while len(ranges) < episode_count:
        ranges.append((chapter_count, chapter_count))
    return ranges


def _parse_json_array(text: str) -> list | None:
    """从模型输出中稳健解析 JSON 数组，容忍 ```json 代码块与前后噪声。"""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict) and isinstance(parsed.get("episodes"), list):
            return parsed["episodes"]
    except (json.JSONDecodeError, ValueError):
        pass
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, list) else None
        except (json.JSONDecodeError, ValueError):
            return None
    return None
