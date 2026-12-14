<script setup lang="ts">
// 当前对话关联文件抽屉: 上传附件 + AI 生成产物(统一落在会话临时工作目录)
// - 上传与生成同域展示, category 区分来源; 支持预览(网页/图片/PDF/Office/文本)与鉴权下载
// - 数据来自 GET /rag/rag-chat/{conversation_id}/files, 打开/刷新时拉取
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Document, MagicStick, Refresh, Upload, WarningFilled,
} from '@element-plus/icons-vue'
import FileViewer from '@file-viewer/vue3'
import '@file-viewer/vue3/dist/file-viewer3.css'
import 'virtual:file-viewer-renderers'
import { listConversationFiles } from '../api/conversation'
import type { ConversationFileInfo } from '../api/conversation'
import ConversationFileRow from './ConversationFileRow.vue'
import {
  downloadSandboxFile,
  fetchSandboxFile,
  previewKind,
} from '@/common/utils/sandboxFile'

interface Props {
  /** 当前会话ID(为空时不加载) */
  conversationId: string | null
}

const props = defineProps<Props>()

const visible = ref(false)
const loading = ref(false)
const error = ref('')
const files = ref<ConversationFileInfo[]>([])

const uploadFiles = computed(() => files.value.filter((f) => f.category === 'upload'))
const generatedFiles = computed(() => files.value.filter((f) => f.category === 'generated'))

/** 拉取对话工作目录文件列表 */
const refresh = async () => {
  if (!props.conversationId) {
    files.value = []
    return
  }
  loading.value = true
  error.value = ''
  try {
    const res = await listConversationFiles(props.conversationId)
    files.value = res.files
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
    files.value = []
  } finally {
    loading.value = false
  }
}

/** 打开抽屉(每次打开重新拉取, 反映最新上传/生成结果) */
const open = () => {
  visible.value = true
  refresh()
}

/** 流结束等场景的静默刷新(抽屉未打开时不请求) */
const refreshIfOpen = () => {
  if (visible.value) refresh()
}

defineExpose({ open, refreshIfOpen })

/* ===== 下载 ===== */
const downloading = ref('')
const handleDownload = async (file: ConversationFileInfo) => {
  if (downloading.value) return
  downloading.value = file.path
  try {
    await downloadSandboxFile(file)
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '下载失败，请重试')
  } finally {
    downloading.value = ''
  }
}

/* ===== 预览 ===== */
const previewVisible = ref(false)
const previewLoading = ref(false)
const previewError = ref('')
const previewTarget = ref<ConversationFileInfo | null>(null)
const previewFile = ref<File | null>(null)
const previewUrl = ref('')

const previewType = computed(() =>
  previewTarget.value ? previewKind(previewTarget.value.name) : 'none'
)

