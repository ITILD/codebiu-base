"""FEAT-SANDBOX-001 真实工作区场景验收: 多轮 PPTX/DOCX/XLSX 与图像 CV 处理

覆盖「runtime + 本地沙箱」的端到端场景:
1. 多轮对话创建/修改 PPTX: node(pptxgenjs) 生成 deck.pptx → 下一轮解包改 XML 重新打包
2. 多轮对话创建/修改 DOCX: node(docx) 生成 report.docx → 下一轮解包改 XML 重新打包
3. 多轮对话创建/修改 XLSX: openpyxl 生成 report.xlsx → 下一轮改单元格并回读
4. 图像附件 → 动态生成 python 脚本做二值化 → 下一轮继续处理后一张图(cv2 就绪才跑)
共同验证: 会话工作区跨轮续跑、变更文件回传、附件投放路径约定 attachments/、
产物清单(跨执行累积 + 交付物白名单 + 下载 URL)供问答 FILE_GEN 回传。
同一套场景在 E2B 云沙箱上复跑(TestE2BWorkspaceLive, 需 CODEBIU_E2B_LIVE_TEST=1 显式开启, 计费)。
"""

import importlib.util
import io
import os
import shutil
import uuid
import zipfile
from pathlib import Path

import pytest

from common.config.dynamic.schemas import SandboxSettings
from module_sandbox import get_manager

_SERVER_ROOT = Path(__file__).resolve().parents[2]
_NODE_MODULES = _SERVER_ROOT / "temp_source" / "node_modules"
_PPTXGENJS = _NODE_MODULES / "pptxgenjs"
_DOCX = _NODE_MODULES / "docx"


@pytest.fixture
def manager():
    m = get_manager()
    m.override_settings(SandboxSettings(backend="local", max_concurrency=2))
    yield m
    m.override_settings(None)


def _session_id() -> str:
    return f"agent-scenario-{uuid.uuid4().hex[:8]}"


NODE_CREATE_PPTX = r"""
const pptxgen = require("pptxgenjs");
const fs = require("fs");
(async () => {
  const pptx = new pptxgen();
  pptx.layout = "LAYOUT_WIDE";
  const slide = pptx.addSlide();
  slide.addText("第一页标题", { x: 0.5, y: 0.5, w: 9, h: 1, fontSize: 32, color: "1F2A37" });
  await pptx.writeFile({ fileName: "deck.pptx" });
  console.log(JSON.stringify({ ok: true, size: fs.statSync("deck.pptx").size }));
})().catch((e) => { console.error(e); process.exit(1); });
"""

BASH_EDIT_SLIDE = r"""
mkdir -p unpacked
cd unpacked
unzip -o ../deck.pptx > /dev/null
python3 - <<'EOF'
import pathlib
p = pathlib.Path("ppt/slides/slide1.xml")
p.write_text(p.read_text().replace("第一页标题", "第二页标题(已修改)"))
EOF
zip -q -r ../deck.pptx .
cd ..
unzip -p deck.pptx ppt/slides/slide1.xml | grep -c "第二页标题(已修改)"
"""

NODE_CREATE_DOCX = r"""
const fs = require("fs");
const { Document, Packer, Paragraph, TextRun } = require("docx");
(async () => {
  const doc = new Document({
    sections: [{ children: [new Paragraph({ children: [new TextRun("季度报告标题")] })] }],
  });
  const buf = await Packer.toBuffer(doc);
  fs.writeFileSync("report.docx", buf);
  console.log(JSON.stringify({ ok: true, size: buf.length }));
})().catch((e) => { console.error(e); process.exit(1); });
"""

BASH_EDIT_DOCX = r"""
mkdir -p unpacked_docx
cd unpacked_docx
unzip -o ../report.docx > /dev/null
python3 - <<'EOF'
import pathlib
p = pathlib.Path("word/document.xml")
p.write_text(p.read_text().replace("季度报告标题", "季度报告标题(已修改)"))
EOF
zip -q -r ../report.docx .
cd ..
unzip -p report.docx word/document.xml | grep -c "季度报告标题(已修改)"
"""

PY_CREATE_XLSX = r"""
import json
from openpyxl import Workbook
wb = Workbook()
ws = wb.active
ws.title = "明细"
ws["A1"] = "产品"
ws["B1"] = "数量"
ws["A2"] = "苹果"
ws["B2"] = 10
ws["B3"] = "=SUM(B2:B2)"
wb.save("report.xlsx")
print(json.dumps({"ok": True, "sheet": ws.title}))
"""

