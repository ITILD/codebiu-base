<!-- 记一笔对话框(主流记账应用交互: 类型切换 → 金额 → 类别 → 日期/备注) -->
<template>
  <el-dialog
    v-model="visible"
    :title="editingId ? '编辑记录' : '记一笔'"
    width="460px"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
  >
    <!-- 类型切换 -->
    <el-segmented
      v-model="form.kind"
      :options="kindOptions"
      block
      size="large"
      class="w-full mb-5"
    />

    <!-- 金额(记账应用的主视觉焦点) -->
    <div class="amount-display">
      <span class="amount-currency">¥</span>
      <el-input
        v-model="amountText"
        class="amount-input"
        placeholder="0.00"
        inputmode="decimal"
        autofocus
      />
    </div>

    <!-- 类别选择 -->
    <div class="section-label">类别</div>
    <div class="category-grid">
      <button
        v-for="c in categoryOptions" :key="c.value"
        type="button"
        class="category-chip"
        :class="{ 'is-active': form.category === c.value }"
        @click="form.category = c.value"
      >
        <span class="category-dot" :style="{ background: c.color }" />
        {{ c.label }}
      </button>
      <el-input
        v-model="customCategory"
        class="category-custom"
        placeholder="自定义类别"
        @keyup.enter="applyCustomCategory"
      />
    </div>

    <el-form label-position="top" class="mt-4">
      <div grid grid-cols-2 gap-3>
        <el-form-item label="日期">
          <el-date-picker v-model="form.occurred_date" type="date" value-format="YYYY-MM-DD"
            class="w-full" :clearable="false" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" placeholder="可选" />
        </el-form-item>
      </div>
      <el-form-item label="隐秘">
        <div flex items-center gap-2>
          <el-switch v-model="isPrivate" />
          <span text-xs text-note-sub>仅自己可见；不计入共享群组统计</span>
        </div>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="saving" @click="handleSave">
        {{ editingId ? '保存' : '记一笔' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { createAccount, updateAccount } from '../api/life'
import type { AccountRecord } from '../types'

const emit = defineEmits<{ saved: [] }>()
const props = defineProps<{ groupId?: string }>()

/** 类别配色(收入绿系, 支出按生活场景分色; 与 note 设计系统协调) */
const categoryOptions = [
  { value: '餐饮', label: '餐饮', color: '#e8a33d' },
  { value: '交通', label: '交通', color: '#4a90d9' },
  { value: '购物', label: '购物', color: '#d9695b' },
  { value: '娱乐', label: '娱乐', color: '#9b7bd4' },
  { value: '居住', label: '居住', color: '#6faa7e' },
  { value: '医疗', label: '医疗', color: '#5bc0c8' },
  { value: '学习', label: '学习', color: '#c8923a' },
  { value: '人情', label: '人情', color: '#d484a0' },
  { value: '工资', label: '工资', color: '#3f9e6e' },
  { value: '理财', label: '理财', color: '#7a9e3f' },
  { value: '副业', label: '副业', color: '#3f8e9e' },
  { value: '其他', label: '其他', color: '#9aa3ad' },
]

const kindOptions = [
  { label: '支出', value: 'expense' },
  { label: '收入', value: 'income' },
]

const visible = ref(false)
const saving = ref(false)
const editingId = ref('')
/** 隐秘: 仅本人可见 */
const isPrivate = ref(false)
/** 共享群组: 编辑时保留原归属, 新建时跟随当前共享空间 */
const editingGroupId = ref<string | null>(null)
const amountText = ref('')
const customCategory = ref('')
const form = reactive({
  kind: 'expense' as 'income' | 'expense',
  category: '餐饮',
  amount: 0,
  note: '',
  occurred_date: '',
})

// 类型切换时, 类别联动到该类型下的第一项(收入默认工资, 支出默认餐饮)
watch(() => form.kind, (kind) => {
  const incomeCats = ['工资', '理财', '副业']
  if (kind === 'income' && !incomeCats.includes(form.category)) form.category = '工资'
  if (kind === 'expense' && incomeCats.includes(form.category)) form.category = '餐饮'
})

const open = (row?: AccountRecord) => {
  visible.value = true
  editingId.value = row?.id ?? ''
  isPrivate.value = row?.is_private ?? false
  editingGroupId.value = row ? row.group_id : (props.groupId || null)
  form.kind = row?.kind ?? 'expense'
  form.category = row?.category ?? '餐饮'
  form.amount = row?.amount ?? 0
  amountText.value = row?.amount ? String(row.amount) : ''
  form.note = row?.note ?? ''
  form.occurred_date = row?.occurred_date ?? new Date().toISOString().slice(0, 10)
  customCategory.value = ''
}

const applyCustomCategory = () => {
  const v = customCategory.value.trim()
  if (v) {
    form.category = v
    customCategory.value = ''
  }
}

const handleSave = async () => {
  const amount = parseFloat(amountText.value)
  if (!amount || amount <= 0) {
    ElMessage.warning('请输入有效金额')
    return
  }
  if (!form.occurred_date) {
    ElMessage.warning('请选择日期')
    return
  }
  saving.value = true
  try {
    const payload = {
      ...form,
      amount,
      is_private: isPrivate.value,
      group_id: isPrivate.value ? null : editingGroupId.value,
    }
    if (editingId.value) {
      await updateAccount(editingId.value, payload)
      ElMessage.success('已保存')
    } else {
      await createAccount(payload)
      ElMessage.success('已记账')
    }
    visible.value = false
    emit('saved')
  } catch (error) {
    console.error('保存记账失败:', error)
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

defineExpose({ open })
</script>

<style scoped>
.amount-display {
  display: flex;
  align-items: baseline;
  gap: 6px;
  padding: 6px 4px 14px;
  border-bottom: 2px solid var(--note-soft);
  cursor: text;
}
.amount-currency {
  font-size: 28px;
  font-weight: 600;
  color: var(--note-text);
}
.amount-input :deep(.el-input__wrapper) {
  border: none;
  box-shadow: none !important;
  background: transparent;
  padding: 0;
}
.amount-input :deep(.el-input__inner) {
  font-size: 38px;
  font-weight: 600;
  color: var(--note-text);
  height: 48px;
}
.section-label {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--note-sub);
  margin: 14px 0 8px;
}
.category-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.category-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--note-soft);
  background: transparent;
  color: var(--note-text);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s ease;
}
.category-chip:hover {
  border-color: var(--note-green);
  color: var(--note-green);
}
.category-chip.is-active {
  border-color: var(--note-green);
  background: color-mix(in srgb, var(--note-green) 10%, transparent);
  color: var(--note-green);
  font-weight: 600;
}
.category-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.category-custom {
  width: 110px;
}
.category-custom :deep(.el-input__wrapper) {
  border-radius: 999px;
}
</style>
