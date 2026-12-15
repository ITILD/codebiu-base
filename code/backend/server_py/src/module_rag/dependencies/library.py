"""知识库文件库服务依赖(REQ-023): 跨库迁移 / 博客正文落库"""

from module_rag.service.library import LibraryService


async def get_library_service() -> LibraryService:
    """按默认装配返回知识库文件库服务"""
    return LibraryService()
