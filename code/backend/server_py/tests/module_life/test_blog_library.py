"""BlogService 单测(REQ-023): 正文 ⇄ 知识库文件同步 / 存量懒迁移 / 迁移知识库 / 图片引用抽取

不依赖数据库、对象存储: 以假 LifeDao / 假 LibraryService 注入。
"""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from common.utils.db.schema.pagination import PaginationParams
from common.utils.fastapi_ex.exceptions import NotFoundError
from module_life.service.blog import BlogService, extract_image_refs, make_excerpt
from module_life.do.blog_ai import BLOG_IMAGE_URL_PREFIX


class _FakeLifeDao:
    def __init__(self, rows=None):
        self.model = SimpleNamespace
        self.rows: dict[str, SimpleNamespace] = {r.id: r for r in (rows or [])}
        self.patches: list[tuple[str, dict]] = []
        self.deleted: list[str] = []

    async def get(self, row_id, session=None):
        return self.rows.get(row_id)

    async def get_visible_blog(self, row_id, user_id, session=None):
        row = self.rows.get(row_id)
        if row is None:
            return None
        if row.owner_user_id == user_id or (row.is_public and not row.is_private):
            return row
        return None

    async def add(self, row, session=None):
        self.rows[row.id] = row
        return row

    async def update_fields(self, row_id, session=None, **changes):
        self.patches.append((row_id, changes))
        row = self.rows.get(row_id)
        if row is None:
            return None
        for key, value in changes.items():
            setattr(row, key, value)
        return row

    async def delete_by_id(self, row_id, session=None):
        self.deleted.append(row_id)
        return self.rows.pop(row_id, None) is not None

    async def list_page(self, user_id=None, scope="mine", keyword="", offset=0, limit=10, group_id=None):
        return list(self.rows.values())[offset: offset + limit]

    async def count(self, **kwargs):
        return len(self.rows)


class _FakeLibrary:
    def __init__(self, files: dict[str, bytes] | None = None):
        self.files: dict[str, bytes] = dict(files or {})
        self.docs: dict[str, SimpleNamespace] = {}
        self.calls: list[tuple] = []
        self.missing_entry = False

    async def ensure_blog_library(self, user_id):
        self.calls.append(("ensure_blog_library", user_id))
        return SimpleNamespace(id="blog-kb", name="默认博客知识库")

    async def get_project(self, project_id):
        if project_id is None:
            return None
        return SimpleNamespace(id=project_id, name=f"库-{project_id}")

    async def save_text_document(
        self, user_id, project_id, filename, content, *, description=None, document_id=None
    ):
        self.calls.append(("save", user_id, project_id, filename, content, document_id))
        if document_id:
            if self.missing_entry or document_id not in self.docs:
                raise NotFoundError("条目不存在或已被删除")
            doc = self.docs[document_id]
            changed = self.files[doc.entry_id] != content
            self.files[doc.entry_id] = content
            return doc, SimpleNamespace(id=doc.entry_id, content_hash="h2"), changed
        entry_id = f"entry{len(self.docs) + 1}"
        self.files[entry_id] = content
        doc = SimpleNamespace(id=f"doc{len(self.docs) + 1}", entry_id=entry_id, project_id=project_id,
                              name=filename, content_hash="h1")
        self.docs[doc.id] = doc
        return doc, SimpleNamespace(id=entry_id, content_hash="h1"), True

    async def read_document(self, document_id):
        doc = self.docs.get(document_id)
        return self.files.get(doc.entry_id) if doc else None

    async def rename_document_file(self, document_id, new_name):
        self.calls.append(("rename", document_id, new_name))
        return True

    async def delete_document(self, document_id):
        self.calls.append(("delete_document", document_id))
        if document_id not in self.docs:
            raise NotFoundError("文档不存在")
        self.docs.pop(document_id)

    async def move_document(self, document_id, target_project_id, owner_user_id=None):
        self.calls.append(("move_document", document_id, target_project_id))
        doc = self.docs[document_id]
        doc.project_id = target_project_id
        return doc, [doc]

    async def reparse(self, documents, user_id):
        self.calls.append(("reparse", [d.id for d in documents], user_id))
        return None


class _FakeUserDao:
    async def get_display_names(self, ids):
        return {uid: f"name-{uid}" for uid in ids}


class _Req(BaseModel):
    title: str = "标题"
    summary: str = ""
    content_md: str | None = ""
    tags: list[str] = []
    is_public: bool = False
    is_private: bool = False
    group_id: str | None = None


