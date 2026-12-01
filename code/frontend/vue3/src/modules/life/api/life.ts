// 生活三件套 API(/life/blog /life/schedule /life/account)
import { http_base_server } from '@/common/api/http';
import type { PaginationResponse } from '@/common/types/common';
import type {
  BlogPost, ScheduleEvent, AccountRecord, AccountSummary,
  BlogUpsert, ScheduleUpsert, AccountUpsert, LifeListParams,
} from '../types';

// ============================== 博客 ==============================

export const listBlog = (params: LifeListParams) => {
  return http_base_server.get<PaginationResponse<BlogPost>>('/life/blog', { params });
};

export const createBlog = (data: BlogUpsert) => {
  return http_base_server.post<{ id: string }>('/life/blog', data);
};

export const updateBlog = (id: string, data: BlogUpsert) => {
  return http_base_server.put<void>(`/life/blog/${id}`, data);
};

export const deleteBlog = (id: string) => {
  return http_base_server.delete<void>(`/life/blog/${id}`);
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

export const getAccountSummary = (month?: string) => {
  return http_base_server.get<AccountSummary>('/life/account/summary', {
    params: month ? { month } : {},
  });
};
