<script setup lang="ts">
// 通用聊天消息列表:
// - 用户消息: 右侧苔绿气泡
// - 助手消息: 头像 + 过程区块折叠(ProcessBlock) + 富文本正文(MarkdownContent)
// - 正文尾部: 参考来源引用栏(AnswerSourceBar, 检索引用分组 chips + 详情抽屉)
// - 正文操作: 复制 / 导出 Word / 导出 PDF
// - 智能滚动: 仅当用户接近底部时跟随(阅读历史时不打扰)
import { ref, nextTick, watch } from 'vue'
import { MagicStick, CopyDocument, Promotion, Document, DataLine, Paperclip } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import MarkdownContent from './MarkdownContent.vue'
import ProcessBlock from './ProcessBlock.vue'
import AgentPlanCard from './AgentPlanCard.vue'
import InteractiveCard from './InteractiveCard.vue'
import AnswerSourceBar from './AnswerSourceBar.vue'
import FileDeliverables from './FileDeliverables.vue'
import { copyToClipboard, exportMarkdownToDocx, exportMarkdownToPdf } from '@/common/utils/export'
import { StreamEventType } from '@/common/types/chat'
import type { DisplayMessage } from '@/common/types/chat'
import type { AgentPlanItem, InteractionResponsePayload, SandboxFileInfo } from '@/common/types/agui'

interface Props {
  messages: DisplayMessage[]
  /** 流式接收中的助手消息ID(显示光标与过程区块展开态) */
  streamingMessageId?: string | null
  /** 是否还有更早的消息可加载(触顶时触发 load-more) */
  canLoadMore?: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'copy', text: string): void
  /** 用户响应交互卡片(澄清/知识缺口补充), 由页面回传后端续跑流程 */
  (e: 'interact', messageId: string, payload: InteractionResponsePayload): void
  /** 触顶请求加载更早消息(页面拉取完成后须调用 finishPrepend 锚定视口) */
  (e: 'load-more'): void
}>()

// 滚动容器
const scrollRef = ref<HTMLElement>()

/** 是否接近底部(120px 内) */
const isNearBottom = () => {
  const el = scrollRef.value
  if (!el) return true
  return el.scrollHeight - el.scrollTop - el.clientHeight < 120
}

/** 智能滚动: force 时强制到底, 否则仅当接近底部时跟随 */
const scrollToBottom = (force = false) => {
  nextTick(() => {
    if (!scrollRef.value) return
    if (force || isNearBottom()) scrollRef.value.scrollTop = scrollRef.value.scrollHeight
  })
}

// 消息数量/流式ID变化时尝试跟随滚动
watch(() => props.messages.length, () => scrollToBottom())
watch(
  () => props.streamingMessageId,
  (id) => { if (id) scrollToBottom(true) },
)
// 流式内容增长时跟随(长度签名变化即触发, 避免深度监听);
// 只签最后一条消息(正在流式生成的那条), 避免每个 token 对全部消息做 map+join
watch(
  () => {
    const last = props.messages[props.messages.length - 1]
    return last
      ? `${props.messages.length}:${last.content.length}-${last.blocks?.length ?? 0}-${last.interactions?.length ?? 0}`
      : ''
  },
  () => scrollToBottom(),
)

defineExpose({ scrollToBottom, finishPrepend })

/* ===== 触顶加载更早消息(向上翻页) ===== */
// 触顶时向页面请求上一页(prepend), 页面完成后调 finishPrepend:
// 按 prepend 前后 scrollHeight 差锚定视口, 阅读位置不跳动
let awaitingPrepend = false
let prevScrollHeight = 0

const handleScroll = () => {
  const el = scrollRef.value
  if (!el || awaitingPrepend || !props.canLoadMore) return
  if (el.scrollTop <= 0) {
    awaitingPrepend = true
    prevScrollHeight = el.scrollHeight
    emit('load-more')
  }
}

/** 页面加载请求收尾(含无更多/失败): 锚定视口并复位触顶守卫 */
function finishPrepend() {
  if (scrollRef.value && awaitingPrepend) {
    scrollRef.value.scrollTop = scrollRef.value.scrollHeight - prevScrollHeight
  }
  awaitingPrepend = false
}

