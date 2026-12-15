"""上下文自动压缩(REQ-019 批次 7): token 预算 + 滚动摘要

对齐 2026 开源 harness 共性(DeerFlow Summarization middleware / OpenHarness Auto-Compact /
Hermes 压缩与会话血缘 / Strands proactive context management): 历史超过预算时不再
"静默丢弃", 而是把较早消息压成一段保留任务状态的结构化摘要(目标 / 已完成 / 关键事实 /
未决事项 / 用户约束), 最近消息原样保留。

- 预算: 模型输入上限 - 系统提示 - 输出预留 - 工具结果余量; 智能体可用
  `chat_modes.context.history_token_budget` 覆盖(运行时层配置, Agent 只声明默认值, CA-17);
- 滚动: 摘要按会话累积(进程内 LRU, 以 chat_message id 记录覆盖范围, 只增量摘要新消息);
- 兜底: 摘要模型失败 / 超时 → 退回 messages_trim_with_max_tokens(丢弃最早消息), 不中断对话;
- 透明: 压缩发生时由调用方下发 STATUS(用户可见"已压缩", 模型可见摘要)。

两种入口:
- compact_history: 跨轮历史(chat_message 重建, 仅文本)→ 摘要块并入系统提示;
- compact_working_set: 单轮运行中的工作集 → 保留 system 与尾部完整的"工具调用组"
  (最后一条带 tool_calls 的 AI 消息及其 ToolMessage), 其余压缩后并入 system。
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from module_ai.utils.llm.chat.trim import messages_trim_with_max_tokens
from module_ai.utils.llm.limits import count_tokens, messages_tokens

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_BUDGET = 6000  # 模型输入上限未知时的历史预算(token)
MIN_BUDGET = 512
OUTPUT_RESERVE_RATIO = 0.15  # 输出预留 = max(下限, 输入上限 × 比例)
MIN_OUTPUT_RESERVE = 1024
TOOL_HEADROOM = 2000  # 工具结果回填余量(本轮运行中膨胀前预留)
RECENT_KEEP_MESSAGES = 2  # 原样保留的最近消息条数下限
RECENT_SHARE = 0.5  # 预算内留给原文历史的比例, 其余给摘要与增长空间
TRANSCRIPT_MSG_MAX_CHARS = 4000
SUMMARY_MAX_CHARS = 2000
SUMMARY_TIMEOUT_S = 30
CACHE_MAX_CONVERSATIONS = 256
MSG_ID_KEY = "codebiu_msg_id"
SUMMARY_MARKER = "【历史对话摘要】"

SUMMARY_PROMPT = """你是对话上下文压缩器。请把「既有摘要」与「新增的较早对话」合并为一段简洁中文摘要, 供助手在后续回答中参考。
要求:
1. 不超过 300 字, 用要点而非逐句复述;
2. 必须保留: 用户目标与约束、已完成的事项与结论、关键事实(名称/数字/路径/决定)、未决事项与下一步;
3. 只输出摘要正文, 不要前言、不要 Markdown 标题。
既有摘要:
{previous}
新增对话:
{transcript}"""


@dataclass
class CompactionResult:
    """压缩结果: messages 可直接用于后续 LLM 调用"""

    messages: list[BaseMessage]
    compacted: bool
    fallback: bool = False  # 摘要模型失败, 已退回裁剪
    summary: str = ""
    dropped: int = 0  # 被压缩(或兜底裁剪丢弃)的原始消息数
    tokens_before: int = 0
    tokens_after: int = 0

    def summary_block(self) -> str:
        """摘要块(兜底裁剪无摘要时为空串, 调用方据此决定是否并入系统提示)"""
        return build_summary_block(self.summary, self.dropped) if self.compacted and self.summary else ""


@dataclass
class _CacheEntry:
    summary: str
    covered: set[str] = field(default_factory=set)


_cache: OrderedDict[str, _CacheEntry] = OrderedDict()


def clear_compaction_cache() -> None:
    """清空滚动摘要缓存(测试隔离用)"""
    _cache.clear()


def build_summary_block(summary: str, dropped: int) -> str:
    """摘要块: 明确标注为系统自动压缩产物, 提示模型以最近消息为准"""
    return f"{SUMMARY_MARKER}(较早 {dropped} 条消息已自动压缩, 供参考, 以最近消息为准)\n{summary}"


def history_token_budget(
    input_limit: int | None, system_prompt: str, override: int | None = None
) -> int:
    """跨轮历史的 token 预算: 覆盖值 > 模型上限推导(扣系统提示 / 输出预留 / 工具余量) > 默认值"""
    if override and int(override) > 0:
        return int(override)
    if input_limit and int(input_limit) > 0:
        reserve = max(MIN_OUTPUT_RESERVE, int(input_limit * OUTPUT_RESERVE_RATIO))
        return max(
            MIN_BUDGET,
            int(input_limit) - count_tokens(system_prompt or "") - reserve - TOOL_HEADROOM,
        )
    return DEFAULT_HISTORY_BUDGET


def working_set_budget(input_limit: int | None, history_budget: int) -> int:
    """单轮运行中工作集(system + 历史 + 工具回填)的 token 预算"""
    if input_limit and int(input_limit) > 0:
        reserve = max(MIN_OUTPUT_RESERVE, int(input_limit * OUTPUT_RESERVE_RATIO))
        return max(history_budget, int(input_limit) - reserve)
    return history_budget * 2


def estimate_messages_tokens(messages: list[BaseMessage]) -> int:
    """消息列表 token 估算(与用量统计同口径: tiktoken)"""
    return messages_tokens(messages)


def _content_text(msg: BaseMessage) -> str:
    content = getattr(msg, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(str(part.get("text") or ""))
            else:
                parts.append(str(part))
        return "".join(parts)
    return str(content or "")


def _role_label(msg: BaseMessage) -> str:
    if isinstance(msg, HumanMessage):
        return "用户"
    if isinstance(msg, AIMessage):
        return "助手"
    if isinstance(msg, SystemMessage):
        return "系统"
    return "工具结果"


def _transcript(messages: list[BaseMessage]) -> str:
    lines = []
    for msg in messages:
        text = _content_text(msg)
        if not text:
            continue
        lines.append(f"[{_role_label(msg)}] {text[:TRANSCRIPT_MSG_MAX_CHARS]}")
    return "\n".join(lines)


def _msg_id(msg: BaseMessage) -> str | None:
    extra = getattr(msg, "additional_kwargs", None)
    if isinstance(extra, dict):
        value = extra.get(MSG_ID_KEY)
        return str(value) if value else None
    return None


def _split_recent(history: list[BaseMessage], keep_tokens: int) -> tuple[list, list]:
    """从最新向前累计, 在 keep_tokens 内保留尽量多的原文消息(至少 RECENT_KEEP_MESSAGES 条)"""
    recent: list[BaseMessage] = []
    total = 0
    for msg in reversed(history):
        tokens = messages_tokens([msg])
        if len(recent) >= RECENT_KEEP_MESSAGES and total + tokens > keep_tokens:
            break
        recent.append(msg)
        total += tokens
    recent.reverse()
    cut = len(history) - len(recent)
    return history[:cut], history[cut:]


async def _summarize(llm, previous: str, messages: list[BaseMessage]) -> str:
    prompt = SUMMARY_PROMPT.format(previous=previous or "(无)", transcript=_transcript(messages))
    response = await asyncio.wait_for(
        llm.ainvoke([HumanMessage(content=prompt)]), timeout=SUMMARY_TIMEOUT_S
    )
    summary = (_content_text(response) if not isinstance(response, str) else response).strip()
    if not summary:
        raise ValueError("摘要模型返回空内容")
    return summary[:SUMMARY_MAX_CHARS]


def _cache_get(conversation_id: str) -> _CacheEntry | None:
    entry = _cache.get(conversation_id)
    if entry is not None:
        _cache.move_to_end(conversation_id)
    return entry


def _cache_put(conversation_id: str, entry: _CacheEntry) -> None:
    _cache[conversation_id] = entry
    _cache.move_to_end(conversation_id)
    while len(_cache) > CACHE_MAX_CONVERSATIONS:
        _cache.popitem(last=False)


async def compact_history(
    conversation_id: str, history: list[BaseMessage], llm, budget_tokens: int
) -> CompactionResult:
    """跨轮历史压缩: 超预算时较早消息 → 滚动摘要(result.summary_block 并入系统提示), 最近消息原样保留

    history 为 chat_message 重建的纯文本消息(Human / AI), 消息 id 以 additional_kwargs[MSG_ID_KEY] 携带。
    """
    tokens_before = messages_tokens(history)
    if tokens_before <= budget_tokens or len(history) <= RECENT_KEEP_MESSAGES:
        return CompactionResult(list(history), False, tokens_before=tokens_before, tokens_after=tokens_before)

    older, recent = _split_recent(history, max(MIN_BUDGET, int(budget_tokens * RECENT_SHARE)))
    if not older:
        return CompactionResult(list(history), False, tokens_before=tokens_before, tokens_after=tokens_before)

    entry = _cache_get(conversation_id)
    previous = entry.summary if entry else ""
    covered = set(entry.covered) if entry else set()
    fresh = [m for m in older if _msg_id(m) not in covered]
    try:
        summary = previous if (previous and not fresh) else await _summarize(llm, previous, fresh)
    except Exception as e:  # 摘要失败退回裁剪: 不中断对话
        logger.warning("会话 %s 历史摘要失败, 退回裁剪: %s", conversation_id, e)
        trimmed = messages_trim_with_max_tokens(list(history), max_tokens=budget_tokens)
        return CompactionResult(
            trimmed, True, fallback=True, dropped=len(history) - len(trimmed),
            tokens_before=tokens_before, tokens_after=messages_tokens(trimmed),
        )
    _cache_put(conversation_id, _CacheEntry(summary, covered | {i for m in older if (i := _msg_id(m))}))
    return CompactionResult(
        list(recent), True, summary=summary, dropped=len(older),
        tokens_before=tokens_before, tokens_after=messages_tokens(recent),
    )


def _existing_summary(system: BaseMessage | None) -> str:
    text = _content_text(system) if system is not None else ""
    idx = text.find(SUMMARY_MARKER)
    return text[idx:].strip() if idx >= 0 else ""


async def compact_working_set(
    messages: list[BaseMessage], llm, budget_tokens: int
) -> CompactionResult:
    """单轮工作集压缩: system 与尾部完整"工具调用组"原样保留, 其余压成摘要并入 system

    只在每轮模型调用前调用(此时上一轮工具结果已全部回填, 工具调用组成对完整);
    摘要写入 system 而非插入中间消息, 避免破坏 tool_calls / ToolMessage 配对与角色顺序。
    """
    tokens_before = messages_tokens(messages)
    if tokens_before <= budget_tokens or len(messages) <= 2:
        return CompactionResult(list(messages), False, tokens_before=tokens_before, tokens_after=tokens_before)

    system = messages[0] if isinstance(messages[0], SystemMessage) else None
    body = messages[1:] if system is not None else list(messages)
    cut = None
    for i in range(len(body) - 1, -1, -1):
        if isinstance(body[i], AIMessage) and getattr(body[i], "tool_calls", None):
            cut = i
            break
    if cut is None:
        cut = max(0, len(body) - 1)
    older, keep = body[:cut], body[cut:]
    if not older:
        return CompactionResult(list(messages), False, tokens_before=tokens_before, tokens_after=tokens_before)

    system_text = _content_text(system) if system is not None else ""
    try:
        summary = await _summarize(llm, _existing_summary(system), older)
    except Exception as e:
        logger.warning("运行中工作集摘要失败, 退回裁剪: %s", e)
        trimmed = messages_trim_with_max_tokens(list(older), max_tokens=max(MIN_BUDGET, budget_tokens // 2))
        new_messages = ([system] if system is not None else []) + trimmed + keep
        return CompactionResult(
            new_messages, True, fallback=True, dropped=len(older) - len(trimmed),
            tokens_before=tokens_before, tokens_after=messages_tokens(new_messages),
        )
    block = build_summary_block(summary, len(older))
    head = SystemMessage(content=f"{system_text}\n\n{block}" if system_text else block)
    new_messages = [head, *keep]
    return CompactionResult(
        new_messages, True, summary=summary, dropped=len(older),
        tokens_before=tokens_before, tokens_after=messages_tokens(new_messages),
    )
