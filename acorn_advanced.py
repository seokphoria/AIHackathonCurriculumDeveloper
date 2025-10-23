# acorn_advanced_chat.py
# Streamlit app with AI curriculum review and chair/faculty UI separation

import boto3
import json
import streamlit as st
from PyPDF2 import PdfReader
import docx2txt
import io

# -----------------------
# CONFIG
# -----------------------
REGION = "us-west-2"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"
S3_BUCKET = "sdsu-popup-2025-aicurriculumdevelopmentpartner"
S3_REFERENCE_PREFIX = "INPUTS/AI Hackathon Docs/INPUT 1 /"

s3 = boto3.client("s3", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)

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

def get_system_prompt(role: str) -> str:
    return CHAIRPERSON_PROMPT if role == "Chairperson" else FACULTY_PROMPT

# -----------------------
# SUGGESTED PROMPTS
# -----------------------
FACULTY_SUGGESTIONS = [
    "Create a faculty Preparation Document which can help the professor prepare for his class and learn about suggested AI enhancements",
    "Based on the inputted syllabus, can you score this syllabus based on how AI ready it is?",
    "Please try again and use the same format as the Matrix_Core_Fall18 (1).pdf",
    "Can you create a new course to outcome matrix according to the new syllabus?",
    "Can you make sure that the assignment satisfies either the NACE or AACU",
    "Can you then create me a new assignment that I could give to my students?",
    "Please help me redesign the syllabus to include AI",
    "Can you create assignments that align this current course with its prerequisites and succeeding courses from beginner, intermediate, and advanced."
]

CHAIR_SUGGESTIONS = [
    "Based on the inputted syllabus, can you score this syllabus based on how AI ready it is?",
    "Generate 3 AI ready Variations of the DLO and PLO based on the new syllabus?"
]

#  -----------------------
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
    resp = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps(payload),
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(resp["body"].read())
    return result.get("content", [{}])[0].get("text", "")

# -----------------------
# STREAMLIT UI
# -----------------------
st.set_page_config(page_title="ACORN - CSU AI Curriculum Co-Pilot", layout="wide")
st.title("🌳 ACORN – CSU AI Curriculum Partner")

with st.sidebar:
    role = st.radio("Who are you?", ["Chairperson", "Faculty"], index=1)
    framework = st.selectbox("Alignment Framework", ["AACU", "NACE", "Both"], index=2)
    uploaded_files = st.file_uploader("Upload Syllabus Files", type=["pdf", "docx", "txt"], accept_multiple_files=True)
    if st.button("Clear Conversation"):
        st.session_state["messages"] = []
        st.session_state["course_text"] = ""
        # Reset dropdown visibility on a fresh convo
        st.session_state["show_suggestions"] = True
        st.session_state.pop("selected_prompt", None)
        st.session_state.pop("suggest_select", None)
        st.session_state.pop("acorn_chat_input", None)
        st.success("Cleared.")

# Load CSU references
if "ref_text" not in st.session_state:
    with st.spinner("Loading reference documents from S3..."):
        st.session_state["ref_text"] = load_reference_docs_from_s3(S3_BUCKET, S3_REFERENCE_PREFIX)

# Load course materials
if uploaded_files:
    st.session_state["course_text"] = "\n\n".join([extract_text_from_file(f) for f in uploaded_files])

# Chat memory
if "messages" not in st.session_state:
    st.session_state["messages"] = []

# Suggestions visibility flag (default True on fresh run)
st.session_state.setdefault("show_suggestions", True)

# ⭐ If the user already submitted via st.chat_input (key below), hide dropdown
# BEFORE rendering it this run (handles typed-first-message case).
if st.session_state.get("show_suggestions") and st.session_state.get("acorn_chat_input"):
    st.session_state["show_suggestions"] = False

# Chat messages (history)
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# -----------------------
# Dropdown of suggestions (first turn only, hides on select or submit)
# -----------------------
selected_prompt = None
is_first_turn = len(st.session_state["messages"]) == 0

if is_first_turn and st.session_state["show_suggestions"]:
    st.markdown("### 💡 Suggested prompts")
    all_suggestions = CHAIR_SUGGESTIONS if role == "Chairperson" else FACULTY_SUGGESTIONS

    # Add a placeholder so nothing is preselected
    options = ["— Choose a suggestion —"] + all_suggestions
    chosen = st.selectbox(
        "Jump start with a ready-made prompt:",
        options=options,
        index=0,
        key="suggest_select",
        help="Select a suggestion to auto-fill and send",
    )

    # If they picked a real suggestion, immediately submit it and hide the dropdown
    if chosen and chosen != options[0]:
        st.session_state["selected_prompt"] = chosen
        st.session_state["show_suggestions"] = False
        st.rerun()

# Pull any selected suggestion from state (set above)
selected_prompt = st.session_state.pop("selected_prompt", None)

# -----------------------
# User input
# -----------------------
user_input = st.chat_input(
    "Ask ACORN to create sample assignments, quizzes, rubrics, or score a course...",
    key="acorn_chat_input"
)

# If the user submits text, hide dropdown immediately (redundant but safe)
if user_input and st.session_state.get("show_suggestions"):
    st.session_state["show_suggestions"] = False

# Handle dropdown selection or user-typed input
prompt_to_process = selected_prompt or user_input

if prompt_to_process:
    st.session_state["messages"].append({"role": "user", "content": prompt_to_process})
    with st.chat_message("user"):
        st.markdown(prompt_to_process)

    context = (
        f"Context: You are working with a {role.lower()} interested in curriculum AI redesign.\n"
        f"Uploaded course text:\n{_clip(st.session_state.get('course_text', ''), 120_000)}\n"
        f"CSU reference policies:\n{_clip(st.session_state.get('ref_text', ''), 60_000)}\n"
        f"Framework: {framework}\n"
    )

    messages_for_api = [
        {"role": "user", "content": context},
        *st.session_state["messages"]
    ]

    with st.chat_message("assistant"):
        with st.spinner("Generating..."):
            system_prompt = get_system_prompt(role)
            response = query_bedrock(system_prompt, messages_for_api)
        st.markdown(response)
        st.session_state["messages"].append({"role": "assistant", "content": response})

    st.rerun()