PY_EDIT_XLSX = r"""
import json
from openpyxl import load_workbook
wb = load_workbook("report.xlsx")
ws = wb["明细"]
ws["B2"] = 20
ws["A4"] = "备注"
ws["B4"] = "第二轮新增"
wb.save("report.xlsx")
print(json.dumps({"ok": True, "b2": ws["B2"].value}))
"""

PY_BINARIZE = r"""
import json, os
import cv2
os.makedirs("out", exist_ok=True)
img = cv2.imread("attachments/sample.png", cv2.IMREAD_GRAYSCALE)
assert img is not None, "附件未投放到工作区"
_, binary = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
assert cv2.imwrite("out/binary.png", binary), "二值化结果写出失败"
print(json.dumps({"ok": True, "shape": list(img.shape), "white": int(binary.sum() // 255)}))
"""

PY_MORPH = r"""
import json
import cv2
import numpy as np
prev = cv2.imread("out/binary.png", cv2.IMREAD_GRAYSCALE)
assert prev is not None, "上一轮产物在本轮不可见"
closed = cv2.morphologyEx(prev, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8), iterations=2)
edges = cv2.Canny(closed, 50, 150)
assert cv2.imwrite("out/edges.png", edges)
print(json.dumps({"ok": True, "prev_white": int(prev.sum() // 255), "edges": int(edges.sum() // 255)}))
"""


def _sample_png() -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("L", (240, 120), 220)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 30, 200, 90], fill=60)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestPptxWorkspace:
    async def test_pptx_create_then_modify_across_turns(self, manager):
        """同一会话: node 生成 PPTX → 下一轮解包改 XML → 打包回同名文件"""
        if not shutil.which("node"):
            pytest.skip("宿主未安装 node, 跳过 pptxgenjs 场景")
        if not _PPTXGENJS.is_dir():
            pytest.skip("未预置 pptxgenjs(temp_source/node_modules), 跳过")
        sid = _session_id()
        try:
            created = await manager.run_script(
                code=NODE_CREATE_PPTX, language="node", stdin="{}", session_id=sid, timeout_s=60
            )
            assert created["exit_code"] == 0
            assert "deck.pptx" in created["changes"]["added"]
            assert '"ok":true' in created["stdout"].replace(" ", "")

            edited = await manager.run_script(
                code=BASH_EDIT_SLIDE, language="bash", stdin="{}", session_id=sid, timeout_s=60
            )
            assert edited["exit_code"] == 0, edited["stderr"]
            assert "deck.pptx" in edited["changes"]["modified"]

            session = await manager.get_session(sid)
            data = await session.read_file("deck.pptx")
            with zipfile.ZipFile(io.BytesIO(data)) as deck:
                slide_xml = deck.read("ppt/slides/slide1.xml").decode("utf-8")
            assert "第二页标题(已修改)" in slide_xml
        finally:
            await manager.close_session(sid)


class TestDocxWorkspace:
    async def test_docx_create_then_modify_across_turns(self, manager):
        """同一会话: node(docx) 生成 DOCX → 下一轮解包改 XML → 打包回同名文件"""
        if not shutil.which("node"):
            pytest.skip("宿主未安装 node, 跳过 docx 场景")
        if not _DOCX.is_dir():
            pytest.skip("未预置 docx(temp_source/node_modules), 跳过")
        sid = _session_id()
        try:
            created = await manager.run_script(
                code=NODE_CREATE_DOCX, language="node", stdin="{}", session_id=sid, timeout_s=60
            )
            assert created["exit_code"] == 0, created["stderr"]
            assert "report.docx" in created["changes"]["added"]
            assert '"ok":true' in created["stdout"].replace(" ", "")

            edited = await manager.run_script(
                code=BASH_EDIT_DOCX, language="bash", stdin="{}", session_id=sid, timeout_s=60
            )
            assert edited["exit_code"] == 0, edited["stderr"]
            assert "report.docx" in edited["changes"]["modified"]

            session = await manager.get_session(sid)
            data = await session.read_file("report.docx")
            with zipfile.ZipFile(io.BytesIO(data)) as doc:
                document_xml = doc.read("word/document.xml").decode("utf-8")
            assert "季度报告标题(已修改)" in document_xml
        finally:
            await manager.close_session(sid)


