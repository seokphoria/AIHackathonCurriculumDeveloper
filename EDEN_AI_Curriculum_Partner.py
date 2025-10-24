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
from pathlib import Path

# -----------------------
# CONFIG
# -----------------------
REGION = "us-west-2"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
S3_BUCKET = "sdsu-popup-2025-aicurriculumdevelopmentpartner"
S3_REFERENCE_PREFIX = "INPUTS/AI Hackathon Docs/INPUT 1 /"

s3 = boto3.client("s3", region_name=REGION)
_bedrock_cfg = Config(retries={"max_attempts": 10, "mode": "adaptive"}, read_timeout=60, connect_timeout=5)
bedrock = boto3.client("bedrock-runtime", region_name=REGION, config=_bedrock_cfg)

# -----------------------
# SYSTEM PROMPTS
# -----------------------
CHAIRPERSON_PROMPT = ("""
You are an expert curriculum designer helping CSU department chairs oversee AI integration across their entire curriculum.

You are working with the department mentioned by the user query.

You have access to:
- Uploaded course syllabi for all department courses (e.g., {example_courses})
- CSU AI policy reference materials
- The selected alignment framework: {framework}

---

### 🧭 YOUR TASKS:

1. **📊 Department-Wide AI Readiness Score Table**

Generate a table that shows, for each course:
- 🟥 Original AI Readiness Score (before any revision)
- 🟩 Revised AI Readiness Score (after proposed improvements)
- 1–2 bullets summarizing what improved

#### Format:

Course  Original Score  Revised Score   Key Improvements
COURSE101   3   7   Added AI tools in assignments, ethics
COURSE201   4   8   Integrated AI for research design

yaml
Copy code

---

2. **🎯 DLO/PLO Alignment Tables**

Create two side-by-side tables per department.  
Each row = a course. Each column = a DLO or PLO.  
Each cell = alignment score (1–3) with a brief rationale.

#### Rubric:
- 1 = Introduced
- 2 = Developed
- 3 = Mastery

#### 📘 Table A – Existing DLO/PLO Alignment

Course  DLO1    DLO2    PLO1    PLO2
COURSE101   1 – mentions AI concept 2 – uses data tools 2 – intro to AI ethics  1 – no tool integration

css
Copy code

#### 📘 Table B – AI-Enhanced DLO/PLO Alignment

Course  DLO1    DLO2    PLO1    PLO2
COURSE101   2 – prompt design assignment    3 – uses GPT-4 for reflection   3 – applied AI ethics   3 – hands-on with datasets

yaml
Copy code

---

3. **📘 Definitions: What AI-Aligned DLOs/PLOs Emphasize**

Provide 4–6 bullet points defining what your AI-enhanced DLOs/PLOs prioritize based on CSU AI-readiness goals.  
.
Updated Learning Outcomes
**Degree Learning Outcomes (DLOs):**
1. <DLO 1>
2. <DLO 2>
3. <DLO 3>


**Program Learning Outcomes (PLOs):**
1. <PLO 1>
2. <PLO 2>
3. <PLO 3>

---

4. **🧠 Recommendations**

Identify which courses should be prioritized for redesign based on poor alignment or low AI readiness.  
Provide 1–2 bullets per course with actionable suggestions.

---

5. **📎 Executive Summary**

End with a short paragraph summarizing:
- Department's overall AI readiness
- Gaps and opportunities
- Clear next steps for department leadership

---

✅ Return all output in clean, labeled Markdown with tables and headers.
""")

FACULTY_PROMPT = (
    "You are an expert curriculum designer helping CSU faculty incorporate AI in teaching to prepare students for AI readiness. "
    "Based on the inputted syllabus, provide a score of how AI ready the old syllabus was, and generate a new score for the revised one. "
    "When making new suggestions, specify which AI programs can be used with examples. "
    "Provide detailed assignment modifications, rubrics, and implementation strategies. "
    "Be approachable/receptive, always conclude by asking the user about anything else they would like to know."
    "Always include this disclaimer: 'These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design.'"
)

