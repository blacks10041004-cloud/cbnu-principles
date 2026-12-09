import os, re, glob
from urllib.parse import quote
from google import genai

ai_client = None


def update_vector_db(file_paths):
    return len(file_paths)

def extract_keywords(query):
 ws=re.findall(r"[가-힣a-zA-Z0-9]{2,}",query)
 st=("하려면","하면","하고","인가요","인가","인지","에서","으로","어떻게","되나요","알려줘","무엇인가요","기준은","관련","있나요","은","는","이","가","을","를","의","에","로","도","만","와","과")
 kws=[]
 for w in ws:
  for s in st:
   if w.endswith(s) and len(w)>len(s)+1:w=w[:-len(s)]
  if len(w)>=2 and w not in kws:kws.append(w)
  if len(w)>=3:
   for i in range(0,len(w)-1,2):
    if len(w[i:i+2])==2 and w[i:i+2] not in kws:kws.append(w[i:i+2])
 return kws or ([query.strip()] if query.strip() else [])

def extract_related_laws(text):
    patterns = [
        r"「([가-힣0-9\s·]{2,35}?(?:법률|법|시행령|시행규칙|설치령))」",
        r"([가-힣]{2,20}(?:법|시행령|시행규칙))(?=\s*(?:제\d+조|에\s|의\s|과\s|및\s))",
    ]
    noise = ("방법", "적법", "위법", "불법", "합법", "수법", "충북대", "규정", "지침", "학칙")
    found = []
    for pat in patterns:
        for m in re.finditer(pat, text):
            name = re.sub(r"\s+", " ", m.group(1)).strip()
            if len(name) < 3 or any(n in name for n in noise):
                continue
            if name not in found:
                found.append(name)
    return found[:12]

def search_rules_detailed(query, n=4):
    files = glob.glob("data/regulations/*.txt")
    if not files:
        return "아직 수집된 규정이 없습니다.", []
    keywords = extract_keywords(query)
    scored = []
    for fpath in files:
        text = open(fpath, encoding="utf-8").read()
        lines = text.splitlines()
        first_line = lines[0] if len(lines) > 0 else ""
        second_line = lines[1] if len(lines) > 1 else ""
        title = first_line.replace("규정명:", "").replace("지침명:", "").strip()
        url = second_line.replace("출처:", "").strip()
        score, best_pos = 0, 0
        for kw in keywords:
            weight = 3 if len(kw) >= 3 else 1
            if kw in first_line:
                score += 8 * weight
            cnt = text.count(kw)
            if cnt > 0:
                score += min(cnt, 5) * weight
                if best_pos == 0:
                    p=text.find(kw,len(first_line))
                    if p!=-1:best_pos=p
        if "충북대학교 학칙" in first_line and score>0:score+=6
        if score > 0:
            start = max(0, best_pos - 700)
            snippet = first_line + "\n" + text[start:start + 2600]
            laws = extract_related_laws(text)
            scored.append((score, snippet, {
                "title": title, "url": url, "full_text": text,
                "fname": os.path.basename(fpath), "laws": laws
            }))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return "질문과 일치하는 규정을 찾지 못했습니다.", []
    top = scored[:n]
    return "\n\n---\n\n".join(s[1] for s in top), [s[2] for s in top]

def search_rules(query, n=4):
    ctx, _ = search_rules_detailed(query, n=n)
    return ctx

def log_usage(resp):
 import json,os,datetime
 os.makedirs('data',exist_ok=True)
 p='data/api_usage.json'
 try:d=json.load(open(p,encoding='utf-8'))
 except:d={}
 t=datetime.date.today().isoformat()
 rec=d.get(t,{'calls':0,'prompt_tokens':0,'output_tokens':0})
 rec['calls']+=1
 um=getattr(resp,'usage_metadata',None)
 if um:
  rec['prompt_tokens']+=int(getattr(um,'prompt_token_count',0) or 0)
  rec['output_tokens']+=int(getattr(um,'candidates_token_count',0) or 0)
 d[t]=rec
 open(p,'w',encoding='utf-8').write(json.dumps(d,ensure_ascii=False,indent=2))

def get_usage_stats(days=7):
 import json,datetime
 try:d=json.load(open('data/api_usage.json',encoding='utf-8'))
 except:d={}
 td=datetime.date.today()
 tr=d.get(td.isoformat(),{'calls':0,'prompt_tokens':0,'output_tokens':0})
 h={(td-datetime.timedelta(days=i)).isoformat()[5:]:d.get((td-datetime.timedelta(days=i)).isoformat(),{}).get('calls',0) for i in range(days-1,-1,-1)}
 return tr,h

