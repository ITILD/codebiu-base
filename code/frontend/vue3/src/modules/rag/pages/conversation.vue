<!-- RAG 知识库对话页: 会话侧栏 + 流式问答主区(AG-UI 协议) -->
<template>
  <div flex flex-col h-app w-full bg-note-paper overflow-hidden>
    <div flex flex-1 min-h-0 w-full>
    <!-- 知识库问答: 可收起会话列表 + 居中消息流(过程区块/引用溯源) + 悬浮输入卡 -->
    <!-- 会话列表侧栏(遮罩/分组/搜索/重命名/删除/新建入口内聚于组件; sidebarOpen 经 v-model 共享) -->
    <ConversationSidebar
      v-model:open="sidebarOpen"
      :conversations="conversations"
      :current-id="currentConversationId"
      @select="selectConversation"
      @create="handleCreateConversation"
      @rename="handleRenameConversation"
      @remove="handleDeleteConversation"
    />

    <!-- 右侧聊天区域 -->
    <section flex-1 flex flex-col min-w-0 relative>
      <!-- 顶部栏: 侧栏开关 + 当前会话标题 -->
      <header
        flex flex-col gap-2 px-3 md:px-5 py-2.5
        class="note-edge-b bg-note-soft/70" backdrop-blur
      >
        <div flex items-center gap-2 w-full min-w-0>
          <button
            rounded-full p-2 transition
            :class="sidebarOpen ? 'bg-note-tint text-note-green' : 'text-note hover:bg-note-tint'"
            :title="sidebarOpen ? '收起会话列表' : '展开会话列表'"
            @click="sidebarOpen = !sidebarOpen"
          >
            <el-icon :size="20">
              <Fold v-if="sidebarOpen" />
              <Expand v-else />
            </el-icon>
          </button>
          <h2 v-if="currentConversation" flex-1 min-w-0 truncate text-sm font-medium text-note m-0 flex items-center gap-2>
            <el-tag
              v-if="currentConversation.agent_id"
              size="small" effect="plain" type="success"
              class="shrink-0"
            >
              {{ agentName(currentConversation.agent_id) }}
            </el-tag>
            <span v-ellipsis truncate>{{ currentConversation.title || '新对话' }}</span>
          </h2>
          <span v-else flex-1 min-w-0 text-sm font-medium text-note>{{ t('asst_nav_chat') }}</span>

          <!-- 对话文件: 上传附件 + AI 生成产物(临时工作目录), 支持预览/下载 -->
          <button
            v-if="currentConversationId"
            shrink-0 flex items-center gap-1 rounded-full px-2.5 py-1.5
            border-none bg-transparent text-sm text-note-sub cursor-pointer
            transition hover:bg-note-tint hover:text-note-green
            title="对话文件"
            @click="filesPanelRef?.open()"
          >
            <el-icon :size="16"><Files /></el-icon>
            <span class="hidden sm:inline">文件</span>
          </button>

          <!-- 新建会话: 无边框胶囊按钮, 始终可见(侧栏收起时也能新建); 窄屏只留图标 -->
          <button
            shrink-0 flex items-center gap-1 rounded-full px-2.5 py-1.5
            border-none bg-transparent text-sm text-note-sub cursor-pointer
            transition hover:bg-note-tint hover:text-note-green
            title="新建会话"
            @click="handleCreateConversation"
          >
            <el-icon :size="16"><EditPen /></el-icon>
            <span class="hidden sm:inline">新建会话</span>
          </button>
        </div>
      </header>

      <!-- 对话文件抽屉(上传附件 + AI 生成产物, 支持预览与下载) -->
      <ConversationFilesPanel ref="filesPanelRef" :conversation-id="currentConversationId" />

      <!-- 消息流: 居中阅读宽度(过程区块/引用溯源/交互卡片 + 富文本) -->
      <ChatMessageList
        ref="messageListRef"
        :messages="messages"
        :streaming-message-id="streamingMessageId"
        :can-load-more="hasMoreMessages"
        flex-1
        @interact="handleInteraction"
        @load-more="handleLoadMoreMessages"
      >
        <!-- 空状态: 起名助手直接以对话气泡呈现三步向导; 其他智能体显示问候与建议 -->
        <template #empty>
          <div v-if="isBabyNameAgent" class="w-full max-w-2xl mx-auto px-1 pt-2 pb-4">
            <div class="flex items-start gap-2">
              <div class="w-8 h-8 rounded-full bg-note-tint flex-center shrink-0 mt-0.5">
                <el-icon :size="16" text-note-green><MagicStick /></el-icon>
              </div>
              <div class="min-w-0 flex-1">
                <div class="text-[11px] text-note-sub mb-1">宝宝起名助手</div>
                <div class="rounded-2xl rounded-tl-sm bg-note-card shadow-note px-3 py-2.5">
                  <BabyNameForm
                    v-if="!babyFormClosed"
                    inline
                    @submit="handleBabyNameSubmit"
                    @close="babyFormClosed = true"
                  />
                  <div v-else class="flex flex-col items-start gap-2 py-1">
                    <p class="m-0 text-[13px] leading-relaxed text-note">
                      已收起起名向导。可以重新填写，或直接在下方输入你的问题。
                    </p>
                    <el-button size="small" type="primary" plain @click="babyFormClosed = false">
                      重新填写起名信息
                    </el-button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="min-h-[60%]" flex flex-col items-center justify-center py-8 text-center>
            <div w-16 h-16 rounded-2xl bg-note-tint flex-center shadow-note mb-4>
              <el-icon :size="30" text-note-green><ChatDotRound /></el-icon>
            </div>
            <h2 text-xl font-bold text-note>AI 助手</h2>
            <p mt-1 text-sm text-note-sub>{{ currentAgentMeta.description }}</p>
            <div grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-8 w-full max-w-lg>
              <button
                v-for="s in suggestions" :key="s.label"
                flex items-center gap-3 p-3.5 rounded-xl bg-note-card text-left
                hover:shadow-note hover:-translate-y-0.5 note-transition
                @click="applySuggestion(s.question)"
              >
                <div w-8 h-8 rounded-lg bg-note-tint flex-center shrink-0>
                  <el-icon :size="16" text-note-green><component :is="s.icon" /></el-icon>
                </div>
                <div min-w-0>
                  <div text-sm font-medium text-note>{{ s.label }}</div>
                  <div v-ellipsis text-xs text-note-sub truncate>{{ s.question }}</div>
                </div>
              </button>
            </div>
          </div>
        </template>
      </ChatMessageList>

      <!-- 输入区: 悬浮卡片式输入框(工具栏桌面端与输入同行, 窄屏独占一行避免挤压) -->
      <div class="composer-wrap px-3 md:px-4 pb-3 md:pb-4">
        <div max-w-3xl mx-auto>
          <!-- 禁用知识库时附件不可用(附件需入库才能被检索) -->
          <p
            v-if="isChatModeAgent && kbMode === 'off'"
            class="mb-1.5 px-2 text-[11px] text-note-sub"
          >
            知识库已禁用：附件上传不可用，历史附件也不会被检索
          </p>
          <!-- 起名向导进行中: 关键节点选择期间禁用输入, 保证交互不被打断 -->
          <p
            v-if="babyWizardActive"
            class="mb-1.5 px-2 text-[11px] text-note-sub"
          >
            请先在上方完成起名信息选择；点「跳过，直接在下方输入」即可自由输入
          </p>
          <ChatComposer
            v-model="inputMessage"
            :is-sending="isSending"
            :disabled="isSending || babyWizardActive"
            :attachments="tempAttachments"
            :accept="TEMP_ACCEPT"
            :attachment-disabled="isSending || !isChatModeAgent || kbMode === 'off'"
            :voice-input="true"
            @send="handleSend"
            @stop="handleStop"
            @files-picked="handleFilesPicked"
            @remove-file="removeAttachment"
          >
            <template #toolbar>
              <!-- 智能体: 普通对话页只选快速/思考; 从编排页进入则固定为指定 Agent(不可切换) -->
              <span
                v-if="isAgentLocked"
                class="agent-chip"
                :title="currentAgentMeta.description"
              >
                <el-icon :size="13"><MagicStick /></el-icon>
                <span class="truncate">{{ currentAgentMeta.label }}</span>
              </span>
              <el-select
                v-else
                v-model="selectedAgentId"
                class="kb-select" size="small"
                style="width: 118px"
                :disabled="isSending"
                placeholder="智能体"
                title="选择智能体"
              >
                <el-option
                  v-for="a in chatAgentOptions" :key="a.id"
                  :label="a.label" :value="a.id"
                />
              </el-select>
              <!-- 知识库范围: 自动 / 手动 / 禁用(三态); 仅内置 RAG 对话智能体支持 -->
              <KnowledgeBasePicker
                v-if="isChatModeAgent"
                v-model="selectedProjectIds"
                v-model:mode="kbMode"
                :projects="myProjects"
                :personal-kb="personalKb"
                :disabled="isSending"
              />
              <!-- 联网搜索开关: 仅保留地球图标(最通用的联网标识), 激活态白底描边 -->
              <el-tooltip
                v-if="isChatModeAgent"
                content="开启后回答将结合实时网络搜索结果，并与知识库内容统一精排"
                placement="top"
              >
                <button
                  class="web-btn"
                  :class="{ active: enableWebsearch }"
                  :aria-pressed="enableWebsearch"
                  :disabled="isSending"
                  :title="'联网搜索'"
                  @click="enableWebsearch = !enableWebsearch"
                >
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor"
                    stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <circle cx="12" cy="12" r="10" />
                    <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                    <path d="M2 12h20" />
                  </svg>
                </button>
              </el-tooltip>
            </template>
          </ChatComposer>
          <!-- 输入用量: 已输入 / 对话模型输入上限(仅在输入时显示, 保持界面素净) -->
          <div v-if="chatInputLimit > 0 && inputMessage.trim()" class="mt-1.5 px-2">
            <InputLimitBar
              :used="draftTokenCount ?? estimateTokens(inputMessage)"
              :limit="chatInputLimit"
              label="输入"
            />
          </div>
          <!-- 本轮用量提示: 回答完成后的 token 消耗(费用明细在后台管理-用量统计查看) -->
          <div
            v-if="lastRoundUsage && !isSending"
            class="mt-1.5 px-2 flex flex-wrap items-center gap-x-2 text-xs text-note-sub"
          >
            <span>本轮消耗 {{ lastRoundUsage.total_tokens.toLocaleString('en-US') }} tokens</span>
            <span v-if="lastRoundUsage.model_name">· {{ lastRoundUsage.model_name }}</span>
          </div>
        </div>
      </div>
    </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onUnmounted } from 'vue'
