#!/usr/bin/env bash
# ==============================================================================
# 部署配置定位（被 5-服务器管理 下的脚本 source）
#
# 配置优先级：
#   1. 环境变量 DEPLOY_CONFIG 指定的文件
#   2. keys/servers.yaml（真实清单，keys/ 已被 .gitignore 排除）
#   3. ./servers.yaml（旧路径，兼容老机器）
#
# 地址覆盖：keys/hosts.env 中的 MAIN_HOST / TASK_HOST 等会覆盖清单里的 ip/ssh，
#           换服务器只需改 hosts.env，不必改整份清单。
# ==============================================================================

# 输出实际使用的清单路径；找不到返回 1
resolve_deploy_config() {
    local here="$1"
    if [ -n "${DEPLOY_CONFIG:-}" ] && [ -f "$DEPLOY_CONFIG" ]; then
        printf '%s\n' "$DEPLOY_CONFIG"
        return 0
    fi
    if [ -f "$here/keys/servers.yaml" ]; then
        printf '%s\n' "$here/keys/servers.yaml"
        return 0
    fi
    if [ -f "$here/servers.yaml" ]; then
        printf '%s\n' "$here/servers.yaml"
        return 0
    fi
    return 1
}

# 载入地址覆盖（存在才载入；不会覆盖已显式 export 的同名变量）
load_host_overrides() {
    local here="$1"
    local env_file="${HOSTS_ENV:-$here/keys/hosts.env}"
    if [ -f "$env_file" ]; then
        set -a
        # shellcheck disable=SC1090
        . "$env_file"
        set +a
    fi
}

# 文件权限（GNU stat / BSD stat 兼容；取不到返回空）
file_mode() {
    stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1" 2>/dev/null || true
}

# 找一个可用且带 PyYAML 的 python；$1=5-服务器管理 目录
resolve_python() {
    local here="$1"
    local venv="$here/../../../code/backend/server_py/.venv/bin/python"
    local p
    for p in "$venv" python3 python; do
        if command -v "$p" >/dev/null 2>&1 && "$p" -c "import yaml" >/dev/null 2>&1; then
            printf '%s\n' "$p"
            return 0
        fi
    done
    return 1
}
