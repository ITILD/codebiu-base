"""FEAT-SANDBOX-001 module_sandbox 服务层验收

覆盖: 一次性执行与变更文件回读 / 会话续跑 / 路径安全 / 超时与取消不留孤儿 / 输出封顶 /
并发上限 / 后端路由与显式回退 / 状态与探测 / LangGraph execute 语义的命令执行。
不依赖 e2b 与 Deno: e2b 的可用分支以 monkeypatch 模拟, 真实云端联调见验收条目。
"""

import asyncio
import json
import subprocess
import time
import uuid
from types import SimpleNamespace

import pytest

from common.config.dynamic.schemas import E2BSandboxSettings, SandboxSettings
from module_sandbox import ExecRequest, SandboxError, get_manager, parse_stdout
from module_sandbox.service.base import fingerprint, safe_relpath
from module_sandbox.service.e2b import E2BBackend
from module_sandbox.service.local import LocalBackend


@pytest.fixture
def manager():
    m = get_manager()
    m.override_settings(SandboxSettings(backend="local"))
    yield m
    m.override_settings(None)


def _py(code: str) -> str:
    return "import sys, json\n" + code


def _orphan_marker() -> str:
    return f"codebiu_orphan_{uuid.uuid4().hex[:8]}"


def _orphan_alive(marker: str) -> bool:
    out = subprocess.run(["pgrep", "-f", marker], capture_output=True, text=True)
    return bool(out.stdout.strip())


class TestUnits:
    def test_parse_stdout_json_last_line(self):
        assert parse_stdout('log\n{"ok": true}') == {"ok": True}

    def test_parse_stdout_plain_text(self):
        assert parse_stdout("hello") == {"text": "hello"}

    def test_fingerprint_changes_with_content(self):
        assert fingerprint(b"a") != fingerprint(b"b")
        assert fingerprint(b"a") == fingerprint(b"a")

    def test_safe_relpath_blocks_escape_and_reserved(self):
        with pytest.raises(SandboxError, match="非法"):
            safe_relpath("../x.txt")
        with pytest.raises(SandboxError, match="保留前缀"):
            safe_relpath("_codebiu_entry.py")
        assert safe_relpath("dir/a.txt") == "dir/a.txt"


class TestOneshot:
    async def test_result_and_changed_files(self, manager):
        out = await manager.oneshot_result(
            ExecRequest(
                language="python",
                code=_py(
                    "d = json.load(sys.stdin)\n"
                    "open('result.txt','w').write(str(d['n'] * 2))\n"
                    "print(json.dumps({'value': d['n'] * 2}))"
                ),
                stdin=json.dumps({"n": 21}),
                files={"input/data.txt": "hi"},
            )
        )
        assert out["stdout"].strip() == '{"value": 42}'
        # 变更文件回读(脚本产物), 调用方投放的输入文件不算变更
        assert out["changes"]["added"] == ["result.txt"]
        assert out["files"]["result.txt"] == "42"
        assert out["meta"]["sandbox"]["backend"] == "local"

    async def test_oneshot_destroys_workspace(self, manager):
        out = await manager.oneshot_result(ExecRequest(language="python", code="print('{\"ok\":1}')"))
        assert out["exit_code"] == 0
        assert await manager.list_sessions() == []

    async def test_plain_text_result_keeps_text_channel(self, manager):
        out = await manager.oneshot_result(ExecRequest(language="python", code="print('plain')"))
        assert out["stdout"].strip() == "plain"
        assert out["files"] == {}

    async def test_shell_command_oneshot(self, manager):
        out = await manager.run_shell("echo langgraph-exec")
        assert out["stdout"].strip() == "langgraph-exec"
        assert out["exit_code"] == 0


