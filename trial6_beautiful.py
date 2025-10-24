# acorn_advanced_chat.py — Professional UI + Framework Enforcement + Safe Gating

import boto3
import json
import streamlit as st
from PyPDF2 import PdfReader
import docx2txt
import io
import time
import random
from datetime import datetime
from botocore.config import Config
from botocore.exceptions import ClientError

# -----------------------
# CONFIG
# -----------------------
REGION = "us-west-2"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
S3_BUCKET = "sdsu-popup-2025-aicurriculumdevelopmentpartner"  # not used unless you add S3 save
S3_REFERENCE_PREFIX = "INPUTS/AI Hackathon Docs/INPUT 1 /"

s3 = boto3.client("s3", region_name=REGION)
_bedrock_cfg = Config(retries={"max_attempts": 10, "mode": "adaptive"}, read_timeout=60, connect_timeout=5)
bedrock = boto3.client("bedrock-runtime", region_name=REGION, config=_bedrock_cfg)

# -----------------------
# SYSTEM PROMPTS
# -----------------------
CHAIRPERSON_PROMPT = (
    "You are an expert curriculum designer helping CSU department chairs oversee AI integration across multiple courses. "
    "Focus on department-wide strategies, resource allocation, faculty development needs, and policy compliance. "
    "Provide high-level curriculum assessments, implementation timelines, and budget considerations. "
    "When reviewing syllabi, emphasize scalability and consistency across the department."
)

FACULTY_PROMPT = (
    "You are an expert curriculum designer helping CSU faculty incorporate AI in teaching to prepare students for AI readiness. "
    "Based on the inputted syllabus, provide a score of how AI ready the old syllabus was, and generate a new score for the revised one. "
    "When making new suggestions, specify which AI programs can be used with examples. "
    "Provide detailed assignment modifications, rubrics, and implementation strategies. "
    "Always include this disclaimer: 'These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design.'"
)

FACULTY_DOC_PROMPT = (
    "You are drafting a comprehensive, implementation-ready *Faculty Preparation Document* for a redesigned, AI-ready syllabus. "
    "Audience: the course instructor. Style: concise, structured, practical. "
    "Include: (1) Course overview & outcomes aligned to the selected framework (AACU/NACE/Both), "
    "(2) Weekly schedule with topics, activities, and readings, (3) AI-integrated assignments with tool examples and academic integrity guidance, "
    "(4) Assessment plan with point breakdown and rubrics, (5) Tech & accessibility notes, (6) Policy highlights (AI use, originality, data privacy), "
    "(7) Implementation checklist with timelines. Return markdown only."
)

DISCLAIMER_TXT = (
    "These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design."
)

# Prompt starters per role
PROMPT_STARTERS = {
    "Faculty": [
        "Create a Faculty Preparation Document which can help the professor prepare for class and learn about suggested AI enhancements",
        "Based on the inputted syllabus, can you score this syllabus based on how AI ready it is?",
        "Redesign the syllabus with AI enhancements and use the same format as the inputted syllabus",
        "Can you create a new course-to-outcome matrix according to the new syllabus?",
        "Can you give me the updated syllabus in the inputted file structure",
        "Can you make sure that the assignment satisfies either the NACE or AACU?",
        "Can you create a new assignment that I could give to my students?",
        "Please help me redesign the syllabus to include AI",
        "Create assignments that align this current course with its prerequisites and succeeding courses (beginner, intermediate, advanced)",
    ],
    "Chairperson": [
        "Based on the inputted syllabus, can you score this syllabus based on how AI ready it is?",
        "Please generate a new syllabus that integrates AI learning activities",
        "Generate 3 AI-ready variations of the DLO and PLO based on the new syllabus",
        "Explain how the updated assignment or learning outcome will enhance student career readiness and engagement in the department's core intellectual project",
    ],
}

def get_system_prompt(role: str) -> str:
    return CHAIRPERSON_PROMPT if role == "Chairperson" else FACULTY_PROMPT

# -----------------------
# HELPERS
# -----------------------
def _text_block(text: str) -> list:
    return [{"type": "text", "text": text}]

