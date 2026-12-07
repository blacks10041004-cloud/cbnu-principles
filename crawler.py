import os, re, io, json, time, zlib, struct, hashlib, zipfile, requests, olefile
from urllib.parse import urljoin, unquote
from bs4 import BeautifulSoup
from lxml import etree
from pypdf import PdfReader
from hwpx import HwpxDocument

BASE_URL = "https://www.cbnu.ac.kr/regulation/index.do"
GUIDE_URL = "https://www.cbnu.ac.kr/regulation/selectBbsNttList.do?bbsNo=74&key=384&pageIndex={}"
DATA_DIR, ORIG_DIR, HASH_FILE = "data/regulations", "data/originals", "data/hashes.json"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.cbnu.ac.kr/"}
os.makedirs(DATA_DIR, exist_ok=True); os.makedirs(ORIG_DIR, exist_ok=True)

def safe_name(t): return re.sub(r'[\\/:*?"<>|\s]+', '_', t).strip('_')[:40]

def extract_hwp_text(b):
    ole = olefile.OleFileIO(io.BytesIO(b))
    comp = (ole.openstream("FileHeader").read()[36] & 1) == 1
    out = []
    for e in sorted(ole.listdir()):
        if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section"):
            d = zlib.decompress(ole.openstream(e).read(), -15) if comp else ole.openstream(e).read()
            pos = 0
            while pos + 4 <= len(d):
                rec = struct.unpack_from("<I", d, pos)[0]; tag, sz = rec & 0x3FF, (rec >> 20) & 0xFFF; pos += 4
                if sz == 0xFFF: sz = struct.unpack_from("<I", d, pos)[0]; pos += 4
                rd = d[pos:pos+sz]; pos += sz
                if tag == 67:
                    cs, i = [], 0
                    while i + 1 < len(rd):
                        c = struct.unpack_from("<H", rd, i)[0]
                        if c in (1,2,3,11,12,14,15,16,17,18,21,22,23): i += 16; continue
                        if c >= 32: cs.append(chr(c))
                        elif c in (10,13): cs.append("\n")
                        i += 2
                    ln = "".join(cs).strip()
                    if ln: out.append(ln)
    if not out and ole.exists("PrvText"): out.append(ole.openstream("PrvText").read().decode("utf-16le", "ignore"))
    return "\n".join(out)

def extract_file_text(b):
    if b[:4] == b"%PDF": return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(b)).pages)
    if b[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(b)) as zf:
            return "\n".join(BeautifulSoup(zf.read(n).decode("utf-8","ignore"),"html.parser").get_text(" ",strip=True) for n in sorted(zf.namelist()) if n.startswith("Contents/section") and n.endswith(".xml"))
    if b[:4] == b"\xd0\xcf\x11\xe0": return extract_hwp_text(b)
    return ""

def parse_law_xml_clean(xb):
    try:
        rt = etree.fromstring(xb); pts = []
        for tg in ("행정규칙명","법령명_한글","시행일자","발령번호"):
            el = rt.find(f".//{tg}")
            if el is not None and el.text and el.text.strip(): pts.append(el.text.strip())
        for el in rt.xpath(".//*[local-name()='조문내용' or local-name()='항내용' or local-name()='호내용' or local-name()='부칙내용']"):
            if el.text and el.text.strip(): pts.append(el.text.strip())
        if len(pts) > 2: return "\n".join(pts)
    except Exception: pass
    return "\n".join(l.strip() for l in re.sub(r"<[^>]+>", "\n", xb.decode("utf-8","ignore")).splitlines() if l.strip())

def save_clean_hwpx(title, body, out_path):
    doc = HwpxDocument.new(); tp = doc.add_paragraph(title); tp.alignment = "CENTER"
    if tp.runs: tp.runs[-1].bold, tp.runs[-1].size = True, 15
    doc.add_paragraph("").alignment = "LEFT"
    for ln in body.splitlines():
        s = ln.strip()
        if not s: continue
        p = doc.add_paragraph(s); p.alignment = "LEFT"
        if p.runs: p.runs[-1].bold, p.runs[-1].size = bool(re.match(r"^(제\d+장|제\d+조|부\s*칙)", s)), 10.5
    doc.save(out_path)

