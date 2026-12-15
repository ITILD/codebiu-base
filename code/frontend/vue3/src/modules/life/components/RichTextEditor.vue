<!-- 博客富文本编辑器(REQ-022): TipTap + Markdown 双向序列化; 选中文本 → AI 优化 / 生成配图; 选中图片 → AI 改图 -->
<template>
  <div class="rich-editor" :class="{ 'is-disabled': disabled }">
    <div v-if="editor" class="rich-editor__toolbar">
      <template v-for="item in toolbar" :key="item.key">
        <span v-if="item.kind === 'divider'" class="rich-editor__divider" />
        <button
          v-else
          type="button"
          class="rich-editor__btn"
          :class="{ 'is-active': tick >= 0 && item.active() }"
          :title="item.title"
          :disabled="disabled"
          @click="item.run()"
        >
          <i v-if="item.icon" :class="item.icon" />
          <span v-else class="rich-editor__label">{{ item.label }}</span>
        </button>
      </template>
      <span class="rich-editor__divider" />
      <button
        type="button" class="rich-editor__btn" title="上传图片(也可直接粘贴 / 拖拽)"
        :disabled="disabled || uploading" @click="fileInputRef?.click()"
      >
        <i :class="uploading ? 'i-ep-loading is-loading' : 'i-ep-picture'" />
      </button>
      <input
        ref="fileInputRef" type="file" hidden
        accept="image/png,image/jpeg,image/webp,image/gif" @change="onPickFile"
      />
    </div>

    <EditorContent v-if="editor" :editor="editor" class="rich-editor__content" />

    <!-- 选中文本时的 AI 浮动菜单(图片选中时不显示, 改图入口在图片节点上) -->
    <BubbleMenu v-if="editor" :editor="editor" :should-show="shouldShowAiMenu" class="rich-editor__bubble">
      <button type="button" class="rich-editor__bubble-btn" @click="openPolish">
        <i class="i-ep-magic-stick" />AI 优化
      </button>
      <button type="button" class="rich-editor__bubble-btn" @click="openImageForSelection">
        <i class="i-ep-picture-rounded" />生成配图
      </button>
    </BubbleMenu>

    <BlogAiPolishDialog ref="polishDialogRef" @apply="applyPolish" />
    <BlogAiImageDialog ref="imageDialogRef" @generated="onImageGenerated" />
  </div>
</template>

<script setup lang="ts">
import { EditorContent, VueNodeViewRenderer, useEditor } from '@tiptap/vue-3';
import { BubbleMenu } from '@tiptap/vue-3/menus';
import StarterKit from '@tiptap/starter-kit';
import Image from '@tiptap/extension-image';
import Placeholder from '@tiptap/extension-placeholder';
import { Markdown, type MarkdownStorage } from 'tiptap-markdown';
import { ElMessage } from 'element-plus';
import BlogAiPolishDialog from './BlogAiPolishDialog.vue';
import BlogAiImageDialog from './BlogAiImageDialog.vue';
import BlogImageView from './BlogImageView.vue';
import { uploadBlogImage } from '../api/life';
import {
  BLOG_EDITOR_AI_KEY, lifeImageEntryId, type BlogEditorAiBridge,
} from '../utils/blogImage';
import type { BlogAiImageResult } from '../types';

/** tiptap-markdown 未做 Storage 类型增强, 统一经此取编辑器 Markdown 存取器 */
const markdownOf = (ed: { storage: unknown }) =>
  (ed.storage as { markdown: MarkdownStorage }).markdown;

const props = withDefaults(
  defineProps<{ modelValue?: string; placeholder?: string; disabled?: boolean }>(),
  { modelValue: '', placeholder: '写下你的想法…', disabled: false },
);
const emit = defineEmits<{ 'update:modelValue': [value: string] }>();

/** 图片节点: 选中显示 AI 改图 / 删除; 只接受平台路径与外链, 不接受 base64 内联(正文体积) */
const BlogImage = Image.extend({
  addNodeView() {
    return VueNodeViewRenderer(BlogImageView);
  },
});

/** 工具栏状态刷新计数(editor.state 非 Vue 响应式, 事务后 +1 触发重渲染) */
const tick = ref(0);
const uploading = ref(false);
const fileInputRef = ref<HTMLInputElement>();
const polishDialogRef = ref<InstanceType<typeof BlogAiPolishDialog>>();
const imageDialogRef = ref<InstanceType<typeof BlogAiImageDialog>>();