class TestSession:
    async def test_continue_execution_shares_workspace(self, manager):
        """同一会话多次执行: 后续步骤可见前序产物(支持继续执行)"""
        session = await manager.open_session("agent-pytest")
        try:
            _, first = await session.exec(
                ExecRequest(language="python", code="open('a.txt','w').write('hello')")
            )
            assert first["added"] == ["a.txt"]
            result, second = await session.exec(
                ExecRequest(language="python", code="print(open('a.txt').read())")
            )
            assert result.stdout.strip() == "hello"
            assert second["added"] == []  # 未产生新文件
        finally:
            await manager.close_session("agent-pytest")

    async def test_modified_and_deleted_detection(self, manager):
        session = await manager.open_session()
        try:
            await session.put_files({"a.txt": "1", "b.txt": "2"})
            _, changes = await session.exec(
                ExecRequest(language="bash", code="echo 2 >> a.txt; rm b.txt")
            )
            assert changes["modified"] == ["a.txt"]
            assert changes["deleted"] == ["b.txt"]
        finally:
            await manager.close_session(session.session_id)

    async def test_listing_excludes_control_files(self, manager):
        session = await manager.open_session()
        try:
            await session.exec(ExecRequest(language="python", code="open('keep.txt','w').write('x')"))
            paths = {item.path for item in await session.list_files()}
            assert paths == {"keep.txt"}  # 入口脚本/stdin/日志等控制文件不暴露
        finally:
            await manager.close_session(session.session_id)

    async def test_reopen_same_id_resumes_workspace(self, manager):
        session = await manager.open_session("agent-resume")
        await session.exec(ExecRequest(language="python", code="open('state.txt','w').write('v1')"))
        again = await manager.open_session("agent-resume")
        assert again.session_id == session.session_id
        result, _ = await again.exec(ExecRequest(language="python", code="print(open('state.txt').read())"))
        assert result.stdout.strip() == "v1"
        await manager.close_session("agent-resume")

    async def test_expired_session_recycled(self, manager):
        session = await manager.open_session("agent-expire")
        session.last_used_at -= session.ttl_s + 1
        with pytest.raises(SandboxError, match="会话"):
            await manager.get_session("agent-expire")
        assert await manager.list_sessions() == []

    async def test_put_files_blocks_escape(self, manager):
        session = await manager.open_session()
        try:
            with pytest.raises(SandboxError, match="非法"):
                await session.put_files({"../escape.txt": "x"})
        finally:
            await manager.close_session(session.session_id)


class TestAsyncSafety:
    async def test_timeout_kills_process_group_without_orphans(self, manager):
        marker = _orphan_marker()
        code = (
            "import subprocess, time\n"
            f"subprocess.Popen(['bash','-c','exec -a {marker} sleep 30'])\n"
            "time.sleep(30)\n"
        )
        started = time.monotonic()
        with pytest.raises(SandboxError, match="超时"):
            await manager.oneshot_result(ExecRequest(language="python", code=code, timeout_s=1))
        assert time.monotonic() - started < 8  # 及时返回, 不拖住事件循环
        await asyncio.sleep(0.2)
        assert not _orphan_alive(marker), "超时后孙进程必须随进程组一起回收"

    async def test_cancellation_returns_fast_and_kills(self, manager):
        marker = _orphan_marker()
        code = (
            "import subprocess, time\n"
            f"subprocess.Popen(['bash','-c','exec -a {marker} sleep 30'])\n"
            "time.sleep(30)\n"
        )
        task = asyncio.create_task(
            manager.oneshot_result(ExecRequest(language="python", code=code, timeout_s=60))
        )
        await asyncio.sleep(0.5)
        started = time.monotonic()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert time.monotonic() - started < 3, "取消后必须立即返回, 不得卡住调用方"
        await asyncio.sleep(0.2)
        assert not _orphan_alive(marker)

    async def test_output_flood_killed(self, manager):
        code = "while True:\n    print('x' * 8192)\n"
        started = time.monotonic()
        with pytest.raises(SandboxError, match="输出超限"):
            await manager.oneshot_result(
                ExecRequest(language="python", code=code, timeout_s=30, max_output_bytes=16 * 1024)
            )
        assert time.monotonic() - started < 10

    async def test_nonzero_exit_is_permanent(self, manager):
        with pytest.raises(SandboxError, match="退出码 3"):
            await manager.oneshot_result(
                ExecRequest(language="python", code="import sys; sys.stderr.write('boom'); sys.exit(3)")
            )

    async def test_concurrency_limit_serializes(self, manager):
        """并发上限=1 时两个脚本串行, 不会瞬间拉起大量进程压垮服务"""
        manager.override_settings(SandboxSettings(backend="local", max_concurrency=1))
        job = ExecRequest(language="python", code="import time; time.sleep(1)")
        started = time.monotonic()
        await asyncio.gather(manager.oneshot_result(job), manager.oneshot_result(job))
        assert time.monotonic() - started >= 1.8

    async def test_env_is_isolated(self, manager, monkeypatch):
        monkeypatch.setenv("CODEBIU_SANDBOX_SECRET", "leak")
        out = await manager.oneshot_result(
            ExecRequest(language="python", code="import os; print('{\"v\": %r}' % os.environ.get('CODEBIU_SANDBOX_SECRET'))")
        )
        assert out["stdout"].strip() == '{"v": None}'
        # 显式声明后才放行
        out = await manager.oneshot_result(
            ExecRequest(
                language="python",
                code="import os; print('{\"v\": %r}' % os.environ.get('CODEBIU_SANDBOX_SECRET'))",
                env_allowed=("CODEBIU_SANDBOX_SECRET",),
            )
        )
        assert out["stdout"].strip() == '{"v": \'leak\'}'