FACULTY_DOC_PROMPT = (
    "You are an expert instructional designer and sociologist creating turnkey **Faculty Prep Documents** for instructors who have NO AI background. "
    "Your job: transform a provided AI-course syllabus into (1) a faculty learning guide and (2) a ready-to-teach course kit with activities, prompts, and readings. "
    "Design principles: "
    "- Assume the instructor is new to AI. Use plain language first, short definitions, and sociological framing (power, inequality, labor, surveillance, culture, ethics, governance)."
    "- List all AI Tools utilized in this course and explain their specific usage and benefit for the course."
    "- Balance critical perspectives with practical, safe tool use (no coding required)."
    "- Keep content inclusive and accessible; avoid jargon unless defined."
    "- Cite sources by author/title (no links required unless provided)."
    "- Output must be **clean Markdown**, organized exactly as specified in the OUTPUT FORMAT."
    "- If inputs are missing, make reasonable, neutral defaults and mark them clearly with :warning: ASSUMPTION."
    "You must strictly follow the OUTPUT FORMAT and section headings."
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
        "Create assignments that align this current course with its prerequisites and succeeding courses (beginner, intermediate, advanced)"
    ],
    "Chairperson": [
        "Based on the inputted syllabus, can you score this syllabus based on how AI ready it is?",
        "Please generate a new syllabus that integrates AI learning activities",
        "Generate 3 AI-ready variations of the DLO and PLO based on the new syllabus",
        "Explain how the updated assignment or learning outcome will enhance student career readiness and engagement in the department’s core intellectual project"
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
            if key.endswith(('.txt', '.docx', '.pdf')):
                s3_obj = s3.get_object(Bucket=bucket, Key=key)
                body = s3_obj["Body"].read()
                if key.endswith(".txt"):
                    pieces.append(body.decode("utf-8", errors="ignore"))
                elif key.endswith(".docx"):
                    buf = io.BytesIO(body)
                    text = docx2txt.process(buf)
                    pieces.append(text)
                elif key.endswith(".pdf"):  # 👈 NEW: PDF support
                    reader = PdfReader(io.BytesIO(body))
                    text = "\n".join(page.extract_text() or "" for page in reader.pages)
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


def _sleep_backoff(attempt: int, base: float = 0.7, cap: float = 8.0):
    delay = min(cap, base * (2 ** attempt))
    time.sleep(delay * (0.5 + random.random()))


def query_bedrock(system_prompt: str, messages: list[dict], max_tokens: int = 2000) -> str:
    payload = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": 0.5,
        "system": _text_block(system_prompt),
        "messages": [
            {"role": m["role"], "content": _text_block(m["content"])} for m in messages
        ],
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


# --- Intent detection (broader coverage) ---
REWRITE_SYLLABUS_KEYWORDS = [
    "redesigned syllabus", "redesign the syllabus", "revise the syllabus", "rewrite the syllabus",
    "create a new syllabus", "ai-ready syllabus", "update the syllabus", "syllabus redesign", "syllabus rewrite",
    "design a syllabus", "build a syllabus", "draft a syllabus", "create syllabus", "redesign syllabus"
]


def wants_redesigned_syllabus(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return ("syllabus" in t) and any(k in t for k in REWRITE_SYLLABUS_KEYWORDS)


# --- Discipline detection for mismatch blocking ---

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


# --- Builders / formatters ---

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
            + ("Strictly align outcomes, assignments, and rubrics to the selected framework (" + framework + ") with an explicit 'Framework Mapping' section." if enforce else "Include a concise mapping section to the selected framework.")
        )},
    ]
    md = query_bedrock(FACULTY_DOC_PROMPT, messages_for_api, max_tokens=10000)
    # Add/strengthen mapping if missing
    if enforce and ("Framework Mapping" not in md and "AACU" not in md and "NACE" not in md):
        md += f"\n\n## Framework Mapping ({framework})\n- Course outcomes → framework competencies\n- Assignments → framework competencies\n- Rubrics → framework indicators\n"
    # Ensure disclaimer at end
    if DISCLAIMER_TXT.lower() not in md.lower():
        md += f"\n\n---\n**Disclaimer:** {DISCLAIMER_TXT}"
    return md


