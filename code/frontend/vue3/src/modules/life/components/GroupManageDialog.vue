<!-- 共享群组管理: 建群(选共享模块)/搜索用户生成7天邀请链接/成员维护/模块开关/解散 -->
<template>
  <el-dialog
    v-model="visible"
    title="共享群组"
    width="min(92vw, 760px)"
    :close-on-click-modal="false"
    destroy-on-close
    append-to-body
    class="group-dialog"
  >
    <div grid grid-cols-1 md:grid-cols-[250px_1fr] gap-4 min-h-96>
      <!-- 左侧: 建群 + 我的群组 -->
      <div flex flex-col gap-3 border-b md:border-b-0 md:border-r border-note pb-3 md:pb-0 md:pr-4>
        <div class="create-box">
          <el-input v-model="newName" placeholder="新群组名称" maxlength="100" @keyup.enter="handleCreate" />
          <div class="create-modules">
            <span>共享</span>
            <el-checkbox-group v-model="newModules" size="small">
              <el-checkbox-button v-for="m in moduleOptions" :key="m.key" :value="m.key">
                {{ m.label }}
              </el-checkbox-button>
            </el-checkbox-group>
          </div>
          <el-button type="primary" :loading="creating" @click="handleCreate">创建群组</el-button>
          <span class="create-hint">默认只共享博客，创建后可随时调整</span>
        </div>

        <el-scrollbar max-height="320px" mt-1>
          <div flex flex-col gap-1.5>
            <button
              v-for="g in groups" :key="g.id"
              type="button" class="group-item" :class="{ 'is-active': g.id === activeId }"
              @click="selectGroup(g.id)"
            >
              <div flex items-center gap-2 min-w-0>
                <span class="group-avatar">{{ g.name.slice(0, 1) }}</span>
                <span truncate text-sm font-medium>{{ g.name }}</span>
              </div>
              <span class="group-count">{{ g.member_count }} 人</span>
            </button>
            <el-empty v-if="!groups.length" description="还没有群组" :image-size="60" />
          </div>
        </el-scrollbar>
      </div>

      <!-- 右侧: 群组详情 -->
      <div flex flex-col gap-3 min-w-0>
        <template v-if="activeGroup">
          <div flex flex-wrap items-center gap-2>
            <span text-lg font-semibold>{{ activeGroup.name }}</span>
            <el-tag size="small" :type="activeGroup.my_role === 'owner' ? 'warning' : 'info'" effect="plain">
              {{ activeGroup.my_role === 'owner' ? '群主' : '成员' }}
            </el-tag>
            <div flex-1 />
            <el-button v-if="isOwner" link @click="handleRename">重命名</el-button>
            <el-button v-if="isOwner" link type="danger" @click="handleDelete">解散</el-button>
          </div>

          <!-- 共享模块开关 -->
          <div class="setting-card">
            <div class="setting-head">
              <span class="setting-title">共享内容</span>
              <el-tag v-if="isOwner" size="small" type="warning" effect="plain">群主可修改</el-tag>
            </div>
            <el-checkbox-group
              v-if="isOwner"
              v-model="sharingModules"
              size="small"
              :disabled="savingModules"
              @change="handleSharingChange"
            >
              <el-checkbox-button v-for="m in moduleOptions" :key="m.key" :value="m.key">
                {{ m.label }}
              </el-checkbox-button>
            </el-checkbox-group>
            <div v-else class="module-tags">
              <el-tag v-for="m in activeGroup.modules" :key="m" size="small" effect="plain">
                {{ moduleLabel(m) }}
              </el-tag>
              <span v-if="!activeGroup.modules.length" class="hint-text">群主暂未开启共享</span>
            </div>
            <p class="setting-hint">
              关闭某模块后，成员立即看不到该模块的共享内容，但数据不会删除；隐秘内容永远不共享。
            </p>
          </div>

          <!-- 搜索用户 + 邀请链接 -->
          <div class="invite-card">
            <div class="setting-head">
              <span class="setting-title">邀请成员</span>
              <span class="hint-text">链接默认 7 天有效</span>
            </div>
            <div class="invite-row">
              <el-select
                v-model="selectedInviteeId"
                filterable
                remote
                clearable
                reserve-keyword
                :remote-method="handleSearch"
                :loading="searchLoading"
                placeholder="搜索用户名或昵称"
                class="invite-select"
              >
                <el-option
                  v-for="u in searchOptions"
                  :key="u.user_id"
                  :label="`${u.name} (@${u.username})`"
                  :value="u.user_id"
                />
              </el-select>
              <el-button
                type="primary"
                :loading="generating"
                :disabled="!selectedInviteeId"
                @click="handleGenerateInvite"
              >生成链接</el-button>
            </div>
            <div v-if="inviteResult" class="invite-result">
              <div class="invite-result-head">
                <span>邀请文案</span>
                <span class="hint-text">含说明和链接，复制后直接发给对方</span>
              </div>
              <el-input type="textarea" :rows="5" readonly :model-value="inviteMessage" />
              <div class="invite-actions">
                <el-button type="primary" size="small" @click="copyInvite">复制邀请文案</el-button>
                <el-button v-if="canShare" size="small" @click="shareInvite">系统分享</el-button>
              </div>
              <p class="setting-hint">
                发给「{{ inviteResult.invitee.name }}」；对方点击链接并确认后才会加入，不会自动入群。
              </p>
            </div>
          </div>

          <div class="import-card">
            <div flex flex-col gap-0.5 min-w-0>
              <span text-sm font-medium>合并个人数据</span>
              <span text-xs text-note-sub>把尚未共享且非隐秘的博客、日程、记账一次性加入本群组</span>
            </div>
            <el-button size="small" type="primary" plain :loading="importing" @click="handleImport">
              合并
            </el-button>
          </div>

          <div flex items-center gap-2>
            <span text-sm font-medium>成员 {{ members.length }}</span>
            <div flex-1 />
            <span class="hint-text">成员也可邀请新用户</span>
          </div>

          <el-scrollbar max-height="240px">
            <div flex flex-col gap-1.5>
              <div v-for="m in members" :key="m.user_id" class="member-row">
                <span class="member-avatar">{{ m.name.slice(0, 1) }}</span>
                <span text-sm>{{ m.name }}</span>
                <el-tag v-if="m.role === 'owner'" size="small" type="warning" effect="plain">群主</el-tag>
                <div flex-1 />
                <el-button
                  v-if="isOwner && m.role !== 'owner'"
                  link type="danger" size="small" @click="handleRemoveMember(m)"
                >
                  移除
                </el-button>
              </div>
            </div>
          </el-scrollbar>

          <p text-xs text-note-sub m-0 leading-relaxed>
            成员退出或群组解散时，其共享内容会自动还原为个人数据；隐秘内容始终仅本人可见。
          </p>
        </template>
        <el-empty v-else description="选择或创建一个群组" />
      </div>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  listGroups, createGroup, renameGroup, deleteGroup,
  listGroupMembers, removeGroupMember, importPersonalToGroup,
  searchInviteUsers, createGroupInvite, updateGroupSharing,
} from '../api/life'
import type {
  LifeGroup, LifeGroupMember, LifeGroupModule, InviteeUser, GroupInvite,
} from '../types'

