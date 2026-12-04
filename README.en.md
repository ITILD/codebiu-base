<p align="center">
  <img src="doc/images/readme-banner.svg" alt="codebiu_base — Model / Skill / Agent" width="100%" />
</p>

<h1 align="center">codebiu_base</h1>

<p align="center">
  An <strong>AI capability platform baseline</strong> built around<br/>
  <strong>Model / Skill / Agent</strong> as three first-class citizens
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

> **Copy this repository, then extend by "classify into the three layers first, write business code second" — without polluting the shared base.**
> The reusable foundation stays: registration and login, RBAC, files, dictionaries, dynamic configuration, RAG and task queue. Every new requirement is classified as Model, Skill, Agent or plain business before deciding where it lands.

<a id="toc"></a>

## Table of contents

- [Screenshots](#preview)
- [Highlights](#highlights)
- [Architectural spine: Model / Skill / Agent](#architecture)
- [Core capabilities](#capabilities)
- [Quick start](#quickstart)
- [Documentation: design · develop · optimize · deploy](#docs)
- [AI-native collaboration (works out of the box)](#ai)
- [Repository layout](#structure)
- [Versioning and branches](#versioning)
- [Community and contributing](#community)

<a id="preview"></a>

## Screenshots

**Web app (Vue3, light / dark themes)**

<p align="center">
  <img src="doc/images/screenshots/web-home.png" width="49%" alt="Web home: nature-notebook style with app entry cards" />
  <img src="doc/images/screenshots/web-admin.png" width="49%" alt="Web admin workbench: system overview and shortcuts" />
</p>
<p align="center">
  <img src="doc/images/screenshots/web-home-dark.png" width="49%" alt="Web home in dark theme" />
  <img src="doc/images/screenshots/web-login.png" width="49%" alt="Web login dialog" />
</p>

**Cross-platform client (Flutter, phone-sized UI on mobile and PC desktop)**

<p align="center">
  <img src="doc/images/screenshots/app-login.png" width="23%" alt="Client login page" />
  <img src="doc/images/screenshots/app-chat.png" width="23%" alt="AI assistant home with new-chat feature entry (light)" />
  <img src="doc/images/screenshots/app-chat-dark.png" width="23%" alt="AI assistant home (dark)" />
</p>

<a id="highlights"></a>

## Highlights

- **Three first-class citizens**: Model supply, Skill capability and Agent orchestration increase in abstraction, each with `ai / static / hybrid` forms governed equally.
- **Runs without models**: with zero model configuration, `static_func / static_skill / rule Agent` chains still work end to end.
- **Three entry points, one runtime**: Web Controller, Agent Tool Adapter and Celery Task Executor all converge on `SkillRuntime.invoke()` — each capability has exactly one implementation.
- **Docs-first and AI-executable**: requirement intake, three-layer classification, code reclamation, sync audit and delivery acceptance are packaged as AI-IDE skills.
- **Multi-end consistency**: Web, Flutter client and backend share module names, layering, permission codes and API contracts.
- **Production-ready base**: JWT dual tokens, Casbin domain RBAC, Alembic migrations, Docker orchestration, offline deployment and cross-version upgrades.

<a id="architecture"></a>

## Architectural spine: Model / Skill / Agent

The platform recognizes exactly three first-class citizens, with increasing abstraction and capability; each layer has **ai / static / hybrid** forms, and rule-based and AI capabilities are fully equal in contract, queueing and governance.

```text
Agent orchestration   ai_agent (ReAct) │ static_agent (fixed workflow) │ hybrid
      │               e.g. kb_ingest_agent, builtin_thinking, ops_agent
Skill capability      ai_skill │ static_skill │ hybrid
      │               e.g. doc_parse, doc_chunk_index, sys.container_*
Model supply          ai_model (chat/embeddings/rerank/ocr/asr/tts) │ static_func (deterministic functions)
      │               e.g. Qwen chat model, MinerU parser (wrapped by a Skill), hash/regex/validators
Service domain        domain logic / transactions / permission filtering / DAO (unchanged)
```

- **One-way dependency**: `Agent → Skill → Model (optional) → Service`; Model calls nothing, Skills never orchestrate each other, and Agents never call Agents.
- **Classify before coding**: model or deterministic function → Model; a single reusable execution unit → Skill; multi-step orchestration or conversational context → Agent; plain CRUD / display → Controller + Service.

Authoritative contracts live in [04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md), and the conversational execution protocol in [05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md) (both Chinese).

<a id="capabilities"></a>

## Core capabilities

| Layer / area | Capability |
| :--- | :--- |
| **Model supply** | Dynamic model configuration isolated by user / department with `public` / `dept` / `user` scopes, online-only LLM chat / embeddings / rerank / OCR / ASR / TTS, `static_func` registry for deterministic functions (hashing, format detection, regex extraction, validators) |
| **Skill capability** | Skill Manifest contract (input/output schema, idempotency keys, execution mode, capability declarations), SkillRuntime, built-in / custom / community SKILL.md packs / MCP adapters, `doc_parse`, `doc_chunk_index`, `sys.container_*`, prompt and script sandboxes |
| **Agent orchestration** | `ai_agent` bounded ReAct, `static_agent` fixed workflow, `hybrid`, built-in chat Agents (`builtin_fast` / `builtin_thinking`) with execution modes (fast / thinking / deep), five-beat protocol and acceptance gate, `kb_ingest_agent`, `ops_agent` |
| **Execution & observability** | Three entry points, two queues split by priority (`q_interactive` for interactive / `task_queue` default), `skill_invocation`, `agent_job_run`, `agent_plan_item` / `agent_plan_event` |
| **Shared base** | Registration / login (optional email verification), JWT dual tokens, Casbin domain RBAC, project-level data permissions, virtual file tree / instant upload / presigned URLs, dictionaries, dynamic configuration center, notification center, operation audit, health checks, Celery task queue |
| **Engineering** | uv / pnpm, Docker dev & deploy, PostgreSQL / Redis / Milvus production stack, three-layer configuration (baseline yaml / overlay / `CODEBIU_*` env vars), Alembic migrations, two web theme templates (toB / toC) |

> This table is an overview only. The authoritative description of the three-layer contract, execution protocol and capability boundaries lives in [04-AI能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) and [05-对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md); the requirement ledger is [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) (all Chinese).

<a id="quickstart"></a>

## Quick start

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

# Cross-platform client (same phone-sized UI on mobile and desktop; desktop window is a phone shell)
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

### Design (think first, then code)

| Topic | Entry |
| :--- | :--- |
| Requirement ledger and approval gate | [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) |
| Roles, scenarios and feature boundaries | [需求分析](doc/02-设计文档/01-需求分析.md) |
| Module split and data flow | [总体架构与功能设计](doc/02-设计文档/02-总体架构与功能设计.md) |
| Permission model (role / domain / data scope) | [权限设计](doc/02-设计文档/03-权限设计.md) |
| AI three-layer contract (Model / Skill / Agent) | [AI 能力平台架构设计](doc/02-设计文档/04-AI能力平台架构设计.md) |
| Dialogue execution protocol (five-beat / bounded ReAct) | [对话智能体与执行协议设计](doc/02-设计文档/05-对话智能体与执行协议设计.md) |
| Agent scenarios and acceptance gate | [AI 智能体场景设计](doc/02-设计文档/06-AI智能体场景设计.md) |
| Requirement card format | [需求卡模板](doc/02-设计文档/99-需求卡模板.md) |

### Develop (implement per component)

| Scope | Entry |
| :--- | :--- |
| Feature workflow (docs-first → integration → delivery) | [开发流程](doc/03-规范/开发流程.md) |
| General code conventions | [代码规范](doc/03-规范/代码规范.md) |
| Requirement states and exemptions | [需求与功能管理](doc/03-规范/需求与功能管理.md) |
| Backend layering, dirs, config, migrations, permissions, AI | [后端开发指南](code/backend/server_py/doc/dev/01-开发指南.md) · [目录结构](code/backend/server_py/doc/dev/02-目录结构.md) · [数据库迁移](code/backend/server_py/doc/dev/04-数据库迁移.md) |
| Web auto-routing, HTTP, theme, menu permissions | [前端开发指南](code/frontend/vue3/doc/dev/01-开发指南.md) · [权限与菜单](code/frontend/vue3/doc/dev/05-权限与菜单.md) |
| Flutter four-layer architecture and packaging | [客户端开发指南](code/frontend/flutter/doc/dev/01-开发指南.md) |
| AI-IDE-ready development skills | [开发 Skill 入口](doc/05-开发skill/README.md) |

### Optimize (performance, UX and maintainability)

| Topic | Entry |
| :--- | :--- |
| Backend memory and startup performance | [内存优化指南](code/backend/server_py/doc/dev/08-内存与性能.md) |
| Visual theme and light/dark modes | [视觉主题规范](code/frontend/vue3/doc/dev/02-视觉主题规范.md) |
| Styling boundaries | [样式写入规范](code/frontend/vue3/doc/dev/03-样式写入规范.md) |
| Responsive layout across screens | [响应式规范](code/frontend/vue3/doc/dev/04-响应式规范.md) |
| Client conventions and layering constraints | [客户端代码规范](code/frontend/flutter/doc/dev/02-代码规范.md) |
| Task and scheduling stability | [任务与调度运维](deveops/运维手册/任务与调度运维.md) |
| Database capacity, backup and restore | [数据库运维](deveops/运维手册/数据库运维.md) |

### Deploy (local → production)

| Stage | Entry |
| :--- | :--- |
| Deployment overview and four suites | [deveops](deveops/README.md) |
| Server environment preparation | [环境准备](deveops/部署指南/环境准备.md) |
| Docker orchestration | [Docker 部署](deveops/部署指南/Docker部署.md) |
| Images and artifact build | [打包构建](deveops/部署指南/打包构建.md) |
| Layered config, DB creation, first-start init | [配置与数据库初始化](deveops/运维手册/配置与数据库初始化.md) |
| Upgrade A → B, data compatibility and rollback | [版本升级与数据库迁移](deveops/运维手册/版本升级与数据库迁移.md) |
| Daily release flow | [发布流程](deveops/运维手册/发布流程.md) |
| Client APK / desktop packaging | [客户端打包脚本](deveops/运维脚本/4-客户端/) |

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

**Workflow**: requirement → docs-first (ledger + requirement card + design/contract) → human approval → three-layer classification then code → code/doc sync on delivery. Every entry file points to [README_AI.md](README_AI.md) and never redefines the rules.

1. **Docs-first gate**: new requirements update `doc/` first; feature code is allowed only after the status is "approved". Bug fixes, docs, pure refactors and dependency upgrades are exempt but must leave a trace.
2. **Three-layer classification**: every feature goes through the [04 §2.6 decision tree](doc/02-设计文档/04-AI能力平台架构设计.md), and the result is written into the requirement card.
3. **Code/doc sync**: key code entry points carry `@doc-sync` markers, and [doc/doc-manifest.yaml](doc/doc-manifest.yaml) maintains doc-to-code mappings.
4. **Dev skills**: [doc/05-开发skill/](doc/05-开发skill/README.md) provides plain Markdown prompt skills, draggable into any AI IDE or auto-discovered.

<a id="structure"></a>

## Repository layout

```text
codebiu_base/
├── code/backend/server_py/   # Backend: Python 3.13 + FastAPI + SQLAlchemy 2.0 (async) + PostgreSQL
├── code/frontend/vue3/       # Web frontend: Vue3 + TypeScript + Vite + Element Plus + UnoCSS + Pinia
├── code/frontend/flutter/    # Cross-platform client: Flutter (Android/iOS/Linux/Windows/macOS, phone-sized UI)
├── doc/                      # Project docs: getting started / design / conventions / test reports / dev skills
│   ├── 02-设计文档/04-AI能力平台架构设计.md   # single source of truth for the three-layer contract
│   ├── 02-设计文档/05-对话智能体与执行协议设计.md
│   ├── 05-开发skill/         # plain Markdown prompt skills (drag into an AI IDE or let the AI discover them)
│   └── doc-manifest.yaml     # machine-readable doc inventory and code mappings
├── deveops/                  # DevOps: environment, Docker, build & release, init, upgrade, backup, app packaging
├── README.md                 # Project overview (Simplified Chinese)
├── README.en.md              # Project overview (English, this file; mirror of the Chinese version)
├── README_AI.md              # Single entry for AI collaboration (startup protocol + docs-first gate + rule map)
├── AGENTS.md / CLAUDE.md     # Universal / Claude Code AI entries (point to README_AI.md)
└── .github / .cursor / .trae # Copilot / Cursor / Trae rule entries
```

<a id="versioning"></a>

## Versioning and branches

Version number rules, branching strategy and rollback flow are defined in [版本管理](doc/03-规范/版本管理.md) (Chinese).

- Current package versions: backend `0.1.1` (`pyproject.toml`), web frontend `1.3.0` (`package.json`), client `0.1.0+2` (`pubspec.yaml`)
- Per-component change logs: [backend](code/backend/server_py/doc/tag_doc/version_info.md) · [web frontend](code/frontend/vue3/doc/tag_doc/version_info.md) · [client](code/frontend/flutter/doc/tag_doc/version_info.md)
- Branches: develop on `dev`, merge into `main` after PR review

<a id="community"></a>

## Community and contributing

<!-- WeChat group QR code: save the image as doc/images/screenshots/wechat-qr.png,
     then replace the placeholder below with <img src="doc/images/screenshots/wechat-qr.png" width="160" alt="WeChat group QR code" /> -->

| WeChat group | Feedback |
| :---: | :---: |
| QR code placeholder (to be added) | [Open an issue](https://github.com/ITILD/codebiu-base/issues) |

**Contributing**: register the feature in the [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) first and get it approved; update design and contracts via the [docs-first flow](doc/05-开发skill/02-三层归类与文档先行.md). Bug fixes, docs, pure refactors and dependency upgrades are exempt. Before submitting, pass each component's checks (e.g. backend `uv run pytest tests -x`, frontend `pnpm run build`, client `flutter analyze`).

---

<p align="center">
  <sub><a href="README.md">简体中文</a></sub>
</p>
