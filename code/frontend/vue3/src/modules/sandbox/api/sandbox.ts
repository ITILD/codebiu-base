/**
 * 沙箱模块 API(FEAT-SANDBOX-001): 独立暴露通道 /sandbox(非 AI 专用)
 * 会话/执行/文件能力按需接入; 当前前端仅消费状态与探测
 */
import { http_base_server } from '@/common/api/http';
import type { SandboxProbe, SandboxStatus } from '../types';

/** 后端状态: 配置后端 / 生效后端(含回退标注) / 可用性 / 会话概况 */
export const getSandboxStatus = () => {
  return http_base_server.get<SandboxStatus>('/sandbox/status');
};

/** 端到端探测: 在生效后端执行最简脚本(需 sandbox:session:exec) */
export const probeSandbox = () => {
  return http_base_server.post<SandboxProbe>('/sandbox/probe');
};
