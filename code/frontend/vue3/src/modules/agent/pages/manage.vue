<!-- 智能体能力编排: agent / skill / prompt 三类资产统一管理(调用记录/用量/看板见 /agent/monitor) -->
<template>
  <div p-3 md:p-4 w-full flex flex-col gap-3>
    <!-- 水墨页头 -->
    <InkPageHead title="智能体编排" sub="agent · skill · prompt 三类能力资产" seal="编" />

    <el-tabs v-model="activeTab">
      <!-- ============================== 智能体 Agent ============================== -->
      <el-tab-pane label="智能体" name="agent">
        <div flex items-center gap-2 mb-3>
          <span text-xs text-note-sub>
            内置助手不可删除; 自建助手在 AI 助手页即可创建, 此处为全局视图
          </span>
          <div flex-1 />
          <ViewToggle v-model="viewMode" />
          <el-button type="primary" @click="editDialogRef?.open()">
            <el-icon mr-1><Plus /></el-icon>新建助手
          </el-button>
        </div>

        <!-- 卡片视图 -->
        <div
          v-if="viewMode === 'card'"
          v-loading="loading"
          grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3
        >
          <div
            v-for="row in agents" :key="row.id"
            flex flex-col gap-3 p-4 rounded-2xl bg-note-card shadow-note
            hover:shadow-note-hover hover:-translate-y-0.5 note-transition
          >
            <div flex items-center gap-2.5>
              <div w-10 h-10 rounded-xl bg-note-tint flex-center shrink-0>
                <el-icon :size="20" text-note-green><MagicStick /></el-icon>
              </div>
              <div min-w-0 flex-1>
                <div flex items-center gap-1.5>
                  <span v-ellipsis font-medium text-note truncate>{{ row.name }}</span>
                  <el-tag v-if="row.is_builtin" size="small" type="warning" effect="plain">内置</el-tag>
                </div>
                <div text-xs text-note-sub mt-0.5>{{ formatTime(row.updated_at) }}</div>
              </div>
            </div>
            <p v-ellipsis:2 text-sm text-note-sub leading-relaxed line-clamp-2 min-h-10 m-0>
              {{ row.description || '暂无描述' }}
            </p>
            <div flex flex-wrap gap-1 min-h-6>
              <template v-if="row.skills.length">
                <el-tag v-for="s in row.skills.slice(0, 3)" :key="s" size="small" effect="plain">
                  {{ skillName(s) }}
                </el-tag>
                <el-tag v-if="row.skills.length > 3" size="small" effect="plain" type="info">
                  +{{ row.skills.length - 3 }}
                </el-tag>
              </template>
              <span v-else text-xs text-note-sub>纯对话</span>
            </div>
            <div flex items-center justify-between pt-2.5 border-t border-note>
              <el-tag :type="row.is_public ? 'success' : 'info'" size="small" effect="light">
                {{ row.is_public ? '公开' : '私有' }}
              </el-tag>
              <div flex items-center gap-1>
                <el-button link type="success" size="small" @click="goChat(row)">
                  去对话
                </el-button>
                <el-button link type="primary" size="small" @click="editDialogRef?.open(row)">
                  编辑
                </el-button>
                <el-button
                  link type="danger" size="small" :disabled="row.is_builtin"
                  @click="handleDelete(row)"
                >
                  删除
                </el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 列表视图 -->
        <el-table v-else :data="agents" v-loading="loading" stripe w-full>
          <el-table-column prop="name" label="名称" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">
              <span flex items-center gap-1.5>
                {{ row.name }}
                <el-tag v-if="row.is_builtin" size="small" type="warning" effect="plain">内置</el-tag>
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || '-' }}</template>
          </el-table-column>
          <el-table-column label="技能" min-width="180">
            <template #default="{ row }">
              <template v-if="row.skills.length">
                <el-tag
                  v-for="s in row.skills" :key="s"
                  size="small" effect="plain" class="mr-1 mb-1"
                >
                  {{ skillName(s) }}
                </el-tag>
              </template>
              <span v-else text-xs text-note-sub>纯对话</span>
            </template>
          </el-table-column>
          <el-table-column label="公开" min-width="70" align="center">
            <template #default="{ row }">
              <el-tag :type="row.is_public ? 'success' : 'info'" size="small" effect="light">
                {{ row.is_public ? '公开' : '私有' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="owner_user_id" label="创建者" min-width="130" show-overflow-tooltip>
            <template #default="{ row }">
              {{ row.owner_user_id === 'system' ? '系统' : row.owner_user_id }}
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="100" show-overflow-tooltip>
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" min-width="180" align="center">
            <template #default="{ row }">
              <el-button link type="success" size="small" @click="goChat(row)">
                去对话
              </el-button>
              <el-button link type="primary" size="small" @click="editDialogRef?.open(row)">
                编辑
              </el-button>
              <el-button
                link type="danger" size="small" :disabled="row.is_builtin"
                @click="handleDelete(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============================== 技能 Skill ============================== -->
      <el-tab-pane label="技能" name="skill" lazy>
        <!-- 脚本沙箱状态条(FEAT-AICAP-018): 无 agent:skill:read 权限时自动隐藏 -->
        <SandboxStatusPanel />
        <div mb-3 flex flex-wrap items-center gap-2>
          <el-input
            v-model="skillKeyword" clearable class="w-full sm:w-56"
            placeholder="按名称/键/描述搜索" :prefix-icon="Search"
          />
          <el-select v-model="skillCategoryFilter" clearable class="w-32" placeholder="业务分类">
            <el-option v-for="(label, value) in categoryOptions" :key="value" :label="label" :value="value" />
          </el-select>
          <el-select v-model="skillNatureFilter" clearable class="w-32" placeholder="能力来源">
            <el-option v-for="(label, value) in natureOptions" :key="value" :label="label" :value="value" />
          </el-select>
          <span text-xs text-note-sub>共 {{ filteredSkills.length }} 项</span>
          <div flex-1 />
          <el-button v-if="canManageSkill" type="primary" @click="customDialogRef?.open()">
            <el-icon mr-1><Plus /></el-icon>新建自定义 Skill
          </el-button>
        </div>

        <!-- 技能清单(含自定义/外部统一注册后的全局键) -->
        <el-table :data="filteredSkills" v-loading="skillsLoading" stripe w-full>
          <el-table-column type="expand">
            <template #default="{ row }">
              <div px-4 py-2 flex flex-col gap-2>
                <div text-sm text-note whitespace-pre-wrap>{{ row.description || '暂无描述' }}</div>
                <div v-if="row.capabilities.required.length || row.capabilities.optional.length || row.capabilities.alternatives.length" flex flex-wrap gap-1>
                  <el-tag
                    v-for="cap in row.capabilities.required" :key="`r-${cap}`"
                    type="danger" size="small" effect="light"
                  >
                    {{ cap }}
                  </el-tag>
                  <el-tag
                    v-for="cap in row.capabilities.optional" :key="`o-${cap}`"
                    type="warning" size="small" effect="light"
                  >
                    {{ cap }}(可选)
                  </el-tag>
                  <el-tag
                    v-for="(group, gi) in row.capabilities.alternatives" :key="`a-${gi}`"
                    type="info" size="small" effect="light"
                  >
                    {{ group.join(' / ') }}
                  </el-tag>
                </div>
                <div text-xs text-note-sub>
                  执行形态: {{ row.execution.modes.join(' / ') }} · 智能体可调用: {{ row.agent_callable ? '是' : '仅人工' }}
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="名称" min-width="180">
            <template #default="{ row }">
              <div flex flex-col>
                <span flex items-center gap-1.5>
                  {{ row.name }}
                  <el-tag size="small" effect="plain" :type="sourceTagType(row.key)">
                    {{ sourceLabel(row.key) }}
                  </el-tag>
                </span>
                <span text-xs text-note-sub>{{ row.key }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column label="分类" width="80" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ categoryLabel(row.category) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="实现类型" width="96" align="center">
            <template #default="{ row }">
              <el-tag :type="skillTypeTagType(row.skill_type)" size="small">
                {{ skillTypeLabel(row.skill_type) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="能力来源" width="86" align="center">
            <template #default="{ row }">
              <el-tag :type="natureTagType(row.nature)" size="small">
                {{ natureLabel(row.nature) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="version" label="版本" width="64" align="center" />
          <el-table-column label="操作" width="80" align="center">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="debugDrawerRef?.open(row.key)">
                调试
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <!-- 自定义 Skill(草稿/发布/下线) -->
        <div mt-4 mb-2 flex items-center gap-2>
          <span text-sm font-medium>自定义 Skill</span>
          <span text-xs text-note-sub>prompt 型自定义技能, 发布后方可在智能体对话中调用</span>
        </div>
        <el-table :data="customSkills" v-loading="customLoading" stripe w-full>
          <el-table-column label="技能" min-width="180">
            <template #default="{ row }">
              <div flex flex-col>
                <span>{{ row.name }}</span>
                <span text-xs text-note-sub>{{ row.key }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="220" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || '-' }}</template>
          </el-table-column>
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag :type="publishStatusTagType(row.status)" size="small">
                {{ publishStatusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="current_version" label="版本" width="64" align="center" />
          <el-table-column prop="owner_user_id" label="创建者" min-width="120" show-overflow-tooltip />
          <el-table-column v-if="canManageSkill" label="操作" min-width="150" align="center">
            <template #default="{ row }">
              <el-button
                link type="primary" size="small" :disabled="row.status === 'deprecated'"
                @click="customDialogRef?.open(row)"
              >
                编辑
              </el-button>
              <el-button
                link type="success" size="small" :disabled="row.status === 'deprecated'"
                @click="handlePublish(row)"
              >
                发布
              </el-button>
              <el-button
                link type="danger" size="small" :disabled="row.status === 'deprecated'"
                @click="handleDeprecate(row)"
              >
                下线
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ============================== 提示词 Prompt ============================== -->
      <el-tab-pane label="提示词" name="prompt" lazy>
        <div mb-3 flex flex-wrap items-center gap-2>
          <el-radio-group v-model="promptScope" @change="fetchPrompts(1)">
            <el-radio-button value="mine">我的</el-radio-button>
            <el-radio-button value="public">公开</el-radio-button>
          </el-radio-group>
          <el-input
            v-model="promptKeyword" clearable class="w-full sm:w-56"
            placeholder="按名称/描述搜索" :prefix-icon="Search"
            @keyup.enter="fetchPrompts(1)"
          />
          <el-button type="primary" plain @click="fetchPrompts(1)">查询</el-button>
          <div flex-1 />
          <ViewToggle v-model="promptViewMode" />
          <el-button type="primary" @click="promptDialogRef?.open()">
            <el-icon mr-1><Plus /></el-icon>新建提示词
          </el-button>
        </div>

        <!-- 提示词卡片视图 -->
        <div
          v-if="promptViewMode === 'card'"
          v-loading="promptLoading"
          grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3
        >
          <div
            v-for="row in prompts" :key="row.id"
            flex flex-col gap-2.5 p-4 rounded-2xl bg-note-card shadow-note
            hover:shadow-note-hover hover:-translate-y-0.5 note-transition
          >
            <div flex items-center gap-2>
              <span v-ellipsis font-medium text-note truncate>{{ row.name }}</span>
              <el-tag v-if="row.is_builtin" size="small" type="warning" effect="plain">内置</el-tag>
              <div flex-1 />
              <el-tag :type="row.is_public ? 'success' : 'info'" size="small" effect="light">
                {{ row.is_public ? '公开' : '私有' }}
              </el-tag>
            </div>
            <p v-ellipsis:2 text-xs text-note-sub leading-relaxed m-0>
              {{ row.description || '暂无描述' }}
            </p>
            <pre
              v-ellipsis:4 text-xs text-note-sub bg-note-tint rounded-lg p-2.5 m-0
              font-mono whitespace-pre-wrap line-clamp-4 min-h-16
            >{{ row.content }}</pre>
            <div flex items-center justify-between pt-1.5 border-t border-note>
              <span text-xs text-note-sub>{{ formatTime(row.updated_at) }}</span>
              <div flex items-center gap-1>
                <el-button link type="primary" size="small" @click="promptDialogRef?.open(row)">
                  {{ row.is_builtin ? '查看' : '编辑' }}
                </el-button>
                <el-button
                  link type="danger" size="small" :disabled="row.is_builtin"
                  @click="handleDeletePrompt(row)"
                >
                  删除
                </el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 提示词列表视图 -->
        <el-table v-else :data="prompts" v-loading="promptLoading" stripe w-full>
          <el-table-column prop="name" label="名称" min-width="140" show-overflow-tooltip>
            <template #default="{ row }">
              <span flex items-center gap-1.5>
                {{ row.name }}
                <el-tag v-if="row.is_builtin" size="small" type="warning" effect="plain">内置</el-tag>
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="description" label="描述" min-width="160" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || '-' }}</template>
          </el-table-column>
          <el-table-column label="内容预览" min-width="240" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="font-mono text-xs">{{ row.content }}</span>
            </template>
          </el-table-column>
          <el-table-column label="公开" min-width="70" align="center">
            <template #default="{ row }">
              <el-tag :type="row.is_public ? 'success' : 'info'" size="small" effect="light">
                {{ row.is_public ? '公开' : '私有' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" min-width="120" align="center">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click="promptDialogRef?.open(row)">
                {{ row.is_builtin ? '查看' : '编辑' }}
              </el-button>
              <el-button
                link type="danger" size="small" :disabled="row.is_builtin"
                @click="handleDeletePrompt(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>

        <div mt-3 flex flex-wrap justify-center sm:justify-end>
          <el-pagination
            v-model:current-page="promptPagination.page" v-model:page-size="promptPagination.size"
            :total="promptTotal" layout="total, prev, pager, next"
            @current-change="fetchPrompts()"
          />
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 外部能力(Skill Hub + MCP)折叠面板: 收起时不挂载(面板挂载即自加载) -->
    <el-collapse v-model="externalOpen" class="mt-1">
      <el-collapse-item name="external">
        <template #title>
          <span ml-1 flex items-center gap-2>
            <span text-sm font-medium>外部能力</span>
            <span text-xs text-note-sub>Skill Hub 社区包 + MCP 服务器接入</span>
          </span>
        </template>
        <ExternalSkillsPanel v-if="externalOpen.includes('external')" @changed="loadSkills" />
      </el-collapse-item>
    </el-collapse>

    <!-- 新建/编辑对话框 -->
    <AgentEditDialog ref="editDialogRef" @saved="loadAgents" />
    <!-- 技能调试抽屉 -->
    <SkillDebugDrawer ref="debugDrawerRef" :skills="skills" />
    <!-- 自定义 Skill 编辑对话框 -->
    <CustomSkillEditDialog ref="customDialogRef" @saved="loadCustomSkills" />
    <!-- 提示词编辑对话框 -->
    <PromptEditDialog ref="promptDialogRef" @saved="fetchPrompts()" />
  </div>
</template>

<script setup lang="ts">
import { Plus, MagicStick, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import AgentEditDialog from '../components/AgentEditDialog.vue'
import SkillDebugDrawer from '../components/SkillDebugDrawer.vue'
import CustomSkillEditDialog from '../components/CustomSkillEditDialog.vue'
import ExternalSkillsPanel from '../components/ExternalSkillsPanel.vue'
import SandboxStatusPanel from '@/modules/sandbox/components/SandboxStatusPanel.vue'
import PromptEditDialog from '../components/PromptEditDialog.vue'
import ViewToggle from '@/common/components/ViewToggle.vue'
import { listAllAgents, listSkills, deleteAgent, listCustomSkills, publishCustomSkill, deprecateCustomSkill } from '../api/agent'
import { listPrompts, deletePrompt } from '../api/prompt'
import type { AgentInfo, SkillInfo, CustomSkillInfo, PromptInfo } from '../types'
import {
  natureLabel, natureTagType, categoryLabel, publishStatusLabel, publishStatusTagType,
  skillTypeLabel, skillTypeTagType,
} from '../types/labels'
import { usePermission } from '@/common/composables/usePermission'

const route = useRoute()
const router = useRouter()
const { hasPerm } = usePermission()
/** 自定义 Skill 管理按钮权限 */
const canManageSkill = computed(() => hasPerm('agent:skill:update'))

const activeTab = ref('agent')
// 外部能力折叠面板(默认收起, 展开才挂载面板)
const externalOpen = ref<string[]>([])

// ============================== 智能体 ==============================
const loading = ref(false)
const agents = ref<AgentInfo[]>([])
const skills = ref<SkillInfo[]>([])
const editDialogRef = ref<InstanceType<typeof AgentEditDialog>>()

const VIEW_STORAGE_KEY = 'agent:view-mode'
const viewMode = ref<'card' | 'list'>(
  localStorage.getItem(VIEW_STORAGE_KEY) === 'list' ? 'list' : 'card'
)
watch(viewMode, (v) => localStorage.setItem(VIEW_STORAGE_KEY, v))

/** 技能全局键 → 展示名(预构建 Map) */
const skillNameMap = computed(() => {
  const map = new Map<string, string>()
  for (const s of skills.value) map.set(s.key, s.name)
  return map
})
const skillName = (name: string) => skillNameMap.value.get(name) ?? name

const loadAgents = async () => {
  loading.value = true
  try {
    agents.value = await listAllAgents()
  } catch (error) {
    console.error('获取助手列表失败:', error)
  } finally {
    loading.value = false
  }
}

const loadSkills = async () => {
  try {
    skills.value = await listSkills()
  } catch (error) {
    console.error('获取技能清单失败:', error)
  }
}

/** 去对话: 跳到 AI 助手页并预选该智能体(对话页按 ?agent= 切换链路) */
const goChat = (row: AgentInfo) => {
  router.push({ path: '/rag/conversation', query: { agent: row.id } })
}

const handleDelete = async (row: AgentInfo) => {
  try {
    await ElMessageBox.confirm(
      `确定删除助手「${row.name}」吗？已绑定该助手的会话将保留但不可续聊`,
      '删除助手',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    await deleteAgent(row.id)
    ElMessage.success('已删除')
    await loadAgents()
  } catch (error) {
    if (error !== 'cancel') console.error('删除助手失败:', error)
  }
}

// ============================== 技能 ==============================
const skillsLoading = ref(false)
const skillKeyword = ref('')
const skillCategoryFilter = ref('')
const skillNatureFilter = ref('')
const debugDrawerRef = ref<InstanceType<typeof SkillDebugDrawer>>()
const customDialogRef = ref<InstanceType<typeof CustomSkillEditDialog>>()

const categoryOptions: Record<string, string> = {
  ingest: '入库', retrieval: '检索', generation: '生成', governance: '治理', action: '动作',
}
const natureOptions: Record<string, string> = { static: '静态', ai: '模型', hybrid: '混合' }

/** 技能来源徽标(按全局键命名空间) */
const sourceLabel = (key: string): string =>
  key.startsWith('usr.') ? '自定义' : key.startsWith('pack.') ? '社区包' : key.startsWith('mcp.') ? 'MCP' : '内置'
const sourceTagType = (key: string): 'warning' | 'info' | 'success' =>
  key.startsWith('usr.') || key.startsWith('pack.') || key.startsWith('mcp.') ? 'warning' : 'info'

const filteredSkills = computed(() => {
  const kw = skillKeyword.value.trim().toLowerCase()
  return skills.value.filter(s =>
    (!kw || s.name.toLowerCase().includes(kw)
      || s.key.toLowerCase().includes(kw)
      || s.description.toLowerCase().includes(kw))
    && (!skillCategoryFilter.value || s.category === skillCategoryFilter.value)
    && (!skillNatureFilter.value || s.nature === skillNatureFilter.value),
  )
})

const loadSkillList = async () => {
  try {
    skillsLoading.value = true
    skills.value = await listSkills()
  } catch (error) {
    console.error('获取技能清单失败:', error)
  } finally {
    skillsLoading.value = false
  }
}

// 自定义 Skill
const customLoading = ref(false)
const customSkills = ref<CustomSkillInfo[]>([])

const loadCustomSkills = async () => {
  try {
    customLoading.value = true
    customSkills.value = await listCustomSkills()
  } catch (error) {
    console.error('获取自定义 Skill 列表失败:', error)
  } finally {
    customLoading.value = false
  }
}

const handlePublish = async (row: CustomSkillInfo) => {
  try {
    await ElMessageBox.confirm(
      `确定发布「${row.name}」吗？发布后即可在技能清单与智能体对话中调用`,
      '发布自定义 Skill',
      { type: 'info', confirmButtonText: '发布', cancelButtonText: '取消' },
    )
    await publishCustomSkill(row.skill_id)
    ElMessage.success('已发布')
    await loadCustomSkills()
    await loadSkills()
  } catch (error) {
    if (error !== 'cancel') console.error('发布失败:', error)
  }
}

const handleDeprecate = async (row: CustomSkillInfo) => {
  try {
    await ElMessageBox.confirm(
      `确定下线「${row.name}」吗？新调用将被拒绝, 历史调用记录保留可追溯`,
      '下线自定义 Skill',
      { type: 'warning', confirmButtonText: '下线', cancelButtonText: '取消' },
    )
    await deprecateCustomSkill(row.skill_id)
    ElMessage.success('已下线')
    await loadCustomSkills()
    await loadSkills()
  } catch (error) {
    if (error !== 'cancel') console.error('下线失败:', error)
  }
}

// ============================== 提示词 ==============================
const promptScope = ref<'mine' | 'public'>('mine')
const promptKeyword = ref('')
const promptLoading = ref(false)
const prompts = ref<PromptInfo[]>([])
const promptTotal = ref(0)
const promptPagination = reactive({ page: 1, size: 12 })
const promptDialogRef = ref<InstanceType<typeof PromptEditDialog>>()

const PROMPT_VIEW_KEY = 'agent:prompt-view-mode'
const promptViewMode = ref<'card' | 'list'>(
  localStorage.getItem(PROMPT_VIEW_KEY) === 'list' ? 'list' : 'card'
)
watch(promptViewMode, (v) => localStorage.setItem(PROMPT_VIEW_KEY, v))

const fetchPrompts = async (page?: number) => {
  if (page) promptPagination.page = page
  promptLoading.value = true
  try {
    const res = await listPrompts({
      page: promptPagination.page,
      size: promptPagination.size,
      scope: promptScope.value,
      keyword: promptKeyword.value.trim() || undefined,
    })
    prompts.value = res.items
    promptTotal.value = res.total
  } catch (error) {
    console.error('获取提示词列表失败:', error)
  } finally {
    promptLoading.value = false
  }
}

const handleDeletePrompt = async (row: PromptInfo) => {
  try {
    await ElMessageBox.confirm(
      `确定删除提示词「${row.name}」吗？`,
      '删除提示词',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    await deletePrompt(row.id)
    ElMessage.success('已删除')
    await fetchPrompts()
  } catch (error) {
    if (error !== 'cancel') console.error('删除提示词失败:', error)
  }
}

// ============================== 初始化与外部跳转 ==============================
const formatTime = (iso: string) => {
  if (!iso) return '-'
  return new Date(iso).toLocaleString('zh-CN', { hour12: false })
}

watch(activeTab, (tab) => {
  if (tab === 'skill') {
    if (!skills.value.length) loadSkillList()
    if (!customSkills.value.length) loadCustomSkills()
  }
  if (tab === 'prompt' && !prompts.value.length) fetchPrompts()
})

onMounted(async () => {
  loadAgents()
  loadSkills()
  // 外部跳转: /agent/manage?tab=prompt 等
  const tab = String(route.query.tab ?? '')
  if (['agent', 'skill', 'prompt'].includes(tab)) {
    activeTab.value = tab
    if (tab === 'skill') {
      loadSkillList()
      loadCustomSkills()
    }
    if (tab === 'prompt') fetchPrompts()
  }
})
</script>
