<!-- 智能体运行监测(后台 AI 子页): 调用记录 / 编排 Job / 用量统计 / 运行看板 -->
<template>
  <div p-3 md:p-4 w-full flex flex-col gap-3>
    <!-- 水墨页头 -->
    <InkPageHead title="智能体监测" sub="调用记录、编排运行、用量与北极星看板" seal="测" />

    <el-tabs v-model="activeTab">
      <!-- ============================== 调用记录 ============================== -->
      <el-tab-pane label="调用记录" name="invocations">
        <div mb-3 flex flex-wrap items-center gap-2>
          <el-input
            :model-value="queryParams.skill_key as string" clearable class="w-full sm:w-64"
            placeholder="按技能全局键过滤(如 sys.doc_parse)"
            @update:model-value="(v: string) => (queryParams.skill_key = v)"
            @keyup.enter="handleSearch"
          />
          <el-select
            :model-value="queryParams.status_filter as string" clearable class="w-32"
            placeholder="状态"
            @update:model-value="(v: string) => (queryParams.status_filter = v)"
            @change="handleSearch"
          >
            <el-option v-for="s in statusOptions" :key="s" :label="statusLabel(s)" :value="s" />
          </el-select>
          <el-button type="primary" plain @click="handleSearch">查询</el-button>
          <span flex-1 />
          <span text-xs text-note-sub>本人调用记录(三入口全量可追溯)</span>
        </div>
        <el-table
          :data="tableData" v-loading="loading" stripe w-full
          @row-click="(row: InvocationItem) => invocationDialogRef?.open(row.invocation_id)"
        >
          <el-table-column prop="skill_key" label="技能键" min-width="160" show-overflow-tooltip />
          <el-table-column prop="mode" label="形态" width="80" align="center" />
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="降级" width="70" align="center">
            <template #default="{ row }">
              <el-tag v-if="row.degraded" type="warning" size="small">降级</el-tag>
              <span v-else text-note-sub>-</span>
            </template>
          </el-table-column>
          <el-table-column prop="entry" label="入口" width="80" align="center" />
          <el-table-column label="错误类型" min-width="130" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.error_class" class="text-[var(--el-color-danger)]">{{ row.error_class }}</span>
              <span v-else text-note-sub>-</span>
            </template>
          </el-table-column>
          <el-table-column label="耗时" width="90" align="center">
            <template #default="{ row }">
              {{ row.duration_ms != null ? `${row.duration_ms} ms` : '-' }}
            </template>
          </el-table-column>
          <el-table-column label="时间" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
        </el-table>
        <div mt-3 flex flex-wrap justify-center sm:justify-end>
          <el-pagination v-model:current-page="pagination.page" v-model:page-size="pagination.size"
            :total="total" layout="total, prev, pager, next"
            @size-change="fetchData" @current-change="fetchData" />
        </div>
      </el-tab-pane>

      <!-- ============================== 编排 Job ============================== -->
      <el-tab-pane label="编排 Job" name="jobs" lazy>
        <div mb-3 flex flex-wrap items-center gap-2>
          <el-input
            :model-value="jobRunQueryParams.agent_key as string" clearable class="w-full sm:w-64"
            placeholder="按 job 键过滤(如 sys.ingest_documents)"
            @update:model-value="(v: string) => (jobRunQueryParams.agent_key = v)"
            @keyup.enter="handleJobRunSearch"
          />
          <el-select
            :model-value="jobRunQueryParams.status_filter as string" clearable class="w-32"
            placeholder="状态"
            @update:model-value="(v: string) => (jobRunQueryParams.status_filter = v)"
            @change="handleJobRunSearch"
          >
            <el-option v-for="s in statusOptions" :key="s" :label="statusLabel(s)" :value="s" />
          </el-select>
          <el-button type="primary" plain @click="handleJobRunSearch">查询</el-button>
          <span flex-1 />
          <span text-xs text-note-sub>本人提交的 job 运行; 失败/取消支持断点续跑</span>
        </div>
        <el-table
          :data="jobRunData" v-loading="jobRunLoading" stripe w-full
          @row-click="(row: JobRunListItem) => jobRunDialogRef?.open(row.job_run_id)"
        >
          <el-table-column prop="job_run_id" label="运行ID" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="font-mono text-xs">{{ row.job_run_id }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="agent_key" label="job 键" min-width="160" show-overflow-tooltip />
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag :type="statusTagType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="进度" min-width="110" align="center">
            <template #default="{ row }">
              {{ Math.round(row.progress?.percent ?? 0) }}%
              ({{ row.progress?.processed ?? 0 }}/{{ row.progress?.total ?? 0 }})
            </template>
          </el-table-column>
          <el-table-column label="错误" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">
              <span v-if="row.error" class="text-[var(--el-color-danger)]">{{ row.error }}</span>
              <span v-else text-note-sub>-</span>
            </template>
          </el-table-column>
          <el-table-column prop="entry" label="入口" width="80" align="center" />
          <el-table-column label="创建时间" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="130" align="center">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click.stop="jobRunDialogRef?.open(row.job_run_id)">
                详情
              </el-button>
              <el-button
                v-if="canResumeRun(row)" link type="warning" size="small" :loading="resumingRunId === row.job_run_id"
                @click.stop="handleResumeRun(row)"
              >
                断点续跑
              </el-button>
            </template>
          </el-table-column>
        </el-table>
        <div mt-3 flex flex-wrap justify-center sm:justify-end>
          <el-pagination v-model:current-page="jobRunPagination.page" v-model:page-size="jobRunPagination.size"
            :total="jobRunTotal" layout="total, prev, pager, next"
            @size-change="fetchJobRuns" @current-change="fetchJobRuns" />
        </div>

        <!-- 内置 job Agent 清单 -->
        <div mt-2 mb-2 flex items-center gap-2>
          <span text-sm font-medium>内置 job 定义</span>
          <span text-xs text-note-sub>展开查看步骤声明</span>
        </div>
        <el-table :data="jobs" v-loading="jobsLoading" stripe w-full>
          <el-table-column type="expand">
            <template #default="{ row }">
              <div px-4 py-2>
                <div mb-2 text-xs text-note-sub>
                  步骤声明(when 步骤级准入 / skip_if 展开项过滤 / on_error 失败策略)
                </div>
                <el-table :data="row.steps" border size="small">
                  <el-table-column prop="id" label="步骤ID" min-width="110" show-overflow-tooltip />
                  <el-table-column prop="skill" label="技能键" min-width="150" show-overflow-tooltip />
                  <el-table-column label="展开字段" min-width="110" show-overflow-tooltip>
                    <template #default="{ row: step }">
                      {{ step.fan_out ? `${step.fan_out} (键: ${step.item_key})` : '单项' }}
                    </template>
                  </el-table-column>
                  <el-table-column prop="when" label="when" min-width="140" show-overflow-tooltip>
                    <template #default="{ row: step }">{{ step.when ?? '-' }}</template>
                  </el-table-column>
                  <el-table-column prop="skip_if" label="skip_if" min-width="140" show-overflow-tooltip>
                    <template #default="{ row: step }">{{ step.skip_if ?? '-' }}</template>
                  </el-table-column>
                  <el-table-column prop="on_error" label="失败策略" width="90" align="center" />
                </el-table>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="Job" min-width="200">
            <template #default="{ row }">
              <div flex flex-col>
                <span>{{ row.name }}</span>
                <span text-xs text-note-sub>{{ row.agent_key }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="240" show-overflow-tooltip />
          <el-table-column label="步骤数" width="80" align="center">
            <template #default="{ row }">{{ row.steps.length }}</template>
          </el-table-column>
          <el-table-column label="运行策略" min-width="150">
            <template #default="{ row }">
              <div flex flex-wrap gap-1>
                <el-tag size="small" effect="plain">优先级 {{ String(row.runtime_policy.priority_class ?? '-') }}</el-tag>
                <el-tag size="small" effect="plain">并发 {{ String(row.runtime_policy.max_parallel ?? '-') }}</el-tag>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============================== 用量统计 ============================== -->
      <el-tab-pane label="用量统计" name="usage" lazy>
        <UsageSummaryPanel />
      </el-tab-pane>

      <!-- ============================== 运行看板(北极星) ============================== -->
      <el-tab-pane label="运行看板" name="north-star" lazy>
        <NorthStarPanel />
      </el-tab-pane>
    </el-tabs>

    <!-- 调用记录详情 -->
    <InvocationDetailDialog ref="invocationDialogRef" />
    <!-- job 运行详情(断点续跑) -->
    <JobRunDetailDialog ref="jobRunDialogRef" />
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import {
  listInvocations, listAgentJobs, listJobRuns, resumeJobRun,
} from '../api/agent'
import type {
  InvocationItem, InvocationListParams, AgentJobInfo, JobRunListItem, JobRunListParams,
} from '../types'
import { statusLabel, statusTagType } from '../types/labels'
import { useTableQuery } from '@/common/composables/useTableQuery'
import { usePermission } from '@/common/composables/usePermission'
import InvocationDetailDialog from '../components/InvocationDetailDialog.vue'
import JobRunDetailDialog from '../components/JobRunDetailDialog.vue'
import UsageSummaryPanel from '../components/UsageSummaryPanel.vue'
import NorthStarPanel from '../components/NorthStarPanel.vue'

const route = useRoute()
const { hasPerm } = usePermission()

// ============================== 调用记录 ==============================
const statusOptions = ['pending', 'running', 'succeeded', 'failed', 'cancelled']
const {
  pagination, queryParams, tableData, total, loading, fetchData, handleSearch,
} = useTableQuery<InvocationItem>(
  params => listInvocations(params as InvocationListParams),
  { defaultQuery: { skill_key: '', status_filter: undefined } },
)
const invocationDialogRef = ref<InstanceType<typeof InvocationDetailDialog>>()

const formatTime = (iso: string) => {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN', { hour12: false })
}

// ============================== 编排 Job ==============================
const jobsLoading = ref(false)
const jobs = ref<AgentJobInfo[]>([])
const jobRunDialogRef = ref<InstanceType<typeof JobRunDetailDialog>>()

const loadJobs = async () => {
  try {
    jobsLoading.value = true
    jobs.value = await listAgentJobs()
  } catch (error) {
    console.error('获取 job 清单失败:', error)
  } finally {
    jobsLoading.value = false
  }
}

const {
  pagination: jobRunPagination, queryParams: jobRunQueryParams, tableData: jobRunData,
  total: jobRunTotal, loading: jobRunLoading, fetchData: fetchJobRuns,
  handleSearch: handleJobRunSearch,
} = useTableQuery<JobRunListItem>(
  params => listJobRuns(params as JobRunListParams),
  { defaultQuery: { agent_key: '', status_filter: undefined }, immediate: false },
)

const canResumeRun = (row: JobRunListItem) =>
  (row.status === 'failed' || row.status === 'cancelled') && hasPerm('agent:skill:invoke')

const resumingRunId = ref('')

const handleResumeRun = async (row: JobRunListItem) => {
  try {
    resumingRunId.value = row.job_run_id
    await resumeJobRun(row.job_run_id)
    ElMessage.success('已发起断点续跑')
    await fetchJobRuns()
  } catch (error) {
    console.error('断点续跑失败:', error)
    ElMessage.error(error instanceof Error ? error.message : '断点续跑失败')
  } finally {
    resumingRunId.value = ''
  }
}

// ============================== 页签懒加载与外部跳转 ==============================
const activeTab = ref('invocations')

watch(activeTab, (tab) => {
  if (tab === 'jobs') {
    loadJobs()
    fetchJobRuns()
  }
})

onMounted(() => {
  fetchData()
  // 外部跳转: /agent/monitor?tab=jobs&run={job_run_id}
  const tab = String(route.query.tab ?? '')
  if (['invocations', 'jobs', 'usage', 'north-star'].includes(tab)) {
    activeTab.value = tab
    if (tab === 'jobs') {
      loadJobs()
      fetchJobRuns()
      const runId = String(route.query.run ?? '')
      if (runId) jobRunDialogRef.value?.open(runId)
    }
  }
})
</script>
