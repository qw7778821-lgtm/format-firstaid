# -*- coding: utf-8 -*-
"""PySide6 版转轮菜单：半透明、原生抗锯齿，Windows/macOS 通用。"""

from __future__ import annotations

import math
from typing import Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QCursor, QFont, QFontDatabase, QGuiApplication, QPainter,
    QPainterPath, QPen,
)
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QWidget


MAIN_ITEMS: List[Tuple[str, str, str]] = [
    ("pdf2docx", "PDF", "→ Word"),
    ("docx2pdf", "Word", "→ PDF"),
    ("img2pdf", "图片", "→ PDF"),
    ("extract", "解压", "ZIP / TAR"),
    ("zip", "打包", "为 ZIP"),
    ("more", "更多…", "右键展开"),
]

MORE_ITEMS: List[Tuple[str, str, str]] = [
    ("jpg", "图片", "→ JPG"),
    ("png", "图片", "→ PNG"),
    ("docx", "文档", "→ DOCX"),
    ("rtf", "文档", "→ RTF"),
    ("html", "文档", "→ HTML"),
    ("txt", "文档", "→ TXT"),
    ("extract", "解压", "压缩包"),
    ("back", "返回", "常用功能"),
]

_ACTIVE_OVERLAY: Optional["RadialOverlay"] = None
_ACTIVE_TOASTS: List[QWidget] = []


def available_font_family() -> str:
    families = set(QFontDatabase.families())
    for name in ("PingFang SC", "Microsoft YaHei UI", "Microsoft YaHei",
                 "Heiti SC", "Arial Unicode MS", "Segoe UI", "Helvetica"):
        if name in families:
            return name
    return QFont().family()


def local_file_urls_from_clipboard() -> List[str]:
    """从 Qt 剪贴板读取 Finder/Explorer 复制的本地文件 URL。"""
    try:
        mime = QApplication.clipboard().mimeData()
        if mime is None or not mime.hasUrls():
            return []
        out: List[str] = []
        seen = set()
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if path and path not in seen:
                seen.add(path)
                out.append(path)
        return out
    except Exception:
        return []


def pick_files_qt(action: str = "") -> List[str]:
    filters = {
        "pdf2docx": "PDF 文件 (*.pdf)",
        "docx2pdf": "Word 文档 (*.docx *.doc)",
        "img2pdf": "图片 (*.png *.jpg *.jpeg *.heic *.heif *.webp *.tif *.tiff *.bmp *.gif)",
        "jpg": "图片 (*.*)",
        "png": "图片 (*.*)",
        "heic": "图片 (*.*)",
        "avif": "图片 (*.*)",
        "tiff": "图片 (*.*)",
        "gif": "图片 (*.*)",
        "bmp": "图片 (*.*)",
        "extract": "压缩包 (*.zip *.tar *.gz *.tgz *.bz2 *.xz *.7z *.rar)",
        "docx": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
        "rtf": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
        "html": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
        "txt": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
        "odt": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
        "doc": "文档 (*.txt *.rtf *.html *.htm *.doc *.docx *.odt)",
    }
    for key in ("docx", "rtf", "html", "txt"):
        filters[key] = "文本或 Word 文档 (*.txt *.docx)"
    filter_str = filters.get(action, "所有文件 (*.*)")
    paths, _ = QFileDialog.getOpenFileNames(
        None, "选择要处理的文件（可多选）", "",
        filter_str + ";;所有文件 (*.*)",
    )
    return [p for p in paths if p]


