"""LibraryService 单测(REQ-023): 文件名净化 / 文本落库与原地替换 / 跨库迁移归属同步 / 重解析派发

不依赖数据库、Redis、向量库: 以假 DAO / 假 FileService 注入, 事务上下文用假对象替换。
"""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from common.utils.fastapi_ex.exceptions import ConflictError, NotFoundError
from module_rag.service import library as library_module
from module_rag.service.library import LibraryService, sanitize_filename


class _FakeProjectDao:
    def __init__(self):
        self.projects = {
            "src": SimpleNamespace(id="src", name="源库"),
            "tgt": SimpleNamespace(id="tgt", name="目标库"),
        }

    async def get(self, project_id, session=None):
        return self.projects.get(project_id)


class _FakeDocumentDao:
    def __init__(self):
        self.docs: dict[str, SimpleNamespace] = {}
        self.updates: list[tuple[str, dict]] = []
        self.added = []

    async def get(self, document_id, session=None):
        return self.docs.get(document_id)

    async def add(self, data, session=None):
        doc = SimpleNamespace(
            id=f"doc{len(self.docs) + 1}",
            project_id=data.project_id,
            name=data.name,
            entry_id=data.entry_id,
            content_hash=data.content_hash,
            file_size_bytes=data.file_size_bytes,
            physical_path=data.physical_path,
            parse_status="pending",
        )
        self.docs[doc.id] = doc
        self.added.append(data)
        return doc

    async def update(self, document_id, data, session=None):
        self.updates.append((document_id, data))
        doc = self.docs[document_id]
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(doc, key, value)
        return doc

    async def list_by_entry_ids(self, entry_ids, session=None):
        return [d for d in self.docs.values() if d.entry_id in set(entry_ids)]


class _FakeFiles:
    """内存版 VFS: 条目字典 + 目录子树路径前缀同步"""

    def __init__(self):
        self.entries: dict[str, SimpleNamespace] = {}
        self.uploads = []
        self.replacements = []
        self.next_id = 0
        # 同名冲突开关: 目标目录下已存在的名称
        self.conflict_names: set[tuple[str, str]] = set()

    def _add(self, pid, name, is_directory=False, content=b"", path_prefix="/知识库"):
        self.next_id += 1
        entry_id = f"e{self.next_id}"
        parent = self.entries.get(pid)
        base = parent.logical_path if parent else path_prefix
        logical_path = f"{base.rstrip('/')}/{name}"
        entry = SimpleNamespace(
            id=entry_id,
            pid=pid,
            name=name,
            is_directory=is_directory,
            is_active=True,
            logical_path=logical_path,
            content_hash="h_" + content.decode("utf-8", "ignore") if content else "h_empty",
            file_size_bytes=len(content),
            mime_type="text/markdown",
            file_extension="" if is_directory else name.rsplit(".", 1)[-1],
            content=content,
        )
        self.entries[entry_id] = entry
        return entry

    def seed(self, pid, name, **kwargs):
        return self._add(pid, name, **kwargs)

    async def get_file_entry(self, entry_id):
        return self.entries.get(entry_id)

    async def move(self, entry_id, target_pid, session=None):
        entry = self.entries[entry_id]
        target = self.entries[target_pid]
        if any(
            e.pid == target_pid and e.name == entry.name and e.id != entry.id and e.is_active
            for e in self.entries.values()
        ):
            raise ConflictError("同名")
        old_path = entry.logical_path
        new_path = f"{target.logical_path.rstrip('/')}/{entry.name}"
        entry.pid = target_pid
        entry.logical_path = new_path
        for e in self.entries.values():
            if e.id != entry_id and e.logical_path.startswith(old_path + "/"):
                e.logical_path = new_path + e.logical_path[len(old_path):]
        return entry

    async def list_subtree_ids(self, entry_id, session=None):
        entry = self.entries[entry_id]
        if not entry.is_directory:
            return [entry_id]
        prefix = entry.logical_path + "/"
        return [entry_id] + [e.id for e in self.entries.values() if e.logical_path.startswith(prefix)]

    async def upload_file(self, upload, description, pid, user_id):
        name = upload.filename
        if any(e.pid == pid and e.name == name and e.is_active for e in self.entries.values()):
            raise ConflictError("同名")
        content = await upload.read()
        self.uploads.append((name, pid, user_id, content))
        return self._add(pid, name, content=content)

    async def replace_entry_content(self, entry_id, content, *, expected_hash=None, session=None):
        entry = self.entries[entry_id]
        self.replacements.append((entry_id, content))
        entry.content = content
        entry.content_hash = "h_" + content.decode("utf-8", "ignore")
        entry.file_size_bytes = len(content)
        return entry

    async def read_file_bytes(self, entry_id):
        return self.entries[entry_id].content

    async def rename(self, entry_id, new_name):
        entry = self.entries[entry_id]
        if any(e.pid == entry.pid and e.name == new_name and e.id != entry.id and e.is_active
               for e in self.entries.values()):
            raise ConflictError("同名")
        old_path = entry.logical_path
        entry.name = new_name
        entry.logical_path = old_path.rsplit("/", 1)[0] + "/" + new_name
        return entry


