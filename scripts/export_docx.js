// Xuất thesis/do_an_full.md ra Word theo QĐ 4228/QĐ-HV (30/11/2026) của Học viện: A4; lề trái 30, phải/trên/dưới 20 mm,
// header/footer 10 mm; Times New Roman 13; dãn dòng 1,2, cách đoạn trước/sau 3 pt; tên chương in hoa đậm 15, đề mục đậm 13;
// công thức đánh số (chương.số) sát lề phải; header/footer; trang i, ii… từ Lời cảm ơn, 1, 2… từ Mở đầu). Chạy: NODE_PATH=<thư mục có node_modules/docx> node scripts/export_docx.js [ra.docx]
// Chỗ trống [CHÈN …], [CẦN …], [GIẢ ĐỊNH …], [HÌNH …] được tô vàng để nhóm dễ tìm.
// Sơ đồ Mermaid được thay bằng khung giữ chỗ cao ~8 cm (cần vẽ lại) để số trang gần với bản cuối.
const fs = require("fs");
const path = require("path");
const D = require("docx");
const { mathEquation } = require("./word_math");

const ROOT = path.join(__dirname, "..");
const SRC = path.join(ROOT, "thesis", "do_an_full.md");
const OUT = process.argv[2] || path.join(ROOT, "thesis", "do_an_tot_nghiep.docx");
const FONT = "Times New Roman";
const BODY = 26;               // 13 pt (nửa điểm)
const LINE = 288;              // 1,2 dòng (QĐ 4228: 1,1–1,2)
const TEXT_W = 9071;           // 210 − 30 − 20 mm = 160 mm, đơn vị DXA
const mm = (v) => Math.round(v * 56.6929);

