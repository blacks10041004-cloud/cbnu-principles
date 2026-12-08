import os, zipfile
from urllib.parse import quote
import streamlit as st

st.set_page_config(page_title="충북대학교 운영원칙이", layout="wide")
import glob as _g
if not _g.glob("data/regulations/*.txt") and os.path.exists("regulations.zip"):
    os.makedirs("data/regulations", exist_ok=True)
    with zipfile.ZipFile("regulations.zip") as zf:
        for m in zf.infolist():
            if m.filename.endswith(".txt") and not m.is_dir():
                with open(os.path.join("data/regulations", os.path.basename(m.filename)), "wb") as f:
                    f.write(zf.read(m.filename))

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

st.markdown("""<style>
.cbnu-banner {
    background: linear-gradient(135deg, #003876 0%, #1d4ed8 100%);
    padding: 1.35rem 1.75rem;
    border-radius: 12px;
    color: #ffffff;
    margin-bottom: 1.2rem;
    box-shadow: 0 4px 14px rgba(0, 56, 118, 0.18);
}
.cbnu-banner h1 {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 700;
    color: #ffffff;
    line-height: 1.3;
}
.cbnu-banner p {
    margin: 0.4rem 0 0 0;
    font-size: 0.95rem;
    color: #dbeafe;
}
</style>
<div class="cbnu-banner">
    <h1>🎓 충북대학교 운영원칙이</h1>
    <p>충북대학교 학칙·규정·지침 AI 비서 · 매주 월요일 09:00 자동 최신화</p>
</div>""", unsafe_allow_html=True)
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


@st.dialog('Gemini API 키 발급 및 입력 안내')
def show_api_guide():
 st.markdown("""**1단계: Google AI Studio 접속**
- [Google AI Studio API 키 페이지](https://aistudio.google.com/app/api-keys)에 접속해 Google 계정으로 로그인합니다.

**2단계: API 키 생성**
- 오른쪽 위 API 키 만들기 버튼을 누르고 프로젝트를 선택해 키를 생성합니다.

**3단계: 앱에 입력**
- 생성된 키(AIza로 시작)를 복사해 왼쪽 사이드바의 내 Gemini API 키 입력칸에 붙여넣으면 즉시 본인 키로 동작합니다.
- 비워두면 기본 공용 키가 사용됩니다.""")

@st.dialog('충북대학교 운영원칙이 사용 가이드')
def show_user_guide():
 st.markdown("""**1. 규정 챗봇**
- 규정 이름을 몰라도 궁금한 내용을 자연어로 질문하면 충북대 학칙·규정·지침 692건을 검색해 근거 조문과 함께 답변합니다.

**2. 보고서 작성**
- 주제·배경·필요성과 참고 파일을 입력하면 충북대 공문서 개조식 스타일의 보고서를 작성하고 PDF·HWPX 파일로 내려받을 수 있습니다.

**3. 규정 개정 자동화**
- 규정명과 개정 요청 내용을 입력하면 신·구조문대비표가 포함된 HWPX 파일을 생성합니다.

**4. 자동 업데이트 및 사용량**
- 매주 월요일 09:00에 규정을 자동 최신화하며, 사이드바에서 오늘 API 호출량과 최근 7일 추이를 확인할 수 있습니다.""")

with st.sidebar:
 st.divider()
 st.markdown('### 🔑 API 키 및 안내')
 uk=st.text_input('내 Gemini API 키 (선택)',type='password',placeholder='비워두면 기본 공용 키 사용',key='user_api_key_input')
 import os as _os
 _os.environ['USER_GEMINI_API_KEY']=uk.strip() if uk else ''
 c1,c2=st.columns(2)
 if c1.button('🔑 API 키 안내',use_container_width=True):show_api_guide()
 if c2.button('📖 사용 가이드',use_container_width=True):show_user_guide()

with st.sidebar:
 st.divider()
 st.markdown('### 📊 API 사용량 모니터')
 try:
  from rag_engine import get_usage_stats
  ut,uh=get_usage_stats(7)
  c=ut.get('calls',0)
  st.progress(min(c/1000,1.0),text=f'오늘 호출: {c} / 1,000회')
  st.caption(f"오늘 토큰: 입력 {ut.get('prompt_tokens',0):,} / 출력 {ut.get('output_tokens',0):,}")
  if any(uh.values()):
   st.caption('최근 7일 호출 추이')
   st.bar_chart(uh,height=140)
  else:st.caption('아직 기록된 사용량이 없습니다.')
 except Exception as e:st.caption(f'Usage error: {e}')
 st.link_button('AI Studio 공식 사용량 보기','https://aistudio.google.com/usage',use_container_width=True)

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