/* ===== 消息操作 ===== */
/** 用户消息的临时文件附件名( blocks 中的 temp_file 标记, 实时与历史恢复共用 ) */
const attachmentNames = (msg: DisplayMessage): string[] =>
  (msg.blocks ?? [])
    .filter((b) => b.stream_event_type === StreamEventType.TEMP_FILE)
    .map((b) => b.content)

/** 任务清单项(单例 agent_plan 块, 与过程区块分开渲染) */
const planItems = (msg: DisplayMessage): AgentPlanItem[] => {
  const block = (msg.blocks ?? []).find(
    (b) => b.stream_event_type === StreamEventType.AGENT_PLAN
  )
  return (block?.data?.items as AgentPlanItem[] | undefined) ?? []
}

/** 产物文件(沙箱工作区生成, file_gen 块 data.files; 按路径去重) */
const deliverableFiles = (msg: DisplayMessage): SandboxFileInfo[] => {
  const seen = new Set<string>()
  const files: SandboxFileInfo[] = []
  for (const block of msg.blocks ?? []) {
    if (block.stream_event_type !== StreamEventType.FILE_GEN) continue
    const items = (block.data?.files as SandboxFileInfo[] | undefined) ?? []
    for (const item of items) {
      if (!item?.path || seen.has(item.path)) continue
      seen.add(item.path)
      files.push(item)
    }
  }
  return files
}

/** 过程区块(排除任务清单/产物清单, 它们有专属卡片) */
const processBlocks = (msg: DisplayMessage) =>
  (msg.blocks ?? []).filter(
    (b) =>
      b.stream_event_type !== StreamEventType.AGENT_PLAN &&
      b.stream_event_type !== StreamEventType.FILE_GEN
  )

const handleCopy = async (text: string) => {
  if (await copyToClipboard(text)) {
    ElMessage.success('已复制到剪贴板')
    emit('copy', text)
  } else {
    ElMessage.error('复制失败')
  }
}

/** 导出整条助手消息(markdown)为 Word */
const handleExportWord = async (msg: DisplayMessage) => {
  try {
    await exportMarkdownToDocx(msg.content, `AI回答-${msg.id.slice(0, 8)}`)
    ElMessage.success('Word 已导出')
  } catch (e) {
    ElMessage.error('导出失败: ' + (e instanceof Error ? e.message : '未知错误'))
  }
}

/** 导出整条助手消息(markdown)为 PDF */
const handleExportPdf = async (msg: DisplayMessage) => {
  try {
    await exportMarkdownToPdf(msg.content, `AI回答-${msg.id.slice(0, 8)}`)
    ElMessage.success('PDF 已导出')
  } catch (e) {
    ElMessage.error('导出失败: ' + (e instanceof Error ? e.message : '未知错误'))
  }
}
</script>

