/**
 * 沙箱模块类型(FEAT-SANDBOX-001): 与后端 module_sandbox /sandbox API 对齐(snake_case)
 */

export type SandboxBackendKey = 'e2b' | 'local';

/** 单个执行后端的可用性声明 */
export interface SandboxBackendInfo {
  name: string;
  available: boolean;
  /** 可用时的就绪说明 / 不可用原因 */
  detail: string;
  languages: string[];
  supports_files: boolean;
}

/** 沙箱状态(GET /sandbox/status); 配置入口: 系统管理→通用配置→脚本沙箱 */
export interface SandboxStatus {
  configured_backend: SandboxBackendKey;
  /** 实际生效后端(配置后端不可用时按 fallback_to_local 回退; 空=无可用后端) */
  active_backend: SandboxBackendKey | '';
  fallback: boolean;
  fallback_to_local: boolean;
  timeout_s: number;
  max_output_kb: number;
  max_concurrency: number;
  session_ttl_s: number;
  max_sessions: number;
  max_workspace_mb: number;
  backends: Record<SandboxBackendKey, SandboxBackendInfo>;
  sessions: { open: number; max: number };
}

/** 沙箱端到端探测(POST /sandbox/probe, 在生效后端执行最简脚本) */
export interface SandboxProbe {
  ok: boolean;
  backend: string;
  fallback_from?: string | null;
  elapsed_ms: number;
  error?: string;
}
