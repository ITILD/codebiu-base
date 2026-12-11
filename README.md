<p align="center">
  <img src="doc/07-视觉素材/readme-banner.svg" alt="codebiu_base — 暴露 / 能力 / 供给 / 数据" width="100%" />
</p>

<h1 align="center">codebiu_base</h1>

<p align="center">
  以 <strong>暴露 / 运行时 / 能力 / 供给 / 数据</strong> 五层为架构主轴的<br/>
  <strong>AI 能力平台基线</strong>
</p>

<p align="center">
  开箱即用的注册登录 · 权限 · 文件 · 知识库 · 任务队列底座<br/>
  前后端分离 · 文档与运维一体化 · 对人和 AI 同时友好
</p>

<p align="center">
  <a href="README.md"><strong>简体中文</strong></a> ｜ <a href="README.en.md">English</a>
</p>

<p align="center">
  <img alt="Backend: FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-2f6b4f?logo=fastapi&logoColor=white" />
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-4c7a5e?logo=python&logoColor=white" />
  <img alt="Frontend: Vue 3" src="https://img.shields.io/badge/Frontend-Vue3%20%2B%20Vite-42b883?logo=vuedotjs&logoColor=white" />
  <img alt="Client: Flutter" src="https://img.shields.io/badge/Client-Flutter-02569B?logo=flutter&logoColor=white" />
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-4c7a5e" />
  <img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-6b8e7a" />
</p>

> **复制本仓库，按「先分层归类，再写业务代码」扩展，不污染公共底座。**
> 保留注册登录、权限、文件、字典、动态配置、RAG、任务队列等通用能力；新增需求先判断它属于哪一层——暴露通道（Controller / Agent / 队列）、能力（Service / Skill）、供给（Model）还是普通业务，再决定落地位置。

<a id="toc" name="toc"></a>

## 目录

