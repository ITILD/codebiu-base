<!-- 选中文本 → AI 优化: 预设/自定义指令 → chat 优化 → 预览后替换选区 / 插入到选区之后 -->
<template>
  <el-dialog
    v-model="visible"
    title="AI 优化选中文本"
    width="640px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
    class="blog-ai-polish"
  >
    <el-form label-position="top">
      <el-form-item label="选中的原文">
        <el-input :model-value="sourceText" type="textarea" :rows="4" readonly resize="none" />
      </el-form-item>
      <el-form-item label="优化指令">
        <el-select
          v-model="instruction"
          class="w-full"
          filterable
          allow-create
          default-first-option
          placeholder="选择预设或输入自定义指令(留空=润色)"
        >
          <el-option v-for="item in PRESETS" :key="item" :label="item" :value="item" />
        </el-select>
      </el-form-item>
      <el-form-item v-if="result" label="优化结果">
        <el-input v-model="result" type="textarea" :rows="8" resize="none" class="font-mono" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button v-if="result" @click="copyResult">复制</el-button>
      <template v-if="result">
        <el-button @click="apply('insert')">在选中文本后插入</el-button>
        <el-button type="primary" @click="apply('replace')">替换选中文本</el-button>
      </template>
      <el-button v-else type="primary" :loading="running" :disabled="!sourceText.trim()" @click="run">
        {{ running ? 'AI 优化中…' : '开始优化' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { polishBlogText } from '../api/life'

const emit = defineEmits<{
  /** mode=replace 替换选区; mode=insert 保留原文并在选区之后插入 */
  apply: [text: string, mode: 'replace' | 'insert']
}>()

/** 与后端默认指令口径一致的常用预设(可自由输入自定义) */
const PRESETS = ['润色', '扩写', '缩写', '更正式', '纠错']

const visible = ref(false)
const running = ref(false)
const sourceText = ref('')
const instruction = ref('')
const result = ref('')

const open = (text: string) => {
  sourceText.value = text
  instruction.value = ''
  result.value = ''
  visible.value = true
}

const run = async () => {
  running.value = true
  try {
    const res = await polishBlogText({ text: sourceText.value, instruction: instruction.value.trim() })
    result.value = res.text
  } catch (error) {
    console.error('AI 优化失败:', error)
    ElMessage.error('AI 优化失败，请稍后重试')
  } finally {
    running.value = false
  }
}

const copyResult = async () => {
  try {
    await navigator.clipboard.writeText(result.value)
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择复制')
  }
}

const apply = (mode: 'replace' | 'insert') => {
  if (!result.value.trim()) return
  emit('apply', result.value, mode)
  visible.value = false
}

defineExpose({ open })
</script>