class _Row(SimpleNamespace):
    """模拟 SQLModel 行: 支持 model_dump"""

    def model_dump(self, **kwargs):
        return dict(self.__dict__)


def _row(**overrides):
    base = dict(
        id="p1", owner_user_id="u1", title="旧标题", summary="", content_md="", document_id=None,
        project_id=None, excerpt="", image_refs="", tags=[], is_public=False, is_private=False,
        group_id=None,
    )
    base.update(overrides)
    return _Row(**base)


def _service(rows=None, library=None):
    dao = _FakeLifeDao(rows)
    service = BlogService(dao=dao, user_dao=_FakeUserDao(), library=library or _FakeLibrary())
    return service, dao, service.library


# ---------- 派生数据 ----------


def test_extract_image_refs_and_make_excerpt():
    content = (
        "# 标题\n\n第一段 **加粗** 文本, 链接[示例](https://x.y)。\n\n"
        f"![a]({BLOG_IMAGE_URL_PREFIX}abc12345)\n\n![b]({BLOG_IMAGE_URL_PREFIX}abc12345) "
        f"![c]({BLOG_IMAGE_URL_PREFIX}def67890)\n\n> 引用\n- 列表项\n---\n"
    )
    assert extract_image_refs(content) == ["abc12345", "def67890"]
    assert extract_image_refs("") == []
    excerpt = make_excerpt(content)
    assert "第一段 加粗 文本, 链接示例。" in excerpt
    assert "abc12345" not in excerpt and "#" not in excerpt and "---" not in excerpt


# ---------- 创建 ----------


@pytest.mark.asyncio
async def test_create_writes_content_to_default_blog_library_and_derives_columns():
    service, dao, lib = _service()
    req = _Req(title="我的/第一篇", content_md=f"# 你好\n![图]({BLOG_IMAGE_URL_PREFIX}abc12345)")
    row, warning = await service.create("u1", req)
    assert warning is None and row.owner_user_id == "u1"
    assert ("ensure_blog_library", "u1") in lib.calls
    save = next(c for c in lib.calls if c[0] == "save")
    assert save[1] == "u1" and save[2] == "blog-kb" and save[3] == "我的_第一篇.md" and save[5] is None
    assert row.document_id == "doc1" and row.project_id == "blog-kb" and row.content_md == ""
    assert row.image_refs == "abc12345" and "你好" in row.excerpt
    assert ("reparse", ["doc1"], "u1") in lib.calls


@pytest.mark.asyncio
async def test_create_private_drops_group_and_empty_content():
    service, dao, lib = _service()
    row, _ = await service.create("u1", _Req(is_private=True, group_id="g1", content_md=""))
    assert row.group_id is None and row.excerpt == "" and row.image_refs == ""


# ---------- 详情: 存量懒迁移 / 文件缺失 ----------


@pytest.mark.asyncio
async def test_get_detail_lazy_migrates_legacy_post_and_reads_from_library():
    lib = _FakeLibrary()
    service, dao, _ = _service(rows=[_row(content_md="# 存量正文\n内容")], library=lib)
    data = await service.get_detail("p1", "u1")
    assert data["content_md"] == "# 存量正文\n内容" and data["content_missing"] is False
    assert data["project_name"] == "库-blog-kb" and data["owner_name"] == "name-u1"
    row = dao.rows["p1"]
    assert row.document_id == "doc1" and row.project_id == "blog-kb" and row.content_md == ""
    assert dao.patches[0] == ("p1", {"document_id": "doc1", "project_id": "blog-kb", "content_md": "",
                                     "excerpt": "存量正文 内容", "image_refs": ""})
    assert ("reparse", ["doc1"], "u1") in lib.calls
    # 再次读取直接走文件
    data = await service.get_detail("p1", "u1")
    assert data["content_md"] == "# 存量正文\n内容"


@pytest.mark.asyncio
async def test_get_detail_missing_file_falls_back_and_flags():
    lib = _FakeLibrary()
    service, dao, _ = _service(rows=[_row(document_id="docX", project_id="blog-kb", content_md="兜底")], library=lib)
    data = await service.get_detail("p1", "u1")
    assert data["content_md"] == "兜底" and data["content_missing"] is True
    # 不可见 / 不存在 → 404
    with pytest.raises(NotFoundError):
        await service.get_detail("p1", "u2")
    with pytest.raises(NotFoundError):
        await service.get_detail("ghost", "u1")


