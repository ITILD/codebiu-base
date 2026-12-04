<script setup lang="ts">
// 聊天输入区(主流 AI 问答布局): 上方输入框, 下方工具栏
//   桌面: [textarea] / [+ 附件][页面工具栏(智能体/知识库/联网)] ...... [语音切换][发送]
//   手机: 同上, 但隐藏发送按钮(回车发送), 右侧为「语音/键盘」切换
// 语音模式: 输入框替换为麦克风面板(点击开始/停止, 流式 ASR 实时转文字填入输入框)
import {
  Promotion, VideoPause, Plus, Loading, Document, CircleCloseFilled, Microphone,
} from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import type { ChatAttachment } from '@/common/types/chat'
import { useVoiceInput } from '@/common/composables/useVoiceInput'

interface Props {
  /** 输入内容(v-model) */
  modelValue: string
  /** 占位提示 */
  placeholder?: string
  /** 是否正在生成(显示停止按钮) */
  isSending?: boolean
  /** 是否禁用输入 */
  disabled?: boolean
  /** 底部提示文案 */
  hint?: string
  /** 附件列表(输入卡片内渲染状态芯片) */
  attachments?: ChatAttachment[]
  /** 附件文件选择框 accept(如 '.pdf,.png,.md') */
  accept?: string
  /** 附件选择是否禁用 */
  attachmentDisabled?: boolean
  /** 是否启用语音输入(右下角显示 语音/键盘 切换) */
  voiceInput?: boolean
  /** 输入为空时的浅色轮播提示(3 秒一轮渐显渐隐); 传空数组则不显示 */
  tips?: string[]
}

const props = withDefaults(defineProps<Props>(), {
  placeholder: '输入你的问题...',
  isSending: false,
  disabled: false,
  hint: '',
  attachments: () => [],
  accept: '',
  attachmentDisabled: false,
  voiceInput: false,
  tips: () => [],
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'send'): void
  (e: 'stop'): void
  /** 选中文件(页面负责解析与状态回填) */
  (e: 'files-picked', files: File[]): void
  /** 移除附件 */
  (e: 'remove-file', id: string): void
}>()

const canSend = computed(
  () => !!props.modelValue.trim() && !props.isSending && !props.disabled,
)

/** Enter 发送, Shift+Enter 换行(手机软键盘的发送键同样触发 Enter) */
const onKeydown = (e: Event | KeyboardEvent) => {
  const ke = e as KeyboardEvent
  if (ke.key === 'Enter' && !ke.shiftKey && !ke.isComposing) {
    ke.preventDefault()
    if (canSend.value) emit('send')
  }
}

const handleSend = () => {
  if (canSend.value) emit('send')
}

const handleStop = () => emit('stop')

const onInput = (value: string) => emit('update:modelValue', value)

// ===== 附件文件选择 =====
const fileInputRef = ref<HTMLInputElement>()
const pickFiles = () => fileInputRef.value?.click()
const onFilesChange = (e: Event) => {
  const input = e.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  if (files.length) emit('files-picked', files)
  // 重置 value: 同一文件可重复选择
  input.value = ''
}

// ===== 语音输入(流式 ASR): 语音模式下点击麦克风开始/停止, 文本实时填入输入框 =====
let voiceBaseText = ''
const { recording: voiceRecording, start: startVoice, stop: stopVoice } = useVoiceInput({
  // 中间结果: 整体替换当前段(实时观感)
  onPartial: (t) => {
    if (!props.disabled && !props.isSending) emit('update:modelValue', voiceBaseText + t)
  },
  // 定稿文本: 追加到已有内容(多段定稿累加)
  onFinal: (t) => {
    voiceBaseText += t
    if (!props.disabled && !props.isSending) emit('update:modelValue', voiceBaseText)
  },
  onError: (m) => ElMessage.error(m),
})

/** 麦克风点击: 未录音→开始(记录输入框基线文本); 录音中→停止 */
const toggleVoice = () => {
  if (voiceRecording.value) {
    stopVoice()
    return
  }
  if (props.isSending || props.disabled) return
  voiceBaseText = props.modelValue
  startVoice()
}

/** 语音/键盘 模式切换(切换时若在录音先停止) */
const voiceMode = ref(false)
const toggleVoiceMode = () => {
  if (voiceRecording.value) stopVoice()
  voiceMode.value = !voiceMode.value
}

