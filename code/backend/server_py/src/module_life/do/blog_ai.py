"""博客 AI 辅助创作对象(REQ-022): 模块常量 + 图片上传 / 选中文本润色 / 文生图与图生图 请求响应体"""

from pydantic import BaseModel, Field

# ---------- 模块常量 ----------

# 文件库业务条目来源标记: 条目落 /博客图片/<user_id>/, 文件管理页可见但只读
BLOG_IMAGE_MODULE_KEY = "life"
BLOG_IMAGE_MODULE_LABEL = "博客图片"
# 正文 Markdown 中的图片引用前缀(平台相对资源路径, 不含 /base_server 代理前缀, 各端自行拼前缀)
BLOG_IMAGE_URL_PREFIX = "/life/blog/image/"
# 允许上传的图片扩展名(不含 svg: 正文按 v-html 渲染, svg 可夹带脚本)
BLOG_IMAGE_EXTS: tuple[str, ...] = ("png", "jpg", "jpeg", "webp", "gif")
# 单图上限: 与生图参考图 10MB 口径一致, 超出直接拒绝(不压缩, 保持原图质量)
BLOG_IMAGE_MAX_BYTES = 10 * 1024 * 1024


class BlogImageUploadResult(BaseModel):
    """图片上传 / AI 生图落库后的引用信息"""

    entry_id: str = Field(..., description="文件库条目ID")
    url: str = Field(
        ..., description="平台相对资源路径(形如 /life/blog/image/<entry_id>, 直接写入正文 Markdown)"
    )
    name: str = Field("", description="文件名")
    mime_type: str = Field("", description="MIME 类型")


class BlogAiPolishRequest(BaseModel):
    """选中文本 → chat 优化"""

    text: str = Field(..., min_length=1, max_length=20000, description="选中的原文")
    instruction: str = Field(
        "", max_length=500, description="优化指令(润色/扩写/缩写/更正式/纠错或自定义; 空=润色)"
    )


class BlogAiPolishResponse(BaseModel):
    """优化结果(非流式, 由用户确认后再写回正文)"""

    text: str = Field(..., description="优化后的文字")
    model: str = Field("", description="实际使用的模型名称")
    instruction: str = Field("", description="生效的指令")
    elapsed: float = Field(0.0, description="耗时(秒)")


class BlogAiImageRequest(BaseModel):
    """文生图 / 图生图(改图)"""

    prompt: str = Field(..., min_length=1, max_length=2000, description="提示词(改图时为修改指令)")
    image_entry_id: str | None = Field(
        None, description="参考图的文件库条目ID(选中图片改图时传入, 即走图生图)"
    )
    size: str | None = Field(None, description="输出尺寸(宽*高, 缺省由模型按提示词推荐)")


class BlogAiImageResponse(BaseModel):
    """生图结果(已落库为持久引用, 不暴露模型侧临时 URL)"""

    entry_id: str = Field(..., description="文件库条目ID")
    url: str = Field(..., description="平台相对资源路径(/life/blog/image/<entry_id>)")
    prompt: str = Field("", description="原始提示词")
    revised_prompt: str = Field("", description="模型改写后的提示词(部分模型返回)")
    model: str = Field("", description="模型名称")
    capability: str = Field("image", description="image=文生图 / image_edit=图生图")
    elapsed: float = Field(0.0, description="耗时(秒)")