const releasePreviewUrl = () => {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

const openPreview = async (file: ConversationFileInfo) => {
  const kind = previewKind(file.name)
  if (!file.previewable || kind === 'none') {
    ElMessage.warning('该文件类型暂不支持在线预览')
    return
  }
  releasePreviewUrl()
  previewTarget.value = file
  previewFile.value = null
  previewError.value = ''
  previewVisible.value = true
  previewLoading.value = true
  try {
    const response = await fetchSandboxFile(file.url)
    const blob = await response.blob()
    const type = response.headers.get('Content-Type') || blob.type || 'application/octet-stream'
    if (kind === 'office' || kind === 'text') {
      // 文档/文本交给 file-viewer 浏览器端渲染
      previewFile.value = new File([blob], file.name, { type })
    } else {
      // 网页/图片/PDF 用 objectURL 直接渲染(iframe 沙箱执行, 不授予同源权限)
      previewUrl.value = URL.createObjectURL(new Blob([blob], { type }))
    }
  } catch (e) {
    previewError.value = '预览加载失败: ' + (e instanceof Error ? e.message : '未知错误')
  } finally {
    previewLoading.value = false
  }
}

/** 预览关闭: 释放 objectURL 与临时文件引用 */
const handlePreviewClosed = () => {
  releasePreviewUrl()
  previewTarget.value = null
  previewFile.value = null
  previewError.value = ''
}
</script>

<template>
  <el-drawer v-model="visible" title="对话文件" size="420px" append-to-body>
    <div class="flex flex-col h-full">
      <div class="flex items-center justify-between mb-2">
        <span class="text-note-sub text-xs">
          上传附件与 AI 生成文件都保存在本会话的临时工作目录
        </span>
        <button
          class="inline-flex items-center gap-1 px-2 py-1 border-none rounded-note-sm bg-transparent text-note-sub text-xs cursor-pointer note-transition hover:bg-note-tint hover:text-note-green"
          :disabled="loading"
          @click="refresh"
        >
          <el-icon :size="13"><Refresh /></el-icon> 刷新
        </button>
      </div>

      <div v-loading="loading" class="flex-1 min-h-0 overflow-y-auto">
        <div v-if="error" class="flex items-center gap-2 py-6 text-note-sub text-sm">
          <el-icon><WarningFilled /></el-icon> {{ error }}
        </div>
        <div
          v-else-if="!loading && files.length === 0"
          class="flex flex-col items-center justify-center py-16 text-note-sub text-sm gap-2"
        >
          <el-icon :size="30"><Document /></el-icon>
          当前对话还没有关联文件
        </div>

        <template v-else>
          <!-- 上传附件 -->
          <div v-if="uploadFiles.length" class="mb-4">
            <div class="flex items-center gap-1.5 mb-1.5 text-note-deep text-[0.78rem] font-medium">
              <el-icon :size="13"><Upload /></el-icon> 上传文件
              <span class="text-note-sub font-normal">（{{ uploadFiles.length }}）</span>
            </div>
            <ConversationFileRow
              v-for="file in uploadFiles"
              :key="file.path"
              :file="file"
              :downloading="downloading === file.path"
              @preview="openPreview(file)"
              @download="handleDownload(file)"
            />
          </div>

          <!-- AI 生成产物 -->
          <div v-if="generatedFiles.length">
            <div class="flex items-center gap-1.5 mb-1.5 text-note-deep text-[0.78rem] font-medium">
              <el-icon :size="13"><MagicStick /></el-icon> AI 生成文件
              <span class="text-note-sub font-normal">（{{ generatedFiles.length }}）</span>
            </div>
            <ConversationFileRow
              v-for="file in generatedFiles"
              :key="file.path"
              :file="file"
              :downloading="downloading === file.path"
              @preview="openPreview(file)"
              @download="handleDownload(file)"
            />
          </div>
        </template>
      </div>
    </div>

    <!-- 预览: 网页/图片/PDF 用 objectURL, Office/文本交给 file-viewer -->
    <el-dialog
      v-model="previewVisible"
      :title="previewTarget?.name || '预览'"
      width="86%"
      top="3vh"
      destroy-on-close
      append-to-body
      @closed="handlePreviewClosed"
    >
      <div v-loading="previewLoading" class="h-[70vh] min-h-60 overflow-hidden">
        <template v-if="previewTarget">
          <!-- 网页: 沙箱 iframe(不授予同源, 仅允许脚本运行) -->
          <iframe
            v-if="previewType === 'html' && previewUrl"
            :src="previewUrl"
            class="w-full h-full border-0 bg-white"
            sandbox="allow-scripts"
          />
          <!-- 图片 -->
          <div v-else-if="previewType === 'image' && previewUrl" class="h-full flex-center">
            <img :src="previewUrl" :alt="previewTarget.name" class="max-w-full max-h-full object-contain" />
          </div>
          <!-- PDF: 浏览器内置阅读器 -->
          <iframe
            v-else-if="previewType === 'pdf' && previewUrl"
            :src="previewUrl"
            class="w-full h-full border-0"
          />
          <!-- Office/文本: file-viewer 浏览器端渲染 -->
          <FileViewer
            v-else-if="previewFile"
            :file="previewFile"
            :options="{ theme: 'system', toolbar: { position: 'bottom-right' } }"
            @error="(msg: string) => ElMessage.error(`预览渲染失败: ${msg}`)"
          />
          <div
            v-else-if="previewError"
            class="h-full flex flex-col items-center justify-center text-note-sub"
          >
            <el-icon :size="36" class="mb-3"><WarningFilled /></el-icon>
            <p class="m-0">{{ previewError }}</p>
          </div>
        </template>
      </div>
    </el-dialog>
  </el-drawer>
</template>
