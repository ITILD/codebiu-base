"""FEAT-SANDBOX-001 /sandbox 暴露通道验收: 会话生命周期 / 续跑 / 文件回读 / 权限"""

import pytest


class TestSandboxApi:
    async def test_status_shape(self, client):
        resp = await client.get("/sandbox/status")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["configured_backend"] in {"e2b", "local"}
        assert set(data["backends"]) == {"e2b", "local"}
        if data["configured_backend"] == "e2b" and not data["backends"]["e2b"]["available"]:
            assert data["active_backend"] == "local" and data["fallback"] is True
        assert data["backends"]["local"]["available"] is True
        assert {"timeout_s", "max_output_kb", "max_concurrency", "session_ttl_s", "sessions"} <= set(data)

    async def test_probe_runs_real_script(self, client):
        status = (await client.get("/sandbox/status")).json()
        resp = await client.post("/sandbox/probe")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        # 生效后端由通用配置决定(e2b 已配 key 即真实云端探测), 探测结果须与状态接口一致
        assert data["ok"] is True and data["backend"] == status["active_backend"]
        assert data["elapsed_ms"] >= 0

    async def test_oneshot_returns_changed_files(self, client):
        resp = await client.post(
            "/sandbox/oneshot",
            json={
                "language": "python",
                "code": "open('out.txt','w').write('done')\nprint('{\"ok\": true}')",
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["exit_code"] == 0
        assert data["changes"]["added"] == ["out.txt"]
        assert data["files"]["out.txt"] == "done"
        assert data["meta"]["sandbox"]["oneshot"] is True

    async def test_session_continue_and_files(self, client):
        created = await client.post("/sandbox/sessions", json={"session_id": "api-pytest"})
        assert created.status_code == 200, created.text
        assert created.json()["session_id"] == "api-pytest"
        try:
            first = await client.post(
                "/sandbox/sessions/api-pytest/exec",
                json={"language": "python", "code": "open('a.txt','w').write('hi')"},
            )
            assert first.status_code == 200, first.text
            assert first.json()["changes"]["added"] == ["a.txt"]

            second = await client.post(
                "/sandbox/sessions/api-pytest/exec",
                json={"language": "python", "code": "print(open('a.txt').read())"},
            )
            assert second.status_code == 200, second.text
            assert second.json()["stdout"].strip() == "hi"

            listing = await client.get("/sandbox/sessions/api-pytest/files")
            assert listing.status_code == 200
            assert {item["path"] for item in listing.json()} == {"a.txt"}

            content = await client.get("/sandbox/sessions/api-pytest/files/a.txt")
            assert content.status_code == 200 and content.text == "hi"
        finally:
            closed = await client.delete("/sandbox/sessions/api-pytest")
            assert closed.status_code == 200 and closed.json()["closed"] is True
        missing = await client.get("/sandbox/sessions/api-pytest")
        assert missing.status_code == 404

    async def test_session_shell_command(self, client):
        await client.post("/sandbox/sessions", json={"session_id": "api-shell"})
        try:
            resp = await client.post(
                "/sandbox/sessions/api-shell/exec", json={"command": "echo langgraph"}
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["stdout"].strip() == "langgraph"
        finally:
            await client.delete("/sandbox/sessions/api-shell")

    async def test_put_files_and_run(self, client):
        await client.post("/sandbox/sessions", json={"session_id": "api-files"})
        try:
            put = await client.post(
                "/sandbox/sessions/api-files/files", json={"files": {"data/n.txt": "41"}}
            )
            assert put.status_code == 200 and put.json()["paths"] == ["data/n.txt"]
            resp = await client.post(
                "/sandbox/sessions/api-files/exec",
                json={
                    "language": "python",
                    "code": "print(int(open('data/n.txt').read()) + 1)",
                },
            )
            assert resp.json()["stdout"].strip() == "42"
        finally:
            await client.delete("/sandbox/sessions/api-files")

    async def test_bad_body_and_unknown_session(self, client):
        bad = await client.post("/sandbox/oneshot", json={})
        assert bad.status_code == 400
        missing = await client.post(
            "/sandbox/sessions/not-exist/exec", json={"language": "python", "code": "print(1)"}
        )
        assert missing.status_code == 400

    async def test_requires_sandbox_permission(self, user_client):
        """沙箱域权限默认不授予普通用户"""
        assert (await user_client.get("/sandbox/status")).status_code == 403
        assert (await user_client.post("/sandbox/sessions", json={})).status_code == 403
        assert (await user_client.post("/sandbox/probe")).status_code == 403

    async def test_traversal_rejected(self, client):
        await client.post("/sandbox/sessions", json={"session_id": "api-escape"})
        try:
            resp = await client.post(
                "/sandbox/sessions/api-escape/files", json={"files": {"../x.txt": "x"}}
            )
            assert resp.status_code == 400
        finally:
            await client.delete("/sandbox/sessions/api-escape")