// ===== 浅色轮播提示: 输入为空时每 3 秒切换一条, 渐显渐隐 =====
const tipsList = computed(() => (props.tips ?? []).filter(Boolean))
const tipIndex = ref(0)
const tipVisible = ref(true)
const currentTip = computed(
  () => tipsList.value[tipIndex.value % Math.max(tipsList.value.length, 1)] ?? '',
)
const showTips = computed(
  () =>
    tipsList.value.length > 0 &&
    !props.modelValue &&
    !props.disabled &&
    !voiceMode.value &&
    !voiceRecording.value,
)
/** 轮播提示可见时清空原生 placeholder, 避免两层灰字重叠 */
const effectivePlaceholder = computed(() => (showTips.value ? '' : props.placeholder))

let tipTimer: ReturnType<typeof setInterval> | undefined
let tipFadeTimer: ReturnType<typeof setTimeout> | undefined

const stopTipRotation = () => {
  if (tipTimer) {
    clearInterval(tipTimer)
    tipTimer = undefined
  }
  if (tipFadeTimer) {
    clearTimeout(tipFadeTimer)
    tipFadeTimer = undefined
  }
}

const startTipRotation = () => {
  stopTipRotation()
  if (!tipsList.value.length) return
  tipTimer = setInterval(() => {
    tipVisible.value = false // 渐隐
    tipFadeTimer = setTimeout(() => {
      tipIndex.value = (tipIndex.value + 1) % tipsList.value.length
      tipVisible.value = true // 下一条渐显
    }, 420)
  }, 3000)
}

// 清空输入后立即恢复提示可见(避免刚好停在渐隐阶段)
watch(
  () => props.modelValue,
  (value) => {
    if (!value) tipVisible.value = true
  },
)

// ===== 高度自适应: 手动计算, 不用 EP autosize =====
// autosize 在挂载时测量, 早于 scoped 样式注入(padding 未生效), 会漏算上下 padding 导致空内容就溢出出滚动条
const inputRef = ref<{ textarea?: HTMLTextAreaElement } | null>(null)

const resizeInput = () => {
  const el = inputRef.value?.textarea
  if (!el) return
  // 清除 EP 挂载时(样式注入前)误算的内联 min-height, 交由 CSS 的 1 行高度(42px)兜底
  el.style.minHeight = ''
  // 先归零再读 scrollHeight, 拿到内容真实需要的高度(含 padding)
  el.style.height = 'auto'
  const h = el.scrollHeight
  const maxH = parseFloat(getComputedStyle(el).maxHeight) || 162
  el.style.height = `${h}px`
  // 未到封顶行数时隐藏溢出(防亚像素误差产生幻影滚动条); 封顶后才允许滚动
  el.style.overflowY = h > maxH ? 'auto' : 'hidden'
}

watch(
  () => props.modelValue,
  () => nextTick(resizeInput),
  { immediate: true },
)

/** 手机软键盘回车键显示为"发送" */
const applyEnterHint = () => {
  const el = inputRef.value?.textarea
  if (el) el.setAttribute('enterkeyhint', 'send')
}

onMounted(() => {
  resizeInput()
  applyEnterHint()
  startTipRotation()
  // 尺寸变化时重新评估: 覆盖窗口缩放/样式延迟注入(此时 padding 生效会引起尺寸变化)等场景
  const el = inputRef.value?.textarea
  if (el && typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(resizeInput)
    ro.observe(el)
    // 组件卸载时销毁观察器(防泄漏)
    onUnmounted(() => ro.disconnect())
  }
})
// 语音模式切换回键盘时, 输入框重新渲染后同步高度与回车提示
watch(voiceMode, async (v) => {
  if (v) return
  await nextTick()
  resizeInput()
  applyEnterHint()
})
// 轮播定时器随组件卸载清理
onUnmounted(stopTipRotation)
</script>

