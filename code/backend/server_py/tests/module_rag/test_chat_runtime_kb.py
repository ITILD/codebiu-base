"""运行时切换 × 知识库三态 × 知识库解析 的回归验证

覆盖用户关心的三条链路（04 §2.3 / REQ-019）:
1. 不同 Agent 配置（内置快速/思考、自定义默认运行时、白名单、无工具降级）切换 runtime；
2. 知识库 auto / manual / off 三态在检索后路由上的差异（不打断纯聊天 vs 知识缺口追问）；
3. 知识库文档解析（本地文本引擎，零外部依赖）可产出分块。
"""

import pytest
from langchain_core.messages import HumanMessage

from module_office.do.parse import ParsePlan
from module_office.service.document_parse import DocumentParseService
from module_rag.do.rag_chat import GraphNode
from module_rag.service.rag_chat import RagChatService


def _service() -> RagChatService:
    """跳过 __init__ 的轻量实例（被测节点只用静态方法/纯函数）"""
    return object.__new__(RagChatService)


def _state(**overrides) -> dict:
    base = {
        "messages": [HumanMessage(content="测试问题")],
        "project_ids": [],
        "enable_websearch": False,
        "kb_auto_only": False,
        "agent_key": "",
        "agent_chat_modes": {},
        "agent_default_runtime": "",
        "agent_runtimes": [],
        "requested_runtime": "",
        "requested_mode": "auto",
        "explicit_deep": False,
        "runtime": "",
        "exec_mode": "",
        "knowledge_context_list": [],
        "web_results": [],
    }
    base.update(overrides)
    return base


async def _resolve(state: dict) -> dict:
    return await RagChatService._resolve_mode_node(_service(), state)


# ──────────────────────────────────────────────
# 1. 动态 Agent 切换运行时
# ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_builtin_fast_uses_fast_runtime():
    out = await _resolve(_state(agent_key="builtin_fast", project_ids=["kb1"]))
    assert out["runtime"] == "fast"
    assert out["exec_mode"] == "fast"
    assert out["mode_config"]["max_loops"] == 1
    assert RagChatService._enters_evidence_loop(out) is False
    assert RagChatService._prefers_rerank(out) is False


@pytest.mark.asyncio
async def test_builtin_thinking_uses_thinking_runtime():
    out = await _resolve(_state(agent_key="builtin_thinking", project_ids=["kb1"]))
    assert out["runtime"] == "thinking"
    assert out["exec_mode"] == "thinking"
    assert RagChatService._enters_evidence_loop(out) is True
    assert RagChatService._prefers_rerank(out) is True
    assert out["mode_config"]["max_loops"] == 4
    assert out["mode_config"]["verify_rounds"] == 0


@pytest.mark.asyncio
async def test_builtin_thinking_strong_signal_upgrades_to_expert():
    out = await _resolve(
        _state(agent_key="builtin_thinking", project_ids=["kb1"], explicit_deep=True)
    )
    assert out["runtime"] == "expert"
    assert out["exec_mode"] == "deep"  # 旧口径投影
    assert out["mode_config"]["verify_rounds"] == 1
    assert out["mode_config"]["wall_clock_s"] == 90
    assert "专家" in out["mode_reason"]


@pytest.mark.asyncio
async def test_custom_agent_default_expert_with_partial_override():
    """自定义 Agent 默认专家 + 仅覆盖 max_loops, 其余预算沿用运行时默认"""
    out = await _resolve(
        _state(
            agent_key="baby_name_agent",
            agent_default_runtime="expert",
            agent_chat_modes={"expert": {"max_loops": 9, "think_level": "high"}},
        )
    )
    assert out["runtime"] == "expert"
    assert out["mode_config"]["max_loops"] == 9
    assert out["mode_config"]["search_rounds"] == 3
    assert out["mode_config"]["wall_clock_s"] == 90


@pytest.mark.asyncio
async def test_legacy_deep_config_still_read():
    """存量 chat_modes.deep 仍可覆盖专家运行时"""
    out = await _resolve(
        _state(
            agent_key="legacy_agent",
            agent_default_runtime="thinking",
            requested_runtime="deep",
            agent_chat_modes={"deep": {"max_loops": 7}},
        )
    )
    assert out["runtime"] == "expert"
    assert out["mode_config"]["max_loops"] == 7