/** 打开 AI 面板前记录的选区: 替换用 from/to, 配图插入到选区所在顶层块之后 */
type AiRange = { from: number; to: number; blockAfter: number };
let aiRange: AiRange | null = null;
/** 待改图节点位置(图片 NodeView 点击「AI 改图」时记录) */
let aiImagePos: number | null = null;

const editor = useEditor({
  content: props.modelValue,
  extensions: [
    StarterKit.configure({ heading: { levels: [2, 3] } }),
    Placeholder.configure({ placeholder: props.placeholder }),
    Markdown.configure({ html: false, transformPastedText: true, transformCopiedText: true }),
    BlogImage.configure({ inline: false, allowBase64: false }),
  ],
  editable: !props.disabled,
  editorProps: {
    attributes: { class: 'rich-editor__tiptap' },
    handlePaste: (_view, event: ClipboardEvent) => {
      const file = pickImageFile(event.clipboardData?.files);
      if (!file) return false;
      void uploadAndInsert(file);
      return true;
    },
    handleDrop: (_view, event: DragEvent, _slice, moved) => {
      if (moved) return false;
      const file = pickImageFile(event.dataTransfer?.files);
      if (!file) return false;
      void uploadAndInsert(file);
      return true;
    },
  },
  onUpdate: ({ editor: ed }) => {
    emit('update:modelValue', markdownOf(ed).getMarkdown());
  },
  onCreate: () => { tick.value++; },
  onSelectionUpdate: () => { tick.value++; },
  onTransaction: () => { tick.value++; },
});

// 外部赋值(打开文章 / 撤销到初值)时同步进编辑器; 与编辑器当前序列化结果一致则跳过, 避免光标跳动
watch(
  () => props.modelValue,
  (md) => {
    const ed = editor.value;
    if (!ed || md === undefined || md === markdownOf(ed).getMarkdown()) return;
    ed.commands.setContent(md, { emitUpdate: false });
  },
);
watch(
  () => props.disabled,
  (value) => { editor.value?.setEditable(!value); },
);

type ToolbarItem =
  | { kind: 'divider'; key: string }
  | { kind: 'button'; key: string; title: string; icon?: string; label?: string; run: () => void; active: () => boolean };

const toolbar = computed<ToolbarItem[]>(() => {
  const ed = editor.value;
  if (!ed) return [];
  const btn = (key: string, title: string, run: () => void, active: () => boolean = () => false, icon?: string, label?: string): ToolbarItem =>
    ({ kind: 'button', key, title, run, active, icon, label });
  return [
    btn('undo', '撤销', () => ed.chain().focus().undo().run(), () => false, 'i-ep-refresh-left'),
    btn('redo', '重做', () => ed.chain().focus().redo().run(), () => false, 'i-ep-refresh-right'),
    { kind: 'divider', key: 'd1' },
    btn('p', '正文', () => ed.chain().focus().setParagraph().run(), () => ed.isActive('paragraph'), undefined, 'T'),
    btn('h2', '标题', () => ed.chain().focus().toggleHeading({ level: 2 }).run(), () => ed.isActive('heading', { level: 2 }), undefined, 'H2'),
    btn('h3', '小标题', () => ed.chain().focus().toggleHeading({ level: 3 }).run(), () => ed.isActive('heading', { level: 3 }), undefined, 'H3'),
    { kind: 'divider', key: 'd2' },
    btn('bold', '加粗', () => ed.chain().focus().toggleBold().run(), () => ed.isActive('bold'), 'i-ep-bold'),
    btn('italic', '斜体', () => ed.chain().focus().toggleItalic().run(), () => ed.isActive('italic'), undefined, 'I'),
    btn('strike', '删除线', () => ed.chain().focus().toggleStrike().run(), () => ed.isActive('strike'), undefined, 'S'),
    btn('underline', '下划线', () => ed.chain().focus().toggleUnderline().run(), () => ed.isActive('underline'), undefined, 'U'),
    { kind: 'divider', key: 'd3' },
    btn('ul', '无序列表', () => ed.chain().focus().toggleBulletList().run(), () => ed.isActive('bulletList'), undefined, '•'),
    btn('ol', '有序列表', () => ed.chain().focus().toggleOrderedList().run(), () => ed.isActive('orderedList'), undefined, '1.'),
    btn('quote', '引用', () => ed.chain().focus().toggleBlockquote().run(), () => ed.isActive('blockquote'), undefined, '❝'),
    btn('code', '代码块', () => ed.chain().focus().toggleCodeBlock().run(), () => ed.isActive('codeBlock'), undefined, '</>'),
    btn('hr', '分割线', () => ed.chain().focus().setHorizontalRule().run(), () => false, undefined, '—'),
  ];
});

