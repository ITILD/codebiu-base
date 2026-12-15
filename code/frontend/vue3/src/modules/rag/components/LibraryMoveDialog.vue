<template>
  <el-dialog
    v-model="visible"
    title="迁移到知识库"
    width="540px"
    append-to-body
    destroy-on-close
    @closed="onClosed"
  >
    <div class="mb-12px text-14px leading-22px text-note-sub">
      将
      <b class="text-main">{{ count }}</b>
      个{{ kindLabel }}从「{{ projectName || '当前知识库' }}」迁移到以下知识库:
      <div class="mt-4px text-12px text-gray-400">
        文件 / 文件夹在源库中不再保留; 已解析的文档会重新解析进入目标知识库的检索范围。
      </div>
    </div>
    <el-input
      v-model="keyword"
      placeholder="搜索知识库名称"
      clearable
      size="small"
      class="mb-8px"
    />
    <div v-loading="loading" class="max-h-320px overflow-y-auto">
      <el-empty
        v-if="!loading && !filtered.length"
        description="没有可迁入的知识库(需要对目标知识库有上传权限, 且不能与源库相同)"
        :image-size="60"
      />
      <div
        v-for="p in filtered"
        :key="p.id"
        class="kb-item"
        :class="{ 'kb-item--active': p.id === selectedId }"
        @click="selectedId = p.id"
      >
        <div class="flex items-center gap-8px min-w-0">
          <span class="i-ep-collection shrink-0 text-16px" />
          <span class="truncate text-14px">{{ p.name }}</span>
          <el-tag size="small" type="info" effect="plain" class="shrink-0">
            {{ categoryLabel(p.kb_category) }}
          </el-tag>
          <el-tag v-if="p.is_private" size="small" effect="plain" class="shrink-0">私有</el-tag>
        </div>
        <div v-if="p.description" class="mt-2px text-12px text-gray-400 truncate">
          {{ p.description }}
        </div>
      </div>
    </div>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button
        type="primary"
        :disabled="!selectedId"
        :loading="submitting"
        @click="submit"
      >
        迁移
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
/**
 * 知识库迁移对话框(REQ-023): 选择目标知识库 → 调用跨库迁移接口
 * 目标候选 = 当前用户有上传权限(my_perms.upload_doc)且不等于源库的知识库
 * - 默认: 调用知识库文件迁移接口(entry_ids)
 * - customMove: 其他业务(如博客文章)注入自己的迁移调用, 对话框只负责选库
 */
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { listRagProjects } from '../api/project'
import { moveRagEntries } from '../api/document'
import { kbCategoryOptions, type Project } from '../types'

/** 迁移结果的最小公共结构(文件迁移 / 博客迁移共用) */
interface MoveResultLike {
  moved_entries?: number
  moved_documents?: number
  parse_warning?: string | null
}

const props = defineProps<{
  /** 源知识库ID(用于从候选中排除; customMove 场景可为空) */
  projectId?: string
  /** 源知识库名称(提示用) */
  projectName?: string
  /** 自定义迁移调用(博客文章等非条目场景) */
  customMove?: (targetProjectId: string, entryIds: string[]) => Promise<MoveResultLike>
}>()

const emit = defineEmits<{
  (e: 'moved'): void
}>()

const visible = ref(false)
const loading = ref(false)
const submitting = ref(false)
const keyword = ref('')
const projects = ref<Project[]>([])
const selectedId = ref('')
const entryIds = ref<string[]>([])
const kind = ref<'file' | 'folder' | 'mixed'>('file')

const count = computed(() => entryIds.value.length)
const kindLabel = computed(() =>
  kind.value === 'folder' ? '文件夹' : kind.value === 'mixed' ? '文件 / 文件夹' : '文件'
)
const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return projects.value.filter(
    (p) => p.id !== props.projectId && p.my_perms?.upload_doc && (!kw || p.name.toLowerCase().includes(kw))
  )
})
const categoryLabel = (value: string) =>
  kbCategoryOptions.find((o) => o.value === value)?.label ?? value ?? ''

const loadProjects = async () => {
  loading.value = true
  try {
    const res = await listRagProjects({ page: 1, size: 200 })
    projects.value = res.items ?? []
  } catch (e) {
    console.error('加载知识库列表失败:', e)
    ElMessage.error('加载知识库列表失败')
  } finally {
    loading.value = false
  }
}

/** 打开对话框(传入要迁移的条目 ID 与类型) */
const open = (ids: string[], entryKind: 'file' | 'folder' | 'mixed' = 'file') => {
  entryIds.value = [...new Set(ids)]
  kind.value = entryKind
  selectedId.value = ''
  keyword.value = ''
  visible.value = true
  void loadProjects()
}

const submit = async () => {
  if (!selectedId.value || !entryIds.value.length) return
  submitting.value = true
  try {
    const result = props.customMove
      ? await props.customMove(selectedId.value, entryIds.value)
      : await moveRagEntries(props.projectId ?? '', {
          entry_ids: entryIds.value,
          target_project_id: selectedId.value,
        })
    const target = projects.value.find((p) => p.id === selectedId.value)
    ElMessage.success(
      `已迁移 ${result.moved_entries ?? entryIds.value.length} 个条目到「${target?.name ?? '目标知识库'}」` +
        (result.parse_warning ? `;${result.parse_warning}` : '')
    )
    visible.value = false
    emit('moved')
  } catch (e) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    ElMessage.error(err?.response?.data?.detail || err?.message || '迁移失败')
  } finally {
    submitting.value = false
  }
}

const onClosed = () => {
  entryIds.value = []
  selectedId.value = ''
}

defineExpose({ open })
</script>

<style scoped>
.kb-item {
  padding: 8px 10px;
  margin-bottom: 6px;
  cursor: pointer;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  transition:
    border-color 0.15s,
    background-color 0.15s;
}
.kb-item:hover {
  border-color: var(--el-color-primary-light-5);
  background-color: var(--el-fill-color-light);
}
.kb-item--active {
  border-color: var(--el-color-primary);
  background-color: var(--el-color-primary-light-9);
}
</style>
