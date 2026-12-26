# -*- coding: utf-8 -*-
"""跨平台小工具：读取剪贴板里的文件、选择文件、显示一次性提示。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List


def _existing(paths):
    out: List[str] = []
    seen = set()
    for p in paths or []:
        if not p:
            continue
        path = os.path.abspath(os.path.expanduser(str(p).strip()))
        if os.path.exists(path) and path not in seen:
            seen.add(path)
            out.append(path)
    return out


def _text_clipboard_paths(root):
    """从 Tk 剪贴板里的文本中找出现有路径（某些环境复制文件会以路径文本出现）。"""
    found: List[str] = []
    try:
        data = root.clipboard_get()
    except Exception:
        return found
    if not isinstance(data, str):
        return found
    for raw in data.replace("\r", "\n").split("\n"):
        s = raw.strip().strip("\"'")
        if not s:
            continue
        if s.startswith("file://"):
            from urllib.parse import unquote, urlparse
            s = unquote(urlparse(s).path)
        if os.path.exists(os.path.expanduser(s)):
            found.append(os.path.expanduser(s))
    return found


def _mac_clipboard_paths():
    # 1) PyObjC 读取 Finder 文件剪贴板（最可靠）
    try:
        from AppKit import NSPasteboard, NSURL, NSPasteboardURLReadingFileURLsOnlyKey
        pb = NSPasteboard.generalPasteboard()
        urls = pb.readObjectsForClasses_options_(
            [NSURL], {NSPasteboardURLReadingFileURLsOnlyKey: True}
        )
        if urls:
            return [u.path() for u in urls if u and u.isFileURL()]
    except Exception:
        pass
    # 2) 单个文件别名
    try:
        out = subprocess.check_output(
            ["/usr/bin/osascript", "-e", "POSIX path of (the clipboard as alias)"],
            stderr=subprocess.DEVNULL, timeout=2, text=True,
        ).strip()
        if out:
            return [out]
    except Exception:
        pass
    return []


def _windows_clipboard_paths():
    if sys.platform != "win32":
        return []
    try:
        import ctypes
        from ctypes import wintypes
        CF_HDROP = 15
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        if not user32.OpenClipboard(None):
            return []
        try:
            if not user32.IsClipboardFormatAvailable(CF_HDROP):
                return []
            hdrop = user32.GetClipboardData(CF_HDROP)
            if not hdrop:
                return []
            count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
            out = []
            for i in range(count):
                length = shell32.DragQueryFileW(hdrop, i, None, 0)
                buf = ctypes.create_unicode_buffer(length + 1)
                shell32.DragQueryFileW(hdrop, i, buf, length + 1)
                if buf.value:
                    out.append(buf.value)
            return out
        finally:
            user32.CloseClipboard()
    except Exception:
        return []


def clipboard_file_paths(root) -> List[str]:
    """按平台读取“在 Finder/Explorer 中复制”的文件路径；读不到返回空列表。"""
    paths: List[str] = []
    if sys.platform == "darwin":
        paths = _mac_clipboard_paths()
    elif sys.platform == "win32":
        paths = _windows_clipboard_paths()
    if not paths:
        paths = _text_clipboard_paths(root)
    return _existing(paths)


def pick_files(root=None) -> List[str]:
    """弹系统文件选择框（可多选文件/文件夹）；无 Tk 或取消时返回空列表。"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        if root is not None:
            try:
                root.attributes("-topmost", True)
                root.lift()
                root.update()
            except Exception:
                pass
        kwargs = dict(
            title="选择要处理的文件（可多选）",
            filetypes=[("所有文件", "*.*"), ("PDF/Word", "*.pdf *.docx *.doc"), ("压缩包", "*.zip *.tar *.gz *.tgz")],
        )
        if root is None:
            r = tk.Tk()
            r.withdraw()
            paths = filedialog.askopenfilenames(parent=r, **kwargs)
            r.destroy()
        else:
            paths = filedialog.askopenfilenames(parent=root, **kwargs)
        return _existing(list(paths or []))
    except Exception:
        return []


def show_toast(root, message: str, ok: bool = True, duration: int = 3200):
    """右下角非阻塞小提示，不弹模态框。"""
    try:
        import tkinter as tk
        bg = "#111827" if ok else "#7F1D1D"
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", True)
        except Exception:
            pass
        win.configure(bg=bg)
        label = tk.Label(
            win, text=message, bg=bg, fg="#FFFFFF", padx=16, pady=10,
            font=("Arial", 12, "bold"), justify="left", wraplength=420,
        )
        label.pack()
        win.update_idletasks()
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        w, h = max(260, win.winfo_reqwidth()), win.winfo_reqheight()
        win.geometry("+%d+%d" % (sw - w - 24, sh - h - 70))
        try:
            win.lift()
        except Exception:
            pass
        win.after(duration, win.destroy)
        return win
    except Exception:
        return None
