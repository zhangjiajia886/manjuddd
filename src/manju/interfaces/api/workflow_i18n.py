"""工作流相关枚举的中文映射：用于日志与前端可读展示的统一来源。

阶段名（stage_name）、阶段状态（StageRunStatus）、工作流状态（WorkflowRunStatus）
集中在此翻译为中文，避免散落各处、便于维护。未知值原样返回，保证健壮。
"""

_STAGE_ZH: dict[str, str] = {
    "intent": "意图解析",
    "structure": "结构规划",
    "episode_script": "分集脚本",
    "storyboard": "分镜脚本",
}

_STATUS_ZH: dict[str, str] = {
    # 阶段状态
    "pending": "待执行",
    "running": "执行中",
    "waiting_approval": "等待审批",
    "succeeded": "已完成",
    "failed": "失败",
    "skipped": "已跳过",
    # 工作流状态（与阶段状态不冲突的额外项）
    "created": "已创建",
    "paused": "已暂停",
    "completed": "已完成",
    "cancelled": "已取消",
}


def stage_zh(stage_name: str) -> str:
    """阶段名 → 中文，未知原样返回。"""
    return _STAGE_ZH.get(stage_name, stage_name)


def status_zh(status: str) -> str:
    """状态 → 中文，未知原样返回。"""
    return _STATUS_ZH.get(status, status)
