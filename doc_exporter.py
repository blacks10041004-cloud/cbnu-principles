import os, re, zipfile, subprocess
from xml.sax.saxutils import escape
from lxml import etree
from hwpx import HwpxDocument

HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"

def parse_blocks(md_text):
    blocks, table_buf = [], []
    for raw in md_text.splitlines():
        s = raw.strip()
        if s in ("---", "***", "___", ""):
            if table_buf:
                blocks.append(("table", table_buf))
                table_buf = []
            continue
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            table_buf.append(cells)
        else:
            if table_buf:
                blocks.append(("table", table_buf))
                table_buf = []
            blocks.append(("line", s))
    if table_buf:
        blocks.append(("table", table_buf))
    return blocks

def md_to_html_body(md_text):
    out = []
    for kind, val in parse_blocks(md_text):
        if kind == "table":
            rows_html = []
            for r_idx, row in enumerate(val):
                tag = "th" if r_idx == 0 else "td"
                tds = "".join(f"<{tag}>{escape(re.sub(r'\*\*(.*?)\*\*', r'\1', c))}</{tag}>" for c in row)
                rows_html.append(f"<tr>{tds}</tr>")
            out.append(f"<table>{''.join(rows_html)}</table>")
            continue
        s = val.lstrip("# ").strip()
        clean = re.sub(r"\*\*(.*?)\*\*", r"<strong>\1</strong>", escape(s))
        if s.startswith("□"):
            out.append(f"<h2>{clean}</h2>")
        elif s.startswith(("○", "◦")):
            out.append(f"<p class='lv1'>{clean}</p>")
        elif s.startswith("-"):
            out.append(f"<p class='lv2'>{clean}</p>")
        elif s.startswith(("*", "※")):
            out.append(f"<p class='lv3'>{clean}</p>")
        else:
            out.append(f"<p>{clean}</p>")
    return "\n".join(out)

def make_report_pdf(title, md_text, out_pdf_path):
    os.makedirs(os.path.dirname(out_pdf_path), exist_ok=True)
    html_path = out_pdf_path.replace(".pdf", ".html")
    body_html = md_to_html_body(md_text)
    full_html = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><style>
