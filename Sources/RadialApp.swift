import AppKit
import Carbon
import Foundation
import UniformTypeIdentifiers

struct WheelItem {
    let action: String
    let title: String
    let sub: String
}

let mainItems: [WheelItem] = [
    WheelItem(action: "pdf2docx", title: "PDF", sub: "→ Word"),
    WheelItem(action: "docx2pdf", title: "Word", sub: "→ PDF"),
    WheelItem(action: "img2pdf", title: "图片", sub: "→ PDF"),
    WheelItem(action: "extract", title: "解压", sub: "ZIP / TAR"),
    WheelItem(action: "zip", title: "打包", sub: "为 ZIP"),
    WheelItem(action: "more", title: "更多…", sub: "右键展开"),
]

let moreItems: [WheelItem] = [
    WheelItem(action: "jpg", title: "图片", sub: "→ JPG"),
    WheelItem(action: "png", title: "图片", sub: "→ PNG"),
    WheelItem(action: "docx", title: "文档", sub: "→ DOCX"),
    WheelItem(action: "rtf", title: "文档", sub: "→ RTF"),
    WheelItem(action: "html", title: "文档", sub: "→ HTML"),
    WheelItem(action: "txt", title: "文档", sub: "→ TXT"),
    WheelItem(action: "extract", title: "解压", sub: "压缩包"),
    WheelItem(action: "back", title: "返回", sub: "常用功能"),
]

func font(_ size: CGFloat, _ bold: Bool = false) -> NSFont {
    let name = bold ? "PingFangSC-Semibold" : "PingFangSC-Regular"
    return NSFont(name: name, size: size) ?? NSFont.systemFont(ofSize: size, weight: bold ? .semibold : .regular)
}

final class KeyableWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

final class RadialView: NSView {
    let files: [String]
    let onChoose: (String) -> Void
    let center: NSPoint
    var onCancel: (() -> Void)?
    var mode: String = "main"
    var hoverIndex: Int?
    var moreWork: DispatchWorkItem?
    let outerR: CGFloat = 272
    let innerR: CGFloat = 82

    override var acceptsFirstResponder: Bool { true }

    init(frame: NSRect, files: [String], center: NSPoint, onChoose: @escaping (String) -> Void) {
        self.files = files
        self.onChoose = onChoose
        self.center = center
        super.init(frame: frame)
        wantsLayer = true
    }
    required init?(coder: NSCoder) { fatalError() }

    var items: [WheelItem] { mode == "main" ? mainItems : moreItems }
    var extentDeg: CGFloat { 360.0 / CGFloat(max(1, items.count)) }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        for t in trackingAreas { removeTrackingArea(t) }
        addTrackingArea(NSTrackingArea(
            rect: bounds,
            options: [.mouseMoved, .activeAlways, .inVisibleRect],
            owner: self, userInfo: nil
        ))
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let ctx = NSGraphicsContext.current else { return }
        ctx.saveGraphicsState()
        NSColor.clear.setFill()
        bounds.fill()
        let list = items
        let ext = extentDeg
        let cx = center.x, cy = center.y
        let border = NSColor(calibratedRed: 0.06, green: 0.09, blue: 0.16, alpha: 0.95)

        for (i, item) in list.enumerated() {
            let start = 90.0 - CGFloat(i + 1) * ext
            let end = start + ext
            let path = NSBezierPath()
            path.move(to: NSPoint(x: cx, y: cy))
            path.appendArc(withCenter: NSPoint(x: cx, y: cy), radius: outerR,
                           startAngle: start, endAngle: end, clockwise: false)
            path.close()
            let fill = (hoverIndex == i)
                ? NSColor(calibratedRed: 0.06, green: 0.36, blue: 0.88, alpha: 0.98)
                : NSColor(calibratedRed: 0.105, green: 0.125, blue: 0.158, alpha: 0.96)
            fill.setFill()
            path.fill()
            border.setStroke()
            path.lineWidth = 2
            path.stroke()

            let mid = (start + ext / 2.0) * .pi / 180.0
            let rmid = (outerR + innerR) / 2.0
            let tx = cx + rmid * cos(mid)
            let ty = cy + rmid * sin(mid)
            drawCentered(item.title, at: NSPoint(x: tx, y: ty + 7), size: 19, bold: true, color: .white)
            drawCentered(item.sub, at: NSPoint(x: tx, y: ty - 16), size: 13, bold: false,
                         color: NSColor(calibratedWhite: 0.82, alpha: 1))
        }

