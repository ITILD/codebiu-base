"""知识库文件库服务(REQ-023): 知识库 = 网盘 —— 文本文件落库 / 原地替换 / 读取, 跨库迁移, 重新解析派发

设计要点(04 §11.7):
- 知识库(project) + /知识库/<项目名>/ 虚拟目录 + RustFS 对象内容本身就是一套网盘, 本服务只补「文件归属」能力:
  * 跨库迁移 = 同一事务内 FileService.move(条目 pid/logical_path + 子树路径) + project_document 归属/路径更新
    + parse_status=pending; 提交后清旧向量(projectdocumentchunk.project_id 是检索过滤字段, 向量表无 upsert
    口径), 事务外派发既有 rag_document_parse 重解析(W-35)。
  * 默认博客知识库(kb_category=blog)由 ProjectService.ensure_blog_kb 惰性创建, 博客正文 .md 经
    save_text_document 落库 / 原地替换(条目与文档 ID 不变)。
- module_life 等普通业务只依赖本服务(service 口径), 不触碰 module_file / module_rag 的 dao。
"""

import io
import logging
import re
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from starlette.datastructures import Headers

from common.config.db import after_commit, in_transaction, transaction
from common.utils.fastapi_ex.exceptions import ConflictError, NotFoundError
from module_ai.utils.llm.types import ModelType
from module_file.do.filesystem import FileEntry
from module_file.service.filesystem import FileService
from module_rag.dao.project import ProjectDao
from module_rag.dao.project_document import ProjectDocumentDao
from module_rag.do.project import Project
from module_rag.do.project_document import (
    ParseStatus,
    ProjectDocument,
    ProjectDocumentCreate,
    ProjectDocumentUpdate,
)
from module_rag.service.project import ProjectService, ensure_project_folder
from module_rag.service.project_document_chunk import ProjectDocumentChunkService
from module_rag.service.user_model import UserModelService

logger = logging.getLogger(__name__)

# 文件名非法字符(Windows/Linux 保留字符与控制字符), 替换为下划线
_INVALID_NAME_CHARS = re.compile(r'[/\\:*?"<>|\x00-\x1f]')

# 解析所需模型类型的中文名(预检告警文案用, 与 ProjectDocumentService 一致)
_MODEL_TYPE_LABELS: dict = {
    ModelType.CHAT: "对话(LLM)",
    ModelType.EMBEDDINGS: "向量化(Embedding)",
}


def sanitize_filename(title: str, ext: str = ".md", max_len: int = 100) -> str:
    """标题 → 安全文件名: 非法字符替换为下划线, 去首尾空白与点, 截断; 空标题用「未命名」"""
    name = _INVALID_NAME_CHARS.sub("_", title or "").strip().strip(".").strip()
    name = re.sub(r"\s+", " ", name)[:max_len].strip() or "未命名"
    return f"{name}{ext}"


def _in_subtree(entry, root) -> bool:
    """条目是否位于项目根文件夹子树内(含根本身)"""
    if root is None or entry is None:
        return False
    if entry.id == root.id:
        return True
    prefix = root.logical_path.rstrip("/") + "/"
    return (entry.logical_path or "").startswith(prefix)


