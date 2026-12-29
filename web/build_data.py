#!/usr/bin/env python3
"""Bundle 산출물/app/*.json into web/data.js. --check: write nothing, exit 1 if data.js is stale."""
import json
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent
SRC = WEB.parent / "산출물" / "app"
data = {k: json.loads((SRC / f"{k}.json").read_text(encoding="utf-8"))
        for k in ("curves", "holdout", "rescue", "sensitivity", "meta", "flow")}
text = "window.DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
out = WEB / "data.js"
if "--check" in sys.argv:
    if not out.exists() or out.read_text(encoding="utf-8") != text:
        sys.exit("web/data.js differs from 산출물/app; run python3 web/build_data.py")
    print("web/data.js is up to date")
else:
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out.name} ({len(text)} chars)")
