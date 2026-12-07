import os, zipfile
from urllib.parse import quote
import streamlit as st

st.set_page_config(page_title="충북대학교 운영원칙이", layout="wide")
if not os.path.exists("data/regulations") and os.path.exists("regulations.zip"):
    with zipfile.ZipFile("regulations.zip") as zf:
        zf.extractall("data")

if "GEMINI_API_KEY" in st.secrets:
    os.environ["GEMINI_API_KEY"] = st.secrets["GEMINI_API_KEY"]
    os.environ["GOOGLE_GENAI_HTTP_CLIENT"] = "httpx"

if "APP_PASSWORD" in st.secrets and not st.session_state.get("auth_ok"):
    pw = st.text_input("접속 비밀번호를 입력하세요", type="password")
    if pw == st.secrets["APP_PASSWORD"]:
        st.session_state["auth_ok"] = True
        st.rerun()
    elif pw:
        st.error("비밀번호가 올바르지 않습니다.")
    st.stop()

from crawler import fetch_all_cbnu_regulations, extract_file_text
from rag_engine import ask_chatbot, draft_report, draft_revision, update_vector_db
from scheduler import start_scheduler
from doc_exporter import make_report_pdf, make_report_hwpx, make_rule_hwpx_bytes

if os.name == "nt" and "scheduler_started" not in st.session_state:
    start_scheduler()
    st.session_state["scheduler_started"] = True

st.title("충북대학교 운영원칙이 (학칙·규정·지침 AI 비서)")
with st.sidebar:
    st.info("자동 업데이트: 매주 월요일 09:00")
    if st.button("지금 바로 규정집 최신화"):
        with st.status("충북대 규정집을 최신화하는 중...", expanded=True) as status:
            st.write("1단계: 규정집 내려받는 중...")
            changed = fetch_all_cbnu_regulations()
            st.write(f"2단계: AI 지식 창고 저장 중 ({len(changed)}건)...")
            if changed:
                update_vector_db(changed)
            status.update(label=f"완료! 최신 규정 {len(changed)}건 반영됨", state="complete")

tab1, tab2, tab3 = st.tabs(["규정 챗봇", "보고서 작성", "규정 개정 자동화"])
with tab1:
    q = st.text_input("궁금한 내용을 편하게 물어보세요 (규정 이름을 몰라도 됩니다)")
    if q:
        ans, ctx, docs = ask_chatbot(q)
        st.write(ans)

        all_laws = []
        for d in docs[:3]:
            for lw in d.get("laws", []):
                if lw not in all_laws:
                    all_laws.append(lw)
        if all_laws:
            st.subheader("연관 법령 (법률 · 시행령 · 시행규칙)")
            st.info(" · ".join(
                f"[{lw}](https://www.law.go.kr/법령/{quote(lw.replace(' ', ''))})" for lw in all_laws
            ))

        if docs:
            st.subheader("참고한 규정 · 지침 원문 다운로드")
            for i, d in enumerate(docs[:1]):
                col1, col2 = st.columns([3, 1])
                stem = os.path.splitext(d["fname"])[0]
                orig_match = None
                for ext in (".hwpx", ".hwp", ".pdf"):
                    cand = os.path.join("data", "originals", stem + ext)
                    if os.path.exists(cand):
                        orig_match = (cand, ext)
                        break
                with col1:
                    if orig_match:
                        cand, ext = orig_match
                        with open(cand, "rb") as f:
                            st.download_button(label=f"원본 파일 다운로드: {d['title']} ({ext})", data=f.read(), file_name=f"{d['title']}{ext}", key=f"dl_{i}")
                    else:
                        st.download_button(label=f"원문 전체 다운로드: {d['title']} (.hwpx)", data=make_rule_hwpx_bytes(d["title"], d["full_text"]), file_name=f"{d['title']}.hwpx", mime="application/hwp+zip", key=f"dl_{i}")
                with col2:
                    if d["url"].startswith("http"):
                        st.link_button("공식 원문 보기", d["url"])
        with st.expander("AI가 발췌해 읽은 조문 구간 보기"):
            st.text(ctx)