@pytest.mark.asyncio
async def test_get_detail_legacy_public_post_visible_to_others_and_migrates_for_owner():
    lib = _FakeLibrary()
    service, dao, _ = _service(rows=[_row(content_md="公开正文", is_public=True)], library=lib)
    data = await service.get_detail("p1", "viewer")
    assert data["content_md"] == "公开正文"
    # 懒迁移写入属主的默认博客知识库
    save = [c for c in lib.calls if c[0] == "save"][-1]
    assert save[1] == "u1"


# ---------- 更新 ----------


@pytest.mark.asyncio
async def test_update_replaces_content_in_place_and_renames_file():
    lib = _FakeLibrary()
    service, dao, _ = _service(rows=[_row(document_id="doc1", project_id="blog-kb")], library=lib)
    await lib.save_text_document("u1", "blog-kb", "旧标题.md", b"old")
    warning = await service.update("p1", "u1", _Req(title="新标题", content_md="new body", summary="s"))
    assert warning is None
    save = [c for c in lib.calls if c[0] == "save"][-1]
    assert save[5] == "doc1" and save[3] == "新标题.md" and save[4] == b"new body"
    assert ("rename", "doc1", "新标题.md") in lib.calls
    assert ("reparse", ["doc1"], "u1") in lib.calls
    row = dao.rows["p1"]
    assert row.title == "新标题" and row.summary == "s" and row.document_id == "doc1"
    assert "new body" in row.excerpt


@pytest.mark.asyncio
async def test_update_recreates_file_when_entry_missing_and_migrates_metadata_only_edit():
    lib = _FakeLibrary()
    lib.missing_entry = True
    service, dao, _ = _service(rows=[_row(document_id="docGone", project_id="blog-kb")], library=lib)
    await service.update("p1", "u1", _Req(content_md="rebuilt"))
    row = dao.rows["p1"]
    assert row.document_id == "doc1" and row.project_id == "blog-kb" and "rebuilt" in row.excerpt
    # 仅改元数据: 存量正文顺手懒迁移
    service2, dao2, _ = _service(rows=[_row(content_md="legacy body")])
    await service2.update("p1", "u1", _Req(summary="only summary", content_md=None))
    assert dao2.rows["p1"].document_id == "doc1" and dao2.rows["p1"].summary == "only summary"


@pytest.mark.asyncio
async def test_update_private_drops_group_and_rejects_non_owner():
    service, dao, _ = _service(rows=[_row(group_id="g1")])
    await service.update("p1", "u1", _Req(is_private=True, content_md=None))
    assert dao.rows["p1"].group_id is None
    with pytest.raises(Exception):
        await service.update("p1", "u2", _Req(content_md=None))


# ---------- 删除 / 迁移 ----------


@pytest.mark.asyncio
async def test_delete_removes_library_document_and_row():
    lib = _FakeLibrary()
    service, dao, _ = _service(rows=[_row(document_id="doc1")], library=lib)
    await service.delete("p1", "u1")
    assert ("delete_document", "doc1") in lib.calls and dao.deleted == ["p1"]
    # 文件已不存在: 容忍
    lib2 = _FakeLibrary()
    service2, dao2, _ = _service(rows=[_row(document_id="docGone")], library=lib2)
    await service2.delete("p1", "u1", is_admin=True)
    assert dao2.deleted == ["p1"]


@pytest.mark.asyncio
async def test_move_updates_project_and_dispatches_reparse():
    lib = _FakeLibrary()
    await lib.save_text_document("u1", "blog-kb", "旧标题.md", b"body")
    service, dao, _ = _service(rows=[_row(document_id="doc1", project_id="blog-kb")], library=lib)
    result = await service.move("p1", "u1", "kb-2")
    assert ("move_document", "doc1", "kb-2") in lib.calls
    assert result["project_id"] == "kb-2" and result["document_id"] == "doc1"
    assert dao.patches[-1] == ("p1", {"project_id": "kb-2"})
    # 存量未入库: 先懒迁移再迁移
    service2, dao2, _ = _service(rows=[_row(content_md="legacy")])
    result2 = await service2.move("p1", "u1", "kb-2")
    assert result2["project_id"] == "kb-2" and dao2.rows["p1"].document_id == "doc1"


@pytest.mark.asyncio
async def test_list_page_attaches_project_name():
    service, dao, _ = _service(rows=[_row(project_id="blog-kb"), _row(id="p2")])
    response = await service.list_page("u1", PaginationParams())
    names = {item["id"]: item["project_name"] for item in response.items}
    assert names == {"p1": "库-blog-kb", "p2": None}
    assert all(item["content_md"] == "" and "image_refs" not in item for item in response.items)