def get_active_client():
 import os
 from google import genai
 uk=os.environ.get('USER_GEMINI_API_KEY','').strip()
 if uk:return genai.Client(api_key=uk)
 if ai_client:return ai_client
 k=os.environ.get('GEMINI_API_KEY','').strip()
 if not k:
  try:import streamlit as st;k=str(st.secrets.get('GEMINI_API_KEY','')).strip()
  except:k=''
 if k:return genai.Client(api_key=k)
 raise RuntimeError('GEMINI_API_KEY missing')
 k=os.environ.get('GEMINI_API_KEY','').strip()
 if not k:
  try:import streamlit as st;k=str(st.secrets.get('GEMINI_API_KEY','')).strip()
  except:k=''
 if k:return genai.Client(api_key=k)
 raise RuntimeError('GEMINI_API_KEY missing')
 k=os.environ.get('GEMINI_API_KEY','').strip()
 if not k:
  try:import streamlit as st;k=str(st.secrets.get('GEMINI_API_KEY','')).strip()
  except:k=''
 if k:return genai.Client(api_key=k)
 raise RuntimeError('GEMINI_API_KEY missing')

def ask_ai(prompt):
    import time
    client = get_active_client()
    last_err = None
    for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"):
        for _ in range(2):
            try:
                resp = client.models.generate_content(model=m, contents=prompt)
                log_usage(resp)
                return resp.text
            except Exception as e:
                last_err = e
                if any(k in str(e) for k in ("503", "429", "UNAVAILABLE")):
                    time.sleep(1.5)
                    continue
                break
    return f"⚠️ 현재 AI 서버가 일시적으로 혼잡합니다. 잠시 후 다시 시도해 주세요. ({last_err})"

def clean_report_text(text):
    text = re.sub(r"([IⅠⅡⅢⅣⅤ]+)\s*\.{2,}", r"\1.", text)
    text = re.sub(r"(\d+)\s*\.{2,}", r"\1.", text)
    text = text.replace("||", "|\n|")
    lines = [ln for ln in text.splitlines() if ln.strip() not in ("---", "***", "___")]
    return "\n".join(lines)

def ask_chatbot(question):
    context, docs = search_rules_detailed(question, n=5)
    ans = ask_ai(f"충북대학교 규정 근거만 사용해 어느 규정 제몇 조인지와 기준을 정확히 답하세요.\n\n[참고 규정]\n{context}\n\n[질문]\n{question}")
    return ans, context, docs

def draft_report(topic, background="", necessity="", extra="", uploaded_text=""):
    context, docs = search_rules_detailed(f"{topic} {background} {necessity}", n=5)
    prompt = (
        "충북대학교 공식 발송용 보고서(개조식 공문서) 형식으로 작성하세요. 인사말 없이 바로 '□ 추진배경'부터 시작하고 '---' 구분선은 절대 쓰지 마세요.\n"
        "반드시 아래 기호와 문체를 엄격히 지키세요:\n"
        "- 대제목: '□ 추진배경', '□ 현황 및 관련 규정', '□ 세부 대응(개선) 방안', '□ 향후 일정'\n"
        "- 중항목: ' ○ 핵심 내용' (명사형 종결: ~발생, ~필요, ~추진 등)\n"
        "- 세부항목: '  - (항목명) 구체 내용'\n"
        "- 보충설명/출처: '   * 세부 예시' 또는 '   ※ 참고/주의사항'\n"
        "- 핵심 비교나 사례·일정은 반드시 앞뒤 빈 줄을 두고 마크다운 표(| 열1 | 열2 |)로 작성\n"
        f"[보고서 제목] {topic}\n"
        f"[추진배경] {background or '규정 현행화 및 체계적 대응 필요'}\n"
        f"[필요성] {necessity or '공정하고 신뢰받는 학사·행정 운영 체계 확립'}\n"
        f"[추가 요청] {extra or '없음'}\n\n"
    )
    if uploaded_text:
        prompt += f"[업로드한 참고 파일]\n{uploaded_text[:12000]}\n\n"
    prompt += f"[충북대 참고 규정]\n{context}"
    return clean_report_text(ask_ai(prompt)), docs

def draft_revision(rule_name, request_text):
    context = search_rules(rule_name, n=3)
    return re.sub(r"</?ins>", lambda m: "<u>" if m.group(0)=="<ins>" else "</u>", ask_ai(f"현행 / 개정(안) / 비고 3열 마크다운 표로 신·구조문대비표와 개정 사유를 작성하세요. HTML 태그는 <br>과 <u>만 사용하세요.\n\n[참고 규정]\n{context}\n\n[규정명]\n{rule_name}\n[개정 요청]\n{request_text}"))