class LibraryService:
    """知识库文件库服务(依赖注入, 便于测试替换)"""

    def __init__(
        self,
        project_dao: ProjectDao | None = None,
        document_dao: ProjectDocumentDao | None = None,
        file_service: FileService | None = None,
        project_service: ProjectService | None = None,
        chunk_service: ProjectDocumentChunkService | None = None,
        user_model_service: UserModelService | None = None,
        task_service=None,
    ):
        self.project_dao = project_dao or ProjectDao()
        self.document_dao = document_dao or ProjectDocumentDao()
        self.files = file_service or FileService()
        self.project_service = project_service or ProjectService(
            project_dao=self.project_dao, file_service=self.files
        )
        self.chunk_service = chunk_service or ProjectDocumentChunkService()
        self.user_model_service = user_model_service or UserModelService()
        self._task_service = task_service

    @property
    def task_service(self):
        """任务队列服务懒加载(未注入时按任务模块依赖装配)"""
        if self._task_service is None:
            from module_task.service.task import TaskQueueService

            self._task_service = TaskQueueService()
        return self._task_service

    # ---------- 默认博客知识库 ----------

    async def ensure_blog_library(self, user_id: str) -> Project:
        """确保用户的默认博客知识库存在(每用户至多一个, 惰性创建)"""
        return await self.project_service.ensure_blog_kb(user_id)

    async def get_project(self, project_id: str | None) -> Project | None:
        """知识库简要信息(为空返回 None)"""
        if not project_id:
            return None
        return await self.project_dao.get(project_id)

    # ---------- 文本文件: 落库 / 原地替换 / 读取 ----------

    async def save_text_document(
        self,
        user_id: str,
        project_id: str,
        filename: str,
        content: bytes,
        *,
        description: str | None = None,
        document_id: str | None = None,
    ) -> tuple[ProjectDocument, FileEntry, bool]:
        """保存文本文件到知识库(条目级口径 + project_document 登记)

        :param document_id: 为空 → 新建文件(同目录重名自动追加随机后缀);
                            非空 → 原地替换该文档对应条目的内容(条目/文档 ID 不变)
        :return: (文档, 条目, 内容是否发生变化); 变化时文档已重置为待解析并清理旧向量,
                 调用方需在事务外调用 reparse 派发解析任务
        :raises NotFoundError: 知识库或文档不存在
        """
        if document_id:
            document = await self.document_dao.get(document_id)
            if document is None or not document.entry_id:
                raise NotFoundError("文档不存在或未关联文件条目")
            old_hash = document.content_hash
            entry = await self.files.replace_entry_content(document.entry_id, content)
            changed = entry.content_hash != old_hash
            if changed:
                await self._reset_for_reparse(
                    [document],
                    extra={
                        document.id: {
                            "content_hash": entry.content_hash,
                            "file_size_bytes": entry.file_size_bytes or 0,
                        }
                    },
                )
            return document, entry, changed

        project = await self.project_dao.get(project_id)
        if project is None:
            raise NotFoundError(f"知识库 {project_id} 不存在")
        root_id = await ensure_project_folder(
            self.project_dao, self.files, project_id, owner_user_id=user_id
        )
        entry = await self._upload_unique(root_id, filename, content, description, user_id)
        document = await self._register(project_id, entry, description, user_id)
        return document, entry, True

    async def read_document_content(self, entry_id: str | None) -> bytes | None:
        """读取条目的字节内容; 条目已被删除时返回 None"""
        if not entry_id:
            return None
        entry = await self.files.get_file_entry(entry_id)
        if entry is None or entry.is_directory or not getattr(entry, "is_active", True):
            return None
        return await self.files.read_file_bytes(entry_id)

    async def read_document(self, document_id: str | None) -> bytes | None:
        """读取知识库文档的字节内容; 文档或条目已被删除时返回 None"""
        if not document_id:
            return None
        document = await self.document_dao.get(document_id)
        if document is None:
            return None
        return await self.read_document_content(document.entry_id)

    async def rename_document_file(self, document_id: str, new_name: str) -> bool:
        """同步文档对应条目的文件名(重名冲突等失败仅告警, 返回 False)"""
        document = await self.document_dao.get(document_id)
        if document is None or not document.entry_id:
            return False
        try:
            entry = await self.files.rename(document.entry_id, new_name)
        except Exception as e:  # ConflictError / NotFoundError / ValueError
            logger.warning(f"文档文件重命名失败(保留旧文件名) {document.entry_id}: {e}")
            return False
        await self.document_dao.update(document_id, ProjectDocumentUpdate(name=entry.name))
        return True

    async def _upload_unique(
        self, root_id: str, filename: str, content: bytes, description: str | None, user_id: str
    ):
        """上传到项目根文件夹; 同名冲突时追加随机后缀再试一次"""
        candidates = [filename]
        stem, ext = Path(filename).stem, Path(filename).suffix
        candidates.append(f"{stem}-{uuid4().hex[:6]}{ext}")
        for name in candidates:
            upload = UploadFile(
                file=io.BytesIO(content),
                filename=name,
                headers=Headers({"content-type": "text/markdown"}),
            )
            try:
                return await self.files.upload_file(upload, description, root_id, user_id)
            except ConflictError:
                continue
        raise ConflictError(f"目标目录下已存在同名文件: {filename}")

    async def _register(
        self, project_id: str, entry: FileEntry, description: str | None, uploaded_by: str
    ) -> ProjectDocument:
        """按知识库口径登记文档记录(条目级)"""
        return await self.document_dao.add(
            ProjectDocumentCreate(
                project_id=project_id,
                name=entry.name,
                file_extension=entry.file_extension or "",
                mime_type=entry.mime_type,
                file_size_bytes=entry.file_size_bytes or 0,
                physical_path=entry.logical_path,
                content_hash=entry.content_hash,
                entry_id=entry.id,
                description=description,
                uploaded_by=uploaded_by,
            )
        )

    # ---------- 跨库迁移 ----------

    async def move_entries(
        self,
        source_project_id: str,
        entry_ids: list[str],
        target_project_id: str,
        target_pid: str | None = None,
        owner_user_id: str | None = None,
    ) -> dict:
        """把条目(文件或整个文件夹)从源知识库迁移到目标知识库

        同一事务: FileService.move(含子树路径) → 子孙内文档归属/路径更新 + parse_status=pending;
        提交后清旧向量。调用方负责权限校验(源库 doc:delete ∧ 目标库 doc:upload)与 reparse 派发。
        :param target_pid: 目标父目录(空=目标库根文件夹, 须属于目标库子树)
        :return: {"moved_entries": 顶层条目数, "entries": 迁移后条目, "documents": 受影响文档}
        :raises NotFoundError: 源/目标知识库或条目不存在
        :raises ValueError: 源=目标 / 条目不属于源库 / 目标目录不属于目标库 / 空列表
        :raises ConflictError: 目标目录同名(整体回滚)
        """
        entry_ids = list(dict.fromkeys(entry_ids or []))
        if not entry_ids:
            raise ValueError("请选择要迁移的文件或文件夹")
        if source_project_id == target_project_id:
            raise ValueError("目标知识库与源知识库相同")
        source = await self.project_dao.get(source_project_id)
        target = await self.project_dao.get(target_project_id)
        if source is None or target is None:
            raise NotFoundError("源知识库或目标知识库不存在")
        source_root_id = await ensure_project_folder(
            self.project_dao, self.files, source_project_id, owner_user_id
        )
        target_root_id = await ensure_project_folder(
            self.project_dao, self.files, target_project_id, owner_user_id
        )
        async with transaction() as session:
            source_root = await self.files.get_file_entry(source_root_id)
            target_root = await self.files.get_file_entry(target_root_id)
            target_pid = target_pid or target_root_id
            target_entry = await self.files.get_file_entry(target_pid)
            if (
                target_entry is None
                or not target_entry.is_active
                or not target_entry.is_directory
                or not _in_subtree(target_entry, target_root)
            ):
                raise ValueError("目标目录不存在或不属于目标知识库")
            moved: list[FileEntry] = []
            moved_ids: list[str] = []
            for entry_id in entry_ids:
                entry = await self.files.get_file_entry(entry_id)
                if entry is None or not entry.is_active:
                    raise NotFoundError(f"条目不存在或已被删除: {entry_id}")
                if not _in_subtree(entry, source_root):
                    raise ValueError(f"条目不属于源知识库: {entry.name}")
                new_entry = await self.files.move(entry_id, target_pid, session=session)
                moved.append(new_entry)
                moved_ids.extend(await self.files.list_subtree_ids(entry_id, session=session))
            documents = await self.document_dao.list_by_entry_ids(moved_ids, session=session)
            for document in documents:
                entry = await self.files.get_file_entry(document.entry_id)
                await self.document_dao.update(
                    document.id,
                    ProjectDocumentUpdate(
                        project_id=target_project_id,
                        physical_path=entry.logical_path if entry else None,
                        parse_status=ParseStatus.PENDING.value,
                        chunk_count=0,
                        error_message=None,
                        parse_steps={},
                    ),
                    session=session,
                )
        # 事务已提交: 清理旧向量(迁移窗口内避免被源库检索命中)
        await self._schedule_vector_delete([d.id for d in documents])
        for document in documents:
            document.project_id = target_project_id
            document.parse_status = ParseStatus.PENDING.value
        return {"moved_entries": len(moved), "entries": moved, "documents": documents}

    async def move_document(
        self,
        document_id: str,
        target_project_id: str,
        owner_user_id: str | None = None,
    ) -> tuple[ProjectDocument, list[ProjectDocument]]:
        """迁移单篇文档(博客文章迁移入口): 返回 (更新后的文档, 受影响文档列表供派发重解析)"""
        document = await self.document_dao.get(document_id)
        if document is None or not document.entry_id:
            raise NotFoundError("文档不存在或未关联文件条目")
        result = await self.move_entries(
            document.project_id, [document.entry_id], target_project_id,
            owner_user_id=owner_user_id,
        )
        documents = result["documents"]
        current = next((d for d in documents if d.id == document_id), document)
        return current, documents

    # ---------- 索引同步 ----------

    async def _reset_for_reparse(
        self, documents: list[ProjectDocument], extra: dict[str, dict] | None = None
    ) -> None:
        """内容/归属变化后把文档重置为待解析, 并在事务提交后清理旧向量"""
        for document in documents:
            fields = {
                "parse_status": ParseStatus.PENDING.value,
                "chunk_count": 0,
                "error_message": None,
                "parse_steps": {},
            }
            fields.update((extra or {}).get(document.id, {}))
            await self.document_dao.update(
                document.id, ProjectDocumentUpdate(**fields)
            )
            document.parse_status = ParseStatus.PENDING.value
        await self._schedule_vector_delete([d.id for d in documents])

    async def _schedule_vector_delete(self, document_ids: list[str]) -> None:
        """旧向量清理: 事务内提交后执行(回滚保留), 无事务上下文时立即执行(失败仅告警)"""
        if not document_ids:
            return
        for document_id in document_ids:
            if in_transaction():
                after_commit(self.chunk_service.vector_delete_by_document_id, document_id)
            else:
                await self._delete_vector_safe(document_id)

    async def _delete_vector_safe(self, document_id: str) -> None:
        try:
            await self.chunk_service.vector_delete_by_document_id(document_id)
        except Exception as e:
            logger.warning(f"清理文档旧向量失败 {document_id}: {e}")

    async def reparse(self, documents: list[ProjectDocument], user_id: str) -> str | None:
        """为受影响文档派发解析任务(先做模型预检; 模型缺失时不派发, 文档停留在待解析)

        :return: 告警文案(模型缺失 / 派发失败), 成功返回 None
        """
        if not documents:
            return None
        from module_task.do.task import TaskQueueCreate

        try:
            missing = await self.user_model_service.get_missing_model_types(
                user_id, (ModelType.CHAT, ModelType.EMBEDDINGS)
            )
            if missing:
                labels = "、".join(_MODEL_TYPE_LABELS.get(t, str(t)) for t in missing)
                return f"文件已保存/迁移, 但解析任务未派发: 未配置可用的{labels}模型, 文档停留在待解析状态"
            for document in documents:
                await self.task_service.create(
                    TaskQueueCreate(
                        name=f"解析文档: {document.name}",
                        task_type="rag_document_parse",
                        payload={"document_id": document.id},
                    ),
                    user_id,
                )
            return None
        except Exception as e:
            logger.warning(f"派发解析任务失败: {e}")
            return f"文件已保存/迁移, 但解析任务派发失败: {e}"

    async def delete_document(self, document_id: str) -> None:
        """删除文档(条目 + 内容引用 + 文档记录 + 向量), 委托文档服务唯一实现"""
        from module_rag.service.project_document import ProjectDocumentService

        await ProjectDocumentService(self.document_dao, self.project_dao).delete_document(document_id)
