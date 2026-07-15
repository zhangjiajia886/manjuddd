"""漫剧各阶段 prompt 模板的启动 seed。

把 ``漫剧真实教程/prompt2/`` 下经审核的四个提示词模板作为 PromptTemplate 实体
幂等入库（首版 version=1）。已存在同 template_id 时跳过，绝不覆盖——后续修改经
模板管理 API 产出 version+1 新版并落库，seed 只负责「库空时的初始一版」。

设计取舍：
- seed 源为 txt 文件（用户直接审核与维护的单一事实源），启动时读入建实体入库。
- body 去掉开头以 ``#`` 起始的注释行（那是给维护者的说明，不参与渲染）。
- 变量由 PromptTemplate.create 从 body 的 ``{{var}}`` 占位符自动提取。
- 文件缺失只记日志跳过该模板，不阻断启动（其余模板与整体链路不受影响）。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from manju.application.ports import PromptTemplateRepository
from manju.domain.prompt_asset import PromptKind
from manju.domain.prompt_template import PromptTemplate

logger = logging.getLogger("manju.workflow")

# 项目根：src/manju/bootstrap/prompt_seed.py → parents[3] 为 14dddmanju 根目录。
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_PROMPT_DIR = _PROJECT_ROOT / "漫剧真实教程" / "prompt2"

# 统一风格默认值：注入为模板的 style_preset，保证「不填也风格统一」。
_STYLE_PRESET = "3D 精品渲染，UE5 质感，电影级材质，全剧统一风格"


@dataclass(frozen=True)
class _TemplateSpec:
    """一个待 seed 的模板：稳定 template_id + 种类 + 源 txt 文件名。"""

    template_id: str
    kind: PromptKind
    filename: str


# 稳定 template_id 供 PromptAsset.template_ref 引用与前端选择；勿随意更名。
_SPECS: tuple[_TemplateSpec, ...] = (
    _TemplateSpec("character_prompt", PromptKind.CHARACTER, "角色生成提示词模板.txt"),
    _TemplateSpec(
        "character_sheet_prompt", PromptKind.CHARACTER_SHEET, "角色三视图提示词模板.txt"
    ),
    _TemplateSpec("scene_prompt", PromptKind.SCENE, "场景生成提示词模板.txt"),
    _TemplateSpec("storyboard_prompt", PromptKind.STORYBOARD, "分镜脚本提示词模板.txt"),
)


def _load_body(path: Path) -> str:
    """读取模板 txt，剔除开头的 ``#`` 注释行，返回可用作渲染 body 的正文。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if not line.lstrip().startswith("#")]
    return "\n".join(kept).strip()


def seed_prompt_templates(repo: PromptTemplateRepository) -> int:
    """把四个漫剧阶段模板幂等 seed 进模板仓储，返回新增的模板数。

    对每个 template_id：仓储已有任一版本则跳过；否则读 txt 建 v1 入库。
    """
    seeded = 0
    for spec in _SPECS:
        if repo.get(spec.template_id) is not None:
            continue
        path = _PROMPT_DIR / spec.filename
        if not path.exists():
            logger.warning(
                "prompt 模板 seed 跳过 | template_id=%s 文件缺失=%s", spec.template_id, path
            )
            continue
        body = _load_body(path)
        if not body:
            logger.warning(
                "prompt 模板 seed 跳过 | template_id=%s 正文为空", spec.template_id
            )
            continue
        template = PromptTemplate.create(
            template_id=spec.template_id,
            version=1,
            body=body,
            kind=spec.kind,
            style_preset=_STYLE_PRESET,
        )
        repo.add(template)
        seeded += 1
        logger.info(
            "prompt 模板已 seed | template_id=%s kind=%s 变量=%s",
            spec.template_id,
            str(spec.kind),
            "、".join(template.variables) or "（无）",
        )
    return seeded
