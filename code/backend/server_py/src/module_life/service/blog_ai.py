"""博客 AI 辅助创作服务(REQ-022): 图片落库/鉴权读图 + 选中文本润色 + 文生图/图生图

能力复用(不在业务模块重复实现, 只依赖能力层 service + dependencies):
- 文本: module_ai.LLMService.chat_completion, 模型按「用户绑定 → 默认公共模型」解析
- 生图: module_ai.LLMService.generate_image, 传参考图即图生图(图像编辑)
- 存储: module_file.FileService, 模块根 /博客图片 → 用户子目录, 内容哈希去重

为什么服务端落库: 模型侧返回的是约 24 小时有效的临时 URL, 直接写进正文次日就失效;
这里把生成结果下载后存入统一存储, 正文只引用平台路径 /life/blog/image/<entry_id>。

图片读权限(见 LifeDao.exists_visible_image_reference): 创建者本人, 或当前用户可见的文章引用了该图。
"""

import asyncio
import base64
import io
import logging
import mimetypes
import time
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi import UploadFile
from starlette.datastructures import Headers

from common.utils.fastapi_ex.exceptions import BusinessError, ForbiddenError, NotFoundError
from module_ai.do.llm import ChatRequest, ImageGenerateRequest
from module_ai.service.llm import LLMService
from module_ai.service.model_config import ModelEntryService
from module_file.dependencies.filesystem import get_file_service
from module_file.service.filesystem import FileService
from module_life.dao.life import LifeDao
from module_life.do.blog_ai import (
    BLOG_IMAGE_EXTS,
    BLOG_IMAGE_MAX_BYTES,
    BLOG_IMAGE_MODULE_KEY,
    BLOG_IMAGE_MODULE_LABEL,
    BLOG_IMAGE_URL_PREFIX,
)
from module_life.do.life import LifeBlogPost

logger = logging.getLogger(__name__)

# 润色: 只要结果不要解释, 保持原意/语言/段落结构
_POLISH_SYSTEM_PROMPT = (
    "你是中文写作助手，负责按指令优化用户从文章中选中的一段文字。\n"
    "要求：\n"
    "1. 只输出优化后的文字，不要解释、不要前言后记、不要 Markdown 代码块。\n"
    "2. 保持原意、人称、语言（中文/英文）与专有名词不变，除非指令要求改变。\n"
    "3. 保留原文的段落结构：原文只有一段，结果也只写一段。"
)
_DEFAULT_POLISH_INSTRUCTION = "润色文字，使其更通顺、自然、有表现力"

# 模型返回的 URL 下载超时与体积上限(生成图通常 1~2MB, 留足余量)
_DOWNLOAD_TIMEOUT = 60.0

# MIME → 扩展名(落库文件名用); 识别不出再按魔数嗅探
_EXT_BY_MIME = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


def image_url(entry_id: str) -> str:
    """文件库条目ID → 正文引用用的平台相对路径"""
    return f"{BLOG_IMAGE_URL_PREFIX}{entry_id}"


def _content_text(result) -> str:
    """chat 返回值统一转纯文本(兼容 str / 内容块列表)"""
    content = getattr(result, "content", result)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part if isinstance(part, str) else str(part.get("text", ""))
            for part in content
            if isinstance(part, (str, dict))
        )
    return str(content)


def _strip_fences(text: str) -> str:
    """个别模型仍会用 ``` 包裹结果, 去掉首尾围栏避免把围栏写回正文"""
    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped[3:-3].split("\n")
        # 去掉首行语言标识(如 ```markdown)
        if lines and lines[0].strip().isalpha():
            lines = lines[1:]
        stripped = "\n".join(lines).strip()
    return stripped


def _image_ext(content: bytes, mime: str) -> str:
    """按 MIME 优先、魔数兜底识别图片扩展名"""
    ext = _EXT_BY_MIME.get((mime or "").split(";")[0].strip().lower())
    if ext:
        return ext
    if content.startswith(b"\x89PNG"):
        return "png"
    if content.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    raise BusinessError("生成结果不是可识别的图片格式")


