<!-- 博客编辑对话框(写文章/编辑): 保存草稿 or 发布到公开广场 -->
<template>
  <el-dialog
    v-model="visible"
    :title="editingId ? '编辑文章' : '写文章'"
    width="720px"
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
      <el-form-item label="正文(Markdown)" required>
        <el-input
          v-model="form.content_md"
          type="textarea" :rows="14"
          placeholder="支持 Markdown 语法"
          class="font-mono"
        />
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
import { createBlog, updateBlog } from '../api/life'
import type { BlogPost } from '../types'

const emit = defineEmits<{ saved: [] }>()

const visible = ref(false)
const saving = ref(false)
const editingId = ref('')
/** 打开时的发布态(决定"发布"按钮文案) */
const wasPublished = ref(false)
const form = reactive({
  title: '',
  summary: '',
  content_md: '',
  tags: [] as string[],
})

const open = (row?: BlogPost) => {
  visible.value = true
  editingId.value = row?.id ?? ''
  wasPublished.value = row?.is_public ?? false
  form.title = row?.title ?? ''
  form.summary = row?.summary ?? ''
  form.content_md = row?.content_md ?? ''
  form.tags = row?.tags ? [...row.tags] : []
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
    const payload = { ...form, is_public: publish }
    if (editingId.value) {
      await updateBlog(editingId.value, payload)
      ElMessage.success(publish ? '已发布' : '已存为草稿')
    } else {
      await createBlog(payload)
      ElMessage.success(publish ? '已发布到公开广场' : '已存为草稿')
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