| 了解项目 | 上手与协作 |
| :--- | :--- |
| [界面预览](#preview) | [快速开始](#quickstart) |
| [项目亮点](#highlights) | [文档导航：设计 · 开发 · 优化 · 部署](#docs) |
| [架构主轴：暴露 / 能力 / 供给 / 数据](#architecture) | [AI 原生协作（开箱即用）](#ai) |
| [核心能力](#capabilities) | [仓库结构](#structure) |
| [版本与分支](#versioning) | [社区与贡献](#community) |

<a id="preview" name="preview"></a>

## 界面预览

**Web 端（Vue3）** — 首页（亮 / 暗）与 AI 助手问答

<p align="center">
  <img src="doc/07-视觉素材/screenshots/web-home.png" width="32%" alt="Web 首页（亮色）" />
  <img src="doc/07-视觉素材/screenshots/web-home-dark.png" width="32%" alt="Web 首页（暗色）" />
  <img src="doc/07-视觉素材/screenshots/web-chat.png" width="32%" alt="Web AI 助手问答" />
</p>

**跨端客户端（Flutter）** — 手机与 PC 桌面同源，均支持明 / 暗主题

<table align="center">
  <tr align="center">
    <th width="24%">手机</th>
    <th width="76%">PC 桌面</th>
  </tr>
  <tr align="center" valign="middle">
    <td><img src="doc/07-视觉素材/screenshots/app-chat.png" width="170" alt="手机 · 亮色" /></td>
    <td><img src="doc/07-视觉素材/screenshots/app-chat-desktop.png" width="620" alt="PC 桌面 · 亮色" /></td>
  </tr>
  <tr align="center" valign="middle">
    <td><img src="doc/07-视觉素材/screenshots/app-chat-dark.png" width="170" alt="手机 · 暗色" /></td>
    <td><img src="doc/07-视觉素材/screenshots/app-chat-desktop-dark.png" width="620" alt="PC 桌面 · 暗色" /></td>
  </tr>
</table>

对话与后端共用 AG-UI 流式协议（检索状态、思考、工具调用、引用、任务清单逐事件渲染），支持交互卡片澄清、在线 / 本地双模式、智能体切换与明暗主题；桌面采用 1280×800 常规 AI 客户端布局（左侧会话侧栏 + 宽内容区），窄窗口自动回退手机布局。

<a id="highlights" name="highlights"></a>

## 项目亮点

| 亮点 | 一句话说明 |
| :--- | :--- |
| **五层架构** | Controller / Agent / 队列只做暴露，动态 Agent 的思维流程归运行时层（fast / thinking / expert 可切换），Service / Skill 唯一实现，Model 供给、DAO 收口，`ai / static / hybrid` 形态平权治理 |
| **零模型可运行** | 不配置任何大模型，`static_func / static_skill / rule Agent` 链路依然完整可用 |
| **三条通道，一个运行时** | Controller 接口、Agent、任务队列统一汇合到 `SkillRuntime.invoke()`，同一能力只有一份实现 |
| **文档先行，AI 可执行** | 需求登记、分层归类、代码回收、同步巡检、交付验收固化为可拖入 AI IDE 的 Skill |
| **多端同构** | Web、Flutter 与后端模块同名、分层同构，权限码与接口契约共用一套 |
| **生产可用底座** | JWT 双令牌、Casbin 域分离 RBAC、Alembic 迁移、Docker 编排、离线部署与跨版本升级齐备 |

<a id="architecture" name="architecture"></a>

## 架构主轴：暴露 / 能力 / 供给 / 数据

平台按四个层次组织，依赖只向下。Controller 接口、Agent、任务队列只是三种并列的**功能暴露途径**；Service 与 Skill 才是**唯一实现单一功能的地方**，同层可组合互调；Model 只做能力供给，数据访问收口在能力层。

```mermaid
flowchart TB
    E["暴露层 Entry<br/>Controller API · Agent · 任务队列"] --> C["能力层 Capability<br/>Service · Skill"]
    C --> M["供给层 Supply<br/>ai_model · static_func"]
    C --> D["数据层 Data<br/>DAO · 数据库 · 向量库 · 对象存储"]
```

- **依赖只下行**：`暴露 → 能力 → 供给/数据`；Controller / Agent / 队列不写领域逻辑，Agent 不调用 Agent。
- **实现唯一、暴露多样**：三条通道进入同一能力时，落到同一份 Service / Skill 实现与同一套观测（`skill_invocation`）。
- **组合 ≠ 编排**：Skill 之间可显式组合（`composes`，防环、限深 3），多步 / 条件 / 并行 / 跨步骤状态归 Agent 编排。
- **新功能先归类**：模型或固定规则函数 → 供给层；单次可复用能力 → 能力层 Skill，普通领域逻辑 → 能力层 Service；多步编排 → 暴露层 Agent；普通 CRUD → Controller + Service。

> 权威契约：[04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) ｜ 对话执行协议：[05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md)

<a id="capabilities" name="capabilities"></a>

## 核心能力

| 层 / 域 | 能力 |
| :--- | :--- |
| **供给层** | 模型动态配置（按用户/部门隔离 public/dept/user 三作用域）、LLM 对话/Embeddings/Rerank/OCR/ASR/TTS 纯在线接入、`static_func` 固定规则函数注册表（哈希、格式识别、正则抽取、校验器） |
| **能力层（Service / Skill）** | 领域 Service（事务 / 权限过滤 / DAO 收口）+ Skill Manifest 契约（input/output schema、幂等键、执行形态、能力声明、`composes` 组合）、SkillRuntime 统一调用、内置/自定义/社区 SKILL.md 包/MCP 适配、`doc_parse`、`doc_chunk_index`、`sys.container_*`、prompt 与 script 沙箱 |
| **暴露层（Controller / Agent / 队列）** | Controller 接口与调试台、`ai_agent` 有界 ReAct、`static_agent` 固定工作流、`hybrid`、内置对话 Agent（`builtin_fast` / `builtin_thinking`）与执行模式（fast / thinking / deep）、五拍协议与验收闸门、`kb_ingest_agent`、`ops_agent`、Celery 任务队列三通道 |
| **执行与观测** | 三条暴露通道、按优先级分流的双队列（`q_interactive` 交互队列 / `task_queue` 默认队列）、`skill_invocation`（含组合调用链）、`agent_job_run`、`agent_plan_item` / `agent_plan_event` |
| **通用底座** | 注册登录（邮箱验证码开关）、JWT 双令牌、Casbin 域分离 RBAC、项目级数据权限、文件虚拟树/秒传/预签名、字典、动态配置中心、通知中心、操作审计、健康检测、Celery 任务队列 |
| **工程** | uv / pnpm 包管理、Docker 开发部署、PostgreSQL / Redis / Milvus 生产栈、配置三层（基线 yaml / 覆盖层 / `CODEBIU_*` 环境变量）、Alembic 数据库迁移、两套前端主题模板（toB/toC） |

> 上表只做概览；五层架构、运行时契约、能力契约、执行协议与边界的权威描述见 [04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) 与 [05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md)，需求台账见 [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md)。

<p align="right"><sub><a href="#toc">返回目录</a></sub></p>

<a id="quickstart" name="quickstart"></a>

## 快速开始

| 端 | 技术栈 | 本地入口 |
| :--- | :--- | :--- |
| 后端 | Python 3.13 · FastAPI · SQLAlchemy 2.0（异步） | http://127.0.0.1:6666/docs |
| Web | Vue3 · TypeScript · Vite · Element Plus | http://localhost:8888 |
| 客户端 | Flutter（手机 / 桌面自适应） | App 内「设置 → 服务器连接」 |

```bash
# 后端（端口 6666；依赖 PostgreSQL / Redis / Milvus）
cd code/backend/server_py
uv sync
# config.yaml 是入 git 的基线层（只有占位值）；真实地址/密钥写在覆盖层 config.dev.yaml（gitignored），
# 由 config.yaml 的 config.local_file 指定；也可用 CODEBIU_* 环境变量覆盖
python src/app.py            # http://127.0.0.1:6666/docs

# 前端（端口 8888）
cd code/frontend/vue3
pnpm i
pnpm run dev                 # http://localhost:8888（代理 /base_server → 后端）

# 跨端客户端（手机 / PC 桌面自适应；桌面默认 1280×800）
cd code/frontend/flutter
flutter pub get
flutter run -d linux          # 桌面；真机用 flutter devices 查 id 后 -d <id>
# App 内「设置 → 服务器连接」改后端地址（真机填开发机 IP:6666）
```

默认管理员：`admin / admin123`（`config.yaml` admin 段首启种子入库，之后在 系统管理→通用配置页 修改；忘记密码把 `reset_password` 置 `true` 重启恢复）。

- 大模型能力需在覆盖层 `config.dev.yaml`（或 系统管理→通用配置页）填入真实 API Key；不配模型时 `static_*` 能力链路仍可运行。
- 本机环境安装见 [开发环境配置](doc/01-入门/3-开发环境.md)；首次部署见 [配置与数据库初始化](deveops/运维手册/配置与数据库初始化.md)。
- 各端完整参数、目录结构与排错见各端 README：[后端](code/backend/server_py/README.md) · [Web 前端](code/frontend/vue3/README.md) · [客户端](code/frontend/flutter/README.md)。

<a id="docs" name="docs"></a>

## 文档导航：设计 · 开发 · 优化 · 部署

> 文档分层归属与防冗余规则以 [doc/README.md](doc/README.md) 为唯一事实来源；本节只是按任务组织的快捷入口。


| 设计 |  |
| :--- | :--- |
| [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md)（台账与批准门禁） | [需求分析](doc/02-设计文档/01-需求分析.md)（角色 / 场景 / 边界） |
| [总体架构与功能设计](doc/02-设计文档/02-总体架构与功能设计.md)（模块与数据流） | [权限设计](doc/02-设计文档/03-权限设计.md)（角色 / 域 / 数据权限） |
| [AI 能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md)（五层架构与契约） | [对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md)（运行时 / 五拍 / 有界 ReAct） |
| [AI 智能体场景设计](doc/02-设计文档/06-AI智能体场景设计.md)（场景与验收闸门） | [需求卡模板](doc/02-设计文档/99-需求卡模板.md) |

| 开发 |  |
| :--- | :--- |
| [开发流程](doc/03-规范/开发流程.md)（文档先行 → 联调交付） | [代码规范](doc/03-规范/代码规范.md) |
| [需求与功能管理](doc/03-规范/需求与功能管理.md)（状态机与豁免） | [后端开发指南](code/backend/server_py/doc/dev/01-开发指南.md)（[目录结构](code/backend/server_py/doc/dev/02-目录结构.md) · [数据库迁移](code/backend/server_py/doc/dev/04-数据库迁移.md)） |
| [前端开发指南](code/frontend/vue3/doc/dev/01-开发指南.md)（[权限与菜单](code/frontend/vue3/doc/dev/05-权限与菜单.md)） | [客户端开发指南](code/frontend/flutter/doc/dev/01-开发指南.md)（四层分层与打包） |
| [开发 Skill 入口](doc/05-开发skill/README.md)（可拖入 AI IDE） | |

| 优化 |  |
| :--- | :--- |
| [内存优化指南](code/backend/server_py/doc/dev/08-内存与性能.md)（内存与启动性能） | [视觉主题规范](code/frontend/vue3/doc/dev/02-视觉主题规范.md)（明暗双模） |
| [样式写入规范](code/frontend/vue3/doc/dev/03-样式写入规范.md)（样式边界） | [响应式规范](code/frontend/vue3/doc/dev/04-响应式规范.md)（多端布局） |
| [客户端代码规范](code/frontend/flutter/doc/dev/02-代码规范.md)（分层约束） | [任务与调度运维](deveops/运维手册/任务与调度运维.md)（稳定性） |
| [数据库运维](deveops/运维手册/数据库运维.md)（容量 / 备份 / 恢复） | |

| 部署 |  |
| :--- | :--- |
| [deveops](deveops/README.md)（部署总览与四套件） | [环境准备](deveops/部署指南/环境准备.md)（服务器） |
| [Docker 部署](deveops/部署指南/Docker部署.md) | [打包构建](deveops/部署指南/打包构建.md)（镜像与产物） |
| [配置与数据库初始化](deveops/运维手册/配置与数据库初始化.md)（配置分层 / 建库 / 首启） | [版本升级与数据库迁移](deveops/运维手册/版本升级与数据库迁移.md)（A → B / 回滚） |
| [发布流程](deveops/运维手册/发布流程.md) | [客户端打包脚本](deveops/运维脚本/4-客户端/)（APK / 桌面端） |

<p align="right"><sub><a href="#toc">返回目录</a></sub></p>

<a id="ai" name="ai"></a>

## AI 原生协作（开箱即用）

本仓库把「AI 可读、可执行」作为一等需求。拉下代码从任一 AI IDE 打开即可工作：

| AI IDE / 工具 | 自动读取的入口 |
| :--- | :--- |
| 通用 Agent 协议 | [AGENTS.md](AGENTS.md) |
| Claude Code | [CLAUDE.md](CLAUDE.md) |
| GitHub Copilot | [.github/copilot-instructions.md](.github/copilot-instructions.md) |
| Cursor | [.cursor/rules/project.mdc](.cursor/rules/project.mdc) |
| Trae | [.trae/rules/project_rules.md](.trae/rules/project_rules.md) |
| 所有 AI 的完整规则 | [README_AI.md](README_AI.md)（唯一事实来源） |

**工作方式**：需求 → 文档先行（登记册 + 需求卡 + 设计/契约）→ 人批准 → 分层归类后开发 → 代码-文档同步交付。所有入口文件都指向 [README_AI.md](README_AI.md)，不重复定义规则。

| 机制 | 落地方式 |
| :--- | :--- |
| **文档先行门禁** | 新需求先改 `doc/`，状态置「已批准」后才允许写功能代码；缺陷/文档/纯重构/依赖升级走豁免但需留痕 |
| **分层归类** | 任何功能先过 [04 §2.8 判定树](doc/02-设计文档/04-AI能力平台架构设计.md)，结果写进需求卡 |
| **代码-文档同步** | 关键代码入口带 `@doc-sync` 标记，[doc/doc-manifest.yaml](doc/doc-manifest.yaml) 维护文档与代码映射 |
| **开发 Skill** | [doc/05-开发skill/](doc/05-开发skill/README.md) 提供纯 Markdown prompt skill，可拖入 AI IDE 或由 AI 自动发现 |

<p align="right"><sub><a href="#toc">返回目录</a></sub></p>

<a id="structure" name="structure"></a>

## 仓库结构

```text
codebiu_base/
├── code/backend/server_py/   # 后端基线：Python 3.13 + FastAPI + SQLAlchemy 2.0(异步) + PostgreSQL
├── code/frontend/vue3/       # Web 前端：Vue3 + TypeScript + Vite + Element Plus + UnoCSS + Pinia
├── code/frontend/flutter/    # 跨端客户端：Flutter（Android/iOS/Linux/Windows/macOS，手机 / 桌面自适应）
├── doc/                      # 项目级文档：入门 / 设计 / 规范 / 测试报告 / 开发 Skill
│   ├── 02-设计文档/04-AI能力平台架构设计.md   # 五层架构与能力契约唯一权威
│   ├── 02-设计文档/05-对话智能体与执行协议设计.md
│   ├── 05-开发skill/         # 纯 Markdown prompt skill（可拖入 AI IDE / AI 自动发现）
│   ├── 07-视觉素材/          # README 横幅、界面截图与二维码等视觉素材
│   └── doc-manifest.yaml     # 机器可读文档清单与代码映射
├── deveops/                  # 部署运维：环境、Docker、构建发布、初始化、升级、备份、客户端打包
├── README.md                 # 项目总览（简体中文）
├── README.en.md              # 项目总览（English，镜像同步）
├── README_AI.md              # AI 协作唯一入口（启动协议 + 文档先行门禁 + 分层规则地图）
├── AGENTS.md / CLAUDE.md     # 通用 / Claude Code AI 入口（指向 README_AI.md）
└── .github / .cursor / .trae # Copilot / Cursor / Trae 规则入口
```

<p align="right"><sub><a href="#toc">返回目录</a></sub></p>

<a id="versioning" name="versioning"></a>

## 版本与分支

版本号规则、分支策略与回滚流程统一见 [版本管理规范](doc/03-规范/版本管理.md)；分支约定：`dev` 开发，PR 审查后合入 `main`。

| 端 | 当前版本 | 变更记录 |
| :--- | :--- | :--- |
| 后端 | `0.1.1`（`pyproject.toml`） | [后端版本记录](code/backend/server_py/doc/tag_doc/version_info.md) |
| Web 前端 | `1.3.0`（`package.json`） | [前端版本记录](code/frontend/vue3/doc/tag_doc/version_info.md) |
| 客户端 | `0.1.0+2`（`pubspec.yaml`） | [客户端版本记录](code/frontend/flutter/doc/tag_doc/version_info.md) |

<a id="community" name="community"></a>

## 社区与贡献

<!-- 微信群二维码：把二维码图片保存为 doc/07-视觉素材/screenshots/wechat-qr.png，
     再将下方「二维码位置（待补充）」替换为 <img src="doc/07-视觉素材/screenshots/wechat-qr.png" width="160" alt="微信交流群二维码" /> -->

| 微信交流群 | 问题反馈 |
| :---: | :---: |
| 二维码位置（待补充） | [提交 Issue](https://github.com/ITILD/codebiu-base/issues) |

**贡献方式**：功能需求先在 [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) 登记并获批，按 [文档先行流程](doc/05-开发skill/02-三层归类与文档先行.md) 更新设计与契约；缺陷/文档/纯重构/依赖升级走豁免。提交前请通过各端验证命令（如后端 `uv run pytest tests -x`、前端 `pnpm run build`、客户端 `flutter analyze`）。

---

<p align="center">
  <sub><a href="#toc">返回目录</a></sub> ｜ <sub><a href="README.en.md">English</a></sub>
</p>
