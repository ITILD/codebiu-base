<!-- 提示词编辑对话框(新建/编辑; 内置提示词只读) -->
<template>
  <el-dialog
    v-model="visible"
    :title="isEdit ? '编辑提示词' : '新建提示词'"
    width="640px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
  >
    <el-form :model="form" label-width="82px" label-position="right">
      <el-form-item label="名称" required>
        <el-input v-model="form.name" :disabled="readonly" placeholder="如: 代码评审助手提示词" />
      </el-form-item>
      <el-form-item label="描述">
        <el-input v-model="form.description" :disabled="readonly" placeholder="一句话说明用途(可选)" />
      </el-form-item>
      <el-form-item label="内容" required>
        <el-input
          v-model="form.content"
          type="textarea"
          :rows="12"
          :disabled="readonly"
          placeholder="提示词正文, 支持 {占位符}"
          class="font-mono"
        />
      </el-form-item>
      <el-form-item label="公开">
        <el-switch v-model="form.is_public" :disabled="readonly" />
        <span ml-2 text-xs text-note-sub>公开后所有人可见可引用</span>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button v-if="!readonly" type="primary" :loading="saving" @click="handleSave">
        保存
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { createPrompt, updatePrompt } from '../api/prompt'
import type { PromptInfo } from '../types/prompt'

const emit = defineEmits<{ saved: [] }>()

const visible = ref(false)
const saving = ref(false)
const readonly = ref(false)
const editingId = ref('')
const form = reactive({
  name: '',
  description: '',
  content: '',
  is_public: false,
})

/** 打开对话框(传 row=编辑, 不传=新建; 内置条目只读) */
const open = (row?: PromptInfo) => {
  visible.value = true
  readonly.value = !!row?.is_builtin
  editingId.value = row?.id ?? ''
  form.name = row?.name ?? ''
  form.description = row?.description ?? ''
  form.content = row?.content ?? ''
  form.is_public = row?.is_public ?? false
}

const handleSave = async () => {
  if (!form.name.trim() || !form.content.trim()) {
    ElMessage.warning('名称与内容不能为空')
    return
  }
  saving.value = true
  try {
    if (editingId.value) {
      await updatePrompt(editingId.value, { ...form })
      ElMessage.success('已保存')
    } else {
      await createPrompt({ ...form })
      ElMessage.success('已创建')
    }
    visible.value = false
    emit('saved')
  } catch (error) {
    console.error('保存提示词失败:', error)
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

defineExpose({ open })
</script>
