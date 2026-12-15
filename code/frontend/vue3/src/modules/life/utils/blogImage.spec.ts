// 博客图片鉴权解析单测(REQ-022): 路径解析 / 阅读视图占位改写(与 marked + DOMPurify 串联) / 异步填充
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { marked } from 'marked'
import { sanitizeHtml } from '@/common/utils/sanitize'
import { hydrateLifeImages, lifeImageEntryId, lifeImageUrl, prepareLifeImageHtml, resolveImageSrc } from './blogImage'

const fetchMock = vi.fn()
vi.mock('@/common/api/authFetch', () => ({
  API_PREFIX: '/base_server',
  authFetch: (url: string) => fetchMock(url),
}))

describe('lifeImageEntryId', () => {
  it('从相对 / 带代理前缀 / 绝对地址解析条目 ID, 非博客图片返回 null', () => {
    expect(lifeImageEntryId('/life/blog/image/0a1b2c3d')).toBe('0a1b2c3d')
    expect(lifeImageEntryId('/base_server/life/blog/image/0a1b2c3d')).toBe('0a1b2c3d')
    expect(lifeImageEntryId('https://x.com/life/blog/image/abc_-1')).toBe('abc_-1')
    expect(lifeImageEntryId('https://x.com/a.png')).toBeNull()
    expect(lifeImageEntryId('')).toBeNull()
    expect(lifeImageUrl('abc')).toBe('/life/blog/image/abc')
  })
})

describe('prepareLifeImageHtml', () => {
  it('消毒后的 <img> 被改写为占位: src 清空 + data-life-image, 外链图片不动', () => {
    const md = '![配图](/life/blog/image/ff0011) ![外链](https://x.com/a.png)'
    const html = prepareLifeImageHtml(sanitizeHtml(marked.parse(md) as string))
    expect(html).toContain('data-life-image="ff0011"')
    expect(html).not.toContain('src="/life/blog/image/ff0011"')
    expect(html).toContain('src="https://x.com/a.png"')
  })
})

describe('resolveImageSrc / hydrateLifeImages', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('URL', { ...URL, createObjectURL: vi.fn(() => 'blob:mock') })
  })

  it('非博客图片原样返回, 博客图片经 authFetch 拉取并转 blob 地址', async () => {
    fetchMock.mockResolvedValue({ ok: true, blob: async () => new Blob(['img']) })
    expect(await resolveImageSrc('https://x.com/a.png')).toBe('https://x.com/a.png')
    expect(await resolveImageSrc('/life/blog/image/cached1')).toBe('blob:mock')
    // 同一条目只请求一次
    await resolveImageSrc('/life/blog/image/cached1')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledWith('/base_server/life/blog/image/cached1')
  })

  it('hydrateLifeImages 填充占位 img; 拉取失败时提示且允许重试', async () => {
    document.body.innerHTML = '<div><img src="" data-life-image="ok1" alt=""><img src="" data-life-image="bad1" alt=""></div>'
    fetchMock.mockImplementation((url: string) =>
      url.endsWith('ok1')
        ? Promise.resolve({ ok: true, blob: async () => new Blob(['img']) })
        : Promise.resolve({ ok: false, status: 403 }),
    )
    const root = document.body.firstElementChild as HTMLElement
    hydrateLifeImages(root)
    hydrateLifeImages(root) // 重复调用不重复触发请求
    expect(fetchMock).toHaveBeenCalledTimes(2)
    await new Promise((resolve) => setTimeout(resolve, 0))
    const [ok, bad] = root.querySelectorAll('img')
    expect(ok.getAttribute('src')).toBe('blob:mock')
    expect(bad.getAttribute('src')).toBe('')
    expect(bad.alt).toBe('图片加载失败')
  })
})
