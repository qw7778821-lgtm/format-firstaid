#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""格式急救室 · 跨平台转轮版（PySide6）。

后台运行，按 Ctrl+`（数字 1 左边的反引号键）在鼠标处呼出转轮：
- 鼠标悬停高亮，左键执行；
- 悬停“更多…”约 0.26 秒或右键展开更多功能；
- 优先处理剪贴板里复制的文件，没有则弹出系统文件选择框。

调试：
    python wheel_app.py --no-hotkey --show --files a.pdf
    python wheel_app.py --action pdf2docx --files a.pdf
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QStyle

from app import converters, platform_utils
from app.hotkey import HotkeyListener
from app.qt_radial import (
    RadialOverlay, local_file_urls_from_clipboard, pick_files_qt, show_qt_toast,
)


ACTION_NAMES = {
    "pdf2docx": "PDF → Word",
    "docx2pdf": "Word → PDF",
    "img2pdf": "图片 → PDF",
    "extract": "解压",
    "zip": "打包 ZIP",
    "jpg": "图片 → JPG",
    "png": "图片 → PNG",
    "docx": "文档 → DOCX",
    "rtf": "文档 → RTF",
    "html": "文档 → HTML",
    "txt": "文档 → TXT",
    "heic": "图片 → HEIC",
    "avif": "图片 → AVIF",
    "tiff": "图片 → TIFF",
    "gif": "图片 → GIF",
    "bmp": "图片 → BMP",
    "odt": "文档 → ODT",
    "doc": "文档 → DOC",
}


class WheelController(QObject):
    hotkey = Signal()
    toast = Signal(str, bool)

    def __init__(self, args, app: QApplication):
        super().__init__()
        self.args = args
        self.app = app
        self.menu: Optional[RadialOverlay] = None
        self.busy = False
        self.pending_files: List[str] = [
            os.path.abspath(os.path.expanduser(p)) for p in (args.files or [])
        ]
        self.log_path = Path(os.environ.get(
            "FORMAT_FIRSTAID_LOG", str(Path.home() / ".format-firstaid" / "wheel.log")
        ))
        self.listener: Optional[HotkeyListener] = None
        self.hotkey.connect(self.summon, Qt.QueuedConnection)
        self.toast.connect(self._show_toast)
        self.tray = QSystemTrayIcon(app.style().standardIcon(QStyle.SP_FileDialogDetailedView), self)
        self.tray.setToolTip("格式急救室 · Ctrl + `")
        self.tray_menu = QMenu()
        self.tray_menu.addAction("呼出转轮", self.summon)
        self.tray_menu.addAction("手动选择文件…", self.manual)
        self.tray_menu.addAction("退出格式急救室", self.request_exit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()

    def manual(self):
        if not self.busy and (self.menu is None or self.menu.closed):
            self.menu = RadialOverlay([], self.on_choose)
            self.menu.open()

    def request_exit(self):
        if self.busy:
            self.toast.emit("正在处理文件，请完成后退出", True)
        else:
            self.app.quit()

    def _show_toast(self, message: str, ok: bool):
        show_qt_toast(message, ok, 4200 if not ok else 2800)

    def log(self, text: str) -> None:
        if not os.environ.get("FORMAT_FIRSTAID_LOG"):
            return
        line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    # ---- 快捷键 ----
    def start_hotkey(self) -> None:
        self.listener = HotkeyListener(
            callback=lambda: self.hotkey.emit(),
            logger=self.log,
        )
        if not self.listener.start():
            self.log("hotkey failed: %s" % self.listener.error)
            self.toast.emit("全局快捷键启动失败：%s" % (self.listener.error or "未知错误")[:80], False)
        else:
            self.log("hotkey listener started: Ctrl+`")

    # ---- 呼出转轮 ----
    def _files_to_process(self) -> List[str]:
        if self.pending_files:
            paths = platform_utils._existing(self.pending_files)
            self.pending_files = []
            if paths:
                return paths
        paths = local_file_urls_from_clipboard()
        if paths:
            self.log("clipboard files: %d" % len(paths))
            return paths
        return []

    def summon(self) -> None:
        if self.menu is not None and not self.menu.closed:
            return
        if self.busy:
            self.toast.emit("正在处理上一批文件，请稍等…", True)
            return
        try:
            files = self._files_to_process()
        except Exception as esc:
            self.log("pick_files error: %r" % esc)
            files = []
        if not files:
            self.log("no files selected")
        self.menu = RadialOverlay(files, self.on_choose)
        self.menu.open()

    # ---- 执行 ----
    def on_choose(self, action: str, files: List[str]) -> None:
        self.menu = None
        if not files:
            files = pick_files_qt(action)
            if not files:
                return
        if self.busy:
            return
        self.busy = True
        name = ACTION_NAMES.get(action, action)
        self.log("start %s files=%d %s" % (action, len(files), json.dumps(files, ensure_ascii=False)))
        show_qt_toast("开始：%s\n共 %d 项，处理中…" % (name, len(files)), True, 1500)

        def worker():
            note = ""
            ok = skipped = errors = 0
            outputs: List[str] = []
            error_msgs: List[str] = []
            for src in files:
                try:
                    ev = converters.process_any(src, action)
                except Exception as esc:
                    ev = {"file": src, "status": "error", "message": str(esc)[:160]}
                status = ev.get("status")
                if status == "ok":
                    ok += 1
                    if "简化" in ev.get("message", ""):
                        note = "已简化排版，请核对图片和文字"
                    if ev.get("output"):
                        outputs.append(str(ev["output"]))
                elif status == "skipped":
                    skipped += 1
                    note = ev.get("message", "")
                else:
                    errors += 1
                    error_msgs.append("%s：%s" % (Path(src).name, ev.get("message", "失败")))
                self.log("event %s" % json.dumps(ev, ensure_ascii=False))
            self.busy = False
            summary = "完成：%s\n成功 %d · 跳过 %d · 失败 %d" % (name, ok, skipped, errors)
            if errors and error_msgs:
                summary += "\n" + error_msgs[0][:90]
            elif note:
                summary += "\n" + note
            elif len(outputs) == 1:
                summary += "\n" + Path(outputs[0]).name
            self.toast.emit(summary, errors == 0 and ok > 0)
            if outputs:
                self.log("outputs: %s" % json.dumps(outputs, ensure_ascii=False))

        threading.Thread(target=worker, daemon=True).start()

    def shutdown(self) -> None:
        if self.listener is not None:
            self.listener.stop()

    @staticmethod
    def run_action_direct(action: str, files: List[str]) -> int:
        if not files:
            print("没有选择文件；请用 --files 指定", file=sys.stderr)
            return 2
        ok = skipped = errors = 0
        for src in files:
            ev = converters.process_any(src, action)
            if sys.stdout is not None:
                print(json.dumps(ev, ensure_ascii=False))
            st = ev.get("status")
            if st == "ok":
                ok += 1
            elif st == "skipped":
                skipped += 1
            else:
                errors += 1
        if sys.stdout is not None:
            print("完成：成功 %d，跳过 %d，失败 %d" % (ok, skipped, errors))
        return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="格式急救室 · 转轮版")
    ap.add_argument("--hotkey", default="<ctrl>+`",
                    help="保留参数；当前版本固定为 Ctrl+`（数字 1 左边的反引号键）")
    ap.add_argument("--files", nargs="*", default=[], help="调试用：直接指定文件，跳过剪贴板")
    ap.add_argument("--show", action="store_true", help="调试用：启动后直接弹出转轮")
    ap.add_argument("--no-hotkey", action="store_true", help="调试用：不注册全局快捷键")
    ap.add_argument("--quit-after", type=int, default=0, help="调试用：毫秒后退出")
    ap.add_argument("--action", default="", help="调试用：不显示界面，直接执行动作")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    # 调试/脚本直跑动作：不启动 Qt 窗口，终端输出即可
    if args.action:
        files = [os.path.abspath(os.path.expanduser(p)) for p in (args.files or [])]
        return WheelController.run_action_direct(args.action, files)

    try:
        app = QApplication(sys.argv[:1])
        app.setApplicationName("格式急救室")
        app.setQuitOnLastWindowClosed(False)
        controller = WheelController(args, app)
        if args.show:
            QTimer.singleShot(350, controller.summon)
        elif not args.no_hotkey:
            controller.start_hotkey()
            if not controller.listener.error:
                QTimer.singleShot(600, lambda: show_qt_toast(
                "格式急救室已启动\n按 Ctrl+`（数字 1 左边的键）呼出转轮", True, 3000))
        if args.quit_after:
            QTimer.singleShot(int(args.quit_after), app.quit)
        code = app.exec()
        controller.shutdown()
        return code
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
