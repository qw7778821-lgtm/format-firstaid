# 格式急救室 · Format First Aid

Copy a file and choose a conversion from a radial menu. Documents, images and archives stay on your computer.

[中文](README.md) · [Demo](https://qw7778821-lgtm.github.io/#format-firstaid) · [Mac · Apple Silicon](https://github.com/qw7778821-lgtm/format-firstaid/releases/latest/download/FormatFirstAid-macOS-arm64.zip)　·　[Windows x64](https://github.com/qw7778821-lgtm/format-firstaid/releases/latest/download/FormatFirstAid.exe)

[![Demo](demo.gif)](https://qw7778821-lgtm.github.io/#format-firstaid)

## Getting started

1. Unzip the Mac app or run the Windows executable. Copy one file in Finder or Explorer.
2. Hold Control and press the backtick key on either platform. Point to the destination and click. Right-click for more formats or press Esc to cancel.
3. Check the result beside the original. Name collisions receive a numeric suffix. Each input is processed separately.

PDF to DOCX extracts text. Scanned pages need OCR first. DOCX to PDF prefers local LibreOffice or Word. Fallback conversion can lose images, headers and complex layouts. Review the result before submitting. ZIP packaging and extraction are supported. RAR and 7z are not.

The Mac build is not notarized and the Windows build is unsigned. Verify the source before opening.

If this helped, a star makes the project easier to find again.

---

[Flow Island · 灵境岛](https://github.com/qw7778821-lgtm/flow-island)　·　[Veil · 隐墨](https://github.com/qw7778821-lgtm/veil-desktop)　·　[QW Studio](https://qw7778821-lgtm.github.io/)　·　[MIT](LICENSE)

### DOCX fallback checks

The portable text converter keeps paragraphs and tables in document order. Merged cells emit their contents once. Nested tables become tab-separated text. The PDF fallback also keeps visible hyperlink labels, and the Chinese character check includes tables. Review layout, pagination, pictures and link behavior against the original. The native macOS textutil path is unchanged.
