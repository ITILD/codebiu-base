// 智能体提示词库类型(与后端 module_agent/do/prompt.py 对齐)
import type { PaginationParams } from '@/common/types/common'

/** 提示词条目 */
export interface PromptInfo {
  id: string
  name: string
  description: string
  content: string
  is_public: boolean
  is_builtin: boolean
  owner_user_id: string
  created_at: string
  updated_at: string
}

/** 创建请求 */
export interface PromptCreateReq {
  name: string
  description?: string
  content: string
  is_public?: boolean
}

/** 更新请求(部分字段) */
export interface PromptUpdateReq {
  name?: string
  description?: string
  content?: string
  is_public?: boolean
}

/** 列表参数 */
export type PromptListParams = PaginationParams & {
  scope?: 'mine' | 'public'
  keyword?: string
}
