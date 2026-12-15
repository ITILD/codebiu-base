// 生活三件套 API(/life/blog /life/schedule /life/account)
import { http_base_server } from '@/common/api/http';
import type { PaginationResponse } from '@/common/types/common';
import type {
  BlogPost, ScheduleEvent, AccountRecord, AccountSummary,
  BlogUpsert, ScheduleUpsert, AccountUpsert, LifeListParams,
  BabyNameReference, BabyNameChartPayload, BabyNameChartResult,
  LifeGroup, LifeGroupMember, LifeGroupModule, ScheduleConflict,
  InviteeUser, GroupInvite, InvitePreview,
  BlogImageUploadResult, BlogAiPolishPayload, BlogAiPolishResult,
  BlogAiImagePayload, BlogAiImageResult,
  BlogCreateResult, BlogUpdateResult, BlogMovePayload, BlogMoveResult,
} from '../types';

// ============================== 起名参考体系 ==============================

/** 民俗参考体系目录(八选多, 与后端 Skill 枚举同源) */
export const getBabyNameReferenceCatalog = () => {
  return http_base_server.get<BabyNameReference[]>('/life/baby-name/reference-catalog');
};

/** 起名基础推算: 五行/星座/生肖/三才基准等全部由后端规则代码严格计算 */
export const computeBabyNameChart = (data: BabyNameChartPayload) => {
  return http_base_server.post<BabyNameChartResult>('/life/baby-name/chart', data);
};

// ============================== 博客 ==============================

export const listBlog = (params: LifeListParams) => {
  return http_base_server.get<PaginationResponse<BlogPost>>('/life/blog', { params });
};

export const createBlog = (data: BlogUpsert) => {
  return http_base_server.post<BlogCreateResult>('/life/blog', data);
};

/** 文章详情: 正文从所属知识库文件读取(含 project_name / content_missing) */
export const getBlog = (id: string) => {
  return http_base_server.get<BlogPost>(`/life/blog/${id}`);
};

export const updateBlog = (id: string, data: BlogUpsert) => {
  return http_base_server.put<BlogUpdateResult>(`/life/blog/${id}`, data);
};

export const deleteBlog = (id: string) => {
  return http_base_server.delete<void>(`/life/blog/${id}`);
};

/** 把文章正文文件迁移到其他知识库(需目标库上传权限; 同库 400) */
export const moveBlog = (id: string, data: BlogMovePayload) => {
  return http_base_server.post<BlogMoveResult>(`/life/blog/${id}/move`, data);
};

// ============================== 博客 AI 辅助创作(REQ-022) ==============================

/** 上传本地图片到 /博客图片/<user_id>/, 返回可写入正文 Markdown 的引用路径 */
export const uploadBlogImage = (file: File) => {
  const form = new FormData();
  form.append('file', file, file.name);
  return http_base_server.post<BlogImageUploadResult>('/life/blog/image', form);
};

/** 选中文本交 chat 模型按指令优化(非流式) */
export const polishBlogText = (data: BlogAiPolishPayload) => {
  return http_base_server.post<BlogAiPolishResult>('/life/blog/ai/polish', data);
};

/** 生成配图: 文生图; 传 image_entry_id 即以选中图片为参考改图(图生图)。生图耗时 10~60s, 走客户端 300s 默认超时 */
export const generateBlogImage = (data: BlogAiImagePayload) => {
  return http_base_server.post<BlogAiImageResult>('/life/blog/ai/image', data);
};

// ============================== 日程(纯个人) ==============================

export const listSchedule = (params: LifeListParams) => {
  return http_base_server.get<PaginationResponse<ScheduleEvent>>('/life/schedule', { params });
};

export const createSchedule = (data: ScheduleUpsert) => {
  return http_base_server.post<{ id: string }>('/life/schedule', data);
};

export const updateSchedule = (id: string, data: ScheduleUpsert) => {
  return http_base_server.put<void>(`/life/schedule/${id}`, data);
};

export const deleteSchedule = (id: string) => {
  return http_base_server.delete<void>(`/life/schedule/${id}`);
};

// ============================== 记账(纯个人) ==============================

export const listAccount = (params: LifeListParams) => {
  return http_base_server.get<PaginationResponse<AccountRecord>>('/life/account', { params });
};

export const createAccount = (data: AccountUpsert) => {
  return http_base_server.post<{ id: string }>('/life/account', data);
};

export const updateAccount = (id: string, data: AccountUpsert) => {
  return http_base_server.put<void>(`/life/account/${id}`, data);
};

export const deleteAccount = (id: string) => {
  return http_base_server.delete<void>(`/life/account/${id}`);
};

export const getAccountSummary = (month?: string, groupId?: string) => {
  return http_base_server.get<AccountSummary>('/life/account/summary', {
    params: { ...(month ? { month } : {}), ...(groupId ? { group_id: groupId } : {}) },
  });
};

// ============================== 共享群组 ==============================

/** 我加入的群组 */
export const listGroups = () => {
  return http_base_server.get<LifeGroup[]>('/life/group');
};

export const createGroup = (name: string, modules: LifeGroupModule[] = ['blog']) => {
  return http_base_server.post<LifeGroup>('/life/group', { name, modules });
};

/** 搜索可邀请用户(排除自己与群组已有成员) */
export const searchInviteUsers = (keyword: string, groupId?: string) => {
  return http_base_server.get<InviteeUser[]>('/life/group/user-search', {
    params: { keyword, ...(groupId ? { group_id: groupId } : {}) },
  });
};

/** 生成邀请链接(默认 7 天) */
export const createGroupInvite = (groupId: string, userId: string, expiresInDays = 7) => {
  return http_base_server.post<GroupInvite>(`/life/group/${groupId}/invites`, {
    user_id: userId,
    expires_in_days: expiresInDays,
  });
};

/** 查看邀请详情 */
export const previewGroupInvite = (token: string) => {
  return http_base_server.get<InvitePreview>(`/life/group/invite/${token}`);
};

/** 接受邀请 */
export const acceptGroupInvite = (token: string) => {
  return http_base_server.post<LifeGroup>(`/life/group/invite/${token}/accept`);
};

/** 拒绝邀请 */
export const declineGroupInvite = (token: string) => {
  return http_base_server.post<{ detail: string }>(`/life/group/invite/${token}/decline`);
};

/** 群主调整共享模块 */
export const updateGroupSharing = (id: string, modules: LifeGroupModule[]) => {
  return http_base_server.put<LifeGroup>(`/life/group/${id}/sharing`, { modules });
};

export const renameGroup = (id: string, name: string) => {
  return http_base_server.put<LifeGroup>(`/life/group/${id}`, { name });
};

export const deleteGroup = (id: string) => {
  return http_base_server.delete<void>(`/life/group/${id}`);
};

export const listGroupMembers = (id: string) => {
  return http_base_server.get<LifeGroupMember[]>(`/life/group/${id}/members`);
};

export const removeGroupMember = (id: string, userId: string) => {
  return http_base_server.delete<void>(`/life/group/${id}/members/${userId}`);
};

/** 把本人尚未共享的个人数据合并进群组 */
export const importPersonalToGroup = (id: string) => {
  return http_base_server.post<{ detail: string; counts: Record<string, number> }>(
    `/life/group/${id}/import-personal`,
  )
};

/** 群组某天日程时间冲突 */
export const getGroupConflicts = (id: string, date: string) => {
  return http_base_server.get<{ date: string; count: number; conflicts: ScheduleConflict[] }>(
    `/life/group/${id}/conflicts`,
    { params: { date } },
  );
};