const emit = defineEmits<{ changed: [] }>()

const moduleOptions: { key: LifeGroupModule; label: string }[] = [
  { key: 'blog', label: '博客' },
  { key: 'schedule', label: '日程' },
  { key: 'account', label: '记账' },
]

const visible = ref(false)
const groups = ref<LifeGroup[]>([])
const members = ref<LifeGroupMember[]>([])
const activeId = ref('')
const newName = ref('')
const newModules = ref<LifeGroupModule[]>(['blog'])
const creating = ref(false)
const importing = ref(false)
const savingModules = ref(false)
const sharingModules = ref<LifeGroupModule[]>([])

const searchLoading = ref(false)
const searchOptions = ref<InviteeUser[]>([])
const selectedInviteeId = ref('')
const generating = ref(false)
const inviteResult = ref<GroupInvite | null>(null)
let searchTimer: ReturnType<typeof setTimeout> | undefined

const activeGroup = computed(() => groups.value.find((g) => g.id === activeId.value) || null)
const isOwner = computed(() => activeGroup.value?.my_role === 'owner')
const canShare = typeof navigator !== 'undefined' && !!navigator.share
const inviteUrl = computed(() => {
  if (!inviteResult.value) return ''
  const origin = typeof window !== 'undefined' ? window.location.origin : ''
  return `${origin}${inviteResult.value.join_path}`
})
const inviteMessage = computed(() => {
  const data = inviteResult.value
  if (!data) return ''
  const modules = data.modules.length
    ? data.modules.map((m) => moduleLabel(m)).join('、')
    : '暂未开启'
  return [
    `【生活共享】${data.inviter_name} 邀请你加入共享群组「${data.group_name}」`,
    `共享内容：${modules}（群组 ${data.member_count} 人）`,
    `有效期至 ${formatTime(data.expires_at)}（${data.expires_in_days} 天）`,
    '加入前可查看群组信息并确认，点击链接：',
    inviteUrl.value,
    '本邀请仅用于加入群组，不会索取账号密码或验证码。',
    '如非本人邀请请忽略。',
  ].join('\n')
})