class _FakeChunk:
    def __init__(self):
        self.deleted = []

    async def vector_delete_by_document_id(self, document_id):
        self.deleted.append(document_id)


class _FakeUserModel:
    def __init__(self, missing=()):
        self.missing = list(missing)

    async def get_missing_model_types(self, user_id, types):
        return self.missing


class _FakeTask:
    def __init__(self):
        self.created = []

    async def create(self, task, user_id):
        self.created.append((task.task_type, task.payload, user_id))


class _FakeProjectService:
    def __init__(self):
        self.calls = []

    async def ensure_blog_kb(self, user_id):
        self.calls.append(user_id)
        return SimpleNamespace(id="tgt", name="默认博客知识库")


@asynccontextmanager
async def _fake_transaction():
    yield "fake-session"


def _service(files=None, docs=None, missing=()):
    files = files or _FakeFiles()
    docs = docs or _FakeDocumentDao()
    chunk, task, user_model = _FakeChunk(), _FakeTask(), _FakeUserModel(missing)
    project_service = _FakeProjectService()
    service = LibraryService(
        project_dao=_FakeProjectDao(),
        document_dao=docs,
        file_service=files,
        project_service=project_service,
        chunk_service=chunk,
        user_model_service=user_model,
        task_service=task,
    )
    return service, files, docs, chunk, task


async def _fake_ensure_project_folder(project_dao, files, project_id, owner_user_id=None):
    return "root_src" if project_id == "src" else "root_tgt"


@pytest.fixture(autouse=True)
def _patch_tx(monkeypatch):
    monkeypatch.setattr(library_module, "transaction", _fake_transaction)
    monkeypatch.setattr(library_module, "ensure_project_folder", _fake_ensure_project_folder)


def _seed_roots(files):
    files.entries["root_src"] = SimpleNamespace(
        id="root_src", pid=None, name="源库", is_directory=True, is_active=True, logical_path="/知识库/源库"
    )
    files.entries["root_tgt"] = SimpleNamespace(
        id="root_tgt", pid=None, name="目标库", is_directory=True, is_active=True, logical_path="/知识库/目标库"
    )


# ---------- 文件名净化 ----------