// keep-alive 缓存名单(App.vue include 按组件名匹配):
// 对话页为重状态页(会话列表/流式输出/滚动位置), 缓存后切回免整页重建与重拉
defineOptions({ name: 'RagConversation' })
import {
  Fold, Expand, ChatDotRound,
  EditPen, Document, List, DataAnalysis, MagicStick, Files,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createConversation,
  listAllConversations,
  getConversation,
  updateConversation,
  deleteConversation,
  listConversationMessages,
  sendRagChatAguiStream,
  uploadChatAttachment,
} from '../api/conversation'
import { getRagDocumentIngestProgress } from '../api/document'
import { listMyProjects } from '../api/member'
import { listAgents, getAgentPlan, sendAgentChatAguiStream } from '@/modules/agent/api/agent'
import type { AgentInfo } from '@/modules/agent/types'
import ChatMessageList from '@/common/components/chat/ChatMessageList.vue'
import ChatComposer from '@/common/components/chat/ChatComposer.vue'
import InputLimitBar from '@/modules/ai/components/InputLimitBar.vue'
import { countTokens, getChatInputLimit } from '@/modules/ai/api/chat'
import { estimateTokens } from '@/modules/ai/utils/limits'
import { getLastUsage } from '../api/usage'
import type { LastUsage } from '../types/usage'
import ConversationSidebar from '../components/ConversationSidebar.vue'
import ConversationFilesPanel from '../components/ConversationFilesPanel.vue'
import KnowledgeBasePicker from '../components/KnowledgeBasePicker.vue'
import BabyNameForm from '../components/BabyNameForm.vue'
import { i18n } from '@/common/i18n/language'
import { useAguiMessages } from '@/common/composables/useAguiMessages'
import { StreamEventType } from '@/common/types/chat'
import type { AguiStreamCallbacks } from '@/common/api/aguiStream'
import type { MessageBlock, ChatAttachment } from '@/common/types/chat'
import type {
  InteractionResponsePayload,
  InteractionSpec,
  MessageInteraction,
} from '@/common/types/agui'
import type { Conversation, ChatMessage, MyProject, RagChatRequest } from '../types'

