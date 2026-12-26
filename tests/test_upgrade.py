"""0.3 regression cases, using only generated fixtures."""
import gzip
import json
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from docx import Document
from pypdf import PdfReader, PdfWriter
from PIL import Image
from app import converters as cv
from core import convert_core as core


class Upgrade(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_no_text_pdf(self):
        src = self.root / "扫描件.pdf"
        doc = PdfWriter()
        doc.add_blank_page(width=600, height=800)
        doc.write(str(src))
        with patch.dict(sys.modules, {"pdf2docx": None}):
            event = cv.process_any(src, "pdf2docx")
        self.assertEqual(event["status"], "error")
        self.assertIn("OCR", event["message"])
        self.assertFalse(src.with_suffix(".docx").exists())

    def test_chinese_fallback_and_long_table(self):
        src = self.root / "中文.docx"
        doc = Document()
        doc.add_paragraph("确认中文可读")
        table = doc.add_table(rows=82, cols=1)
        table.cell(81, 0).text = "文字" * 256 + "末行"
        doc.save(src)
        with patch.object(cv, "_which_soffice", return_value=None), patch.object(cv, "_word_via_mac_app", return_value=False), patch.dict(sys.modules, {"docx2pdf": None}):
            event = cv.process_any(src, "docx2pdf")
        self.assertEqual(event["status"], "ok", event)
        text = "".join(p.extract_text() for p in PdfReader(event["output"]).pages)
        self.assertIn("确认中文可读", text)
        self.assertIn("末行", text.replace("\n", ""))

    def test_fake_missing_glyphs(self):
        src = self.root / "word.docx"
        doc = Document()
        doc.add_paragraph("书面记录")
        doc.save(src)
        pdf = self.root / "bad.pdf"
        doc = PdfWriter()
        doc.add_blank_page(width=100, height=200)
        doc.write(str(pdf))
        with self.assertRaisesRegex(ValueError, "中文"):
            cv._check_pdf(src, pdf)

    def test_gz_limit_cleanup(self):
        f = self.root / "large.gz"
        f.write_bytes(gzip.compress(b"abcd"))
        with patch.object(core, "MAX_BYTES", 3):
            self.assertEqual(core.process_one(f, "extract")["status"], "error")
        self.assertEqual(list(self.root.iterdir()), [f])

    def test_zip_link_and_backslash(self):
        f = self.root / "test.zip"
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        for item in (info, "..\\escape", "d/C:/bad", "d/stream:extra"):
            with zipfile.ZipFile(f, "w") as archive:
                archive.writestr("ok", "normal")
                archive.writestr(item, "invalid")
            self.assertEqual(core.process_one(f, "extract")["status"], "error")
            self.assertEqual(list(self.root.iterdir()), [f])

    def test_tar_link_and_special(self):
        src = self.root / "archive.tar"
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE):
            with tarfile.open(src, "w") as archive:
                info = tarfile.TarInfo("file")
                info.type = kind
                info.linkname = "local"
                archive.addfile(info)
            self.assertEqual(core.process_one(src, "extract")["status"], "error")
            self.assertEqual(list(self.root.iterdir()), [src])

    def test_concurrent_publish(self):
        src = self.root / "文件.txt"
        src.write_bytes(b"hello")
        orig = src.with_suffix(".zip")
        orig.write_bytes(b"original")
        with ThreadPoolExecutor(4) as pool:
            outputs = list(pool.map(core.zip_one, [src] * 8))
        self.assertEqual(len(set(outputs)), 8)
        self.assertEqual(orig.read_bytes(), b"original")
        for output in outputs:
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read(src.name), b"hello")

    def test_portable_image(self):
        src = self.root / "透明.png"
        Image.new("RGBA", (20, 20), (0, 0, 0, 0)).save(src)
        with patch.object(core, "USE_NATIVE_MAC", False):
            for fmt in ("jpg", "pdf"):
                ev = core.process_one(src, fmt)
                self.assertEqual(ev["status"], "ok", ev)
        with Image.open(src.with_suffix(".jpg")) as im:
            self.assertEqual(im.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(len(PdfReader(str(src.with_suffix(".pdf"))).pages), 1)

    def test_portable_documents(self):
        src = self.root / "input.txt"
        src.write_text("<格式>", encoding="utf-8")
        with patch.object(core, "USE_NATIVE_MAC", False):
            for fmt in ("docx", "html", "rtf"):
                ev = core.process_one(src, fmt)
                self.assertEqual(ev["status"], "ok", ev)
        self.assertIn("&lt;格式&gt;", src.with_suffix(".html").read_text(encoding="utf-8"))
        self.assertEqual(Document(src.with_suffix(".docx")).paragraphs[0].text, "<格式>")

    def test_batch_worker(self):
        f = self.root / "note.txt"
        f.write_bytes(b"ok")
        worker = Path(__file__).resolve().parents[1] / "worker.py"
        p = subprocess.run([sys.executable, str(worker), "--json", "--action", "zip",
                            "--files", str(self.root / "missing"), str(f)], capture_output=True)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout.splitlines()[-1]), dict(event="done", ok=1, skipped=0, error=1))