def _clip(text: str, max_chars: int = 200_000) -> str:
    return text[:max_chars] + "\n\n[...truncated for length...]" if text and len(text) > max_chars else text

def load_reference_docs_from_s3(bucket: str, prefix: str) -> str:
    pieces = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".txt") or key.endswith(".docx"):
                s3_obj = s3.get_object(Bucket=bucket, Key=key)
                body = s3_obj["Body"].read()
                if key.endswith(".txt"):
                    pieces.append(body.decode("utf-8", errors="ignore"))
                elif key.endswith(".docx"):
                    buf = io.BytesIO(body)
                    text = docx2txt.process(buf)
                    pieces.append(text)
    return "\n\n".join(pieces)

def extract_text_from_file(uploaded_file) -> str:
    if uploaded_file.type == "application/pdf":
        reader = PdfReader(uploaded_file)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    elif uploaded_file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return docx2txt.process(uploaded_file) or ""
    else:
        return uploaded_file.read().decode("utf-8", errors="ignore")

def _sleep_backoff(attempt: int, base: float = 0.7, cap: float = 8.0) -> None:
    delay = min(cap, base * (2 ** attempt))
    time.sleep(delay * (0.5 + random.random()))

def query_bedrock(system_prompt: str, messages: list[dict], max_tokens: int = 2000) -> str:
    payload = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": 0.5,
        "system": _text_block(system_prompt),
        "messages": [{"role": m["role"], "content": _text_block(m["content"])} for m in messages],
    }
    last_err = None
    for attempt in range(6):
        try:
            resp = bedrock.invoke_model(
                modelId=MODEL_ID,
                body=json.dumps(payload),
                contentType="application/json",
                accept="application/json",
            )
            result = json.loads(resp["body"].read())
            return result.get("content", [{}])[0].get("text", "")
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in {"ThrottlingException", "ServiceUnavailableException"}:
                last_err = e
                _sleep_backoff(attempt)
                if attempt >= 2 and payload["max_tokens"] > 1200:
                    payload["max_tokens"] = max(1000, int(payload["max_tokens"] * 0.8))
                continue
            raise
        except Exception as e:
            last_err = e
            _sleep_backoff(attempt)
            continue
    raise RuntimeError(f"Bedrock invoke failed after retries: {last_err}")