// 三语词条(AI 助手内页导航等)
const { t } = i18n.global

// ===== 会话列表 =====
const conversations = ref<Conversation[]>([])
const currentConversationId = ref<string | null>(null)
// 对话文件抽屉(上传附件 + AI 生成产物)
const filesPanelRef = ref<InstanceType<typeof ConversationFilesPanel> | null>(null)
// 侧栏开关(桌面默认展开, 移动端默认收起为抽屉; 单一状态经 v-model 与侧栏组件共享)
const sidebarOpen = ref(typeof window !== 'undefined' && window.innerWidth >= 768)

// 当前会话信息(顶栏标题展示)
const currentConversation = computed(() =>
  conversations.value.find((c) => c.id === currentConversationId.value),
)

// ===== 知识库关联 =====
const myProjects = ref<MyProject[]>([])
const selectedProjectIds = ref<string[]>([])
/** 个人问答知识库(问答附件入库): 非禁用态固定勾选, 不占用用户显式勾选 */
const personalKb = computed(
  () => myProjects.value.find((p) => p.kb_category === 'temp') ?? null
)
/** 从显式勾选中剔除个人问答知识库(它由固定勾选项代表, 避免重复计数) */
const stripPersonalKb = () => {
  const tempId = personalKb.value?.project_id
  if (!tempId || !selectedProjectIds.value.includes(tempId)) return
  selectedProjectIds.value = selectedProjectIds.value.filter((id) => id !== tempId)
}

// ===== 智能体选择 =====
// builtin_fast/builtin_thinking 走 RAG 固定链路, 其余智能体(含内置起名助手/全能智能体)
// 走 /agent/chat 工具调用链路; 具体执行策略在智能体编排中维护
const AGENT_STORAGE_KEY = 'rag:agent-id'
const CHAT_MODE_AGENT_IDS = ['builtin_fast', 'builtin_thinking']
interface ChatAgentOption { id: string; label: string; description: string }
const CHAT_AGENTS: ChatAgentOption[] = [
  {
    id: 'builtin_fast',
    label: '快速',
    description: '运行时 fast：固定 RAG 检索流程，不进入工具循环，直接作答',
  },
  {
    id: 'builtin_thinking',
    label: '思考',
    description: '运行时 thinking：有界 ReAct 多轮取证与精排融合；强信号自动升级为专家运行时',
  },
]
/** 内置对话智能体 → 默认运行时(动态 Agent 可切换思维流程, 04 §2.3) */
const AGENT_RUNTIME_MAP: Record<string, 'fast' | 'thinking'> = {
  builtin_fast: 'fast',
  builtin_thinking: 'thinking',
}
/** 本轮请求的运行时(自定义 Agent 不指定, 由后端 default_runtime/意图决定) */
const selectedRuntime = computed(() => AGENT_RUNTIME_MAP[selectedAgentId.value])
/** 起名助手静态文案(智能体列表加载完成前兜底, 避免空状态闪回通用描述) */
const BABY_NAME_AGENT_ID = 'baby_name_agent'
const BABY_NAME_META: ChatAgentOption = {
  id: BABY_NAME_AGENT_ID,
  label: '宝宝起名助手',
  description: '对话式收集宝宝信息, 推算五行八字/生肖/三才五格, 生成候选名并评分',
}
const agents = ref<AgentInfo[]>([])
/** 起名信息卡是否被用户主动收起(切换智能体时重置) */
const babyFormClosed = ref(false)
const route = useRoute()
// 智能体预选优先级: 编排页跳转 ?agent= > 上次选择(仅快速/思考) > 快速
const routeAgentId = typeof route.query.agent === 'string' ? route.query.agent : ''
const storedAgentId = localStorage.getItem(AGENT_STORAGE_KEY)
const selectedAgentId = ref(
  routeAgentId
  || (CHAT_AGENTS.some((a) => a.id === storedAgentId) ? (storedAgentId as string) : CHAT_AGENTS[0].id),
)
// 锁定智能体: 仅从智能体编排「去对话」进入(或打开自定义 Agent 的历史会话)时固定, 普通对话页不出现
const lockedAgentId = ref(
  routeAgentId && !CHAT_MODE_AGENT_IDS.includes(routeAgentId) ? routeAgentId : '',
)
const isAgentLocked = computed(() => !!lockedAgentId.value)
// 下拉选项: 普通对话页只提供快速/思考; 自定义 Agent 必须从编排页带 ?agent= 进入并锁定
const chatAgentOptions = computed<ChatAgentOption[]>(() =>
  CHAT_AGENTS.map((a) => ({
    ...a,
    label: agents.value.find((x) => x.id === a.id)?.name || a.label,
  })),
)
/** 当前智能体是否为 RAG 固定链路(快速/思考) */
const isChatModeAgent = computed(() => CHAT_MODE_AGENT_IDS.includes(selectedAgentId.value))
const isBabyNameAgent = computed(() => selectedAgentId.value === BABY_NAME_AGENT_ID)
const currentAgentMeta = computed<ChatAgentOption>(() => {
  const id = selectedAgentId.value
  const hit = chatAgentOptions.value.find((a) => a.id === id)
  if (hit) return hit
  const custom = agents.value.find((x) => x.id === id)
  if (custom) return { id, label: custom.name, description: custom.description || '' }
  return id === BABY_NAME_AGENT_ID ? BABY_NAME_META : { id, label: id, description: '' }
})
const agentName = (id: string) => {
  const hit = chatAgentOptions.value.find((a) => a.id === id)
  if (hit) return hit.label
  const custom = agents.value.find((x) => x.id === id)
  if (custom) return custom.name
  return id === BABY_NAME_AGENT_ID ? BABY_NAME_META.label : id
}

