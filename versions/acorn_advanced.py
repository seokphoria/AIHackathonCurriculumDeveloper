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
# SYSTEM PROMPT
# -----------------------
SYSTEM_PROMPT = (
    "You are ACORN, an expert AI curriculum designer for CSU. "
    "Support faculty and chairs in identifying AI literacy gaps, redesigning assignments, and aligning outcomes with AACU or NACE. "
    "All suggestions must include this note: \"These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design.\""
)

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

# Display uploaded data preview
with st.expander("📄 Uploaded Syllabus Preview (truncated)"):
    st.text_area("Uploaded Content", _clip(st.session_state.get("course_text", ""), 3000), height=200)

with st.expander("🏛 CSU Policy Reference (truncated)"):
    st.text_area("CSU Policies", _clip(st.session_state.get("ref_text", ""), 3000), height=200)

# Chat messages
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# User input
user_input = st.chat_input("Ask ACORN to create sample assignments, quizzes, rubrics, or score a course...")
if user_input:
    st.session_state["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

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
            response = query_bedrock(SYSTEM_PROMPT, messages_for_api)
        st.markdown(response)
        st.session_state["messages"].append({"role": "assistant", "content": response})

# -----------------------
# CHAIRPERSON EXTRAS
# -----------------------
if role == "Chairperson":
    st.divider()
    st.subheader("📊 Course Scoring and Comparison")
    st.markdown("Compare the original vs AI-enhanced syllabus for alignment, clarity, and employability.")
    score_cols = st.columns(2)
    with score_cols[0]:
        orig_score = st.slider("Original Course Score", 0, 100, 60)
    with score_cols[1]:
        new_score = st.slider("AI-Enhanced Score", 0, 100, 85)
    st.metric("Improvement", f"{new_score - orig_score} points")

# -----------------------
# FACULTY EXTRAS
# -----------------------
if role == "Faculty":
    st.divider()
    st.subheader("📚 Faculty Support Toolkit")
    tab1, tab2, tab3 = st.tabs(["Sample Assignment", "Sample Quiz", "Faculty Guide"])
    with tab1:
        st.markdown("Ask ACORN to design an AI-aware assignment scaffolded to your uploaded syllabus.")
    with tab2:
        st.markdown("Ask ACORN to generate a quiz testing the AI concepts introduced in your syllabus.")
    with tab3:
        st.markdown("""
        ### How to Integrate AI in Your Course
        - Start small: AI can help generate prompts, summaries, and quiz questions.
        - Use tools like ChatGPT, DALL·E, or Zotero to support student creativity.
        - Add ethics and bias checks into every AI-related assignment.
        - Disclose AI expectations in your syllabus (see CSU policy).
        - Align learning outcomes with AACU/NACE.
        """)
