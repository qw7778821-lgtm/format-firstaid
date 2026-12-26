#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""无 GUI 的转换工作进程：供转轮主程序（或命令行）调用。

只依赖 app.converters / core.convert_core，不导入 Qt/Tk，方便用另一个 Python
环境（例如带 reportlab/pypdf 的 Python）单独运行。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import converters  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--action", required=True)
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    ok = skipped = errors = 0
    for raw in args.files:
        ev = converters.process_any(raw, args.action)
        st = ev.get("status")
        if st == "ok":
            ok += 1
        elif st == "skipped":
            skipped += 1
        else:
            errors += 1
        if args.json:
            print(json.dumps(ev, ensure_ascii=False), flush=True)
        else:
            mark = {"ok": "✓", "skipped": "–", "error": "✗"}.get(str(st), "?")
            print("%s %s: %s%s" % (
                mark, Path(raw).name, ev.get("message", ""),
                (" -> %s" % ev["output"]) if ev.get("output") else ""), flush=True)
    if args.json:
        print(json.dumps({"event": "done", "ok": ok, "skipped": skipped, "error": errors},
                         ensure_ascii=False), flush=True)
    else:
        print("完成：成功 %d，跳过 %d，失败 %d" % (ok, skipped, errors), flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
