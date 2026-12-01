#!/usr/bin/env bash
# ==============================================================================
# 移动端打包与发布（Android APK / iOS IPA → 服务器静态目录 → 应用内自更新）
#
#   ./build-app.sh                        打包 Android(+macOS 上顺带 iOS) 并发布
#   ./build-app.sh --android-only         只打 Android
#   ./build-app.sh --ios-only             只打 iOS（必须在 macOS，需签名配置）
#   ./build-app.sh --skip-build           不重新打包，复用 build/ 下已有产物
#   ./build-app.sh --notes "修复登录" --notes "新增记账"
#   ./build-app.sh --bump 0.2.0+5         先改 pubspec 版本号再打包
#   ./build-app.sh --force                标记强制更新（客户端不提供"稍后"）
#   ./build-app.sh --dry-run              只打印动作
#   ./build-app.sh --rustfs               额外上传到 RustFS（需 aws CLI + 环境变量）
#
# 产物与访问地址（默认 nginx 静态目录方案，与前端同源、复用 HTTPS）：
#   服务器: <deploy.dir>/nginx/download/app/
#   清单:   https://<main.domain>/download/app/latest.json
#   安装包: https://<main.domain>/download/app/codebiu-<version>+<build>.apk
#   iOS:    https://<main.domain>/download/app/manifest.plist（itms-services 分发）
#
# 依赖: flutter(Flutter SDK)、servers.yaml（main 段）、rsync/ssh；iOS 构建需 macOS+Xcode
# 说明: iOS 自更新仅支持 Ad Hoc/企业签名（设备 UDID 需登记）；
#       TestFlight/App Store 版本请走商店更新，本脚本只负责分发安装包。
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")"
HERE="$(pwd)"
ROOT_DIR="$(cd "$HERE/../../.." && pwd)"
FLUTTER_DIR="$ROOT_DIR/code/frontend/flutter"
FILE="$HERE/servers.yaml"
STAGE="${LOCAL_STAGE:-/tmp/codebiu-app}"

log()  { echo -e "\033[32m==>\033[0m $*"; }
warn() { echo -e "\033[33m[警告]\033[0m $*" >&2; }
die()  { echo -e "\033[31m[错误]\033[0m $*" >&2; exit 1; }
usage() { sed -n '2,25p' "$0" | sed -e 's/^# \{0,1\}//'; }

ANDROID=1; IOS=1; BUILD=1; DRY=0; FORCE=0; RUSTFS=0; BUMP=""
NOTES=()
while [ $# -gt 0 ]; do
    case "$1" in
        --android-only) ANDROID=1; IOS=0 ;;
        --ios-only)     ANDROID=0; IOS=1 ;;
        --skip-build)   BUILD=0 ;;
        --dry-run)      DRY=1 ;;
        --force)        FORCE=1 ;;
        --rustfs)       RUSTFS=1 ;;
        --bump)         [ $# -ge 2 ] || die "--bump 需要参数，如 --bump 0.2.0+5"; BUMP="$2"; shift ;;
        --bump=*)       BUMP="${1#--bump=}" ;;
        --notes)        [ $# -ge 2 ] || die "--notes 需要参数，如 --notes \"修复登录\""; NOTES+=("$2"); shift ;;
        --notes=*)      NOTES+=("${1#--notes=}") ;;
        -h|--help)      usage; exit 0 ;;
        *) die "未知参数: $1（--help 查看用法）" ;;
    esac
    shift
done
[ -f "$FILE" ] || die "缺少 servers.yaml：先 cp servers.example.yaml servers.yaml 并填写"
[ -f "$FLUTTER_DIR/pubspec.yaml" ] || die "找不到 Flutter 工程: $FLUTTER_DIR"

# ---------- Flutter SDK ----------
FLUTTER="${FLUTTER_BIN:-}"
if [ -z "$FLUTTER" ]; then
    FLUTTER="$(command -v flutter || true)"
fi
if [ -z "$FLUTTER" ] && [ -x "$HOME/flutter/bin/flutter" ]; then
    FLUTTER="$HOME/flutter/bin/flutter"