def show_qt_toast(message: str, ok: bool = True, duration_ms: int = 3000) -> None:
    """右下角一次性提示，不阻塞转轮和后续快捷键。"""
    try:
        bg = "#111827" if ok else "#7F1D1D"
        fg = "#FFFFFF"
        label = QLabel(message)
        label.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        label.setAttribute(Qt.WA_TranslucentBackground, True)
        label.setStyleSheet(
            "QLabel { background: %s; color: %s; padding: 12px 16px; "
            "border-radius: 10px; font-size: 13px; font-weight: 600; }" % (bg, fg)
        )
        label.setWordWrap(True)
        label.setMaximumWidth(460)
        label.adjustSize()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            label.move(geo.right() - label.width() - 22, geo.bottom() - label.height() - 22)
        label.show()
        label.raise_()
        _ACTIVE_TOASTS.append(label)
        QTimer.singleShot(duration_ms, lambda: _dismiss_toast(label))
    except Exception:
        pass


def _dismiss_toast(label: QWidget) -> None:
    try:
        if label in _ACTIVE_TOASTS:
            _ACTIVE_TOASTS.remove(label)
        label.close()
        label.deleteLater()
    except Exception:
        pass


class RadialOverlay(QWidget):
    """全屏透明遮罩 + 鼠标处旋转菜单。

    鼠标悬停高亮所选扇区；左键执行；悬停“更多…”0.26 秒自动展开（右键任意位置也可切换）。
    """

    def __init__(self, files: Sequence[str], on_choose: Callable[[str, List[str]], None]):
        super().__init__(None)
        global _ACTIVE_OVERLAY
        self.files = [str(p) for p in files]
        self.on_choose = on_choose
        self.mode = "main"
        self.hover: Optional[int] = None
        self.closed = False
        self._more_timer = QTimer(self)
        self._more_timer.setSingleShot(True)
        self._more_timer.setInterval(260)
        self._more_timer.timeout.connect(self._show_more)
        self.font_family = available_font_family()
        self.outer_r = 272.0
        self.inner_r = 82.0

        flags = Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        if hasattr(Qt, "WA_MacAlwaysShowToolWindow"):
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self._screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self._geo = self._screen.geometry() if self._screen is not None else None
        if self._geo is not None:
            self.setGeometry(self._geo)
        gp = QCursor.pos()
        origin = self._geo.topLeft() if self._geo is not None else QPoint(0, 0)
        self.cx = float(gp.x() - origin.x())
        self.cy = float(gp.y() - origin.y())
        if self._geo is not None:
            margin = self.outer_r + 14
            self.cx = min(max(self.cx, margin), self._geo.width() - margin)
            self.cy = min(max(self.cy, margin), self._geo.height() - margin)
        _ACTIVE_OVERLAY = self

    @property
    def items(self):
        return MAIN_ITEMS if self.mode == "main" else MORE_ITEMS

    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.OtherFocusReason)
        self.update()

    # ---- 绘制 ----
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        items = self.items
        n = len(items)
        extent = 360.0 / n
        rect = QRectF(self.cx - self.outer_r, self.cy - self.outer_r,
                      self.outer_r * 2, self.outer_r * 2)
        border = QColor("#0F172A")
        for i, (_action, title, sub) in enumerate(items):
            start = 90.0 - (i + 1) * extent
            path = QPainterPath()
            path.moveTo(self.cx, self.cy)
            path.arcTo(rect, start, extent)
            path.closeSubpath()
            fill = QColor("#2563EB") if self.hover == i else QColor("#1E293B")
            p.setPen(QPen(border, 2))
            p.setBrush(fill)
            p.drawPath(path)

            mid = math.radians(start + extent / 2.0)
            rmid = (self.outer_r + self.inner_r) / 2.0
            tx = self.cx + rmid * math.cos(mid)
            ty = self.cy - rmid * math.sin(mid)
            p.setPen(QColor("#F8FAFC"))
            p.setFont(QFont(self.font_family, 15, QFont.Bold))
            p.drawText(QRectF(tx - 92, ty - 23, 184, 26), Qt.AlignCenter, title)
            p.setPen(QColor("#CBD5E1"))
            p.setFont(QFont(self.font_family, 10))
            p.drawText(QRectF(tx - 92, ty + 3, 184, 22), Qt.AlignCenter, sub)

        # 中心圆
        rr = self.inner_r - 4
        p.setPen(QPen(QColor("#334155"), 2))
        p.setBrush(QColor("#0B1220"))
        p.drawEllipse(QPointF(self.cx, self.cy), rr, rr)
        if self.hover is not None and 0 <= self.hover < n:
            action, title, sub = items[self.hover]
            if action in ("more", "back"):
                ctitle = title
                csub = "右键展开" if action == "more" else "返回常用功能"
            else:
                ctitle = "%s %s" % (title, sub)
                csub = "点击选择文件" if not self.files else "点击执行 · %d 个文件" % len(self.files)
        else:
            ctitle = "格式急救室" if self.mode == "main" else "更多功能"
            csub = ("左键执行 · 右键更多\nEsc 取消" if self.mode == "main"
                    else "左键执行 · 右键返回\nEsc 取消")
        p.setPen(QColor("#F8FAFC"))
        p.setFont(QFont(self.font_family, 11, QFont.Bold))
        p.drawText(QRectF(self.cx - rr, self.cy - 30, rr * 2, 26), Qt.AlignCenter, ctitle)
        p.setPen(QColor("#94A3B8"))
        p.setFont(QFont(self.font_family, 8))
        p.drawText(QRectF(self.cx - rr, self.cy + 2, rr * 2, 40),
                   Qt.AlignHCenter | Qt.AlignTop, csub)
        p.end()

    # ---- 交互 ----
    def _hit(self, x: float, y: float):
        dx, dy = x - self.cx, y - self.cy
        r = math.hypot(dx, dy)
        if r < self.inner_r:
            return "center"
        if r > self.outer_r:
            return None
        angle = math.degrees(math.atan2(-dy, dx)) % 360.0
        clockwise = (90.0 - angle) % 360.0
        n = len(self.items)
        return int(clockwise / (360.0 / n)) % n

    def mouseMoveEvent(self, event):
        if self.closed:
            return
        pos = event.position()
        hit = self._hit(pos.x(), pos.y())
        idx = hit if isinstance(hit, int) else None
        self._more_timer.stop()
        changed = idx != self.hover
        self.hover = idx
        if idx is not None and self.mode == "main" and self.items[idx][0] == "more":
            self._more_timer.start()
        if changed:
            self.update()

    def mousePressEvent(self, event):
        if self.closed:
            return
        if event.button() == Qt.RightButton:
            if self.mode == "main":
                self._show_more()
            else:
                self._show_main()
            return
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        hit = self._hit(pos.x(), pos.y())
        if hit is None:
            self._cancel()
            return
        if hit == "center":
            if self.mode == "more":
                self._show_main()
            else:
                self._cancel()
            return
        action = self.items[hit][0]
        if action == "more":
            self._show_more()
        elif action == "back":
            self._show_main()
        else:
            self._finish(action)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self._cancel()
        else:
            super().keyPressEvent(event)

    def _show_more(self):
        self._more_timer.stop()
        if self.closed or self.mode == "more":
            return
        self.mode = "more"
        self.hover = None
        self.update()

    def _show_main(self):
        self._more_timer.stop()
        if self.closed or self.mode == "main":
            return
        self.mode = "main"
        self.hover = None
        self.update()

    def _cancel(self):
        if self.closed:
            return
        self.closed = True
        self._more_timer.stop()
        self.close()
        self.deleteLater()
        self._clear_global()

    def _finish(self, action: str):
        if self.closed:
            return
        self.closed = True
        self._more_timer.stop()
        files = list(self.files)
        self.close()
        self.deleteLater()
        self._clear_global()
        QTimer.singleShot(10, lambda: self.on_choose(action, files))

    def _clear_global(self):
        global _ACTIVE_OVERLAY
        if _ACTIVE_OVERLAY is self:
            _ACTIVE_OVERLAY = None
