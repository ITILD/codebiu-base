"""对话关联文件(临时工作目录)投影: 上传附件 + 沙箱生成产物

问答的「临时知识库」落地为会话沙箱工作区（`agent-<conversation_id>`）：
- 上传附件原文件在 `attachments/`（同时入库临时知识库供检索）；
- AI 生成的文档/网页/图片在工作区其它路径（由运行时 `sys.code_exec` / 技能包写出）。
本模块只做路径分类、可预览判定与下载 URL 拼装，供 service（产物回传）与
controller（对话文件列表/下载）共用，避免前后端口径漂移。
"""

from urllib.parse import quote

#: 作为「交付物」回传到消息里的类型（网页/办公文档/图片/数据等）
DELIVERABLE_EXTS = {
    ".pptx", ".ppt", ".docx", ".doc", ".xlsx", ".xls", ".pdf",
    ".csv", ".txt", ".md", ".json", ".zip",
    ".html", ".htm", ".css", ".js", ".svg",
    ".png", ".jpg", ".jpeg", ".gif", ".webp",
}
#: 支持浏览器端预览的类型（图片/PDF/Office/文本代码），与前端白名单一致
PREVIEWABLE_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".ico", ".tiff", ".tif", ".avif",
    ".pdf",
    ".docx", ".docm", ".doc", ".dot", ".rtf", ".odt",
    ".xlsx", ".xlsm", ".xlsb", ".xls", ".csv", ".tsv",
    ".pptx", ".pptm", ".ppsx",
    ".txt", ".md", ".markdown", ".log", ".json", ".xml", ".yaml", ".yml", ".html", ".htm",
    ".css", ".js",
}
#: 上传附件在会话工作区中的目录
UPLOAD_DIR = "attachments/"
#: 这些前缀是运行时资源/内部管理文件，不属于对话关联文件
HIDDEN_PREFIXES = ("skills/", "_codebiu_", ".codebiu")
#: 产物回传时额外跳过的输入目录（上传附件是输入，不是本轮产出）
DELIVERABLE_IGNORE_PREFIXES = (UPLOAD_DIR, "skills/")
#: 单轮最多回传的产物数
DELIVERABLE_MAX_FILES = 10


def deliverable_url(conversation_id: str, path: str) -> str:
    """产物下载地址（后端相对路径，前端统一拼 /base_server 并携带鉴权头）"""
    return f"/rag/rag-chat/{conversation_id}/sandbox-files/{quote(path, safe='/')}"


def _ext(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    idx = name.rfind(".")
    return name[idx:].lower() if idx > 0 else ""


def is_hidden_path(path: str) -> bool:
    """运行时资源/内部管理文件不进入对话文件视图"""
    return path.startswith(HIDDEN_PREFIXES)


def is_previewable(path: str) -> bool:
    """是否支持浏览器端在线预览"""
    return _ext(path) in PREVIEWABLE_EXTS


def build_file_item(conversation_id: str, path: str, size: int) -> dict:
    """单文件投影（列表与下载卡片共用的字段口径）"""
    return {
        "name": path.rsplit("/", 1)[-1],
        "path": path,
        "size": int(size or 0),
        "category": "upload" if path.startswith(UPLOAD_DIR) else "generated",
        "url": deliverable_url(conversation_id, path),
        "previewable": is_previewable(path),
    }


def build_deliverable_items(conversation_id: str, changes: list[dict]) -> list[dict]:
    """本轮产物回传：只保留交付物类型，跳过输入附件/技能资源"""
    items: list[dict] = []
    for change in changes:
        path = str(change.get("path") or "")
        if not path or is_hidden_path(path) or path.startswith(DELIVERABLE_IGNORE_PREFIXES):
            continue
        if _ext(path) not in DELIVERABLE_EXTS:
            continue
        items.append(build_file_item(conversation_id, path, change.get("size") or 0))
        if len(items) >= DELIVERABLE_MAX_FILES:
            break
    return items


def build_conversation_file_items(conversation_id: str, files) -> list[dict]:
    """对话关联文件列表：上传附件在前，生成产物在后，各自按路径排序"""
    items = [
        build_file_item(conversation_id, info.path, info.size)
        for info in files
        if not is_hidden_path(info.path)
    ]
    items.sort(key=lambda item: (0 if item["category"] == "upload" else 1, item["path"]))
    return items