@pytest.mark.asyncio
async def test_agent_whitelist_falls_back():
    out = await _resolve(
        _state(
            agent_key="fast_only_agent",
            agent_default_runtime="thinking",
            agent_runtimes=["fast"],
            requested_runtime="expert",
            project_ids=["kb1"],
        )
    )
    assert out["runtime"] == "fast"
    assert "回落" in out["mode_reason"]


@pytest.mark.asyncio
async def test_explicit_expert_without_tools_keeps_choice():
    """显式选择专家运行时不被降级（硬规则 4）; auto 无工具时不会自动进专家"""
    out = await _resolve(_state(requested_runtime="expert"))
    assert out["runtime"] == "expert"
    assert "保持长思考检查" in out["mode_reason"]

    auto = await _resolve(_state(requested_runtime="auto"))
    assert auto["runtime"] == "fast"


# ──────────────────────────────────────────────
# 2. 知识库三态在检索后路由上的差异
# ──────────────────────────────────────────────


def test_kb_off_zero_hit_answers_without_gap():
    """off: 不检索知识库 → 零命中直接回答, 不弹知识缺口"""
    state = _state(kb_auto_only=True, runtime="thinking")
    assert RagChatService._route_after_search(state) is GraphNode.CHAT


def test_kb_manual_zero_hit_asks_user():
    """manual: 用户显式选了知识库却零命中 → 知识缺口追问"""
    state = _state(kb_auto_only=False, runtime="fast", project_ids=["kb1"])
    assert RagChatService._route_after_search(state) is GraphNode.GAP


def test_kb_manual_zero_hit_thinking_enters_evidence_loop():
    """manual + thinking 运行时: 零命中先进有界取证, 再决定是否追问"""
    state = _state(kb_auto_only=False, runtime="thinking", project_ids=["kb1"])
    assert RagChatService._route_after_search(state) is GraphNode.DEEP


def test_kb_auto_zero_hit_answers_without_gap():
    """auto: 后端自动解析范围, 零命中不打断纯聊天"""
    state = _state(kb_auto_only=True, runtime="fast", project_ids=["auto_kb"])
    assert RagChatService._route_after_search(state) is GraphNode.CHAT


def test_kb_hit_with_thinking_enters_evidence_loop():
    state = _state(
        kb_auto_only=False,
        runtime="thinking",
        project_ids=["kb1"],
        knowledge_context_list=[{"content": "证据"}],
    )
    assert RagChatService._route_after_search(state) is GraphNode.DEEP


def test_kb_hit_with_fast_answers_directly():
    state = _state(
        runtime="fast",
        project_ids=["kb1"],
        knowledge_context_list=[{"content": "证据"}],
    )
    assert RagChatService._route_after_search(state) is GraphNode.CHAT


def test_deep_zero_evidence_respects_kb_mode():
    manual = _state(kb_auto_only=False, runtime="expert")
    auto = _state(kb_auto_only=True, runtime="expert")
    assert RagChatService._route_after_deep(manual) is GraphNode.GAP
    assert RagChatService._route_after_deep(auto) is GraphNode.CHAT


# ──────────────────────────────────────────────
# 3. 知识库文档解析（本地文本引擎）
# ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_parse_markdown_produces_chunks(tmp_path):
    doc = tmp_path / "kb_sample.md"
    doc.write_text(
        "# 知识库解析样例\n\n"
        "这是第一段用于验证解析链路的内容。\n\n"
        "## 二级标题\n\n- 条目一\n- 条目二\n",
        encoding="utf-8",
    )
    service = DocumentParseService(vision=object(), ocr=object())
    result = await service.parse(doc, plan=ParsePlan(primary_engine="text-local"))

    assert result.engine == "text-local"
    assert result.attempts and result.attempts[-1].ok is True
    text = "\n".join(chunk.content or "" for chunk in result.chunks)
    assert "知识库解析样例" in text
    assert "条目一" in text
    assert all((chunk.content or "").strip() for chunk in result.chunks)


@pytest.mark.asyncio
async def test_parse_plain_text_produces_chunks(tmp_path):
    doc = tmp_path / "kb_sample.txt"
    doc.write_text("第一行内容\n第二行内容\n", encoding="utf-8")
    service = DocumentParseService(vision=object(), ocr=object())
    result = await service.parse(doc, plan=ParsePlan(primary_engine="text-local"))

    assert result.engine == "text-local"
    assert result.chunks
    assert "第一行内容" in (result.chunks[0].content or "")
