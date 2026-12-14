<script setup lang="ts">
// 对话文件行: 文件信息 + 预览/下载操作(供 ConversationFilesPanel 复用)
import { Download, Document, View } from '@element-plus/icons-vue'
import type { ConversationFileInfo } from '../api/conversation'
import { formatFileSize } from '@/common/utils/sandboxFile'

interface Props {
  file: ConversationFileInfo
  downloading?: boolean
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'preview'): void
  (e: 'download'): void
}>()
</script>

<template>
  <div class="flex items-center gap-2 px-2 py-1.5 rounded-note-sm hover:bg-note-tint/70 note-transition">
    <el-icon :size="16" class="shrink-0 text-note-green"><Document /></el-icon>
    <div class="flex-1 min-w-0">
      <div class="truncate text-note-deep text-[0.82rem]" :title="props.file.path">
        {{ props.file.name }}
      </div>
      <div class="text-note-sub text-[0.7rem]">
        {{ formatFileSize(props.file.size) || '未知大小' }}
      </div>
    </div>
    <button
      v-if="props.file.previewable"
      class="inline-flex items-center gap-0.5 px-1.5 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green"
      title="预览"
      @click="emit('preview')"
    >
      <el-icon :size="13"><View /></el-icon>
    </button>
    <button
      class="inline-flex items-center gap-0.5 px-1.5 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green disabled:opacity-50 disabled:cursor-default"
      :disabled="props.downloading"
      title="下载"
      @click="emit('download')"
    >
      <el-icon :size="13"><Download /></el-icon>
    </button>
  </div>
</template>
