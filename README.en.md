<p align="center">
  <img src="doc/07-视觉素材/readme-banner.svg" alt="codebiu_base — Entry / Runtime / Capability / Supply / Data" width="100%" />
</p>

<h1 align="center">codebiu_base</h1>

<p align="center">
  An <strong>AI capability platform baseline</strong> built around<br/>
  <strong>Entry / Runtime / Capability / Supply / Data</strong> as five layers
</p>

<p align="center">
  Batteries-included auth, RBAC, files, knowledge base and task queue<br/>
  Frontend/backend decoupled · docs and DevOps in one repo · friendly to both humans and AI
</p>

<p align="center">
  <a href="README.md">简体中文</a> ｜ <a href="README.en.md"><strong>English</strong></a>
</p>

<p align="center">
  <img alt="Backend: FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-2f6b4f?logo=fastapi&logoColor=white" />
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-4c7a5e?logo=python&logoColor=white" />
  <img alt="Frontend: Vue 3" src="https://img.shields.io/badge/Frontend-Vue3%20%2B%20Vite-42b883?logo=vuedotjs&logoColor=white" />
  <img alt="Client: Flutter" src="https://img.shields.io/badge/Client-Flutter-02569B?logo=flutter&logoColor=white" />
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-4c7a5e" />
  <img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-6b8e7a" />
</p>

> **Copy this repository, then extend by "classify into a layer first, write business code second" — without polluting the shared base.**
> The reusable foundation stays: registration and login, RBAC, files, dictionaries, dynamic configuration, RAG and task queue. Every new requirement is classified first — entry channel (Controller / Agent / queue), capability (Service / Skill), supply (Model) or plain business — before deciding where it lands.

<a id="toc"></a>

## Table of contents

