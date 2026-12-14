"""code_exec Skill(static, FEAT-AICAP-018): 思维运行时的沙箱代码执行句柄

思维(thinking)/专家(expert)运行时的 ReAct 循环通过本 Skill 在隔离沙箱中执行模型生成的
代码(python / bash / node): 后端由平台沙箱模块 module_sandbox 路由(通用配置 sandbox.backend:
e2b / local), 与脚本类 Skill 共用同一执行链与资源边界; requires_features=["sandbox"]
→ 沙箱不可用时 ToolGate 显式跳过。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from module_agent.skills.manifest import (
    ExecutionSpec,
    IdempotencySpec,
    RetrySpec,
    SkillManifest,
    SkillNature,
)
from module_agent.skills.registry import register_skill

if TYPE_CHECKING:  # 仅类型注解用, 运行期不导入(避免注册链循环)
    from module_agent.service.skill_runtime import (
        CapabilityResolution,
        ProgressFn,
        SkillContext,
    )

register_skill(
    SkillManifest(
        namespace="sys",
        key="code_exec",
        name="沙箱代码执行",
        description=(
            "在隔离沙箱中执行一段代码并返回输出, 用于精确数值计算、日期/单位换算、数据加工、"
            "格式转换与文件产物生成等不宜心算的任务。language 可选 python(默认, 标准库; "
            "本地后端另有 Pillow/OpenCV/numpy) / bash(shell 命令, 可用 unzip/zip 等) / "
            "node(本地后端预置 pptxgenjs 可生成 PPTX)。可选 input(JSON 对象)经 stdin 传入, "
            "脚本内用 json.load(sys.stdin) 或变量 sandbox_input 读取; 请在最后一行 print 一个 "
            "JSON 对象作为结果。同一对话内多次执行共享同一工作区(写出的文件后续可见); "
            "用户上传的附件原文件在 attachments/ 目录下, 可直接读取处理。"
        ),
        category="action",
        nature=SkillNature.STATIC.value,
        impl_ref="module_agent.skills.builtin.code_exec:run",
        input_schema={
            "type": "object",
            "required": ["code"],
            "properties": {
                "code": {
                    "type": "string",
                    "maxLength": 20000,
                    "description": "要执行的代码(默认 Python; language=bash 时为 shell 命令, node 时为 JS)",
                },
                "language": {
                    "type": "string",
                    "enum": ["python", "bash", "node"],
                    "description": "执行语言: python(默认)/bash/node",
                },
                "input": {
                    "type": "object",
                    "description": "可选 JSON 输入, 脚本内经 stdin / sandbox_input 读取",
                },
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "脚本 stdout(非 JSON 末行时)"},
                "stdout": {"type": "string", "description": "脚本 stdout 原文"},
                "changed_files": {
                    "type": "array", "items": {"type": "string"},
                    "description": "本次新增/修改的工作区文件(相对路径)",
                },
            },
        },
        execution=ExecutionSpec(modes=["inline"], inline_timeout_s=60, resource_domain="none"),
        idempotency=IdempotencySpec(keys=[]),
        retry=RetrySpec(max=0),
        # 任意代码(沙箱 allow_net 开启时可联网): 按外部副作用声明, 不进入幂等重放
        side_effects="external",
        requires_features=["sandbox"],
        agent_callable=True,
    )
)


async def run(
    skill_input: dict,
    ctx: SkillContext,
    caps: CapabilityResolution,
    progress: ProgressFn,
) -> dict:
    """模型生成的代码 → 沙箱执行(会话内续跑: 多轮代码共享同一工作区)"""
    from module_agent.service.script_sandbox import execute_in_sandbox

    language = str(skill_input.get("language") or "python").strip().lower()
    if language not in ("python", "bash", "node"):
        language = "python"
    code = str(skill_input.get("code") or "").strip()
    payload = skill_input.get("input")
    # 同一对话注入的会话 id: 上一轮写出的文件在本轮可见, 结果文件也可回传给模型
    session_id = getattr(ctx, "sandbox_session_id", None)
    await progress(30, f"在沙箱中执行 {language} 代码")
    result = await execute_in_sandbox(
        language,
        code,
        dict(payload) if isinstance(payload, dict) else {},
        session_id=session_id,
    )
    await progress(100, "执行完成")
    # 非 JSON 末行时 parse 只给 text; 补 stdout 原文便于模型继续推理
    result.setdefault("stdout", str(result.get("text") or ""))
    result.setdefault("language", language)
    return result
