"""Run in a fresh Windows runner, exercising real Qt controls and Win32 registration."""
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from wheel_app import WheelController, build_parser
from app.qt_radial import RadialOverlay

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
controller = WheelController(build_parser().parse_args([]), app)
controller.start_hotkey()
try:
    assert not controller.listener.error, controller.listener.error
    controller.manual()
    wheel = controller.menu
    QTest.qWait(150)
    assert wheel.isVisible()
    assert not wheel.grab().isNull()
    QTest.mouseClick(wheel, Qt.RightButton)
    assert wheel.mode == "more"
    QTest.keyClick(wheel, Qt.Key_Escape)
    assert wheel.closed
    controller.manual()
    assert controller.menu.isVisible()
    QTest.keyClick(controller.menu, Qt.Key_Escape)
    choices = []
    wheel = RadialOverlay(["demo.docx"], lambda key, files: choices.append((key, files)))
    wheel.open()
    QTest.mouseClick(wheel, Qt.LeftButton, pos=QPoint(int(wheel.cx + 170), int(wheel.cy)))
    QTest.qWait(150)
    assert choices == [("docx2pdf", ["demo.docx"])], choices
    print("PASS Win32 hotkey registration, render, submenu, Esc, reopen, sector selection")
finally:
    controller.shutdown()
    controller.tray.hide()