def test_sanitize_filename_strips_illegal_chars_and_fallbacks():
    # 每个非法字符替换为一个下划线, 连续空白压成一个
    assert sanitize_filename('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j.md"
    assert sanitize_filename("  ...标题  一  ") == "标题 一.md"
    assert sanitize_filename("") == "未命名.md"
    assert sanitize_filename("x" * 150).endswith(".md")
    assert len(sanitize_filename("x" * 150)) == 100 + 3


# ---------- 文本文件落库 / 原地替换 ----------


@pytest.mark.asyncio
async def test_save_text_document_creates_entry_in_library_and_registers_document():
    service, files, docs, _, task = _service()
    document, entry, changed = await service.save_text_document(
        "u1", "tgt", "第一篇.md", "# 你好\n正文".encode("utf-8"), description="测试"
    )
    assert changed is True and entry.name == "第一篇.md" and entry.pid == "root_tgt"
    assert document.project_id == "tgt" and document.entry_id == entry.id
    assert document.parse_status == "pending" and document.content_hash == entry.content_hash
    # 新建不触发替换与任务派发(由调用方 reparse)
    assert files.replacements == [] and task.created == []


@pytest.mark.asyncio
async def test_save_text_document_same_name_conflict_appends_suffix():
    service, files, docs, _, _ = _service()
    await service.save_text_document("u1", "tgt", "标题.md", b"v1")
    _, second, _ = await service.save_text_document("u1", "tgt", "标题.md", b"v2")
    assert second.name != "标题.md" and second.name.startswith("标题-") and second.name.endswith(".md")


@pytest.mark.asyncio
async def test_replace_resets_parse_and_deletes_stale_vectors_then_reparse_dispatches():
    service, files, docs, chunk, task = _service()
    document, entry, _ = await service.save_text_document("u1", "tgt", "文章.md", "旧内容".encode("utf-8"))
    document.parse_status = "completed"
    document.chunk_count = 3
    # 原地替换: 条目 / 文档 ID 不变, 文档重置为待解析, 旧向量被清理
    same_doc, same_entry, changed = await service.save_text_document(
        "u1", "tgt", "文章.md", "新内容".encode("utf-8"), document_id=document.id
    )
    assert same_doc.id == document.id and same_entry.id == entry.id and changed is True
    assert document.parse_status == "pending" and document.chunk_count == 0
    assert document.content_hash == entry.content_hash
    assert chunk.deleted == [document.id]
    # 内容未变化: 不重置、不清理
    _, _, changed_again = await service.save_text_document(
        "u1", "tgt", "文章.md", "新内容".encode("utf-8"), document_id=document.id
    )
    assert changed_again is False and chunk.deleted == [document.id]
    # 重解析派发: 模型齐全 → 创建 rag_document_parse 任务
    assert await service.reparse([document], "u1") is None
    assert task.created == [("rag_document_parse", {"document_id": document.id}, "u1")]
    # 读回内容
    assert await service.read_document(document.id) == "新内容".encode("utf-8")


@pytest.mark.asyncio
async def test_reparse_warns_when_models_missing_and_dispatches_nothing():
    service, files, docs, _, task = _service(missing=("chat",))
    document, _, _ = await service.save_text_document("u1", "tgt", "a.md", b"x")
    warning = await service.reparse([document], "u1")
    assert warning and "对话(LLM)" in warning
    assert task.created == []


@pytest.mark.asyncio
async def test_save_text_document_missing_document_or_library_404():
    service, files, docs, _, _ = _service()
    with pytest.raises(NotFoundError):
        await service.save_text_document("u1", "tgt", "a.md", b"x", document_id="nope")
    with pytest.raises(NotFoundError):
        await service.save_text_document("u1", "no-such-lib", "a.md", b"x")


# ---------- 跨库迁移 ----------


def _seed_library(files):
    _seed_roots(files)
    a = files.seed("root_src", "a.md", content=b"AAA")
    sub = files.seed("root_src", "sub", is_directory=True)
    b = files.seed(sub.id, "b.md", content=b"BBB")
    c = files.seed(sub.id, "c.md", content=b"CCC")
    occupied = files.seed("root_tgt", "c.md", content=b"occupied")
    return a, sub, b, c, occupied


async def _register(docs, project_id, *entries):
    out = []
    for entry in entries:
        doc = await docs.add(
            SimpleNamespace(
                project_id=project_id, name=entry.name, entry_id=entry.id,
                content_hash=entry.content_hash, file_size_bytes=entry.file_size_bytes,
                physical_path=entry.logical_path,
            )
        )
        doc.parse_status = "completed"
        doc.chunk_count = 2
        out.append(doc)
    return out


@pytest.mark.asyncio
async def test_move_entries_file_updates_project_path_parse_and_vectors():
    service, files, docs, chunk, task = _service()
    a, sub, b, c, _ = _seed_library(files)
    (doc_a,) = await _register(docs, "src", a)
    result = await service.move_entries("src", [a.id], "tgt", owner_user_id="u1")
    assert result["moved_entries"] == 1 and [d.id for d in result["documents"]] == [doc_a.id]
    assert a.pid == "root_tgt" and a.logical_path == "/知识库/目标库/a.md"
    assert doc_a.project_id == "tgt" and doc_a.physical_path == "/知识库/目标库/a.md"
    assert doc_a.parse_status == "pending" and doc_a.chunk_count == 0
    assert chunk.deleted == [doc_a.id]


@pytest.mark.asyncio
async def test_move_entries_folder_moves_subtree_and_all_documents():
    service, files, docs, chunk, task = _service()
    a, sub, b, c, _ = _seed_library(files)
    await _register(docs, "src", a, b, c)
    result = await service.move_entries("src", [sub.id], "tgt")
    assert sub.pid == "root_tgt" and sub.logical_path == "/知识库/目标库/sub"
    assert b.logical_path == "/知识库/目标库/sub/b.md" and c.logical_path == "/知识库/目标库/sub/c.md"
    # 目录外文件不受影响; 目录内全部文档改归属并重解析
    assert a.pid == "root_src" and a.logical_path == "/知识库/源库/a.md"
    assert {d.project_id for d in result["documents"]} == {"tgt"} and len(result["documents"]) == 2
    assert all(d.physical_path.startswith("/知识库/目标库/sub/") for d in result["documents"])
    assert await service.reparse(result["documents"], "u1") is None
    assert len(task.created) == 2
    # 根目录级同名(c.md 目标库已存在)不受影响: 本例移动的是 sub 目录


@pytest.mark.asyncio
async def test_move_entries_conflict_raises_before_document_update():
    service, files, docs, chunk, _ = _service()
    a, sub, b, c, occupied = _seed_library(files)
    await _register(docs, "src", a, c)
    # 第二个条目 c.md 与目标库根目录同名 → ConflictError(真实 transaction 整体回滚, 这里用假事务不模拟回滚);
    # 冲突发生在文档归属更新之前, 因此文档归属不变、向量不清理
    with pytest.raises(ConflictError):
        await service.move_entries("src", [a.id, c.id], "tgt")
    # 冲突条目仍在原子目录 sub 内
    assert c.pid == sub.id and c.logical_path == "/知识库/源库/sub/c.md"
    assert all(d.project_id == "src" for d in docs.docs.values())
    assert chunk.deleted == []


@pytest.mark.asyncio
async def test_move_entries_validation_errors():
    service, files, docs, _, _ = _service()
    a, sub, b, c, occupied = _seed_library(files)
    with pytest.raises(ValueError):
        await service.move_entries("src", [], "tgt")
    with pytest.raises(ValueError):
        await service.move_entries("src", [a.id], "src")
    with pytest.raises(NotFoundError):
        await service.move_entries("src", [a.id], "no-such")
    with pytest.raises(NotFoundError):
        await service.move_entries("no-such", [a.id], "tgt")
    with pytest.raises(NotFoundError):
        await service.move_entries("src", ["ghost"], "tgt")
    # 条目不属于源库
    with pytest.raises(ValueError):
        await service.move_entries("tgt", [a.id], "src")
    with pytest.raises(ValueError):
        await service.move_entries("src", [a.id], "tgt", target_pid=sub.id)


@pytest.mark.asyncio
async def test_move_document_returns_updated_document():
    service, files, docs, _, _ = _service()
    a, *_ = _seed_library(files)
    (doc_a,) = await _register(docs, "src", a)
    moved, documents = await service.move_document(doc_a.id, "tgt")
    assert moved.id == doc_a.id and moved.project_id == "tgt" and len(documents) == 1
    with pytest.raises(NotFoundError):
        await service.move_document("ghost", "tgt")
    doc_no_entry = await docs.add(SimpleNamespace(
        project_id="src", name="x", entry_id=None, content_hash="", file_size_bytes=0, physical_path="/x"
    ))
    with pytest.raises(NotFoundError):
        await service.move_document(doc_no_entry.id, "tgt")


@pytest.mark.asyncio
async def test_rename_document_file_best_effort_and_read_missing():
    service, files, docs, _, _ = _service()
    document, entry, _ = await service.save_text_document("u1", "tgt", "old.md", b"hello")
    assert await service.rename_document_file(document.id, "new.md") is True
    assert entry.name == "new.md" and document.name == "new.md"
    assert await service.read_document_content(None) is None
    assert await service.read_document("nope") is None
    files.entries.pop(entry.id)
    assert await service.read_document(document.id) is None
    assert await service.rename_document_file("nope", "x.md") is False