fi
[ -n "$FLUTTER" ] || die "找不到 flutter：请安装 Flutter SDK 或 export FLUTTER_BIN=/path/to/flutter"

# ---------- 解析 servers.yaml 的 main 段 ----------
VENV_PY="$ROOT_DIR/code/backend/server_py/.venv/bin/python"
[ -x "$VENV_PY" ] && VENV_PY="$(realpath "$VENV_PY")"
PY=""
for p in "$VENV_PY" python3 python; do
    if command -v "$p" >/dev/null 2>&1 && "$p" -c "import yaml" >/dev/null 2>&1; then PY="$p"; break; fi
done
[ -n "$PY" ] || die "需要带 PyYAML 的 python：python3 -m pip install pyyaml"

eval "$("$PY" - "$FILE" <<'PYCODE'
import os, shlex, sys, yaml
base = os.path.dirname(os.path.abspath(sys.argv[1]))
data = yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}
s = data.get("main") or {}
ssh = s.get("ssh") or {}
dep = s.get("deploy") or {}
def emit(k, v): print(f"{k}={shlex.quote(str('' if v is None else v))}")
emit("SSH_HOST", ssh.get("host") or s.get("ip") or "")
emit("SSH_PORT", ssh.get("port") or 22)
emit("SSH_USER", ssh.get("user") or "root")
key = str(ssh.get("key") or "")
if key and not os.path.isabs(key):
    key = os.path.normpath(os.path.join(base, key))
emit("SSH_KEY", key)
emit("REMOTE_DIR", dep.get("dir") or "")
emit("DOMAIN", s.get("domain") or "")
emit("HTTP_PORT", dep.get("nginx_http_port") or 80)
PYCODE
)"
[ -n "$SSH_HOST" ] || die "servers.yaml 缺少 main.ssh/ip"
[ -n "$REMOTE_DIR" ] || die "servers.yaml 缺少 main.deploy.dir"

# 下载基地址: 优先域名 HTTPS，否则 IP:HTTP 端口
if [ -n "$DOMAIN" ]; then
    BASE_URL="${DOWNLOAD_BASE:-https://$DOMAIN}"
else
    BASE_URL="${DOWNLOAD_BASE:-http://$SSH_HOST:$HTTP_PORT}"
fi

# ---------- 版本号 ----------
cd "$FLUTTER_DIR"
if [ -n "$BUMP" ]; then
    log "更新 pubspec 版本号 → $BUMP"
    if [ "$DRY" != 1 ]; then
        sed -i.bak -E "s/^version: .*/version: $BUMP/" pubspec.yaml
        rm -f pubspec.yaml.bak
    fi
fi
VERSION_LINE="$(sed -n 's/^version: *//p' pubspec.yaml | head -1)"
VERSION="${VERSION_LINE%%+*}"
BUILD_NO="${VERSION_LINE##*+}"
[ "$VERSION_LINE" = "$BUILD_NO" ] && BUILD_NO="1"
[ -n "$VERSION" ] || die "无法从 pubspec.yaml 读取 version"
log "应用版本: $VERSION (build $BUILD_NO)"

APK_NAME="codebiu-${VERSION}+${BUILD_NO}.apk"
IPA_NAME="codebiu-${VERSION}+${BUILD_NO}.ipa"

# ---------- 打包 ----------
if [ "$BUILD" = 1 ]; then
    log "[1/5] flutter pub get"
    [ "$DRY" = 1 ] || "$FLUTTER" pub get >/dev/null
    if [ "$ANDROID" = 1 ]; then
        log "[2/5] 构建 Android APK（release）"
        [ "$DRY" = 1 ] || "$FLUTTER" build apk --release
    fi
    if [ "$IOS" = 1 ]; then
        if [ "$(uname)" = "Darwin" ]; then
            log "[2/5] 构建 iOS IPA（release，需 Xcode 签名）"
            [ "$DRY" = 1 ] || "$FLUTTER" build ipa --release
        else
            warn "非 macOS 无法构建 iOS，跳过（iOS 请在 macOS 上执行 --ios-only）"
        fi
    fi
