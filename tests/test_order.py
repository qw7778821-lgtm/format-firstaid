"""Regression tests for local DOCX text and PDF fallback paths."""
import tempfile
import unittest
from pathlib import Path
from docx import Document
from docx.oxml import OxmlElement
from pypdf import PdfReader
from app import converters
from core import convert_core as core


class Order(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "顺序.docx"
        doc = Document()
        p = doc.add_paragraph("开始")
        link = OxmlElement("w:hyperlink")
        link.append(p.add_run("导览")._r)
        p._p.append(link)
        p.add_run("说明")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).merge(table.cell(0, 1)).text = "合计"
        table.cell(1, 0).text = "价格"
        table.cell(1, 1).text = "金额"
        doc.add_paragraph("结尾")
        doc.save(self.src)

    def test_plain_order(self):
        target = self.root / "out.txt"
        core._portable_doc(self.src, target, "txt")
        self.assertEqual(target.read_text(encoding="utf-8").splitlines(),
                         ["开始导览说明", "合计\t", "价格\t金额", "结尾"])

    def test_pdf_fallback(self):
        target = self.root / "out.pdf"
        converters._docx_to_pdf_reportlab(self.src, target)
        text = "".join(PdfReader(str(target)).pages[0].extract_text().split())
        self.assertEqual(text, "开始导览说明合计价格金额结尾")
        converters._check_pdf(self.src, target)

    def test_table_missing(self):
        doc = Document()
        doc.add_paragraph("开始导览说明结尾")
        src = self.root / "missing.docx"
        doc.save(src)
        target = self.root / "missing.pdf"
        converters._docx_to_pdf_reportlab(src, target)
        with self.assertRaises(ValueError):
            converters._check_pdf(self.src, target)

    def test_nested_and_vertical_merge(self):
        doc = Document()
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).merge(table.cell(1, 0)).text = "分组"
        box = table.cell(0, 1)
        box.text = "前言"
        box.add_table(rows=1, cols=1).cell(0, 0).text = "子项"
        box.paragraphs[-1].text = "尾注"
        table.cell(1, 1).text = "结束"
        text = core.docx_text(doc)
        self.assertEqual(text, "分组\t前言\n子项\n尾注\n\t结束")

    def test_html_escaped_inline(self):
        doc = Document()
        doc.add_paragraph("说明")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "<列>&"
        doc.add_paragraph("后记")
        doc.save(self.src)
        target = self.root / "out.html"
        core._portable_doc(self.src, target, "html")
        self.assertIn("说明\n&lt;列&gt;&amp;\n后记", target.read_text(encoding="utf-8"))