watch(
  () => activeGroup.value?.id,
  () => {
    sharingModules.value = [...(activeGroup.value?.modules || [])]
    selectedInviteeId.value = ''
    searchOptions.value = []
    inviteResult.value = null
  },
  { immediate: true },
)

const moduleLabel = (key: LifeGroupModule) =>
  moduleOptions.find((m) => m.key === key)?.label || key

const formatTime = (value: string) => {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN')
}

const open = async () => {
  visible.value = true
  newName.value = ''
  newModules.value = ['blog']
  selectedInviteeId.value = ''
  searchOptions.value = []
  inviteResult.value = null
  await loadGroups()
}

const loadGroups = async () => {
  try {
    groups.value = await listGroups()
    if (!groups.value.some((g) => g.id === activeId.value)) {
      activeId.value = groups.value[0]?.id ?? ''
    }
    if (activeId.value) await loadMembers()
  } catch (error) {
    console.error('加载群组失败:', error)
    ElMessage.error('加载群组失败')
  }
}

const loadMembers = async () => {
  if (!activeId.value) {
    members.value = []
    return
  }
  try {
    members.value = await listGroupMembers(activeId.value)
  } catch (error) {
    console.error('加载成员失败:', error)
  }
}

const selectGroup = async (id: string) => {
  activeId.value = id
  await loadMembers()
}

const handleCreate = async () => {
  const name = newName.value.trim()
  if (!name) {
    ElMessage.warning('请输入群组名称')
    return
  }
  creating.value = true
  try {
    const group = await createGroup(name, newModules.value.length ? newModules.value : ['blog'])
    ElMessage.success('群组已创建')
    newName.value = ''
    newModules.value = ['blog']
    activeId.value = group.id
    await loadGroups()
    emit('changed')
  } catch (error) {
    console.error('创建群组失败:', error)
    ElMessage.error('创建失败')
  } finally {
    creating.value = false
  }
}

const handleSharingChange = async () => {
  if (!activeGroup.value || !isOwner.value) return
  savingModules.value = true
  try {
    const updated = await updateGroupSharing(activeGroup.value.id, sharingModules.value)
    const index = groups.value.findIndex((g) => g.id === updated.id)
    if (index >= 0) groups.value[index] = updated
    ElMessage.success(sharingModules.value.length ? '共享设置已更新' : '已暂停全部共享')
    emit('changed')
  } catch (error) {
    console.error('更新共享设置失败:', error)
    ElMessage.error('更新失败')
    sharingModules.value = [...(activeGroup.value.modules || [])]
  } finally {
    savingModules.value = false
  }
}

const handleSearch = (keyword: string) => {
  if (searchTimer) clearTimeout(searchTimer)
  const text = keyword.trim()
  if (!text || !activeGroup.value) {
    searchOptions.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    const groupId = activeGroup.value?.id
    searchLoading.value = true
    try {
      searchOptions.value = await searchInviteUsers(text, groupId)
    } catch (error) {
      console.error('搜索用户失败:', error)
      searchOptions.value = []
    } finally {
      searchLoading.value = false
    }
  }, 250)
}

const handleGenerateInvite = async () => {
  if (!activeGroup.value || !selectedInviteeId.value) return
  generating.value = true
  try {
    inviteResult.value = await createGroupInvite(
      activeGroup.value.id, selectedInviteeId.value, 7,
    )
    ElMessage.success('邀请链接已生成')
  } catch (error) {
    console.error('生成邀请链接失败:', error)
    ElMessage.error('生成失败：该用户可能已在群组中')
  } finally {
    generating.value = false
  }
}

const copyInvite = async () => {
  if (!inviteMessage.value) return
  try {
    await navigator.clipboard.writeText(inviteMessage.value)
    ElMessage.success('邀请说明和链接已复制')
  } catch {
    ElMessage.warning('复制失败，请长按文案手动复制')
  }
}

const shareInvite = async () => {
  if (!inviteResult.value) return
  try {
    await navigator.share({
      title: `加入共享群组「${inviteResult.value.group_name}」`,
      text: inviteMessage.value,
    })
  } catch {
    // 用户取消系统分享时静默
  }
}

