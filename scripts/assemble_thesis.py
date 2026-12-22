"""Ghép bản nháp đồ án từ các phần trong thesis/ và đánh số lại tài liệu tham khảo theo thứ tự xuất hiện.

Chạy: python3 scripts/assemble_thesis.py
Vào:  thesis/thuat_ngu.md, mo_dau.md, chuong1_phan1/2.md, chuong2_phan1/2.md, chuong3_phan1/2.md, ket_luan.md
      (mỗi phần có thể kết thúc bằng mục "## Tài liệu tham khảo …" và "## Ghi chú dàn trang …", cách thân bài bởi dòng ---).
Ra:   thesis/do_an_full.md        bản ghép, trích dẫn [n] đã đánh số lại, danh mục tài liệu tham khảo cuối quyển
      thesis/placeholders.md      mọi chỗ trống [CHÈN …], [CẦN …], [GIẢ ĐỊNH …], [HÌNH …] theo mục, để nhóm điền
      thesis/ghi_chu_dan_trang.md ghi chú dàn trang của mọi phần
Chỉ sửa các tệp phần, rồi chạy lại script; không sửa tay do_an_full.md.
"""
import os
import re
import sys

T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "thesis")
PARTS = ["phan_dau", "thuat_ngu", "mo_dau", "chuong1_phan1", "chuong1_phan2", "chuong2_phan1", "chuong2_phan2",
         "chuong3_phan1", "chuong3_phan2", "ket_luan"]
CITE = re.compile(r"\[(\d+)\]")
REF_LINE = re.compile(r"^(\d+)\. (.+)$")

bodies, refs, notes, errors = [], {}, [], []
for name in PARTS:
    text = open(os.path.join(T, name + ".md"), encoding="utf-8").read()
    sections = re.split(r"\n---\n", text)
    body, tail = sections[0], sections[1:]
    for sec in tail:
        head = sec.strip().splitlines()[0] if sec.strip() else ""
        if head.startswith("## Tài liệu tham khảo"):
            for line in sec.splitlines():
                m = REF_LINE.match(line.strip())
                if m:
                    n, ref = int(m.group(1)), m.group(2).strip()
                    if n in refs and refs[n] != ref:
                        errors.append(f"tài liệu [{n}] định nghĩa khác nhau ở {name}")
                    refs[n] = ref
        elif head.startswith("## Ghi chú dàn trang"):
            notes.append(f"## {name}\n" + "\n".join(sec.strip().splitlines()[1:]))
        else:
            body += "\n---\n" + sec  # dòng --- thật trong thân bài
    bodies.append((name, body.rstrip() + "\n"))

# Che các khối mã (```…```) để chỉ số mảng như b[30] không bị hiểu là trích dẫn [30]; mở lại khi ghi tệp.
CODE = re.compile(r"```.*?```", re.S)
stash = []
def hide(m):
    stash.append(m.group(0))
    return f"\x00CODE{len(stash) - 1}\x00"
bodies = [(n, CODE.sub(hide, b)) for n, b in bodies]
unhide = lambda t: re.sub(r"\x00CODE(\d+)\x00", lambda m: stash[int(m.group(1))], t)

# Đánh số hình và bảng theo thứ tự chú thích trong từng chương. Nhãn trong tệp phần chỉ là nhãn tạm
# (ví dụ "Hình 2.4" hoặc "Hình 2.b"); mọi chỗ nhắc tới nhãn, kể cả "[HÌNH 2.4: …]", được đổi theo.
CAP = re.compile(r"^\*\*(Hình|Bảng) (\d+)\.([0-9A-Za-z]+)\*\*", re.M)
REFL = re.compile(r"(Hình|HÌNH|Bảng|BẢNG) (\d+)\.([0-9A-Za-z]+)\b")
labels, counters = {}, {}
for name, body in bodies:
    for m in CAP.finditer(body):
        kind, ch, lab = m.group(1), m.group(2), m.group(3)
        key = (kind, f"{ch}.{lab}")
        if key in labels:
            errors.append(f"nhãn {kind} {ch}.{lab} bị dùng cho hai chú thích")
            continue
        counters[(kind, ch)] = counters.get((kind, ch), 0) + 1
        labels[key] = f"{ch}.{counters[(kind, ch)]}"
def relabel(m):
    kind = "Hình" if m.group(1).lower() == "hình" else "Bảng"
    new = labels.get((kind, f"{m.group(2)}.{m.group(3)}"))
    return f"{m.group(1)} {new}" if new else m.group(0)
