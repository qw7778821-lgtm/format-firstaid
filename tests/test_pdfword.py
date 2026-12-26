#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PDF↔Word 转换回归测试（需要 python-docx / pypdf / reportlab，缺失则跳过）。"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import docx  # noqa: F401
    import pypdf  # noqa: F401
    import reportlab  # noqa: F401
    from app import converters
    DEPS_OK = True
except Exception:
    DEPS_OK = False


@unittest.skipUnless(DEPS_OK, "需要 python-docx、pypdf、reportlab")
class PdfWordTest(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".build"
        base.mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="ff-pdfword-", dir=str(base)))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_pdf_to_docx_text(self):
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from docx import Document
        pdf = self.tmp / "中文测试.pdf"
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        c = canvas.Canvas(str(pdf))
        c.setFont("STSong-Light", 14)
        c.drawString(60, 760, "格式急救室 PDF 转 Word 测试")
        c.drawString(60, 730, "Hello 123 注册会计师职业道德")
        c.save()
        ev = converters.pdf_to_docx(pdf, "pdf2docx")
        self.assertEqual(ev["status"], "ok", ev)
        out = Path(ev["output"])
        self.assertTrue(out.is_file())
        text = "\n".join(p.text for p in Document(str(out)).paragraphs)
        self.assertIn("格式急救室", text)
        self.assertIn("Hello", text)
        self.assertEqual(pdf.read_bytes()[:4], b"%PDF")

    def test_docx_to_pdf_text(self):
        from docx import Document
        from pypdf import PdfReader
        src = self.tmp / "测试文档.docx"
        d = Document()
        d.add_heading("第六章 注册会计师职业道德", level=1)
        d.add_paragraph("这是一段中文测试文档，包含 English words 和数字 123。")
        d.save(str(src))
        ev = converters.word_to_pdf(src, "docx2pdf")
        self.assertEqual(ev["status"], "ok", ev)
        out = Path(ev["output"])
        self.assertTrue(out.is_file() and out.stat().st_size > 0)
        self.assertEqual(out.read_bytes()[:4], b"%PDF")
        text = PdfReader(str(out)).pages[0].extract_text() or ""
        self.assertIn("注册会计师职业道德", text)
        self.assertIn("English", text)

    def test_object4word_skipped(self):
        f = self.tmp / "a.txt"
        f.write_text("x", encoding="utf-8")
        self.assertEqual(converters.pdf_to_docx(f, "pdf2docx")["status"], "skipped")
        self.assertEqual(converters.word_to_pdf(f, "docx2pdf")["status"], "skipped")
