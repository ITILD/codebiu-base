#!/usr/bin/env bash
# ==============================================================================
# 仅更新 47 主服务前端（不重建后端镜像、不改后端代码）
#   ./update-frontend.sh            构建前端 → 上传 → 原子切换目录（立即生效）
#   ./update-frontend.sh --dry-run  只打印动作
#
# 依赖: keys/servers.yaml（或旧 ./servers.yaml）、keys/hosts.env、2-主服务/server_0/deploy.env、本地 Docker
# 产物暂存: LOCAL_STAGE 可覆盖，默认 ~/.cache/codebiu-update/web
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"
SCRIPTS_DIR="$(cd "$HERE/.." && pwd)"
KIT_DIR="$SCRIPTS_DIR/2-主服务"
# shellcheck disable=SC1091
source "$HERE/deploy-config.sh"
FILE="$(resolve_deploy_config "$HERE" || true)"
DRY=0
for a in "$@"; do
    case "$a" in
        --dry-run) DRY=1 ;;
        -h|--help) sed -n '2,10p' "$0" | sed -e 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "未知参数: $a"; exit 1 ;;
    esac
done
[ -n "$FILE" ] && [ -f "$FILE" ] || { echo "缺少服务器清单：请把旧机器的 keys/ 拷过来，或 cp servers.example.yaml keys/servers.yaml 后填写"; exit 1; }

# shellcheck disable=SC1091
source "$SCRIPTS_DIR/lib.sh"
# shellcheck disable=SC1091
source "${DEPLOY_ENV:-$KIT_DIR/server_0/deploy.env}"

# 地址覆盖：keys/hosts.env 优先于清单
load_host_overrides "$HERE"
export DEPLOY_HOME="$HERE"

PY="$(resolve_python "$HERE")" || die "需要带 PyYAML 的 python"
eval "$("$PY" "$HERE/role_env.py" "$FILE" main)"

[ -n "$SSH_HOST" ] || die "服务器清单缺少 main.ssh/ip"
[ -n "$REMOTE_DIR" ] || die "服务器清单缺少 main.deploy.dir"
[ -z "$SSH_KEY" ] || [ -f "$SSH_KEY" ] || die "SSH 密钥不存在: $SSH_KEY"

SSH_OPTS=(-o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -p "$SSH_PORT")
[ -n "$SSH_KEY" ] && SSH_OPTS+=(-i "$SSH_KEY")
RSYNC_RSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -p $SSH_PORT"
[ -n "$SSH_KEY" ] && RSYNC_RSH="$RSYNC_RSH -i $SSH_KEY"
TARGET="$SSH_USER@$SSH_HOST"
remote() { ssh "${SSH_OPTS[@]}" "$TARGET" "$@"; }

STAGE="${LOCAL_STAGE:-$HOME/.cache/codebiu-update/web}"
log "===== 更新前端 → $TARGET:$REMOTE_DIR/nginx/html/index ====="

if [ "$DRY" = 1 ]; then
    log "[dry-run] 构建前端 → $STAGE"
    log "[dry-run] rsync $STAGE/ → $TARGET:$REMOTE_DIR/nginx/html/index.new/"
    log "[dry-run] 远端: mv index index_<时间戳> && mv index.new index"
    exit 0
fi

build_frontend "$STAGE"

log "[1/2] 上传静态产物"
rsync -az --delete -e "$RSYNC_RSH" "$STAGE/" "$TARGET:$REMOTE_DIR/nginx/html/index.new/"

log "[2/2] 原子切换目录"
remote "cd '$REMOTE_DIR/nginx/html' && { [ -d index ] && mv index \"index_\$(date +%Y%m%d_%H%M%S)\" || true; } && mv index.new index"
log "完成：前端已更新（旧版本保留为 index_<时间戳>，nginx 无需 reload）"
