# 5-服务器管理

存放「部署到哪台机器」的清单，供 AI IDE / 人工远程发布使用。**真实清单和私钥都不入 Git。**

> 新机器接入看最后一节 [新机器从零接入（AI 部署手册）](#新机器从零接入ai-部署手册)：只有仓库 + `keys/` 也能完成发布与数据库升级。

## 目录

| 文件 | 是否入库 | 说明 |
| :--- | :--- | :--- |
| `servers.example.yaml` | 是 | 字段模板，复制成 `servers.yaml` 后填真实值 |
| `servers.yaml` | 否 | 真实域名/IP/SSH/部署目录/账号密码 |
| `keys/` | 否 | SSH 私钥（`chmod 600`），仅 `.gitkeep` 入库 |
| `check.sh` | 是 | 读取清单逐台测试 SSH 连通性 |
| `publish.sh` | 是 | 一键发布（deps0/deps1/main/task/all，离线镜像包） |
| `update-frontend.sh` | 是 | 只构建并发布前端到 47 |
| `update-backend.sh` | 是 | 只同步后端代码到 47（依赖变化加 `--full`） |
| `build-app.sh` | 是 | Flutter 打包 Android/iOS → 发布到 `/download/app/` 供自更新 |

## 初始化

```bash
cd deveops/运维脚本/5-服务器管理
cp servers.example.yaml servers.yaml
chmod 600 servers.yaml
cp ~/.ssh/id_ed25519 keys/main_server.pem && chmod 600 keys/main_server.pem
./check.sh
```

## 服务器角色

三个套件目录内已按 `server_0` / `server_1` 区分配置：

| 套件 | `server_0`（47 主服务机） | `server_1`（112 任务队列机） |
| :--- | :--- | :--- |
| `1-依赖环境` | `server_0/.env.example`：PostgreSQL + Redis | `server_1/.env.example`：RustFS + Milvus + nginx + certbot |
| `2-主服务` | `server_0/deploy.env`：前端 + API | 不部署 |
| `3-任务队列` | 不部署 | `server_1/deploy.env`：worker / beat / host_probe |

```bash
# 依赖环境按角色启动
cd deveops/运维脚本/1-依赖环境
./ctl.sh --role server_0 up     # 47：PG + Redis
./ctl.sh --role server_1 up     # 112：Milvus + RustFS

# 主服务与任务队列的配置已内置角色路径，无需再选
deveops/运维脚本/2-主服务/build.sh
deveops/运维脚本/3-任务队列/build.sh
```

`SERVER_ROLE=server_0 ./ctl.sh up` 与 `--role` 等价；`DEPLOY_ENV=其他路径 ./build.sh` 可临时指定配置文件。

## 字段

三台机器各一个顶层键，结构一致：

- `domain`：主服务已备案域名（启用 HTTPS 必填）
- `file_domain`：依赖环境文件服务（RustFS S3）HTTPS 域名，建议用主域名子域名
- `cert_email`：Let's Encrypt 通知邮箱（首次签发用）
- `ip`：公网 IP
- `ssh`：`host`（空则用 `ip`）、`port`、`user`、`key`（相对本目录或绝对路径）
- `deploy.dir`：该套件在目标机的部署目录（对应 `server_0`/`server_1` 子目录下 `deploy.env` 的 `DEPLOY_DIR`）
- 其余键为套件参数，与 `server_0`/`server_1` 子目录下 `deploy.env` 同名同义：
  - `main.deploy`：`nginx_http_port` / `nginx_https_port` / `enable_https` / `server_port`
  - `task.deploy`：`replicas` / `concurrency` / `queues` / `host_probe_port` / `host_probe_token`
  - `deps.services`：各依赖的宿主端口；`deps.credentials`：与 `1-依赖环境/server_0|server_1/.env` 一致

## 一键发布（publish.sh，离线镜像包）

本机构建镜像与部署目录，打成镜像包后 rsync 到目标机 `docker load` 并启动，不依赖镜像仓库。

```bash
cd deveops/运维脚本/5-服务器管理
cp servers.example.yaml servers.yaml && chmod 600 servers.yaml   # 填 IP/端口/用户/密钥/部署目录
./check.sh                                                      # 先确认两台机 SSH 与 docker 可用

./publish.sh main        # 发布主服务（前端 + 后端）到 main 机器
./publish.sh task        # 发布任务队列到 task 机器
./publish.sh all         # 依次发布
./publish.sh main --dry-run   # 只打印动作，不执行远端与打包（首次排查用）
```

| 参数 | 说明 |
| :--- | :--- |
| `--skip-build` | 跳过本地构建，复用 `LOCAL_STAGE`（默认 `/tmp/codebiu-publish/<role>`）已有产物 |
| `--skip-pack` | 不打包镜像，目标机已有同名镜像时只同步代码/前端并重启 |
| `--skip-sync` | 不同步部署目录，只传镜像并重启 |
| `--init-config` | 首次发布专用：推送本地 `app/config*.yaml`（先改成服务器实际依赖地址） |
| `--keep-images` | 目标机 `docker load` 后保留镜像包 |
| `--dry-run` | 只打印 ssh/rsync/docker save 动作 |

脚本行为要点：
- 同步部署目录时使用 `--delete`，但**保留**远端 `app/config.yaml`、`app/config.dev.yaml`、`nginx/certs/`、`nginx/logs/`、`nginx/download/`、`app/log/`、`app/temp_source/` 以及历史前端目录 `nginx/html/index_*`。
- 镜像从各套件 `.env` 的 `SERVER_IMAGE` / `TASK_IMAGE` 读取，主服务会附带本地已有的 `nginx:alpine`、`certbot/certbot` 基础镜像。
- 首次发布若远端缺 `app/config.dev.yaml`，脚本会提示；需加 `--init-config` 或手动放好指向依赖库（内网 IP/端口）的配置。

## 发布流程（AI IDE 按此执行）

```bash
# ① 依赖环境：首次把目录拷过去起容器（排除本地数据目录；.env 由 ctl.sh 首次生成或单独传）
rsync -az --exclude 'data/' -e "ssh -p <port> -i <key>" \
  deveops/运维脚本/1-依赖环境/ <user>@<deps.ip>:<deps.deploy.dir>/
#  在远端 server_1/.env 填 FILE_DOMAIN/CERT_EMAIL 后先签发文件服务证书，再启动
ssh -p <port> -i <key> <user>@<deps.ip> "cd <deps.deploy.dir> && ./ctl.sh --role server_1 cert"

# ② 主服务：本地构建（镜像+前端+部署目录），再同步 + 启动
#    源目录 = 2-主服务/server_0/deploy.env 的 DEPLOY_DIR（默认 /home/hrzn/D/a_apps/server_0/server）
deveops/运维脚本/2-主服务/build.sh
rsync -az --delete -e "ssh -p <port> -i <key>" \
  /home/hrzn/D/a_apps/codebiu-base/server/ <user>@<main.ip>:<main.deploy.dir>/
#  main.deploy.enable_https=true 时同样先签发证书
ssh -p <port> -i <key> <user>@<main.ip> "cd <main.deploy.dir> && ./ctl.sh cert"

# ③ 任务队列：内部服务，不要暴露公网（默认不配 nginx）
deveops/运维脚本/3-任务队列/build.sh
rsync -az --delete -e "ssh -p <port> -i <key>" \
  /home/hrzn/D/a_apps/server_1/task/ <user>@<task.ip>:<task.deploy.dir>/
ssh -p <port> -i <key> <user>@<task.ip> "<task.deploy.dir>/ctl.sh up"
```

只改业务代码、没改依赖时用各套件的 `update.sh` 代替 `build.sh`，再同步 `app/` 目录即可。

依赖起好后，主服务 `config.dev.yaml`（或「系统管理→通用配置」）里的 PostgreSQL / Redis / Milvus 指向 `deps.ip` 与端口，`file_system.endpoint_url` 用 `https://<deps.file_domain>`（不再直连 20006）。

> 远程机器需能拉取构建机上已构建好的镜像。镜像不在仓库里：先 `docker save` / `image_manager` 导出，到目标机 `docker load`。

## 新机器从零接入（AI 部署手册）

> 适用：在一台**新机器**上，只有本仓库 + `keys/` 目录（两把以 IP 命名的私钥），需要完成部署、更新、数据库升级。
> `servers.yaml` 与 `keys/*` 不入库，必须按下文重建。

### A. 前置检查

```bash
cd deveops/运维脚本/5-服务器管理
ls keys/                 # 应看到以两个 IP 命名的私钥(无扩展名)
chmod 600 keys/*         # 权限必须 600, 否则 ssh 拒绝使用
docker --version && command -v rsync ssh   # 本机构建与传输依赖
```

### B. 两台服务器的固定事实（背下来）

| | server_0（主服务机） | server_1（任务队列机） |
| :--- | :--- | :--- |
| 公网 IP | `47.94.107.62` | `112.126.84.138` |
| 私钥 | `keys/47.94.107.62` | `keys/112.126.84.138` |
| SSH | 端口 `10022`，用户 `root` | 端口 `10022`，用户 `root` |
| 域名 | `shiyeji.vip`（已备案，HTTPS） | `fs.shiyeji.vip`（文件服务 HTTPS） |
| 部署目录 | `/home/here/D/a_app/codebiu/server` | `/home/here/D/a_app/codebiu/task` |
| 依赖目录 | `/home/here/D/a_app/codebiu/deps`（PG + Redis） | `/home/here/D/a_app/codebiu/deps`（Milvus + RustFS + nginx + attu） |
| 应用容器 | `codebiu-server-server` / `codebiu-server-nginx` | `codebiu-task-*`（worker/beat/host-probe/all） |
| 依赖容器 | `codebiu-deps-0-postgres` / `-redis` | `codebiu-deps-1-milvus` / `-rustfs` / `-nginx` / `-attu` |

两台都是阿里云 **2 核 2G**，同地域 `cn-beijing`，但**不在同一 VPC**（实测 2026-11-30）：

| | 47（server_0） | 112（server_1） |
| :--- | :--- | :--- |
| VPC ID | `vpc-2zewj498mgye4lngf8mkl` | `vpc-2zeepn3r0mgf9cg811c29` |
| 内网 IP | `172.20.3.148` | `172.20.157.161` |
| 内网互访 | ✗ 不通（无对等连接） | ✗ 不通 |

因此**当前所有跨机流量都走公网**：47→112 的 Milvus 是 `http://112.126.84.138:20005`（明文 HTTP），112→47 的 PG/Redis 走 `47.94.107.62:20001/20002`；文件服务走 `https://fs.shiyeji.vip`。实测 PG/Redis/Milvus/RustFS 端口均**公网可达**，靠密码/访问密钥防护。

> 想改内网：在阿里云控制台为两个 VPC 建**对等连接（Peering，同地域免费）**并互放路由，安全组放行对端 VPC 网段 `172.16.0.0/12`，再把两处配置切到内网 IP（47→`172.20.157.161`、112→`172.20.3.148`）。切换前先 `ssh` 测 `/dev/tcp/<内网IP>/端口` 可达。
> 过渡期至少把安全组来源从 `0.0.0.0/0` 收紧为对端公网 IP（PG/Redis/Milvus/RustFS 不必对全网开放）。

### C. 重建 servers.yaml

```bash
cd deveops/运维脚本/5-服务器管理
cp servers.example.yaml servers.yaml && chmod 600 servers.yaml
```

把下面内容写入 `servers.yaml`（**credentials 三项密码不在仓库里，向用户索取**，必须与 `1-依赖环境/server_0|server_1/.env` 一致）：

```yaml
main:
  name: "47 主服务"
  ip: 47.94.107.62
  domain: shiyeji.vip
  cert_email: i@wx1s.com
  ssh: { port: 10022, user: root, key: keys/47.94.107.62 }
  deploy:
    dir: /home/here/D/a_app/codebiu/server
    deps_dir: /home/here/D/a_app/codebiu/deps
    nginx_http_port: 80
    nginx_https_port: 443
    enable_https: true
    server_port: 3001

task:
  name: "112 任务队列"
  ip: 112.126.84.138
  file_domain: fs.shiyeji.vip
  cert_email: i@wx1s.com
  ssh: { port: 10022, user: root, key: keys/112.126.84.138 }
  deploy:
    dir: /home/here/D/a_app/codebiu/task
    deps_dir: /home/here/D/a_app/codebiu/deps
    replicas: 1
    concurrency: 2
    queues: "task_queue,q_interactive"
    host_probe_port: 8700
    host_probe_token: "<向用户索取>"

deps:
  credentials:
    pg_password: "<向用户索取>"
    redis_password: "<向用户索取>"
    rustfs_access_key: "<向用户索取>"
    rustfs_secret_key: "<向用户索取>"
    milvus_password: "<向用户索取>"
```

> 注意：`publish.sh` 实际按 `main/task` 各自的 `deploy.dir` 与 `deploy.deps_dir` 定位目录（见脚本 `role_env`），`deps` 顶层只提供 `credentials`。`servers.example.yaml` 中的顶层 `deps.ip/ssh` 为旧写法，照上面模板写即可。

### D. 验证连通

```bash
./check.sh        # 逐台 ssh 测试 + docker 可用性; 两个 IP 都 OK 才继续
```

### E. 操作速查（我要做什么 → 命令）

| 目标 | 命令 | 说明 |
| :--- | :--- | :--- |
| **首次全量部署** | `./publish.sh all` | deps0 → deps1 → main → task 顺序发布；首次需 `--init-config` 或先放好 `app/config.dev.yaml` |
| 只发依赖环境 | `./publish.sh deps0` / `./publish.sh deps1` | 47 的 PG/Redis；112 的 Milvus/RustFS/nginx/attu |
| 只发主服务（含前端） | `./publish.sh main` | 构建前端+后端镜像 → 同步 → load → up |
| **只更新前端** | `./update-frontend.sh` | 本地 `npm run build` → rsync `nginx/html` → reload nginx，**不重启后端** |
| **只更新后端代码** | `./update-backend.sh` | rsync `app/src` `public` `alembic` → `./ctl.sh restart server`；依赖未变时最快 |
| 后端依赖变化 | `./update-backend.sh --full` | 重新打镜像（内部 `SKIP_WEB=1 publish.sh main --init-config`） |
| 只发任务队列 | `./publish.sh task` | 112 的 worker/beat/host_probe |
| 干跑检查 | 任意脚本加 `--dry-run` | 只打印动作，不碰远端 |
| 签发/续期证书 | 远端 `./ctl.sh cert` | 47 主域名、112 文件域名各一次 |

```bash
# 常用组合: 改了后端代码 + 表结构
./update-backend.sh                      # 同步代码并重启
ssh -p 10022 -i keys/47.94.107.62 root@47.94.107.62 \
  "cd /home/here/D/a_app/codebiu/server && \
   docker exec codebiu-server-server .venv/bin/python -m alembic upgrade head"
```

### F. 数据库检查与升级（每次改表必做）

数据库在 **47 的容器 `codebiu-deps-0-postgres`**，Alembic 在 **应用容器 `codebiu-server-server`** 内执行（代码与 `alembic.ini` 均已外挂）。

**① 检查（只读，随时可跑）**

```bash
ssh -p 10022 -i keys/47.94.107.62 root@47.94.107.62
cd /home/here/D/a_app/codebiu/server
docker exec codebiu-server-server .venv/bin/python -m alembic current   # 当前版本
docker exec codebiu-server-server .venv/bin/python -m alembic heads     # 代码里的最新版本
```

- 两者一致 → 无需迁移
- `heads` 领先 → 有新迁移脚本，按 ② 升级
- `heads` 出现多个 → 版本链分叉，先修迁移脚本（合并分支），**不要升级**

**② 升级（有结构变更时）**

```bash
# 迁移前先备份(至少全库一次)
docker exec codebiu-deps-0-postgres pg_dump -U here -d codebiu_base -Fc \
  > /tmp/before_$(date +%F_%H%M).dump

# 代码已同步(update-backend.sh / publish.sh main)后执行
docker exec codebiu-server-server .venv/bin/python -m alembic upgrade head
docker exec codebiu-server-server .venv/bin/python -m alembic current    # 应等于 heads

# 重启并验证
./ctl.sh restart server && ./ctl.sh logs server
curl -s http://127.0.0.1:3001/docs >/dev/null && echo OK
```

**③ 回滚**

| 情况 | 做法 |
| :--- | :--- |
| 新代码有问题、结构兼容 | 切回旧代码 → `./update-backend.sh`，库保持新版 |
| 迁移脚本有可靠 `downgrade` | `docker exec codebiu-server-server .venv/bin/python -m alembic downgrade -1` |
| 不可逆 / 需要恢复数据 | `./ctl.sh stop server` → `pg_restore --clean --if-exists < /tmp/before_*.dump` → `./ctl.sh up` |

详细流程与自审清单见 [运维手册/数据库运维.md](../../运维手册/数据库运维.md) 第 4、5 节。

### G. AI 操作红线

1. **绝不**把 `servers.yaml`、`keys/*` 的内容输出到对话/日志/提交；需要引用时只写路径
2. **绝不** `git add` 本目录的 `servers.yaml` / `keys/`（已被 `.gitignore` 双重排除，仍不要 `-f`）
3. 破坏性操作（`down`、`--delete` 同步、`pg_restore --clean`、`alembic downgrade`）执行前**先向用户确认**
4. 任何 `alembic upgrade` 前必须先 `pg_dump` 备份，并确认 `alembic heads` 唯一
5. 改表前先问清：是否已生成迁移脚本？是否已评审 `downgrade`？删列是否已导出数据？
6. 远端操作失败时先看日志（`./ctl.sh logs server` / `docker logs`），不要盲目重试或改库

## 移动端打包与分发（build-app.sh）

### 方案：nginx 静态目录为主，RustFS 可选

| 通道 | 地址 | 适用 |
| :--- | :--- | :--- |
| **nginx 静态目录（默认）** | `https://shiyeji.vip/download/app/` | 推荐：与前端同源、复用 HTTPS 证书、无桶策略/签名兼容问题，Web 下载页与 App 自更新都走这里 |
| RustFS（`--rustfs`） | `s3://<bucket>/app/` | 可选备份/多地分发；需 `aws` CLI、桶设公共读，且清单地址要改成 RustFS 域名 |

静态目录位置：`<deploy.dir>/nginx/download/app/`（compose 已挂载 `nginx/download:/usr/share/nginx/download`）。
nginx 的 `/download/` 路由已内置在 `2-主服务/nginx.conf` 与 `nginx.https.conf`（清单 `no-store`，安装包缓存 1h，apk/ipa/plist MIME 正确）。

### 一条命令发布

```bash
cd deveops/运维脚本/5-服务器管理
./build-app.sh --android-only --bump 0.1.1+2 --notes "修复登录" --notes "新增生活三件套"
```

脚本做的事：改 pubspec 版本（`--bump`）→ `flutter build apk --release` → 计算 SHA-256 → 生成 `latest.json` 与 iOS `manifest.plist` → rsync 到 47 的 `nginx/download/app/` → 校验清单（含 content-type 与 JSON 字段，防止 SPA 回落造成的假 200）。

| 参数 | 说明 |
| :--- | :--- |
| `--android-only` / `--ios-only` | 只打一端；iOS 必须在 macOS + Xcode 签名环境 |
| `--skip-build` | 复用 `build/` 下已有产物（只重新生成清单并发布） |
| `--bump 0.2.0+5` | 先写 pubspec 版本号（`x.y.z+构建号`）再打包 |
| `--notes "..."` | 更新说明，可多次 |
| `--force` | 清单标记强制更新（客户端不显示"稍后"） |
| `--rustfs` | 额外 `aws s3 sync` 到 RustFS（需 `RUSTFS_ENDPOINT`/`RUSTFS_BUCKET`/`AWS_*`） |
| `--dry-run` | 只打印动作 |

### 清单格式（latest.json）

```json
{
  "version": "0.1.0", "build": "1", "force": false,
  "published_at": "2026-11-30T14:48:47+08:00",
  "notes": ["稳定性与细节优化"],
  "android": {"url": "https://shiyeji.vip/download/app/codebiu-0.1.0+1.apk",
               "sha256": "bdf7ab…", "size": 59823429},
  "ios": {"manifest_url": "https://shiyeji.vip/download/app/manifest.plist",
           "url": null, "sha256": null}
}
```

### 客户端自更新（Flutter `lib/modules/update/`）

- **检查**：启动后静默拉 `/download/app/latest.json`（失败不打扰）；设置页「检查更新」可手动触发
- **版本比较**：`version` 严格更新，或同版本 `build` 更大
- **Android**：下载 APK → SHA-256 校验 → `OpenFilex` 调起系统安装器（需 `REQUEST_INSTALL_PACKAGES`，Android 8+ 用户需允许"安装未知应用"）
- **iOS**：`itms-services://?action=download-manifest&url=<manifest.plist>` 由系统弹出安装确认。**仅支持 Ad Hoc / 企业签名**（设备 UDID 需登记）；TestFlight/App Store 版本走商店更新
- **Web 下载页**：`/version` 页「移动端」区读取同一清单，提供 APK 下载与 iOS 安装入口

### 注意事项

1. 发布后若清单 404/返回 HTML：确认服务器 nginx 已包含 `/download/`（`2-主服务/nginx*.conf` → `conf.d/default.conf` → `./ctl.sh reload`）
2. Android 包为 universal APK（约 60MB）；如需按 ABI 拆分，需同步扩展清单与客户端按 ABI 选择
3. iOS 签名证书与 UDID 登记在 Apple Developer 后台完成，脚本不做签名配置
4. 版本号必须递增：客户端以 `version + build` 判定新旧，重复发布同号不会提示更新

## 安全

- `servers.yaml`、`keys/*`、`known_hosts` 已在本目录 `.gitignore` 和仓库根 `.gitignore` 双重排除。
- 建议为部署单独建 SSH 密钥，只授部署所需目录权限，用完可吊销。
- 该清单等价于服务器密码本，不要贴到聊天、工单或截图里。
