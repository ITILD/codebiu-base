// 生活三件套类型(与后端 module_life/do/life.py 对齐)
//
// 设计约定(与主流应用一致):
// - 博客: 个人创作 + 可发布到公开广场(is_public = 已发布)
// - 日程/记账: 纯个人数据, 无公开概念

/** 博客文章 */
export interface BlogPost {
  id: string
  title: string
  summary: string
  content_md: string
  tags: string[]
  owner_user_id: string
  /** 是否已发布(发布后进入公开广场) */
  is_public: boolean
  created_at: string
  updated_at: string
}

/** 日程事件 */
export interface ScheduleEvent {
  id: string
  title: string
  note: string
  event_date: string
  start_time: string | null
  end_time: string | null
  owner_user_id: string
  created_at: string
  updated_at: string
}

/** 记账流水 */
export interface AccountRecord {
  id: string
  kind: 'income' | 'expense'
  category: string
  amount: number
  note: string
  occurred_date: string
  owner_user_id: string
  created_at: string
  updated_at: string
}

/** 记账月度汇总 */
export interface AccountSummary {
  month: string
  income: number
  expense: number
  balance: number
  categories: { category: string; amount: number }[]
}

/** 创建/更新请求体 */
export interface BlogUpsert {
  title?: string
  summary?: string
  content_md?: string
  tags?: string[]
  is_public?: boolean
}

export interface ScheduleUpsert {
  title?: string
  note?: string
  event_date?: string
  start_time?: string | null
  end_time?: string | null
}

export interface AccountUpsert {
  kind?: 'income' | 'expense'
  category?: string
  amount?: number
  note?: string
  occurred_date?: string
}

/** 列表查询参数 */
export interface LifeListParams {
  page: number
  size: number
  /** 仅博客使用: mine=我的文章(含草稿) / public=公开广场(只读) */
  scope?: 'mine' | 'public'
  keyword?: string
}
