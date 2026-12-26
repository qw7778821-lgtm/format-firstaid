# -*- coding: utf-8 -*-
"""跨平台全局快捷键：macOS 用 Carbon 小助手，Windows 用 Win32 RegisterHotKey。

默认快捷键 Ctrl+`（数字 1 左边的反引号键）。不依赖 pynput / 辅助功能权限。
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent.parent


def _find_or_build_mac_helper() -> Optional[str]:
    candidates = []
    try:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            candidates.append(Path(sys._MEIPASS) / "hotkey_helper")
    except Exception:
        pass
    candidates += [
        ROOT / "Resources" / "hotkey_helper",
        ROOT / ".build" / "bin" / "hotkey_helper",
    ]
    for c in candidates:
        if c.is_file() and os.access(str(c), os.X_OK):
            return str(c)
    src = ROOT / "Sources" / "hotkey_helper.swift"
    out = ROOT / ".build" / "bin" / "hotkey_helper"
    if src.is_file():
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["/usr/bin/swiftc", "-O", "-swift-version", "5",
                 "-framework", "Carbon", str(src), "-o", str(out)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
            )
            if out.is_file():
                return str(out)
        except Exception:
            pass
    return None


class HotkeyListener:
    def __init__(self, callback: Callable[[], None], logger: Optional[Callable[[str], None]] = None):
        self.callback = callback
        self.logger = logger or (lambda _s: None)
        self._stop = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self.error: str = ""

    def start(self) -> bool:
        if sys.platform == "darwin":
            return self._start_mac()
        if sys.platform == "win32":
            return self._start_windows()
        self.error = "unsupported platform: %s" % sys.platform
        return False

    def _start_mac(self) -> bool:
        helper = _find_or_build_mac_helper()
        if not helper:
            self.error = "找不到/无法编译 hotkey_helper（需要 Xcode Command Line Tools）"
            return False
        try:
            self._proc = subprocess.Popen(
                [helper], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1,
            )
        except Exception as esc:
            self.error = "启动快捷键助手失败：%s" % esc
            return False

        def reader():
            assert self._proc is not None
            assert self._proc.stdout is not None
            for line in self._proc.stdout:
                if self._stop.is_set():
                    break
                if line.strip() == "hotkey":
                    self.callback()
        self._thread = threading.Thread(target=reader, daemon=True)
        self._thread.start()
        return True

    # ---- Windows ----
    def _start_windows(self) -> bool:
        try:
            import ctypes
            from ctypes import wintypes
        except Exception as esc:
            self.error = "ctypes 不可用：%s" % esc
            return False

        self._error_box: list = []
        ready = threading.Event()
        mod_control, mod_norepeat = 0x0002, 0x4000
        vk_grave, wm_hotkey, wm_quit = 0xC0, 0x0312, 0x0012

        def loop():
            user32 = ctypes.windll.user32
            try:
                self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
                user32.RegisterHotKey.restype = wintypes.BOOL
                user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
                ok = user32.RegisterHotKey(None, 1, mod_control | mod_norepeat, vk_grave)
                if not ok:
                    self._error_box.append("RegisterHotKey 失败（Ctrl+` 可能被其他程序占用）")
                    ready.set()
                    return
                ready.set()
                msg = wintypes.MSG()
                while not self._stop.is_set():
                    ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if ret <= 0:
                        break
                    if msg.message == wm_hotkey and msg.wParam == 1:
                        try:
                            self.callback()
                        except Exception:
                            pass
            except Exception as esc:
                self._error_box.append(str(esc))
                ready.set()
            finally:
                try:
                    ctypes.windll.user32.UnregisterHotKey(None, 1)
                except Exception:
                    pass

        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        ready.wait(timeout=2)
        if self._error_box:
            self.error = self._error_box[0]
            return False
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        if sys.platform == "win32" and self._thread_id:
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)
            except Exception:
                pass
