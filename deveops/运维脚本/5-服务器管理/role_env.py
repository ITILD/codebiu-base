#!/usr/bin/env python3
"""解析服务器清单，输出可直接 eval 的 KEY=VALUE（供 bash 脚本使用）

用法:
    python3 role_env.py <servers.yaml> <role>
    role ∈ main / task（deps 仅提供凭据，无独立 ssh）

地址覆盖（优先级最高，来自 keys/hosts.env）:
    MAIN_HOST / TASK_HOST
    MAIN_SSH_PORT / MAIN_SSH_USER / MAIN_SSH_KEY
    TASK_SSH_PORT / TASK_SSH_USER / TASK_SSH_KEY

密钥相对路径解析顺序:
    $DEPLOY_HOME/<key>  →  清单所在目录/<key>  →  $DEPLOY_HOME/<key>
（这样 keys/servers.yaml 里写 "keys/47.x" 或 "47.x" 都能找到）
"""

import os
import shlex
import sys

import yaml


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit("用法: role_env.py <servers.yaml> <role>")
    path, role = sys.argv[1], sys.argv[2]
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    section = data.get(role)
    if not isinstance(section, dict):
        sys.exit(f"servers.yaml 中缺少角色: {role}")

    ssh = section.get("ssh") or {}
    deploy = section.get("deploy") or {}
    deps = data.get("deps") or {}
    cred = deps.get("credentials") or {}
    upper = role.upper()

    def override(name: str, fallback):
        value = os.environ.get(name)
        return value if value else fallback

    home = os.environ.get("DEPLOY_HOME") or os.path.dirname(
        os.path.dirname(os.path.abspath(path))
    )

    def resolve_key(raw: str) -> str:
        if not raw:
            return ""
        if os.path.isabs(raw):
            return raw
        for base in (home, os.path.dirname(os.path.abspath(path))):
            candidate = os.path.normpath(os.path.join(base, raw))
            if os.path.exists(candidate):
                return candidate
        return os.path.normpath(os.path.join(home, raw))

    main_ip = override("MAIN_HOST", (data.get("main") or {}).get("ip") or "")
    task_ip = override("TASK_HOST", (data.get("task") or {}).get("ip") or "")
    host = override(f"{upper}_HOST", ssh.get("host") or section.get("ip") or "")
    port = override(f"{upper}_SSH_PORT", ssh.get("port") or 22)
    user = override(f"{upper}_SSH_USER", ssh.get("user") or "root")
    key = resolve_key(str(override(f"{upper}_SSH_KEY", ssh.get("key") or "")))
    file_domain = (data.get("task") or {}).get("file_domain") or ""

    def emit(name: str, value) -> None:
        print(f"{name}={shlex.quote(str('' if value is None else value))}")

    emit("ROLE_NAME", section.get("name") or role)
    emit("REMOTE_IP", host)
    emit("SSH_HOST", host)
    emit("SSH_PORT", port)
    emit("SSH_USER", user)
    emit("SSH_KEY", key)
    emit("REMOTE_DIR", deploy.get("dir") or "")
    emit("REMOTE_DEPS_DIR", deploy.get("deps_dir") or "")
    emit("MAIN_IP", main_ip)
    emit("TASK_IP", task_ip)
    emit("PEER_IP", task_ip if role == "main" else main_ip)
    emit("DOMAIN", section.get("domain") or "")
    emit("FILE_DOMAIN", file_domain)
    emit("CERT_EMAIL", section.get("cert_email") or "")
    emit("D_NGINX_PORT", deploy.get("nginx_http_port") or 3002)
    emit("D_NGINX_HTTPS_PORT", deploy.get("nginx_https_port") or 443)
    emit("D_ENABLE_HTTPS", 1 if deploy.get("enable_https") else 0)
    emit("D_SERVER_PORT", deploy.get("server_port") or 3001)
    emit("D_REPLICAS", deploy.get("replicas") or 1)
    emit("D_CONCURRENCY", deploy.get("concurrency") or 1)
    emit("D_QUEUES", deploy.get("queues") or "task_queue,q_interactive")
    emit("D_PROBE_PORT", deploy.get("host_probe_port") or 8700)
    emit("D_PROBE_TOKEN", deploy.get("host_probe_token") or "change-me")
    emit("PG_PASSWORD", cred.get("pg_password") or "change-me")
    emit("REDIS_PASSWORD", cred.get("redis_password") or "change-me")
    emit("RUSTFS_ACCESS_KEY", cred.get("rustfs_access_key") or "rustfsadmin")
    emit("RUSTFS_SECRET_KEY", cred.get("rustfs_secret_key") or "change-me")
    emit("MILVUS_PASSWORD", cred.get("milvus_password") or "Milvus@2025root")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