// ---------- 图片上传(工具栏 / 粘贴 / 拖拽) ----------

function pickImageFile(files: FileList | null | undefined): File | null {
  if (!files) return null;
  for (const file of Array.from(files)) {
    if (file.type.startsWith('image/')) return file;
  }
  return null;
}

async function uploadAndInsert(file: File) {
  uploading.value = true;
  try {
    const res = await uploadBlogImage(file);
    editor.value
      ?.chain()
      .focus()
      .setImage({ src: res.url, alt: file.name.replace(/\.[^.]+$/, '') })
      .run();
  } catch (error) {
    console.error('博客图片上传失败:', error);
    ElMessage.error('图片上传失败');
  } finally {
    uploading.value = false;
  }
}

const onPickFile = (event: Event) => {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (file) void uploadAndInsert(file);
  input.value = '';
};

// ---------- AI: 选中文本 → 优化 / 配图; 选中图片 → 改图 ----------

/** 仅在"有非空文本选区"时显示 AI 浮动菜单(代码块内不显示, 避免打断) */
const shouldShowAiMenu = ({ state }: { state: { selection: { from: number; to: number }; doc: { textBetween: (a: number, b: number, sep: string) => string } } }) => {
  const { from, to } = state.selection;
  if (to <= from || editor.value?.isActive('codeBlock') || editor.value?.isActive('image')) return false;
  return state.doc.textBetween(from, to, ' ').trim().length > 0;
};

const rememberRange = (): AiRange | null => {
  const ed = editor.value;
  if (!ed) return null;
  const { from, to, $from } = ed.state.selection;
  return { from, to, blockAfter: $from.after(1) };
};

const openPolish = () => {
  const ed = editor.value;
  const range = rememberRange();
  if (!ed || !range) return;
  aiRange = range;
  polishDialogRef.value?.open(ed.state.doc.textBetween(range.from, range.to, '\n'));
};

/** 结果是否为"单段纯文本": 行内替换, 不打断所在段落; 含块级 Markdown 则按块插入 */
const isPlainInline = (text: string) =>
  !/[\r\n]|^#{1,6}\s|^[-*+]\s|^\d+\.\s|^>\s|!\[|\]\(|`|\*\*|__/.test(text.trim());

const applyPolish = (text: string, mode: 'replace' | 'insert') => {
  const ed = editor.value;
  if (!ed || !aiRange) return;
  const { from, to, blockAfter } = aiRange;
  const content = text.trim();
  if (mode === 'replace' && isPlainInline(content)) {
    const $from = ed.state.doc.resolve(from);
    const $to = ed.state.doc.resolve(to);
    if ($from.sameParent($to) && $from.parent.isTextblock) {
      ed.chain().focus().insertContentAt({ from, to }, { type: 'text', text: content }).run();
      aiRange = null;
      return;
    }
  }
  // insertContentAt 收到字符串时由 tiptap-markdown 按 Markdown 解析: 替换选区时首段按行内并入所在段落,
  // 其余段落随后成块; 插入到段落之后时前置空行强制整段成块(tiptap-markdown 的行内归一化会跳过)
  const markdown = mode === 'replace' ? content : `\n\n${content}`;
  ed.chain().focus().insertContentAt(mode === 'replace' ? { from, to } : blockAfter, markdown).run();
  aiRange = null;
};

const openImageForSelection = () => {
  const ed = editor.value;
  const range = rememberRange();
  if (!ed || !range) return;
  aiRange = range;
  aiImagePos = null;
  imageDialogRef.value?.open({ mode: 'text', text: ed.state.doc.textBetween(range.from, range.to, '\n') });
};

/** 图片 NodeView → 编辑器: 记录节点位置, 改图结果原地替换 */
provide(BLOG_EDITOR_AI_KEY, {
  editImage: ({ pos, src }) => {
    const entryId = lifeImageEntryId(src);
    if (entryId === null) return;
    aiRange = null;
    aiImagePos = pos;
    imageDialogRef.value?.open({ mode: 'image', entryId, src });
  },
} satisfies BlogEditorAiBridge);