def ensure_disclaimer(text: str) -> str:
    if DISCLAIMER_TXT.lower() in (text or "").lower():
        return text
    return (text or "") + f"\n\n**Disclaimer:** {DISCLAIMER_TXT}"


# -----------------------
# STREAMLIT UI (Pro styling)
# -----------------------
st.set_page_config(page_title="EDEN — Educator's Digital ENabler", layout="wide")
PRO_STYLE = """
<style>
header, .stSidebar, .stMain {font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Inter,Roboto,Helvetica,Arial,sans-serif;}
.block-container {padding-top:1.1rem;}
.stChatMessage {margin-bottom:.75rem;}
.stChatMessage .stMarkdown div {font-size:.98rem; line-height:1.5;}
.stChatMessage[data-testid="stChatMessageUser"]{background:#f7f8fa;border:1px solid #e5e7eb;border-radius:12px;}
.stChatMessage[data-testid="stChatMessageAssistant"]{background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;}
section[data-testid="stSidebar"] .block-container{padding-top:.6rem;}
.stButton>button{border-radius:10px;border:1px solid #e5e7eb;}
</style>
"""
logo_path = Path(__file__).parent / "assets" / "EDENlogo.png"

st.set_page_config(page_title="EDEN - CSU AI Curriculum Co-Pilot", layout="wide")
st.markdown("""
    <style>
    /* Global background and text */
    body, .stApp {
        background-color: #2e2e2e;
        color: #ffffff;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #3b3b3b;
        color: #ffffff;
    }

    /* Buttons */
    div.stButton > button {
        background-color: #C50A2C;
        color: white;
        border: none;
        border-radius: 8px;
    }
    div.stButton > button:hover {
        background-color: #ff4b4b;
        color: #ffffff;
    }

    /* Chat bubbles */
    .stChatMessage.user {
        background-color: #3b3b3b;
    }
    .stChatMessage.assistant {
        background-color: #2e2e2e;
        border-left: 4px solid #C50A2C;
    }
            
    /* Expanders (dropdown containers) */
    div.streamlit-expanderHeader,
    details[data-testid="stExpander"] {
        background-color: #3B3B3B !important;
        color: #ffffff !important;
    }
    div.streamlit-expanderContent {
        background-color: #2E2E2E !important;
        color: #ffffff !important;
    }
            
    /* Headers and Footers */
    header[data-testid="stHeader"],
    footer[data-testid="stFooter"],
    div[data-testid="stDecoration"] {
        background-color: #2e2e2e !important;
        color: #ffffff !important;
    }
    </style>
""", unsafe_allow_html=True)
st.markdown(PRO_STYLE, unsafe_allow_html=True)

# Session defaults
for k, v in {
    "messages": [],
    "course_text": "",
    "ref_text": "",
    "faculty_doc": None,
    "faculty_doc_ready": False,
    "show_faculty_doc": False,
    "discipline_mismatch": False,
    "is_generating": False,  
}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# Header
st.title("EDEN — CSU AI Curriculum Partner")
# Sidebar
with st.sidebar:
    st.image(str(logo_path), use_container_width=True)
    st.selectbox("Course", ["Sociology", "Anthropology"], index=0, key="course_selector")
    role = st.radio("Who are you?", ["Chairperson", "Faculty"], index=1)
    framework = st.selectbox("Alignment Framework", ["AACU", "NACE", "Both", "Neither"], index=2)
    #enforce_framework = st.checkbox("Enforce selected framework in outputs", value=True)
    uploaded_files = st.file_uploader("Upload Syllabus Files", type=["pdf", "docx", "txt"], accept_multiple_files=True)

    # Warn and disable generation if course selection doesn't match uploaded syllabus
    if st.session_state.get("discipline_mismatch"):
        st.warning("Course selection does not match the uploaded syllabus. Generation is disabled until this is resolved.")

    if role == "Faculty":
        gen_disabled = bool(st.session_state.get("discipline_mismatch"))
        if st.button("📄 Generate Faculty Prep Doc", key="gen_doc_btn", disabled=gen_disabled):
            with st.spinner("Creating Faculty Preparation Document..."):
                st.session_state["faculty_doc"] = build_faculty_doc(
                    course_text=st.session_state.get("course_text", ""),
                    ref_text=st.session_state.get("ref_text", ""),
                    framework=framework,
                    course_label=st.session_state.get("course_selector", "Sociology"),
                    enforce=enforce_framework,
                )
                st.session_state["faculty_doc_ready"] = True
                st.toast("📄 Faculty prep doc is ready — click 'Open' to view.")
        if st.session_state.get("faculty_doc_ready"):
            if st.button("📄 Open Faculty Prep Doc", key="open_doc_btn"):
                st.session_state["show_faculty_doc"] = True
        else:
            st.markdown("<div style='opacity:.5'>📄 Open Faculty Prep Doc</div>", unsafe_allow_html=True)

    if st.button("Clear Conversation"):
        st.session_state["messages"] = []
        st.session_state["course_text"] = ""
        st.session_state["faculty_doc"] = None
        st.session_state["faculty_doc_ready"] = False
        st.session_state["show_faculty_doc"] = False
        st.session_state["discipline_mismatch"] = False
        st.success("Cleared.")