        let rr = innerR
        let circle = NSBezierPath(ovalIn: NSRect(x: cx - rr, y: cy - rr, width: rr * 2, height: rr * 2))
        NSColor(calibratedRed: 0.043, green: 0.071, blue: 0.125, alpha: 0.99).setFill()
        circle.fill()
        NSColor(calibratedRed: 0.2, green: 0.255, blue: 0.333, alpha: 1).setStroke()
        circle.lineWidth = 2
        circle.stroke()

        var ctitle = mode == "main" ? "格式急救室" : "更多功能"
        var csub = mode == "main" ? "左键执行 · 右键更多\nEsc 取消" : "左键执行 · 右键返回\nEsc 取消"
        if let hi = hoverIndex, hi >= 0, hi < list.count {
            let it = list[hi]
            if it.action == "more" {
                ctitle = it.title; csub = "右键展开"
            } else if it.action == "back" {
                ctitle = it.title; csub = "返回常用功能"
            } else {
                ctitle = "\(it.title) \(it.sub)"
                csub = files.isEmpty ? "点击选择文件" : "点击执行 · \(files.count) 个文件"
            }
        }
        drawCentered(ctitle, at: NSPoint(x: cx, y: cy + 14), size: 14, bold: true, color: .white)
        drawCenteredMultiline(csub, at: NSPoint(x: cx, y: cy - 16), size: 11, color: NSColor(calibratedWhite: 0.65, alpha: 1))
        ctx.restoreGraphicsState()
    }

    private func drawCentered(_ text: String, at p: NSPoint, size: CGFloat, bold: Bool, color: NSColor) {
        let style = NSMutableParagraphStyle()
        style.alignment = .center
        let attrs: [NSAttributedString.Key: Any] = [
            .font: font(size, bold), .foregroundColor: color, .paragraphStyle: style,
        ]
        let w: CGFloat = 200
        (text as NSString).draw(in: NSRect(x: p.x - w / 2, y: p.y - size * 0.8, width: w, height: size * 1.8),
                                withAttributes: attrs)
    }

    private func drawCenteredMultiline(_ text: String, at p: NSPoint, size: CGFloat, color: NSColor) {
        let style = NSMutableParagraphStyle()
        style.alignment = .center
        style.lineSpacing = 2
        let attrs: [NSAttributedString.Key: Any] = [
            .font: font(size, false), .foregroundColor: color, .paragraphStyle: style,
        ]
        let w: CGFloat = 150
        let lines = text.components(separatedBy: "\n").count
        let h = CGFloat(lines) * (size + 3) + 2
        (text as NSString).draw(in: NSRect(x: p.x - w / 2, y: p.y - h / 2, width: w, height: h),
                                withAttributes: attrs)
    }

    private func hit(_ p: NSPoint) -> Any? {
        let dx = p.x - center.x, dy = p.y - center.y
        let r = hypot(dx, dy)
        if r < innerR { return "center" }
        if r > outerR { return nil }
        var angle = atan2(dy, dx) * 180.0 / .pi
        if angle < 0 { angle += 360 }
        let clockwise = (90.0 - angle).truncatingRemainder(dividingBy: 360.0) + (90.0 - angle < 0 ? 360.0 : 0)
        let n = items.count
        let idx = Int(clockwise / (360.0 / CGFloat(n))) % n
        return idx
    }

    override func mouseMoved(with event: NSEvent) {
        let p = convert(event.locationInWindow, from: nil)
        let h = hit(p)
        let idx = h as? Int
        moreWork?.cancel()
        moreWork = nil
        if idx != hoverIndex {
            hoverIndex = idx
            needsDisplay = true
        }
        if let i = idx, mode == "main", items[i].action == "more" {
            let work = DispatchWorkItem { [weak self] in
                guard let self = self, self.mode == "main", self.hoverIndex == i else { return }
                self.showMore()
            }
            moreWork = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.26, execute: work)
        }
    }

    override func mouseDown(with event: NSEvent) {
        let p = convert(event.locationInWindow, from: nil)
        guard let h = hit(p) else { cancel(); return }
        if let s = h as? String, s == "center" {
            if mode == "more" { showMain() } else { cancel() }
            return
        }
        guard let idx = h as? Int else { return }
        let action = items[idx].action
        if action == "more" { showMore() }
        else if action == "back" { showMain() }
        else { finish(action) }
    }

    override func rightMouseDown(with event: NSEvent) {
        if mode == "main" { showMore() } else { showMain() }
    }

    override func keyDown(with event: NSEvent) {
        if event.keyCode == 53 { cancel() } else { super.keyDown(with: event) }
    }

    private func showMore() {
        moreWork?.cancel(); moreWork = nil
        guard mode == "main" else { return }
        mode = "more"; hoverIndex = nil; needsDisplay = true
    }

    private func showMain() {
        moreWork?.cancel(); moreWork = nil
        guard mode == "more" else { return }
        mode = "main"; hoverIndex = nil; needsDisplay = true
    }

    private func finish(_ action: String) {
        onChoose(action)
    }

    func debugChoose(_ action: String) {
        finish(action)
    }

    func debugShowMore() {
        showMore()
    }

    private func cancel() {
        moreWork?.cancel()
        onCancel?()
    }
}