// ---------- Định dạng trong dòng ----------
const PH = /^\[(CHÈN|CẦN|GIẢ ĐỊNH|HÌNH|cần xác nhận|THIẾU)/i;
function runs(text, base = {}) {
  const out = [];
  const re = /(\\\([^\n]+?\\\)|\*\*[^*]+\*\*|(?<![A-Za-z0-9_])\*(?!\s)[^*\n]+?(?<!\s)\*(?![A-Za-z0-9_])|`[^`]+`)/g;
  let last = 0, m;
  const push = (t, o = {}) => t && out.push(new D.TextRun({ text: t, font: FONT, size: base.size || BODY, ...base, ...o }));
  while ((m = re.exec(text))) {
    push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("\\(")) out.push(mathEquation(tok.slice(2, -2)));
    else if (tok.startsWith("**")) push(tok.slice(2, -2), { bold: true });
    else if (tok.startsWith("*")) push(tok.slice(1, -1), { italics: true });
    else {
      const inner = tok.slice(1, -1);
      if (PH.test(inner)) push(inner, { highlight: "yellow" });
      else push(inner, { font: "Courier New", size: Math.round((base.size || BODY) * 0.85) });
    }
    last = m.index + tok.length;
  }
  push(text.slice(last));
  return out;
}

const para = (children, o = {}) => new D.Paragraph({
  children, alignment: D.AlignmentType.JUSTIFIED,
  spacing: { line: LINE, after: 60, before: 60 }, indent: { firstLine: mm(10) }, ...o,
});

// ---------- Ảnh ----------
function imgSize(buf, ext) {
  if (ext === "png") return [buf.readUInt32BE(16), buf.readUInt32BE(20)];
  let i = 2;  // JPEG: tìm khung SOF
  while (i < buf.length) {
    const marker = buf[i + 1], len = buf.readUInt16BE(i + 2);
    if (marker >= 0xc0 && marker <= 0xc3) return [buf.readUInt16BE(i + 7), buf.readUInt16BE(i + 5)];
    i += 2 + len;
  }
  throw new Error("không đọc được kích thước JPEG");
}
function image(rel, maxH = 560) {
  const file = path.resolve(path.dirname(SRC), rel);
  const buf = fs.readFileSync(file);
  const ext = path.extname(file).slice(1).toLowerCase().replace("jpeg", "jpg");
  const [w, h] = imgSize(buf, ext === "jpg" ? "jpg" : "png");
  const maxW = 590;  // pixel ở 96 dpi: rộng tối đa ~15,6 cm; cao tối đa maxH (560 px ≈ 14,8 cm, sơ đồ 680 px ≈ 18 cm)
  const s = Math.min(maxW / w, maxH / h);
  return new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { before: 120, after: 60 }, keepNext: true,
    children: [new D.ImageRun({ type: ext, data: buf, transformation: { width: Math.round(w * s), height: Math.round(h * s) } })] });
}

// ---------- Bảng ----------
const border = { style: D.BorderStyle.SINGLE, size: 4, color: "000000" };
function table(rows) {
  const cells = rows.map((r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
  const head = cells[0], body = cells.slice(2);
  const n = head.length;
  const lens = Array.from({ length: n }, (_, j) => Math.max(...cells.filter((_, i) => i !== 1).map((r) => (r[j] || "").length)));
  const weights = lens.map((l, j) => Math.min(Math.max(l, head[j] === "Mã" ? 20 : 6), 60));
  const total = weights.reduce((a, b) => a + b, 0);
  const widths = weights.map((w) => Math.floor((TEXT_W * w) / total));
  widths[n - 1] += TEXT_W - widths.reduce((a, b) => a + b, 0);
  const mk = (r, header) => new D.TableRow({ tableHeader: header, cantSplit: true, children: Array.from({ length: n }, (_, j) => new D.TableCell({
    width: { size: widths[j], type: D.WidthType.DXA },
    borders: { top: border, bottom: border, left: border, right: border },
    shading: header ? { type: D.ShadingType.CLEAR, color: "auto", fill: "E7E6E6" } : undefined,
    margins: { top: 40, bottom: 40, left: 80, right: 80 },
    children: [new D.Paragraph({ spacing: { line: 264, after: 0 }, alignment: header ? D.AlignmentType.CENTER : D.AlignmentType.LEFT,
      children: runs(r[j] || "", { size: 22, bold: header || undefined }) })],
  })) });
  return new D.Table({ width: { size: TEXT_W, type: D.WidthType.DXA }, columnWidths: widths,
    rows: [mk(head, true), ...body.map((r) => mk(r, false))] });
}

// Khung giữ chỗ cho sơ đồ Mermaid (cần vẽ lại)
function diagramBox(firstLine, photo = false) {
  return new D.Table({ width: { size: TEXT_W, type: D.WidthType.DXA }, columnWidths: [TEXT_W], rows: [new D.TableRow({
    height: { value: mm(80), rule: D.HeightRule.EXACT }, children: [new D.TableCell({
      width: { size: TEXT_W, type: D.WidthType.DXA }, verticalAlign: D.VerticalAlign.CENTER,
      borders: { top: border, bottom: border, left: border, right: border },
      children: [new D.Paragraph({ alignment: D.AlignmentType.CENTER, children: [new D.TextRun({
        text: photo ? `[KHUNG HÌNH: ${firstLine}]` : `[SƠ ĐỒ CẦN VẼ LẠI từ mã Mermaid trong tệp nguồn thesis/*.md — ${firstLine}]`, font: FONT, size: 22, italics: true, highlight: "yellow" })] })],
    })] })] });
}

// ---------- Chuyển một phần Markdown thành khối Word ----------
function convert(md, opts = {}) {
  const out = [];
  const lines = md.split("\n");
  let m0;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const t = line.trim();
    if (!t || t === "---" || t.startsWith(">")) continue;
    if (t.startsWith("```")) {  // khối mã: Mermaid → khung giữ chỗ; mã nguồn → giữ xuống dòng, nền xám
      const lang = t.slice(3).trim();
      const block = [];
      while (++i < lines.length && !lines[i].trim().startsWith("```")) block.push(lines[i]);
      if (lang === "mermaid") {  // dùng ảnh đã vẽ bởi scripts/render_mermaid.py nếu có, nếu không thì khung giữ chỗ
        const h = require("crypto").createHash("sha1").update(block.join("\n"), "utf8").digest("hex").slice(0, 10);
        const png = path.join(ROOT, "analysis", "figs", "mermaid", h + ".png");
        out.push(fs.existsSync(png) ? image(path.relative(path.dirname(SRC), png), 680) : diagramBox(block[0] ? block[0].trim() : ""));
        continue;
      }
      block.forEach((l, k) => out.push(new D.Paragraph({
        shading: { type: D.ShadingType.CLEAR, color: "auto", fill: "F2F2F2" }, keepLines: true, keepNext: k < block.length - 1,
        spacing: { line: 240, before: k === 0 ? 120 : 0, after: k === block.length - 1 ? 160 : 0 }, indent: { left: mm(3) },
        children: [new D.TextRun({ text: l.replace(/\t/g, "    ") || " ", font: "Courier New", size: 16 })] })));
      continue;
    }
    if ((m0 = t.match(/^\[\[KHUNG HÌNH: (.+)\]\]$/))) { out.push(diagramBox(m0[1], true)); continue; }
    if (t.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(lines[i++].trim());
      i--;
      out.push(table(rows));
      out.push(new D.Paragraph({ spacing: { after: 120 }, children: [] }));
      continue;
    }
    let m;
    if ((m = t.match(/^!\[[^\]]*\]\(([^)]+)\)$/))) { out.push(image(m[1], opts.center ? 98 : 560)); continue; }
    if ((m = t.match(/^(#{2,4}) (.+)$/))) {
      const lvl = m[1].length;
      const H = { 2: D.HeadingLevel.HEADING_2, 3: D.HeadingLevel.HEADING_3, 4: D.HeadingLevel.HEADING_4 }[lvl];
      out.push(new D.Paragraph({ heading: H, children: runs(m[2], { bold: true, size: 26, italics: lvl === 4 || undefined }) }));
      continue;
    }
    if ((m = t.match(/^\*\*(Hình|Bảng) (\d+\.\d+)\*\* (.+)$/))) {  // chú thích hình/bảng
      out.push(new D.Paragraph({ style: m[1] === "Hình" ? "HinhCaption" : "BangCaption", alignment: D.AlignmentType.CENTER,
        spacing: { before: 60, after: 160, line: 276 }, keepNext: m[1] === "Bảng",
        children: [new D.TextRun({ text: `${m[1]} ${m[2]}. `, bold: true, font: FONT, size: 24 }), ...runs(m[3], { size: 24, italics: true })] }));
      continue;
    }
    if ((m = t.match(/^Nguồn: (.+)$/))) {  // ghi chú nguồn ở cuối mỗi hình, bảng (QĐ 4228, Mẫu 9)
      out.push(new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { before: 0, after: 160, line: 264 },
        children: [new D.TextRun({ text: "Nguồn: ", font: FONT, size: 22, italics: true }), ...runs(m[1], { size: 22, italics: true })] }));
      continue;
    }
    if ((m = t.match(/^@@ (.+)$/))) {  // khối ký tên: nửa phải trang, căn giữa
      out.push(new D.Paragraph({ alignment: D.AlignmentType.CENTER, indent: { left: Math.round(TEXT_W / 2) }, spacing: { line: LINE, after: 0 }, children: runs(m[1]) }));
      continue;
    }
    if ((m = t.match(/^- (.+)$/))) { out.push(new D.Paragraph({ numbering: { reference: "bullet", level: 0 }, alignment: D.AlignmentType.JUSTIFIED, spacing: { line: LINE, after: 60 }, children: runs(m[1]) })); continue; }
    if ((m = t.match(/^(\d+)\. (.+)$/))) {
      out.push(opts.refs
        ? new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, spacing: { line: LINE, after: 80 }, indent: { left: mm(10), hanging: mm(10) }, children: [new D.TextRun({ text: `${m[1]}. `, font: FONT, size: BODY }), ...runs(m[2])] })
        : new D.Paragraph({ alignment: D.AlignmentType.JUSTIFIED, spacing: { line: LINE, after: 60 }, indent: { left: mm(10), hanging: mm(6) }, children: [new D.TextRun({ text: `${m[1]}. `, font: FONT, size: BODY }), ...runs(m[2])] }));
      continue;
    }
    if (t.startsWith("$$") && t.endsWith("$$")) {
      const unnumbered = t.startsWith("$$*");
      const rows = t.slice(unnumbered ? 3 : 2, -2).trim().split(/\\\\/);
      const number = opts.chap && !unnumbered ? `(${opts.chap}.${++opts.eq.n})` : "";
      rows.forEach((row, index) => {
        const last = index === rows.length - 1;
        out.push(new D.Paragraph({
          tabStops: [
            { type: D.TabStopType.CENTER, position: Math.round(TEXT_W / 2) },
            { type: D.TabStopType.RIGHT, position: TEXT_W },
          ],
          keepNext: !last,
          keepLines: true,
          spacing: { before: index === 0 ? 90 : 0, after: last ? 90 : 0 },
          children: [
            new D.TextRun("\t"),
            mathEquation(row.trim()),
            ...(last && number ? [new D.TextRun({ text: `\t${number}`, font: FONT, size: BODY })] : []),
          ],
        }));
      });
      continue;
    }
    if (opts.center) { out.push(new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { line: LINE, before: opts.gap || 240, after: opts.gap || 240 }, children: runs(t, { size: opts.center }) })); continue; }
    out.push(para(runs(t), opts.noIndent ? { indent: {} } : {}));
  }
  return out;
}

// ---------- Tách tệp ghép thành các phần ----------
const src = fs.readFileSync(SRC, "utf8").split(/\n(?=# )/);
const parts = [];
for (const block of src) {
  const lines = block.split("\n");
  const h = lines[0].replace(/^# /, "").trim();
  if (h.startsWith("ĐỒ ÁN TỐT NGHIỆP")) continue;
  const prev = parts[parts.length - 1];
  if (prev && /^CHƯƠNG \d+$/.test(prev.title) && !prev.sub) { prev.sub = h; prev.body = lines.slice(1).join("\n"); continue; }
  parts.push({ title: h, body: lines.slice(1).join("\n") });
}

const hf = (text, align) => new D.Paragraph({ alignment: align, children: [new D.TextRun({ text, font: FONT, size: 24, bold: true, italics: true })] });
function header(right) {
  return new D.Header({ children: [new D.Paragraph({
    tabStops: [{ type: D.TabStopType.RIGHT, position: TEXT_W }],
    border: { bottom: { style: D.BorderStyle.SINGLE, size: 4, color: "000000", space: 1 } },
    children: [new D.TextRun({ text: "Đồ án tốt nghiệp Đại học", font: FONT, size: 24, bold: true, italics: true }),
      new D.TextRun({ text: `\t${right}`, font: FONT, size: 24, bold: true, italics: true })] })] });
}
function footer(num = true) {
  return new D.Footer({ children: [new D.Paragraph({
    tabStops: [{ type: D.TabStopType.RIGHT, position: TEXT_W }],
    border: { top: { style: D.BorderStyle.SINGLE, size: 4, color: "000000", space: 1 } },
    children: [new D.TextRun({ text: "Lê Hữu Sơn, Nguyễn Mạnh Cường, Phạm Tuấn Linh", font: FONT, size: 20, italics: true }),
      ...(num ? [new D.TextRun({ children: ["\t", D.PageNumber.CURRENT], font: FONT, size: 24, bold: true, italics: true })] : [])] })] });
}
const page = { size: { width: 11906, height: 16838 }, margin: { left: mm(30), right: mm(20), top: mm(20), bottom: mm(20), header: mm(10), footer: mm(10) } };

const sections = [];
// Bố cục theo QĐ 4228 mục I: bìa, lót, bìa phụ, phê duyệt/giao nhiệm vụ, (phân nhóm, cam đoan theo Mẫu 3, 5),
// LỜI CẢM ƠN (bắt đầu trang i), MỤC LỤC, DANH MỤC KÝ HIỆU VÀ CHỮ VIẾT TẮT, DANH MỤC BẢNG, DANH MỤC HÌNH VẼ.
// TÓM TẮT và ABSTRACT không thuộc bố cục bắt buộc nên không đưa vào (thêm tên vào UNNUMBERED/ROMAN để đưa lại).
const UNNUMBERED = ["PHÊ DUYỆT, GIAO NHIỆM VỤ ĐỀ TÀI", "PHÂN CÔNG NHIỆM VỤ NHÓM THỰC HIỆN", "LỜI CAM ĐOAN"];
const ROMAN = ["LỜI CẢM ƠN"];
const FRONT = ["TRANG BÌA", "TRANG LÓT", "TRANG BÌA PHỤ", ...UNNUMBERED, ...ROMAN, "TÓM TẮT", "ABSTRACT"];
const get = (t) => parts.find((p) => p.title === t);
const pageBreak = () => new D.Paragraph({ children: [new D.PageBreak()] });
const frontTitle = (t) => new D.Paragraph({ alignment: D.AlignmentType.CENTER, spacing: { after: 240 }, children: [new D.TextRun({ text: t, font: FONT, size: 28, bold: true })] });
const empty = { default: new D.Header({ children: [new D.Paragraph({ children: [] })] }) };
const emptyF = { default: new D.Footer({ children: [new D.Paragraph({ children: [] })] }) };
const line = { style: D.BorderStyle.SINGLE, size: 12, color: "000000", space: 24 };
const framed = { ...page, borders: { pageBorderTop: line, pageBorderBottom: line, pageBorderLeft: line, pageBorderRight: line, pageBorders: { display: "allPages", offsetFrom: "page" } } };
// Bìa và bìa phụ có khung (Mẫu 1, 2); trang lót để trắng
sections.push({ properties: { page: framed }, headers: empty, footers: emptyF, children: convert(get("TRANG BÌA").body, { center: 28, gap: 400 }) });
sections.push({ properties: { page }, headers: empty, footers: emptyF, children: [new D.Paragraph({ children: [] })] });
sections.push({ properties: { page: framed }, headers: empty, footers: emptyF, children: convert(get("TRANG BÌA PHỤ").body, { center: 28, gap: 400 }) });
// Phê duyệt, phân nhóm, cam đoan: có header/footer, không đánh số trang
sections.push({ properties: { page }, headers: { default: header("Phần đầu") }, footers: { default: footer(false) },
  children: UNNUMBERED.filter(get).flatMap((t, k) => [...(k ? [pageBreak()] : []), frontTitle(t), ...convert(get(t).body)]) });
// Đánh số i, ii… từ Lời cảm ơn đến Danh mục hình vẽ
const abbr = parts.find((p) => p.title.startsWith("DANH MỤC CÁC KÝ HIỆU"));
const listOf = (title, style) => [pageBreak(), frontTitle(title),
  new D.TableOfContents(title, { hyperlink: true, stylesWithLevels: [new D.StyleLevel(style, 4)] })];
sections.push({
  properties: { page: { ...page, pageNumbers: { start: 1, formatType: D.NumberFormat.LOWER_ROMAN } } },
  headers: { default: header("Phần đầu") }, footers: { default: footer() },
  children: [
    ...ROMAN.filter(get).flatMap((t) => [frontTitle(t), ...convert(get(t).body), pageBreak()]),
    frontTitle("MỤC LỤC"),
    new D.TableOfContents("Mục lục", { hyperlink: true, headingStyleRange: "1-3" }),
    pageBreak(), frontTitle(abbr.title), ...convert(abbr.body),
    ...listOf("DANH MỤC CÁC BẢNG", "BangCaption"),
    ...listOf("DANH MỤC CÁC HÌNH VẼ", "HinhCaption"),
  ],
});
let first = true;
for (const p of parts) {
  if (p === abbr || FRONT.includes(p.title)) continue;
  const isChap = /^CHƯƠNG \d+$/.test(p.title);
  const SHORT = { "CHƯƠNG 1": "Chương 1: Tổng quát về hệ thống IoT", "CHƯƠNG 2": "Chương 2: Thiết kế cột hút bụi thông minh",
    "CHƯƠNG 3": "Chương 3: Tích hợp mô hình AI" };  // tên chương ngắn cho header, vừa một dòng
  const right = SHORT[p.title] || p.title.charAt(0) + p.title.slice(1).toLowerCase();
  const titleRuns = isChap
    ? [new D.TextRun({ text: p.title, font: FONT, size: 30, bold: true }), new D.TextRun({ text: p.sub, font: FONT, size: 30, bold: true, break: 1 })]
    : [new D.TextRun({ text: p.title, font: FONT, size: 30, bold: true })];
  sections.push({
    properties: { page: { ...page, pageNumbers: first ? { start: 1, formatType: D.NumberFormat.DECIMAL } : { formatType: D.NumberFormat.DECIMAL } } },
    headers: { default: header(right) }, footers: { default: footer() },
    children: [new D.Paragraph({ heading: D.HeadingLevel.HEADING_1, alignment: D.AlignmentType.CENTER, spacing: { after: 360 }, children: titleRuns }),
      ...convert(p.body, { refs: p.title.startsWith("TÀI LIỆU"), noIndent: p.title.startsWith("TÀI LIỆU"),
        chap: isChap ? p.title.split(" ")[1] : null, eq: { n: 0 } })],
  });
  first = false;
}

const doc = new D.Document({
  creator: "Nhóm đồ án", title: "Đồ án tốt nghiệp – Ứng dụng mô hình AI để tối ưu tốc độ lọc khí của cột hút bụi thông minh",
  features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: BODY } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 30, bold: true }, paragraph: { spacing: { before: 0, after: 360 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 26, bold: true }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 26, bold: true }, paragraph: { spacing: { before: 180, after: 120 }, keepNext: true, outlineLevel: 2 } },
      { id: "HinhCaption", name: "HinhCaption", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 } },
      { id: "BangCaption", name: "BangCaption", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 } },
      // Mục lục (Mẫu 7): cỡ 12; chương in đậm, in hoa; mục lớn in đậm; danh mục bảng/hình dùng mức 4
      { id: "TOC1", name: "toc 1", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24, bold: true, allCaps: true }, paragraph: { spacing: { before: 60, after: 0 } } },
      { id: "TOC2", name: "toc 2", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24, bold: true }, paragraph: { indent: { left: mm(4) }, spacing: { after: 0 } } },
      { id: "TOC3", name: "toc 3", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { indent: { left: mm(8) }, spacing: { after: 0 } } },
      { id: "TOC4", name: "toc 4", basedOn: "Normal", next: "Normal", run: { font: FONT, size: 24 }, paragraph: { spacing: { after: 40 } } },
      { id: "Heading4", name: "Heading 4", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 26, bold: true, italics: true }, paragraph: { spacing: { before: 120, after: 120 }, keepNext: true, outlineLevel: 3 } },
    ],
  },
  numbering: { config: [{ reference: "bullet", levels: [{ level: 0, format: D.LevelFormat.BULLET, text: "–", alignment: D.AlignmentType.LEFT, style: { paragraph: { indent: { left: mm(10), hanging: mm(5) } } } }] }] },
  sections,
});
D.Packer.toBuffer(doc).then((b) => { fs.writeFileSync(OUT, b); console.log("wrote", OUT, (b.length / 1024).toFixed(0), "KB"); });