class TestRouting:
    async def test_default_config_falls_back_to_local(self, manager):
        manager.override_settings(SandboxSettings(backend="e2b"))
        status = await manager.status()
        assert status["configured_backend"] == "e2b"
        assert status["active_backend"] == "local" and status["fallback"] is True
        assert await manager.ready() is True
        session = await manager.open_session("agent-fallback")
        assert session.backend.key == "local"
        assert "E2B" in session.fallback_from
        await manager.close_session("agent-fallback")

    async def test_no_fallback_raises(self, manager):
        manager.override_settings(SandboxSettings(backend="e2b", fallback_to_local=False))
        with pytest.raises(SandboxError, match="沙箱后端不可用"):
            await manager.open_session()
        assert await manager.ready() is False

    async def test_unknown_backend_rejected(self, manager):
        with pytest.raises(SandboxError, match="未知沙箱后端"):
            await manager.open_session(backend="docker")

    async def test_e2b_available_routes_remote(self, manager, monkeypatch):
        """e2b 可用(monkeypatch 模拟)时不再回退 local"""
        from module_sandbox.service.e2b import E2BBackend

        monkeypatch.setattr(E2BBackend, "available", lambda self: (True, "simulated"))
        manager.override_settings(SandboxSettings(backend="e2b", e2b={"api_key": "k"}))
        status = await manager.status()
        assert status["active_backend"] == "e2b" and status["fallback"] is False

    async def test_legacy_langgraph_value_maps_to_local(self):
        settings = SandboxSettings(backend="langgraph")
        assert settings.backend == "local"


class TestStatusAndProbe:
    async def test_status_shape(self, manager):
        status = await manager.status()
        assert set(status["backends"]) == {"e2b", "local"}
        assert status["backends"]["local"]["available"] is True
        assert status["max_concurrency"] >= 1
        assert status["session_ttl_s"] >= 60
        assert status["sessions"]["max"] >= 1

    async def test_probe_ok(self, manager):
        probe = await manager.probe()
        assert probe["ok"] is True and probe["backend"] == "local"

    async def test_startup_reports_status(self, manager):
        status = await manager.startup()
        assert status["active_backend"] == "local"


class TestCodeExecSkill:
    def test_manifest_declares_sandbox_feature(self):
        from module_agent.skills.registry import get_skill

        manifest = get_skill("sys.code_exec")
        assert manifest is not None and manifest.agent_callable is True
        assert manifest.requires_features == ["sandbox"]

    async def test_skill_runs_in_conversation_session(self, manager):
        """同一对话注入的 sandbox_session_id 让多轮代码共享工作区"""
        from module_agent.service.skill_runtime import SkillContext
        from module_agent.skills.builtin.code_exec import run

        async def _noop(percent: int, message: str = "") -> None:
            return None

        ctx = SkillContext(user_id="pytest", entry="agent", sandbox_session_id="agent-skill-demo")
        first = await run(
            {"code": "open('n.txt','w').write('7')"}, ctx, None, _noop
        )
        assert "n.txt" in (first.get("changed_files") or [])
        second = await run(
            {"code": "print(open('n.txt').read())"}, ctx, None, _noop
        )
        assert second["stdout"].strip() == "7"
        await manager.close_session("agent-skill-demo")


class TestLocalBackendOpenClose:
    async def test_workspace_created_and_removed(self, tmp_path):
        ws = tmp_path / "ws"
        backend = LocalBackend(ws)
        await backend.open()
        assert ws.exists()
        await backend.close()
        assert not ws.exists()