func hotKeyCallback(_ next: EventHandlerCallRef?, _ event: EventRef?, _ userData: UnsafeMutableRawPointer?) -> OSStatus {
    guard let userData = userData else { return noErr }
    let app = Unmanaged<WheelAppController>.fromOpaque(userData).takeUnretainedValue()
    DispatchQueue.main.async { app.hotkeyPressed() }
    return noErr
}

final class WheelAppController: NSObject, NSApplicationDelegate {
    var hotKeyRef: EventHotKeyRef?
    var hotKeyHandler: EventHandlerRef?
    var overlay: KeyableWindow?
    var statusItem: NSStatusItem?
    var toasts: [NSPanel] = []
    var busy = false
    var lastResults: [URL] = []
    var devFiles: [String] = []

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        setupMenuBar()
        registerHotKey()
        if let files = ProcessInfo.processInfo.environment["FORMAT_FIRSTAID_FILES"], !files.isEmpty {
            devFiles = files.split(separator: "\n").map(String.init)
        }
        if ProcessInfo.processInfo.environment["FORMAT_FIRSTAID_SHOW"] == "1" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { [weak self] in
                self?.hotkeyPressed()
            }
        }
    }

    private func setupMenuBar() {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.title = "⟳ 格式"
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: "呼出转轮", action: #selector(showFromMenu), keyEquivalent: ""))
        menu.addItem(NSMenuItem(title: "手动选择文件…", action: #selector(manual), keyEquivalent: ""))
        menu.addItem(NSMenuItem(title: "在访达显示上次结果", action: #selector(reveal), keyEquivalent: ""))
        menu.addItem(NSMenuItem.separator())
        menu.addItem(NSMenuItem(title: "退出格式急救室", action: #selector(quit), keyEquivalent: "q"))
        for mi in menu.items { mi.target = self }
        item.menu = menu
        statusItem = item
    }

    private func registerHotKey() {
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard),
                                 eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), hotKeyCallback, 1, &spec,
                            Unmanaged.passUnretained(self).toOpaque(), &hotKeyHandler)
        let id = EventHotKeyID(signature: OSType(0x46464149), id: 1)
        // 两键快捷键：Control + `（数字 1 左边的反引号/波浪号键）
        let status = RegisterEventHotKey(UInt32(kVK_ANSI_Grave), UInt32(controlKey),
                                         id, GetApplicationEventTarget(), 0, &hotKeyRef)
        if status != noErr {
            showToast("全局快捷键注册失败（Ctrl+` 可能被占用）", ok: false)
        }
    }

    @objc private func showFromMenu() { hotkeyPressed() }

    @objc private func manual() {
        if !busy && overlay == nil { presentWheel(files: []) }
    }

    @objc private func reveal() {
        let urls = lastResults.filter { FileManager.default.fileExists(atPath: $0.path) }
        if urls.isEmpty { showToast("暂无可显示的结果", ok: true) }
        else { NSWorkspace.shared.activateFileViewerSelecting(urls) }
    }

    @objc private func quit() {
        if busy { showToast("正在处理文件，请完成后退出", ok: true); return }
        NSApp.terminate(nil)
    }

    func hotkeyPressed() {
        if busy { showToast("正在处理上一批文件", ok: true); return }
        if overlay != nil { dismissWheel(); return }
        var files = devFiles
        if files.isEmpty {
            let pb = NSPasteboard.general
            if let urls = pb.readObjects(forClasses: [NSURL.self],
                                         options: [.urlReadingFileURLsOnly: true]) as? [NSURL] {
                files = urls.compactMap { $0.path }.filter { FileManager.default.fileExists(atPath: $0) }
            }
        }
        // 关键：无论剪贴板有没有文件，先立刻显示转轮本身。
        // 没有文件时，等用户选中了具体功能，再按该功能过滤文件类型并选文件。
        presentWheel(files: files)
    }

    private func presentWheel(files: [String]) {
        let mouse = NSEvent.mouseLocation
        let screen = NSScreen.screens.first(where: { NSMouseInRect(mouse, $0.frame, false) }) ?? NSScreen.main ?? NSScreen.screens[0]
        let win = KeyableWindow(contentRect: screen.frame, styleMask: [.borderless],
                                backing: .buffered, defer: false)
        win.isReleasedWhenClosed = false
        win.isOpaque = false
        win.backgroundColor = .clear
        win.hasShadow = false
        win.level = .statusBar
        win.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        win.ignoresMouseEvents = false
        let rawMouse = win.convertPoint(fromScreen: mouse)
        // 贴边时把转轮中心往里收，保证整个轮盘都在屏幕内
        let margin: CGFloat = 272 + 18
        let localMouse = NSPoint(
            x: min(max(rawMouse.x, margin), max(margin, screen.frame.width - margin)),
            y: min(max(rawMouse.y, margin), max(margin, screen.frame.height - margin))
        )
        let view = RadialView(frame: NSRect(origin: .zero, size: screen.frame.size),
                              files: files, center: localMouse) { [weak self] action in
            self?.finishOverlay(action: action, files: files)
        }
        let env = ProcessInfo.processInfo.environment
        if env["FORMAT_FIRSTAID_MODE"] == "more" {
            view.debugShowMore()
        }
        if let autoAction = env["FORMAT_FIRSTAID_AUTOACTION"], !autoAction.isEmpty {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak view] in
                view?.debugChoose(autoAction)
            }
        }
        view.onCancel = { [weak self] in self?.dismissWheel() }
        win.contentView = view
        if !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion {
            win.alphaValue = 0
            NSAnimationContext.runAnimationGroup { context in
                context.duration = 0.13
                win.animator().alphaValue = 1
            }
        }
        overlay = win
        NSApp.activate(ignoringOtherApps: true)
        win.makeKeyAndOrderFront(nil)
        win.makeFirstResponder(view)
        // 首次显示时让中心提示先出现；随后只要鼠标移动就会高亮。
        view.needsDisplay = true
    }

    private func dismissWheel() {
        overlay?.close()
        overlay = nil
    }

    private func finishOverlay(action: String, files: [String]) {
        dismissWheel()
        if files.isEmpty {
            chooseFiles(for: action)
        } else {
            runAction(action, files: files)
        }
    }

    private func fileTypes(for action: String) -> [UTType] {
        func t(_ ext: String) -> UTType? { UTType(filenameExtension: ext) }
        switch action {
        case "pdf2docx":
            return [.pdf]
        case "docx2pdf":
            return [t("docx"), t("doc")].compactMap { $0 }
        case "img2pdf", "jpg", "png", "heic", "avif", "tiff", "gif", "bmp":
            return [.image]
        case "extract":
            return [.archive, t("zip"), t("tar"), t("gz"), t("tgz"), t("bz2"), t("xz"), t("7z"), t("rar")]
                .compactMap { $0 }
        case "docx", "rtf", "html", "txt", "odt", "doc":
            return [t("docx"), t("doc"), t("rtf"), t("rtfd"), t("html"), t("htm"), t("txt"), t("odt")]
                .compactMap { $0 }
        default:
            return []
        }
    }

    private func chooseFiles(for action: String) {
        NSApp.activate(ignoringOtherApps: true)
        let panel = NSOpenPanel()
        panel.title = "选择要处理的文件（可多选）"
        panel.allowsMultipleSelection = true
        panel.canChooseFiles = true
        panel.canChooseDirectories = (action == "zip")
        let types = fileTypes(for: action)
        if !types.isEmpty { panel.allowedContentTypes = types }
        panel.begin { [weak self] resp in
            guard resp == .OK else { return }
            let paths = panel.urls.map { $0.path }
            if !paths.isEmpty { self?.runAction(action, files: paths) }
        }
    }

    private func runAction(_ action: String, files: [String]) {
        guard !busy else { return }
        busy = true
        statusItem?.button?.title = "⟳ 处理中"
        let names: [String: String] = [
            "pdf2docx": "PDF → Word", "docx2pdf": "Word → PDF", "img2pdf": "图片 → PDF",
            "extract": "解压", "zip": "打包 ZIP", "jpg": "图片 → JPG", "png": "图片 → PNG",
            "docx": "文档 → DOCX", "rtf": "文档 → RTF", "html": "文档 → HTML", "txt": "文档 → TXT",
        ]
        let label = names[action] ?? action
        showToast("开始：\(label)\n共 \(files.count) 项，处理中…", ok: true, duration: 1.4)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let env = ProcessInfo.processInfo.environment
            let p = Process()
            var e = env
            let bundledBin = Bundle.main.url(forResource: "worker_bin", withExtension: nil)?.path
            let workerBin = env["FORMAT_FIRSTAID_WORKER_BIN"] ?? bundledBin
            if let wb = workerBin, FileManager.default.isExecutableFile(atPath: wb) {
                p.executableURL = URL(fileURLWithPath: wb)
                p.arguments = ["--json", "--action", action, "--files"] + files
            } else {
                let py = env["FORMAT_FIRSTAID_PYTHON"] ?? "/usr/bin/python3"
                let worker = env["FORMAT_FIRSTAID_WORKER"] ?? self?.workerPath() ?? "worker.py"
                p.executableURL = URL(fileURLWithPath: py)
                p.arguments = ["-B", worker, "--json", "--action", action, "--files"] + files
                if let pp = env["FORMAT_FIRSTAID_PYTHONPATH"], !pp.isEmpty {
                    e["PYTHONPATH"] = pp + ":" + (env["PYTHONPATH"] ?? "")
                }
            }
            p.environment = e
            let out = Pipe()
            p.standardOutput = out
            p.standardError = out
            var text = "", errText = ""
            do {
                try p.run()
                let d = out.fileHandleForReading.readDataToEndOfFile()
                p.waitUntilExit()
                text = String(data: d, encoding: .utf8) ?? ""
                if p.terminationStatus != 0 { errText = "转换进程异常结束" }
            } catch {
                errText = error.localizedDescription
            }
            var okCount = 0, skipCount = 0, failCount = 0
            var results: [URL] = []
            var firstError = ""
            var note = ""
            for line in text.split(separator: "\n") {
                if let data = String(line).data(using: .utf8),
                   let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let st = obj["status"] as? String {
                    if st == "ok" {
                        okCount += 1
                        if let path = obj["output"] as? String { results.append(URL(fileURLWithPath: path)) }
                        if let message = obj["message"] as? String, message.contains("简化") {
                            note = "已简化排版，请核对图片和文字"
                        }
                    }
                    else if st == "skipped" {
                        skipCount += 1
                        if note.isEmpty { note = obj["message"] as? String ?? "" }
                    }
                    else {
                        failCount += 1
                        if firstError.isEmpty { firstError = (obj["message"] as? String) ?? "" }
                    }
                }
            }
            let missing = files.count - okCount - skipCount - failCount
            if missing > 0 || (failCount == 0 && !errText.isEmpty) {
                failCount += max(1, missing)
                if firstError.isEmpty { firstError = errText.isEmpty ? "未收到完整的转换结果" : errText }
            }
            let detail = !firstError.isEmpty ? firstError : !note.isEmpty ? note :
                results.count == 1 ? results[0].lastPathComponent : "可在菜单栏查看结果"
            let msg = "完成：\(label)\n成功 \(okCount) · 跳过 \(skipCount) · 失败 \(failCount)\n" + String(detail.prefix(28))
            let success = failCount == 0 && okCount > 0
            let urls = results
            DispatchQueue.main.async {
                self?.busy = false
                self?.statusItem?.button?.title = "⟳ 格式"
                if !urls.isEmpty { self?.lastResults = urls }
                self?.showToast(msg, ok: success, duration: success ? 3.2 : 4.5)
            }
        }
    }

    private func workerPath() -> String {
        if let u = Bundle.main.url(forResource: "worker", withExtension: "py") { return u.path }
        let fm = FileManager.default
        let exe = Bundle.main.executableURL?.resolvingSymlinksInPath()
        var candidates: [String] = []
        if let e = exe {
            let dir = e.deletingLastPathComponent()
            candidates += [
                dir.appendingPathComponent("worker.py").path,
                dir.appendingPathComponent("../../../worker.py").standardizedFileURL.path,
                dir.appendingPathComponent("../../../../worker.py").standardizedFileURL.path,
            ]
        }
        candidates.append(fm.currentDirectoryPath + "/worker.py")
        return candidates.first(where: { fm.fileExists(atPath: $0) }) ?? "worker.py"
    }

    func showToast(_ message: String, ok: Bool, duration: TimeInterval = 3.0) {
        let width: CGFloat = min(430, max(260, CGFloat(message.count) * 8 + 48))
        let lines = message.components(separatedBy: "\n").count
        let height: CGFloat = CGFloat(lines) * 20 + 24
        let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: width, height: height),
                            styleMask: [.borderless, .nonactivatingPanel],
                            backing: .buffered, defer: false)
        panel.isReleasedWhenClosed = false
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.level = .floating
        panel.hasShadow = true
        let bg = ok
            ? NSColor(calibratedRed: 0.067, green: 0.094, blue: 0.153, alpha: 0.97)
            : NSColor(calibratedRed: 0.498, green: 0.114, blue: 0.114, alpha: 0.97)
        let container = NSView(frame: NSRect(x: 0, y: 0, width: width, height: height))
        container.wantsLayer = true
        container.layer?.backgroundColor = bg.cgColor
        container.layer?.cornerRadius = 10
        let label = NSTextField(wrappingLabelWithString: message)
        label.font = NSFont.systemFont(ofSize: 13, weight: .semibold)
        label.textColor = .white
        label.frame = NSRect(x: 16, y: 12, width: width - 32, height: height - 24)
        container.addSubview(label)
        panel.contentView = container
        let screen = NSScreen.main ?? NSScreen.screens[0]
        let vf = screen.visibleFrame
        panel.setFrameOrigin(NSPoint(x: vf.maxX - width - 20, y: vf.minY + 20))
        panel.orderFrontRegardless()
        toasts.append(panel)
        DispatchQueue.main.asyncAfter(deadline: .now() + duration) { [weak self, weak panel] in
            panel?.close()
            if let p = panel { self?.toasts.removeAll { $0 === p } }
        }
    }
}

let app = NSApplication.shared
let delegate = WheelAppController()
app.delegate = delegate
app.run()
