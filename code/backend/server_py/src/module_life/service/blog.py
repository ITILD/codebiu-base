"""博客服务(REQ-023): 元数据 CRUD + 正文 ⇄ 知识库文件(默认博客知识库, RustFS 经 module_file)

正文不再存数据库:
- 创建 / 更新 → LibraryService.save_text_document 写入所属知识库(首篇自动创建「默认博客知识库」,
  更新走条目内容原地替换, 条目 / 文档 ID 不变)
- 读取 → LibraryService.read_document; 删除 → LibraryService.delete_document; 迁移 → LibraryService.move_document
- 存量文章(content_md 在 DB)首次读取 / 编辑时懒迁移, 迁移成功后清空 content_md
跨模块只依赖 module_rag.service.library(能力层 service 口径, 04 §11.7), 不触碰其 dao / do。

事务口径: 文件落库(含默认博客知识库的并发首写, 由部分唯一索引兜底)各自独立事务, 元数据写入单独事务,
避免知识库唯一索引冲突污染外层事务; 文件已写而元数据失败时仅留下一个可被用户删除的库内文件。
"""

import logging
import re
from uuid import uuid4

from common.config.db import DaoRel
from common.utils.fastapi_ex.exceptions import BusinessError, NotFoundError
from module_life.dao.life import LifeDao
from module_life.do.blog_ai import BLOG_IMAGE_URL_PREFIX
from module_life.do.life import LifeBlogPost
from module_life.service.group import ensure_group_module
from module_life.service.life import LifeService, _with_owner_name
from module_rag.service.library import LibraryService, sanitize_filename

logger = logging.getLogger(__name__)

# 正文中的博客图片引用(平台相对路径 + entry_id), 保存时抽取为 image_refs 供可见性查询
_IMAGE_REF_RE = re.compile(re.escape(BLOG_IMAGE_URL_PREFIX) + r"([0-9a-zA-Z]{8,64})")
# 摘要抽取时去除的 Markdown 噪声: 图片 / 链接(保留链接文字)/ 标题与列表前缀 / 强调符 / 分割线
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MD_MARK_RE = re.compile(
    r"(^#{1,6}\s+|^\s*[-*+]\s+|^\s*\d+\.\s+|^\s*>\s?|[*_`~]{1,3}|^\s*-{3,}\s*$)",
    re.MULTILINE,
)
_EXCERPT_LIMIT = 200


def extract_image_refs(content_md: str) -> list[str]:
    """抽取正文引用的博客图片 entry_id(去重保序)"""
    return list(dict.fromkeys(_IMAGE_REF_RE.findall(content_md or "")))


def make_excerpt(content_md: str, limit: int = _EXCERPT_LIMIT) -> str:
    """正文 → 列表卡片摘要(去 Markdown 噪声, 压缩空白, 截断)"""
    text = _MD_LINK_RE.sub(r"\1", _MD_IMAGE_RE.sub("", content_md or ""))
    text = _MD_MARK_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _content_meta(content_md: str) -> dict:
    """正文派生列(摘要 / 图片引用)"""
    return {"excerpt": make_excerpt(content_md), "image_refs": " ".join(extract_image_refs(content_md))}