else
    log "[1/5] 跳过构建，复用已有产物"
fi

APK_SRC="$FLUTTER_DIR/build/app/outputs/flutter-apk/app-release.apk"
IPA_SRC="$(ls -t "$FLUTTER_DIR"/build/ios/ipa/*.ipa 2>/dev/null | head -1 || true)"

if [ "$ANDROID" = 1 ]; then
    [ -f "$APK_SRC" ] || die "找不到 APK: $APK_SRC（先去掉 --skip-build 执行）"
fi
if [ "$IOS" = 1 ] && [ -z "$IPA_SRC" ]; then
    warn "未找到 IPA 产物，latest.json 将不含 iOS 安装信息"
fi

# ---------- 组装发布目录 ----------
STAGE_DIR="$STAGE/${VERSION}+${BUILD_NO}"
rm -rf "$STAGE_DIR"; mkdir -p "$STAGE_DIR"
[ "$ANDROID" = 1 ] && cp "$APK_SRC" "$STAGE_DIR/$APK_NAME"
[ "$IOS" = 1 ] && [ -n "$IPA_SRC" ] && cp "$IPA_SRC" "$STAGE_DIR/$IPA_NAME"

sha256_of() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
size_of() { stat -c %s "$1" 2>/dev/null || stat -f %z "$1"; }

APK_SHA=""; APK_SIZE=0
[ -f "$STAGE_DIR/$APK_NAME" ] && { APK_SHA="$(sha256_of "$STAGE_DIR/$APK_NAME")"; APK_SIZE="$(size_of "$STAGE_DIR/$APK_NAME")"; }
IPA_SHA=""
[ -f "$STAGE_DIR/$IPA_NAME" ] && IPA_SHA="$(sha256_of "$STAGE_DIR/$IPA_NAME")"

# iOS itms-services 清单（bundle id 从 Xcode 工程读取，可用 BUNDLE_ID 覆盖）
BUNDLE_ID="${BUNDLE_ID:-$(grep -m1 'PRODUCT_BUNDLE_IDENTIFIER' ios/Runner.xcodeproj/project.pbxproj 2>/dev/null | sed -E 's/.*= *//; s/;//' || true)}"
cat > "$STAGE_DIR/manifest.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>items</key>
  <array>
    <dict>
      <key>assets</key>
      <array>
        <dict>
          <key>kind</key>
          <string>software-package</string>
          <key>url</key>
          <string>${BASE_URL}/download/app/${IPA_NAME}</string>
        </dict>
      </array>
      <key>metadata</key>
      <dict>
        <key>bundle-identifier</key>
        <string>${BUNDLE_ID}</string>
        <key>bundle-version</key>
        <string>${BUILD_NO}</string>
        <key>kind</key>
        <string>software</string>
        <key>title</key>
        <string>CodeBiu</string>
      </dict>
    </dict>
  </array>
</dict>
</plist>
PLIST

# 更新说明（--notes 可多次；默认一条）
NOTES_JSON="$("$PY" - "${NOTES[@]:-稳定性与细节优化}" <<'PYCODE'
import json, sys
print(json.dumps(sys.argv[1:], ensure_ascii=False))
PYCODE
)"

