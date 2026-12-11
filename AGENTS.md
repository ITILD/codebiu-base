# AGENTS.md — codebiu_base

> 面向所有 AI Coding Agent（Codex / Cursor / Windsurf / Zed / Trae / Copilot 等）。
> **完整规则以 [README_AI.md](README_AI.md) 为唯一事实来源**；本文件只做入口与开工门禁，不重复定义细节。

本仓库是 AI 能力平台基线（FastAPI 后端 + Vue3 Web 前端 + Flutter 客户端），架构主轴为 **暴露 / 运行时 / 能力 / 供给 / 数据** 五层（Controller / Agent / 队列只做暴露，动态 Agent 的思维流程归运行时层，Service / Skill 唯一实现）。

## 开工前（三条门禁）

1. 需求在 [需求功能登记册](doc/02-设计文档/00-需求功能登记册.md) 为「已批准」；缺陷/文档/纯重构/依赖升级豁免但需留痕。
2. 按 [04 §2.8 判定树](doc/02-设计文档/04-AI能力平台架构设计.md) 归类 暴露通道 / 运行时层（动态 Agent）/ 能力层（Service 或 Skill）/ 供给层 / 普通业务。
3. 新需求先改 `doc/`（登记册 + 需求卡 + 设计/契约），再写代码。

## 不可破的红线

- 优先新增 `src/module_xxx/` 与 `src/modules/xxx/`；必须改公共底座时在需求卡写明影响面与兼容说明。
- `config.yaml` 禁止真实密钥；真实值放 `config.dev.yaml` 或 `CODEBIU_*` 环境变量。
- 契约/接口/表/权限/配置变化必须同步 `@doc-sync` 文档与 [doc-manifest.yaml](doc/doc-manifest.yaml)。
- 改 [README.md](README.md) 必须同步 [README.en.md](README.en.md)。

端规则：[后端](code/backend/server_py/README_AI.md) · [Web 前端](code/frontend/vue3/README_AI.md) · [Flutter 客户端](code/frontend/flutter/README_AI.md)。常用命令与交付自检见 [README_AI.md](README_AI.md)。
