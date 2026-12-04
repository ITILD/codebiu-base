# 5-服务器管理

存放「部署到哪台机器」的清单，供 AI IDE / 人工远程发布使用。**真实清单、私钥和地址覆盖都不入 Git。**

- 换电脑 / 换 AI IDE：只要仓库 + `keys/` 目录，脚本即可原样工作。
- 换服务器地址：只改 `keys/hosts.env`，不用动清单和脚本。
- 新机器接入看 [新机器从零接入](#新机器从零接入ai-部署手册)，换地址看 [更换服务器地址](#更换服务器地址)。

## 目录

| 文件 | 是否入库 | 说明 |
| :--- | :--- | :--- |
| `keys/servers.yaml` | **否** | 真实域名/SSH/部署目录/凭据（主清单） |
| `keys/hosts.env` | **否** | 地址覆盖：`MAIN_HOST` / `TASK_HOST` 及可选 SSH 端口/用户/密钥，优先级最高 |
| `keys/<ip>` | **否** | SSH 私钥（`chmod 600`），仅 `.gitkeep` 入库 |
| `servers.example.yaml` | 是 | 清单模板，不含真实地址与密码 |
| `hosts.env.example` | 是 | 地址覆盖模板，复制成 `keys/hosts.env` 后填真实值 |
| `deploy-config.sh` | 是 | 公共函数：定位清单/地址覆盖、找 python、跨平台取文件权限 |
| `role_env.py` | 是 | 解析清单某角色（main/task），输出可 `eval` 的环境变量 |
| `check.sh` | 是 | 逐台测试 SSH 连通性与远端 docker |
| `publish.sh` | 是 | 一键发布（deps0/deps1/main/task/all，离线镜像包） |
| `update-frontend.sh` | 是 | 只构建并发布前端到主服务机 |
| `update-backend.sh` | 是 | 只同步后端代码到主服务机（依赖变化加 `--full`） |
| `build-app.sh` | 是 | Flutter 打包 Android/iOS → 发布到 `/download/app/` 供自更新 |

> 配置解析优先级：`DEPLOY_CONFIG` 环境变量 > `keys/servers.yaml` > `./servers.yaml`（旧路径，仅兼容）。
> 地址覆盖 `keys/hosts.env` 优先于清单里的 `ip` / `ssh`。

## 初始化

**方式 A：从旧电脑迁移（推荐，什么都不用重建）**

```bash
cd deveops/运维脚本/5-服务器管理
# 把旧电脑的 keys/ 整个目录拷过来（含 servers.yaml、hosts.env、私钥）
chmod 600 keys/servers.yaml keys/hosts.env keys/*[!.]* 2>/dev/null || true
./check.sh
```

**方式 B：在本机从模板新建**

```bash
cd deveops/运维脚本/5-服务器管理
mkdir -p keys
cp servers.example.yaml keys/servers.yaml && chmod 600 keys/servers.yaml   # 填真实域名/SSH/部署目录/凭据
cp hosts.env.example keys/hosts.env && chmod 600 keys/hosts.env             # 填两台机器地址
cp ~/.ssh/id_ed25519 keys/main_server.pem && chmod 600 keys/main_server.pem # 私钥按清单里的 key 路径放置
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

清单顶层只有 `main`、`task` 两个角色键 + `deps.credentials`（依赖容器分别跑在这两台机器上，不再有独立 `deps.ip/ssh`）：

- `domain`：主服务已备案域名（启用 HTTPS 必填）
- `file_domain`：依赖环境文件服务（RustFS S3）HTTPS 域名，建议用主域名子域名
- `cert_email`：Let's Encrypt 通知邮箱（首次签发用）
- `ip`：公网 IP（可被 `keys/hosts.env` 覆盖）
- `ssh`：`host`（空则用 `ip`）、`port`、`user`、`key`（相对 `5-服务器管理/` 或绝对路径）
- `deploy.dir`：该角色在目标机的部署目录（对应 `server_0`/`server_1` 子目录下 `deploy.env` 的 `DEPLOY_DIR`）
- 其余键为套件参数，与 `server_0`/`server_1` 子目录下 `deploy.env` 同名同义：
  - `main.deploy`：`nginx_http_port` / `nginx_https_port` / `enable_https` / `server_port` / `host_probe_token`
  - `task.deploy`：`replicas` / `concurrency` / `queues` / `host_probe_port` / `host_probe_token`
  - `deps.credentials`：与 `1-依赖环境/server_0|server_1/.env` 一致

地址覆盖 `keys/hosts.env` 支持的变量（写在里面的变量优先于清单）：

```dotenv
MAIN_HOST=47.94.107.62          # 主服务机地址（当前例值）
TASK_HOST=112.126.84.138        # 副服务/任务队列机地址（当前例值）
# 可选，不写则用清单里的 ssh 配置
MAIN_SSH_PORT=10022
MAIN_SSH_USER=root
MAIN_SSH_KEY=keys/47.94.107.62
TASK_SSH_PORT=10022
TASK_SSH_USER=root
TASK_SSH_KEY=keys/112.126.84.138
```

## 一键发布（publish.sh，离线镜像包）

本机构建镜像与部署目录，打成镜像包后 rsync 到目标机 `docker load` 并启动，不依赖镜像仓库。

```bash
cd deveops/运维脚本/5-服务器管理
# 清单在 keys/servers.yaml，地址在 keys/hosts.env（见「初始化 / 更换服务器地址」）
./check.sh                                                      # 先确认两台机 SSH 与 docker 可用

./publish.sh main        # 发布主服务（前端 + 后端）到主服务机
./publish.sh task        # 发布任务队列到副服务机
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

> 下面命令里的 `<main.*>` / `<task.*>` 均以 `keys/servers.yaml` 和 `keys/hosts.env` 解析结果为准，**不要写死 IP**。
> 想先看解析结果：`python3 role_env.py keys/servers.yaml main`（或 `task`）。

```bash
# ① 依赖环境：把目录拷过去起容器（排除本地数据目录；.env 由 ctl.sh 首次生成或单独传）
#    main 机器 = PostgreSQL + Redis；task 机器 = Milvus + RustFS + nginx/certbot
#    实际推荐直接用 ./publish.sh deps0 / deps1，下面仅示意目录位置
rsync -az --exclude 'data/' -e "ssh -p <ssh.port> -i <ssh.key>" \
  deveops/运维脚本/1-依赖环境/ <ssh.user>@<main.ip>:<main.deploy.deps_dir>/
rsync -az --exclude 'data/' -e "ssh -p <ssh.port> -i <ssh.key>" \
  deveops/运维脚本/1-依赖环境/ <ssh.user>@<task.ip>:<task.deploy.deps_dir>/
#  在远端 server_1/.env 填 FILE_DOMAIN/CERT_EMAIL 后先签发文件服务证书，再启动
ssh -p <ssh.port> -i <ssh.key> <ssh.user>@<task.ip> "cd <task.deploy.deps_dir> && ./ctl.sh --role server_1 cert"

# ② 主服务：本地构建（镜像+前端+部署目录），再同步 + 启动
#    本地产物目录 = 2-主服务/server_0/deploy.env 的 DEPLOY_DIR
deveops/运维脚本/2-主服务/build.sh
rsync -az --delete -e "ssh -p <ssh.port> -i <ssh.key>" \
  "<server_0/deploy.env 的 DEPLOY_DIR>/" <ssh.user>@<main.ip>:<main.deploy.dir>/
#  main.deploy.enable_https=true 时同样先签发证书
ssh -p <ssh.port> -i <ssh.key> <ssh.user>@<main.ip> "cd <main.deploy.dir> && ./ctl.sh cert"

# ③ 任务队列：内部服务，不要暴露公网（默认不配 nginx）
deveops/运维脚本/3-任务队列/build.sh
rsync -az --delete -e "ssh -p <ssh.port> -i <ssh.key>" \
  "<server_1/deploy.env 的 DEPLOY_DIR>/" <ssh.user>@<task.ip>:<task.deploy.dir>/
ssh -p <ssh.port> -i <ssh.key> <ssh.user>@<task.ip> "<task.deploy.dir>/ctl.sh up"
```

日常更新优先用本目录的 `publish.sh` / `update-frontend.sh` / `update-backend.sh`，它们会自动按清单和 `keys/hosts.env` 解析地址。

依赖起好后，主服务 `config.dev.yaml`（或「系统管理→通用配置」）里的 PostgreSQL / Redis / Milvus 指向**对应机器的地址**与端口，`file_system.endpoint_url` 用 `https://<file_domain>`（不再直连 20006）。

> 远程机器需能拉取构建机上已构建好的镜像。镜像不在仓库里：`publish.sh` 会先 `docker save` 再 rsync 到目标机 `docker load`。

## 更换服务器地址

主/副服务器地址全部动态解析，**只改 `keys/hosts.env`**，不要改脚本，也不要改 `keys/servers.yaml` 里的 `ip`：

```bash
cd deveops/运维脚本/5-服务器管理
vi keys/hosts.env          # 改 MAIN_HOST / TASK_HOST（必要时同时改 *_SSH_PORT/USER/KEY）
python3 role_env.py keys/servers.yaml main   # 确认解析结果（SSH_HOST/MAIN_IP/TASK_IP/PEER_IP）
./check.sh                                   # 确认新地址 SSH + docker 可用
./publish.sh main --dry-run                  # 再干跑确认目标机
```

切换后按需执行：

```bash
./publish.sh all        # 全量重新发布到新地址
# 或只更新：./update-frontend.sh / ./update-backend.sh / ./publish.sh task
```

> `MAIN_HOST` / `TASK_HOST` 同时用于跨机依赖地址（`PEER_IP`）：主服务的 `config.dev.yaml` 中 Milvus、任务队列的 `MAIN_IP`（PG/Redis）都以它为准。
> 新地址解析顺序：`keys/hosts.env` > 清单 `ssh.host` > 清单 `ip`。

## 新机器从零接入（AI 部署手册）

> 适用：在一台**新机器**上，只有本仓库 + `keys/` 目录，需要完成部署、更新、数据库升级。
> `keys/servers.yaml`、`keys/hosts.env`、`keys/*` 不入库；有旧电脑就整目录拷 `keys/`，没有则按 C 节重建。

### A. 前置检查

```bash
cd deveops/运维脚本/5-服务器管理
ls keys/                 # 应有 servers.yaml、hosts.env、私钥（无扩展名）
chmod 600 keys/servers.yaml keys/hosts.env 2>/dev/null || true
chmod 600 keys/*[!.]* 2>/dev/null || true    # 私钥权限必须 600，否则 ssh 拒绝使用

# 本机依赖
docker --version            # 构建镜像/前端
docker buildx version       # 前端用 BuildKit --output 导出，建议开启
command -v rsync ssh curl   # 传输与校验
python3 -c 'import yaml'    # 解析清单需要 PyYAML；缺失: python3 -m pip install pyyaml
```

### B. 两台服务器的当前事实（会随 `keys/hosts.env` 变化）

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

因此**当前所有跨机流量都走公网**（下面以当前 47 主 / 112 副为例，换地址后对应替换）：47→112 的 Milvus 是 `http://112.126.84.138:20005`（明文 HTTP），112→47 的 PG/Redis 走 `47.94.107.62:20001/20002`；文件服务走 `https://fs.shiyeji.vip`。实测 PG/Redis/Milvus/RustFS 端口均**公网可达**，靠密码/访问密钥防护。

> 想改内网：在阿里云控制台为两个 VPC 建**对等连接（Peering，同地域免费）**并互放路由，安全组放行对端 VPC 网段 `172.16.0.0/12`，再把两处配置切到内网 IP（47→`172.20.157.161`、112→`172.20.3.148`）。切换前先 `ssh` 测 `/dev/tcp/<内网IP>/端口` 可达。
> 过渡期至少把安全组来源从 `0.0.0.0/0` 收紧为对端公网 IP（PG/Redis/Milvus/RustFS 不必对全网开放）。

### C. 重建清单与地址（无旧 `keys/` 时）

```bash
cd deveops/运维脚本/5-服务器管理
mkdir -p keys
cp servers.example.yaml keys/servers.yaml && chmod 600 keys/servers.yaml
cp hosts.env.example keys/hosts.env && chmod 600 keys/hosts.env
```

`keys/servers.yaml` 按下面结构填写（**密码/密钥不在仓库里，向用户索取**，必须与 `1-依赖环境/server_0|server_1/.env` 一致；`ip` 可留占位，真实地址由 `keys/hosts.env` 覆盖）：

```yaml
main:
  name: "主服务"
  ip: 1.2.3.4                        # 当前例值，实际由 MAIN_HOST 覆盖
  domain: shiyeji.vip
  cert_email: i@wx1s.com
  ssh: { port: 10022, user: root, key: keys/main_server.pem }
  deploy:
    dir: /home/here/D/a_app/codebiu/server
    deps_dir: /home/here/D/a_app/codebiu/deps
    nginx_http_port: 80
    nginx_https_port: 443
    enable_https: true
    server_port: 3001

task:
  name: "任务队列"
  ip: 5.6.7.8                        # 当前例值，实际由 TASK_HOST 覆盖
  file_domain: fs.shiyeji.vip
  cert_email: i@wx1s.com
  ssh: { port: 10022, user: root, key: keys/task_server.pem }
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

`keys/hosts.env`（**换服务器只改这里**）：

```dotenv
MAIN_HOST=47.94.107.62          # 当前主服务器
TASK_HOST=112.126.84.138        # 当前副服务/任务队列机
MAIN_SSH_PORT=10022
MAIN_SSH_USER=root
MAIN_SSH_KEY=keys/main_server.pem
TASK_SSH_PORT=10022
TASK_SSH_USER=root
TASK_SSH_KEY=keys/task_server.pem
```

> `servers.yaml` 里 `ssh.key` 相对 `5-服务器管理/` 解析（`keys/xxx` 或 `xxx` 均可找到）；`deps` 顶层只提供 `credentials`，依赖容器分别跑在 main / task 两台机器上。

### D. 验证连通

```bash
./check.sh        # 逐台 ssh 测试 + docker 可用性; 两个地址都 OK 才继续
```

### E. 操作速查（我要做什么 → 命令）

| 目标 | 命令 | 说明 |
| :--- | :--- | :--- |
| **首次全量部署** | `./publish.sh all` | deps0 → deps1 → main → task 顺序发布；首次需 `--init-config` 或先放好 `app/config.dev.yaml` |
| 只发依赖环境 | `./publish.sh deps0` / `./publish.sh deps1` | 主服务机的 PG/Redis；副服务机的 Milvus/RustFS/nginx/attu |
| 只发主服务（含前端） | `./publish.sh main` | 构建前端+后端镜像 → 同步 → load → up |
| **只更新前端** | `./update-frontend.sh` | 容器内构建前端 → rsync `nginx/html` → 原子切换，**不重启后端** |
| **只更新后端代码** | `./update-backend.sh` | rsync `app/src` `public` `alembic` → `./ctl.sh restart server`；依赖未变时最快 |
| 后端依赖变化 | `./update-backend.sh --full` | 重新打镜像（内部 `SKIP_WEB=1 publish.sh main --init-config`） |
| 只发任务队列 | `./publish.sh task` | 副服务机的 worker/beat/host_probe |
| 干跑检查 | 任意脚本加 `--dry-run` | 只打印动作，不碰远端 |
| 签发/续期证书 | 远端 `./ctl.sh cert` | 主域名、文件域名各一次 |

```bash
# 常用组合: 改了后端代码 + 表结构
./update-backend.sh                      # 同步代码并重启
# 连接信息按 keys/hosts.env 动态解析，不写死 IP
eval "$(python3 role_env.py keys/servers.yaml main)"
SSH_OPTS=(-p "$SSH_PORT"); [ -n "$SSH_KEY" ] && SSH_OPTS+=(-i "$SSH_KEY")
ssh "${SSH_OPTS[@]}" "$SSH_USER@$SSH_HOST" \
  "cd '$REMOTE_DIR' && docker exec codebiu-server-server .venv/bin/python -m alembic upgrade head"
```

### F. 数据库检查与升级（每次改表必做）

数据库在**主服务机的容器 `codebiu-deps-0-postgres`**，Alembic 在**应用容器 `codebiu-server-server`** 内执行（代码与 `alembic.ini` 均已外挂）。

**① 检查（只读，随时可跑）**

```bash
eval "$(python3 role_env.py keys/servers.yaml main)"
SSH_OPTS=(-p "$SSH_PORT"); [ -n "$SSH_KEY" ] && SSH_OPTS+=(-i "$SSH_KEY")
ssh "${SSH_OPTS[@]}" "$SSH_USER@$SSH_HOST"
cd "$REMOTE_DIR"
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

1. **绝不**把 `keys/servers.yaml`、`keys/hosts.env`、`keys/*` 的内容输出到对话/日志/提交；需要引用时只写路径
2. **绝不** `git add` 本目录的 `keys/` 或旧 `servers.yaml`（已被 `.gitignore` 双重排除，仍不要 `-f`）
3. 破坏性操作（`down`、`--delete` 同步、`pg_restore --clean`、`alembic downgrade`）执行前**先向用户确认**
4. 任何 `alembic upgrade` 前必须先 `pg_dump` 备份，并确认 `alembic heads` 唯一
5. 改表前先问清：是否已生成迁移脚本？是否已评审 `downgrade`？删列是否已导出数据？
6. 远端操作失败时先看日志（`./ctl.sh logs server` / `docker logs`），不要盲目重试或改库

### H. 首次从零部署的前置清单

**本机（构建机）**

- Docker + Compose 插件；`docker buildx version` 可用（前端用 `--output` 导出）
- `rsync`、`ssh`、`curl`、`git`
- `python3` + PyYAML（`python3 -c 'import yaml'`），否则 `cp servers.example.yaml` 后脚本无法解析
- 能免密登录两台服务器（密钥在 `keys/`，权限 600）

**两台服务器**

- 已安装 Docker，`docker compose version` 可用；当前用户有权执行 docker（`./check.sh` 会验证）
- 清单里的 `deploy.dir`、`deps_dir` 父目录存在且可写（首次 `mkdir -p` 即可）
- 基础镜像：主服务机需要 `nginx:alpine`、`certbot/certbot`（本机有会被 `publish.sh` 一并 `docker save`；否则远端需能拉取或预置）
- 时钟同步（`timedatectl`），避免 TLS 与 token 校验异常

**网络与 DNS**

| 机器 | 需放行端口 | DNS |
| :--- | :--- | :--- |
| 主服务机 | SSH（如 `10022`）、`80`、`443`；PG `20001`、Redis `20002` **仅对副服务机 IP** | `domain` A 记录 → `MAIN_HOST` |
| 副服务机 | SSH（如 `10022`）、`80`、`443`；Milvus `20005` **仅对主服务机 IP**；RustFS `20006` 默认仅本机，经 nginx 文件域名访问 | `file_domain` A 记录 → `TASK_HOST` |

首次签证书要求域名已解析且公网 80 可达；安全组不要对 `0.0.0.0/0` 开放数据库/向量库端口。

**凭据一致性（最容易踩坑）**

- `keys/servers.yaml` 的 `deps.credentials` 必须与 `1-依赖环境/server_0/.env`、`server_1/.env` 一致
- `task.deploy.host_probe_token` 会写入任务队列 `.env` 的 `HOST_PROBE_TOKEN`，与主服务端探测配置需一致（`main.deploy.host_probe_token` 当前未使用）
- 首次发布顺序：`./publish.sh deps0` → `./publish.sh deps1`（先 `./ctl.sh --role server_1 cert`）→ `./publish.sh main --init-config` → `./publish.sh task`
- `--init-config` 会把本地 `app/config*.yaml` 推到远端，执行前先把其中的 PG/Redis/Milvus/文件服务地址改成 `keys/hosts.env` 对应的真实地址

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

脚本做的事：改 pubspec 版本（`--bump`）→ `flutter build apk --release` → 计算 SHA-256 → 生成 `latest.json` 与 iOS `manifest.plist` → rsync 到主服务机的 `nginx/download/app/`（地址按 `keys/hosts.env` 解析）→ 校验清单（含 content-type 与 JSON 字段，防止 SPA 回落造成的假 200）。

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

- `keys/`（含 `servers.yaml`、`hosts.env`、私钥）、旧根 `servers.yaml`、`known_hosts` 已在本目录 `.gitignore` 和仓库根 `.gitignore` 双重排除。
- `hosts.env.example`、`servers.example.yaml` 只是模板，不含真实地址与密码，可安全入库。
- 建议为部署单独建 SSH 密钥，只授部署所需目录权限，用完可吊销。
- 该目录（尤其 `keys/`）等价于服务器密码本，不要贴到聊天、工单或截图里。
