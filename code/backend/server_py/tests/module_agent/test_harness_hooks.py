"""工具生命周期钩子(REQ-019 批次 7): before 拒绝 / after 改写 / 异常旁路 / 通配与覆盖"""

import pytest

from module_agent.skills import hooks


@pytest.fixture(autouse=True)
def _isolate_registry():
    hooks.clear_tool_hooks()
    yield
    hooks.clear_tool_hooks()


def _ctx(name: str = "kb_search") -> hooks.ToolHookContext:
    return hooks.ToolHookContext(tool_name=name, args={"query": "x"}, skill_uid="sys.kb_search")


@pytest.mark.asyncio
async def test_no_hooks_pass_through():
    assert await hooks.run_before_tool_hooks(_ctx()) is None
    assert await hooks.run_after_tool_hooks(_ctx(), "raw") == "raw"


@pytest.mark.asyncio
async def test_before_first_deny_wins_and_specific_precedes_wildcard():
    order: list[str] = []

    async def specific(ctx):
        order.append("specific")
        return None  # 放行, 继续问通配钩子

    def wildcard(ctx):
        order.append("wildcard")
        return "quota"  # 同步钩子同样支持

    async def never(ctx):
        order.append("never")
        return "should-not-run"

    hooks.register_tool_hooks("kb_search", before=specific)
    hooks.register_tool_hooks("*", before=wildcard)
    hooks.register_tool_hooks("other_tool", before=never)  # 不匹配的工具不触发

    assert await hooks.run_before_tool_hooks(_ctx()) == "quota"
    assert order == ["specific", "wildcard"]


@pytest.mark.asyncio
async def test_after_chain_mutates_in_order():
    hooks.register_tool_hooks("kb_search", after=lambda ctx, r: r.upper())
    hooks.register_tool_hooks("*", after=lambda ctx, r: f"[{r}]")
    assert await hooks.run_after_tool_hooks(_ctx(), "echo") == "[ECHO]"
    # after 返回 None 表示不改写
    hooks.register_tool_hooks("kb_search", after=lambda ctx, r: None)
    assert await hooks.run_after_tool_hooks(_ctx(), "echo") == "[echo]"


@pytest.mark.asyncio
async def test_hook_exception_is_tolerated():
    def boom_before(ctx):
        raise RuntimeError("hook down")

    async def boom_after(ctx, result):
        raise RuntimeError("hook down")

    hooks.register_tool_hooks("*", before=boom_before, after=boom_after)
    assert await hooks.run_before_tool_hooks(_ctx()) is None  # 异常 = 放行
    assert await hooks.run_after_tool_hooks(_ctx(), "raw") == "raw"  # 异常 = 保留原结果


@pytest.mark.asyncio
async def test_reregister_replaces_and_clear():
    hooks.register_tool_hooks("kb_search", before=lambda ctx: "no")
    assert await hooks.run_before_tool_hooks(_ctx()) == "no"
    hooks.register_tool_hooks("kb_search")  # 同名重复注册以最后一次为准
    assert await hooks.run_before_tool_hooks(_ctx()) is None
    hooks.register_tool_hooks("*", before=lambda ctx: "no")
    hooks.clear_tool_hooks()
    assert await hooks.run_before_tool_hooks(_ctx()) is None


def test_manifest_parallel_safe_declaration():
    from module_agent.skills.manifest import SkillManifest

    def manifest(side_effects: str) -> SkillManifest:
        return SkillManifest(
            key="demo",
            name="demo",
            description="demo",
            impl_ref="x:y",
            side_effects=side_effects,
            input_schema={"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
            output_schema={"type": "object", "properties": {"r": {"type": "string"}}},
        )

    assert manifest("read").parallel_safe is True
    assert manifest("none").parallel_safe is True
    assert manifest("write").parallel_safe is False
    assert manifest("external").parallel_safe is False