/** 加载可见智能体列表(用于展示库中名称; 失败静默, 使用内置文案兜底) */
const loadAgents = async () => {
  try {
    agents.value = await listAgents()
  } catch (error) {
    console.error('获取智能体列表失败:', error)
  }
}

// 切换智能体: 中止在途流并重载会话列表(不自动打开其他智能体的会话)
// restoringAgent: 选中会话时程序恢复智能体选择, 跳过重载避免覆盖用户点选的会话
let restoringAgent = false
watch(selectedAgentId, (val) => {
  if (val) localStorage.setItem(AGENT_STORAGE_KEY, val)
  babyFormClosed.value = false
  if (restoringAgent) {
    restoringAgent = false
    return
  }
  if (isSending.value) abortActiveStream()
  currentConversationId.value = null
  messages.value = []
  tempAttachments.value = []
  loadConversations(false)
})

// 编排页「去对话」跳转: keep-alive 缓存下路由参数变化也要切换智能体并停在空会话
watch(() => route.query.agent, (val) => {
  const id = typeof val === 'string' ? val : ''
  // 普通入口(无 ?agent=)不锁定; 自定义 Agent 进入后固定, 不提供切换
  lockedAgentId.value = id && !CHAT_MODE_AGENT_IDS.includes(id) ? id : ''
  if (id && id !== selectedAgentId.value) {
    selectedAgentId.value = id
  }
})

// ===== 聊天状态 =====
const messages = ref<ChatMessage[]>([])
// 历史消息分页加载: 首屏取最近一页, 触顶按需向上翻页(长会话避免一次性全量渲染)
const MESSAGE_PAGE_SIZE = 50
const messagePage = ref(1)
const hasMoreMessages = ref(false)
const loadingOlderMessages = ref(false)
const inputMessage = ref('')
// ===== 本轮用量提示(回答完成后查询, 仅展示 token 消耗; 费用明细在后台管理-用量统计) =====
const lastRoundUsage = ref<LastUsage | null>(null)
// ===== 输入 token 用量(后端权威计数 + 模型输入上限) =====
const draftTokenCount = ref<number | null>(null)
const chatInputLimit = ref(0)
let draftCountTimer: ReturnType<typeof setTimeout> | null = null
watch(inputMessage, (val) => {
  if (draftCountTimer) clearTimeout(draftCountTimer)
  if (!val.trim()) {
    draftTokenCount.value = null
    return
  }
  draftCountTimer = setTimeout(async () => {
    try {
      const res = await countTokens([val])
      if (val === inputMessage.value) draftTokenCount.value = res.counts[0] ?? 0
    } catch { /* 统计失败静默, 不影响聊天 */ }
  }, 400)
})
/** 拉取当前对话模型的输入上限(失败保持 0, 即不展示/不拦截) */
const loadChatInputLimit = async () => {
  try {
    const res = await getChatInputLimit()
    chatInputLimit.value = Number(res.limit || 0)
  } catch { /* 上限未知时仅展示后端错误 */ }
}
const isSending = ref(false)
/** 知识库范围(三态): auto=自动匹配有权限的知识库 / manual=仅勾选 / off=禁用 */
type KbMode = 'auto' | 'manual' | 'off'
const kbMode = ref<KbMode>('auto')
/** 实际提交的知识库 ID: 禁用态一律为空; 个人问答知识库由后端在非禁用态自动并入
 *  (前端不放进 project_ids, 避免破坏 auto 模式"自动匹配全部有权限知识库"的语义) */
const effectiveProjectIds = computed(() =>
  kbMode.value === 'off' ? [] : selectedProjectIds.value
)
const enableWebsearch = ref(false)

const streamingMessageId = ref<string | null>(null)
const messageListRef = ref<InstanceType<typeof ChatMessageList>>()

// ===== 附件(上传即入库个人默认临时知识库, 解析完成后问答检索自动命中) =====
const tempAttachments = ref<ChatAttachment[]>([])
// 附件选择框 accept: 与后端知识库白名单一致(版式文档/图片/纯文本)
const TEMP_ACCEPT = '.pdf,.doc,.docx,.ppt,.pptx,.png,.jpg,.jpeg,.txt,.md,.csv,.log,.json'
const TEMP_MAX_FILES = 5
// 附件入库进度轮询间隔与超时(解析→分块→向量化全程, 大文件耗时较长)
const ATTACH_POLL_INTERVAL = 2000
const ATTACH_POLL_TIMEOUT = 5 * 60 * 1000

