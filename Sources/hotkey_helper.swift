import Carbon
import Foundation

// 极简 macOS 全局快捷键助手：注册 Ctrl+`，按下时向 stdout 打一行 "hotkey"。
// 不依赖辅助功能权限（Carbon EventHotKey），由 Python 主程序通过管道读取。
let hotKeyID = EventHotKeyID(signature: OSType(0x46464149), id: 1)
var hotKeyRef: EventHotKeyRef?
let modifiers = UInt32(controlKey)
let status = RegisterEventHotKey(
    UInt32(kVK_ANSI_Grave), modifiers, hotKeyID, GetApplicationEventTarget(), 0, &hotKeyRef
)
if status != noErr {
    FileHandle.standardError.write("register_failed \(status)\n".data(using: .utf8)!)
    exit(2)
}

var spec = EventTypeSpec(
    eventClass: OSType(kEventClassKeyboard),
    eventKind: UInt32(kEventHotKeyPressed)
)
InstallEventHandler(
    GetApplicationEventTarget(),
    { _, _, _ -> OSStatus in
        print("hotkey")
        fflush(stdout)
        return noErr
    },
    1,
    &spec,
    nil,
    nil
)
print("ready")
fflush(stdout)
RunApplicationEventLoop()