def detect_ext(b, disp):
    if disp:
        m = re.search(r"filename\*?=([^;]+)", disp, re.I)
        if m:
            ext = os.path.splitext(unquote(m.group(1).strip().strip('"').replace("UTF-8''","")))[1].lower()
            if ext in (".hwp",".hwpx",".pdf"): return ext
    return ".pdf" if b[:4]==b"%PDF" else (".hwpx" if b[:2]==b"PK" else (".hwp" if b[:4]==b"\xd0\xcf\x11\xe0" else ".hwpx"))

def save_if_changed(kid, fn, content, old_h, new_h, chg):
    content = content.encode("utf-8","ignore").decode("utf-8")
    h = hashlib.md5(content.encode("utf-8")).hexdigest(); new_h[kid] = h
    if old_h.get(kid) != h:
        p = os.path.join(DATA_DIR, fn); open(p,"w",encoding="utf-8").write(content); chg.append(p); return True
    return False

def fetch_all_cbnu_regulations():
    old_h = json.load(open(HASH_FILE,encoding="utf-8")) if os.path.exists(HASH_FILE) else {}
    new_h, chg = {}, []
    s0 = BeautifulSoup(requests.get(BASE_URL,headers=HEADERS,timeout=15).content,"html.parser")
    tg = {urljoin("https://www.cbnu.ac.kr",a["href"]):a.get_text(strip=True) for a in s0.select("a") if "selectLawData.do" in (a.get("href") or "") and a.get_text(strip=True)}
    for idx,(u,t) in enumerate(tg.items(),1):
        try:
            pg = BeautifulSoup(requests.get(u,headers=HEADERS,timeout=15).content,"html.parser")
            ifr = pg.select_one("iframe[src*='law.go.kr']")
            body = parse_law_xml_clean(requests.get(ifr["src"].replace("type=HTML","type=XML"),headers=HEADERS,timeout=15).content) if (ifr and ifr.get("src")) else (pg.select_one("#container") or pg.body).get_text("\n",strip=True)
            st = f"{idx:03d}_{safe_name(t)}"
            c = save_if_changed(u, f"{st}.txt", f"규정명: {t}\n출처: {u}\n\n{body}", old_h, new_h, chg)
            op = os.path.join(ORIG_DIR, f"{st}.hwpx")
            if c or not os.path.exists(op): save_clean_hwpx(t, body, op)
            if idx % 50 == 0 or idx == len(tg): print(f"[학칙·규정 {idx}/{len(tg)}] HWPX 저장 완료")
            time.sleep(0.02)
        except Exception as e: print(f"건너뜀({t}): {e}")
    seen, gcnt = set(), 0
    for pi in range(1, 50):
        gs = BeautifulSoup(requests.get(GUIDE_URL.format(pi),headers=HEADERS,timeout=15).content,"html.parser")
        lks = [a for a in gs.select("tbody a") if "selectBbsNttView.do" in (a.get("href") or "")]
        nw = 0
        for a in lks:
            vu = urljoin("https://www.cbnu.ac.kr/regulation/", a["href"])
            if vu in seen: continue
            seen.add(vu); nw += 1; t = a.get_text(strip=True)
            try:
                vs = BeautifulSoup(requests.get(vu,headers=HEADERS,timeout=15).content,"html.parser")
                dl = vs.select_one("a[href*='downloadBbsFile.do']")
                ft, rb, ext = "", None, ".hwpx"
                if dl:
                    fr = requests.get(urljoin("https://www.cbnu.ac.kr/regulation/", dl["href"]), headers=HEADERS, timeout=20)
                    rb = fr.content; ext = detect_ext(rb, fr.headers.get("Content-Disposition","")); ft = extract_file_text(rb)
                for x in vs.select("header,nav,footer,aside,script,style"): x.decompose()
                vt = (vs.select_one(".bbs_view,#container") or vs.body).get_text("\n",strip=True)
                gcnt += 1; st = f"guide_{gcnt:03d}_{safe_name(t)}"
                save_if_changed(vu, f"{st}.txt", f"지침명: {t}\n출처: {vu}\n\n{ft or vt}", old_h, new_h, chg)
                if rb: open(os.path.join(ORIG_DIR, f"{st}{ext}"),"wb").write(rb)
                time.sleep(0.03)
            except Exception as e: print(f"지침 건너뜀({t}): {e}")
        print(f"[지침 {pi}페이지] 누적 {gcnt}건 원본 저장 중...")
        if nw == 0: break
    json.dump(new_h, open(HASH_FILE,"w",encoding="utf-8"), ensure_ascii=False, indent=2)
    return chg

if __name__ == "__main__":
    print("원본 파일 포함 최신화 완료:", len(fetch_all_cbnu_regulations()), "건")