"""博客 AI 辅助创作(REQ-022): 图片落库/可见性 + 润色提示词 + 文生图/图生图 用替身服务单测"""

import base64
from types import SimpleNamespace

import pytest

from common.utils.fastapi_ex.exceptions import BusinessError, ForbiddenError, NotFoundError
from module_life.service import blog_ai
from module_life.service.blog_ai import BlogAiService, _image_ext, image_url

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class _FakeFiles:
    """内存版 FileService(只实现本服务用到的几个方法)"""

    def __init__(self):
        self.entries: dict[str, SimpleNamespace] = {}
        self.uploaded: list[tuple[str, str, str | None]] = []
        self.folder_pid: str | None = None

    async def ensure_module_root(self, key, label, user_id):
        return SimpleNamespace(id="root-life", source_module=key)

    async def ensure_folder(self, name, pid, user_id):
        self.folder_pid = pid
        return SimpleNamespace(id=f"folder-{name}", source_module="life")

    async def upload_file(self, upload, description, pid, owner_user_id):
        content = await upload.read()
        entry_id = f"entry{len(self.entries) + 1}"
        filename = upload.filename
        self.entries[entry_id] = SimpleNamespace(
            id=entry_id,
            name=filename,
            is_directory=False,
            is_active=True,
            user_id=owner_user_id,
            source_module="life",
            mime_type=upload.headers.get("content-type") if upload.headers else "",
            content=content,
        )
        self.uploaded.append((pid, filename, owner_user_id))
        return self.entries[entry_id]

    async def get_file_entry(self, entry_id):
        return self.entries.get(entry_id)

    async def read_file_bytes(self, entry_id):
        return self.entries[entry_id].content

    async def get_file_info_for_download(self, entry_id):
        return self.entries[entry_id].name, self.entries[entry_id].mime_type, f"key-{entry_id}"

    async def stream_file_content(self, file_key):
        yield f"stream-of-{file_key}".encode()


class _FakeLlm:
    """记录请求并返回预设结果"""

    def __init__(self, chat_text: str = "优化后的文字", image_ok: bool = True):
        self.chat_text = chat_text
        self.image_ok = image_ok
        self.chat_requests = []
        self.image_requests = []

    async def chat_completion(self, request):
        self.chat_requests.append(request)
        return SimpleNamespace(content=self.chat_text)

    async def generate_image(self, request):
        self.image_requests.append(request)
        return SimpleNamespace(
            ok=self.image_ok,
            error="" if self.image_ok else "上游 503",
            model_id="cfg-image",
            model="qwen-image-3.0",
            capability="image_edit" if request.image else "image",
            images=[SimpleNamespace(url="data:image/png;base64," + base64.b64encode(_PNG_MAGIC).decode(), revised_prompt="改写后的提示词")],
        )


class _FakeBlogDao:
    def __init__(self, referenced: bool = False):
        self.referenced = referenced
        self.calls = []

    async def exists_visible_image_reference(self, entry_id, user_id):
        self.calls.append((entry_id, user_id))
        return self.referenced


def _service(files=None, llm=None, dao=None) -> BlogAiService:
    return BlogAiService(file_service=files or _FakeFiles(), llm_service=llm or _FakeLlm(), blog_dao=dao or _FakeBlogDao())


# ---------- 图片上传 / 读图 ----------


@pytest.mark.asyncio
async def test_upload_image_stores_under_user_folder_and_returns_platform_url():
    files, service = _FakeFiles(), None
    service = _service(files=files)
    result = await service.upload_image("u1", "photo.JPG", _PNG_MAGIC)
    assert result["url"] == image_url(result["entry_id"]) == f"/life/blog/image/{result['entry_id']}"
    assert files.folder_pid == "root-life"  # 模块根下的用户子目录
    assert files.uploaded[0][0] == "folder-u1" and files.uploaded[0][2] == "u1"
    assert result["name"].startswith("upload_") and result["name"].endswith(".jpg")


