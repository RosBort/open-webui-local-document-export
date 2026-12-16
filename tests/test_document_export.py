import csv
import importlib.util
import io
import sys
import types
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch


for name in (
    "open_webui",
    "open_webui.models",
    "open_webui.models.users",
    "open_webui.routers",
    "open_webui.routers.files",
    "starlette",
    "starlette.datastructures",
):
    sys.modules[name] = types.ModuleType(name)


class UploadFile:
    def __init__(self, file, filename, headers):
        self.file = file
        self.filename = filename
        self.headers = headers


sys.modules["starlette.datastructures"].Headers = dict
sys.modules["starlette.datastructures"].UploadFile = UploadFile
sys.modules["open_webui.models.users"].Users = types.SimpleNamespace()
sys.modules["open_webui.routers.files"].upload_file_handler = None

source = Path(__file__).resolve().parents[1] / "document_export.py"
spec = importlib.util.spec_from_file_location("document_export", source)
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)


class DocumentTests(unittest.TestCase):
    def test_text_csv_and_html(self):
        content = 'Name;Value\n"Example";123'
        self.assertEqual(export._build("txt", "Example", content).decode(), content)
        csv_text = export._build("csv", "Example", content).decode()
        self.assertEqual(list(csv.reader(io.StringIO(csv_text), delimiter=";"))[1], ["Example", "123"])
        html_text = export._build("html", "Example", "<script>unsafe</script>").decode()
        self.assertIn("&lt;script&gt;unsafe&lt;/script&gt;", html_text)
        self.assertNotIn("<script>", html_text)

    def test_csv_rejects_spreadsheet_formula_and_control_prefixes(self):
        unsafe = [
            "=1+1,normal", "normal; +1", 'normal,"  @SUM(1)"',
            'normal,"-2"', 'normal,"\t=1"', 'normal,"\r\ntext"',
            "normal|\ufeff=1", "normal,\uff1d1", "normal,\u00a0=1",
        ]
        for content in unsafe:
            with self.subTest(content=content), self.assertRaises(ValueError):
                export._build("csv", "Example", content)
        for content in ["Name;Value\nExample;123", '"Alice, Bob",123', "Name,hello-world"]:
            with self.subTest(content=content):
                self.assertEqual(export._build("csv", "Example", content).decode(), content)

    def test_pdf_has_valid_header(self):
        import reportlab

        font = Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"
        original = export.TTFont
        with patch.object(export, "TTFont", side_effect=lambda name, _: original(name, str(font))):
            data = export._build("pdf", "Example", "Synthetic content")
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertGreater(len(data), 1000)

    def test_opendocument_content_and_limits(self):
        samples = {
            "odt": ("Synthetic content", "text"),
            "ods": ("Synthetic\t123\nMore\t456", "spreadsheet"),
            "odp": ("Synthetic slide\n---\nSecond slide", "presentation"),
        }
        for fmt, (content, kind) in samples.items():
            with self.subTest(format=fmt), zipfile.ZipFile(io.BytesIO(export._build(fmt, "Title", content))) as archive:
                self.assertEqual(archive.read("mimetype").decode(), f"application/vnd.oasis.opendocument.{kind}")
                xml = archive.read("content.xml")
                ET.fromstring(xml)
                self.assertIn(b"Synthetic", xml)
        with self.assertRaises(ValueError):
            export._build("ods", "Title", "\t".join(["x"] * 65))
        with self.assertRaises(ValueError):
            export._build("odp", "Title", "\n---\n".join(["slide"] * 51))


class ToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_file_is_uploaded_for_the_signed_in_user(self):
        user = types.SimpleNamespace(id="user-id")
        users = types.SimpleNamespace(get_user_by_id=AsyncMock(return_value=user))
        upload = AsyncMock(return_value={"id": "file-id"})
        emitter = AsyncMock()
        with patch.object(export, "Users", users), patch.object(export, "upload_file_handler", upload):
            result = await export.Tools().create_file(
                "csv", "example", "Title", "Name;Value\nExample;123",
                __request__=object(), __user__={"id": user.id}, __event_emitter__=emitter,
            )
        self.assertIn("example.csv", result)
        self.assertIs(upload.await_args.kwargs["user"], user)
        self.assertEqual(upload.await_args.kwargs["file"].file.getvalue(), b"Name;Value\nExample;123")
        self.assertFalse(upload.await_args.kwargs["process"])
        self.assertEqual(emitter.await_args.args[0]["data"]["files"][0]["id"], "file-id")

    async def test_rejects_bad_filename_and_missing_context(self):
        tool = export.Tools()
        self.assertTrue((await tool.create_file("txt", "../outside", "", "")).startswith("Error:"))
        self.assertTrue((await tool.create_file("txt", "example", "", "")).startswith("Error:"))

    async def test_unsafe_csv_returns_error_without_uploading(self):
        users = types.SimpleNamespace(get_user_by_id=AsyncMock(return_value=types.SimpleNamespace(id="user-id")))
        upload = AsyncMock()
        with patch.object(export, "Users", users), patch.object(export, "upload_file_handler", upload):
            result = await export.Tools().create_file(
                "csv", "unsafe", "", "=1+1",
                __request__=object(), __user__={"id": "user-id"}, __event_emitter__=AsyncMock(),
            )
        self.assertIn("potentially unsafe", result)
        upload.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
