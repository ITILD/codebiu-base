#!/usr/bin/env bash
# ==============================================================================
# 服务器清单自检：读取服务器清单，逐台测试 SSH 连通性与远端 docker
#   ./check.sh                 # 使用 keys/servers.yaml（或旧 ./servers.yaml）
#   ./check.sh path/to/x.yaml  # 检查指定清单
#
# 地址以 keys/hosts.env 为准（MAIN_HOST / TASK_HOST），换服务器只改该文件。
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"
# shellcheck disable=SC1091
source "$HERE/deploy-config.sh"

if [ "$#" -ge 1 ] && [ -n "${1:-}" ]; then
    FILE="$1"
else
    FILE="$(resolve_deploy_config "$HERE" || true)"
fi
[ -n "$FILE" ] && [ -f "$FILE" ] || {
    echo "缺少服务器清单：请把旧机器的 keys/ 拷过来，或 cp servers.example.yaml keys/servers.yaml 后填写"
    exit 1
}
[ "$(file_mode "$FILE")" = "600" ] || echo "提示: 建议 chmod 600 $FILE（含敏感信息）"

load_host_overrides "$HERE"
export DEPLOY_HOME="$HERE"
PY="$(resolve_python "$HERE")" || {
    echo "需要带 PyYAML 的 python：python3 -m pip install pyyaml"
    exit 1
}

echo "清单: $FILE"
echo "地址: MAIN_HOST=${MAIN_HOST:-<清单>}  TASK_HOST=${TASK_HOST:-<清单>}"
echo

fail=0
for role in main task; do
    eval "$("$PY" "$HERE/role_env.py" "$FILE" "$role")"
    [ -n "$SSH_HOST" ] || { echo "跳过 $role：未配置 host/ip"; continue; }
    opts=(-o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 -p "$SSH_PORT")
    if [ -n "$SSH_KEY" ]; then
        if [ ! -f "$SSH_KEY" ]; then
            echo "FAIL $role($ROLE_NAME)：密钥不存在 $SSH_KEY"
            fail=1
            continue
        fi
        opts+=(-i "$SSH_KEY")
    fi
    if out="$(ssh "${opts[@]}" "$SSH_USER@$SSH_HOST" 'echo ok; command -v docker >/dev/null 2>&1 && echo docker=yes || echo docker=no' 2>&1)"; then
        echo "OK   $role($ROLE_NAME) $SSH_USER@$SSH_HOST:$SSH_PORT ${out//$'\n'/ }"
    else
        echo "FAIL $role($ROLE_NAME) $SSH_USER@$SSH_HOST:$SSH_PORT -> ${out##*$'\n'}"
        fail=1
    fi
done

[ "$fail" = "0" ] && echo "全部通过" || echo "存在失败项"
exit "$fail"