"$PY" - "$STAGE_DIR/latest.json" "$VERSION" "$BUILD_NO" "$BASE_URL" "$APK_NAME" "$APK_SHA" "$APK_SIZE" "$IPA_NAME" "$IPA_SHA" "$FORCE" "$NOTES_JSON" <<'PYCODE'
import json, sys
dst, version, build, base, apk, apk_sha, apk_size, ipa, ipa_sha, force, notes = sys.argv[1:]
doc = {
    "version": version,
    "build": build,
    "published_at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
    "force": force == "1",
    "notes": json.loads(notes),
    "android": {"url": f"{base}/download/app/{apk}", "sha256": apk_sha, "size": int(apk_size)} if apk_sha else None,
    "ios": {
        "manifest_url": f"{base}/download/app/manifest.plist",
        "url": f"{base}/download/app/{ipa}" if ipa_sha else None,
        "sha256": ipa_sha or None,
    } if ipa_sha else None,
}
json.dump(doc, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PYCODE
log "[3/5] 发布目录: $STAGE_DIR"
ls -lh "$STAGE_DIR" | tail -n +2

# ---------- 发布到服务器静态目录 ----------
SSH_OPTS=(-o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -p "$SSH_PORT")
[ -n "$SSH_KEY" ] && SSH_OPTS+=(-i "$SSH_KEY")
RSYNC_RSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -p $SSH_PORT"
[ -n "$SSH_KEY" ] && RSYNC_RSH="$RSYNC_RSH -i $SSH_KEY"
TARGET="$SSH_USER@$SSH_HOST"
REMOTE_APP_DIR="$REMOTE_DIR/nginx/download/app"

log "[4/5] 同步到 $TARGET:$REMOTE_APP_DIR/"
if [ "$DRY" = 1 ]; then
    log "[dry-run] rsync -az --delete $STAGE_DIR/ → $REMOTE_APP_DIR/"
else
    ssh "${SSH_OPTS[@]}" "$TARGET" "mkdir -p '$REMOTE_APP_DIR'"
    rsync -az --delete -e "$RSYNC_RSH" "$STAGE_DIR/" "$TARGET:$REMOTE_APP_DIR/"
    log "  已发布: $BASE_URL/download/app/latest.json"
fi

# ---------- 可选: 同步到 RustFS ----------
if [ "$RUSTFS" = 1 ]; then
    command -v aws >/dev/null || die "--rustfs 需要 aws CLI：pip install awscli"
    : "${RUSTFS_ENDPOINT:?--rustfs 需要 RUSTFS_ENDPOINT, 如 https://fs.shiyeji.vip}"
    : "${RUSTFS_BUCKET:?--rustfs 需要 RUSTFS_BUCKET(需已设为公共读), 如 codebiu-releases}"
    : "${AWS_ACCESS_KEY_ID:?需要 AWS_ACCESS_KEY_ID}"
    : "${AWS_SECRET_ACCESS_KEY:?需要 AWS_SECRET_ACCESS_KEY}"
    log "[5/5] 上传到 RustFS: s3://$RUSTFS_BUCKET/app/"
    if [ "$DRY" = 1 ]; then
        log "[dry-run] aws s3 sync $STAGE_DIR/ s3://$RUSTFS_BUCKET/app/"
    else
        aws s3 sync "$STAGE_DIR/" "s3://$RUSTFS_BUCKET/app/" --endpoint-url "$RUSTFS_ENDPOINT"
    fi
else
    log "[5/5] 跳过 RustFS（默认走 nginx 静态目录；需要时加 --rustfs）"
fi

# ---------- 校验 ----------
if [ "$DRY" != 1 ]; then
    log "校验清单可访问性 ..."
    BODY="$(curl -fsSL --max-time 10 "$BASE_URL/download/app/latest.json" 2>/dev/null || true)"
    CTYPE="$(curl -fsSI --max-time 10 "$BASE_URL/download/app/latest.json" 2>/dev/null | tr -d '\r' | awk 'tolower($1)=="content-type:"{print $2}' | cut -d';' -f1)"
    if [ "$CTYPE" = "application/json" ] && printf '%s' "$BODY" | grep -q '"version"'; then
        log "OK: $BASE_URL/download/app/latest.json"
        log "Android: $BASE_URL/download/app/$APK_NAME"
        [ -n "$IPA_SHA" ] && log "iOS: $BASE_URL/download/app/manifest.plist"
    else
        # 注意: nginx 缺 /download/ 路径时, SPA 的 try_files 会回落 index.html 并返回 200,
        # 因此必须校验 content-type 与 JSON 字段, 不能只看 HTTP 状态码
        warn "清单不可用或返回了非 JSON(疑似 nginx 缺 /download/ 路径回落到了 index.html)"
        warn "请同步 2-主服务/nginx*.conf 到服务器 conf.d/default.conf 后 ./ctl.sh reload"
    fi
fi
log "完成 $VERSION+$BUILD_NO"
