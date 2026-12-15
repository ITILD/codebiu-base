"""工具生命周期钩子(REQ-019 批次 7): PreToolUse / PostToolUse 扩展点

对齐 2026 开源 harness 共性(Strands lifecycle hooks / OpenHarness PreToolUse·PostToolUse /
harness-rs 事件总线 deny-inject-mutate): 运行时循环在每次工具调用前后触发已注册钩子。

- before: 返回非空字符串 = 拒绝执行(该文案作为 ToolMessage 回填, 模型可据此改道), None = 放行;
- after:  返回非空字符串 = 覆盖工具结果(inject / mutate), None = 保留原结果; 多个钩子链式传递。
- 钩子异常按放行 / 不覆盖处理并记 warning: 钩子是旁路, 不得拖垮主流程;
- 注册表进程级, 支持精确工具名与 "*" 通配; 精确名先于通配, before 首个拒绝即止。

边界: 权限 / 特性 / 熔断门控仍在 ToolGate(REQ-019 §5.1), 钩子只承载确定性检查、
结果改写与观测埋点, 不替代授权; 也不得在此引入模型调用(会破坏循环预算)。
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

WILDCARD = "*"


@dataclass
class ToolHookContext:
    """钩子可见的调用上下文(只给事实, 不给可写句柄)"""

    tool_name: str
    args: dict = field(default_factory=dict)
    skill_uid: str = ""
    conversation_id: str = ""
    runtime: str = ""


BeforeHook = Callable[[ToolHookContext], "str | None | Awaitable[str | None]"]
AfterHook = Callable[[ToolHookContext, str], "str | None | Awaitable[str | None]"]


@dataclass
class _HookPair:
    before: BeforeHook | None = None
    after: AfterHook | None = None


_registry: dict[str, _HookPair] = {}


def register_tool_hooks(
    tool_name: str, *, before: BeforeHook | None = None, after: AfterHook | None = None
) -> None:
    """注册钩子(同Tool名重复注册以最后一次为准; "*" 匹配所有工具)"""
    _registry[tool_name] = _HookPair(before=before, after=after)


def clear_tool_hooks() -> None:
    """清空全部钩子(测试隔离 / 热重载用)"""
    _registry.clear()


def _pairs_for(tool_name: str) -> list[_HookPair]:
    pairs = []
    if tool_name in _registry:
        pairs.append(_registry[tool_name])
    if tool_name != WILDCARD and WILDCARD in _registry:
        pairs.append(_registry[WILDCARD])
    return pairs


async def _call(fn, *args) -> str | None:
    outcome = fn(*args)
    if inspect.isawaitable(outcome):
        outcome = await outcome
    return outcome if isinstance(outcome, str) and outcome else None


async def run_before_tool_hooks(ctx: ToolHookContext) -> str | None:
    """PreToolUse: 返回拒绝文案(非空)或 None(放行); 首个拒绝即止"""
    for pair in _pairs_for(ctx.tool_name):
        if pair.before is None:
            continue
        try:
            denied = await _call(pair.before, ctx)
        except Exception as e:  # 钩子旁路: 异常不阻断主流程
            logger.warning("before 钩子 %s 异常(已放行): %s", ctx.tool_name, e)
            continue
        if denied:
            return denied
    return None


async def run_after_tool_hooks(ctx: ToolHookContext, result: str) -> str:
    """PostToolUse: 钩子链式改写结果(未改写则原样返回)"""
    current = result
    for pair in _pairs_for(ctx.tool_name):
        if pair.after is None:
            continue
        try:
            overridden = await _call(pair.after, ctx, current)
        except Exception as e:
            logger.warning("after 钩子 %s 异常(保留原结果): %s", ctx.tool_name, e)
            continue
        if overridden is not None:
            current = overridden
    return current