@page {{ size: A4; margin: 16mm 20mm; }}
body {{ font-family: 'Malgun Gothic', '맑은 고딕', sans-serif; font-size: 11pt; line-height: 1.65; color: #1e293b; }}
.banner {{ background: #eff6ff; border-top: 3px solid #1e3a8a; border-bottom: 3px solid #1e3a8a; padding: 14px 18px; text-align: center; margin-bottom: 18px; }}
h1 {{ font-size: 18pt; color: #0f172a; margin: 0; }}
h2 {{ font-size: 13.5pt; color: #1e3a8a; margin: 18px 0 8px 0; }}
p {{ margin: 0 0 6px 0; }}
p.lv1 {{ padding-left: 18px; text-indent: -14px; font-weight: 600; }}
p.lv2 {{ padding-left: 32px; text-indent: -12px; }}
p.lv3 {{ padding-left: 44px; text-indent: -12px; font-size: 10pt; color: #475569; }}
table {{ width: 100%; border-collapse: collapse; margin: 10px 0 14px 0; font-size: 10pt; }}
th {{ background: #e2e8f0; color: #0f172a; padding: 7px 9px; border: 1px solid #94a3b8; text-align: center; }}
td {{ border: 1px solid #cbd5e1; padding: 7px 9px; vertical-align: top; }}
</style></head><body>
<div class="banner"><h1>{escape(title)}</h1></div>
{body_html}
</body></html>"""
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(full_html)

    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    edge = next((p for p in edge_paths if os.path.exists(p)), None)
    if not edge:
        return False
    subprocess.run([edge, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={os.path.abspath(out_pdf_path)}", os.path.abspath(html_path)], check=True)
    return os.path.exists(os.path.abspath(out_pdf_path))

def _make_p(text, para_pr, char_pr, pid):
    p = etree.Element(f"{{{HP_NS}}}p", id=str(pid), paraPrIDRef=str(para_pr), styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")
    run = etree.SubElement(p, f"{{{HP_NS}}}run", charPrIDRef=str(char_pr))
    t = etree.SubElement(run, f"{{{HP_NS}}}t")
    t.text = text
    return p

def _make_cbnu_table(rows, pid):
    total_w = 47321
    row_cnt = len(rows)
    col_cnt = max(len(r) for r in rows)
    # 첫 열은 좁게(22%), 나머지는 균등 배분
    if col_cnt == 1:
        col_widths = [total_w]
    elif col_cnt == 2:
        col_widths = [int(total_w * 0.25), total_w - int(total_w * 0.25)]
    else:
        first_w = int(total_w * 0.18)
        rem_w = (total_w - first_w) // (col_cnt - 1)
        col_widths = [first_w] + [rem_w] * (col_cnt - 2) + [total_w - first_w - rem_w * (col_cnt - 2)]

    row_h = 2200
    outer_p = etree.Element(f"{{{HP_NS}}}p", id=str(pid), paraPrIDRef="49", styleIDRef="0", pageBreak="0", columnBreak="0", merged="0")
    outer_run = etree.SubElement(outer_p, f"{{{HP_NS}}}run", charPrIDRef="43")
    tbl = etree.SubElement(
        outer_run, f"{{{HP_NS}}}tbl",
        id=str(1254670000 + pid), zOrder="19", numberingType="TABLE",
        textWrap="TOP_AND_BOTTOM", textFlow="BOTH_SIDES", lock="0",
        dropcapstyle="None", pageBreak="CELL", repeatHeader="1",
        rowCnt=str(row_cnt), colCnt=str(col_cnt), cellSpacing="0",
        borderFillIDRef="3", noAdjust="0"
    )
    etree.SubElement(tbl, f"{{{HP_NS}}}sz", width=str(total_w), widthRelTo="ABSOLUTE", height=str(row_h * row_cnt), heightRelTo="ABSOLUTE", protect="0")
    etree.SubElement(tbl, f"{{{HP_NS}}}pos", treatAsChar="1", affectLSpacing="0", flowWithText="1", allowOverlap="0", holdAnchorAndSO="0", vertRelTo="PARA", horzRelTo="PARA", vertAlign="TOP", horzAlign="LEFT", vertOffset="0", horzOffset="0")
    etree.SubElement(tbl, f"{{{HP_NS}}}outMargin", left="0", right="0", top="0", bottom="0")
    etree.SubElement(tbl, f"{{{HP_NS}}}inMargin", left="510", right="510", top="141", bottom="141")

    for r_i, row in enumerate(rows):
        tr = etree.SubElement(tbl, f"{{{HP_NS}}}tr")
        for c_i in range(col_cnt):
            raw_cell = row[c_i] if c_i < len(row) else ""
            txt = re.sub(r"</?u>", "", re.sub(r"<br\s*/?>", "\n", re.sub(r"\*\*(.*?)\*\*", r"\1", raw_cell)))
            if r_i == 0:
                bf = "23" if c_i == 0 else ("25" if c_i == col_cnt - 1 else "24")
                p_pr, c_pr = "17", "45"
            else:
                bf = "12" if c_i == 0 else ("10" if c_i == col_cnt - 1 else "11")
                p_pr, c_pr = ("17" if c_i == 0 else "26"), "36"

            tc = etree.SubElement(tr, f"{{{HP_NS}}}tc", name="", header="0", hasMargin="0", protect="0", editable="0", dirty="0", borderFillIDRef=bf)
            sub = etree.SubElement(tc, f"{{{HP_NS}}}subList", id="", textDirection="HORIZONTAL", lineWrap="BREAK", vertAlign="CENTER", linkListIDRef="0", linkListNextIDRef="0", textWidth="0", textHeight="0", hasTextRef="0", hasNumRef="0")
            for ln_i, ln in enumerate(txt.splitlines() or [""]):
                sub.append(_make_p(ln, p_pr, c_pr, pid * 100 + r_i * 10 + c_i + ln_i))
            etree.SubElement(tc, f"{{{HP_NS}}}cellAddr", colAddr=str(c_i), rowAddr=str(r_i))
            etree.SubElement(tc, f"{{{HP_NS}}}cellSpan", colSpan="1", rowSpan="1")
            etree.SubElement(tc, f"{{{HP_NS}}}cellSz", width=str(col_widths[c_i]), height=str(row_h))
            etree.SubElement(tc, f"{{{HP_NS}}}cellMargin", left="510", right="510", top="141", bottom="141")
    return outer_p

def make_report_hwpx(title, md_text, out_hwpx_path):
    os.makedirs(os.path.dirname(out_hwpx_path), exist_ok=True)
    tpl = "template.hwpx"

    if os.path.exists(tpl) and "신·구조문대비표" not in title:
        with zipfile.ZipFile(tpl, "r") as zin:
            root = etree.fromstring(zin.read("Contents/section0.xml"))
            children = list(root)

            c0 = children[0]
            t_nodes = [el for el in c0.iter(f"{{{HP_NS}}}t") if el.text and el.text.strip() and el.text.strip() != "1"]
            if t_nodes:
                t_nodes[0].text = title
                for extra_t in t_nodes[1:]:
                    extra_t.text = ""

            for ch in children[1:]:
                root.remove(ch)

            pid = 100
            root.append(_make_p("", 25, 12, pid))
            pid += 1

            for kind, val in parse_blocks(md_text):
                if kind == "table":
                    root.append(_make_cbnu_table(val, pid))
                    pid += 1
                    continue

                clean = re.sub(r"\*\*(.*?)\*\*", r"\1", val).lstrip("# ").strip()
                if clean.startswith("□"):
                    root.append(_make_p(clean, 35, 12, pid))
                elif clean.startswith(("○", "◦")):
                    root.append(_make_p(" " + clean, 48, 66, pid))
                elif clean.startswith("-"):
                    root.append(_make_p("  " + clean, 19, 7, pid))
                elif clean.startswith("*"):
                    root.append(_make_p("    " + clean, 37, 61, pid))
                elif clean.startswith("※"):
                    root.append(_make_p(clean, 50, 79, pid))
                else:
                    root.append(_make_p(" " + clean, 48, 66, pid))
                pid += 1

            new_sec_bytes = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            with zipfile.ZipFile(out_hwpx_path, "w", zipfile.ZIP_DEFLATED) as zout:
                for item in zin.infolist():
                    if item.filename == "Contents/section0.xml":
                        zout.writestr(item, new_sec_bytes)
                    elif item.filename == "mimetype":
                        zout.writestr(item, zin.read(item.filename), compress_type=zipfile.ZIP_STORED)
                    else:
                        zout.writestr(item, zin.read(item.filename))
        return out_hwpx_path

    doc = HwpxDocument.new()
    t_p = doc.add_paragraph(title)
    t_p.alignment = "CENTER"
    if t_p.runs:
        t_p.runs[-1].bold = True
        t_p.runs[-1].size = 16
    for kind, val in parse_blocks(md_text):
        if kind == "table":
            cols = max(len(r) for r in val)
            tbl = doc.add_table(len(val), cols)
            for r_i, row in enumerate(val):
                for c_i, cell_text in enumerate(row):
                    if c_i < cols:
                        txt = re.sub(r"</?u>", "", re.sub(r"<br\s*/?>", "\n", re.sub(r"\*\*(.*?)\*\*", r"\1", cell_text)))
                        tbl.cell(r_i, c_i).text = txt
                        for cp in tbl.cell(r_i, c_i).paragraphs:
                            cp.alignment = "CENTER" if r_i == 0 else "LEFT"
                            if cp.runs:
                                cp.runs[-1].bold = (r_i == 0)
                                cp.runs[-1].size = 10
            doc.add_paragraph("").alignment = "LEFT"
        else:
            p = doc.add_paragraph(re.sub(r"\*\*(.*?)\*\*", r"\1", val).lstrip("# ").strip())
            p.alignment = "LEFT"
    doc.save(out_hwpx_path)
    return out_hwpx_path

def make_rule_hwpx_bytes(title, full_text):
    import io
    doc = HwpxDocument.new()
    t_p = doc.add_paragraph(title)
    t_p.alignment = "CENTER"
    if t_p.runs:
        t_p.runs[-1].bold = True
        t_p.runs[-1].size = 15
    doc.add_paragraph("").alignment = "LEFT"
    for line in full_text.splitlines():
        s = line.strip()
        if not s:
            continue
        p = doc.add_paragraph(s)
        p.alignment = "LEFT"
        if p.runs:
            p.runs[-1].bold = bool(re.match(r"^(제\d+장|제\d+조)", s))
            p.runs[-1].size = 10.5
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
