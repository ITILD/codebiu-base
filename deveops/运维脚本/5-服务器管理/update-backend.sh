#!/usr/bin/env bash
# ==============================================================================
# 后端更新（47 主服务）
#   ./update-backend.sh             仅同步代码（依赖未变）：rsync 到外挂目录 + 重启 server
#   ./update-backend.sh --full      依赖变化：重新打镜像并发布（跳过前端构建）
#   ./update-backend.sh --dry-run   只打印动作（默认代码模式）
#
# 说明:
#   - 代码模式走 app/src 外挂挂载，改动立即随容器重启生效，不产生新镜像
#   - --full 复用 publish.sh main（SKIP_WEB=1），完成镜像打包/远端 load/up
#   - 前端变更请用 update-frontend.sh
# 依赖: keys/servers.yaml（或旧 ./servers.yaml）、keys/hosts.env、2-主服务/server_0/deploy.env、本地 Docker
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"
SCRIPTS_DIR="$(cd "$HERE/.." && pwd)"
KIT_DIR="$SCRIPTS_DIR/2-主服务"
# shellcheck disable=SC1091
source "$HERE/deploy-config.sh"
FILE="$(resolve_deploy_config "$HERE" || true)"
MODE=code
DRY=0
for a in "$@"; do
    case "$a" in
        --full) MODE=full ;;
        --dry-run) DRY=1 ;;
        -h|--help) sed -n '2,14p' "$0" | sed -e 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "未知参数: $a"; exit 1 ;;
    esac
done

if [ "$MODE" = "full" ]; then
    log() { echo -e "\033[32m==>\033[0m $*"; }
    [ "$DRY" = 1 ] && { log "[dry-run] SKIP_WEB=1 ./publish.sh main --init-config"; exit 0; }
    [ -f "$FILE" ] || { echo "缺少 $FILE"; exit 1; }
    SKIP_WEB=1 "$HERE/publish.sh" main --init-config
    exit 0
fi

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

log "===== 更新后端代码 → $TARGET:$REMOTE_DIR/app ====="
EXCLUDES=(--exclude '__pycache__/' --exclude '*.pyc')

if [ "$DRY" = 1 ]; then
    log "[dry-run] rsync src/ public/ alembic/ → $REMOTE_DIR/app/"
    log "[dry-run] 远端: cd $REMOTE_DIR && ./ctl.sh restart server"
    exit 0
fi

log "[1/2] 同步源码（不触碰 config*.yaml）"
rsync -az --delete -e "$RSYNC_RSH" "${EXCLUDES[@]}" "$BACKEND_DIR/src/" "$TARGET:$REMOTE_DIR/app/src/"
rsync -az --delete -e "$RSYNC_RSH" "${EXCLUDES[@]}" "$BACKEND_DIR/public/" "$TARGET:$REMOTE_DIR/app/public/"
rsync -az --delete -e "$RSYNC_RSH" "${EXCLUDES[@]}" "$BACKEND_DIR/alembic/" "$TARGET:$REMOTE_DIR/app/alembic/"

log "[2/2] 重启 server（外挂代码生效）"
remote "cd '$REMOTE_DIR' && ./ctl.sh restart server && ./ctl.sh status"
log "完成：后端代码已更新（依赖变化请用 --full 重新打镜像）"
