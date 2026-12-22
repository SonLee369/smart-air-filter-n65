"""Vẽ mọi sơ đồ Mermaid trong thesis/do_an_full.md thành PNG (analysis/figs/mermaid/<sha1>.png) để chèn vào Word.

Chạy: python3 scripts/render_mermaid.py <đường dẫn mmdc> [trình duyệt]
Tên tệp là 10 ký tự đầu của SHA-1 nội dung khối mã, nên scripts/export_docx.js tìm được đúng ảnh; sơ đồ chỉ được
vẽ lại khi mã thay đổi. Cần @mermaid-js/mermaid-cli (cài với PUPPETEER_SKIP_DOWNLOAD=1) và Chrome có sẵn trên máy.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "analysis", "figs", "mermaid")
mmdc = sys.argv[1]
browser = sys.argv[2] if len(sys.argv) > 2 else "/usr/bin/google-chrome"
os.makedirs(OUT, exist_ok=True)
text = open(os.path.join(ROOT, "thesis", "do_an_full.md"), encoding="utf-8").read()
blocks = re.findall(r"```mermaid\n(.*?)\n```", text, re.S)
tmp = tempfile.mkdtemp()
pp = os.path.join(tmp, "pp.json")
json.dump({"executablePath": browser, "args": ["--no-sandbox", "--headless=new"]}, open(pp, "w"))
cfg = os.path.join(tmp, "cfg.json")
json.dump({"theme": "neutral", "themeVariables": {"fontFamily": "Times New Roman, Liberation Serif, serif", "fontSize": "16px"},
           "flowchart": {"htmlLabels": True, "curve": "basis"}, "sequence": {"mirrorActors": False}}, open(cfg, "w"))
done = 0
for b in blocks:
    h = hashlib.sha1(b.encode("utf-8")).hexdigest()[:10]
    png = os.path.join(OUT, h + ".png")
    if os.path.exists(png):
        continue
    src = os.path.join(tmp, h + ".mmd")
    open(src, "w", encoding="utf-8").write(b + "\n")
    r = subprocess.run([mmdc, "-p", pp, "-c", cfg, "-i", src, "-o", png, "-s", "3", "-b", "white"],
                       capture_output=True, text=True, timeout=180)
    if r.returncode or not os.path.exists(png):
        print("LỖI", h, r.stderr[-400:])
    else:
        done += 1
        print("vẽ", h, b.splitlines()[0])
print(f"{len(blocks)} sơ đồ, vẽ mới {done}")
