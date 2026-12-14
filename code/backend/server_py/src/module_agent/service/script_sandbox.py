"""script 沙箱门面(REQ-018 批次 3 → FEAT-SANDBOX-001)

skill_type ∈ {python_script, script} 的执行适配层: 执行后端与会话由 `module_sandbox` 提供
(E2B 云沙箱 → 本地临时目录兜底), 本文件只保留 Skill 契约适配与结果归一化:

- execute_in_sandbox: 一次性执行(脚本类 Skill / 无会话场景)
- make_script_runner: 为 script Skill 生成 impl 闭包(load_impl 单一路径)
- I/O 约定: stdin = JSON(input); stdout 末行若可解析为 JSON object 则作为结构化结果,
  否则整体作为 {"text": stdout}; 退出码非 0 → permanent 失败(SandboxError)
"""

import json

from module_sandbox import SandboxError, get_manager, parse_stdout

__all__ = ["SandboxError", "execute_in_sandbox", "make_script_runner"]


async def execute_in_sandbox(
    language: str,
    code: str,
    skill_input: dict,
    *,
    env_allowed: list[str] | None = None,
    timeout_s: float | None = None,
    extra_files: dict[str, str] | None = None,
    backend: str | None = None,
    session_id: str | None = None,
) -> dict:
    """执行脚本并返回结果 dict(后端按通用配置路由, 不可用显式回退本地)

    :param extra_files: 随脚本落盘的附加文件(社区包多文件脚本树), 相对路径 → 内容
    :param backend: 显式指定后端(e2b / local; None=按通用配置)
    :param session_id: 会话执行(工作区复用, 支持继续执行); None=一次性
    :raises SandboxError: 超时/非零退出/输出超限/语言不支持/后端不可用(permanent)
    """
    manager = get_manager()
    out = await manager.run_script(
        code=code,
        language=language,
        stdin=json.dumps(skill_input or {}, ensure_ascii=False),
        session_id=session_id,
        files=dict(extra_files or {}),
        timeout_s=timeout_s,
        env_allowed=tuple(env_allowed or ()),
        backend=backend,
    )
    result = parse_stdout(out["stdout"])
    if out.get("stderr") and out["stderr"].strip():
        result.setdefault("meta", {})["stderr"] = out["stderr"].strip()[:2000]
    result.setdefault("meta", {})["sandbox"] = {
        **(result.get("meta", {}).get("sandbox") or {}),
        **out["meta"]["sandbox"],
        "truncated": out["truncated"],
        "duration_ms": out["duration_ms"],
    }
    if out.get("files"):
        result.setdefault("files", out["files"])
        result.setdefault("changed_files", sorted(out["files"]))
    return result


def make_script_runner(manifest):
    """为 script/python_script Skill 生成执行闭包(impl 契约签名)

    社区包多文件脚本树: script.files 中的伴随文件随入口脚本落到工作区根,
    `import office` / `from templates import ...` 等相对引用可解析
    """
    script_spec = manifest.script or {}
    language = str(script_spec.get("language") or "python")
    code = str(script_spec.get("code") or "")
    env_allowed = list(script_spec.get("env_allowed") or [])
    extra_files = {
        str(rel): str(content)
        for rel, content in (script_spec.get("files") or {}).items()
    }

    async def run(skill_input: dict, ctx, caps, progress) -> dict:
        await progress(30, f"沙箱执行 {language} 脚本")
        result = await execute_in_sandbox(
            language,
            code,
            skill_input,
            env_allowed=env_allowed,
            timeout_s=manifest.execution.inline_timeout_s,
            extra_files=extra_files,
            # 同一对话/任务的多次脚本调用共享工作区(上一轮产物本轮可见), 与 sys.code_exec 一致
            session_id=getattr(ctx, "sandbox_session_id", None),
        )
        await progress(100, "执行完成")
        return result

    return run
