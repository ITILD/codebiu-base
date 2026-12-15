/**
 * 博客图片鉴权解析(REQ-022)
 *
 * 正文以平台相对路径 /life/blog/image/<entry_id> 引用图片。登录态只走 Bearer 头,
 * `<img src>` 带不上令牌, 所以统一经 authFetch 取 blob → objectURL;
 * 按 entry_id 缓存 Promise, 多处引用同一张图只拉一次。
 */
import type { InjectionKey } from 'vue';
import { API_PREFIX, authFetch } from '@/common/api/authFetch';
import { BLOG_IMAGE_URL_PREFIX } from '../types';

/** 图片 NodeView → 编辑器的 AI 改图回调(pos 为节点在文档中的位置, 供结果原地替换) */
export interface BlogEditorAiBridge {
  editImage: (payload: { pos: number; src: string; alt: string }) => void;
}

export const BLOG_EDITOR_AI_KEY: InjectionKey<BlogEditorAiBridge> = Symbol('blog-editor-ai');

const ENTRY_ID_RE = /\/life\/blog\/image\/([A-Za-z0-9_-]+)/;

const blobCache = new Map<string, Promise<string>>();

/** 从任意图片 src(相对 / 带代理前缀 / 绝对)解析博客图片条目 ID; 非博客图片返回 null */
export const lifeImageEntryId = (src: string | undefined | null): string | null => {
  const matched = ENTRY_ID_RE.exec(src || '');
  return matched ? matched[1] : null;
};

/** 条目 ID → 正文引用路径 */
export const lifeImageUrl = (entryId: string) => `${BLOG_IMAGE_URL_PREFIX}${entryId}`;

/** 图片 src → 可直接给 `<img>` 的地址(博客图片为 objectURL, 外链 / data URL 原样返回) */
export const resolveImageSrc = (src: string): Promise<string> => {
  const entryId = lifeImageEntryId(src);
  if (!entryId) return Promise.resolve(src);
  let pending = blobCache.get(entryId);
  if (!pending) {
    pending = authFetch(`${API_PREFIX}${BLOG_IMAGE_URL_PREFIX}${entryId}`)
      .then(async (resp) => {
        if (!resp.ok) throw new Error(`图片加载失败(${resp.status})`);
        return URL.createObjectURL(await resp.blob());
      })
      .catch((error: unknown) => {
        // 失败不缓存, 下次(权限变化 / 网络恢复)可重试
        blobCache.delete(entryId);
        throw error;
      });
    blobCache.set(entryId, pending);
  }
  return pending;
};

/**
 * 阅读视图渲染前改写: `<img src="/life/blog/image/id">` → `src=""` + `data-life-image="id"` 占位,
 * 避免无鉴权的 img 请求直接打 401; 随后由 hydrateLifeImages 异步填充。
 */
export const prepareLifeImageHtml = (html: string): string =>
  html.replace(
    /<img([^>]*?)\ssrc="([^"]*\/life\/blog\/image\/[A-Za-z0-9_-]+)"([^>]*)>/g,
    (_match, before: string, url: string, after: string) =>
      `<img${before} src="" data-life-image="${lifeImageEntryId(url)}"${after}>`,
  );

/** 为容器内全部 data-life-image 占位填充 blob 地址(同一元素只触发一次) */
export const hydrateLifeImages = (root: HTMLElement | null | undefined): void => {
  if (!root) return;
  root.querySelectorAll<HTMLImageElement>('img[data-life-image]').forEach((img) => {
    if (img.dataset.hydrating === '1') return;
    img.dataset.hydrating = '1';
    resolveImageSrc(lifeImageUrl(img.dataset.lifeImage || ''))
      .then((url) => { img.src = url; })
      .catch(() => {
        img.dataset.hydrating = '0';
        img.alt = img.alt || '图片加载失败';
      });
  });
};