/** 轮询单个附件入库进度至 completed/failed(超时按失败提示, 可继续发送) */
const pollAttachment = (att: ChatAttachment) => {
  const documentId = att.documentId
  if (!documentId) return
  const startedAt = Date.now()
  const timer = setInterval(async () => {
    try {
      const res = await getRagDocumentIngestProgress(documentId)
      if (res.parse_status === 'completed') {
        att.status = 'ready'
        clearInterval(timer)
      } else if (res.parse_status === 'failed') {
        att.status = 'error'
        att.error = '解析入库失败(可在知识库页查看原因并重试)'
        clearInterval(timer)
        ElMessage.error(`「${att.name}」入库失败`)
      } else if (Date.now() - startedAt > ATTACH_POLL_TIMEOUT) {
        // 超时不再阻塞发送: 附件仍在后台入库, 完成后后续提问即可命中
        att.status = 'ready'
        clearInterval(timer)
        ElMessage.info(`「${att.name}」入库较慢, 已转后台处理`)
      }
    } catch {
      /* 单次轮询失败静默重试 */
    }
  }, ATTACH_POLL_INTERVAL)
}

/** 选中文件 → 逐个上传入库(存入个人默认临时知识库, 后端异步解析) */
const handleFilesPicked = async (files: File[]) => {
  for (const f of files) {
    if (tempAttachments.value.length >= TEMP_MAX_FILES) {
      ElMessage.warning(`单条消息最多 ${TEMP_MAX_FILES} 个附件`)
      break
    }
    const att: ChatAttachment = {
      id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      name: f.name,
      status: 'parsing',
    }
    tempAttachments.value.push(att)
    try {
      const res = await uploadChatAttachment(f)
      att.documentId = res.id
      // 同名附件入库会自动加序号, 芯片展示落库名, 便于与引用来源对齐
      if (res.name) att.name = res.name
      if (res.parse_task_warning) ElMessage.warning(res.parse_task_warning)
      // 首次上传会自动创建个人问答知识库, 刷新列表使其在选择器中固定勾选展示
      if (!personalKb.value) void loadMyProjects()
      pollAttachment(att)
    } catch (e) {
      att.status = 'error'
      att.error = e instanceof Error ? e.message : '上传失败'
      ElMessage.error(`「${f.name}」上传失败: ${att.error}`)
    }
  }
}

const removeAttachment = (id: string) => {
  tempAttachments.value = tempAttachments.value.filter((a) => a.id !== id)
}

// 停止生成(中止 SSE)
let abortController: AbortController | null = null
let stopRequested = false
// 流会话序号: 切换会话/卸载使旧流收尾失效, 防止旧流 finishStream 重置新流的全局发送状态
let streamSeq = 0

/** 中止进行中的流(切换会话/离开页面共用) */
const abortActiveStream = () => {
  streamSeq++ // 旧流 finishStream 检测序号不符即跳过状态重置
  stopRequested = true
  abortController?.abort()
  abortController = null
}

// 组件卸载时中止流(防后台连接与事件写入已卸载组件状态)
onUnmounted(abortActiveStream)

// 空状态建议问题(点击即发送); 起名助手使用独立的对话向导, 不展示这里的建议
const suggestions = [
  { label: '提炼要点', question: '这份文档的核心观点是什么？', icon: markRaw(Document) },
  { label: '总结归纳', question: '帮我总结知识库中的关键信息', icon: markRaw(List) },
  { label: '撰写文稿', question: '根据知识库资料写一份会议纪要', icon: markRaw(EditPen) },
  { label: '对比分析', question: '对比文档中提到的几种方案优劣', icon: markRaw(DataAnalysis) },
]

// 起名信息卡: 仅选中起名助手且会话为空时展示(收起后保留重开入口)
/** 起名向导进行中(空会话 + 未收起): 关键节点选择期间禁用输入框, 保证交互完整 */
const babyWizardActive = computed(() =>
  isBabyNameAgent.value && !messages.value.length && !isSending.value && !babyFormClosed.value,
)
/** 信息卡提交: 拼装好的结构化消息走正常发送链路(与手打消息等价) */
const handleBabyNameSubmit = (message: string) => {
  if (isSending.value || !message.trim()) return
  inputMessage.value = message
  handleSend()
}

// 会话分组/搜索展示逻辑已拆至 ConversationSidebar

// ===== 数据加载 =====
// 我可访问的知识库项目
const loadMyProjects = async () => {
  try {
    const res = await listMyProjects({ page: 1, size: 200 })
    myProjects.value = res.items
    // 个人问答知识库由选择器固定勾选展示, 不进入用户显式勾选集合
    stripPersonalKb()
  } catch (error) {
    console.error('获取知识库列表失败:', error)
  }
}

// 会话列表(默认选中最近一个; 会话均由智能体驱动, 统一展示全部范围)
// autoSelect=false: 从编排页跳转/切换智能体时停留在空会话, 不打开其他智能体的历史会话
// 默认只自动恢复快速/思考会话, 自定义 Agent 的会话必须由用户从侧栏点开(从而锁定该 Agent)
const loadConversations = async (autoSelect = true) => {
  try {
    const res = await listAllConversations({ page: 1, size: 100 })
    conversations.value = res.items
    if (autoSelect && !currentConversationId.value && conversations.value.length > 0) {
      const pick = conversations.value.find(
        (c) => !c.agent_id || CHAT_MODE_AGENT_IDS.includes(c.agent_id),
      )
      if (pick) await selectConversation(pick.id)
    }
  } catch (error) {
    console.error('获取对话列表失败:', error)
  }
}

