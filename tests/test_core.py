#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""格式急救室核心回归测试：只用标准库 unittest + 本机自带 sips/textutil/tar/ditto。"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "core"))

import convert_core as C  # noqa: E402

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class CoreTest(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".build"
        base.mkdir(exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="ff-test-", dir=str(base)))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def _png(self, name="shot.png"):
        p = self.tmp / name
        p.write_bytes(PNG_1X1)
        return p

    def test_png_to_jpg_png_pdf_and_no_overwrite(self):
        src = self._png()
        r = C.process_one(src, "jpg")
        self.assertEqual(r["status"], "ok", r)
        out1 = Path(r["output"])
        self.assertTrue(out1.is_file() and out1.stat().st_size > 0)
        r2 = C.process_one(src, "jpg")
        self.assertEqual(r2["status"], "ok", r2)
        out2 = Path(r2["output"])
        self.assertNotEqual(out1, out2)
        self.assertTrue(out2.exists())
        self.assertTrue(src.exists())
        rp = C.process_one(src, "pdf")
        self.assertEqual(rp["status"], "ok", rp)
        self.assertTrue(Path(rp["output"]).is_file())
        self.assertEqual(C.process_one(src, "png")["status"], "skipped")

    def test_txt_to_docx_and_html(self):
        src = self.tmp / "note.txt"
        src.write_text("格式急救室 测试文档\n第二行", encoding="utf-8")
        rd = C.process_one(src, "docx")
        self.assertEqual(rd["status"], "ok", rd)
        self.assertTrue(Path(rd["output"]).is_file())
        rh = C.process_one(src, "html")
        self.assertEqual(rh["status"], "ok", rh)
        self.assertIn("格式急救室", Path(rh["output"]).read_text(encoding="utf-8", errors="replace"))

    def test_zip_extract_chinese_names(self):
        zpath = self.tmp / "课件.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("资料/第一讲.txt", "你好")
            zf.writestr("readme.md", "hi")
        r = C.process_one(zpath, "extract")
        self.assertEqual(r["status"], "ok", r)
        out = Path(r["output"])
        self.assertEqual((out / "资料" / "第一讲.txt").read_text(encoding="utf-8"), "你好")
        self.assertTrue((out / "readme.md").is_file())
        self.assertTrue(zpath.exists())

    def test_tar_gz_extract(self):
        plain = self.tmp / "a.txt"
        plain.write_text("tar test", encoding="utf-8")
        tpath = self.tmp / "bundle.tar.gz"
        with tarfile.open(tpath, "w:gz") as tf:
            tf.add(plain, arcname="nested/a.txt")
        r = C.process_one(tpath, "extract")
        self.assertEqual(r["status"], "ok", r)
        self.assertTrue((Path(r["output"]) / "nested" / "a.txt").is_file())

    def test_gzip_single_file(self):
        import gzip
        src = self.tmp / "log.txt"
        src.write_text("hello gzip", encoding="utf-8")
        gz = self.tmp / "log.txt.gz"
        with gzip.open(gz, "wb") as f:
            f.write(src.read_bytes())
        src.unlink()
        r = C.process_one(gz, "extract")
        self.assertEqual(r["status"], "ok", r)
        self.assertEqual(Path(r["output"]).read_text(encoding="utf-8"), "hello gzip")

    def test_zip_slip_rejected(self):
        evil = self.tmp / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../escaped.txt", "bad")
        r = C.process_one(evil, "extract")
        self.assertEqual(r["status"], "error")
        self.assertIn("越界", r["message"])
        self.assertFalse((self.tmp.parent / "escaped.txt").exists())
        self.assertEqual(list(self.tmp.glob("evil*")), [evil])

    def test_tar_slip_rejected(self):
        evil = self.tmp / "evil.tar"
        data = b"x"
        info = tarfile.TarInfo("../escaped.txt")
        info.size = len(data)
        import io
        with tarfile.open(evil, "w") as tf:
            tf.addfile(info, io.BytesIO(data))
        r = C.process_one(evil, "extract")
        self.assertEqual(r["status"], "error")
        self.assertIn("越界", r["message"])

    def test_zip_folder_and_auto_mixed(self):
        folder = self.tmp / "我的项目"
        folder.mkdir()
        (folder / "main.py").write_text("print('hi')\n", encoding="utf-8")
        rz = C.process_one(folder, "zip")
        self.assertEqual(rz["status"], "ok", rz)
        self.assertTrue(Path(rz["output"]).is_file())
        png = self._png("a.png")
        note = self.tmp / "n.txt"
        note.write_text("hello", encoding="utf-8")
        self.assertEqual(C.process_one(png, "auto")["status"], "ok")
        self.assertEqual(C.process_one(note, "auto")["status"], "ok")

    def test_7z_has_clear_message(self):
        f = self.tmp / "x.7z"
        f.write_bytes(b"7z")
        r = C.process_one(f, "extract")
        self.assertEqual(r["status"], "error")
        self.assertIn("7z", r["message"])

    def test_cli_json_stream(self):
        src = self._png("cli.png")
        p = subprocess.run(
            [sys.executable, str(ROOT / "core" / "convert_core.py"), "--json", "-t", "jpg", str(src)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
        self.assertEqual(events[0]["status"], "ok")
        self.assertEqual(events[-1]["event"], "done")
        self.assertTrue(Path(events[0]["output"]).is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
