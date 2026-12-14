// AG-UI 协议(Agent User Interaction Protocol)前端类型定义
// 事件类型/枚举直接 re-export 官方 TS SDK `@ag-ui/core`(由 1.0 规范 schema 生成),
// 与后端官方 Python SDK(ag-ui-protocol)的序列化输出逐字段一致:
// 每条 SSE data 为 camelCase JSON(可选字段缺省时省略), 以大写 type 判别。
// 规范: https://docs.ag-ui.com/concepts/events
//
// 官方包定位:
// - @ag-ui/core  : 协议类型/事件判别联合(Event)与 EventType 枚举, 本文件来源
// - @ag-ui/client: 标准客户端(HttpAgent/MessageQueue), 面向 RunAgentInput 标准
//   端点(threadId/runId/messages/tools/...)。本项目后端为自定义请求体
//   (RagChatRequest/ChatRequest)且需注入鉴权 token, 故传输层用自研
//   aguiStream.ts + useAguiMessages.ts(语义对标官方), 类型层用官方;
//   后端若对齐标准 RunAgentInput 端点, 可切换 HttpAgent 无缝接入
//   CopilotKit 等标准前端。

// ──────────────────────────────────────────────
// 官方协议类型 re-export(@ag-ui/core)
// ──────────────────────────────────────────────

/** 事件类型判别枚举(31 种标准事件, 字符串枚举) */
export { EventType } from '@ag-ui/core'

/** 官方事件判别联合(全量标准事件的 closed union) */
export type { Event as AguiEvent } from '@ag-ui/core'

// 生命周期
export type {
  RunStartedEvent,
  RunFinishedEvent,
  RunErrorEvent,
  StepStartedEvent,
  StepFinishedEvent,
} from '@ag-ui/core'

// 文本消息流
export type {
  TextMessageStartEvent,
  TextMessageContentEvent,
  TextMessageEndEvent,
} from '@ag-ui/core'

// 工具调用流
export type {
  ToolCallStartEvent,
  ToolCallArgsEvent,
  ToolCallEndEvent,
  ToolCallResultEvent,
} from '@ag-ui/core'

// 状态快照
export type { StateSnapshotEvent } from '@ag-ui/core'

// 推理过程流
export type {
  ReasoningStartEvent,
  ReasoningMessageStartEvent,
  ReasoningMessageContentEvent,
  ReasoningMessageEndEvent,
  ReasoningEndEvent,
} from '@ag-ui/core'

// 官方名为 CustomEvent, 重命名避免与 DOM 全局 CustomEvent 类型冲突
export type { CustomEvent as AguiCustomEvent } from '@ag-ui/core'

/** CUSTOM 事件名约定(与后端 agui.py 的 CUSTOM_NAME_* 一致) */
export const AGUI_CUSTOM_NAME = {
  /** RAG 进度提示 { message, node } */
  STATUS: 'rag.status',
  /** 意图分析结构化结论 */
  INTENT_RESULT: 'rag.intent_result',
  /** 用户交互请求卡片(InteractionSpec) */
  INTERACTION: 'rag.interaction',
  /** 执行模式决策结论(模式即 Agent, REQ-019 §2.2) */
  MODE_DECISION: 'rag.mode_decision',
  /** 沙箱产物文件清单(FEAT-SANDBOX-001: 问答生成的文档可下载) */
  FILE_GEN: 'rag.file_gen',
  /** 五拍协议任务清单更新(全量替换, REQ-002 §6.1) */
  PLAN_UPDATE: 'agent.plan_update',
  /** 五拍协议单项验收裁决 */
  VERDICT: 'agent.verdict',
  /** 技能熔断提示(本次执行已摘除该技能) */
  SKILL_MASKED: 'agent.skill_masked',
} as const

// ──────────────────────────────────────────────
// 智能体任务清单 — 本项目业务扩展(REQ-002)
// ──────────────────────────────────────────────

/** 清单项状态: pending=未完成(第一项即进行中), done=已验收, awaiting_human=待人工验收 */
export type AgentPlanItemStatus = 'pending' | 'done' | 'awaiting_human'

/** 任务清单项(后端 Item 快照投影, snake_case 字段) */
export interface AgentPlanItem {
  id: string
  goal: string
  acceptance_kind?: string
  acceptance_spec?: string
  status?: AgentPlanItemStatus
  attempts?: number
  last_reason?: string
  verdict_passed?: boolean | null
  verdict_reason?: string | null
}