/** 历史消息 blocks 归一化: 后端存 {node_name, stream_event_type, content, data},
 * 补齐 id/type; interaction 块(data 为 InteractionSpec)重建为交互卡片(只读紧凑态) */
const normalizeBlocks = (
  msg: ChatMessage
): { blocks: MessageBlock[]; interactions: MessageInteraction[] } => {
  const blocks: MessageBlock[] = []
  const interactions: MessageInteraction[] = []
  ;(msg.blocks ?? []).forEach((blk, i) => {
    if (blk.stream_event_type === StreamEventType.INTERACTION && blk.data) {
      interactions.push({
        spec: blk.data as unknown as InteractionSpec,
        responded: true,
        response: null,
      })
      return
    }
    if (!blk.content) return
    blocks.push({
      id: blk.id ?? `hist-${msg.id}-${i}`,
      node_name: blk.node_name ?? '',
      type: 'process',
      content: blk.content ?? '',
      stream_event_type: blk.stream_event_type,
      data: blk.data ?? null,
    })
  })
  return { blocks, interactions }
}

/** 历史消息归一化(desc 接口返回最新在前, 反转回时间正序展示, blocks 归一化 + 交互卡片重建) */
const normalizeHistoryMessages = (items: ChatMessage[]): ChatMessage[] =>
  [...items].reverse().map((msg) => {
    if (msg.role !== 'assistant') return msg
    const { blocks, interactions } = normalizeBlocks(msg)
    return { ...msg, blocks, interactions: interactions.length ? interactions : null }
  })

// ===== 会话操作 =====
const handleCreateConversation = async () => {
  try {
    // 新会话重新展开起名向导(用户此前可能点过跳过)
    babyFormClosed.value = false
    const id = await createConversation({
      title: '新对话',
      project_ids: selectedProjectIds.value,
      agent_id: selectedAgentId.value,
    })
    await loadConversations()
    await selectConversation(id)
    ElMessage.success('对话已创建')
  } catch (error) {
    console.error('创建对话失败:', error)
    ElMessage.error('创建对话失败')
  }
}

// 选中会话并加载历史消息(桌面保持侧栏展开, 仅移动端抽屉自动收起; 恢复关联知识库/助手与过程区块)
const selectConversation = async (conversationId: string) => {
  // 中止进行中的流(旧流收尾经序号检测失效, 不污染新会话的全局发送状态)
  if (currentConversationId.value !== conversationId) abortActiveStream()
  // 移动端侧栏为遮罩抽屉, 选中后收起露出消息区; 桌面常驻侧栏不收起
  if (window.innerWidth < 768) sidebarOpen.value = false
  currentConversationId.value = conversationId
  filesPanelRef.value?.refreshIfOpen() // 抽屉打开时切会话同步刷新文件列表
  messages.value = []
  lastRoundUsage.value = null // 切换会话清空上一会话的本轮用量提示
  tempAttachments.value = [] // 切换会话清空未发送的附件(附件仅作用于当前会话)
  try {
    // 会话详情与历史消息为独立请求, 并行拉取(串行等待会叠加白屏时间);
    // 首屏只取最近一页, 更早历史触顶按需加载(避免长会话一次性 200 条全量渲染)
    const [conv, res] = await Promise.all([
      getConversation(conversationId),
      listConversationMessages(conversationId, {
        page: 1,
        size: MESSAGE_PAGE_SIZE,
      }),
    ])
    // 恢复会话绑定的智能体(任意已注册智能体; 无绑定则沿用当前选择)
    // 自定义 Agent 的历史会话同样锁定, 避免下拉切到快速/思考导致会话与运行链路不一致
    const convAgentId = conv?.agent_id ?? ''
    if (convAgentId) {
      lockedAgentId.value = CHAT_MODE_AGENT_IDS.includes(convAgentId) ? '' : convAgentId
      if (convAgentId !== selectedAgentId.value) {
        restoringAgent = true
        selectedAgentId.value = convAgentId
      }
    }
    if (conv?.project_ids?.length) {
      selectedProjectIds.value = conv.project_ids
      stripPersonalKb()
    }
    // 历史消息(desc 接口 page=1 即最近 N 条, 反转回正序展示; blocks 归一化 + 交互卡片重建)
    messagePage.value = 1
    hasMoreMessages.value = res.total > MESSAGE_PAGE_SIZE
    messages.value = normalizeHistoryMessages(res.items)
    messageListRef.value?.scrollToBottom(true)
  } catch (error) {
    console.error('加载对话失败:', error)
  }
}

/** 触顶加载更早的历史消息(desc 接口取上一页(更早的 N 条), 正序 prepend; 视口位置由列表组件锚定) */
const handleLoadMoreMessages = async () => {
  const conversationId = currentConversationId.value
  if (!conversationId || loadingOlderMessages.value || !hasMoreMessages.value) {
    messageListRef.value?.finishPrepend()
    return
  }
  loadingOlderMessages.value = true
  try {
    const res = await listConversationMessages(conversationId, {
      page: messagePage.value + 1,
      size: MESSAGE_PAGE_SIZE,
    })
    // 会话已在请求期间被切换: 丢弃本次结果
    if (currentConversationId.value !== conversationId) return
    messagePage.value += 1
    hasMoreMessages.value = messagePage.value * MESSAGE_PAGE_SIZE < res.total
    messages.value = [...normalizeHistoryMessages(res.items), ...messages.value]
  } catch (error) {
    console.error('加载更早消息失败:', error)
  } finally {
    messageListRef.value?.finishPrepend()
    loadingOlderMessages.value = false
  }
}

// 知识库关联在发送请求时携带(即时反馈见 ChatComposer 工具栏)

