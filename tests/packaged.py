"""Exercise the shipped binary, with only generated temporary fixtures."""
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from docx import Document
from PIL import Image
from pypdf import PdfReader, PdfWriter

exe = str(Path(sys.argv[1]).resolve())


def run(*args, expected=0):
    p = subprocess.run([exe, *map(str, args)], timeout=120)
    assert p.returncode == expected, (args, p.returncode)
    print("PASS", args[0:2], flush=True)


with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    if sys.platform == "win32":
        run("--show", "--no-hotkey", "--quit-after", 1400)
    doc = Document()
    doc.add_paragraph("星河计划 2026")
    src = root / "中文 样例.docx"
    doc.save(src)
    original = src.read_bytes()
    run("--action", "docx2pdf", "--files", src)
    pdf = src.with_suffix(".pdf")
    assert "星河计划" in PdfReader(str(pdf)).pages[0].extract_text()
    run("--action", "pdf2docx", "--files", pdf)
    assert "星河计划" in Document(root / "中文 样例 (2).docx").paragraphs[0].text
    assert src.read_bytes() == original
    png = root / "透明.png"
    Image.new("RGBA", (120, 120), (10, 120, 255, 200)).save(png)
    run("--action", "img2pdf", "--files", png)
    assert len(PdfReader(str(png.with_suffix(".pdf"))).pages) == 1
    run("--action", "zip", "--files", src)
    archive = src.with_suffix(".zip")
    with zipfile.ZipFile(archive) as z:
        assert z.read(src.name) == original
    run("--action", "extract", "--files", archive)
    assert (src.with_suffix("") / src.name).read_bytes() == original
    blank = root / "空白.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(str(blank))
    run("--action", "pdf2docx", "--files", blank, expected=1)
    assert not blank.with_suffix(".docx").exists()
    print("PASS verified output content, names, error handling")
