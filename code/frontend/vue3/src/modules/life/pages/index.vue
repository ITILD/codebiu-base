<!-- 生活三件套: 博客 / 日程 / 记账
  设计对齐主流应用:
  - 博客: 我的作品(草稿+已发布) / 公开广场(只读), 阅读用抽屉渲染 Markdown
  - 日程: 月历 + 当日议程(纯个人)
  - 记账: 月度概览 + 分类占比 + 按日流水 + 悬浮记一笔(纯个人)
-->
<template>
  <div p-3 md:p-4 w-full flex flex-col gap-3>
    <InkPageHead title="生活三件套" sub="写点东西、安排日程、记一笔账" seal="记" />

    <el-tabs v-model="activeTab">
      <!-- ============================== 博客 ============================== -->
      <el-tab-pane label="博客" name="blog" lazy>
        <div mb-4 flex flex-wrap items-center gap-2>
          <el-radio-group v-model="blogScope" @change="loadBlog(1)">
            <el-radio-button value="mine">我的文章</el-radio-button>
            <el-radio-button value="public">公开广场</el-radio-button>
          </el-radio-group>
          <el-input
            v-model="blogKeyword" clearable class="w-full sm:w-56" :prefix-icon="Search"
            :placeholder="blogScope === 'mine' ? '搜索我的文章' : '搜索公开文章'"
            @keyup.enter="loadBlog(1)" @clear="loadBlog(1)"
          />
          <div flex-1 />
          <el-button v-if="blogScope === 'mine'" type="primary" @click="blogDialogRef?.open()">
            <el-icon mr-1><Plus /></el-icon>写文章
          </el-button>
        </div>

        <!-- 我的作品: 卡片(草稿/已发布状态清晰区分) -->
        <template v-if="blogScope === 'mine'">
          <div v-loading="blogLoading" grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3>
            <div
              v-for="post in blogPosts" :key="post.id"
              flex flex-col gap-2.5 p-4 rounded-2xl bg-note-card shadow-note
              hover:shadow-note-hover hover:-translate-y-0.5 note-transition cursor-pointer
              @click="openBlogDetail(post)"
            >
              <div flex items-center gap-2>
                <el-tag :type="post.is_public ? 'success' : 'info'" size="small" effect="plain">
                  {{ post.is_public ? '已发布' : '草稿' }}
                </el-tag>
                <span text-xs text-note-sub>{{ formatDate(post.updated_at) }}</span>
              </div>
              <span v-ellipsis font-medium text-note text-base leading-snug>{{ post.title }}</span>
              <p v-ellipsis:2 text-sm text-note-sub leading-relaxed m-0 min-h-10>
                {{ post.summary || '暂无摘要' }}
              </p>
              <div flex flex-wrap gap-1 min-h-6>
                <el-tag v-for="t in post.tags.slice(0, 3)" :key="t" size="small" effect="plain">
                  # {{ t }}
                </el-tag>
              </div>
              <div flex items-center justify-between pt-2 border-t border-note>
                <span text-xs text-note-sub>阅读全文</span>
                <div flex items-center gap-2 @click.stop>
                  <el-button link type="primary" size="small" @click="blogDialogRef?.open(post)">
                    编辑
                  </el-button>
                  <el-button
                    link :type="post.is_public ? 'warning' : 'success'" size="small"
                    @click="togglePublish(post)"
                  >
                    {{ post.is_public ? '撤回' : '发布' }}
                  </el-button>
                  <el-button link type="danger" size="small" @click="handleDeleteBlog(post)">
                    删除
                  </el-button>
                </div>
              </div>
            </div>
          </div>
          <el-empty v-if="!blogLoading && !blogPosts.length" description="还没有文章, 写一篇吧">
            <el-button type="primary" @click="blogDialogRef?.open()">写文章</el-button>
          </el-empty>
        </template>

        <!-- 公开广场: 只读信息流 -->
        <template v-else>
          <div v-loading="blogLoading" flex flex-col gap-3 max-w-3xl>
            <div
              v-for="post in blogPosts" :key="post.id"
              flex flex-col gap-2 p-5 rounded-2xl bg-note-card shadow-note
              hover:shadow-note-hover note-transition cursor-pointer
              @click="openBlogDetail(post)"
            >
              <div flex items-center gap-2>
                <span text-base font-medium text-note>{{ post.title }}</span>
              </div>
              <p v-ellipsis:2 text-sm text-note-sub leading-relaxed m-0>
                {{ post.summary || post.content_md.slice(0, 80) }}
              </p>
              <div flex flex-wrap gap-1>
                <el-tag v-for="t in post.tags.slice(0, 4)" :key="t" size="small" effect="plain">
                  # {{ t }}
                </el-tag>
              </div>
              <span text-xs text-note-sub>{{ formatDate(post.updated_at) }}</span>
            </div>
            <el-empty v-if="!blogLoading && !blogPosts.length" description="广场还没有公开文章" />
          </div>
        </template>

        <div mt-3 flex flex-wrap justify-center sm:justify-end>
          <el-pagination v-model:current-page="blogPagination.page" v-model:page-size="blogPagination.size"
            :total="blogTotal" layout="total, prev, pager, next" @current-change="loadBlog()" />
        </div>
      </el-tab-pane>

      <!-- ============================== 日程 ============================== -->
      <el-tab-pane label="日程" name="schedule" lazy>
        <div grid grid-cols-1 lg:grid-cols-[380px_1fr] gap-4>
          <!-- 月历: 有日程的日期显示圆点 -->
          <div rounded-2xl bg-note-card shadow-note p-3 overflow-hidden>
            <el-calendar v-model="schedCursor" class="life-calendar">
              <template #date-cell="{ data }">
                <div class="cal-cell" :class="{ 'is-selected': data.day === selectedDate }">
                  <span>{{ data.day.slice(-2) }}</span>
                  <div v-if="eventsByDate.get(data.day)?.length" class="cal-dots">
                    <span
                      v-for="ev in eventsByDate.get(data.day)!.slice(0, 3)" :key="ev.id"
                      class="cal-dot" :class="{ 'is-done': isPastEvent(ev) }"
                    />
                  </div>
                </div>
              </template>
            </el-calendar>
          </div>

          <!-- 当日议程 -->
          <div rounded-2xl bg-note-card shadow-note p-4 flex flex-col gap-3 min-h-80>
            <div flex items-center gap-2>
              <div flex flex-col>
                <span text-base font-medium text-note>{{ selectedDateLabel }}</span>
                <span text-xs text-note-sub>
                  {{ selectedDayEvents.length }} 项日程
                </span>
              </div>
              <el-tag v-if="selectedDate === todayStr" size="small" type="warning" effect="plain">
                今天
              </el-tag>
              <div flex-1 />
              <el-button type="primary" size="small" @click="schedDialogRef?.open(undefined, selectedDate)">
                <el-icon mr-1><Plus /></el-icon>新建日程
              </el-button>
            </div>

            <div v-loading="schedLoading" flex flex-col gap-2 flex-1>
              <div
                v-for="ev in selectedDayEvents" :key="ev.id"
                flex items-start gap-3 p-3 rounded-xl bg-note-tint
                hover:shadow-note-hover note-transition
              >
                <div w-16 shrink-0 text-xs text-note-sub text-center pt-0.5 leading-5>
                  <template v-if="ev.start_time">
                    {{ ev.start_time }}
                    <br v-if="ev.end_time">
                    <span v-if="ev.end_time">{{ ev.end_time }}</span>
                  </template>
                  <span v-else>全天</span>
                </div>
                <div min-w-0 flex-1 flex flex-col gap-0.5>
                  <span font-medium text-note :class="{ 'line-through opacity-60': isPastEvent(ev) }">
                    {{ ev.title }}
                  </span>
                  <p v-if="ev.note" v-ellipsis:2 text-xs text-note-sub m-0>{{ ev.note }}</p>
                </div>
                <div flex items-center gap-1 shrink-0>
                  <el-button link type="primary" size="small" @click="schedDialogRef?.open(ev)">编辑</el-button>
                  <el-button link type="danger" size="small" @click="handleDeleteSchedule(ev)">删除</el-button>
                </div>
              </div>
              <el-empty
                v-if="!schedLoading && !selectedDayEvents.length"
                description="这天没有安排" :image-size="72"
              />
            </div>
          </div>
        </div>
      </el-tab-pane>

      <!-- ============================== 记账 ============================== -->
      <el-tab-pane label="记账" name="account" lazy>
        <!-- 月度概览 -->
        <div
          v-loading="summaryLoading"
          rounded-2xl bg-note-card shadow-note p-5 mb-4
          flex flex-wrap items-center gap-6
        >
          <div flex items-center gap-3>
            <el-date-picker
              v-model="acctMonth" type="month" value-format="YYYY-MM"
              placeholder="月份" :clearable="false" class="w-32"
              @change="loadAcctAll(1)"
            />
          </div>
          <div flex flex-col>
            <span text-xs text-note-sub>本月结余</span>
            <span text-3xl font-semibold text-note-green tabular-nums>
              ¥{{ (summary?.balance ?? 0).toFixed(2) }}
            </span>
          </div>
          <div flex-1 />
          <div flex items-center gap-8>
            <div flex flex-col items-end>
              <span text-xs text-note-sub>收入</span>
              <span text-lg font-medium text-note-green tabular-nums>
                +{{ (summary?.income ?? 0).toFixed(2) }}
              </span>
            </div>
            <div flex flex-col items-end>
              <span text-xs text-note-sub>支出</span>
              <span text-lg font-medium class="text-[var(--el-color-danger)] tabular-nums">
                -{{ (summary?.expense ?? 0).toFixed(2) }}
              </span>
            </div>
          </div>
        </div>

        <div grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-4>
          <!-- 按日流水 -->
          <div flex flex-col gap-4>
            <div v-for="group in ledgerGroups" :key="group.date" flex flex-col gap-1.5>
              <div flex items-center justify-between px-1>
                <span text-sm font-medium text-note>{{ group.label }}</span>
                <span v-if="group.dayExpense" text-xs text-note-sub>
                    支出 ¥{{ group.dayExpense.toFixed(2) }}
                  </span>
              </div>
              <div
                v-for="row in group.items" :key="row.id"
                flex items-center gap-3 px-3.5 py-3 rounded-xl bg-note-card shadow-note
                hover:shadow-note-hover note-transition cursor-pointer
                @click="acctDialogRef?.open(row)"
              >
                <span class="ledger-dot" :style="{ background: categoryColor(row.category) }" />
                <div min-w-0 flex-1 flex flex-col>
                  <span text-sm text-note truncate>{{ row.note || row.category }}</span>
                  <span text-xs text-note-sub>{{ row.category }}</span>
                </div>
                <span
                  text-sm font-medium tabular-nums
                  :class="row.kind === 'income' ? 'text-note-green' : 'text-[var(--el-color-danger)]'"
                >
                  {{ row.kind === 'income' ? '+' : '-' }}{{ row.amount.toFixed(2) }}
                </span>
                <el-button
                  link type="danger" size="small" class="ledger-del"
                  @click.stop="handleDeleteAcct(row)"
                >
                  删除
                </el-button>
              </div>
            </div>
            <el-empty
              v-if="!acctLoading && !accountRecords.length"
              description="这个月还没有记录, 记第一笔吧"
            />
          </div>

          <!-- 分类占比 -->
          <div flex flex-col gap-4>
            <div rounded-2xl bg-note-card shadow-note p-4>
              <div text-sm font-medium text-note mb-3>支出分类</div>
              <div v-if="expenseCategories.length" flex flex-col gap-3>
                <div v-for="c in expenseCategories" :key="c.category" flex flex-col gap-1.5>
                  <div flex items-center justify-between text-xs>
                    <span text-note>{{ c.category }}</span>
                    <span text-note-sub tabular-nums>¥{{ c.amount.toFixed(2) }}</span>
                  </div>
                  <div class="cat-track">
                    <div
                      class="cat-fill"
                      :style="{
                        width: `${pct(c.amount, summary?.expense ?? 0)}%`,
                        background: categoryColor(c.category),
                      }"
                    />
                  </div>
                </div>
              </div>
              <span v-else text-xs text-note-sub>本月暂无支出</span>
            </div>

            <div v-if="incomeCategories.length" rounded-2xl bg-note-card shadow-note p-4>
              <div text-sm font-medium text-note mb-3>收入分类</div>
              <div flex flex-col gap-2>
                <div
                  v-for="c in incomeCategories" :key="c.category"
                  flex items-center justify-between text-xs
                >
                  <span flex items-center gap-2 text-note>
                    <span class="ledger-dot" :style="{ background: categoryColor(c.category) }" />
                    {{ c.category }}
                  </span>
                  <span text-note-sub tabular-nums>¥{{ c.amount.toFixed(2) }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- 记一笔悬浮按钮(主流记账应用的主操作入口) -->
        <button class="ledger-fab" type="button" @click="acctDialogRef?.open()">
          <el-icon :size="22"><Plus /></el-icon>
          <span>记一笔</span>
        </button>

        <div mt-4 flex flex-wrap justify-center sm:justify-end>
          <el-pagination
            v-model:current-page="acctPagination.page" v-model:page-size="acctPagination.size"
            :total="acctTotal" layout="total, prev, pager, next"
            @current-change="loadAccount()"
          />
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 博客阅读抽屉 -->
    <el-drawer v-model="blogReaderVisible" size="640px" :with-header="false">
      <div v-if="readingPost" flex flex-col gap-4 p-2>
        <div flex items-center justify-between>
          <el-button link @click="blogReaderVisible = false">
            <el-icon mr-1><ArrowLeft /></el-icon>返回
          </el-button>
          <el-tag v-if="readingPost.is_public" type="success" size="small" effect="plain">已发布</el-tag>
          <el-tag v-else type="info" size="small" effect="plain">草稿</el-tag>
        </div>
        <h1 text-xl font-semibold text-note m-0 leading-snug>{{ readingPost.title }}</h1>
        <div flex flex-wrap items-center gap-2>
          <el-tag v-for="t in readingPost.tags" :key="t" size="small" effect="plain"># {{ t }}</el-tag>
          <span text-xs text-note-sub>{{ formatDate(readingPost.updated_at) }}</span>
        </div>
        <el-divider m-0 />
        <!-- Markdown 渲染(消毒后 v-html) -->
        <div class="markdown-body" v-html="readingPostHtml" />
        <div v-if="blogScope === 'mine'" flex justify-end gap-2 pt-2>
          <el-button
            v-if="readingPost.is_public" link type="warning"
            @click="togglePublish(readingPost); blogReaderVisible = false"
          >
            撤回发布
          </el-button>
          <el-button v-else type="primary" link @click="togglePublish(readingPost); blogReaderVisible = false">
            发布
          </el-button>
        </div>
      </div>
    </el-drawer>

    <!-- 编辑对话框 -->
    <BlogEditDialog ref="blogDialogRef" @saved="loadBlog()" />
    <ScheduleEditDialog ref="schedDialogRef" @saved="loadSchedule()" />
    <AccountEditDialog ref="acctDialogRef" @saved="loadAcctAll()" />
  </div>
</template>

<script setup lang="ts">
import { Plus, Search, ArrowLeft } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { marked } from 'marked'
import InkPageHead from '@/common/components/decor/InkPageHead.vue'
import { sanitizeHtml } from '@/common/utils/sanitize'
import {
  listBlog, deleteBlog, updateBlog, listSchedule, deleteSchedule,
  listAccount, deleteAccount, getAccountSummary,
} from '../api/life'
import type { BlogPost, ScheduleEvent, AccountRecord, AccountSummary } from '../types'
import BlogEditDialog from '../components/BlogEditDialog.vue'
import ScheduleEditDialog from '../components/ScheduleEditDialog.vue'
import AccountEditDialog from '../components/AccountEditDialog.vue'

const activeTab = ref('blog')
const todayStr = new Date().toISOString().slice(0, 10)

const formatDate = (iso: string) => {
  if (!iso) return '-'
  const d = new Date(iso)
  return `${d.getMonth() + 1}月${d.getDate()}日 ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

// ============================== 博客 ==============================
const blogScope = ref<'mine' | 'public'>('mine')
const blogKeyword = ref('')
const blogLoading = ref(false)
const blogPosts = ref<BlogPost[]>([])
const blogTotal = ref(0)
const blogPagination = reactive({ page: 1, size: 12 })
const blogDialogRef = ref<InstanceType<typeof BlogEditDialog>>()

const loadBlog = async (page?: number) => {
  if (page) blogPagination.page = page
  blogLoading.value = true
  try {
    const res = await listBlog({
      page: blogPagination.page,
      size: blogPagination.size,
      scope: blogScope.value,
      keyword: blogKeyword.value.trim() || undefined,
    })
    blogPosts.value = res.items
    blogTotal.value = res.total
  } catch (error) {
    console.error('加载博客失败:', error)
  } finally {
    blogLoading.value = false
  }
}

/** 发布 / 撤回(博客的唯一公开动作, 与"公开开关"不同: 是显式的发布行为) */
const togglePublish = async (post: BlogPost) => {
  const next = !post.is_public
  try {
    await updateBlog(post.id, { is_public: next })
    ElMessage.success(next ? '已发布到公开广场' : '已撤回为草稿')
    await loadBlog()
  } catch (error) {
    console.error('更新发布状态失败:', error)
    ElMessage.error('操作失败')
  }
}

const handleDeleteBlog = async (post: BlogPost) => {
  try {
    await ElMessageBox.confirm(`确定删除文章「${post.title}」吗？`, '删除文章', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteBlog(post.id)
    ElMessage.success('已删除')
    await loadBlog()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

// 阅读抽屉
const blogReaderVisible = ref(false)
const readingPost = ref<BlogPost | null>(null)
const readingPostHtml = computed(() =>
  readingPost.value ? sanitizeHtml(marked.parse(readingPost.value.content_md || '') as string) : ''
)

const openBlogDetail = (post: BlogPost) => {
  readingPost.value = post
  blogReaderVisible.value = true
}

// ============================== 日程 ==============================
const schedLoading = ref(false)
const scheduleEvents = ref<ScheduleEvent[]>([])
const schedCursor = ref(new Date())
const selectedDate = ref(todayStr)
const schedDialogRef = ref<InstanceType<typeof ScheduleEditDialog>>()

const loadSchedule = async () => {
  schedLoading.value = true
  try {
    const res = await listSchedule({ page: 1, size: 300 })
    scheduleEvents.value = res.items
  } catch (error) {
    console.error('加载日程失败:', error)
  } finally {
    schedLoading.value = false
  }
}

// 日历选中日期联动
watch(schedCursor, (d) => {
  if (d instanceof Date && !isNaN(d.getTime())) {
    selectedDate.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }
})

/** 日期 → 事件列表(全天在前, 其余按开始时间) */
const eventsByDate = computed(() => {
  const map = new Map<string, ScheduleEvent[]>()
  for (const ev of scheduleEvents.value) {
    const list = map.get(ev.event_date) ?? []
    list.push(ev)
    map.set(ev.event_date, list)
  }
  for (const list of map.values()) {
    list.sort((a, b) => (a.start_time ?? '').localeCompare(b.start_time ?? ''))
  }
  return map
})

const selectedDayEvents = computed(() => eventsByDate.value.get(selectedDate.value) ?? [])

const selectedDateLabel = computed(() => {
  const d = new Date(`${selectedDate.value}T00:00:00`)
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  return `${d.getMonth() + 1}月${d.getDate()}日 周${weekdays[d.getDay()]}`
})

/** 已过期的日程(当天已结束的时间段)淡显 */
const isPastEvent = (ev: ScheduleEvent) => {
  if (ev.event_date < todayStr) return true
  if (ev.event_date > todayStr || !ev.end_time) return false
  const now = new Date()
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}` > ev.end_time
}

const handleDeleteSchedule = async (ev: ScheduleEvent) => {
  try {
    await ElMessageBox.confirm(`确定删除日程「${ev.title}」吗？`, '删除日程', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteSchedule(ev.id)
    ElMessage.success('已删除')
    await loadSchedule()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

// ============================== 记账 ==============================
const acctLoading = ref(false)
const accountRecords = ref<AccountRecord[]>([])
const acctTotal = ref(0)
const acctPagination = reactive({ page: 1, size: 100 })
const acctDialogRef = ref<InstanceType<typeof AccountEditDialog>>()
const acctMonth = ref(todayStr.slice(0, 7))

const summaryLoading = ref(false)
const summary = ref<AccountSummary | null>(null)

const loadAccount = async (page?: number) => {
  if (page) acctPagination.page = page
  acctLoading.value = true
  try {
    const res = await listAccount({
      page: acctPagination.page,
      size: acctPagination.size,
    })
    accountRecords.value = res.items
    acctTotal.value = res.total
  } catch (error) {
    console.error('加载记账失败:', error)
  } finally {
    acctLoading.value = false
  }
}

const loadSummary = async () => {
  summaryLoading.value = true
  try {
    summary.value = await getAccountSummary(acctMonth.value)
  } catch (error) {
    console.error('加载汇总失败:', error)
  } finally {
    summaryLoading.value = false
  }
}

const loadAcctAll = (page?: number) => {
  loadAccount(page)
  loadSummary()
}

/** 类别配色(与记一笔对话框一致) */
const CATEGORY_COLORS: Record<string, string> = {
  餐饮: '#e8a33d', 交通: '#4a90d9', 购物: '#d9695b', 娱乐: '#9b7bd4',
  居住: '#6faa7e', 医疗: '#5bc0c8', 学习: '#c8923a', 人情: '#d484a0',
  工资: '#3f9e6e', 理财: '#7a9e3f', 副业: '#3f8e9e', 其他: '#9aa3ad',
}
const categoryColor = (c: string) => CATEGORY_COLORS[c] ?? '#9aa3ad'

const expenseCategories = computed(() =>
  (summary.value?.categories ?? []).filter((c) => !c.category.startsWith('收 · '))
)
const incomeCategories = computed(() =>
  (summary.value?.categories ?? [])
    .filter((c) => c.category.startsWith('收 · '))
    .map((c) => ({ category: c.category.replace('收 · ', ''), amount: c.amount }))
)

const pct = (v: number, total: number) => (total > 0 ? Math.max(2, Math.round((v / total) * 100)) : 0)

/** 流水按日分组(后端已按日期倒序) */
const ledgerGroups = computed(() => {
  const weekdays = ['日', '一', '二', '三', '四', '五', '六']
  const groups: { date: string; label: string; dayExpense: number; items: AccountRecord[] }[] = []
  for (const row of accountRecords.value) {
    let g = groups.find((x) => x.date === row.occurred_date)
    if (!g) {
      const d = new Date(`${row.occurred_date}T00:00:00`)
      const isToday = row.occurred_date === todayStr
      g = {
        date: row.occurred_date,
        label: isToday ? '今天' : `${d.getMonth() + 1}月${d.getDate()}日 周${weekdays[d.getDay()]}`,
        dayExpense: 0,
        items: [],
      }
      groups.push(g)
    }
    if (row.kind === 'expense') g.dayExpense += row.amount
    g.items.push(row)
  }
  return groups
})

const handleDeleteAcct = async (row: AccountRecord) => {
  try {
    await ElMessageBox.confirm('确定删除这笔记录吗？', '删除记录', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
    await deleteAccount(row.id)
    ElMessage.success('已删除')
    await loadAcctAll()
  } catch (error) {
    if (error !== 'cancel') console.error('删除失败:', error)
  }
}

// ============================== 初始化与页签懒加载 ==============================
const loadedTabs = new Set<string>(['blog'])

watch(activeTab, (tab) => {
  if (loadedTabs.has(tab)) return
  loadedTabs.add(tab)
  if (tab === 'schedule') loadSchedule()
  if (tab === 'account') loadAcctAll()
})

onMounted(() => {
  loadBlog()
})
</script>

<style scoped>
/* 日历: 紧凑化 + 选中日期水墨高亮 + 日程圆点 */
.life-calendar :deep(.el-calendar) {
  --el-calendar-border: var(--note-soft);
  background: transparent;
}
.life-calendar :deep(.el-calendar__header) {
  padding: 6px 8px 10px;
}
.life-calendar :deep(.el-calendar__title) {
  color: var(--note-text);
  font-weight: 600;
}
.life-calendar :deep(.el-calendar-table) {
  row-gap: 2px;
}
.life-calendar :deep(.el-calendar-table .el-calendar-day) {
  padding: 2px;
  height: 52px;
}
.life-calendar :deep(.el-calendar-table .el-calendar-day:hover) {
  background: transparent;
}
.cal-cell {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  border-radius: 10px;
  font-size: 13px;
  color: var(--note-text);
  cursor: pointer;
  transition: background 0.15s ease;
}
.cal-cell:hover {
  background: var(--note-soft);
}
.cal-cell.is-selected {
  background: var(--note-green);
  color: #fff;
  font-weight: 600;
}
.cal-dots {
  display: flex;
  gap: 2px;
}
.cal-dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--note-green);
}
.cal-cell.is-selected .cal-dot {
  background: #fff;
}
.cal-dot.is-done {
  opacity: 0.35;
}

/* 分类占比条 */
.cat-track {
  height: 6px;
  border-radius: 999px;
  background: var(--note-soft);
  overflow: hidden;
}
.cat-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.3s ease;
}

/* 流水类别圆点 */
.ledger-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

/* 流水行删除按钮: 默认淡显, 悬停行时清晰 */
.ledger-del {
  opacity: 0;
  transition: opacity 0.15s ease;
}
@media (hover: none) {
  .ledger-del {
    opacity: 0.7;
  }
}
div:hover > .ledger-del {
  opacity: 1;
}

/* 记一笔悬浮按钮 */
.ledger-fab {
  position: fixed;
  right: 28px;
  bottom: 36px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 12px 22px;
  border: none;
  border-radius: 999px;
  background: var(--note-green);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 6px 18px rgb(0 0 0 / 0.18);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  z-index: 10;
}
.ledger-fab:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgb(0 0 0 / 0.22);
}

/* 博客正文渲染(阅读抽屉) */
.markdown-body {
  font-size: 14.5px;
  line-height: 1.8;
  color: var(--note-text);
  word-break: break-word;
}
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3) {
  margin: 1.2em 0 0.6em;
  font-weight: 600;
  line-height: 1.4;
}
.markdown-body :deep(p) {
  margin: 0.7em 0;
}
.markdown-body :deep(pre) {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--note-tint);
  overflow-x: auto;
  font-size: 13px;
}
.markdown-body :deep(code) {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 0.92em;
}
.markdown-body :deep(blockquote) {
  margin: 0.8em 0;
  padding: 2px 14px;
  border-left: 3px solid var(--note-soft);
  color: var(--note-sub);
}
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 1.4em;
}
</style>
