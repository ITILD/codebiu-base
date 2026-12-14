// 会话临时工作目录文件(上传附件 / AI 生成产物)的下载与预览判定
// 浏览器直链不携带令牌, 统一经 authFetch 取 blob 后在本地保存或预览
import { API_PREFIX, authFetch } from '@/common/api/authFetch'

/** 预览渲染方式: html=iframe 渲染 / image=图片 / pdf=PDF / office=文档渲染器 / text=纯文本 */
export type SandboxPreviewKind = 'html' | 'image' | 'pdf' | 'office' | 'text' | 'none'

const IMAGE_EXTS = new Set([
  'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'ico', 'tiff', 'tif', 'avif',
])
const OFFICE_EXTS = new Set([
  'docx', 'docm', 'doc', 'dot', 'rtf', 'odt',
  'xlsx', 'xlsm', 'xlsb', 'xls', 'pptx', 'pptm', 'ppsx',
])
const TEXT_EXTS = new Set([
  'txt', 'md', 'markdown', 'log', 'json', 'xml', 'yaml', 'yml', 'csv', 'tsv', 'css', 'js',
])

/** 扩展名(小写, 不含点) */
export const fileExtension = (name: string): string => {
  const idx = name.lastIndexOf('.')
  return idx > 0 ? name.slice(idx + 1).toLowerCase() : ''
}

/** 预览渲染方式(不支持的返回 none, 仅可下载) */
export const previewKind = (name: string): SandboxPreviewKind => {
  const ext = fileExtension(name)
  if (ext === 'html' || ext === 'htm') return 'html'
  if (IMAGE_EXTS.has(ext)) return 'image'
  if (ext === 'pdf') return 'pdf'
  if (OFFICE_EXTS.has(ext)) return 'office'
  if (TEXT_EXTS.has(ext)) return 'text'
  return 'none'
}

/** 从 Content-Disposition 解析服务端文件名(优先 RFC 5987 的 filename*) */
export const filenameFromDisposition = (disposition: string | null): string => {
  if (!disposition) return ''
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  if (utf8?.[1]) {
    try {
      return decodeURIComponent(utf8[1])
    } catch {
      return utf8[1]
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(disposition)
  return plain?.[1] ?? ''
}

/** 拉取会话工作目录文件(带鉴权; 失败抛出服务端 detail) */
export const fetchSandboxFile = async (url: string): Promise<Response> => {
  const response = await authFetch(`${API_PREFIX}${url}`)
  if (!response.ok) {
    let detail = `读取失败(${response.status})`
    try {
      const data = await response.json()
      detail = data?.detail ?? detail
    } catch {
      // 非 JSON 错误体: 保留状态码提示
    }
    throw new Error(detail)
  }
  return response
}

/** 下载单个文件(blob → objectURL, 文件名以服务端 Content-Disposition 为准) */
export const downloadSandboxFile = async (file: { name: string; url: string }): Promise<void> => {
  const response = await fetchSandboxFile(file.url)
  const blob = await response.blob()
  const name = filenameFromDisposition(response.headers.get('Content-Disposition')) || file.name
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  URL.revokeObjectURL(url)
}

/** 可读体积 */
export const formatFileSize = (size: number): string => {
  if (!size || size < 0) return ''
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