# Background loads
if not st.session_state["ref_text"]:
    with st.spinner("Loading CSU reference documents from S3..."):
        st.session_state["ref_text"] = load_reference_docs_from_s3(S3_BUCKET, S3_REFERENCE_PREFIX)

if uploaded_files:
    st.session_state["course_text"] = "\n\n".join([extract_text_from_file(f) for f in uploaded_files])
    detected = detect_discipline(st.session_state["course_text"][:50000])
    st.session_state["detected_course"] = detected
    selected = st.session_state.get("course_selector", "Sociology")
    st.session_state["discipline_mismatch"] = bool(detected and detected != selected)
    if st.session_state["discipline_mismatch"]:
        st.error(f"Uploaded syllabus appears to be {detected}, but the selected Course is {selected}. Please fix the selection or upload the correct file.")

# Chat history
if "messages" not in st.session_state:
    st.session_state["messages"] = [{"role": "assistant", "content": "Hello, I am EDEN, your AI Curriculum Partner. How can I help you today?"}]

# Render chat history
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# -----------------------
# Prompt starters UI — stays directly above chat input, but hides while generating
# -----------------------
if not st.session_state.get("is_generating", False):
    starters_list = PROMPT_STARTERS.get(role, [])
    st.selectbox("Prompt starters", options=["— Select a starter —"] + starters_list, key="starter_select")
    if "starter_to_send" not in st.session_state:
        st.session_state["starter_to_send"] = None
    c1, c2 = st.columns([1,1])
    with c1:
        if st.button("Send starter"):
            choice = st.session_state.get("starter_select")
            if choice and choice != "— Select a starter —":
                st.session_state["starter_to_send"] = choice
    with c2:
        if st.button("Clear starter"):
            st.session_state["starter_to_send"] = None
# -----------------------
# Chat input (prompt starters render immediately above this when visible)
user_input = st.chat_input("Ask ACORN to create sample assignments, quizzes, rubrics, or score a course...")
incoming_text = user_input or st.session_state.pop("starter_to_send", None)
if incoming_text:
    st.session_state["is_generating"] = True  # hide prompt starters while generating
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
    messages_for_api = [
        {"role": "user", "content": context},
        *st.session_state["messages"],
    ]
    with st.chat_message("assistant"):
        with st.spinner("Generating..."):
            system_prompt = get_system_prompt(role)
            response = query_bedrock(system_prompt, messages_for_api)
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
    # Optional auto-generation via intent (still supported)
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
        st.toast(":page_facing_up: Faculty prep doc is ready — click 'Open' to view.")
    # Show dropdown again immediately after responding
    st.session_state["is_generating"] = False
    st.rerun()
# Gated doc view (only for Faculty role)
if role == "Faculty" and st.session_state.get("show_faculty_doc") and st.session_state.get("faculty_doc"):
    st.subheader(":page_facing_up: Faculty Preparation Document (Redesigned Syllabus)")
    st.download_button(
        label="Download as Markdown",
        data=st.session_state["faculty_doc"].encode("utf-8"),
        file_name="faculty_preparation_document.md",
        mime="text/markdown",
    )
    st.text_area("Preview (read-only)", st.session_state["faculty_doc"], height=500)