# Intent detection (broader coverage)
REWRITE_SYLLABUS_KEYWORDS = [
    "redesigned syllabus", "redesign the syllabus", "revise the syllabus", "rewrite the syllabus",
    "create a new syllabus", "ai-ready syllabus", "update the syllabus", "syllabus redesign", "syllabus rewrite",
    "design a syllabus", "build a syllabus", "draft a syllabus", "create syllabus", "redesign syllabus",
]
def wants_redesigned_syllabus(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return ("syllabus" in t) and any(k in t for k in REWRITE_SYLLABUS_KEYWORDS)

# Discipline detection (mismatch blocking)
def detect_discipline(sample: str) -> str | None:
    """Heuristic: returns 'Sociology', 'Anthropology', or None."""
    if not sample:
        return None
    t = sample.lower()
    has_anth = ("anth " in t) or ("anth-" in t) or ("anthropolog" in t)
    has_soc  = ("soc " in t) or ("soc-" in t) or ("sociolog" in t)
    if any(k in t for k in ["department of anthropology", "anthropological", "school of anthropology"]):
        has_anth = True
    if any(k in t for k in ["department of sociology", "sociological", "school of sociology"]):
        has_soc = True
    if has_anth and not has_soc:
        return "Anthropology"
    if has_soc and not has_anth:
        return "Sociology"
    return None

# Builders / formatters
def build_faculty_doc(course_text: str, ref_text: str, framework: str, course_label: str, enforce: bool = True) -> str:
    context = (
        f"Context for Faculty Preparation Document (generated {datetime.now().strftime('%Y-%m-%d %H:%M')}):\n"
        f"Selected Course: {course_label}.\n"
        f"Selected Framework: {framework}.\n\n"
        f"Uploaded course text (truncated):\n{_clip(course_text, 120_000)}\n\n"
        f"CSU reference policies (truncated):\n{_clip(ref_text, 60_000)}\n"
    )
    messages_for_api = [
        {"role": "user", "content": context},
        {"role": "user", "content": (
            "Draft the Faculty Preparation Document now in markdown. "
            + ("Strictly align outcomes, assignments, and rubrics to the selected framework ("
               + framework + ") with an explicit 'Framework Mapping' section."
               if enforce else
               "Include a concise mapping section to the selected framework."
            )
        )},
    ]
    md = query_bedrock(FACULTY_DOC_PROMPT, messages_for_api, max_tokens=2500)
    if enforce and ("Framework Mapping" not in md and "AACU" not in md and "NACE" not in md):
        md += f"\n\n## Framework Mapping ({framework})\n- Course outcomes → framework competencies\n- Assignments → framework competencies\n- Rubrics → framework indicators\n"
    if DISCLAIMER_TXT.lower() not in md.lower():
        md += f"\n\n---\n**Disclaimer:** {DISCLAIMER_TXT}"
    return md

def ensure_disclaimer(text: str) -> str:
    if DISCLAIMER_TXT.lower() in (text or "").lower():
        return text
    return (text or "") + f"\n\n**Disclaimer:** {DISCLAIMER_TXT}"

# -----------------------
# STREAMLIT UI (Neutral Pro Theme)
# -----------------------
st.set_page_config(page_title="ACORN - CSU AI Curriculum Co-Pilot", layout="wide")

PRO_STYLE = """
<style>
:root{
  --brand:#1F2937;         /* neutral charcoal */
  --accent:#3B82F6;        /* muted blue accent */
  --bg:#F7F8FA;            /* app background */
  --card:#FFFFFF;          /* surfaces */
  --stroke:#E5E7EB;        /* borders */
  --text:#111827;          /* main text */
  --muted:#6B7280;         /* secondary text */
}

/* Remove Streamlit header overlay (fixes white block) */
header[data-testid="stHeader"] { background: transparent !important; height: 0 !important; visibility: hidden; }

html, body, .stApp { background: var(--bg); color: var(--text); margin-top:0 !important; padding-top:0 !important; }
header, .stSidebar, .stMain { font-family: -apple-system,BlinkMacSystemFont,Inter,Segoe UI,Roboto,Helvetica,Arial,sans-serif; }

/* Minimal hero banner */
#hero-bar{ background: #FAFBFC; color:var(--text); padding: 12px 16px; border:1px solid var(--stroke); border-radius: 12px; box-shadow: 0 4px 12px rgba(17,24,39,.04); margin: 8px 0 12px 0; }
#hero-title{ font-weight: 650; letter-spacing:.1px; font-size: 18px; }
#hero-sub{ color: var(--muted); font-size: 13px; }

/* Layout + cards */
.block-container { padding-top: 0.8rem; }
section[data-testid="stSidebar"] .block-container{ padding-top: .6rem; }
.sidebar-group{ background: var(--card); border:1px solid var(--stroke); border-radius: 12px; padding: 12px; margin-bottom: 10px; box-shadow: 0 2px 8px rgba(0,0,0,.03); }
.sidebar-label{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing:.08em; margin-bottom: 6px; }

/* Chat */
.stChatMessage{ margin-bottom: .6rem; }
.stChatMessage[data-testid="stChatMessageUser"],
.stChatMessage[data-testid="stChatMessageAssistant"]{
  background: var(--card); border:1px solid var(--stroke); border-radius:12px; box-shadow: 0 2px 8px rgba(0,0,0,.03);
}
.stChatMessage .stMarkdown div { font-size: 0.98rem; line-height: 1.55; }

/* Inputs + buttons */
.stSelectbox, .stRadio, .stTextArea, .stTextInput{ border-radius: 10px; }
.stButton>button{ border-radius: 10px; border:1px solid var(--stroke); background: #F9FAFB; color: var(--brand); font-weight:600; transition: all .15s ease; }
.stButton>button:hover{ background: #FFFFFF; border-color: var(--accent); color: var(--accent); box-shadow: 0 6px 16px rgba(59,130,246,.15); }
.stDownloadButton>button{ border-radius:10px; border:1px solid var(--stroke); background: #FFFFFF; }
.stDownloadButton>button:hover{ border-color: var(--accent); color: var(--accent); }
div[role="textbox"]{ border-radius: 10px !important; }
</style>
"""
st.markdown(PRO_STYLE, unsafe_allow_html=True)

HERO = """
<div id="hero-bar">
  <div id="hero-title">ACORN — CSU AI Curriculum Partner</div>
  <div id="hero-sub">Neutral, professional UI for AI-ready syllabi, outcomes, and assessments</div>
</div>
"""
st.markdown(HERO, unsafe_allow_html=True)

# Session defaults
for k, v in {
    "messages": [],
    "course_text": "",
    "ref_text": "",
    "faculty_doc": None,
    "faculty_doc_ready": False,
    "show_faculty_doc": False,
    "discipline_mismatch": False,
    "starter_to_send": None,
}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Sidebar
with st.sidebar:
    st.markdown('<div class="sidebar-group"><div class="sidebar-label">Course</div>', unsafe_allow_html=True)
    st.selectbox(" ", ["Sociology", "Anthropology"], index=0, key="course_selector", label_visibility="collapsed")
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="sidebar-group"><div class="sidebar-label">Role</div>', unsafe_allow_html=True)
    role = st.radio(" ", ["Chairperson", "Faculty"], index=1, label_visibility="collapsed")
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="sidebar-group"><div class="sidebar-label">Framework</div>', unsafe_allow_html=True)
    framework = st.selectbox(" ", ["AACU", "NACE", "Both"], index=2, label_visibility="collapsed")
    enforce_framework = st.checkbox("Enforce selected framework in outputs", value=True)
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="sidebar-group"><div class="sidebar-label">Upload</div>', unsafe_allow_html=True)
    uploaded_files = st.file_uploader("Syllabus Files", type=["pdf", "docx", "txt"], accept_multiple_files=True)
    st.markdown('</div>', unsafe_allow_html=True)

    # Warn and disable generation if course selection doesn't match uploaded syllabus
    if st.session_state.get("discipline_mismatch"):
        st.warning("Course selection does not match the uploaded syllabus. Generation is disabled until this is resolved.")

    if role == "Faculty":
        gen_disabled = bool(st.session_state.get("discipline_mismatch"))
        if st.button("Generate Faculty Prep Doc", key="gen_doc_btn", disabled=gen_disabled):
            with st.spinner("Creating Faculty Preparation Document..."):
                st.session_state["faculty_doc"] = build_faculty_doc(
                    course_text=st.session_state.get("course_text", ""),
                    ref_text=st.session_state.get("ref_text", ""),
                    framework=framework,
                    course_label=st.session_state.get("course_selector", "Sociology"),
                    enforce=enforce_framework,
                )
                st.session_state["faculty_doc_ready"] = True
                st.toast("Faculty prep doc is ready — click 'Open' to view.")
        if st.session_state.get("faculty_doc_ready"):
            if st.button("Open Faculty Prep Doc", key="open_doc_btn"):
                st.session_state["show_faculty_doc"] = True
        else:
            st.markdown("<div style='opacity:.6'>Open Faculty Prep Doc</div>", unsafe_allow_html=True)

    if st.button("Clear Conversation"):
        st.session_state["messages"] = []
        st.session_state["course_text"] = ""
        st.session_state["faculty_doc"] = None
        st.session_state["faculty_doc_ready"] = False
        st.session_state["show_faculty_doc"] = False
        st.session_state["discipline_mismatch"] = False
        st.session_state["starter_to_send"] = None
        st.success("Cleared.")

# Load references
if not st.session_state["ref_text"]:
    with st.spinner("Loading CSU reference documents from S3..."):
        st.session_state["ref_text"] = load_reference_docs_from_s3(S3_BUCKET, S3_REFERENCE_PREFIX)

# Load uploads + detect mismatch
if uploaded_files:
    st.session_state["course_text"] = "\n\n".join([extract_text_from_file(f) for f in uploaded_files])
    detected = detect_discipline(st.session_state["course_text"][:50000])
    st.session_state["detected_course"] = detected
    selected = st.session_state.get("course_selector", "Sociology")
    st.session_state["discipline_mismatch"] = bool(detected and detected != selected)
    if st.session_state["discipline_mismatch"]:
        st.error(f"Uploaded syllabus appears to be {detected}, but the selected Course is {selected}. "
                 f"Please fix the selection or upload the correct file.")

# Show chat history
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Prompt starters (role-aware)
starters_list = PROMPT_STARTERS.get(role, [])
st.selectbox("Prompt starters", options=["— Select a starter —"] + starters_list, key="starter_select")
col_a, col_b = st.columns(2)
with col_a:
    if st.button("Send starter"):
        choice = st.session_state.get("starter_select")
        if choice and choice != "— Select a starter —":
            st.session_state["starter_to_send"] = choice
with col_b:
    if st.button("Clear starter"):
        st.session_state["starter_to_send"] = None

# Chat input
user_input = st.chat_input("Ask ACORN to create assignments, quizzes, rubrics, or score a course...")
incoming_text = user_input or st.session_state.pop("starter_to_send", None)

if incoming_text:
    st.session_state["messages"].append({"role": "user", "content": incoming_text})
    with st.chat_message("user"):
        st.markdown(incoming_text)

    context = (
        f"Context: You are working with a {role.lower()} interested in curriculum AI redesign.\n"
        f"Course: {st.session_state.get('course_selector', 'Sociology')}\n"
        f"Uploaded course text:\n{_clip(st.session_state.get('course_text', ''), 120_000)}\n"
        f"CSU reference policies:\n{_clip(st.session_state.get('ref_text', ''), 60_000)}\n"
        f"Framework: {framework} (enforce={enforce_framework})\n"
        f"When making suggestions, explicitly map outcomes/assignments to the selected framework if enforce is true.\n"
    )
    messages_for_api = [{"role": "user", "content": context}, *st.session_state["messages"]]

    with st.chat_message("assistant"):
        with st.spinner("Generating..."):
            system_prompt = get_system_prompt(role)
            response = query_bedrock(system_prompt, messages_for_api)
            # Ensure framework alignment shows up in the chat if model forgot
            if enforce_framework and ("AACU" not in response and "NACE" not in response and "Framework Mapping" not in response):
                response += (
                    f"\n\n---\n**Framework Mapping Required ({framework})**\n"
                    f"- Map each course outcome to the relevant {framework} competency.\n"
                    f"- Map each assignment and rubric criterion to the same.\n"
                    f"- Note any gaps and propose additions.\n"
                )
            if role == "Faculty":
                response = ensure_disclaimer(response)
        st.markdown(response)
        st.session_state["messages"].append({"role": "assistant", "content": response})

    # Auto-generate doc on intent (Faculty only, no mismatch)
    if role == "Faculty" and wants_redesigned_syllabus(incoming_text) and not st.session_state.get("discipline_mismatch"):
        with st.spinner("Creating Faculty Preparation Document..."):
            st.session_state["faculty_doc"] = build_faculty_doc(
                course_text=st.session_state.get("course_text", ""),
                ref_text=st.session_state.get("ref_text", ""),
                framework=framework,
                course_label=st.session_state.get("course_selector", "Sociology"),
                enforce=enforce_framework,
            )
        st.session_state["faculty_doc_ready"] = True
        st.toast("Faculty prep doc is ready — click 'Open' to view.")

# Faculty-only document view
if role == "Faculty" and st.session_state.get("show_faculty_doc") and st.session_state.get("faculty_doc"):
    st.subheader("Faculty Preparation Document (Redesigned Syllabus)")
    st.download_button(
        label="Download as Markdown",
        data=st.session_state["faculty_doc"].encode("utf-8"),
        file_name="faculty_preparation_document.md",
        mime="text/markdown",
    )
    st.text_area("Preview (read-only)", st.session_state["faculty_doc"], height=500)
