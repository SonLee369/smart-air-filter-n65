"""Kiểm tra chữ viết tắt trong danh mục (thesis/thuat_ngu.md) đã được giải nghĩa trong ngoặc ở lần dùng đầu (QĐ 4228).
Chạy: python3 scripts/check_abbr.py   (in các chữ chưa giải nghĩa; PM được giải nghĩa ở PM2.5 đầu tiên của Mở đầu)
"""
import os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "thesis"))
import re,sys
tn=open('thuat_ngu.md').read(); tn=tn[tn.index('\n| Viết tắt'):].split('\n')[2:]  # chỉ bảng viết tắt, bỏ bảng ký hiệu và quy ước thuật ngữ
rows=[l.split('|')[1:4] for l in tn if l.startswith('| ')]
abbrs=[r[0].strip() for r in rows if r[0].strip() and r[0].strip()==r[0].strip() and not re.search(r'[α-ωĈ]',r[0])]
abbrs=[a for a in abbrs if a not in ('C_cb','Ĉ','E(n)','J','n','p','Q','S_E')]
parts=["mo_dau","chuong1_phan1","chuong1_phan2","chuong2_phan1","chuong2_phan2","chuong3_phan1","chuong3_phan2","ket_luan"]
lines=[]
for f in parts:
    body=open(f+'.md').read().split('\n---\n')[0]; code=False
    for i,l in enumerate(body.split('\n')):
        if l.strip().startswith('```'): code=not code; continue
        if code or l.startswith('#'): continue  # đầu đề không tính là lần dùng đầu
        lines.append((f,i+1,l))
bad=[]
for a in abbrs:
    pat=re.compile(r'(?<![\w/])'+re.escape(a)+('' if a=='PM' else r'(?![\w])'))  # PM tính cả PM2.5, PM10
    for f,n,l in lines:
        m=pat.search(l)
        if not m: continue
        seg=l[max(0,m.start()-120):m.end()+120]
        ok = re.search(r'\([^()]*'+re.escape(a)+r'[^()]*\)', seg) or re.match(r'(?:\s*\d[^\s(]*)?\s*\(', l[m.end():])  # cho phép số hiệu ngay sau, vd "QCVN 05:2023/BTNMT (…)" 
        if not ok: bad.append((a,f,n,l[max(0,m.start()-60):m.end()+40].replace('\n',' ')))
        break
    else: bad.append((a,'-',0,'KHÔNG DÙNG'))
for b in bad: print(b[0],'|',b[1],b[2],'|',b[3])
print(len(abbrs),'chữ viết tắt;',len(bad),'chưa giải nghĩa ở lần đầu')
