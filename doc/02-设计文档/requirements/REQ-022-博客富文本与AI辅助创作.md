# REQ-022 博客富文本编辑与 AI 辅助创作（富文本增删图片 · 选中文本 AI 润色 · 选中文本生成配图 · 选中图片 AI 改图）

> 状态：**已批准 → 已交付（批次 1）** ｜ 类型：普通业务（复用能力层）｜ 关联：04 §2.8 / §11.6、FEAT-LIFE-001~003、`module_ai`（chat / image）、`module_file`（统一存储）

## 0. 一句话结论

博客正文保持 **Markdown 单一存储**（`content_md`，零表结构变更），编辑器从纯文本域升级为 **TipTap 富文本编辑器 + tiptap-markdown 双向序列化**；
AI 能力不在 `module_life` 内重复实现，由 `BlogAiService` 组合既有能力层：`module_ai.LLMService`（chat 润色 / `generate_image` 文生图与图生图）+ `module_file.FileService`（图片持久化到统一存储）。生成的图片**服务端落库**后再回传，避免模型侧临时 URL（约 24 小时）失效。

## 1. 背景与问题

| 现状 | 位置 | 问题 |
|---|---|---|
| 正文只能纯文本域输入 Markdown，无法插图片、无格式工具栏 | `modules/life/components/BlogEditDialog.vue` | 「图片等富文本编辑增删」无法完成 |
| 平台已有 chat 与文生图/图生图能力，但博客未接入 | `module_ai/controller/llm.py`（`/ai/llm/chat`、`/ai/llm/image`） | 写作过程中无法就地润色、配图、改图 |
| 生图结果为临时 URL | `ImageResultItem.url` | 直接写入正文会在次日失效 |
| 登录态仅 Bearer 头，`<img src>` 无法携带 | `module_authorization/dependencies/auth.py` | 博客图片不能直接用 `<img src="/file/...">` |

## 2. 架构归类（04 §2.8 判定树）

Q3 → **能力层 Service + 暴露层 Controller（普通业务，不进入 Skill 抽象）**；跨模块只依赖 `module_ai` / `module_file` 的 **service + dependencies**（与 `module_main/service/codegen.py` 同一先例）。

```text
暴露层   module_life/controller/blog_ai.py   POST /life/blog/image(上传) · GET /life/blog/image/{id}(鉴权读图)
                                            POST /life/blog/ai/polish · POST /life/blog/ai/image
能力层   module_life/service/blog_ai.py      BlogAiService: 提示词组装 / 参考图转 data URL / 结果落库 / 可见性判定
         ┌──────────────┬──────────────────┐
   module_ai.LLMService        module_file.FileService
   chat_completion(用户绑定→默认)  ensure_module_root("life") / ensure_folder(<user_id>) / upload_file
   generate_image(image=参考图)
```

## 3. 数据与存储

| 对象 | 变更 | 说明 |
|---|---|---|
| `life_blog_post` | **不改表** | 正文仍为 `content_md`；图片以 `![alt](/life/blog/image/{entry_id})` 引用（平台相对资源路径，不含 `/base_server` 前缀） |
| 文件库 `/博客图片/<user_id>/` | 新增业务条目 | `source_module = "life"`，`user_id` = 创建者；文件名 `upload_<8hex>.<ext>` / `ai_<8hex>.png`；内容哈希去重沿用 |
| 模型绑定 | 不改 | chat / image 均按「用户绑定 → 默认公共模型」解析（`ModelEntryService.resolve_config` / `LLMService._image_config`） |

**图片可见性**（`GET /life/blog/image/{entry_id}`，需登录）：条目必须 `source_module == "life"`，且满足其一：① 条目创建者本人；② 当前用户可见的某篇文章引用了该图（本人全部 / 公开广场 `is_public ∧ !is_private` / 所属群组共享 `group_id ∈ 我的群组 ∧ !is_private`，`LifeDao.exists_visible_image_reference` 单条 SQL）。编辑中尚未保存的新图只有创建者可见，保存后随文章可见范围放开。

## 4. API

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| POST | `/life/blog/image`（multipart `file`） | 登录 | 上传本地图片（png/jpg/jpeg/webp/gif，≤ 10MB）→ `{entry_id, url}` |
| GET | `/life/blog/image/{entry_id}` | 登录 + §3 可见性 | 内联流式读图（同源，不走 S3 302）；不可见 403、非 life 条目 404 |
| POST | `/life/blog/ai/polish` `{text, instruction}` | 登录 | 选中文本 → chat 优化，非流式；`instruction` 为空默认「润色」；返回 `{text, model, elapsed}` |
| POST | `/life/blog/ai/image` `{prompt, image_entry_id?, size?}` | 登录 | 文生图；传 `image_entry_id` 即**图生图改图**（读库内原图转 data URL 作参考）。结果服务端下载后落库 → `{entry_id, url, revised_prompt, model, elapsed}` |

