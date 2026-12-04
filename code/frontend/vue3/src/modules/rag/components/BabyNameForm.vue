<!-- 宝宝起名信息卡(手机优先的三步向导)

易用性设计:
- 第一步「基本信息」→ 第二步「偏好设置」→ 第三步「确认发送」, 每屏字段少、触控目标大;
- 民俗多选用 el-checkbox-group(可点选/取消, 支持全选), 避免自绘按钮的选中态异常;
- 提交前先调用后端 /life/baby-name/chart 做严格程序推算, 把干支/五行/星座/笔画结果随消息下发,
  AI 只负责起名与解读, 不再猜测命理数据;
- 默认生成 20 个候选名(可调 5-30), 可选是否同步推荐小名。
-->
<template>
  <div
    :class="inline ? '' : 'mb-2 rounded-2xl bg-note-card shadow-note overflow-hidden'"
    :style="inline ? '' : 'border: 1px solid var(--note-tint, #e7f3e9)'"
  >
    <!-- 标题(卡片模式) / 内联提示(对话气泡模式) -->
    <div v-if="!inline" class="flex items-center gap-2 px-3.5 pt-3">
      <div class="w-8 h-8 rounded-xl bg-note-tint flex-center shrink-0">
        <el-icon :size="16" text-note-green><MagicStick /></el-icon>
      </div>
      <div class="min-w-0 flex-1">
        <div class="text-sm font-medium text-note">宝宝起名</div>
        <div class="text-[11px] text-note-sub leading-snug">
          三步填好信息, 五行/星座由代码严格推算
        </div>
      </div>
      <button
        type="button"
        class="shrink-0 rounded-full p-1.5 text-note-sub hover:bg-note-tint hover:text-note-green note-transition"
        title="收起起名信息卡"
        @click="emit('close')"
      >
        <el-icon :size="16"><Close /></el-icon>
      </button>
    </div>
    <div v-else class="flex items-center justify-between gap-2 pb-1">
      <span class="text-[11px] text-note-sub">三步完成, 信息越全推荐越准</span>
      <button
        type="button"
        class="text-[11px] text-note-green bg-transparent border-none p-0 cursor-pointer"
        @click="emit('close')"
      >跳过，直接在下方输入</button>
    </div>

    <!-- 步骤指示 -->
    <div class="px-3.5 pt-2.5 pb-1 flex items-center gap-1">
      <template v-for="(label, i) in STEPS" :key="label">
        <button
          type="button"
          class="flex items-center gap-1 min-w-0 bg-transparent border-none p-0 cursor-pointer"
          :disabled="i > step"
          @click="i < step && (step = i)"
        >
          <span
            class="w-5 h-5 rounded-full flex-center text-[11px] shrink-0"
            :class="i <= step ? 'bg-note-green text-white' : 'bg-note-tint text-note-sub'"
          >{{ i + 1 }}</span>
          <span
            class="text-[11px] truncate"
            :class="i === step ? 'text-note-green font-medium' : 'text-note-sub'"
          >{{ label }}</span>
        </button>
        <span v-if="i < STEPS.length - 1" class="flex-1 h-px bg-note-tint min-w-2" />
      </template>
    </div>

    <!-- 当前步骤的对话式提问 -->
    <div class="flex items-start gap-2 px-3.5 pt-1 pb-1">
      <div class="w-6 h-6 rounded-full bg-note-tint flex-center shrink-0 mt-px">
        <el-icon :size="13" text-note-green><MagicStick /></el-icon>
      </div>
      <p class="m-0 text-[13px] leading-[1.65] text-note">{{ STEP_PROMPTS[step] }}</p>
    </div>

    <!-- 第一步: 基本信息 -->
    <div v-if="step === 0" class="px-3.5 pt-2 pb-1 flex flex-col gap-2.5">
      <div class="flex flex-col gap-1">
        <span class="text-xs text-note-sub">姓氏 <em class="not-italic text-[#d9534f]">*</em></span>
        <el-input
          v-model="surname" size="large" maxlength="4" clearable
          placeholder="如 李 / 欧阳"
        />
      </div>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div class="flex flex-col gap-1">
          <span class="text-xs text-note-sub">性别</span>
          <el-radio-group v-model="gender" size="large" class="seg-group">
            <el-radio-button value="女">女宝</el-radio-button>
            <el-radio-button value="男">男宝</el-radio-button>
          </el-radio-group>
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs text-note-sub">名字字数</span>
          <el-radio-group v-model="nameLength" size="large" class="seg-group">
            <el-radio-button value="single">单字</el-radio-button>
            <el-radio-button value="double">双字</el-radio-button>
            <el-radio-button value="any">不限</el-radio-button>
          </el-radio-group>
        </div>
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs text-note-sub">公历出生日期 <em class="not-italic text-[#d9534f]">*</em></span>
        <el-date-picker
          v-model="birthDate" type="date" size="large" value-format="YYYY-MM-DD"
          placeholder="选择公历出生日期" :disabled-date="disableFuture" style="width: 100%"
        />
      </div>
      <div class="flex flex-col gap-1">
        <span class="text-xs text-note-sub">出生时间(时辰)</span>
        <el-select v-model="birthTime" size="large" placeholder="不确定可留空" style="width: 100%">
          <el-option label="不确定(时柱按午时估算)" value="none" />
          <el-option v-for="t in SHICHEN" :key="t.value" :label="t.label" :value="t.value" />
        </el-select>
      </div>
    </div>

    <!-- 第二步: 偏好设置 -->
    <div v-else-if="step === 1" class="px-3.5 pt-2 pb-1 flex flex-col gap-2.5">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div class="flex flex-col gap-1">
          <span class="text-xs text-note-sub">候选名字数量(5-30)</span>
          <el-input-number
            v-model="count" :min="5" :max="30" :step="5" size="large"
            controls-position="right" style="width: 100%"
          />
        </div>
        <div class="flex flex-col gap-1">
          <span class="text-xs text-note-sub">同步推荐小名</span>
          <div class="h-10 flex items-center gap-2">
            <el-switch v-model="wantNickname" />
            <span class="text-xs text-note-sub">{{ wantNickname ? '额外推荐 5 个小名' : '不需要小名' }}</span>
          </div>
        </div>
      </div>

      <div>
        <div class="flex items-center justify-between mb-1.5">
          <span class="text-xs text-note-sub">民俗参考(可多选, 再点一次取消)</span>
          <button
            type="button"
            class="text-[11px] text-note-green bg-transparent border-none p-0 cursor-pointer"
            @click="toggleAllRefs"
          >{{ allRefsSelected ? '取消全选' : '全选' }}</button>
        </div>
        <el-checkbox-group v-model="references" class="ref-group">
          <el-checkbox-button v-for="r in catalog" :key="r.key" :value="r.key" class="ref-chip">
            <span>{{ r.icon }}</span>
            <span>{{ r.label }}</span>
          </el-checkbox-button>
        </el-checkbox-group>
        <p class="mt-1.5 mb-0 text-[11px] text-note-sub leading-snug">
          干支/五行/星座/笔画全部由后端规则代码严格推算, 大模型只负责起名与解读。
        </p>
      </div>
    </div>

    <!-- 第三步: 确认发送 -->
    <div v-else class="px-3.5 pt-2 pb-1 flex flex-col gap-2.5">
      <div class="rounded-xl bg-note-soft px-3 py-2 text-[12px] leading-6">
        <div v-for="item in summary" :key="item.label" class="flex gap-2">
          <span class="shrink-0 text-note-sub">{{ item.label }}</span>
          <span class="min-w-0 break-words text-note">{{ item.value }}</span>
        </div>
      </div>
      <el-input
        v-model="extra" type="textarea" :rows="3" resize="none" maxlength="300" show-word-limit
        placeholder="补充要求, 如: 希望文雅大气 / 避开『伟』字 / 双胞胎取对名(选填)"
      />
    </div>

    <!-- 底部操作: 移动端等宽大按钮 -->
    <div class="px-3.5 py-2.5">
      <div v-if="step === 0 && !canNext" class="mb-1.5 text-[11px] text-note-sub">
        请先填写姓氏与公历出生日期
      </div>
      <div class="wizard-actions">
        <el-button v-if="step > 0" size="large" @click="step--">
          上一步
        </el-button>
        <el-button
          v-if="step < STEPS.length - 1"
          type="primary" size="large"
          :disabled="!canNext" @click="step++"
        >
          下一步
        </el-button>
        <el-button
          v-else
          type="primary" size="large"
          :loading="computing" :disabled="!canSubmit" @click="doSubmit"
        >
          {{ computing ? '严格推算中…' : '开始起名' }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { MagicStick, Close } from '@element-plus/icons-vue'
import { computeBabyNameChart, getBabyNameReferenceCatalog } from '@/modules/life/api/life'
import type { BabyNameReference } from '@/modules/life/types'

const emit = defineEmits<{
  (e: 'submit', message: string): void
  (e: 'close'): void
}>()

/** inline=true: 嵌入对话消息流(无外框/标题), false: 悬浮在输入区上方的卡片 */
withDefaults(defineProps<{ inline?: boolean }>(), { inline: false })

const STEPS = ['基本信息', '偏好设置', '确认发送']
/** 每一步的对话式提问(关键节点提示) */
const STEP_PROMPTS = [
  '先告诉我宝宝的基本信息吧，带 * 的为必填。',
  '想看哪些民俗参考？我会用后端代码严格推算，再由 AI 负责起名与解读。',
  '确认一下信息，没问题就开始起名。',
]

/** 时辰 → 代表时刻(24 小时制; 子时 23:00 按传统归次日子时, 后端已处理) */
const SHICHEN = [
  { label: '子时 23:00-00:59', value: '23:00' },
  { label: '丑时 01:00-02:59', value: '01:00' },
  { label: '寅时 03:00-04:59', value: '03:00' },
  { label: '卯时 05:00-06:59', value: '05:00' },
  { label: '辰时 07:00-08:59', value: '07:00' },
  { label: '巳时 09:00-10:59', value: '09:00' },
  { label: '午时 11:00-12:59', value: '12:00' },
  { label: '未时 13:00-14:59', value: '13:00' },
  { label: '申时 15:00-16:59', value: '15:00' },
  { label: '酉时 17:00-18:59', value: '17:00' },
  { label: '戌时 19:00-20:59', value: '19:00' },
  { label: '亥时 21:00-22:59', value: '21:00' },
]

/** 目录接口不可用时的兜底(与后端 folklore 同源, 保证表单始终可提交) */
const FALLBACK_CATALOG: BabyNameReference[] = [
  { key: 'wuxing', label: '五行八字', icon: '☯', desc: '生辰干支四柱推算五行强弱与喜用神', strict: true },
  { key: 'sancai', label: '三才五格', icon: '☰', desc: '康熙笔画五格数理与三才配置', strict: true },
  { key: 'zodiac', label: '生肖', icon: '🧧', desc: '按立春分界推算生肖与宜用字形', strict: true },
  { key: 'constellation', label: '星座', icon: '✦', desc: '公历日期严格划分十二星座', strict: true },
  { key: 'tarot', label: '塔罗牌', icon: '🃏', desc: '生命灵数推算生命塔罗牌寓意', strict: true },
  { key: 'buddhism', label: '佛教', icon: '☸', desc: '按生肖取本命佛与禅意用字', strict: true },
  { key: 'taoism', label: '道教', icon: '☯', desc: '按年柱取本命太岁与道家意趣', strict: true },
  { key: 'christian', label: '基督', icon: '✝', desc: '按出生季节取圣经意象', strict: true },
]

const step = ref(0)
const surname = ref('')
const gender = ref<'男' | '女'>('女')
const birthDate = ref('')
const birthTime = ref('none')
const nameLength = ref<'single' | 'double' | 'any'>('double')
const references = ref<string[]>(['wuxing', 'zodiac', 'sancai', 'constellation'])
const count = ref(20)
const wantNickname = ref(false)
const extra = ref('')
const catalog = ref<BabyNameReference[]>(FALLBACK_CATALOG)
const computing = ref(false)

const allRefsSelected = computed(() => catalog.value.every((r) => references.value.includes(r.key)))
const canNext = computed(() => !!surname.value.trim() && !!birthDate.value)
const canSubmit = computed(() => canNext.value && !computing.value)
const disableFuture = (date: Date) => date.getTime() > Date.now()

const toggleAllRefs = () => {
  references.value = allRefsSelected.value ? [] : catalog.value.map((r) => r.key)
}

const selectedRefLabels = computed(() =>
  catalog.value.filter((r) => references.value.includes(r.key)).map((r) => r.label),
)

const timeLabel = computed(() =>
  birthTime.value === 'none'
    ? '不确定(时柱按午时估算)'
    : (SHICHEN.find((t) => t.value === birthTime.value)?.label ?? birthTime.value),
)
const lengthLabel = computed(
  () => ({ single: '单字名', double: '双字名', any: '不限' })[nameLength.value],
)

const summary = computed(() => [
  { label: '姓氏', value: surname.value.trim() || '未填写' },
  { label: '性别', value: gender.value },
  { label: '出生日期', value: birthDate.value || '未填写' },
  { label: '出生时间', value: timeLabel.value },
  { label: '名字字数', value: lengthLabel.value },
  { label: '候选数量', value: `${count.value} 个` },
  { label: '民俗参考', value: selectedRefLabels.value.join('、') || '默认: 五行八字、生肖、三才五格、星座' },
  { label: '同步小名', value: wantNickname.value ? '需要(5 个)' : '不需要' },
])

onMounted(async () => {
  try {
    const list = await getBabyNameReferenceCatalog()
    if (list?.length) catalog.value = list
  } catch {
    // 接口不可用时保留兜底目录, 不阻断起名
  }
})

/** 严格推算: 先由后端代码算出命理数据, 再连同需求一起发给智能体 */
const doSubmit = async () => {
  if (!canSubmit.value) return
  computing.value = true
  const refs = references.value.length
    ? [...references.value]
    : ['wuxing', 'zodiac', 'sancai', 'constellation']
  const payload = {
    surname: surname.value.trim(),
    gender: gender.value,
    birth_date: birthDate.value,
    birth_time: birthTime.value === 'none' ? '' : birthTime.value,
    references: refs,
  }

  let chartText = ''
  try {
    const result = await computeBabyNameChart(payload)
    chartText = result?.text || ''
  } catch (error) {
    // 推算接口失败时降级: 由智能体调用同一套 Skill 取数(仍非模型猜测)
    console.error('起名基础推算失败:', error)
  }

  const lines = [
    '请帮我给宝宝起名，信息如下：',
    `- 姓氏：${payload.surname}`,
    `- 性别：${payload.gender}`,
    `- 公历出生日期：${payload.birth_date}`,
    `- 出生时间：${payload.birth_time ? `${timeLabel.value}（${payload.birth_time}）` : '不确定，可按午时估算'}`,
    `- 名字字数：${lengthLabel.value}`,
    `- 候选数量：${count.value} 个`,
    `- 民俗参考：${selectedRefLabels.value.join('、') || '五行八字、生肖、三才五格、星座'}`,
    `- 同步推荐小名：${wantNickname.value ? '需要（5 个）' : '不需要'}`,
  ]
  if (extra.value.trim()) lines.push(`- 补充要求：${extra.value.trim()}`)
  if (chartText) {
    lines.push(
      '',
      '【代码严格推算结果（后端规则引擎计算，请直接采用，勿自行推算或改写）】',
      chartText,
    )
  }
  emit('submit', lines.join('\n'))
  computing.value = false
}
</script>

<style scoped>
/* 分段选择(性别/字数): 等宽铺满, 修正 Element Plus 默认的紧凑宽度与负边距 */
.seg-group {
  display: flex;
  width: 100%;
}

.seg-group :deep(.el-radio-button) {
  flex: 1;
}

.seg-group :deep(.el-radio-button__inner) {
  width: 100%;
  padding-left: 0;
  padding-right: 0;
}

/* 底部按钮: 移动端等宽铺满, 桌面端按内容宽度; 去掉相邻按钮的默认左边距 */
.wizard-actions {
  display: flex;
  gap: 8px;
}

.wizard-actions :deep(.el-button) {
  flex: 1;
  margin-left: 0;
}

@media (min-width: 640px) {
  .wizard-actions :deep(.el-button) {
    flex: 0 0 auto;
    min-width: 96px;
  }
}

/* 手机端输入字号 >=16px, 避免 iOS 聚焦自动放大页面 */
@media (max-width: 640px) {
  :deep(.el-input__inner),
  :deep(.el-select__wrapper) {
    font-size: 16px;
  }
}

/* 民俗多选: 把 el-checkbox-button 改造成胶囊 chip, 选中态由组件自身管理(可靠取消) */
.ref-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.ref-group :deep(.el-checkbox-button) {
  margin: 0;
}

.ref-group :deep(.el-checkbox-button__inner) {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 36px;
  padding: 6px 12px;
  border: 1px solid var(--note-tint, #e7f3e9);
  border-radius: 9999px;
  background: transparent;
  color: var(--el-text-color-regular, #444);
  font-size: 13px;
  line-height: 1.4;
  box-shadow: none !important;
  transition: all 0.2s;
}

.ref-group :deep(.el-checkbox-button__inner:hover) {
  border-color: var(--note-green, #6cbf8f);
  background: var(--note-tint, #e7f3e9);
}

.ref-group :deep(.el-checkbox-button.is-checked .el-checkbox-button__inner) {
  border-color: var(--note-green, #6cbf8f);
  background: var(--note-tint, #e7f3e9);
  color: var(--note-green-deep, #3f7a52);
  font-weight: 500;
}

.ref-group :deep(.el-checkbox-button:first-child .el-checkbox-button__inner),
.ref-group :deep(.el-checkbox-button:last-child .el-checkbox-button__inner) {
  border-radius: 9999px;
}
</style>