<template>
  <div class="cc-card relative rounded-note-lg bg-[var(--el-bg-color,#fff)] shadow-note transition-shadow duration-200 px-2 py-1.5">
    <!-- 附件芯片行(临时文件解析状态) -->
    <div v-if="attachments.length" class="flex flex-wrap gap-1.5 px-1 pb-1.5">
      <span
        v-for="a in attachments" :key="a.id"
        class="cc-att inline-flex items-center gap-1 max-w-[260px] px-2 py-[3px] rounded-note-md bg-note-tint text-[0.72rem] text-note-deep"
        :title="a.status === 'error' ? a.error : a.name"
      >
        <el-icon :size="12" class="shrink-0" :class="{ spinning: a.status === 'parsing' }">
          <Loading v-if="a.status === 'parsing'" />
          <CircleCloseFilled v-else-if="a.status === 'error'" class="text-[var(--note-seal,#ad563e)]" />
          <Document v-else />
        </el-icon>
        <span class="truncate">{{ a.name }}</span>
        <span v-if="a.status === 'parsing'" class="shrink-0 text-note-sub">入库中</span>
        <span v-else-if="a.status === 'error'" class="shrink-0 text-[var(--note-seal,#ad563e)]">失败</span>
        <button
          class="shrink-0 border-none bg-transparent p-0 cursor-pointer text-note-sub hover:text-note"
          title="移除附件" @click="emit('remove-file', a.id)"
        >×</button>
      </span>
    </div>

    <!-- ===== 输入区(键盘模式) / 语音面板(语音模式) ===== -->
    <div v-if="!voiceMode" class="cc-input-wrap relative">
      <el-input
        ref="inputRef"
        :model-value="modelValue"
        type="textarea"
        :rows="1"
        :placeholder="effectivePlaceholder"
        :disabled="disabled"
        resize="none"
        @update:model-value="onInput"
        @keydown="onKeydown"
      />
      <!-- 浅色轮播提示: 单行截断, 3 秒切换一条并渐显渐隐 -->
      <div v-if="showTips" class="cc-tip" :class="{ 'is-hidden': !tipVisible }" aria-hidden="true">
        {{ currentTip }}
      </div>
    </div>

    <div v-else class="cc-voice-panel">
      <button
        class="cc-voice-orb"
        :class="{ recording: voiceRecording }"
        :disabled="isSending || disabled"
        :title="voiceRecording ? '停止录音' : '开始说话'"
        @click="toggleVoice"
      >
        <el-icon :size="26"><Microphone /></el-icon>
      </button>
      <p class="cc-voice-text" :class="{ placeholder: !modelValue }">
        {{ modelValue || (voiceRecording ? '正在聆听，说话即实时转文字…' : '点击麦克风开始说话') }}
      </p>
      <p class="cc-voice-hint">说完后点右侧键盘图标继续编辑，回车发送</p>
    </div>

    <!-- ===== 底部工具栏: 附件 | 页面工具(智能体/知识库/联网) | 语音切换 | 发送 ===== -->
    <div class="cc-bottom flex items-center gap-1">
      <!-- 上传临时文件 -->
      <el-tooltip content="上传文件（自动存入个人问答知识库，解析后参与本次问答检索）" placement="top">
        <button
          class="cc-icon-btn"
          :class="{ 'is-disabled': attachmentDisabled }"
          :disabled="attachmentDisabled"
          @click="pickFiles"
        >
          <el-icon :size="16"><Plus /></el-icon>
        </button>
      </el-tooltip>

      <!-- 页面注入的工具(智能体选择/知识库范围/联网开关) -->
      <div class="cc-toolbar flex items-center gap-1 min-w-0 overflow-x-auto">
        <slot name="toolbar">
          <span v-if="hint" class="text-xs text-note-sub whitespace-nowrap">{{ hint }}</span>
        </slot>
      </div>

      <div class="flex-1" />

      <!-- 语音/键盘 切换 -->
      <el-tooltip
        v-if="voiceInput"
        :content="voiceMode ? '切换为键盘输入' : '切换为语音输入'"
        placement="top"
      >
        <button class="cc-icon-btn" @click="toggleVoiceMode">
          <el-icon v-if="!voiceMode" :size="16"><Microphone /></el-icon>
          <!-- 键盘图标: Element Plus 无内置, 内联 SVG -->
          <svg v-else viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor"
            stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <rect x="2.5" y="6" width="19" height="12" rx="2.5" />
            <path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M6 14h.01M18 14h.01M9 14h6" />
          </svg>
        </button>
      </el-tooltip>

      <!-- 停止生成(生成中) -->
      <el-tooltip v-if="isSending" content="停止生成" placement="top">
        <button class="cc-icon-btn stop" @click="handleStop">
          <el-icon :size="16"><VideoPause /></el-icon>
        </button>
      </el-tooltip>
      <!-- 发送(桌面显示; 手机端隐藏, 由回车发送) -->
      <el-tooltip v-else content="发送（Enter）" placement="top">
        <button
          class="cc-send"
          :class="{ enabled: canSend }"
          :disabled="!canSend"
          title="发送"
          @click="handleSend"
        >
          <el-icon :size="16"><Promotion /></el-icon>
        </button>
      </el-tooltip>
    </div>

    <!-- 隐藏文件选择框(附件) -->
    <input ref="fileInputRef" type="file" class="hidden" multiple :accept="accept" @change="onFilesChange" />
  </div>
</template>