bodies = [(n, REFL.sub(relabel, b)) for n, b in bodies]
dangling = sorted({f"{m.group(1)} {m.group(2)}.{m.group(3)}" for _, b in bodies for m in REFL.finditer(b)
                   if not m.group(3).isdigit()})
if dangling:
    errors.append(f"nhãn tạm không có chú thích: {dangling}")

# Đánh số lại theo thứ tự xuất hiện lần đầu (bỏ qua phần thuật ngữ)
order = {}
for name, body in bodies:
    for m in CITE.finditer(body):
        old = int(m.group(1))
        if old not in order:
            order[old] = len(order) + 1
missing = sorted(set(order) - set(refs))
unused = sorted(set(refs) - set(order))
if missing:
    errors.append(f"trích dẫn không có trong danh mục: {missing}")

out = ["# ĐỒ ÁN TỐT NGHIỆP – BẢN NHÁP GHÉP TỰ ĐỘNG\n",
       "> Sinh bởi `scripts/assemble_thesis.py`. Không sửa tay tệp này: sửa các tệp phần trong `thesis/` rồi chạy lại. "
       "Chỗ cần bổ sung: `thesis/placeholders.md`. Ghi chú dàn trang: `thesis/ghi_chu_dan_trang.md`.\n"]
for name, body in bodies:
    out.append(CITE.sub(lambda m: f"[{order.get(int(m.group(1)), '?' + m.group(1))}]", body))
    out.append("\n")
out.append("# TÀI LIỆU THAM KHẢO\n")
for old, new in sorted(order.items(), key=lambda kv: kv[1]):
    out.append(f"{new}. {refs.get(old, '`[THIẾU MỤC TÀI LIỆU]`')}")
# Phụ lục đứng sau danh mục tài liệu tham khảo (QĐ 4228), không trích dẫn, không đánh số hình/bảng theo chương
pl = os.path.join(T, "phu_luc.md")
if os.path.exists(pl):
    out.append("\n" + open(pl, encoding="utf-8").read())
full = unhide("\n".join(out) + "\n")
open(os.path.join(T, "do_an_full.md"), "w", encoding="utf-8").write(full)

# Chỗ trống cần nhóm bổ sung, theo mục
PH = re.compile(r"`(\[[^`]*\])`")
KINDS = (("CHÈN", "Số liệu / nội dung cần chèn"), ("GIẢ ĐỊNH", "Giả định cần xác nhận"),
         ("HÌNH", "Hình cần vẽ hoặc chụp"), ("cần xác nhận giá", "Giá cần xác nhận"),
         ("CẦN", "Cần kiểm chứng, trích dẫn hoặc quyết định"))
found = {k: [] for k, _ in KINDS}
for name, body in bodies:
    heading = name
    for line in body.splitlines():
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
        for m in PH.finditer(line):
            ph = CITE.sub(lambda c: f"[{order.get(int(c.group(1)), c.group(1))}]", m.group(1))
            for key, _ in KINDS:
                if ph[1:].upper().startswith(key.upper()):
                    found[key].append((heading, ph))
                    break
ph_out = ["# Chỗ trống cần nhóm bổ sung\n", "> Sinh tự động; số tài liệu [n] đã theo đánh số cuối của `do_an_full.md`.\n"]
for key, title in KINDS:
    items = found[key]
    ph_out.append(f"## {title} ({len(items)})\n")
    ph_out += [f"- **{h}**: {p}" for h, p in items]
    ph_out.append("")
open(os.path.join(T, "placeholders.md"), "w", encoding="utf-8").write("\n".join(ph_out) + "\n")
open(os.path.join(T, "ghi_chu_dan_trang.md"), "w", encoding="utf-8").write("# Ghi chú dàn trang\n\n" + "\n\n".join(notes) + "\n")

words = len(re.sub(r"[#|*`>\-]", " ", full).split())
print(f"do_an_full.md: {words} từ, {len(order)} tài liệu được trích")
print("đổi số (cũ → mới):", ", ".join(f"{o}→{n}" for o, n in sorted(order.items())))
print("chỗ trống:", {k: len(v) for k, v in found.items()})
print("số hình / bảng theo chương:", {f"{k}{c}": v for (k, c), v in sorted(counters.items())})
if unused:
    print("CẢNH BÁO tài liệu có trong danh mục nhưng không được trích:", unused)
for e in errors:
    print("LỖI:", e)
sys.exit(1 if errors else 0)