@pytest.mark.asyncio
async def test_upload_image_rejects_bad_ext_empty_and_oversize():
    service = _service()
    with pytest.raises(ValueError, match="不支持的图片格式"):
        await service.upload_image("u1", "a.svg", b"x")
    with pytest.raises(ValueError, match="为空"):
        await service.upload_image("u1", "a.png", b"")
    with pytest.raises(ValueError, match="10MB"):
        await service.upload_image("u1", "a.png", b"x" * (blog_ai.BLOG_IMAGE_MAX_BYTES + 1))


@pytest.mark.asyncio
async def test_can_view_image_owner_referenced_or_denied():
    entry = SimpleNamespace(id="e1", source_module="life", user_id="owner")
    dao = _FakeBlogDao(referenced=True)
    service = _service(dao=dao)
    assert await service.can_view_image("owner", entry) and dao.calls == []  # 创建者直通
    assert await service.can_view_image("viewer", entry) and dao.calls == [("e1", "viewer")]  # 可见文章引用
    assert not await service.can_view_image("viewer", SimpleNamespace(id="e2", source_module="rag", user_id="x"))


@pytest.mark.asyncio
async def test_open_image_404_and_403_and_stream():
    files, service = _FakeFiles(), None
    service = _service(files=files)
    created = await service.upload_image("owner", "a.png", _PNG_MAGIC)
    with pytest.raises(NotFoundError):
        await service.open_image("owner", "missing")
    with pytest.raises(ForbiddenError):
        await service.open_image("stranger", created["entry_id"])
    mime, stream = await service.open_image("owner", created["entry_id"])
    assert mime == "image/png"
    assert b"".join([chunk async for chunk in stream]) == f"stream-of-key-{created['entry_id']}".encode()


# ---------- 选中文本润色 ----------


@pytest.mark.asyncio
async def test_polish_builds_prompt_with_user_model_and_strips_fences(monkeypatch):
    captured = {}

    async def fake_resolve(self, model_type, *, user_id=None, **_):
        captured["args"] = (model_type, user_id)
        return SimpleNamespace(id="cfg-chat", model="qwen-plus")

    monkeypatch.setattr(blog_ai.ModelEntryService, "resolve_config", fake_resolve)
    llm = _FakeLlm(chat_text="```\n更通顺的句子。\n```")
    service = _service(llm=llm)
    result = await service.polish("u1", "一个句子。", "更正式")
    assert captured["args"] == ("chat", "u1")
    request = llm.chat_requests[0]
    assert request.model_id == "cfg-chat" and request.streaming is False
    system, user = request.messages  # ChatRequest 校验器已把 dict 转为 LangChain 消息
    assert system.type == "system" and "只输出优化后的文字" in system.content
    assert "指令：更正式" in user.content and "一个句子。" in user.content
    assert result["text"] == "更通顺的句子。" and result["model"] == "qwen-plus" and result["instruction"] == "更正式"


@pytest.mark.asyncio
async def test_polish_default_instruction_and_empty_result(monkeypatch):
    monkeypatch.setattr(
        blog_ai.ModelEntryService, "resolve_config",
        lambda self, model_type, *, user_id=None, **_: _async_value(SimpleNamespace(id="c", model="m")),
    )
    llm = _FakeLlm(chat_text="  ")
    with pytest.raises(BusinessError, match="未返回优化结果"):
        await _service(llm=llm).polish("u1", "x", "")
    # 空指令回退默认润色
    llm_ok = _FakeLlm()
    result = await _service(llm=llm_ok).polish("u1", "x", "   ")
    assert result["instruction"] == blog_ai._DEFAULT_POLISH_INSTRUCTION


# ---------- 文生图 / 图生图 ----------