class TestXlsxWorkspace:
    async def test_xlsx_create_then_modify_across_turns(self, manager):
        """同一会话: openpyxl 生成 XLSX → 下一轮改单元格并回读验证"""
        if importlib.util.find_spec("openpyxl") is None:
            pytest.skip("宿主未安装 openpyxl, 跳过 xlsx 场景")
        sid = _session_id()
        try:
            created = await manager.run_script(
                code=PY_CREATE_XLSX, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            assert created["exit_code"] == 0, created["stderr"]
            assert "report.xlsx" in created["changes"]["added"]
            assert '"ok":true' in created["stdout"].replace(" ", "")

            edited = await manager.run_script(
                code=PY_EDIT_XLSX, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            assert edited["exit_code"] == 0, edited["stderr"]
            assert "report.xlsx" in edited["changes"]["modified"]

            from openpyxl import load_workbook

            session = await manager.get_session(sid)
            workbook = load_workbook(io.BytesIO(await session.read_file("report.xlsx")))
            sheet = workbook["明细"]
            assert sheet["B2"].value == 20
            assert sheet["B4"].value == "第二轮新增"
        finally:
            await manager.close_session(sid)


class TestImageWorkspace:
    async def test_binarize_then_further_process(self, manager):
        """附件投放 attachments/ → 二值化 → 下一轮读取上一轮产物继续处理"""
        import importlib.util

        if importlib.util.find_spec("cv2") is None:
            pytest.skip("宿主未安装 opencv, 跳过图像场景")
        sid = _session_id()
        try:
            session = await manager.open_session(sid)
            await session.put_files({"attachments/sample.png": _sample_png()})

            first = await manager.run_script(
                code=PY_BINARIZE, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            assert first["exit_code"] == 0, first["stderr"]
            assert "out/binary.png" in first["changes"]["added"]

            second = await manager.run_script(
                code=PY_MORPH, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            assert second["exit_code"] == 0, second["stderr"]
            assert "out/edges.png" in second["changes"]["added"]

            paths = {info.path for info in await session.list_files()}
            assert {"attachments/sample.png", "out/binary.png", "out/edges.png"} <= paths
        finally:
            await manager.close_session(sid)


class TestPptxSkillPackage:
    def test_pptx_package_registered(self):
        """社区包 temp_source/skills/pptx 已加载: 指令 Skill 可对话调用, 脚本 Skill 已注册"""
        from module_agent.skills.registry import get_skill, list_manifests

        manifest = get_skill("pack.pptx.main")
        if manifest is None:
            pytest.skip("未导入 pptx 技能包(temp_source/skills/pptx 不存在或未发现)")
        assert manifest.skill_type == "prompt"
        assert manifest.agent_callable is True
        scripts = [
            m.uid
            for m in list_manifests()
            if m.uid.startswith("pack.pptx.") and m.uid != "pack.pptx.main"
        ]
        assert scripts, "pptx 包的 scripts/ 未注册为沙箱脚本 Skill"


class TestOfficeSkillPackage:
    def test_docx_xlsx_packages_registered(self):
        """docx/xlsx 社区包已加载: 指令 Skill 可对话自动调用(agent_callable)"""
        from module_agent.skills.registry import get_skill

        for pkg, keyword in (("docx", "Word"), ("xlsx", "spreadsheet")):
            manifest = get_skill(f"pack.{pkg}.main")
            if manifest is None:
                pytest.skip(f"未导入 {pkg} 技能包(temp_source/skills/{pkg} 不存在或未发现)")
            assert manifest.skill_type == "prompt"
            assert manifest.agent_callable is True
            assert keyword.lower() in manifest.description.lower()


class TestDeliverableCollection:
    async def test_recent_changes_accumulate_across_execs(self, manager):
        """产物清单跨多次执行累积: 第二轮可见第一轮产物, 内部管理文件不入清单"""
        sid = _session_id()
        try:
            await manager.run_script(
                code='open("first.txt", "w").write("1")',
                language="python",
                stdin="{}",
                session_id=sid,
            )
            await manager.run_script(
                code=(
                    'open("first.txt", "w").write("2")\n'
                    'open("second.txt", "w").write("2")\n'
                    'open("_codebiu_manual.txt", "w").write("internal")'
                ),
                language="python",
                stdin="{}",
                session_id=sid,
            )
            session = await manager.get_session(sid)
            recent = session.take_recent_changes()
            assert {item["path"] for item in recent} == {"first.txt", "second.txt"}
            assert session.take_recent_changes() == []  # 取出即清空
        finally:
            await manager.close_session(sid)

    async def test_collect_filters_and_builds_download_urls(self, manager):
        """问答产物收集: 跳过附件/技能资源与非交付物脚本, 生成带会话的下载 URL"""
        conversation_id = f"conv-{uuid.uuid4().hex[:8]}"
        sid = f"agent-{conversation_id}"
        try:
            await manager.run_script(
                code=(
                    "import os\n"
                    "os.makedirs('skills/xlsx/scripts', exist_ok=True)\n"
                    "os.makedirs('attachments', exist_ok=True)\n"
                    "open('skills/xlsx/scripts/helper.py', 'w').write('print(1)')\n"
                    "open('attachments/out.png', 'w').write('x')\n"
                    "open('helper.py', 'w').write('print(1)')\n"
                    "open('报告.md', 'w').write('# 报告')\n"
                    "open('data.csv', 'w').write('a,b\\n1,2\\n')\n"
                    "open('图.png', 'w').write('png')\n"
                    "open('index.html', 'w').write('<html></html>')\n"
                    "open('_codebiu_manual.txt', 'w').write('internal')"
                ),
                language="python",
                stdin="{}",
                session_id=sid,
            )
            from module_rag.service.rag_chat import RagChatService

            service = RagChatService.__new__(RagChatService)  # 仅用纯函数式收集逻辑
            files = await service._collect_sandbox_files(conversation_id)
            assert {item["name"] for item in files} == {"报告.md", "data.csv", "图.png", "index.html"}
            for item in files:
                assert item["url"].startswith(
                    f"/rag/rag-chat/{conversation_id}/sandbox-files/"
                )
                assert item["size"] > 0
                assert item["category"] == "generated"
            report = next(item for item in files if item["name"] == "报告.md")
            assert "%E6%8A%A5%E5%91%8A.md" in report["url"]
            assert report["previewable"] is True
            # 已回传的产物不再重复回传
            assert await service._collect_sandbox_files(conversation_id) == []
        finally:
            await manager.close_session(sid)


class TestConversationFileList:
    def test_projection_groups_uploads_and_generated(self):
        """对话文件列表: 上传附件与生成产物分类, 运行时资源隐藏, 可预览标记"""
        from types import SimpleNamespace

        from module_rag.utils.conversation_files import build_conversation_file_items

        infos = [
            SimpleNamespace(path="out/deck.pptx", size=2048),
            SimpleNamespace(path="attachments/需求.pdf", size=1024),
            SimpleNamespace(path="skills/docx/scripts/a.py", size=10),
            SimpleNamespace(path="plot.png", size=512),
        ]
        items = build_conversation_file_items("conv-1", infos)
        assert [item["path"] for item in items] == [
            "attachments/需求.pdf", "out/deck.pptx", "plot.png",
        ]
        assert [item["category"] for item in items] == ["upload", "generated", "generated"]
        assert all(item["previewable"] for item in items)
        assert items[0]["url"].startswith("/rag/rag-chat/conv-1/sandbox-files/")


class TestCodeExecLanguage:
    async def test_code_exec_passes_language(self, manager):
        """sys.code_exec 的 language 参数透传到沙箱(bash 分支)"""
        from module_agent.service.skill_runtime import SkillContext
        from module_agent.skills.builtin.code_exec import run

        async def _noop(percent: int, message: str = "") -> None:
            return None

        ctx = SkillContext(user_id="pytest", entry="agent", sandbox_session_id=_session_id())
        result = await run(
            {"language": "bash", "code": "printf 'bash-ok'"},
            ctx,
            None,
            _noop,
        )
        assert result["stdout"].strip() == "bash-ok"
        assert result["language"] == "bash"
        await manager.close_session(ctx.sandbox_session_id)


class TestPackageScriptSeeding:
    async def test_prompt_skill_seeds_package_scripts(self, manager):
        """pack.*.main 被调用时: 包 scripts/ 树投放进会话工作区 skills/<包名>/"""
        from types import SimpleNamespace

        import module_agent.service.skill_hub as hub
        from module_agent.service.prompt_skill import _seed_package_scripts

        hub.PACKAGE_ASSETS["pack.demo"] = {
            "scripts/foo.py": "print(1)",
            "scripts/templates/a.txt": "x",
        }
        ctx = SimpleNamespace(sandbox_session_id=_session_id())
        try:
            paths = await _seed_package_scripts(SimpleNamespace(namespace="pack.demo"), ctx)
            assert paths == ["skills/demo/scripts/foo.py"]
            session = await manager.get_session(ctx.sandbox_session_id)
            files = {info.path for info in await session.list_files()}
            assert {"skills/demo/scripts/foo.py", "skills/demo/scripts/templates/a.txt"} <= files
        finally:
            hub.PACKAGE_ASSETS.pop("pack.demo", None)
            await manager.close_session(ctx.sandbox_session_id)


# ############################## E2B 云沙箱实跑(显式开启, 真实创建沙箱计费) ##############################
NODE_REQUIRE_CHECK = r"""
console.log(JSON.stringify({ ok: true, pptxgenjs: require.resolve("pptxgenjs").includes("pptxgenjs"), docx: require.resolve("docx").includes("docx") }));
"""


@pytest.fixture
async def e2b_manager():
    """E2B 云端实跑: CODEBIU_E2B_LIVE_TEST=1 开启; key 取 E2B_API_KEY, 否则走通用配置(DB, 与应用真实路径一致)

    关闭 fallback_to_local: 模板/密钥/网络问题时直接失败, 不被本地回退掩盖。
    """
    if os.environ.get("CODEBIU_E2B_LIVE_TEST") != "1":
        pytest.skip("未设置 CODEBIU_E2B_LIVE_TEST=1, 跳过 E2B 云端实跑用例(真实创建沙箱, 计费)")
    m = get_manager()
    env_key = os.environ.get("E2B_API_KEY", "").strip()
    if env_key:
        m.override_settings(
            SandboxSettings(backend="e2b", fallback_to_local=False, e2b={"api_key": env_key, "timeout_s": 240})
        )
    else:
        current = await m.settings()
        m.override_settings(current.model_copy(update={"backend": "e2b", "fallback_to_local": False}))
    status = await m.status()
    if not status["backends"]["e2b"]["available"]:
        m.override_settings(None)
        pytest.skip(f"E2B 不可用: {status['backends']['e2b']['detail']}")
    yield m
    m.override_settings(None)


class TestE2BWorkspaceLive:
    """同一套本地沙箱场景在 E2B 上跑通: 官方模板自带 openpyxl/cv2/zip, 技能包 node 依赖由后端自动安装"""

    async def test_office_multi_turn_on_e2b(self, e2b_manager):
        """PPTX/DOCX/XLSX 多轮创建→修改, 产物按字节回读完整, 变更清单与本地口径一致"""
        sid = _session_id()
        try:
            session = await e2b_manager.open_session(sid)
            assert session.backend.key == "e2b" and session.fallback_from is None
            check = await e2b_manager.run_script(
                code=NODE_REQUIRE_CHECK, language="node", stdin="{}", session_id=sid, timeout_s=60
            )
            assert '"ok":true' in check["stdout"].replace(" ", ""), check["stderr"]

            created = await e2b_manager.run_script(
                code=NODE_CREATE_PPTX, language="node", stdin="{}", session_id=sid, timeout_s=60
            )
            assert created["exit_code"] == 0, created["stderr"]
            assert "deck.pptx" in created["changes"]["added"]
            edited = await e2b_manager.run_script(
                code=BASH_EDIT_SLIDE, language="bash", stdin="{}", session_id=sid, timeout_s=60
            )
            assert edited["exit_code"] == 0, edited["stderr"]
            assert "deck.pptx" in edited["changes"]["modified"]
            with zipfile.ZipFile(io.BytesIO(await session.read_file("deck.pptx"))) as deck:
                assert "第二页标题(已修改)" in deck.read("ppt/slides/slide1.xml").decode("utf-8")

            created = await e2b_manager.run_script(
                code=NODE_CREATE_DOCX, language="node", stdin="{}", session_id=sid, timeout_s=60
            )
            assert created["exit_code"] == 0, created["stderr"]
            edited = await e2b_manager.run_script(
                code=BASH_EDIT_DOCX, language="bash", stdin="{}", session_id=sid, timeout_s=60
            )
            assert edited["exit_code"] == 0, edited["stderr"]
            assert "report.docx" in edited["changes"]["modified"]
            with zipfile.ZipFile(io.BytesIO(await session.read_file("report.docx"))) as doc:
                assert "季度报告标题(已修改)" in doc.read("word/document.xml").decode("utf-8")

            await e2b_manager.run_script(
                code=PY_CREATE_XLSX, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            await e2b_manager.run_script(
                code=PY_EDIT_XLSX, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(await session.read_file("report.xlsx")))
            assert workbook["明细"]["B2"].value == 20
            assert workbook["明细"]["B4"].value == "第二轮新增"

            recent = {item["path"] for item in session.take_recent_changes()}
            assert {"deck.pptx", "report.docx", "report.xlsx"} <= recent
            assert not any(path.startswith("_codebiu_") for path in recent)
        finally:
            await e2b_manager.close_session(sid)

    async def test_attachment_processing_and_deliverables_on_e2b(self, e2b_manager):
        """附件投放 attachments/ → cv2 处理 → 二进制产物回读完整 → 产物清单生成下载 URL"""
        conversation_id = f"conv-{uuid.uuid4().hex[:8]}"
        sid = f"agent-{conversation_id}"
        try:
            session = await e2b_manager.open_session(sid)
            await session.put_files({"attachments/sample.png": _sample_png()})
            first = await e2b_manager.run_script(
                code=PY_BINARIZE, language="python", stdin="{}", session_id=sid, timeout_s=60
            )
            assert first["exit_code"] == 0, first["stderr"]
            assert "out/binary.png" in first["changes"]["added"]
            data = await session.read_file("out/binary.png")
            assert data[:4] == b"\x89PNG", "二进制产物回读损坏(SDK 需以 bytes 读取)"

            from module_rag.service.rag_chat import RagChatService

            service = RagChatService.__new__(RagChatService)
            files = await service._collect_sandbox_files(conversation_id)
            assert {item["name"] for item in files} == {"binary.png"}
            assert files[0]["size"] == len(data)
            assert files[0]["url"].startswith(f"/rag/rag-chat/{conversation_id}/sandbox-files/out/")
            assert {info.path for info in await session.list_files()} >= {"attachments/sample.png", "out/binary.png"}
        finally:
            await e2b_manager.close_session(sid)


class TestAttachmentSeeding:
    async def test_prepare_workspace_seeds_original_bytes(self, manager, monkeypatch):
        """原始附件字节按文件名投放到会话工作区 attachments/(不依赖 DB/存储)"""
        from types import SimpleNamespace

        import module_rag.dao.project_document as document_dao_module
        import module_rag.service.chat_attachment as attachment_service
        import module_file.service.filesystem as filesystem_module

        png = _sample_png()

        async def _fake_temp_kb(user_id: str):
            return SimpleNamespace(id="kb-temp")

        async def _fake_list(self, project_id: str, session=None):
            return [
                SimpleNamespace(name="sample.png", entry_id="entry-1"),
                SimpleNamespace(name="legacy.pptx", entry_id=None),
            ]

        async def _fake_read(self, entry_id: str) -> bytes:
            assert entry_id == "entry-1"
            return png

        monkeypatch.setattr(attachment_service, "get_temp_kb", _fake_temp_kb)
        monkeypatch.setattr(
            document_dao_module.ProjectDocumentDao, "list_all_by_project", _fake_list
        )
        monkeypatch.setattr(filesystem_module.FileService, "read_file_bytes", _fake_read)

        conversation_id = f"conv-{uuid.uuid4().hex[:8]}"
        try:
            workspace = await attachment_service.prepare_conversation_workspace(
                "pytest-user", conversation_id, ["sample.png", "legacy.pptx", "missing.png"]
            )
            assert [item["path"] for item in workspace["seeded"]] == ["attachments/sample.png"]
            assert "attachments/sample.png" in workspace["files"]

            session = await manager.get_session(f"agent-{conversation_id}")
            assert await session.read_file("attachments/sample.png") == png
        finally:
            await manager.close_session(f"agent-{conversation_id}")

    def test_attachment_name_is_sanitized(self):
        from module_rag.service.chat_attachment import _safe_attachment_name

        assert _safe_attachment_name("../../etc/passwd") == "passwd"
        assert "/" not in _safe_attachment_name("a/b/图 像.png")
        assert _safe_attachment_name("图 像.png") == "图 像.png"
        assert _safe_attachment_name("") == "attachment"
