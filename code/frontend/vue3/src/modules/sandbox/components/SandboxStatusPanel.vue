<template>
  <!-- 沙箱状态条(FEAT-SANDBOX-001): 生效后端 / 回退告警 / 后端可用性 / 会话概况 / 端到端探测 -->
  <div
    v-if="!forbidden"
    class="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded border border-[var(--el-border-color-lighter)] bg-[var(--el-fill-color-lighter)] px-3 py-2 text-sm"
  >
    <span class="inline-flex items-center gap-1 font-medium">
      <el-icon><Box /></el-icon>脚本沙箱
    </span>
    <el-skeleton v-if="loading" :rows="1" animated class="w-48" />
    <template v-else-if="status">
      <el-tag size="small" effect="dark" :type="statusTagType">
        {{ status.active_backend ? backendLabel(status.active_backend) : '无可用后端' }}
      </el-tag>
      <span
        v-if="status.fallback"
        class="text-xs text-[var(--el-color-warning)]"
      >配置后端 {{ backendLabel(status.configured_backend) }} 不可用，已回退本地</span>
      <span
        v-else-if="!status.active_backend"
        class="text-xs text-[var(--el-color-danger)]"
      >代码执行类能力将被跳过</span>

      <el-divider direction="vertical" />
      <el-tooltip
        v-for="(info, key) in status.backends" :key="key"
        :content="`${info.name}：${info.detail}`" placement="top"
      >
        <el-tag size="small" effect="plain" :type="info.available ? 'success' : 'info'" class="cursor-help">
          {{ backendLabel(key) }}
          <el-icon class="ml-0.5"><Check v-if="info.available" /><Close v-else /></el-icon>
        </el-tag>
      </el-tooltip>
      <span class="text-xs text-note-sub">
        超时 {{ status.timeout_s }}s · 输出 ≤ {{ status.max_output_kb }}KB · 并发 {{ status.max_concurrency }}
        · 会话 {{ status.sessions.open }}/{{ status.sessions.max }}
      </span>
    </template>

    <div class="flex-1" />
    <el-button
      v-if="canProbe" size="small" :loading="probing" :disabled="!status?.active_backend"
      @click="probe"
    >执行探测</el-button>
    <span
      v-if="probeResult"
      class="text-xs"
      :class="probeResult.ok ? 'text-[var(--el-color-success)]' : 'text-[var(--el-color-danger)]'"
    >
      {{ probeResult.ok
        ? `通过（${backendLabel(probeResult.backend)}，${probeResult.elapsed_ms}ms）`
        : `失败：${probeResult.error}` }}
    </span>
    <el-link v-if="canConfig" type="primary" underline="never" @click="router.push('/main/config')">
      <el-icon class="mr-0.5"><Setting /></el-icon>配置
    </el-link>
  </div>
</template>

<script setup lang="ts">
// 沙箱状态条: 数据源 module_sandbox 的 /sandbox/status(需 sandbox:session:read, 403 时整体隐藏);
// 探测走 /sandbox/probe(需 sandbox:session:exec); 配置入口为 通用配置→脚本沙箱
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { Box, Check, Close, Setting } from '@element-plus/icons-vue';
import { getSandboxStatus, probeSandbox } from '../api/sandbox';
import type { SandboxProbe, SandboxStatus } from '../types';
import { usePermission } from '@/common/composables/usePermission';

const router = useRouter();
const { hasPerm } = usePermission();
const canProbe = computed(() => hasPerm('sandbox:session:exec'));
const canConfig = computed(() => hasPerm('main:config'));

const status = ref<SandboxStatus | null>(null);
const loading = ref(false);
const forbidden = ref(false);
const probing = ref(false);
const probeResult = ref<SandboxProbe | null>(null);

const BACKEND_LABELS: Record<string, string> = {
  e2b: 'E2B 云沙箱',
  local: '本地临时目录',
};
const backendLabel = (key: string) => BACKEND_LABELS[key] ?? key;
/** 生效后端标签色: 回退→警告; 正常→成功; 无后端→危险 */
const statusTagType = computed(() => {
  if (!status.value?.active_backend) return 'danger';
  return status.value.fallback ? 'warning' : 'success';
});

const load = async () => {
  try {
    loading.value = true;
    forbidden.value = false;
    status.value = await getSandboxStatus();
  } catch (error) {
    // 403 属预期: sandbox 域权限默认不授予普通用户, 整条隐藏
    if ((error as { status?: number }).status === 403) {
      forbidden.value = true;
    } else {
      status.value = null;
    }
  } finally {
    loading.value = false;
  }
};

const probe = async () => {
  probing.value = true;
  probeResult.value = null;
  try {
    probeResult.value = await probeSandbox();
  } catch (error) {
    probeResult.value = {
      ok: false, backend: '', elapsed_ms: 0,
      error: error instanceof Error ? error.message : '探测失败',
    };
  } finally {
    probing.value = false;
  }
};

onMounted(load);
defineExpose({ reload: load });
</script>
