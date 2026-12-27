# 格式急救室 · Format First Aid

复制文件，按下 Control 和反引号键，转到目标格式。在本机转换文档、图片或处理压缩包。

Copy a file and choose a conversion from a radial menu. Documents, images and archives stay on your computer. [English →](README.en.md)

**[看转轮演示](https://qw7778821-lgtm.github.io/#format-firstaid)**　·　[Mac · Apple Silicon](https://github.com/qw7778821-lgtm/format-firstaid/releases/latest/download/FormatFirstAid-macOS-arm64.zip)　·　[Windows x64](https://github.com/qw7778821-lgtm/format-firstaid/releases/latest/download/FormatFirstAid.exe)

[![复制文件，按下 Control 和反引号键，转到目标格式。在本机转换文档、图片或处理压缩包。](demo.gif)](https://qw7778821-lgtm.github.io/#format-firstaid)

## 第一次使用

1. 在 [Releases](https://github.com/qw7778821-lgtm/format-firstaid/releases/latest) 里选对应系统的应用包。源码压缩包供开发使用。Apple 芯片 Mac 下载 FormatFirstAid-macOS-arm64.zip 并解压，Windows 64 位下载并运行 FormatFirstAid.exe。
2. 在访达或资源管理器里复制文件。按住 Control 再按数字 1 左边的反引号键，Mac 也用 Control。
3. 鼠标移到目标扇区，左键执行。右键切换更多格式，Esc 取消。没有复制文件时，选好操作后再选文件。
4. 也可以从 Mac 菜单栏「⟳ 格式」或 Windows 托盘选择「手动选择文件…」，忽略剪贴板。Mac 可用「在访达显示上次结果」找回本次运行最近一批成功输出。

每个输入单独输出。要合成一个 ZIP，请先把文件放进同一个目录，再复制该目录打包。Windows 程序未使用商业证书签名，Mac 应用没有公证，macOS 可能提示无法验证开发者。请核对来源，也可以从源码构建。

## 支持范围

| 操作 | 说明 |
|---|---|
| PDF → DOCX | 默认提取文字，无法恢复复杂版式。纯扫描件需先 OCR，混合文件的图片页可能没有文字 |
| DOCX → PDF | 优先使用本机 LibreOffice 或 Word，兼容重排只保留基本文字和表格，可能丢失图片、页眉页脚和布局。旧版 DOC 需外部办公软件 |
| 图片 → PDF、JPG、PNG | macOS 使用 sips，Windows 使用 Pillow。支持格式随编码器变化，动图按静态图处理 |
| 更多文档格式 | macOS 使用 textutil。Windows 从 UTF-8 TXT 或 DOCX 生成 DOCX、TXT、HTML、RTF，采用文本重排 |
| 解压 | ZIP、TAR 及常见压缩变体、单文件 GZ/BZ2/XZ。最多 100000 项，写出上限 8 GiB。拒绝越界路径、链接和特殊文件，忽略 __MACOSX 和 .DS_Store |
| 打包 | 文件或目录分别生成 ZIP，不保留 Mac 资源分支。含链接的目录不支持。RAR、7z 暂不支持 |

请在提交正式文件前核对结果，尤其是表格、图片和中文字体。兼容导出使用 PDF 标准中文字体，显示可能受阅读器字体支持影响。只转换来源可信的文档。

## 本地开发

推荐 Python 3.11 或 3.12。Mac 原生外壳以 macOS 13 为编译目标，实际支持范围还取决于所用 Python 与依赖。安装 Xcode Command Line Tools 后在项目目录执行以下命令。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller
bash build_worker.sh
bash build_mac.sh
open RadialFirstAid.app
```

单独调试转换逻辑时可在激活虚拟环境后运行 bash run_mac.command，需先构建原生外壳。发布前请使用干净的构建目录。

Windows 使用 PowerShell，先安装 Python。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\.venv\Scripts\python.exe wheel_app.py
.\.venv\Scripts\python.exe -m PyInstaller --onefile --noconsole --name FormatFirstAid wheel_app.py
```

## 命令行与测试

```sh
python worker.py --action pdf2docx --files "课件.pdf"
python worker.py --action docx2pdf --files "论文.docx"
python worker.py --action img2pdf --files "截图.png" "照片.jpg"
python worker.py --json --action extract --files "资料.zip"
python worker.py --action zip --files "项目目录"
python -m unittest discover -s tests -v
```

GitHub Actions 在 macOS 和 Windows 先测试再构建，产物保存在对应运行的 Artifacts。测试覆盖转换、解压、并发同名输出和批处理。建议另行实测快捷键、多屏、文件选择和 Office 集成。

## 许可

项目源码使用 [MIT](LICENSE)。第三方组件适用各自许可。

如果转轮替你省下了几次重复操作，欢迎点 Star。

---

[Flow Island · 灵境岛](https://github.com/qw7778821-lgtm/flow-island)　·　[Veil · 隐墨](https://github.com/qw7778821-lgtm/veil-desktop)　·　[QW Studio](https://qw7778821-lgtm.github.io/)　·　[MIT](LICENSE)

### 兼容重排的内容检查

处理 DOCX 时，跨平台文本重排按正文顺序穿插段落和表格，保留超链接的可见文字。合并单元格只写一次内容，其余位置留空。嵌套表格按制表符和换行展开。Word 转 PDF 的兼容重排也保留这些文字，中文缺字检查覆盖表格。原始超链接的点击行为、合并边框、图片及分页仍请在原文中核对。macOS 的 textutil 原生文本转换路径未变。
