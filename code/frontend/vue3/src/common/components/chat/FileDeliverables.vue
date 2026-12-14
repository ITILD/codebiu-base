<script setup lang="ts">
// 助手消息"产物文件"下载卡片: 问答在沙箱工作区生成/修改的文档(pptx/docx/xlsx/html 等)
// - 文件清单来自 CUSTOM rag.file_gen(data.files), 实时流与历史消息共用同一渲染
// - 下载走后端会话归属校验接口, 浏览器直链不带令牌, 这里用 authFetch 取 blob 再触发保存
import { ref } from 'vue'
import { Download, Document } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import type { SandboxFileInfo } from '@/common/types/agui'
import { downloadSandboxFile, formatFileSize } from '@/common/utils/sandboxFile'

interface Props {
  /** 本轮生成的产物文件清单 */
  files: SandboxFileInfo[]
}

const props = defineProps<Props>()

/** 正在下载的文件路径(防重复点击) */
const downloading = ref<string>('')

/** 下载单个产物文件(文件名以服务端 Content-Disposition 为准) */
const download = async (file: SandboxFileInfo) => {
  if (downloading.value) return
  downloading.value = file.path
  try {
    await downloadSandboxFile(file)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '下载失败，请重试')
  } finally {
    downloading.value = ''
  }
}
</script>

<template>
  <div v-if="props.files.length" class="mt-2 mb-1 rounded-note-md border border-[color:var(--note-border,#e2e8e3)] bg-note-tint/60 overflow-hidden">
    <div class="flex items-center gap-1.5 px-3 pt-2 pb-1 text-note-deep text-[0.78rem] font-medium">
      <el-icon :size="13"><Document /></el-icon>
      本轮生成文件
      <span class="text-note-sub font-normal">（{{ props.files.length }}）</span>
    </div>
    <div class="flex flex-col">
      <div
        v-for="file in props.files"
        :key="file.path"
        class="flex items-center gap-2 px-3 py-1.5 hover:bg-white/60 note-transition"
      >
        <el-icon :size="15" class="shrink-0 text-note-green"><Document /></el-icon>
        <div class="flex-1 min-w-0">
          <div class="truncate text-note-deep text-[0.8rem]" :title="file.path">{{ file.name }}</div>
          <div v-if="formatFileSize(file.size)" class="text-note-sub text-[0.7rem]">{{ formatFileSize(file.size) }}</div>
        </div>
        <button
          class="inline-flex items-center gap-1 px-2 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green disabled:opacity-50 disabled:cursor-default"
          :disabled="downloading === file.path"
          @click="download(file)"
        >
          <el-icon :size="13"><Download /></el-icon>
          {{ downloading === file.path ? '下载中' : '下载' }}
        </button>
      </div>
    </div>
  </div>
</template>
