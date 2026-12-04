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
  /** 共享群组ID(空=仅自己) */
  group_id: string | null
  /** 作者展示名(后端附加) */
  owner_name?: string
  /** 是否已发布(发布后进入公开广场) */
  is_public: boolean
  /** 隐秘: 仅本人可见, 不公开/不共享 */
  is_private: boolean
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
  group_id: string | null
  /** 隐秘: 仅本人可见, 不共享 */
  is_private: boolean
  owner_name?: string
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
  group_id: string | null
  /** 隐秘: 仅本人可见, 不共享 */
  is_private: boolean
  owner_name?: string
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
  /** 群组汇总时为各成员分摊 */
  group_id?: string
  by_member?: { user_id: string; name: string; income: number; expense: number; balance: number }[]
}

/** 创建/更新请求体 */
export interface BlogUpsert {
  title?: string
  summary?: string
  content_md?: string
  tags?: string[]
  is_public?: boolean
  is_private?: boolean
  group_id?: string | null
}

export interface ScheduleUpsert {
  title?: string
  note?: string
  event_date?: string
  start_time?: string | null
  end_time?: string | null
  is_private?: boolean
  group_id?: string | null
}

export interface AccountUpsert {
  kind?: 'income' | 'expense'
  category?: string
  amount?: number
  note?: string
  occurred_date?: string
  is_private?: boolean
  group_id?: string | null
}

/** 共享模块 */
export type LifeGroupModule = 'blog' | 'schedule' | 'account'

/** 共享群组 */
export interface LifeGroup {
  id: string
  name: string
  owner_user_id: string
  my_role: 'owner' | 'member'
  member_count: number
  /** 已开启的共享模块 */
  modules: LifeGroupModule[]
  share_blog: boolean
  share_schedule: boolean
  share_account: boolean
  created_at: string
  updated_at: string
}

/** 可邀请用户(搜索返回) */
export interface InviteeUser {
  user_id: string
  username: string
  name: string
  avatar: string | null
}

/** 邀请链接生成结果 */
export interface GroupInvite {
  token: string
  join_path: string
  expires_at: string
  expires_in_days: number
  group_id: string
  group_name: string
  member_count: number
  modules: LifeGroupModule[]
  inviter_name: string
  invitee: InviteeUser
}

/** 点击邀请链接后的详情 */
export interface InvitePreview {
  token: string
  group_id: string
  group_name: string
  modules: LifeGroupModule[]
  member_count: number
  inviter_name: string
  invitee_name: string
  expires_at: string
  status: 'pending' | 'accepted' | 'declined' | 'revoked'
  expired: boolean
  already_member: boolean
  is_invitee: boolean
  can_join: boolean
  message: string
}

/** 群组成员 */
export interface LifeGroupMember {
  user_id: string
  name: string
  role: 'owner' | 'member'
  joined_at: string
}

/** 日程时间冲突 */
export interface ScheduleConflict {
  overlap_start: string
  overlap_end: string
  a: {
    id: string
    title: string
    owner_user_id: string
    owner_name: string
    start_time: string
    end_time: string
  }
  b: {
    id: string
    title: string
    owner_user_id: string
    owner_name: string
    start_time: string
    end_time: string
  }
}

/** 起名参考体系(民俗)目录项 */
export interface BabyNameReference {
  key: string
  label: string
  icon: string
  desc: string
  strict: boolean
}

/** 起名基础推算请求(严格程序计算) */
export interface BabyNameChartPayload {
  surname: string
  gender: string
  birth_date: string
  birth_time: string
  references: string[]
}

/** 起名基础推算结果: text 为 Markdown 报告, data 为结构化原始结果 */
export interface BabyNameChartResult {
  text: string
  data: Record<string, unknown>
}

/** 列表查询参数 */
export interface LifeListParams {
  /** 兼容 http 查询参数的索引签名(允许 page/size 等直接透传) */
  [key: string]: string | number | undefined
  page: number
  size: number
  /** 仅博客使用: mine=个人文章(含草稿) / public=公开广场(只读) */
  scope?: 'mine' | 'public'
  keyword?: string
  /** 共享群组ID(非空时返回群组共享内容) */
  group_id?: string
}