with tab2:
    st.subheader("1단계: 보고서 작성 전 핵심 내용 입력")
    topic = st.text_input("보고서 주제 (예: 인문대학 학생징계 지침 정비 및 개선 검토)")
    background = st.text_area("검토배경 (예: 최근 AI 부정행위 등 새로운 사안 발생으로 절차 보완 필요)", height=80)
    necessity = st.text_area("필요성 (예: 징계 기준 구체화 및 방어권 보장 강화 필요)", height=80)
    extra = st.text_input("기타 강조할 사항이나 참고 의견 (선택)")
    uploaded_files = st.file_uploader(
        "참고 파일 업로드 (HWPX · PDF · HWP · TXT 가능, 여러 개 선택 가능)",
        type=["hwpx", "pdf", "hwp", "txt"],
        accept_multiple_files=True
    )

    if st.button("보고서 생성하기"):
        if not topic.strip():
            st.warning("보고서 주제를 먼저 입력해 주세요.")
        else:
            uploaded_parts = []
            for uf in (uploaded_files or []):
                raw = uf.read()
                txt = raw.decode("utf-8", "ignore") if uf.name.lower().endswith(".txt") else extract_file_text(raw)
                if txt.strip():
                    uploaded_parts.append(f"[파일: {uf.name}]\n{txt}")
            uploaded_text = "\n\n".join(uploaded_parts)

            with st.spinner("충북대 규정과 업로드 자료를 분석해 보고서를 작성 중입니다..."):
                report_md, r_docs = draft_report(topic, background, necessity, extra, uploaded_text)
                st.session_state["last_report_title"] = topic
                st.session_state["last_report_md"] = report_md
                r_laws = []
                for d in r_docs[:3]:
                    for lw in d.get("laws", []):
                        if lw not in r_laws:
                            r_laws.append(lw)
                st.session_state["last_report_laws"] = r_laws

                os.makedirs("data/reports", exist_ok=True)
                make_report_hwpx(topic, report_md, "data/reports/report.hwpx")
                st.session_state["last_pdf_ok"] = make_report_pdf(topic, report_md, "data/reports/report.pdf")

    if "last_report_md" in st.session_state:
        st.divider()
        st.subheader("2단계: 완성된 보고서 다운로드 및 미리보기")
        if st.session_state.get("last_report_laws"):
            st.info("연관 법령: " + " · ".join(
                f"[{lw}](https://www.law.go.kr/법령/{quote(lw.replace(' ', ''))})"
                for lw in st.session_state["last_report_laws"]
            ))
        c1, c2 = st.columns(2)
        with c1:
            if st.session_state.get("last_pdf_ok") and os.path.exists("data/reports/report.pdf"):
                with open("data/reports/report.pdf", "rb") as f:
                    st.download_button("PDF 보고서 다운로드 (.pdf)", f.read(), file_name="충북대_검토보고서.pdf", mime="application/pdf")
        with c2:
            if os.path.exists("data/reports/report.hwpx"):
                with open("data/reports/report.hwpx", "rb") as f:
                    st.download_button("HWPX 보고서 다운로드 (.hwpx)", f.read(), file_name="충북대_검토보고서.hwpx", mime="application/hwp+zip")
        st.markdown(st.session_state["last_report_md"])

with tab3:
    rule_name = st.text_input("개정할 규정명 (예: 도서관 규정)")
    req = st.text_area("어떻게 고치고 싶은지 적어주세요")
    if st.button("신·구조문대비표 생성"):
        if not rule_name.strip():
            st.warning("개정할 규정명을 먼저 입력해 주세요.")
        else:
            with st.spinner("신·구조문대비표를 작성하고 있습니다..."):
                rev_md = draft_revision(rule_name, req)
                st.session_state["last_rev_md"] = rev_md
                os.makedirs("data/reports", exist_ok=True)
                make_report_hwpx(f"{rule_name} 신·구조문대비표", rev_md, "data/reports/revision.hwpx")

    if "last_rev_md" in st.session_state:
        if os.path.exists("data/reports/revision.hwpx"):
            with open("data/reports/revision.hwpx", "rb") as f:
                st.download_button("신·구조문대비표 HWPX 다운로드 (.hwpx)", f.read(), file_name="신구조문대비표.hwpx", mime="application/hwp+zip")
        st.markdown(st.session_state["last_rev_md"], unsafe_allow_html=True)