<style scoped>
/* 附件解析中图标旋转(Vue/EP 无内置 spin, 动画保留在 style) */
.cc-att .spinning {
  animation: cc-spin 1s linear infinite;
}

/* 底部工具栏行 */
.cc-bottom {
  margin-top: 2px;
  overflow: hidden; /* 工具项过多时由 .cc-toolbar 内部横滑, 不撑破卡片 */
}

/* 圆形图标按钮(附件/语音切换/停止) */
.cc-icon-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  flex-shrink: 0;
  border: 1px solid transparent;
  border-radius: 999px;
  background: var(--note-tint, #e7f3e9);
  color: var(--note-sub, #6b7f6e);
  cursor: pointer;
  transition: background-color 0.2s, color 0.2s, border-color 0.2s;
}
.cc-icon-btn:hover {
  color: var(--note-green, #2e7c6b);
  border-color: var(--note-border-green, #a9c9b1);
}
.cc-icon-btn.is-disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.cc-icon-btn.stop {
  border-color: var(--note-seal, #ad563e);
  color: var(--note-seal, #ad563e);
}
.cc-icon-btn.stop:hover {
  background: color-mix(in srgb, var(--note-seal, #ad563e) 12%, var(--note-card, #fff));
}

/* 发送按钮(桌面): 可发送时绿底白字 */
.cc-send {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 30px;
  flex-shrink: 0;
  border: none;
  border-radius: 999px;
  background: var(--note-tint, #e7f3e9);
  color: var(--note-sub, #6b7f6e);
  cursor: not-allowed;
  transition: background-color 0.2s, color 0.2s, box-shadow 0.2s;
}
.cc-send.enabled {
  background: var(--note-green, #6cbf8f);
  color: #fff;
  cursor: pointer;
  box-shadow: 0 2px 10px rgba(108, 191, 143, 0.4);
}
.cc-send.enabled:hover {
  opacity: 0.9;
}

/* 语音面板: 麦克风 + 实时转写文本 */
.cc-voice-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 10px 12px 6px;
}
.cc-voice-orb {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 56px;
  height: 56px;
  border: 1px solid var(--note-border-green, #a9c9b1);
  border-radius: 999px;
  background: var(--note-tint, #e7f3e9);
  color: var(--note-green, #2e7c6b);
  cursor: pointer;
  transition: background-color 0.2s, color 0.2s, box-shadow 0.2s;
}
.cc-voice-orb:hover {
  background: var(--el-bg-color, #fff);
}
.cc-voice-orb.recording {
  background: var(--el-color-danger, #f56c6c);
  border-color: var(--el-color-danger, #f56c6c);
  color: #fff;
  animation: cc-voice-pulse 1.4s ease-out infinite;
}
.cc-voice-text {
  margin: 0;
  max-width: 100%;
  font-size: 0.9rem;
  line-height: 1.5;
  color: var(--note-text, #2f3a33);
  text-align: center;
  word-break: break-word;
  max-height: 4.5em;
  overflow-y: auto;
}
.cc-voice-text.placeholder {
  color: var(--note-sub, #6b7f6e);
  opacity: 0.8;
}
.cc-voice-hint {
  margin: 0;
  font-size: 11px;
  color: var(--note-sub, #6b7f6e);
  opacity: 0.7;
}

@keyframes cc-voice-pulse {
  0% { box-shadow: 0 0 0 0 rgba(245, 108, 108, 0.45); }
  70% { box-shadow: 0 0 0 10px rgba(245, 108, 108, 0); }
  100% { box-shadow: 0 0 0 0 rgba(245, 108, 108, 0); }
}

@keyframes cc-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* 聚焦: 光晕环收拢变亮, 提示输入中 */
.cc-card:focus-within {
  box-shadow: 0 0 0 2px var(--note-edge-soft, rgba(46, 124, 107, 0.16)), 0 6px 20px -6px var(--note-glow, rgba(46, 124, 107, 0.16));
}

/* 聚焦时的淡渐变光晕 */
.cc-card::before {
  content: '';
  position: absolute;
  inset: -1px;
  border-radius: inherit;
  pointer-events: none;
  background: linear-gradient(
    120deg,
    rgba(108, 191, 143, 0) 0%,
    rgba(108, 191, 143, 0.1) 25%,
    rgba(160, 214, 183, 0.14) 50%,
    rgba(108, 191, 143, 0.1) 75%,
    rgba(108, 191, 143, 0) 100%
  );
  background-size: 250% 100%;
  opacity: 0;
  transition: opacity 0.5s ease;
  animation: cc-glow-flow 4s linear infinite;
  z-index: 0;
}

.cc-card:focus-within::before {
  opacity: 1;
}

/* 光晕之上内容保持可交互 */
.cc-card > * {
  position: relative;
  z-index: 1;
}

@keyframes cc-glow-flow {
  0% { background-position: 100% 0; }
  100% { background-position: -150% 0; }
}

/* 输入容器占满整行 */
.cc-input-wrap > .el-textarea {
  width: 100%;
}

/* 浅色轮播提示: 覆盖在空输入框上, 单行截断 */
.cc-tip {
  position: absolute;
  left: 12px;
  right: 12px;
  top: 9px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 0.95rem;
  line-height: 24px;
  color: var(--note-sub, #6b7f6e);
  opacity: 0.62;
  pointer-events: none;
  transition: opacity 0.42s ease;
}

.cc-tip.is-hidden {
  opacity: 0;
}

/* textarea 无边框融入卡片; 行高用整数像素, 避免自适应高度出现亚像素溢出 */
.cc-card :deep(.el-textarea__inner) {
  box-shadow: none !important;
  background: transparent;
  padding: 9px 12px;
  font-size: 0.95rem;
  line-height: 24px;
  border-radius: 0.75rem;
  min-height: 42px;
  max-height: 162px;
}

.cc-card :deep(.el-textarea__inner)::placeholder {
  color: var(--note-sub, #6b7f6e);
  opacity: 0.7;
}

/* 页面注入的胶囊选择器(智能体等): 与工具按钮统一风格 */
.cc-toolbar :deep(.el-select) {
  width: 140px;
}
.cc-toolbar :deep(.el-select__wrapper) {
  border-radius: 9999px;
  background: var(--note-tint, #e7f3e9);
  box-shadow: none !important;
  border: 1px solid transparent;
  min-height: 28px;
  padding: 2px 10px;
  font-size: 12px;
  transition: background-color 0.2s, color 0.2s, border-color 0.2s, box-shadow 0.2s;
}
.cc-toolbar :deep(.el-select__wrapper:hover),
.cc-toolbar :deep(.el-select__wrapper.is-focused) {
  border-color: var(--note-border-green, #a9c9b1);
  background: var(--el-bg-color, #fff);
}
.cc-toolbar :deep(.el-select__placeholder) {
  color: var(--note-sub, #6b7f6e);
}
.cc-toolbar :deep(.el-select__selected-item) {
  color: var(--note-green, #6cbf8f);
}
.cc-toolbar :deep(.el-select .el-tag) {
  border-radius: 9999px;
  background: transparent;
  border-color: var(--note-green, #6cbf8f);
  color: var(--note-green, #6cbf8f);
}

/* ---------- 手机端(窄屏): 保留发送按钮(移动键盘回车多为换行), 工具栏可横滑 ---------- */
@media (max-width: 640px) {
  .cc-send {
    display: flex;
    width: 36px;
    height: 32px;
  }
  .cc-toolbar {
    overflow-x: auto;
    scrollbar-width: none;
  }
  .cc-toolbar::-webkit-scrollbar {
    display: none;
  }
  /* 工具项紧凑一点, 保证 智能体/知识库/联网 一行放下 */
  .cc-bottom {
    gap: 4px;
  }
  .cc-icon-btn {
    width: 28px;
    height: 28px;
  }
}
</style>

<style>
/* ---- 全局作用域: 下拉菜单传送至 body, scoped 样式无法命中 ---- */
.cc-mode-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

/* ---- textarea 滚动条(全局作用域) ---- */
.cc-card .el-textarea__inner {
  scrollbar-width: thin;
  scrollbar-color: color-mix(in srgb, var(--note-green, #6cbf8f) 40%, transparent) transparent;
}
.cc-card .el-textarea__inner::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}
.cc-card .el-textarea__inner::-webkit-scrollbar-button {
  display: none;
  width: 0;
  height: 0;
}
.cc-card .el-textarea__inner::-webkit-scrollbar-thumb {
  background: color-mix(in srgb, var(--note-green, #6cbf8f) 25%, transparent);
  border-radius: 9999px;
}
.cc-card .el-textarea__inner::-webkit-scrollbar-thumb:hover {
  background: color-mix(in srgb, var(--note-green, #6cbf8f) 45%, transparent);
}
.cc-card .el-textarea__inner::-webkit-scrollbar-track,
.cc-card .el-textarea__inner::-webkit-scrollbar-corner {
  background: transparent;
}

/* 手机端输入字号 >=16px, 避免 iOS 聚焦时页面自动放大 */
@media (max-width: 640px) {
  .cc-card .el-textarea__inner {
    font-size: 16px;
  }
}
</style>
