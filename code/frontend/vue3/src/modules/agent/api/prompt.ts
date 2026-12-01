// 提示词库 API(/agent/prompts)
import { http_base_server } from '@/common/api/http';
import type { PaginationResponse } from '@/common/types/common';
import type {
  PromptInfo, PromptCreateReq, PromptUpdateReq, PromptListParams,
} from '../types/prompt';

/**
 * 分页获取提示词(默认本人+公开合并)
 */
export const listPrompts = (params: PromptListParams) => {
  return http_base_server.get<PaginationResponse<PromptInfo>>(
    '/agent/prompts',
    { params: { scope: 'mine', ...params } }
  );
};

/**
 * 新建提示词
 * @returns 提示词ID
 */
export const createPrompt = (data: PromptCreateReq) => {
  return http_base_server.post<string>('/agent/prompts', data);
};

/**
 * 更新提示词(内置提示词不可改)
 */
export const updatePrompt = (id: string, data: PromptUpdateReq) => {
  return http_base_server.put<void>(`/agent/prompts/${id}`, data);
};

/**
 * 删除提示词(内置提示词不可删)
 */
export const deletePrompt = (id: string) => {
  return http_base_server.delete<void>(`/agent/prompts/${id}`);
};