@pytest.mark.asyncio
async def test_generate_image_text_to_image_persists_data_url_result():
    files, llm = _FakeFiles(), _FakeLlm()
    result = await _service(files=files, llm=llm).generate_image("u1", "  一只猫  ")
    assert llm.image_requests[0].image is None and llm.image_requests[0].n == 1
    assert result["url"] == f"/life/blog/image/{result['entry_id']}"
    assert files.entries[result["entry_id"]].content == _PNG_MAGIC
    assert result["revised_prompt"] == "改写后的提示词"
    assert result["capability"] == "image" and result["prompt"] == "一只猫" and result["model"] == "qwen-image-3.0"


@pytest.mark.asyncio
async def test_generate_image_edit_uses_selected_image_as_reference():
    files, llm, dao = _FakeFiles(), _FakeLlm(), _FakeBlogDao(referenced=True)
    service = _service(files=files, llm=llm, dao=dao)
    original = await service.upload_image("owner", "a.png", _PNG_MAGIC)
    # 其他人可见文章引用了原图 → 可作参考图做改图
    result = await service.generate_image("viewer", "改成水彩风", image_entry_id=original["entry_id"])
    expected = "data:image/png;base64," + base64.b64encode(_PNG_MAGIC).decode()
    assert llm.image_requests[0].image == expected and llm.image_requests[0].prompt == "改成水彩风"
    assert result["capability"] == "image_edit" and result["entry_id"] != original["entry_id"]
    assert files.entries[result["entry_id"]].name.endswith(".png")


@pytest.mark.asyncio
async def test_generate_image_reference_forbidden_and_missing_and_upstream_failure():
    service = _service()
    original = await service.upload_image("owner", "a.png", _PNG_MAGIC)
    with pytest.raises(NotFoundError):
        await service.generate_image("owner", "x", image_entry_id="missing")
    with pytest.raises(ForbiddenError):
        await service.generate_image("stranger", "x", image_entry_id=original["entry_id"])
    with pytest.raises(BusinessError, match="上游 503"):
        await _service(llm=_FakeLlm(image_ok=False)).generate_image("u1", "x")


@pytest.mark.asyncio
async def test_download_image_scheme_and_sniffing():
    with pytest.raises(BusinessError, match="协议不支持"):
        await BlogAiService._download_image("ftp://example.com/a.png")
    content, ext = await BlogAiService._download_image("data:;base64," + base64.b64encode(b"\xff\xd8\xff" + b"0" * 8).decode())
    assert ext == "jpg" and content.startswith(b"\xff\xd8\xff")
    assert _image_ext(b"GIF89a" + b"0" * 8, "") == "gif"
    assert _image_ext(b"RIFF" + b"0000" + b"WEBP" + b"0" * 8, "") == "webp"
    with pytest.raises(BusinessError):
        _image_ext(b"not-an-image", "text/plain")


async def _async_value(value):
    return value


# ---------- DAO: 图片可见引用 SQL(不依赖真实库, 经 DaoRel 包装前的原函数 + 替身 session 编译语句) ----------


@pytest.mark.asyncio
async def test_visible_image_reference_sql_covers_owner_public_and_group():
    from module_life.dao.life import LifeDao
    from module_life.do.life import LifeBlogPost

    captured = {}

    class _Result:
        def first(self):
            return "some-post-id"

    class _Session:
        async def exec(self, stmt):
            captured["stmt"] = stmt
            return _Result()

    raw = LifeDao.exists_visible_image_reference.__wrapped__
    assert await raw(LifeDao(LifeBlogPost), "abc", "u1", session=_Session()) is True
    sql = " ".join(str(captured["stmt"].compile(compile_kwargs={"literal_binds": True})).split())
    # 引用匹配走 image_refs 列(REQ-023: 正文已落知识库文件, 不再 LIKE content_md)的 autoescape LIKE;
    # 可见性三分支: 本人 / 公开广场 / 所属群组共享(非隐秘)
    assert "ESCAPE" in sql and "life_group_member" in sql
    assert "life_blog_post.image_refs LIKE" in sql and "content_md" not in sql
    assert "life_blog_post.owner_user_id = 'u1'" in sql
    assert "life_blog_post.is_public = true AND life_blog_post.is_private = false" in sql
