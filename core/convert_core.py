#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""格式急救室 - 本地批量转换/解压核心（跨平台文件处理）。

设计目标：
- 不联网、不调用任何模型，图片/文档/压缩包全部在本机处理；
- 每次输出都写新文件/新目录，不覆盖原文件；
- 解压前检查压缩包路径，拒绝 ../ 越界和危险链接；
- 输出逐条 JSON 事件，方便菜单栏/窗口程序或其他脚本调用。
"""

from __future__ import annotations

import argparse
import tempfile
import stat
import html
import bz2
import gzip
import json
import lzma
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


USE_NATIVE_MAC = sys.platform == "darwin"
SIPS = "/usr/bin/sips"
TEXTUTIL = "/usr/bin/textutil"
MAX_BYTES = 8 * 1024**3
MAX_ENTRIES = 100000

IMAGE_OUTPUTS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "jpg": ("jpeg", (".jpg", ".jpeg")),
    "jpeg": ("jpeg", (".jpg", ".jpeg")),
    "png": ("png", (".png",)),
    "heic": ("heic", (".heic", ".heif")),
    "avif": ("avif", (".avif",)),
    "pdf": ("pdf", (".pdf",)),
    "tiff": ("tiff", (".tiff", ".tif")),
    "gif": ("gif", (".gif",)),
    "bmp": ("bmp", (".bmp",)),
}

DOC_OUTPUTS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "docx": ("docx", (".docx",)),
    "rtf": ("rtf", (".rtf",)),
    "html": ("html", (".html", ".htm")),
    "txt": ("txt", (".txt",)),
    "odt": ("odt", (".odt",)),
    "doc": ("doc", (".doc",)),
}

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".avif", ".tiff", ".tif",
    ".gif", ".bmp", ".webp", ".jp2", ".jxl", ".psd", ".ico", ".icns",
    ".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2", ".pef",
}
DOC_EXTS = {
    ".txt", ".rtf", ".rtfd", ".html", ".htm", ".doc", ".docx", ".odt",
    ".wordml", ".webarchive",
}
ZIP_EXTS = {".zip"}
TAR_EXTS = {".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tbz", ".tar.xz", ".txz"}
SINGLE_COMPRESSED_EXTS = {".gz", ".bz2", ".xz"}
ARCHIVE_EXTS = ZIP_EXTS | TAR_EXTS | SINGLE_COMPRESSED_EXTS
NEEDS_7Z_EXTS = {".7z", ".rar", ".cab", ".iso"}

TARGETS = (
    "auto", "jpg", "png", "heic", "avif", "pdf", "tiff", "gif", "bmp",
    "docx", "rtf", "html", "txt", "odt", "doc", "extract", "zip",
)

TARGET_LABELS = {
    "auto": "自动（推荐）",
    "jpg": "JPG", "png": "PNG", "heic": "HEIC", "avif": "AVIF",
    "pdf": "PDF", "tiff": "TIFF", "gif": "GIF", "bmp": "BMP",
    "docx": "DOCX", "rtf": "RTF", "html": "HTML", "txt": "TXT",
    "odt": "ODT", "doc": "DOC", "extract": "解压", "zip": "打包 ZIP",
}


class JobError(Exception):
    """可读的单个任务错误，不打印 traceback。"""


def lower_suffix(path: Path) -> str:
    name = path.name.lower()
    for ext in sorted(ARCHIVE_EXTS, key=len, reverse=True):
        if name.endswith(ext):
            return ext
    return path.suffix.lower()


def kind_of(path: Path) -> str:
    if path.is_dir():
        return "dir"
    ext = lower_suffix(path)
    if ext in ZIP_EXTS or ext in TAR_EXTS or ext in SINGLE_COMPRESSED_EXTS:
        return "archive"
    if ext in NEEDS_7Z_EXTS:
        return "archive_7z"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in DOC_EXTS:
        return "doc"
    return "other"


def archive_stem(name: str) -> str:
    lower = name.lower()
    for ext in sorted(ARCHIVE_EXTS, key=len, reverse=True):
        if lower.endswith(ext):
            return name[: len(name) - len(ext)] or "archive"
    return Path(name).stem or "archive"


def unique_path(path: Path) -> Path:
    """永不覆盖已有文件/目录：存在时追加 (2)、(3)…"""
    if not os.path.lexists(path):
        return path
    if path.suffix:
        stem, suffix = path.stem, path.suffix
    else:
        stem, suffix = path.name, ""
    for i in range(2, 1000):
        cand = path.with_name("%s (%d)%s" % (stem, i, suffix))
        if not os.path.lexists(cand):
            return cand
    raise JobError("同名文件太多，无法生成不冲突的输出名: %s" % path.name)


def _run(cmd: Sequence[str], timeout: int = 180) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            list(cmd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, errors="replace", timeout=timeout,
        )
    except FileNotFoundError:
        raise JobError("系统缺少工具: %s" % cmd[0])
    except subprocess.TimeoutExpired:
        raise JobError("处理超时: %s" % Path(cmd[-1]).name)
    msg = (proc.stderr or proc.stdout or "").strip()
    return proc.returncode, msg


def _safe_rel_parts(name: str) -> List[str]:
    """把归档条目名拆成安全相对路径；拒绝绝对路径、..、NUL。"""
    if "\x00" in name:
        raise JobError("压缩包含非法文件名")
    norm = name.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        raise JobError("压缩包含绝对路径条目，已拒绝解压")
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise JobError("压缩包含 ../ 越界条目，已拒绝解压")
    if any(":" in part or part.endswith((" ", ".")) or
           (os.name == "nt" and Path(part).is_reserved()) for part in parts):
        raise JobError("压缩包含不兼容的文件名")
    return parts


def publish(tmp: Path, dest: Path) -> Path:
    """用独占创建保留目标名，并发任务也不会互相覆盖。"""
    for _ in range(1000):
        out = unique_path(dest)
        try:
            handle = out.open("xb")
        except FileExistsError:
            continue
        try:
            handle.close()
            os.replace(tmp, out)
            return out
        except BaseException:
            out.unlink(missing_ok=True)
            raise
    raise JobError("输出重名过多")


def _copy_limited(source, target, remaining):
    while True:
        data = source.read(min(1024**2, remaining + 1))
        if not data:
            return remaining
        remaining -= len(data)
        if remaining < 0:
            raise JobError("解压大小超过限制")
        target.write(data)


def _unpack(archive, root, is_zip):
    remaining = MAX_BYTES
    entries = archive.infolist() if is_zip else archive
    for index, item in enumerate(entries, 1):
        if index > MAX_ENTRIES:
            raise JobError("压缩包条目过多")
        if is_zip:
            name, folder, size = item.orig_filename, item.is_dir(), item.file_size
            kind = stat.S_IFMT(item.external_attr >> 16)
            safe = kind in (0, stat.S_IFREG, stat.S_IFDIR)
        else:
            name, folder, size = item.name, item.isdir(), item.size
            safe = item.isfile() or folder
        parts = _safe_rel_parts(name)
        if not safe:
            raise JobError("不支持压缩包中的链接或特殊文件")
        if not parts and not folder:
            raise JobError("压缩包含空文件名")
        if size < 0 or size > remaining:
            raise JobError("解压大小超过限制")
        if not parts or parts[0] == "__MACOSX" or parts[-1] == ".DS_Store":
            continue
        target = root.joinpath(*parts)
        if folder:
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with (archive.open(item) if is_zip else archive.extractfile(item)) as reader:
            with target.open("xb") as writer:
                remaining = _copy_limited(reader, writer, remaining)


def extract_archive(src: Path) -> Path:
    ext = lower_suffix(src)
    if ext not in ARCHIVE_EXTS:
        raise JobError("不是支持的压缩包格式")
    name = archive_stem(src.name)
    if name in (".", ".."):
        name = "archive"
    dest = src.parent / name
    if ext in SINGLE_COMPRESSED_EXTS:
        opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}[ext]
        with tempfile.TemporaryDirectory(dir=src.parent) as td:
            tmp = Path(td) / "out"
            with opener(src, "rb") as reader, tmp.open("xb") as writer:
                _copy_limited(reader, writer, MAX_BYTES)
            return publish(tmp, dest)
    root = unique_path(dest)
    root.mkdir(mode=0o700)
    try:
        is_zip = ext in ZIP_EXTS
        with (zipfile.ZipFile(src) if is_zip else tarfile.open(src, "r|*")) as archive:
            _unpack(archive, root, is_zip)
        return root
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise


def _pillow(src, tmp, fmt):
    from PIL import Image, ImageOps
    with Image.open(src) as raw:
        image = ImageOps.exif_transpose(raw)
        if fmt in ("jpeg", "pdf"):
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        image.save(tmp, format=fmt.upper(), **({"quality": 90} if fmt == "jpeg" else {}))


def convert_image(src: Path, fmt: str, out_ext: str) -> Path:
    with tempfile.TemporaryDirectory(dir=src.parent) as td:
        tmp = Path(td) / ("out" + out_ext)
        if USE_NATIVE_MAC:
            cmd = [SIPS, "-s", "format", fmt]
            if fmt == "jpeg":
                cmd += ["-s", "formatOptions", "90"]
            rc, msg = _run(cmd + [str(src), "--out", str(tmp)])
            if rc or not tmp.exists() or not tmp.stat().st_size:
                raise JobError("图片转换失败：" + msg[:160])
        else:
            _pillow(src, tmp, fmt)
        return publish(tmp, src.with_suffix(out_ext))


def docx_rows(table):
    """Emit merged content once and retain empty grid positions."""
    seen = set()
    for row in table.rows:
        cells = [""] * getattr(row, "grid_cols_before", 0)
        for cell in row.cells:
            if cell._tc in seen:
                cells.append("")
            else:
                seen.add(cell._tc)
                cells.append(docx_text(cell))
        cells.extend([""] * getattr(row, "grid_cols_after", 0))
        yield cells


def docx_text(container):
    """Flatten paragraphs and tables in body order, including nested tables."""
    from docx.table import Table
    lines = []
    for block in container.iter_inner_content():
        if isinstance(block, Table):
            lines.extend("\t".join(row) for row in docx_rows(block))
        else:
            lines.append(block.text)
    return "\n".join(lines)


def _portable_doc(src, tmp, fmt):
    from docx import Document
    if src.suffix.lower() == ".txt":
        text = src.read_text(encoding="utf-8-sig")
    elif src.suffix.lower() == ".docx":
        text = docx_text(Document(src))
    else:
        raise JobError("此平台的文本重排支持 UTF-8 TXT 和 DOCX 输入")
    if fmt == "docx":
        doc = Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        doc.save(tmp)
    elif fmt == "html":
        tmp.write_text('<!doctype html><meta charset="utf-8"><pre>' + html.escape(text) + '</pre>', encoding="utf-8")
    elif fmt == "txt":
        tmp.write_text(text, encoding="utf-8")
    elif fmt == "rtf":
        data = text.encode("utf-16-le")
        units = (int.from_bytes(data[i:i+2], "little", signed=True) for i in range(0, len(data), 2))
        tmp.write_text(r"{\rtf1\ansi\uc1 " + "".join(r"\par " if u == 10 else r"\u%d?" % u for u in units) + "}", encoding="ascii")
    else:
        raise JobError("此平台暂不支持该输出格式")


def convert_doc(src: Path, fmt: str, out_ext: str) -> Path:
    with tempfile.TemporaryDirectory(dir=src.parent) as td:
        tmp = Path(td) / ("out" + out_ext)
        if USE_NATIVE_MAC:
            rc, msg = _run([TEXTUTIL, "-convert", fmt, "-output", str(tmp), "--", str(src)])
            if rc or not tmp.exists():
                raise JobError("文档转换失败：" + msg[:160])
        else:
            _portable_doc(src, tmp, fmt)
        return publish(tmp, src.with_suffix(out_ext))


def zip_one(src: Path) -> Path:
    with tempfile.TemporaryDirectory(dir=src.parent) as td:
        tmp = Path(td) / "out.zip"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
            def add(path):
                if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                    raise JobError("打包目录含链接，请移除链接后重试")
                if not path.is_file() and not path.is_dir():
                    raise JobError("不能打包特殊文件")
                archive.write(path, path.relative_to(src.parent).as_posix())
            add(src)
            if src.is_dir():
                for child in src.rglob("*"):
                    add(child)
        return publish(tmp, src.with_suffix(".zip"))


def process_one(src: Path, target: str) -> Dict[str, object]:
    """处理单个输入，返回事件字典；不抛异常给调用方。"""
    src = src.absolute()
    base: Dict[str, object] = {"file": str(src), "target": target}
    if not src.exists():
        return dict(base, status="error", output=None, message="文件不存在")
    kind = kind_of(src)
    try:
        if target == "auto":
            if kind == "dir":
                target = "zip"
            elif kind == "archive":
                target = "extract"
            elif kind == "image":
                target = "jpg"
            elif kind == "doc":
                target = "docx"
            elif kind == "archive_7z":
                return dict(base, status="error", output=None,
                            message="暂不支持 RAR/7z（当前版本未内置 7zz），请改用 ZIP/TAR")
            else:
                return dict(base, status="skipped", output=None,
                            message="无法识别这个文件类型；支持图片、文档、ZIP/TAR 压缩包")

        if target == "extract":
            if kind == "archive_7z":
                return dict(base, status="error", output=None,
                            message="暂不支持 RAR/7z（当前版本未内置 7zz），请改用 ZIP/TAR")
            if kind != "archive":
                return dict(base, status="skipped", output=None, message="不是压缩包")
            out = extract_archive(src)
            return dict(base, status="ok", output=str(out), message="已解压")

        if target == "zip":
            if kind == "archive":
                return dict(base, status="skipped", output=None, message="已经是压缩包")
            out = zip_one(src)
            return dict(base, status="ok", output=str(out), message="已打包为 ZIP")

        if target in IMAGE_OUTPUTS:
            if kind != "image":
                return dict(base, status="skipped", output=None,
                            message="这个目标格式只适用于图片")
            fmt, same_exts = IMAGE_OUTPUTS[target]
            if src.suffix.lower() in same_exts:
                return dict(base, status="skipped", output=None,
                            message="已经是这个格式，无需转换")
            out = convert_image(src, fmt, same_exts[0])
            return dict(base, status="ok", output=str(out), message="已转为 %s" % target.upper())

        if target in DOC_OUTPUTS:
            if kind != "doc":
                return dict(base, status="skipped", output=None,
                            message="这个目标格式只适用于文档")
            fmt, same_exts = DOC_OUTPUTS[target]
            if src.suffix.lower() in same_exts:
                return dict(base, status="skipped", output=None,
                            message="已经是这个格式，无需转换")
            out = convert_doc(src, fmt, same_exts[0])
            return dict(base, status="ok", output=str(out), message="已转为 %s" % target.upper())

        return dict(base, status="error", output=None, message="未知目标格式: %s" % target)
    except JobError as esc:
        return dict(base, status="error", output=None, message=str(esc))
    except Exception as esc:  # 单个坏文件不应拖垮整批
        return dict(base, status="error", output=None, message="处理失败：%s" % str(esc)[:160])


def emit(obj: Dict[str, object]) -> None:
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="format-firstaid",
        description="格式急救室：本地批量图片/文档转换与解压，不联网、不覆盖原文件。",
    )
    ap.add_argument("files", nargs="+", help="要处理的文件或压缩包")
    ap.add_argument("-t", "--target", default="auto", choices=TARGETS, help="目标格式/操作")
    ap.add_argument("--json", action="store_true", help="逐行输出 JSON 事件（供图形界面读取）")
    args = ap.parse_args(argv)

    ok = skipped = errors = 0
    for raw in args.files:
        src = Path(raw).expanduser()
        event = process_one(src, args.target)
        status = event.get("status")
        if status == "ok":
            ok += 1
        elif status == "skipped":
            skipped += 1
        else:
            errors += 1
        if args.json:
            emit(event)
        else:
            mark = {"ok": "✓", "skipped": "–", "error": "✗"}.get(str(status), "?")
            line = "%s %s: %s" % (mark, src.name, event.get("message", ""))
            if event.get("output"):
                line += " -> %s" % event["output"]
            print(line, flush=True)
    if args.json:
        emit({"event": "done", "ok": ok, "skipped": skipped, "error": errors})
    else:
        print("完成：成功 %d，跳过 %d，失败 %d" % (ok, skipped, errors), flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