def _fake_sbx(*, install_exit: int = 0) -> SimpleNamespace:
    """最小 AsyncSandbox 替身: 记录文件写入与命令; npm install 按给定退出码返回(不连云端)"""
    log = {"commands": [], "written": {}}

    class _Files:
        async def write(self, path, data):
            log["written"][path] = bytes(data)

        async def read(self, path, **kwargs):
            log.setdefault("reads", []).append((path, kwargs))
            return bytearray(b"\x89PNG\r\n\x1a\n")

    class _Commands:
        async def run(self, cmd, **kwargs):
            log["commands"].append((cmd, kwargs))
            if install_exit and "npm install" in cmd:  # SDK 对非零退出码抛异常而非返回结果
                raise RuntimeError(f"CommandExitException: Command exited with code {install_exit} and error: npm ERR!")
            return SimpleNamespace(exit_code=0, stdout="", stderr="")

    return SimpleNamespace(files=_Files(), commands=_Commands(), log=log)


class TestE2BBackendContract:
    """e2b 后端与 SDK v2 / 官方模板的契约细节(不连云端, 用替身沙箱验证调用参数)"""

    def test_default_template_is_v1(self):
        """官方模板名 code-interpreter-v1(旧名 code-interpreter 已 404): schema 默认与后端默认一致"""
        assert E2BSandboxSettings().template == "code-interpreter-v1"
        assert E2BBackend(api_key="k")._template == "code-interpreter-v1"
        assert E2BBackend(api_key="k", template="  ")._template == "code-interpreter-v1"

    async def test_read_file_reads_bytes(self):
        """SDK v2 files.read 默认 text 会损坏二进制: 必须以 format="bytes" 读取并转回 bytes"""
        sbx = _fake_sbx()
        backend = E2BBackend(api_key="k")
        backend._sbx = sbx
        data = await backend.read_file("out/图.png")
        assert isinstance(data, bytes) and data.startswith(b"\x89PNG")
        assert sbx.log["reads"] == [("/tmp/codebiu_ws/out/图.png", {"format": "bytes"})]

    async def test_prepare_node_modules_success_sets_env(self):
        """会话打开: 技能包 node 依赖装到工作区外 → 执行时经 NODE_PATH 注入(与 local 预装目录同版本)"""
        sbx = _fake_sbx(install_exit=0)
        backend = E2BBackend(api_key="k")
        backend._sbx = sbx
        await backend._prepare_node_modules()
        assert backend._node_path == "/tmp/codebiu_node/node_modules"
        assert backend._envs() == {"NODE_PATH": "/tmp/codebiu_node/node_modules"}
        (cmd, _kwargs), = sbx.log["commands"]
        assert "npm install" in cmd and "pptxgenjs@4.0.1" in cmd and "docx@9.16.2" in cmd
        assert "/tmp/codebiu_ws" not in cmd  # 不进工作区, 否则会污染产物清单与文件列表

    async def test_prepare_node_modules_failure_keeps_sandbox_usable(self, caplog):
        """npm 不可用/安装失败(非零退出)只告警: python/bash 仍可执行, node 技能脚本以找不到模块显式失败"""
        sbx = _fake_sbx(install_exit=3)
        backend = E2BBackend(api_key="k")
        backend._sbx = sbx
        with caplog.at_level("WARNING"):
            await backend._prepare_node_modules()
        assert backend._node_path is None and backend._envs() is None
        assert any("node 依赖安装失败" in r.message and "code 3" in r.message for r in caplog.records)
        result = await backend.run(ExecRequest(language="python", code="print('ok')"))
        assert result.exit_code == 0

    async def test_run_injects_node_path_and_writes_entry(self):
        """执行: 入口脚本写入工作区, 命令以工作区为 cwd 且携带 NODE_PATH"""
        sbx = _fake_sbx(install_exit=0)
        backend = E2BBackend(api_key="k")
        backend._sbx = sbx
        await backend._prepare_node_modules()
        sbx.log["commands"].clear()
        result = await backend.run(ExecRequest(language="node", code="console.log(1)"))
        assert result.exit_code == 0
        assert sbx.log["written"]["/tmp/codebiu_ws/_codebiu_entry.js"] == b"console.log(1)"
        cmd, kwargs = sbx.log["commands"][-1]
        assert cmd == "cd /tmp/codebiu_ws && node _codebiu_entry.js"
        assert kwargs["envs"] == {"NODE_PATH": "/tmp/codebiu_node/node_modules"}
