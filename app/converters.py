# -*- coding: utf-8 -*-
"""跨平台转换入口：PDF↔Word 优先，其余复用核心的图片/文档/压缩包逻辑。"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import convert_core as base  # noqa: E402


def _event(src, action, status, output=None, message=""):
    return {"file": str(src), "target": action, "status": status,
            "output": str(output) if output else None, "message": message}


def _which_soffice() -> Optional[str]:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    candidates = []
    if sys.platform == "darwin":
        candidates += [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        ]
    elif sys.platform == "win32":
        candidates += [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def _find_word_mac() -> Optional[str]:
    if sys.platform != "darwin":
        return None
    for p in ("/Applications/Microsoft Word.app",
              os.path.expanduser("~/Applications/Microsoft Word.app")):
        if os.path.isdir(p):
            return p
    return None


def _pdf_to_docx_pypdf(src: Path, dest: Path) -> None:
    """没有 pdf2docx 时的纯文本兜底：按页提取文字，再写成 DOCX 段落。"""
    import re
    from pypdf import PdfReader
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Pt

    reader = PdfReader(str(src))
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10.5)
    try:
        normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    except Exception:
        pass
    wrote_any = False
    for page_index, page in enumerate(reader.pages):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # 简单清理：去掉每行两端空白，把单换行合并成段落内的软换行
        lines = [ln.strip() for ln in text.split("\n")]
        blocks = []
        cur = []
        for ln in lines:
            if not ln:
                if cur:
                    blocks.append(" ".join(cur))
                    cur = []
                continue
            cur.append(ln)
        if cur:
            blocks.append(" ".join(cur))
        if blocks:
            wrote_any = True
            for b in blocks:
                doc.add_paragraph(re.sub(r"[ \t]+", " ", b).strip())
        if page_index < len(reader.pages) - 1:
            doc.add_page_break()
    if not wrote_any:
        raise ValueError("没有提取到文字，扫描件请先做 OCR 文字识别")
    doc.save(str(dest))


def pdf_to_docx(src: Path, action: str) -> Dict[str, object]:
    if src.suffix.lower() != ".pdf":
        return _event(src, action, "skipped", message="PDF → Word 只适用于 .pdf 文件")
    dest = src.with_suffix(".docx")
    tmp_dir = Path(tempfile.mkdtemp(dir=src.parent))
    tmp = tmp_dir / (src.stem + ".docx")
    try:
        mode = ""
        try:
            from pdf2docx import Converter
            cv = Converter(str(src))
            try:
                cv.convert(str(tmp))
            finally:
                try:
                    cv.close()
                except Exception:
                    pass
            mode = "pdf2docx"
        except ImportError:
            # 纯 Python 兜底（pypdf + python-docx）：不依赖大型编译包，适合基本可复制文字的 PDF
            try:
                _pdf_to_docx_pypdf(src, tmp)
            except ImportError:
                return _event(src, action, "error",
                              message="缺少 pypdf/python-docx 组件；请先执行 pip install -r requirements.txt")
            mode = "pypdf"
        except Exception as esc:
            return _event(src, action, "error", message="PDF 转 Word 失败：%s" % str(esc)[:160])
        if not tmp.exists() or tmp.stat().st_size == 0:
            return _event(src, action, "error", message="PDF 转 Word 没有生成有效文件")
        dest = base.publish(tmp, dest)
        if mode == "pdf2docx":
            msg = "已转为 Word（保留版面；扫描版 PDF 需先 OCR）"
        else:
            msg = "已转为 Word（纯文本模式：复杂排版/图片可能简化；扫描版 PDF 需先 OCR）"
        return _event(src, action, "ok", dest, msg)
    except Exception as esc:
        return _event(src, action, "error", message="PDF 转 Word 失败：%s" % str(esc)[:160])
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _docx_to_pdf_reportlab(src: Path, dest: Path) -> None:
    """没有 Word/LibreOffice 时的纯 Python 兜底：按段落/标题/表格重排成 PDF。"""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph as DocxParagraph
    from docx.oxml.ns import qn
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.platypus import SimpleDocTemplate, Paragraph as RLParagraph, Spacer
    from reportlab.platypus import Table as RLTable, TableStyle, PageBreak
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        font_name = "STSong-Light"
    except Exception:
        font_name = "Helvetica"

    body = ParagraphStyle("Body", fontName=font_name, fontSize=10.5, wordWrap="CJK", leading=16, spaceAfter=4)
    title = ParagraphStyle("Title", parent=body, fontSize=22, leading=28, alignment=TA_CENTER, spaceAfter=12)
    h1 = ParagraphStyle("H1", parent=body, fontSize=16, leading=22, spaceBefore=10, spaceAfter=6)
    h2 = ParagraphStyle("H2", parent=body, fontSize=13, leading=19, spaceBefore=8, spaceAfter=5)
    h3 = ParagraphStyle("H3", parent=body, fontSize=11.5, leading=17, spaceBefore=6, spaceAfter=4)

    doc = Document(str(src))
    story = []
    a4w, _ = A4
    usable_w = a4w - 2 * 46

    def paragraph_flow(par):
        text = "".join(run.text for run in par.runs) or par.text or ""
        if not text.strip():
            return None
        style_name = (par.style.name if par.style is not None else "") or ""
        low = style_name.lower()
        if low == "title" or low == "标题":
            sty = title
        elif "heading 1" in low or low == "标题 1":
            sty = h1
        elif "heading 2" in low or low == "标题 2":
            sty = h2
        elif "heading 3" in low or low == "标题 3":
            sty = h3
        else:
            sty = body
        safe = escape(text)
        return RLParagraph(safe.replace("\n", "<br/>"), sty)

    def table_flow(tbl: Table):
        rows = []
        max_cols = 1
        for row in tbl.rows:
            cells = []
            for cell in row.cells:
                cells.append(escape(cell.text).replace("\n", "<br/>"))
            max_cols = max(max_cols, len(cells))
            rows.append(cells)
        if not rows:
            return None
        norm = []
        for cells in rows:
            while len(cells) < max_cols:
                cells.append("")
            norm.append([RLParagraph(c, ParagraphStyle("cell", parent=body, fontSize=9, leading=13)) for c in cells])
        rl = RLTable(norm, colWidths=[usable_w / max_cols] * max_cols, repeatRows=0, splitInRow=1)
        rl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return rl

    body_el = doc.element.body
    for child in body_el.iterchildren():
        if child.tag == qn("w:p"):
            flow = paragraph_flow(DocxParagraph(child, doc))
            if flow is not None:
                story.append(flow)
        elif child.tag == qn("w:tbl"):
            flow = table_flow(Table(child, doc))
            if flow is not None:
                story.append(Spacer(1, 5))
                story.append(flow)
                story.append(Spacer(1, 6))
        elif child.tag == qn("w:sectPr"):
            continue
    if not story:
        raise ValueError("没有可重排的文字或表格，请使用 Word 或 LibreOffice 导出")
    docpdf = SimpleDocTemplate(str(dest), pagesize=A4, leftMargin=46, rightMargin=46,
                               topMargin=46, bottomMargin=46, title=src.stem)
    docpdf.build(story)


def _word_via_mac_app(src: Path, dest: Path) -> bool:
    """没有 LibreOffice 但装了 Microsoft Word：用 AppleScript 导出 PDF。"""
    if not _find_word_mac():
        return False
    script = """
