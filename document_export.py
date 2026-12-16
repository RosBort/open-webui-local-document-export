"""
title: Local Document Export
description: Create local text, PDF and OpenDocument files without a shell.
version: 0.1.0
"""

import csv
import html
import io
import re

from odf import draw, style, table, text
from odf.opendocument import OpenDocumentPresentation, OpenDocumentSpreadsheet, OpenDocumentText
from open_webui.models.users import Users
from open_webui.routers.files import upload_file_handler
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from starlette.datastructures import Headers, UploadFile

_TYPES = {
    "html": "text/html",
    "txt": "text/plain",
    "csv": "text/csv",
    "pdf": "application/pdf",
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "odp": "application/vnd.oasis.opendocument.presentation",
}


def _unsafe_csv(content: str) -> bool:
    at_start = True
    quoted = False
    for char in content:
        if at_start and quoted and char in "\t\r\n":
            return True
        if char in ",;\t|\r\n":
            at_start, quoted = True, False
        elif at_start and (char.isspace() or ord(char) < 32 or char in "\x7f\ufeff"):
            continue
        elif at_start and char == '"' and not quoted:
            quoted = True
        elif at_start:
            if char in "=+-@\uff1d\uff0b\uff0d\uff20":
                return True
            at_start = False
    return False


def _build(fmt: str, title: str, content: str) -> bytes:
    output = io.BytesIO()
    if fmt == "csv" and _unsafe_csv(content):
        raise ValueError("CSV contains a potentially unsafe spreadsheet formula or control character.")
    if fmt in ("txt", "csv"):
        return content.encode("utf-8")
    if fmt == "html":
        paragraphs = "".join(f"<p>{html.escape(line)}</p>" for line in content.splitlines())
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f"<title>{html.escape(title)}</title></head><body>"
            f"<h1>{html.escape(title)}</h1>{paragraphs}</body></html>"
        ).encode("utf-8")
    if fmt == "pdf":
        font = "LocalExportDejaVuSans"
        pdfmetrics.registerFont(TTFont(font, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
        body = ParagraphStyle("ExportBody", fontName=font, fontSize=10, leading=14, splitLongWords=True)
        heading = ParagraphStyle("ExportHeading", parent=body, fontSize=16, leading=22, spaceAfter=12)
        story = [Paragraph(html.escape(title), heading)]
        story.extend(Paragraph(html.escape(line), body) if line else Spacer(1, 8) for line in content.splitlines())
        SimpleDocTemplate(output).build(story)
        return output.getvalue()
    if fmt == "odt":
        document = OpenDocumentText()
        document.text.addElement(text.H(outlinelevel=1, text=title))
        for line in content.splitlines():
            document.text.addElement(text.P(text=line))
    elif fmt == "ods":
        rows = list(csv.reader(io.StringIO(content), delimiter="\t"))
        if len(rows) > 1000 or any(len(row) > 64 for row in rows):
            raise ValueError("Tables may contain at most 1,000 rows and 64 columns.")
        document = OpenDocumentSpreadsheet()
        sheet = table.Table(name="Sheet 1")
        for cells in rows:
            row = table.TableRow()
            for value in cells:
                cell = table.TableCell(valuetype="string")
                cell.addElement(text.P(text=value))
                row.addElement(cell)
            sheet.addElement(row)
        document.spreadsheet.addElement(sheet)
    elif fmt == "odp":
        slides = re.split(r"(?m)^\s*---\s*$", content)
        if len(slides) > 50:
            raise ValueError("Presentations may contain at most 50 slides.")
        document = OpenDocumentPresentation()
        layout = style.PageLayout(name="ExportLayout")
        layout.addElement(style.PageLayoutProperties(pagewidth="28cm", pageheight="21cm", printorientation="landscape"))
        document.automaticstyles.addElement(layout)
        master = style.MasterPage(name="ExportMaster", pagelayoutname=layout)
        document.masterstyles.addElement(master)
        for index, slide in enumerate(slides, 1):
            page = draw.Page(name=f"Slide {index}", masterpagename=master)
            frame = draw.Frame(x="1cm", y="1cm", width="26cm", height="19cm")
            box = draw.TextBox()
            for line in slide.strip().splitlines() or [title]:
                box.addElement(text.P(text=line))
            frame.addElement(box)
            page.addElement(frame)
            document.presentation.addElement(page)
    else:
        raise ValueError("Supported formats: html, txt, csv, pdf, odt, ods and odp.")
    document.save(output)
    return output.getvalue()


class Tools:
    async def create_file(
        self, format: str, filename: str, title: str, content: str,
        __request__=None, __user__: dict = None, __event_emitter__=None,
    ) -> str:
        """Create a downloadable file without a shell or executable code.

        :param format: One of html, txt, csv, pdf, odt, ods or odp.
        :param filename: Simple filename without directories.
        :param title: Document title.
        :param content: Plain text. CSV cells resembling formulas are rejected. Use tabs between ODS cells; separate ODP slides with a line containing ---.
        """
        fmt = format.lower().strip().lstrip(".")
        if fmt not in _TYPES:
            return "Error: supported formats are html, txt, csv, pdf, odt, ods and odp."
        if not filename or len(filename) > 120 or re.search(r'[\\/\x00-\x1f]', filename) or ".." in filename:
            return "Error: provide a simple filename without directories."
        if len(title) > 300 or len(content) > 80000:
            return "Error: title or content exceeds the permitted length."
        if not __request__ or not __user__ or not __event_emitter__:
            return "Error: user or chat context is missing."
        user = await Users.get_user_by_id(__user__["id"])
        if user is None:
            return "Error: the signed-in user was not found."
        name = filename if filename.lower().endswith("." + fmt) else filename + "." + fmt
        try:
            data = _build(fmt, title, content)
        except ValueError as exc:
            return f"Error: {exc}"
        upload = UploadFile(file=io.BytesIO(data), filename=name, headers=Headers({"content-type": _TYPES[fmt]}))
        result = await upload_file_handler(
            __request__, file=upload, metadata={}, process=False, process_in_background=False, user=user
        )
        file_id = result["id"] if isinstance(result, dict) else result.id
        await __event_emitter__({
            "type": "files",
            "data": {"files": [{
                "type": "file", "id": file_id, "url": file_id, "name": name,
                "size": len(data), "content_type": _TYPES[fmt],
            }]},
        })
        return f"File {name} created and attached."
