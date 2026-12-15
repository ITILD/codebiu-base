<!-- 博客编辑对话框(写文章/编辑): 富文本编辑器(Markdown 存取 + AI 润色/配图/改图) 保存草稿 or 发布到公开广场 -->
<template>
  <el-dialog
    v-model="visible"
    :title="editingId ? '编辑文章' : '写文章'"
    width="860px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
    class="blog-editor"
  >
    <el-form :model="form" label-position="top">
      <el-form-item label="标题" required>
        <el-input v-model="form.title" placeholder="给文章起个标题" size="large" />
      </el-form-item>
      <div grid grid-cols-1 sm:grid-cols-2 gap-3>
        <el-form-item label="摘要">
          <el-input v-model="form.summary" placeholder="一句话摘要(可选)" />
        </el-form-item>
        <el-form-item label="标签">
          <el-select
            v-model="form.tags" multiple filterable allow-create default-first-option
            class="w-full" placeholder="输入后回车添加"
          />
        </el-form-item>
      </div>
      <el-form-item label="正文" required>
        <RichTextEditor v-model="form.content_md" placeholder="写下你的想法…(选中文字可用 AI 优化 / 生成配图, 选中图片可 AI 改图)" />
      </el-form-item>
      <el-form-item label="隐秘">
        <div flex items-center gap-2>
          <el-switch v-model="isPrivate" />
          <span text-xs text-note-sub>仅自己可见；不公开、不共享，加入群组也看不到</span>
        </div>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button :loading="saving" @click="handleSave(false)">存为草稿</el-button>
      <el-button type="primary" :loading="saving" @click="handleSave(true)">
        {{ editingId && wasPublished ? '保存并发布' : '发布' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { createBlog, updateBlog, getBlog } from '../api/life'
import type { BlogPost } from '../types'

/** 编辑器依赖(TipTap)较重, 按需惰性加载并独立分包(README_AI §2.11) */
const RichTextEditor = defineAsyncComponent(() => import('./RichTextEditor.vue'))

const emit = defineEmits<{ saved: [] }>()
const props = defineProps<{ groupId?: string }>()

const visible = ref(false)
const saving = ref(false)
const editingId = ref('')
/** 打开时的发布态(决定"发布"按钮文案) */
const wasPublished = ref(false)
/** 隐秘: 仅本人可见 */
const isPrivate = ref(false)
/** 共享群组: 编辑时保留原归属, 新建时跟随当前共享空间 */
const editingGroupId = ref<string | null>(null)
const form = reactive({
  title: '',
  summary: '',
  content_md: '',
  tags: [] as string[],
})

const open = async (row?: BlogPost) => {
  visible.value = true
  editingId.value = row?.id ?? ''
  wasPublished.value = row?.is_public ?? false
  isPrivate.value = row?.is_private ?? false
  editingGroupId.value = row ? row.group_id : (props.groupId || null)
  form.title = row?.title ?? ''
  form.summary = row?.summary ?? ''
  form.content_md = row?.content_md ?? ''
  form.tags = row?.tags ? [...row.tags] : []
  // 正文落知识库后列表不再携带正文(REQ-023): 编辑时拉详情取正文
  if (row) {
    try {
      const detail = await getBlog(row.id)
      // 防止对话框已被重新打开(切换到另一篇文章)后写回旧内容
      if (editingId.value === detail.id) {
        form.content_md = detail.content_md ?? ''
        form.title = detail.title
        form.summary = detail.summary
      }
    } catch (error) {
      console.error('加载文章正文失败:', error)
      ElMessage.error('加载文章正文失败')
    }
  }
}

/** 保存(publish=false 存草稿; true 发布到公开广场) */
const handleSave = async (publish: boolean) => {
  if (!form.title.trim()) {
    ElMessage.warning('标题不能为空')
    return
  }
  if (!form.content_md.trim()) {
    ElMessage.warning('正文不能为空')
    return
  }
  saving.value = true
  try {
    const payload = {
      ...form,
      is_public: publish && !isPrivate.value,
      is_private: isPrivate.value,
      group_id: isPrivate.value ? null : editingGroupId.value,
    }
    const doneMsg = isPrivate.value
      ? '已保存为隐秘内容'
      : (publish ? '已发布' : '已存为草稿')
    if (editingId.value) {
      const res = await updateBlog(editingId.value, payload)
      ElMessage.success(doneMsg + (res?.parse_warning ? `;${res.parse_warning}` : ''))
    } else {
      const res = await createBlog(payload)
      ElMessage.success(doneMsg + (res?.parse_warning ? `;${res.parse_warning}` : ''))
    }
    visible.value = false
    emit('saved')
  } catch (error) {
    console.error('保存文章失败:', error)
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

defineExpose({ open })
</script>