错误口径：`ValueError` → 400（输入问题），`BusinessError` → 400（未配置模型 / 上游失败的可读提示），`NotFoundError` → 404，`ForbiddenError` → 403。生图用量旁路记账沿用 `ChatUsageRecorder.record_call`（image 按张，与 `/ai/llm/image` 一致；chat 润色属 token 计费口径，不按次重复记账），失败不影响主流程。

## 5. 前端（vue3，`modules/life`）

| 组件 | 职责 |
|---|---|
| `components/RichTextEditor.vue`（`defineAsyncComponent` 惰性加载，编辑器依赖独立分包） | TipTap v3：StarterKit + Image + Placeholder + `tiptap-markdown`（存取均为 Markdown，粘贴 Markdown 自动转换）；工具栏（标题/加粗/斜体/删除线/下划线/列表/引用/代码/分割线/撤销重做/上传图片）；**BubbleMenu** 仅在有文本选区时显示「AI 优化」「生成配图」；图片 NodeView 选中时显示「AI 改图」「删除」 |
| `components/BlogAiPolishDialog.vue` | 预设指令（润色 / 扩写 / 缩写 / 更正式 / 纠错）+ 自定义指令 → 结果预览 → 「替换选中文本」/「在选中文本后插入」/ 复制 / 放弃；打开前记录编辑器选区 `from/to`，应用时按结果形态决定插入为行内文本（单段纯文本）或 HTML（含块级 Markdown） |
| `components/BlogAiImageDialog.vue` | 文本配图：提示词预填选中文本，成功后在选区所在段落**下方**插入图片节点；图片改图：输入修改指令，成功后原地替换该图 `src`（旧图文件保留在文件库，支持撤销恢复） |
| `utils/blogImage.ts` | 平台图片路径 ↔ entry_id 解析；`authFetch` 拉取 blob → `URL.createObjectURL`（按 entry_id 缓存 Promise）；阅读视图 `prepareLifeImageHtml` 把 `![](/life/blog/image/id)` 产生的 `<img>` 改写为 `data-life-image` 占位，再由 `useLifeImageResolver` 异步填充，避免无鉴权请求打 401 |
| `components/BlogEditDialog.vue` / `pages/index.vue` | 编辑对话框改用富文本编辑器（宽度 860px）；阅读抽屉接入鉴权图片解析 |

## 6. 验收

1. 旧文章（纯 Markdown）打开编辑正常渲染；保存后仍为 Markdown，阅读视图 `marked + DOMPurify` 渲染不变。
2. 工具栏上传图片 → 正文出现图片并保存；阅读视图能显示（鉴权 blob）；其他用户仅当文章可见时能读图（403 口径）。
3. 选中文本 → 「AI 优化」→ 结果可替换 / 插入；「生成配图」→ 图片出现在该段下方。
4. 选中图片 → 「AI 改图」→ 输入指令后原图被替换为新图。
5. 后端：`tests/module_life/test_blog_ai.py` 通过；前端：`pnpm lint` / `vue-tsc --build` 通过。

## 7. 风险与后置

- **Markdown 往返规范化**：tiptap-markdown 序列化会改写强调符 / 标题风格等，仅在编辑保存时发生，语义不变。
- **编辑器体积**：TipTap v3 + tiptap-markdown 打包后独立 chunk 约 605 KB（br 约 168 KB），仅打开「写文章 / 编辑」时惰性加载，不影响首屏；未引入图片处理库（上传 / 生成图均不压缩）。
- **未做浏览器端到端实跑**：本次以单测 + 类型检查 + 构建验证；联调时按 §6 验收清单逐项走查（选区替换 / 段落下插图 / 改图原地替换 / 阅读视图读图 403 口径）。
- **孤儿图片**：删图 / 改图后旧条目留在文件库（为撤销保留）；批量清理后置。
- **提示词注入**：润色结果作为正文由用户确认后写入，不自动发布；系统提示词要求仅输出改写文本。
- **Flutter**：本期不动；图片路径为平台相对资源路径，接入时按同样鉴权口径解析。