class BlogAiService:
    """博客 AI 辅助创作服务(dao/service 由依赖注入, 便于测试替换)"""

    def __init__(
        self,
        file_service: FileService | None = None,
        llm_service: LLMService | None = None,
        blog_dao: LifeDao | None = None,
    ):
        self._file_service = file_service
        self._llm_service = llm_service
        self.blog_dao = blog_dao or LifeDao(LifeBlogPost)

    @property
    def llm_service(self) -> LLMService:
        """LLM 服务懒加载(博客基础功能不被 AI 依赖拖慢)"""
        if self._llm_service is None:
            self._llm_service = LLMService()
        return self._llm_service

    async def files(self) -> FileService:
        """统一文件服务(未注入时按文件模块依赖工厂装配)"""
        if self._file_service is None:
            self._file_service = await get_file_service()
        return self._file_service

    # ---------- 图片: 上传 / 读图 ----------

    async def upload_image(self, user_id: str, filename: str, content: bytes) -> dict:
        """上传本地图片到 /博客图片/<user_id>/

        :param filename: 原文件名(只用来取扩展名)
        :param content: 图片字节
        :return: BlogImageUploadResult 字段
        :raises ValueError: 格式不支持 / 内容为空 / 超过 10MB
        """
        ext = Path(filename or "").suffix.lstrip(".").lower()
        if ext not in BLOG_IMAGE_EXTS:
            raise ValueError(f"不支持的图片格式 '{ext or '无'}', 允许: {'/'.join(BLOG_IMAGE_EXTS)}")
        if not content:
            raise ValueError("图片内容为空")
        if len(content) > BLOG_IMAGE_MAX_BYTES:
            raise ValueError("图片不能超过 10MB")
        mime_type = mimetypes.guess_type(filename)[0] or f"image/{ext}"
        entry = await self._store_image(
            user_id, f"upload_{uuid4().hex[:8]}.{ext}", content, mime_type, "博客配图"
        )
        return {
            "entry_id": entry.id,
            "url": image_url(entry.id),
            "name": entry.name,
            "mime_type": entry.mime_type or mime_type,
        }

    async def open_image(self, user_id: str, entry_id: str):
        """鉴权读图: 返回 (MIME 类型, 字节流异步迭代器)

        :raises NotFoundError: 条目不存在/已删除
        :raises ForbiddenError: 非 life 来源条目, 或既非创建者也无可见文章引用
        """
        files = await self.files()
        entry = await files.get_file_entry(entry_id)
        if entry is None or entry.is_directory or not getattr(entry, "is_active", True):
            raise NotFoundError("图片不存在")
        if not await self.can_view_image(user_id, entry):
            raise ForbiddenError("无权访问该图片")
        _, mime_type, file_key = await files.get_file_info_for_download(entry_id)
        return mime_type or "application/octet-stream", files.stream_file_content(file_key)

    async def can_view_image(self, user_id: str, entry) -> bool:
        """图片可见性: life 来源条目 且 (创建者本人 或 当前用户可见的文章引用了它)"""
        if getattr(entry, "source_module", None) != BLOG_IMAGE_MODULE_KEY:
            return False
        if getattr(entry, "user_id", None) == user_id:
            return True
        return await self.blog_dao.exists_visible_image_reference(entry.id, user_id)

    async def _store_image(
        self, user_id: str, filename: str, content: bytes, mime_type: str, description: str | None
    ):
        """落库到模块根 /博客图片 下的用户子目录(目录幂等创建, 文件名随机避免同名冲突)"""
        files = await self.files()
        root = await files.ensure_module_root(BLOG_IMAGE_MODULE_KEY, BLOG_IMAGE_MODULE_LABEL, user_id)
        folder = await files.ensure_folder(user_id, root.id, user_id)
        upload = UploadFile(
            file=io.BytesIO(content),
            filename=filename,
            headers=Headers({"content-type": mime_type}),
        )
        return await files.upload_file(upload, description, folder.id, user_id)

    # ---------- 选中文本 → chat 优化 ----------

    async def polish(self, user_id: str, text: str, instruction: str = "") -> dict:
        """选中文本交 chat 模型按指令优化(非流式, 结果由用户确认后再写回正文)

        :param instruction: 润色/扩写/缩写/更正式/纠错或自定义; 空=润色
        :return: BlogAiPolishResponse 字段
        :raises BusinessError: 模型未返回有效结果
        """
        task = instruction.strip() or _DEFAULT_POLISH_INSTRUCTION
        config = await ModelEntryService().resolve_config("chat", user_id=user_id)
        request = ChatRequest(
            model_id=config.id,
            messages=[
                {"role": "system", "content": _POLISH_SYSTEM_PROMPT},
                {"role": "user", "content": f"指令：{task}\n\n待优化文字：\n{text.strip()}"},
            ],
            streaming=False,
        )
        start = time.perf_counter()
        result = await self.llm_service.chat_completion(request)
        polished = _strip_fences(_content_text(result))
        if not polished:
            raise BusinessError("模型未返回优化结果，请重试")
        return {
            "text": polished,
            "model": str(getattr(config, "model", "") or ""),
            "instruction": task,
            "elapsed": round(time.perf_counter() - start, 2),
        }

    # ---------- 文生图 / 图生图(改图) ----------

    async def generate_image(
        self, user_id: str, prompt: str, image_entry_id: str | None = None, size: str | None = None
    ) -> dict:
        """文生图; 传入 image_entry_id 即以该博客图片为参考做图生图(改图)

        生成结果服务端下载后落库, 返回平台路径(不暴露模型侧临时 URL)。
        :raises NotFoundError: 参考图不存在
        :raises ForbiddenError: 无权使用该参考图
        :raises BusinessError: 模型未配置/生成失败/结果非图片
        """
        reference = await self._reference_data_url(user_id, image_entry_id) if image_entry_id else None
        request = ImageGenerateRequest(
            model_id=None, prompt=prompt.strip(), image=reference, size=size, n=1
        )
        start = time.perf_counter()
        response = await self.llm_service.generate_image(request)
        if not response.ok or not response.images:
            raise BusinessError(response.error or "图像生成失败，请稍后重试")
        first = response.images[0]
        content, ext = await self._download_image(first.url)
        entry = await self._store_image(
            user_id, f"ai_{uuid4().hex[:8]}.{ext}", content, f"image/{ext}", prompt.strip()[:200]
        )
        self._record_image_usage(user_id, response)
        return {
            "entry_id": entry.id,
            "url": image_url(entry.id),
            "prompt": prompt.strip(),
            "revised_prompt": first.revised_prompt or "",
            "model": response.model or "",
            "capability": response.capability or ("image_edit" if reference else "image"),
            "elapsed": round(time.perf_counter() - start, 2),
        }

    async def _reference_data_url(self, user_id: str, entry_id: str) -> str:
        """读取库内原图转 data URL 作参考图(与前端直传 data URL 同一口径, 超限压缩由能力层处理)"""
        files = await self.files()
        entry = await files.get_file_entry(entry_id)
        if entry is None or entry.is_directory or not getattr(entry, "is_active", True):
            raise NotFoundError("参考图不存在")
        if not await self.can_view_image(user_id, entry):
            raise ForbiddenError("无权使用该图片作为参考图")
        data = await files.read_file_bytes(entry_id)
        mime_type = entry.mime_type or mimetypes.guess_type(entry.name)[0] or "image/png"
        return f"data:{mime_type};base64,{base64.b64encode(data).decode()}"

    @staticmethod
    async def _download_image(url: str) -> tuple[bytes, str]:
        """拉取模型侧生成结果(data URL 直接解码; http(s) 流式读取并限体积)

        :return: (图片字节, 扩展名)
        :raises BusinessError: 协议不支持 / 下载失败 / 超过 10MB / 非图片
        """
        if url.startswith("data:"):
            header, _, payload = url.partition(",")
            content = base64.b64decode(payload)
            return content, _image_ext(content, header[5:].split(";")[0])
        if not url.startswith(("http://", "https://")):
            raise BusinessError("生成结果地址协议不支持")
        try:
            async with httpx.AsyncClient(
                timeout=_DOWNLOAD_TIMEOUT, follow_redirects=True
            ) as client:
                async with client.stream("GET", url) as resp:
                    resp.raise_for_status()
                    chunks, total = [], 0
                    async for chunk in resp.aiter_bytes():
                        total += len(chunk)
                        if total > BLOG_IMAGE_MAX_BYTES:
                            raise BusinessError("生成图片超过 10MB 上限")
                        chunks.append(chunk)
                    mime_type = resp.headers.get("content-type", "")
        except httpx.HTTPError as e:
            logger.warning("下载生成图片失败: %s", e)
            raise BusinessError("生成图片下载失败，请重试") from e
        content = b"".join(chunks)
        if not content:
            raise BusinessError("生成图片内容为空")
        return content, _image_ext(content, mime_type)

    @staticmethod
    def _record_image_usage(user_id: str, response) -> None:
        """生图用量旁路记账(按张计费, 与 /ai/llm/image 口径一致; 失败不影响主流程)"""
        async def _record() -> None:
            try:
                from module_ai.service.usage import ChatUsageRecorder

                await ChatUsageRecorder().record_call(
                    user_id, "image", 1.0,
                    model_id=response.model_id, model_name=response.model or None,
                )
            except Exception as e:  # noqa: BLE001  记账是旁路, 任何异常只记日志
                logger.warning("博客生图用量记账失败: %s", e)

        try:
            asyncio.get_running_loop().create_task(_record())
        except RuntimeError:
            pass
