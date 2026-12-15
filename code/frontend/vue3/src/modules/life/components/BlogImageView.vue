<!-- 博客图片节点视图(REQ-022): 鉴权 blob 渲染; 选中后显示「AI 改图(图生图)」「删除」 -->
<template>
  <NodeViewWrapper class="blog-image" :class="{ 'is-selected': props.selected }">
    <div class="blog-image__box" contenteditable="false">
      <img
        v-if="displaySrc"
        :src="displaySrc"
        :alt="alt"
        class="blog-image__img"
        draggable="false"
        @click="onImageClick"
      />
      <div v-else class="blog-image__loading">
        <el-icon class="is-loading"><Loading /></el-icon>
      </div>
      <div v-if="props.selected" class="blog-image__actions">
        <el-button v-if="isLifeImage" size="small" type="primary" @click="onAiEdit">
          <i class="i-ep-magic-stick mr-1" />AI 改图
        </el-button>
        <el-button size="small" type="danger" plain @click="props.deleteNode()">删除</el-button>
      </div>
    </div>
  </NodeViewWrapper>
</template>

<script setup lang="ts">
import { NodeViewWrapper, type NodeViewProps } from '@tiptap/vue-3';
import { Loading } from '@element-plus/icons-vue';
import { BLOG_EDITOR_AI_KEY, lifeImageEntryId, resolveImageSrc } from '../utils/blogImage';

const props = defineProps<NodeViewProps>();
const ai = inject(BLOG_EDITOR_AI_KEY, null);

const attrs = computed(() => props.node.attrs as { src: string; alt?: string; title?: string });
const alt = computed(() => attrs.value.alt || '');
/** 只有落在本平台文件库的图片才能作参考图做图生图(外链无条目 ID) */
const isLifeImage = computed(() => lifeImageEntryId(attrs.value.src) !== null);

const displaySrc = ref('');
watch(
  () => attrs.value.src,
  async (src) => {
    displaySrc.value = src ? await resolveImageSrc(src).catch(() => '') : '';
  },
  { immediate: true },
);

const onAiEdit = () => {
  const pos = props.getPos();
  if (pos === undefined) return;
  ai?.editImage({ pos, src: attrs.value.src, alt: alt.value });
};

/** 点击图片即选中节点(TipTap v3 NodeView 无 selectNode, 经编辑器命令设 NodeSelection) */
const onImageClick = () => {
  const pos = props.getPos();
  if (pos === undefined) return;
  props.editor.chain().focus().setNodeSelection(pos).run();
};
</script>

<style scoped>
.blog-image { margin: 0.75em 0; }
.blog-image__box { position: relative; display: inline-block; max-width: 100%; }
.blog-image__img { display: block; max-width: 100%; max-height: 420px; border-radius: 6px; cursor: pointer; }
.is-selected .blog-image__img { outline: 2px solid var(--el-color-primary); outline-offset: 2px; }
.blog-image__loading { width: 120px; height: 60px; display: flex; align-items: center; justify-content: center; color: var(--el-text-color-placeholder); background: var(--el-fill-color-light); border-radius: 6px; }
.blog-image__actions { position: absolute; right: 8px; top: 8px; display: flex; gap: 6px; }
</style>