// ──────────────────────────────────────────────
// 用户交互(澄清 / 知识缺口补充) — 本项目业务扩展, 非协议部分
// ──────────────────────────────────────────────

/** 交互类型: clarify=信息不足澄清, knowledge_gap=检索零命中补充 */
export type InteractionKind = 'clarify' | 'knowledge_gap'

/** 交互卡片选项 */
export interface InteractionOption {
  label: string
  value: string
  description?: string
}

/** 交互卡片描述(对齐后端 InteractionSpec, snake_case 字段) */
export interface InteractionSpec {
  interaction_id: string
  kind: InteractionKind
  title: string
  question: string
  options: InteractionOption[]
  /** 选项是否多选(clarify 时按所选 label 合并回传) */
  multiple?: boolean
  /** 是否允许文本输入 */
  allow_text: boolean
  text_placeholder?: string
  /** 附加上下文(intent/query/project_ids 等) */
  context?: Record<string, unknown>
}

/** 交互响应动作: submit=提交文本, skip=跳过, supplement=补充内容, answer_directly=直接AI回答, rephrase=换问法重检 */
export type InteractionAction =
  | 'submit'
  | 'skip'
  | 'supplement'
  | 'answer_directly'
  | 'rephrase'

/** 交互响应载荷(回传后端 interaction_response) */
export interface InteractionResponsePayload {
  interaction_id: string
  action: InteractionAction
  value?: string
}

/** 消息内交互卡片快照(渲染 + 已响应状态) */
export interface MessageInteraction {
  spec: InteractionSpec
  /** 是否已响应(已响应后卡片收起为紧凑态) */
  responded: boolean
  /** 用户的响应(已响应时展示) */
  response?: InteractionResponsePayload | null
}

// ──────────────────────────────────────────────
// 结构化业务载荷(TOOL_CALL_RESULT content / CUSTOM value)
// ──────────────────────────────────────────────

/** 知识库检索单条结果(引用溯源) */
export interface KnowledgeSearchResult {
  /** 引用来源(文档名) */
  source: string
  score: number
  document_id?: string | null
  chunk_id?: string | null
  project_id?: string | null
  summary?: string
  content?: string
}

/** 联网搜索单条引用(RAG 联网检索, 与知识片段合并精排后返回) */
export interface WebSearchResult {
  /** 结果标题 */
  title: string
  /** 结果链接 */
  url: string
  /** 来源站点域名 */
  source: string
  /** Rerank 相关度(未精排时为空) */
  score?: number | null
  /** 摘要 */
  summary?: string
}

/** 知识库检索结构化结果(tool_call 块 data / TOOL_CALL_RESULT content) */
export interface KnowledgeSearchData {
  tool_name?: string
  hit_count?: number
  search_error?: string | null
  request?: Record<string, unknown> | null
  results?: KnowledgeSearchResult[]
  /** 联网检索结果数(联网关闭时缺省) */
  web_count?: number
  /** 联网搜索失败原因(失败静默降级仅用知识库) */
  web_search_error?: string | null
  /** 联网检索引用列表 */
  web_results?: WebSearchResult[]
}

/** 意图分析结构化结论(CUSTOM rag.intent_result value) */
export interface IntentResultData {
  intent?: string
  vector_search?: string
  is_need_external_info?: boolean
  needs_clarification?: boolean
  clarify_question?: string
  /** 意图分析结论文本 */
  conclusion?: string
}

/** 执行模式决策结论(CUSTOM rag.mode_decision value, REQ-019 §2.2 / 04 §2.3) */
export interface ModeDecisionData {
  /** 用户请求模式(auto/fast/thinking/expert) */
  requested_mode?: string
  /** 旧执行模式投影(fast/thinking/deep), 存量展示兼容 */
  exec_mode?: string
  /** 实际运行时(fast/thinking/expert) */
  runtime?: string
  /** 决策理由(前端展示"为什么是这个模式") */
  reason?: string
}

/** 沙箱产物文件(问答会话工作区生成, CUSTOM rag.file_gen value.files 单项) */
export interface SandboxFileInfo {
  /** 文件名(展示与下载默认名) */
  name: string
  /** 工作区相对路径 */
  path: string
  /** 文件字节数 */
  size: number
  /** 下载地址(后端相对路径, 前端拼 API_PREFIX 并带鉴权头) */
  url: string
}
