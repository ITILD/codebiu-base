<!-- 邀请链接落地页: 展示群组与邀请人, 由受邀用户确认是否加入 -->
<template>
  <div class="join-page">
    <div class="join-card">
      <div class="join-brand">生活共享</div>

      <el-skeleton v-if="loading" :rows="5" animated />

      <div v-else-if="error" class="join-error">
        <el-icon class="join-error-icon"><WarningFilled /></el-icon>
        <h2>邀请无法使用</h2>
        <p>{{ error }}</p>
        <el-button type="primary" @click="goHome">返回首页</el-button>
      </div>

      <template v-else-if="preview">
        <div class="join-head">
          <span class="join-avatar">{{ preview.group_name.slice(0, 1) }}</span>
          <div class="join-title">
            <span class="join-kicker">{{ preview.inviter_name }} 邀请你加入</span>
            <h2>{{ preview.group_name }}</h2>
          </div>
        </div>

        <div class="join-meta">
          <span>{{ preview.member_count }} 位成员</span>
          <span class="join-dot" />
          <span>有效期至 {{ formatTime(preview.expires_at) }}</span>
        </div>

        <div class="join-modules">
          <span class="join-label">共享内容</span>
          <el-tag v-for="m in preview.modules" :key="m" size="small" effect="plain">
            {{ moduleLabel(m) }}
          </el-tag>
          <span v-if="!preview.modules.length" class="join-hint">群主暂未开启共享</span>
        </div>

        <p class="join-note">
          加入后可查看群主开启的共享内容；隐秘内容始终仅本人可见。<br />
          本页面仅用于群组邀请，不会索取账号密码或验证码。
        </p>

        <div class="join-actions">
          <template v-if="preview.can_join">
            <el-button type="primary" size="large" :loading="joining" @click="accept">加入群组</el-button>
            <el-button size="large" :loading="declining" @click="decline">暂不加入</el-button>
          </template>
          <template v-else-if="preview.already_member">
            <el-button type="primary" size="large" @click="goLife">进入群组</el-button>
          </template>
          <template v-else>
            <span class="join-hint">{{ preview.message || '该邀请当前不可用' }}</span>
            <el-button size="large" @click="goHome">返回首页</el-button>
          </template>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { WarningFilled } from '@element-plus/icons-vue'
import {
  previewGroupInvite, acceptGroupInvite, declineGroupInvite,
} from '../api/life'
import type { InvitePreview, LifeGroupModule } from '../types'

const route = useRoute()
const router = useRouter()

const loading = ref(true)
const error = ref('')
const preview = ref<InvitePreview | null>(null)
const joining = ref(false)
const declining = ref(false)

const token = computed(() => String(route.query.token || ''))

const moduleLabels: Record<LifeGroupModule, string> = {
  blog: '博客',
  schedule: '日程',
  account: '记账',
}
const moduleLabel = (key: LifeGroupModule) => moduleLabels[key] || key

const formatTime = (value: string) => {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN')
}

const load = async () => {
  if (!token.value) {
    error.value = '邀请链接缺少令牌，请让邀请人重新分享'
    loading.value = false
    return
  }
  try {
    preview.value = await previewGroupInvite(token.value)
  } catch (err) {
    const message = err instanceof Error ? err.message : ''
    error.value = message || '邀请链接无效或已过期'
  } finally {
    loading.value = false
  }
}

const accept = async () => {
  if (!preview.value) return
  joining.value = true
  try {
    const group = await acceptGroupInvite(token.value)
    ElMessage.success(`已加入「${group.name}」`)
    router.replace({ path: '/life', query: { group: group.id } })
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '加入失败')
  } finally {
    joining.value = false
  }
}

const decline = async () => {
  declining.value = true
  try {
    await declineGroupInvite(token.value)
    ElMessage.info('已拒绝邀请')
  } catch {
    // 已失效等场景直接返回首页
  } finally {
    declining.value = false
    router.replace('/')
  }
}

const goLife = () => {
  if (!preview.value) return
  router.replace({ path: '/life', query: { group: preview.value.group_id } })
}

const goHome = () => router.replace('/')

onMounted(load)
</script>

<style scoped>
.join-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
  background:
    radial-gradient(circle at 20% 15%, color-mix(in srgb, var(--note-green) 14%, transparent), transparent 42%),
    var(--note-soft);
}
.join-card {
  width: min(100%, 460px);
  padding: 26px 24px;
  border-radius: 22px;
  background: var(--note-card);
  box-shadow: 0 18px 50px color-mix(in srgb, var(--note-text) 10%, transparent);
}
.join-brand {
  font-size: 12px;
  letter-spacing: 3px;
  color: var(--note-green);
  font-weight: 600;
  margin-bottom: 18px;
}
.join-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.join-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 52px;
  height: 52px;
  border-radius: 16px;
  background: var(--note-green);
  color: #fff;
  font-size: 22px;
  font-weight: 700;
  flex-shrink: 0;
}
.join-title h2 {
  margin: 2px 0 0;
  font-size: 20px;
  line-height: 1.25;
}
.join-kicker {
  font-size: 12px;
  color: var(--note-sub);
}
.join-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
  font-size: 12px;
  color: var(--note-sub);
}
.join-dot {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: var(--note-sub);
  opacity: 0.6;
}
.join-modules {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 16px;
}
.join-label {
  font-size: 12px;
  color: var(--note-sub);
  margin-right: 2px;
}
.join-note {
  margin: 16px 0 0;
  padding: 12px 14px;
  border-radius: 12px;
  background: var(--note-tint);
  font-size: 12px;
  line-height: 1.6;
  color: var(--note-sub);
}
.join-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 20px;
}
.join-actions :deep(.el-button) {
  flex: 1 1 auto;
}
.join-hint {
  font-size: 12px;
  color: var(--note-sub);
}
.join-error {
  text-align: center;
  padding: 8px 0 4px;
}
.join-error-icon {
  font-size: 40px;
  color: var(--el-color-warning);
}
.join-error h2 {
  margin: 10px 0 6px;
  font-size: 18px;
}
.join-error p {
  margin: 0 0 18px;
  font-size: 13px;
  color: var(--note-sub);
  line-height: 1.6;
}
@media (max-width: 480px) {
  .join-card {
    padding: 22px 18px;
    border-radius: 18px;
  }
  .join-actions :deep(.el-button) {
    flex: 1 1 100%;
  }
}
</style>
