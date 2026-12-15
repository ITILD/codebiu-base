<!-- AI 配图 / 改图: 选中文本 → 文生图(在段落下方插入); 选中图片 → 图生图(原地替换) -->
<template>
  <el-dialog
    v-model="visible"
    :title="mode === 'image' ? 'AI 改图' : 'AI 生成配图'"
    width="560px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
    class="blog-ai-image"
    @closed="abortRunning"
  >
    <div v-if="mode === 'image'" flex justify-center mb-3>
      <img v-if="previewSrc" :src="previewSrc" alt="待修改的图片" class="blog-ai-image__preview" />
    </div>
    <div v-else mb-3>
      <div text-xs text-note-sub mb-1>选中的文字</div>
      <div class="blog-ai-image__source">{{ sourceText }}</div>
    </div>
    <el-input
      v-model="prompt"
      type="textarea"
      :rows="4"
      maxlength="2000"
      show-word-limit
      :placeholder="mode === 'image'
        ? '描述要如何修改这张图，例如：改成水彩风格，保留构图'
        : '描述想要的画面(已按选中文本预填，可修改)'"
    />
    <div v-if="running" flex items-center gap-2 mt-3 text-xs text-note-sub>
      <el-icon class="is-loading"><Loading /></el-icon>生成中，通常需要 10~60 秒
    </div>
    <el-alert
      v-if="mode === 'image'" type="info" :closable="false" show-icon mt-3
      title="改图会生成一张新图片替换原图；原图保留在文件库，可用撤销恢复"
    />
    <template #footer>
      <el-button @click="visible = false">{{ running ? '取消生成' : '关闭' }}</el-button>
      <el-button type="primary" :loading="running" :disabled="!prompt.trim()" @click="run">
        {{ running ? '生成中…' : '生成图片' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { generateBlogImage } from '../api/life'
import { resolveImageSrc } from '../utils/blogImage'
import type { BlogAiImageResult } from '../types'

const emit = defineEmits<{
  /** mode=text: 选中文本配图; mode=image: 选中图片改图 */
  generated: [result: BlogAiImageResult, mode: 'text' | 'image']
}>()

/** 预填提示词时选中文本的最大长度(避免整段长文塞进提示词) */
const PROMPT_TEXT_LIMIT = 300

const visible = ref(false)
const running = ref(false)
const mode = ref<'text' | 'image'>('text')
const sourceText = ref('')
const prompt = ref('')
const imageEntryId = ref('')
const previewSrc = ref('')
let controller: AbortController | null = null
/** 对话框关闭(取消生成)后到达的结果不再写回编辑器 */
let resultEmitted = false

const open = async (payload: { mode: 'text'; text: string } | { mode: 'image'; entryId: string; src: string }) => {
  controller?.abort()
  running.value = false
  resultEmitted = false
  mode.value = payload.mode
  if (payload.mode === 'image') {
    sourceText.value = ''
    prompt.value = ''
    imageEntryId.value = payload.entryId
    previewSrc.value = ''
    visible.value = true
    previewSrc.value = await resolveImageSrc(payload.src).catch(() => '')
  } else {
    sourceText.value = payload.text
    prompt.value = payload.text.trim().slice(0, PROMPT_TEXT_LIMIT)
    imageEntryId.value = ''
    previewSrc.value = ''
    visible.value = true
  }
}

const abortRunning = () => {
  if (running.value) {
    controller?.abort()
    running.value = false
    resultEmitted = true
  }
}

const run = async () => {
  const text = prompt.value.trim()
  if (!text) return
  running.value = true
  resultEmitted = false
  controller = new AbortController()
  try {
    const res = await generateBlogImage({
      prompt: text,
      image_entry_id: mode.value === 'image' ? imageEntryId.value : null,
    })
    running.value = false
    if (resultEmitted) return
    emit('generated', res, mode.value)
    visible.value = false
    ElMessage.success(mode.value === 'image' ? '已生成新图片' : '配图已插入')
  } catch (error) {
    running.value = false
    if (controller?.signal.aborted || resultEmitted) return
    console.error('AI 生图失败:', error)
    ElMessage.error('AI 生图失败，请稍后重试')
  }
}

defineExpose({ open })
</script>