/** 重命名会话(弹窗输入新标题; 触发入口在 ConversationSidebar) */
const handleRenameConversation = async (conv: Conversation) => {
  try {
    const { value } = await ElMessageBox.prompt('请输入新的对话标题', '重命名对话', {
      confirmButtonText: '保存',
      cancelButtonText: '取消',
      inputValue: conv.title || '',
      inputPattern: /\S+/,
      inputErrorMessage: '标题不能为空',
    })
    await updateConversation(conv.id, { title: value.trim() })
    conv.title = value.trim()
    ElMessage.success('已重命名')
  } catch {
    // 用户取消
  }
}

const handleDeleteConversation = async (conv: Conversation) => {
  try {
    await ElMessageBox.confirm(
      `确定删除对话"${conv.title || '新对话'}"吗？`,
      '删除对话',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    await deleteConversation(conv.id)
    if (currentConversationId.value === conv.id) {
      currentConversationId.value = null
      messages.value = []
    }
    await loadConversations()
    ElMessage.success('删除成功')
  } catch (error) {
    console.log('取消删除或删除失败:', error)
  }
}

// 点击建议问题直接发送
const applySuggestion = (question: string) => {
  inputMessage.value = question
  handleSend()
}

// ===== 发送/停止(AG-UI 协议) =====
// AG-UI 事件聚合器: 流式期间把事件聚合为 content/blocks/interactions
const {
  message: aguiMessage,
  applyEvent: applyAguiEvent,
  reset: resetAguiMessage,
} = useAguiMessages()

/** 交互响应在用户侧的展示文案(与后端可读兜底一致, 历史与实时观感统一) */
const interactionDisplayText = (payload: InteractionResponsePayload): string => {
  if (payload.value) return payload.value
  if (payload.action === 'skip') return '（跳过补充，请基于现有信息回答）'
  if (payload.action === 'answer_directly')
    return '（无需知识库，请直接用你的知识回答我的上一个问题）'
  if (payload.action === 'rephrase') return '请基于知识库重新检索并回答我之前的问题'
  return '（补充信息）'
}

/** 断线兜底: 以 agent_plan_item 投影覆盖实时清单(投影优先, REQ-002 §6.3) */
const syncPlanFromProjection = async (msg: ChatMessage) => {
  const blocks = msg.blocks ?? []
  const block = blocks.find((b) => b.stream_event_type === StreamEventType.AGENT_PLAN)
  const runId = String(block?.data?.run_id ?? '')
  if (!block || !runId) return
  try {
    const items = await getAgentPlan(runId)
    block.data = {
      ...(block.data ?? {}),
      items: items.map((it) => ({ ...it, id: it.item_id })),
    }
    // 触发列表重渲染(块对象为引用, 需替换数组引用)
    msg.blocks = [...blocks]
  } catch {
    // 兜底失败不打扰用户: 已有实时清单仍然可用
  }
}

/** 发起一次 AG-UI 流式请求(普通提问 / 交互响应续跑共用)
 * userBlocks: 用户消息附件标记(temp_file 块, 气泡上方渲染附件芯片, 历史恢复同样生效) */
const startStream = async (
  request: RagChatRequest,
  userDisplay: string,
  userBlocks?: MessageBlock[] | null,
) => {
  if (!currentConversationId.value || isSending.value) return

  const mySeq = ++streamSeq // 本流序号(收尾时校验, 防旧流重置新流状态)

  // 用户消息(交互响应时为可读兜底文案)
  messages.value.push({
    id: `local-${Date.now()}`,
    conversation_id: currentConversationId.value,
    role: 'user',
    content: userDisplay,
    created_at: new Date().toISOString(),
    blocks: userBlocks ?? null,
  })

  // 助手消息占位(流式填充正文/过程区块/交互卡片)
  const assistantMsg: ChatMessage = reactive({
    id: `local-${Date.now() + 1}`,
    conversation_id: currentConversationId.value,
    role: 'assistant',
    content: '',
    created_at: new Date().toISOString(),
    blocks: [],
    interactions: [],
  })
  messages.value.push(assistantMsg)
  streamingMessageId.value = assistantMsg.id
  isSending.value = true
  stopRequested = false
  abortController = null
  resetAguiMessage()

  // AG-UI 事件回调组(助手/知识库两条链路共用: 聚合 → 同步到助手占位消息)
  const streamCallbacks: AguiStreamCallbacks = {
    onEvent: (event) => {
      applyAguiEvent(event)
      assistantMsg.content = aguiMessage.content
      assistantMsg.blocks = aguiMessage.blocks
      assistantMsg.interactions = aguiMessage.interactions
    },
    onError: (error: string) => {
      if (!stopRequested) assistantMsg.content += `\n\n> [错误] ${error}`
      void syncPlanFromProjection(assistantMsg)
    },
    onComplete: () => {
      loadConversations()
      // 首次问答后后端异步生成标题, 延迟再刷新一次让侧栏标题跟进
      if (messages.value.length === 2) window.setTimeout(loadConversations, 3000)
    },
    onController: (controller: AbortController) => {
      abortController = controller
    },
  }

  // 结束收尾(幂等; 序号不符说明已被切换会话/新流接管, 跳过全局状态重置)
  const finishStream = () => {
    if (mySeq !== streamSeq) return
    streamingMessageId.value = null
    isSending.value = false
    // 空回复兜底提示(交互-only run 有交互卡片, 不算空回复)
    if (
      !assistantMsg.content &&
      !(assistantMsg.blocks?.length) &&
      !(assistantMsg.interactions?.length)
    ) {
      assistantMsg.content = stopRequested ? '（已停止生成）' : '（未收到回复，请重试）'
    }
    // 本轮用量提示: 后端在流结束后旁路落库, 延迟查询避免读到旧记录
    if (assistantMsg.content && currentConversationId.value && !stopRequested) {
      lastRoundUsage.value = null
      window.setTimeout(() => {
        getLastUsage(currentConversationId.value!)
          .then((u) => {
            if (mySeq === streamSeq && u) lastRoundUsage.value = u
          })
          .catch(() => { /* 用量提示失败静默, 不影响聊天 */ })
      }, 1500)
    }
    messageListRef.value?.scrollToBottom(true)
    // 本轮可能生成/修改了文件: 抽屉打开时静默刷新对话文件列表
    filesPanelRef.value?.refreshIfOpen()
  }

  try {
    if (isChatModeAgent.value) {
      // 快速=固定 RAG / 思考=ReAct, 走知识库问答链路
      await sendRagChatAguiStream(currentConversationId.value, request, streamCallbacks)
    } else {
      // 其余智能体走 /agent/chat 工具调用链路; 交互响应以可读文本续发
      await sendAgentChatAguiStream(
        currentConversationId.value,
        {
          message: request.message || userDisplay,
          agent_id: selectedAgentId.value,
          runtime: selectedRuntime.value,
        },
        streamCallbacks,
      )
    }
  } catch {
    if (!stopRequested) assistantMsg.content += '\n\n> [发送失败，请重试]'
  } finally {
    finishStream()
  }
}

// 发送消息(流式接收; 无会话时自动创建)
const handleSend = async () => {
  const message = inputMessage.value.trim()
  if (!message || isSending.value) return
  if (tempAttachments.value.some((a) => a.status === 'parsing')) {
    ElMessage.warning('附件入库中，请稍候再发送')
    return
  }
  // 输入上限前置拦截: 超出对话模型 input_tokens 时不发送
  if (chatInputLimit.value > 0 && estimateTokens(message) > chatInputLimit.value) {
    ElMessage.warning(
      `输入超出模型上下文限制(上限 ${chatInputLimit.value.toLocaleString('en-US')} tokens), 请精简内容后重试`
    )
    return
  }
  // 携带已上传附件的文件名(附件已入库临时知识库, 发送即消费; 检索由后端自动并入)
  const readyFiles = tempAttachments.value.filter((a) => a.status === 'ready')
  const attachBlocks: MessageBlock[] | null = readyFiles.length
    ? readyFiles.map((a) => ({
        id: `blk-${a.id}`,
        node_name: '',
        type: 'process',
        content: a.name,
        stream_event_type: StreamEventType.TEMP_FILE,
        data: null,
      }))
    : null

  // 无会话时自动创建(标题取首条消息; 助手模式会话绑定 agent_id), 现代聊天交互: 直接输入即可开始
  if (!currentConversationId.value) {
    try {
      const id = await createConversation({
        title: message.slice(0, 20),
        project_ids: effectiveProjectIds.value,
        agent_id: selectedAgentId.value,
      })
      currentConversationId.value = id
      loadConversations()
    } catch (error) {
      console.error('创建对话失败:', error)
      ElMessage.error('创建对话失败')
      return
    }
  }

  inputMessage.value = ''
  tempAttachments.value = []
  await startStream(
    {
      message,
      agent_id: selectedAgentId.value,
      runtime: selectedRuntime.value,
      project_ids: effectiveProjectIds.value,
      kb_mode: kbMode.value,
      enable_websearch: enableWebsearch.value,
      attachments: readyFiles.map((a) => a.name),
    },
    message,
    attachBlocks,
  )
}

/** 交互卡片响应回传(伪中断续跑): 标记已响应后以 interaction_response 发起流 */
const handleInteraction = (messageId: string, payload: InteractionResponsePayload) => {
  if (isSending.value) return
  const msg = messages.value.find((m) => m.id === messageId)
  const ia = msg?.interactions?.find(
    (i) => i.spec.interaction_id === payload.interaction_id,
  )
  if (!ia || ia.responded) return
  ia.responded = true
  ia.response = payload
  startStream(
    { message: '', interaction_response: { ...payload } },
    interactionDisplayText(payload),
  )
}

// 停止生成(中止 SSE 请求)
const handleStop = () => {
  stopRequested = true
  abortController?.abort()
}

onMounted(() => {
  loadMyProjects()
  loadAgents()
  // 从编排页带 ?agent= 进入时停在空会话(展示该智能体的引导态/起名信息卡)
  loadConversations(!routeAgentId)
  loadChatInputLimit()
})
</script>

<style scoped>
/* 联网搜索图标按钮: 28px 圆形, 激活态白底描边 */
.web-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: 9999px;
  border: 1px solid transparent;
  background: var(--note-tint, #e7f3e9);
  color: var(--note-sub, #6b7f6e);
  cursor: pointer;
  transition:
    background-color 0.2s,
    color 0.2s,
    border-color 0.2s,
    box-shadow 0.2s;
}

.web-btn:hover {
  color: var(--note, #37503c);
}

.web-btn.active {
  background: var(--el-bg-color, #fff);
  border-color: var(--note-green, #6cbf8f);
  color: var(--note-green, #6cbf8f);
}

/* 锁定智能体: 从编排页进入时以只读胶囊展示, 不提供切换 */
.agent-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  max-width: 150px;
  padding: 4px 10px;
  border-radius: 9999px;
  background: var(--note-tint, #e7f3e9);
  color: var(--note-green-deep, #3f7a52);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
}

/* 手机浏览器: 输入区避让底部安全区(iPhone 手势条), 防止被遮挡 */
@media (max-width: 640px) {
  .composer-wrap {
    padding-bottom: calc(0.75rem + var(--note-safe-b, 0px));
  }
}
</style>