const onImageGenerated = (result: BlogAiImageResult, mode: 'text' | 'image') => {
  const ed = editor.value;
  if (!ed) return;
  if (mode === 'image') {
    const pos = aiImagePos;
    if (pos === null) return;
    ed.chain().command(({ tr }) => {
      const node = tr.doc.nodeAt(pos);
      if (!node || node.type.name !== 'image') return false;
      tr.setNodeMarkup(pos, undefined, {
        ...node.attrs,
        src: result.url,
        alt: result.revised_prompt || node.attrs.alt || result.prompt.slice(0, 100),
      });
      return true;
    }).run();
    aiImagePos = null;
    return;
  }
  const range = aiRange;
  if (!range) return;
  ed.chain().focus()
    .insertContentAt(range.blockAfter, { type: 'image', attrs: { src: result.url, alt: result.prompt.slice(0, 100) } })
    .run();
  aiRange = null;
};
</script>

<style scoped>
.rich-editor { border: 1px solid var(--el-border-color); border-radius: 6px; background: var(--el-bg-color); width: 100%; }
.rich-editor__toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 2px; padding: 6px 8px; border-bottom: 1px solid var(--el-border-color-lighter); background: var(--el-fill-color-lighter); border-radius: 6px 6px 0 0; }
.rich-editor__btn { height: 28px; min-width: 28px; padding: 0 6px; border: 0; border-radius: 4px; background: transparent; color: var(--el-text-color-regular); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; font-size: 14px; line-height: 1; }
.rich-editor__btn:hover:not(:disabled) { background: var(--el-fill-color); color: var(--el-text-color-primary); }
.rich-editor__btn.is-active { color: var(--el-color-primary); background: var(--el-color-primary-light-9); }
.rich-editor__btn:disabled { cursor: not-allowed; opacity: 0.5; }
.rich-editor__label { font-size: 12px; font-weight: 600; min-width: 16px; }
.rich-editor__divider { width: 1px; height: 18px; margin: 0 4px; background: var(--el-border-color); }
.rich-editor__content { padding: 8px 14px 14px; min-height: 360px; max-height: 60vh; overflow-y: auto; }
.rich-editor__bubble { display: flex; gap: 2px; padding: 4px; background: var(--el-bg-color-overlay); border: 1px solid var(--el-border-color-light); border-radius: 6px; box-shadow: var(--el-box-shadow-light); }
.rich-editor__bubble-btn { display: inline-flex; align-items: center; gap: 4px; height: 28px; padding: 0 10px; border: 0; border-radius: 4px; background: transparent; color: var(--el-text-color-regular); cursor: pointer; font-size: 13px; white-space: nowrap; }
.rich-editor__bubble-btn:hover { background: var(--el-color-primary-light-9); color: var(--el-color-primary); }
.rich-editor.is-disabled :deep(.rich-editor__tiptap) { opacity: 0.6; }

/* ProseMirror 生成的内容不在 scoped 范围, 经 :deep 统一排版 */
:deep(.rich-editor__tiptap) { outline: none; line-height: 1.75; font-size: 14px; color: var(--el-text-color-primary); word-break: break-word; }
:deep(.rich-editor__tiptap > * + *) { margin-top: 0.75em; }
:deep(.rich-editor__tiptap h2),
:deep(.rich-editor__tiptap h3) { font-weight: 600; line-height: 1.3; margin-top: 1.2em; }
:deep(.rich-editor__tiptap h2) { font-size: 1.35em; }
:deep(.rich-editor__tiptap h3) { font-size: 1.15em; }
:deep(.rich-editor__tiptap ul),
:deep(.rich-editor__tiptap ol) { padding-left: 1.4em; }
:deep(.rich-editor__tiptap blockquote) { border-left: 3px solid var(--el-border-color); padding-left: 10px; color: var(--el-text-color-secondary); }
:deep(.rich-editor__tiptap pre) { background: var(--el-fill-color-light); padding: 10px 12px; border-radius: 6px; overflow-x: auto; font-size: 13px; }
:deep(.rich-editor__tiptap code) { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.92em; background: var(--el-fill-color-light); padding: 1px 4px; border-radius: 3px; }
:deep(.rich-editor__tiptap pre code) { background: transparent; padding: 0; }
:deep(.rich-editor__tiptap hr) { border: 0; border-top: 1px solid var(--el-border-color); }
:deep(.rich-editor__tiptap a) { color: var(--el-color-primary); text-decoration: underline; }
:deep(.rich-editor__tiptap p.is-editor-empty:first-child::before) { content: attr(data-placeholder); color: var(--el-text-color-placeholder); pointer-events: none; float: left; height: 0; }
</style>
