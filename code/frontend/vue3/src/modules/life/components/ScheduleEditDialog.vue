<!-- 日程编辑对话框(新建/编辑; 纯个人数据) -->
<template>
  <el-dialog
    v-model="visible"
    :title="editingId ? '编辑日程' : '新建日程'"
    width="520px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
  >
    <el-form :model="form" label-position="top">
      <el-form-item label="日期" required>
        <el-date-picker v-model="form.event_date" type="date" value-format="YYYY-MM-DD"
          placeholder="选择日期" class="w-full" />
      </el-form-item>
      <el-form-item label="标题" required>
        <el-input v-model="form.title" placeholder="如: 周会 / 交报告 / 体检" />
      </el-form-item>
      <el-form-item label="时段(可选)">
        <div flex items-center gap-2 w-full>
          <el-time-select v-model="form.start_time" start="00:00" end="23:30" step="00:30"
            placeholder="开始" class="flex-1" clearable />
          <span text-note-sub>至</span>
          <el-time-select v-model="form.end_time" :start="form.start_time || '00:00'" end="23:30"
            step="00:30" placeholder="结束" class="flex-1" clearable />
        </div>
      </el-form-item>
      <el-form-item label="备注">
        <el-input v-model="form.note" type="textarea" :rows="3" placeholder="补充说明(可选)" />
      </el-form-item>
      <el-form-item label="隐秘">
        <div flex items-center gap-2>
          <el-switch v-model="isPrivate" />
          <span text-xs text-note-sub>仅自己可见；共享群组也看不到</span>
        </div>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { createSchedule, updateSchedule } from '../api/life'
import type { ScheduleEvent } from '../types'

const emit = defineEmits<{ saved: [] }>()
const props = defineProps<{ groupId?: string }>()

const visible = ref(false)
const saving = ref(false)
const editingId = ref('')
/** 隐秘: 仅本人可见 */
const isPrivate = ref(false)
/** 共享群组: 编辑时保留原归属, 新建时跟随当前共享空间 */
const editingGroupId = ref<string | null>(null)
const form = reactive({
  title: '',
  note: '',
  event_date: '',
  start_time: null as string | null,
  end_time: null as string | null,
})

/** 打开对话框(row=编辑; 不传=新建, 默认日期可由外部指定) */
const open = (row?: ScheduleEvent, defaultDate?: string) => {
  visible.value = true
  editingId.value = row?.id ?? ''
  isPrivate.value = row?.is_private ?? false
  editingGroupId.value = row ? row.group_id : (props.groupId || null)
  form.title = row?.title ?? ''
  form.note = row?.note ?? ''
  form.event_date = row?.event_date ?? defaultDate ?? new Date().toISOString().slice(0, 10)
  form.start_time = row?.start_time ?? null
  form.end_time = row?.end_time ?? null
}

const handleSave = async () => {
  if (!form.event_date || !form.title.trim()) {
    ElMessage.warning('日期与标题不能为空')
    return
  }
  if (form.start_time && form.end_time && form.end_time <= form.start_time) {
    ElMessage.warning('结束时间需晚于开始时间')
    return
  }
  saving.value = true
  try {
    const payload = {
      ...form,
      is_private: isPrivate.value,
      group_id: isPrivate.value ? null : editingGroupId.value,
    }
    if (editingId.value) {
      await updateSchedule(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await createSchedule(payload)
      ElMessage.success('已添加')
    }
    visible.value = false
    emit('saved')
  } catch (error) {
    console.error('保存日程失败:', error)
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

defineExpose({ open })
</script>