<template>
  <div ref="scrollRef" class="h-full overflow-y-auto overscroll-contain" @scroll="handleScroll">
    <div class="max-w-[48rem] mx-auto w-full px-4 pt-[1.2rem] pb-6 flex flex-col gap-[1.4rem]">
      <slot name="empty" v-if="messages.length === 0" />

      <template v-for="msg in messages" :key="msg.id">
        <!-- 用户消息: 附件芯片 + 右侧苔绿气泡(token 统计小字右对齐) -->
        <div v-if="msg.role === 'user'" class="flex flex-col items-end gap-1">
          <div v-if="attachmentNames(msg).length" class="flex flex-wrap justify-end gap-1">
            <span
              v-for="n in attachmentNames(msg)" :key="n"
              class="inline-flex items-center gap-1 max-w-[220px] px-2 py-[3px] rounded-note-md bg-note-tint border border-[color:var(--note-border,#e2e8e3)] text-note-deep text-[0.72rem]"
              :title="`${n}（临时文件，仅作为问答上下文）`"
            >
              <el-icon :size="11" class="shrink-0"><Paperclip /></el-icon>
              <span class="truncate">{{ n }}</span>
            </span>
          </div>
          <div class="max-w-[85%] px-4 py-[0.6rem] rounded-note-lg rounded-br-note-sm bg-note-tint text-note-deep text-[0.9rem] leading-[1.65] whitespace-pre-wrap break-words">{{ msg.content }}</div>
          <span
            v-if="msg.tokenCount != null"
            class="mr-1.5 mt-0.5 text-[0.7rem] text-note-sub select-none"
          >{{ msg.tokenCount }} tokens</span>
        </div>

        <!-- 助手消息: 头像 + 过程区块 + 富文本正文 -->
        <div v-else class="flex gap-3">
          <div class="w-8 h-8 rounded-full bg-note-green text-white flex-center shrink-0 mt-0.5 shadow-[0_2px_8px_rgba(108,191,143,0.35)]">
            <el-icon :size="16"><MagicStick /></el-icon>
          </div>
          <div class="flex-1 min-w-0">
            <!-- 任务清单(五拍协议: 计划—验收—产物链路的第一环) -->
            <AgentPlanCard
              :items="planItems(msg)"
              :streaming="msg.id === streamingMessageId"
            />

            <!-- 过程区块(思考/检索引用溯源, 折叠展示) -->
            <ProcessBlock
              :blocks="processBlocks(msg)"
              :streaming="msg.id === streamingMessageId"
            />

            <!-- 交互卡片(澄清/知识缺口补充, 已响应后收起为紧凑态) -->
            <InteractiveCard
              v-for="ia in msg.interactions ?? []"
              :key="ia.spec.interaction_id"
              :interaction="ia"
              :disabled="msg.id === streamingMessageId"
              @respond="(payload) => emit('interact', msg.id, payload)"
            />

            <!-- 等待首个 token: 思考动画 -->
            <div v-if="!msg.content && msg.id === streamingMessageId" class="cml-thinking flex items-center gap-1 py-2">
              <span class="dot inline-block w-1.5 h-1.5 rounded-full bg-note-green" /><span class="dot inline-block w-1.5 h-1.5 rounded-full bg-note-green" /><span class="dot inline-block w-1.5 h-1.5 rounded-full bg-note-green" />
            </div>

            <!-- 富文本正文(流式生成中显示光标) -->
            <div
              v-if="msg.content"
              class="cml-content"
              :class="{ 'is-streaming': msg.id === streamingMessageId }"
            >
              <MarkdownContent :content="msg.content" :block-id="msg.id" />
            </div>

            <!-- 产物文件下载卡片(沙箱生成的 pptx/docx/xlsx 等) -->
            <FileDeliverables :files="deliverableFiles(msg)" />

            <!-- 参考来源引用栏: 检索引用按来源分组为 chips, 点击查看命中片段详情 -->
            <AnswerSourceBar
              :blocks="msg.blocks ?? []"
              :streaming="msg.id === streamingMessageId"
            />

            <!-- 操作: 复制 / 导出 Word / 导出 PDF / token 统计 -->
            <div
              v-if="msg.content && msg.id !== streamingMessageId"
              class="flex gap-1 mt-2"
            >
              <button class="inline-flex items-center gap-1 px-2 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green" @click="handleCopy(msg.content)">
                <el-icon :size="13"><CopyDocument /></el-icon> 复制
              </button>
              <button class="inline-flex items-center gap-1 px-2 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green" @click="handleExportWord(msg)">
                <el-icon :size="13"><Document /></el-icon> Word
              </button>
              <button class="inline-flex items-center gap-1 px-2 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green" @click="handleExportPdf(msg)">
                <el-icon :size="13"><Promotion /></el-icon> PDF
              </button>
              <!-- 输出 token 统计(仅展示, 不可交互) -->
              <span
                v-if="msg.tokenCount != null"
                class="inline-flex items-center gap-1 px-2 py-1 text-note-sub text-xs select-none"
              >
                <el-icon :size="13"><DataLine /></el-icon> {{ msg.tokenCount }} tokens
              </span>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* 等待首个 token 的思考动画(伪动画 + nth-child 延迟, 保留在 style) */
.cml-thinking .dot {
  animation: cml-bounce 1.2s ease-in-out infinite;
}

.cml-thinking .dot:nth-child(2) { animation-delay: 0.15s; }
.cml-thinking .dot:nth-child(3) { animation-delay: 0.3s; }

@keyframes cml-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
  30% { transform: translateY(-4px); opacity: 1; }
}

/* 流式生成中的光标(伪元素 + 动画, 保留在 style) */
.cml-content.is-streaming::after {
  content: '';
  display: inline-block;
  width: 7px;
  height: 15px;
  margin-left: 2px;
  vertical-align: text-bottom;
  background: var(--note-green, #6cbf8f);
  animation: cml-blink 1s step-end infinite;
}

@keyframes cml-blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}
</style>