| Understand the project | Get started & collaborate |
| :--- | :--- |
| [Screenshots](#preview) | [Quick start](#quickstart) |
| [Highlights](#highlights) | [Documentation: design · develop · optimize · deploy](#docs) |
| [Architectural spine: Entry / Runtime / Capability / Supply / Data](#architecture) | [AI-native collaboration (works out of the box)](#ai) |
| [Core capabilities](#capabilities) | [Repository layout](#structure) |
| [Versioning and branches](#versioning) | [Community and contributing](#community) |

<a id="preview"></a>

## Screenshots

**Web app (Vue3)** — home (light / dark) and AI assistant Q&A

<p align="center">
  <img src="doc/07-视觉素材/screenshots/web-home.png" width="32%" alt="Web home (light)" />
  <img src="doc/07-视觉素材/screenshots/web-home-dark.png" width="32%" alt="Web home (dark)" />
  <img src="doc/07-视觉素材/screenshots/web-chat.png" width="32%" alt="Web AI assistant Q&A" />
</p>

**Cross-platform client (Flutter)** — same codebase on mobile and PC desktop, both with light / dark themes

<table align="center">
  <tr align="center">
    <th width="24%">Mobile</th>
    <th width="76%">PC desktop</th>
  </tr>
  <tr align="center" valign="middle">
    <td><img src="doc/07-视觉素材/screenshots/app-chat.png" width="170" alt="Mobile · light" /></td>
    <td><img src="doc/07-视觉素材/screenshots/app-chat-desktop.png" width="620" alt="PC desktop · light" /></td>
  </tr>
  <tr align="center" valign="middle">
    <td><img src="doc/07-视觉素材/screenshots/app-chat-dark.png" width="170" alt="Mobile · dark" /></td>
    <td><img src="doc/07-视觉素材/screenshots/app-chat-desktop-dark.png" width="620" alt="PC desktop · dark" /></td>
  </tr>
</table>

The client shares the backend AG-UI streaming protocol (retrieval status, reasoning, tool calls, citations and the task checklist render as events arrive), with interaction cards, online/local modes, agent switching and light/dark themes. Desktop uses a mainstream 1280×800 AI-client layout (left session sidebar + wide content), falling back to the phone layout on narrow windows.

<a id="highlights"></a>

## Highlights

| Highlight | In one line |
| :--- | :--- |
| **Four layers** | Controller / Agent / queue only expose; Service / Skill is the single implementation; Model supplies and DAO is sealed, with `ai / static / hybrid` forms governed equally |
| **Runs without models** | With zero model configuration, `static_func / static_skill / rule Agent` chains still work end to end |
| **Three channels, one runtime** | Controller API, Agent and task queue converge on `SkillRuntime.invoke()` — each capability has exactly one implementation |
| **Docs-first, AI-executable** | Requirement intake, layer classification, code reclamation, sync audit and delivery acceptance are packaged as AI-IDE skills |
| **Multi-end consistency** | Web, Flutter client and backend share module names, layering, permission codes and API contracts |
| **Production-ready base** | JWT dual tokens, Casbin domain RBAC, Alembic migrations, Docker orchestration, offline deployment and cross-version upgrades |

<a id="architecture"></a>

## Architectural spine: Entry / Runtime / Capability / Supply / Data

The platform is organized into five layers with dependencies pointing downwards only. Controller APIs, Agents and task queues are three **parallel exposure channels**; dynamic Agents' thinking process lives in the **runtime layer** (`fast / thinking / expert`, switchable); Service and Skill are the **only places that implement a single capability**, composable within the same layer; Model only supplies capabilities, and data access is sealed inside the capability layer.

```mermaid
flowchart TB
    E["Entry layer<br/>Controller API · Agent · task queue"] --> C["Capability layer<br/>Service · Skill"]
    C --> M["Supply layer<br/>ai_model · static_func"]
    C --> D["Data layer<br/>DAO · database · vector store · object storage"]
```

- **One-way dependency**: `Entry → Capability → Supply/Data`; Controller / Agent / queue never hold domain logic, and Agents never call Agents.
- **One implementation, many exposures**: the three channels reach the same Service/Skill implementation and the same observability (`skill_invocation`).
- **Composition is not orchestration**: Skills may explicitly compose (`composes`, acyclic, depth ≤ 3); multi-step, conditional, parallel and cross-step state belong to Agent orchestration.
- **Classify before coding**: model or deterministic function → Supply; a single reusable capability → Capability (Skill), plain domain logic → Capability (Service); multi-step orchestration → Entry (Agent); plain CRUD → Controller + Service.

> Authoritative contracts: [04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) ｜ execution protocol: [05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md) (both Chinese)

<a id="capabilities"></a>

## Core capabilities

| Layer / area | Capability |
| :--- | :--- |
| **Supply layer** | Dynamic model configuration isolated by user / department with `public` / `dept` / `user` scopes, online-only LLM chat / embeddings / rerank / OCR / ASR / TTS, `static_func` registry for deterministic functions (hashing, format detection, regex extraction, validators) |
| **Capability layer (Service / Skill)** | Domain Services (transactions / permission filtering / DAO sealing) plus Skill Manifest contract (input/output schema, idempotency keys, execution mode, capability declarations, `composes`), SkillRuntime, built-in / custom / community SKILL.md packs / MCP adapters, `doc_parse`, `doc_chunk_index`, `sys.container_*`, prompt and script sandboxes |
| **Entry layer (Controller / Agent / queue)** | Controller API and debug console, `ai_agent` bounded ReAct, `static_agent` fixed workflow, `hybrid`, built-in chat Agents (`builtin_fast` / `builtin_thinking`) with execution modes (fast / thinking / deep), five-beat protocol and acceptance gate, `kb_ingest_agent`, `ops_agent`, Celery task queue as the third channel |
| **Execution & observability** | Three exposure channels, two queues split by priority (`q_interactive` for interactive / `task_queue` default), `skill_invocation` (with composition chain), `agent_job_run`, `agent_plan_item` / `agent_plan_event` |
| **Shared base** | Registration / login (optional email verification), JWT dual tokens, Casbin domain RBAC, project-level data permissions, virtual file tree / instant upload / presigned URLs, dictionaries, dynamic configuration center, notification center, operation audit, health checks, Celery task queue |
| **Engineering** | uv / pnpm, Docker dev & deploy, PostgreSQL / Redis / Milvus production stack, three-layer configuration (baseline yaml / overlay / `CODEBIU_*` env vars), Alembic migrations, two web theme templates (toB / toC) |

> This table is an overview only. The authoritative description of the five-layer architecture, runtime contract, capability contract, execution protocol and boundaries lives in [04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) and [05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md); the requirement ledger is [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) (all Chinese).

<p align="right"><sub><a href="#toc">Back to contents</a></sub></p>

<a id="quickstart"></a>

## Quick start

| Component | Stack | Local entry |
| :--- | :--- | :--- |
| Backend | Python 3.13 · FastAPI · SQLAlchemy 2.0 (async) | http://127.0.0.1:6666/docs |
| Web | Vue3 · TypeScript · Vite · Element Plus | http://localhost:8888 |
| Client | Flutter (adaptive mobile / desktop) | App → Settings → Server connection |

```bash
# Backend (port 6666; requires PostgreSQL / Redis / Milvus)
cd code/backend/server_py
uv sync
# config.yaml is the committed baseline layer (placeholder values only); put real addresses / keys in the
# config.dev.yaml overlay (gitignored), selected by config.local_file in config.yaml; CODEBIU_* env vars override both
python src/app.py            # http://127.0.0.1:6666/docs

# Web frontend (port 8888, proxies /base_server to the backend)
cd code/frontend/vue3
pnpm i
pnpm run dev                 # http://localhost:8888

# Cross-platform client (adaptive mobile / desktop; desktop defaults to 1280x800)
cd code/frontend/flutter
flutter pub get
flutter run -d linux         # desktop; use -d <device-id> from `flutter devices` for a real phone
# Change the backend address in the app: Settings → Server connection (use <dev-machine-ip>:6666 on a phone)
```

Default administrator: `admin / admin123` (seeded from the `config.yaml` admin section on first start, then managed in System → General settings; to reset a forgotten password set `reset_password` to `true` and restart).

- LLM capabilities need real API keys for chat / embedding / rerank in the config overlay (`config.dev.yaml`) or in System → General settings; without models the `static_*` capability chain still runs.
- Local environment setup: [开发环境配置](doc/01-入门/3-开发环境.md); first deployment: [配置与数据库初始化](deveops/运维手册/配置与数据库初始化.md) (both Chinese).
- Full parameters, directory structure and troubleshooting per component: [backend](code/backend/server_py/README.md) · [Web frontend](code/frontend/vue3/README.md) · [client](code/frontend/flutter/README.md).

<a id="docs"></a>

## Documentation: design · develop · optimize · deploy

> Document layering and anti-duplication rules are governed by [doc/README.md](doc/README.md) (single source of truth; Chinese). This section is a task-oriented shortcut.

### Design

| Entry |  |
| :--- | :--- |
| [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) (ledger & approval gate) | [需求分析](doc/02-设计文档/01-需求分析.md) (roles / scenarios / boundaries) |
| [总体架构与功能设计](doc/02-设计文档/02-总体架构与功能设计.md) (modules & data flow) | [权限设计](doc/02-设计文档/03-权限设计.md) (role / domain / data scope) |
| [AI 能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) (five-layer architecture & contract) | [对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md) (runtime / five-beat / bounded ReAct) |
| [AI 智能体场景设计](doc/02-设计文档/06-AI智能体场景设计.md) (scenarios & acceptance gate) | [需求卡模板](doc/02-设计文档/99-需求卡模板.md) (requirement card) |

### Develop

| Entry |  |
| :--- | :--- |
| [开发流程](doc/03-规范/开发流程.md) (docs-first → delivery) | [代码规范](doc/03-规范/代码规范.md) (conventions) |
| [需求与功能管理](doc/03-规范/需求与功能管理.md) (states & exemptions) | [后端开发指南](code/backend/server_py/doc/dev/01-开发指南.md) (layering / config / permissions / AI) ([目录结构](code/backend/server_py/doc/dev/02-目录结构.md) · [数据库迁移](code/backend/server_py/doc/dev/04-数据库迁移.md)) |
| [前端开发指南](code/frontend/vue3/doc/dev/01-开发指南.md) (routing / HTTP / theme) ([权限与菜单](code/frontend/vue3/doc/dev/05-权限与菜单.md)) | [客户端开发指南](code/frontend/flutter/doc/dev/01-开发指南.md) (four-layer architecture & packaging) |
| [开发 Skill 入口](doc/05-开发skill/README.md) (AI-IDE-ready skills) | |

### Optimize

| Entry |  |
| :--- | :--- |
| [内存优化指南](code/backend/server_py/doc/dev/08-内存与性能.md) (memory & startup) | [视觉主题规范](code/frontend/vue3/doc/dev/02-视觉主题规范.md) (light/dark) |
| [样式写入规范](code/frontend/vue3/doc/dev/03-样式写入规范.md) (styling boundaries) | [响应式规范](code/frontend/vue3/doc/dev/04-响应式规范.md) (responsive layout) |
| [客户端代码规范](code/frontend/flutter/doc/dev/02-代码规范.md) (layering constraints) | [任务与调度运维](deveops/运维手册/任务与调度运维.md) (scheduling stability) |
| [数据库运维](deveops/运维手册/数据库运维.md) (capacity / backup / restore) | |

### Deploy

| Entry |  |
| :--- | :--- |
| [deveops](deveops/README.md) (overview & four suites) | [环境准备](deveops/部署指南/环境准备.md) (server setup) |
| [Docker 部署](deveops/部署指南/Docker部署.md) (orchestration) | [打包构建](deveops/部署指南/打包构建.md) (images & artifacts) |
| [配置与数据库初始化](deveops/运维手册/配置与数据库初始化.md) (config layers / DB / first start) | [版本升级与数据库迁移](deveops/运维手册/版本升级与数据库迁移.md) (A → B / rollback) |
| [发布流程](deveops/运维手册/发布流程.md) (release) | [客户端打包脚本](deveops/运维脚本/4-客户端/) (APK / desktop) |

<p align="right"><sub><a href="#toc">Back to contents</a></sub></p>

<a id="ai"></a>

## AI-native collaboration (works out of the box)

This repository treats "AI-readable and AI-executable" as a first-class requirement. Open the repository in any AI IDE and it is ready to work:

| AI IDE / tool | Entry read automatically |
| :--- | :--- |
| Universal agent protocol | [AGENTS.md](AGENTS.md) |
| Claude Code | [CLAUDE.md](CLAUDE.md) |
| GitHub Copilot | [.github/copilot-instructions.md](.github/copilot-instructions.md) |
| Cursor | [.cursor/rules/project.mdc](.cursor/rules/project.mdc) |
| Trae | [.trae/rules/project_rules.md](.trae/rules/project_rules.md) |
| Full rules for all AI | [README_AI.md](README_AI.md) (single source of truth) |

**Workflow**: requirement → docs-first (ledger + requirement card + design/contract) → human approval → layer classification then code → code/doc sync on delivery. Every entry file points to [README_AI.md](README_AI.md) and never redefines the rules.

| Mechanism | How it works |
| :--- | :--- |
| **Docs-first gate** | New requirements update `doc/` first; feature code is allowed only after the status is "approved". Bug fixes, docs, pure refactors and dependency upgrades are exempt but must leave a trace |
| **Layer classification** | Every feature goes through the [04 §2.8 decision tree](doc/02-设计文档/04-AI能力平台架构设计.md), and the result is written into the requirement card |
| **Code/doc sync** | Key code entry points carry `@doc-sync` markers, and [doc/doc-manifest.yaml](doc/doc-manifest.yaml) maintains doc-to-code mappings |
| **Dev skills** | [doc/05-开发skill/](doc/05-开发skill/README.md) provides plain Markdown prompt skills, draggable into any AI IDE or auto-discovered |

<p align="right"><sub><a href="#toc">Back to contents</a></sub></p>

<a id="structure"></a>

## Repository layout

```text
codebiu_base/
├── code/backend/server_py/   # Backend: Python 3.13 + FastAPI + SQLAlchemy 2.0 (async) + PostgreSQL
├── code/frontend/vue3/       # Web frontend: Vue3 + TypeScript + Vite + Element Plus + UnoCSS + Pinia
├── code/frontend/flutter/    # Cross-platform client: Flutter (Android/iOS/Linux/Windows/macOS, adaptive mobile/desktop UI)
├── doc/                      # Project docs: getting started / design / conventions / test reports / dev skills
│   ├── 02-设计文档/04-AI能力平台架构设计.md   # single source of truth for the five-layer architecture and contract
│   ├── 02-设计文档/05-对话智能体与执行协议设计.md
│   ├── 05-开发skill/         # plain Markdown prompt skills (drag into an AI IDE or let the AI discover them)
│   ├── 07-视觉素材/          # banner, UI screenshots and QR assets for the README
│   └── doc-manifest.yaml     # machine-readable doc inventory and code mappings
├── deveops/                  # DevOps: environment, Docker, build & release, init, upgrade, backup, app packaging
├── README.md                 # Project overview (Simplified Chinese)
├── README.en.md              # Project overview (English, this file; mirror of the Chinese version)
├── README_AI.md              # Single entry for AI collaboration (startup protocol + docs-first gate + rule map)
├── AGENTS.md / CLAUDE.md     # Universal / Claude Code AI entries (point to README_AI.md)
└── .github / .cursor / .trae # Copilot / Cursor / Trae rule entries
```

<p align="right"><sub><a href="#toc">Back to contents</a></sub></p>

<a id="versioning"></a>

## Versioning and branches

Version number rules, branching strategy and rollback flow are defined in [版本管理](doc/03-规范/版本管理.md) (Chinese). Branches: develop on `dev`, merge into `main` after PR review.

| Component | Current version | Change log |
| :--- | :--- | :--- |
| Backend | `0.1.1` (`pyproject.toml`) | [backend version info](code/backend/server_py/doc/tag_doc/version_info.md) |
| Web frontend | `1.3.0` (`package.json`) | [web version info](code/frontend/vue3/doc/tag_doc/version_info.md) |
| Client | `0.1.0+2` (`pubspec.yaml`) | [client version info](code/frontend/flutter/doc/tag_doc/version_info.md) |

<a id="community"></a>

## Community and contributing

<!-- WeChat group QR code: save the image as doc/07-视觉素材/screenshots/wechat-qr.png,
     then replace the placeholder below with <img src="doc/07-视觉素材/screenshots/wechat-qr.png" width="160" alt="WeChat group QR code" /> -->

| WeChat group | Feedback |
| :---: | :---: |
| QR code placeholder (to be added) | [Open an issue](https://github.com/ITILD/codebiu-base/issues) |

**Contributing**: register the feature in the [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) first and get it approved; update design and contracts via the [docs-first flow](doc/05-开发skill/02-三层归类与文档先行.md). Bug fixes, docs, pure refactors and dependency upgrades are exempt. Before submitting, pass each component's checks (e.g. backend `uv run pytest tests -x`, frontend `pnpm run build`, client `flutter analyze`).

---

<p align="center">
  <sub><a href="#toc">Back to contents</a></sub> ｜ <sub><a href="README.md">简体中文</a></sub>
</p>