const handleRename = async () => {
  if (!activeGroup.value) return
  try {
    const { value } = await ElMessageBox.prompt('输入新名称', '重命名群组', {
      inputValue: activeGroup.value.name,
      inputPattern: /\S+/,
      inputErrorMessage: '名称不能为空',
    })
    await renameGroup(activeGroup.value.id, value.trim())
    ElMessage.success('已重命名')
    await loadGroups()
    emit('changed')
  } catch (error) {
    if (error !== 'cancel') console.error('重命名失败:', error)
  }
}

const handleDelete = async () => {
  if (!activeGroup.value) return
  try {
    await ElMessageBox.confirm(
      `确定解散「${activeGroup.value.name}」吗？共享内容会还原为个人数据。`,
      '解散群组',
      { type: 'warning', confirmButtonText: '解散', cancelButtonText: '取消' },
    )
    await deleteGroup(activeGroup.value.id)
    ElMessage.success('已解散')
    activeId.value = ''
    await loadGroups()
    emit('changed')
  } catch (error) {
    if (error !== 'cancel') console.error('解散群组失败:', error)
  }
}

const handleImport = async () => {
  if (!activeGroup.value) return
  try {
    await ElMessageBox.confirm(
      '把你自己尚未共享且非隐秘的博客、日程、记账合并到本群组？合并后群组成员将可见。',
      '合并个人数据',
      { type: 'warning', confirmButtonText: '合并', cancelButtonText: '取消' },
    )
    importing.value = true
    const res = await importPersonalToGroup(activeGroup.value.id)
    const total = Object.values(res.counts || {}).reduce((a, b) => a + b, 0)
    ElMessage.success(total ? `已合并 ${total} 条记录` : '没有需要合并的数据')
    emit('changed')
  } catch (error) {
    if (error !== 'cancel') console.error('合并个人数据失败:', error)
  } finally {
    importing.value = false
  }
}

const handleRemoveMember = async (member: LifeGroupMember) => {
  if (!activeGroup.value) return
  try {
    await ElMessageBox.confirm(
      `移除成员「${member.name}」？其在该群组共享的内容会还原为个人数据。`,
      '移除成员',
      { type: 'warning', confirmButtonText: '移除', cancelButtonText: '取消' },
    )
    await removeGroupMember(activeGroup.value.id, member.user_id)
    ElMessage.success('已移除')
    await loadGroups()
    emit('changed')
  } catch (error) {
    if (error !== 'cancel') console.error('移除成员失败:', error)
  }
}

defineExpose({ open })
</script>

<style scoped>
.group-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 12px;
  background: transparent;
  color: var(--note-text);
  cursor: pointer;
  text-align: left;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.group-item:hover {
  background: var(--note-tint);
}
.group-item.is-active {
  background: color-mix(in srgb, var(--note-green) 10%, transparent);
  border-color: var(--note-green);
}
.group-avatar,
.member-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--note-green);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  flex-shrink: 0;
}
.group-count {
  font-size: 12px;
  color: var(--note-sub);
  flex-shrink: 0;
}
.create-box {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border-radius: 14px;
  background: var(--note-tint);
}
.create-modules {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--note-sub);
}
.create-hint {
  font-size: 11px;
  color: var(--note-sub);
  line-height: 1.4;
}
.setting-card,
.invite-card,
.import-card {
  padding: 12px 14px;
  border-radius: 14px;
  background: var(--note-tint);
}
.import-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: transparent;
  border: 1px dashed color-mix(in srgb, var(--note-green) 35%, transparent);
}
.setting-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.setting-title {
  font-size: 13px;
  font-weight: 600;
}
.setting-hint {
  margin: 8px 0 0;
  font-size: 11px;
  line-height: 1.5;
  color: var(--note-sub);
}
.hint-text {
  font-size: 11px;
  color: var(--note-sub);
}
.module-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.invite-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.invite-select {
  flex: 1;
  min-width: 0;
}
.invite-result {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.invite-result-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
}
.invite-result :deep(.el-textarea__inner) {
  font-size: 12px;
  line-height: 1.65;
  color: var(--note-text);
  background: var(--note-card);
}
.invite-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.member-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 10px;
  background: var(--note-card);
}
@media (max-width: 640px) {
  .invite-row {
    flex-wrap: wrap;
  }
  .invite-select {
    flex: 1 1 100%;
  }
  .invite-result {
    flex-wrap: wrap;
  }
  .invite-actions :deep(.el-button) {
    flex: 1 1 auto;
  }
}
</style>