on run argv
    set inputFile to POSIX file (item 1 of argv) as alias
    set outputFile to item 2 of argv
    tell application "Microsoft Word"
        set d to open inputFile
        save as d file format format PDF file name outputFile
        close d saving no
    end tell
end run
"""
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script, str(src), str(dest)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        return dest.exists() and dest.stat().st_size > 0
    except Exception:
        return False


def _check_pdf(src: Path, pdf: Path) -> None:
    """检查可读性，并识别缺字体时多个汉字被替换成同一字形的情况。"""
    import re
    from pypdf import PdfReader
    from docx import Document
    reader = PdfReader(str(pdf))
    if not reader.pages:
        raise ValueError("PDF 无页面")
    if src.suffix.lower() != ".docx":
        return
    text = "".join(p.text for p in Document(src).paragraphs)
    expected = set(re.findall(r"[一-鿿]", text))
    if expected:
        actual = set("".join(page.extract_text() or "" for page in reader.pages))
        if len(expected & actual) < len(expected) * .85:
            raise ValueError("导出后部分中文缺失，请检查字体")


def word_to_pdf(src: Path, action: str) -> Dict[str, object]:
    if src.suffix.lower() not in (".docx", ".doc"):
        return _event(src, action, "skipped", message="Word → PDF 只适用于 .doc/.docx 文件")
    with tempfile.TemporaryDirectory(dir=src.parent) as td:
        folder = Path(td).absolute()
        tmp = folder / (src.stem + ".pdf")
        def finish(engine):
            _check_pdf(src, tmp)
            out = base.publish(tmp, src.with_suffix(".pdf"))
            return _event(src, action, "ok", out, "已转为 PDF（%s）" % engine)

        soffice = _which_soffice()
        if soffice:
            try:
                cmd = [soffice, "-env:UserInstallation=" + (folder / "profile").as_uri(),
                       "--headless", "--convert-to", "pdf", "--outdir", str(folder), str(src.absolute())]
                subprocess.run(cmd, capture_output=True, check=True, timeout=180)
                return finish("LibreOffice")
            except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
                tmp.unlink(missing_ok=True)

        try:
            if sys.platform == "darwin" and _word_via_mac_app(src.absolute(), tmp):
                return finish("Microsoft Word")
            if sys.platform == "win32":
                from docx2pdf import convert
                convert(str(src.absolute()), str(tmp))
                return finish("Microsoft Word")
        except Exception:
            tmp.unlink(missing_ok=True)

        if src.suffix.lower() != ".docx":
            return _event(src, action, "error", message="未能导出 .doc，请检查 LibreOffice 或 Word")
        try:
            _docx_to_pdf_reportlab(src, tmp)
            return finish("兼容重排，图片和版式可能简化，请核对")
        except Exception as exc:
            return _event(src, action, "error", message="Word 转 PDF 失败：" + str(exc)[:160])


def process_any(src, action):
    try:
        return _process(src, action)
    except Exception as exc:
        return _event(src, action, "error", message="处理失败：" + str(exc)[:160])


def _process(src, action: str) -> Dict[str, object]:
    """转轮菜单的统一入口。action 为菜单里的动作 key。"""
    p = Path(src).expanduser()
    if not p.exists():
        return _event(p, action, "error", message="文件不存在")
    if action == "pdf2docx":
        return pdf_to_docx(p, action)
    if action == "docx2pdf":
        return word_to_pdf(p, action)
    if action == "img2pdf":
        return base.process_one(p, "pdf")
    if action in ("jpg", "png", "heic", "avif", "tiff", "gif", "bmp"):
        return base.process_one(p, action)
    if action in ("docx", "rtf", "html", "txt", "odt", "doc"):
        return base.process_one(p, action)
    if action in ("extract", "zip"):
        return base.process_one(p, action)
    return _event(p, action, "error", message="未知操作: %s" % action)