class BlogService(LifeService):
    """博客: 元数据 CRUD(继承三资源同构) + 正文文件同步 + 知识库迁移"""

    def __init__(
        self,
        dao=None,
        response_model=None,
        user_dao=None,
        library: LibraryService | None = None,
    ):
        super().__init__(dao or LifeDao(LifeBlogPost), response_model or LifeBlogPost, user_dao)
        self.library = library or LibraryService()

    # ---------- 列表 / 详情 ----------

    @DaoRel(read_only=True)
    async def list_page(
        self,
        user_id: str,
        pagination,
        scope: str = "mine",
        keyword: str = "",
        group_id: str | None = None,
    ):
        """分页查询(同父类口径; 附加所属知识库名称 project_name, 列表不携带正文)"""
        response = await super().list_page(user_id, pagination, scope, keyword, group_id)
        names: dict[str, str] = {}
        for project_id in {item.get("project_id") for item in response.items if item.get("project_id")}:
            project = await self.library.get_project(project_id)
            if project is not None:
                names[project_id] = project.name
        for item in response.items:
            item["project_name"] = names.get(item.get("project_id") or "")
        return response

    async def get_detail(self, row_id: str, user_id: str) -> dict:
        """文章详情: 元数据 + 正文(从知识库文件读取) + 所属知识库

        存量文章(content_md 在 DB)首次读取时懒迁移进默认博客知识库; 迁移 / 读取失败时退回 DB 正文, 不影响阅读。
        :raises NotFoundError: 文章不存在或对当前用户不可见
        """
        row = await self.dao.get_visible_blog(row_id, user_id)
        if row is None:
            raise NotFoundError("文章不存在")
        content, missing = await self._load_content(row, user_id)
        names = await self.user_dao.get_display_names([row.owner_user_id])
        data = _with_owner_name(row, names.get(row.owner_user_id, row.owner_user_id))
        data["content_md"] = content
        data["content_missing"] = missing
        project = await self.library.get_project(row.project_id)
        data["project_name"] = project.name if project else None
        return data

    async def _load_content(self, row, user_id: str) -> tuple[str, bool]:
        """读取正文: 已入库 → 读文件; 存量未入库 → 懒迁移后读文件; 失败退回 DB 正文

        :return: (正文, 正文文件是否缺失)
        """
        if not row.document_id:
            if not row.content_md:
                return "", False
            if not await self._lazy_migrate(row, user_id):
                return row.content_md, False
        raw = await self.library.read_document(row.document_id)
        if raw is None:
            logger.warning(f"博客正文文件缺失 post={row.id} document={row.document_id}")
            return row.content_md or "", True
        try:
            return raw.decode("utf-8"), False
        except UnicodeDecodeError:
            logger.warning(f"博客正文文件非 UTF-8 post={row.id}")
            return row.content_md or "", True

    async def _lazy_migrate(self, row, user_id: str) -> bool:
        """存量文章正文(DB)→ 默认博客知识库文件并回填关联列; 失败仅告警返回 False"""
        if row.document_id:
            return True
        if not row.content_md:
            return False
        try:
            documents, meta = await self._write_content(row, user_id, row.content_md)
            await self.dao.update_fields(row.id, **meta)
            row.document_id = meta["document_id"]
            row.project_id = meta["project_id"]
            row.content_md = ""
        except Exception as e:
            logger.warning(f"博客正文懒迁移失败 post={row.id}: {e}")
            return False
        await self.library.reparse(documents, row.owner_user_id)
        return True

    async def _write_content(self, row, user_id: str, content_md: str, title: str | None = None) -> tuple[list, dict]:
        """正文写入知识库: 已入库原地替换(文件丢失则重建), 未入库新建到所属 / 默认博客知识库

        :param title: 文件名依据(更新时可传新标题, 空取行标题)
        :return: (内容发生变化的文档列表供派发重解析, 需回填到文章行的派生列)
        """
        content = content_md.encode("utf-8")
        filename = sanitize_filename(title or row.title)
        if row.document_id:
            try:
                document, _, changed = await self.library.save_text_document(
                    user_id, row.project_id, filename, content, document_id=row.document_id
                )
                if not changed:
                    return [], {}
                return [document], {"content_md": "", **_content_meta(content_md)}
            except NotFoundError:
                logger.warning(f"博客正文文件已不存在, 重新落库 post={row.id}")
        library = await self.library.get_project(row.project_id) or await self.library.ensure_blog_library(
            row.owner_user_id
        )
        document, _, _ = await self.library.save_text_document(
            row.owner_user_id, library.id, filename, content, description=row.summary or None
        )
        return [document], {
            "document_id": document.id,
            "project_id": library.id,
            "content_md": "",
            **_content_meta(content_md),
        }

    # ---------- CRUD(正文同步知识库文件) ----------

    async def create(self, user_id: str, req) -> tuple[object, str | None]:
        """创建文章: 正文先落默认博客知识库, 再写元数据; 返回 (文章, 解析告警)"""
        data = req.model_dump()
        data.pop("id", None)
        content_md = data.pop("content_md", "") or ""
        if data.get("is_private"):
            data["group_id"] = None
        group_id = data.get("group_id")
        if group_id:
            await ensure_group_module(group_id, user_id, "blog")
        library = await self.library.ensure_blog_library(user_id)
        document, _, _ = await self.library.save_text_document(
            user_id, library.id, sanitize_filename(data.get("title", "")), content_md.encode("utf-8"),
            description=data.get("summary") or None,
        )
        row = self.dao.model(
            id=uuid4().hex,
            owner_user_id=user_id,
            document_id=document.id,
            project_id=library.id,
            content_md="",
            **_content_meta(content_md),
            **data,
        )
        row = await self.dao.add(row)
        return row, await self.library.reparse([document], user_id)

    async def update(self, row_id: str, user_id: str, req, is_admin: bool = False) -> str | None:
        """更新文章(创建者 / 群主 / 管理员): 正文变化原地替换知识库文件, 标题变化同步文件名

        :return: 解析告警(正文变化需重解析时)
        """
        row = await self._get_writable(row_id, user_id, is_admin)
        data = req.model_dump(exclude_unset=True)
        data.pop("id", None)
        data.pop("owner_user_id", None)
        new_content = data.pop("content_md", None)
        original_title = row.title
        if data.get("is_private"):
            data["group_id"] = None
        elif "group_id" in data and data["group_id"]:
            await ensure_group_module(data["group_id"], user_id, "blog")
        if getattr(row, "is_private", False) and row.group_id and "group_id" not in data:
            data["group_id"] = None
        documents: list = []
        if new_content is not None:
            documents, meta = await self._write_content(row, user_id, new_content, title=data.get("title"))
            data.update(meta)
        elif not row.document_id and row.content_md:
            await self._lazy_migrate(row, user_id)
        await self.dao.update_fields(row.id, **data)
        if "title" in data and data["title"] != original_title and row.document_id:
            await self.library.rename_document_file(row.document_id, sanitize_filename(data["title"]))
        return await self.library.reparse(documents, user_id) if documents else None

    async def delete(self, row_id: str, user_id: str, is_admin: bool = False) -> None:
        """删除文章 = 删除其知识库正文文件 + 元数据(文件已不存在时容忍)"""
        row = await self._get_writable(row_id, user_id, is_admin)
        if row.document_id:
            try:
                await self.library.delete_document(row.document_id)
            except NotFoundError:
                logger.warning(f"博客正文文件已不存在, 仅删文章 post={row.id}")
        await self.dao.delete_by_id(row.id)

    # ---------- 迁移到其他知识库 ----------

    async def move(self, row_id: str, user_id: str, target_project_id: str, is_admin: bool = False) -> dict:
        """把文章正文文件迁移到其他知识库(目标库 doc:upload 权限由控制器校验)"""
        row = await self._get_writable(row_id, user_id, is_admin)
        if not row.document_id and not await self._lazy_migrate(row, user_id):
            raise BusinessError("文章正文尚未入库, 无法迁移")
        document, documents = await self.library.move_document(
            row.document_id, target_project_id, owner_user_id=row.owner_user_id
        )
        await self.dao.update_fields(row.id, project_id=target_project_id)
        return {
            "id": row.id,
            "document_id": document.id,
            "project_id": target_project_id,
            "parse_warning": await self.library.reparse(documents, user_id),
        }
