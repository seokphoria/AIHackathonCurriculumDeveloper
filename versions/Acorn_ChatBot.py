# acorn_advanced_chat.py
# Streamlit app with AI curriculum review and chair/faculty UI separation

import boto3
import json
import streamlit as st
from PIL import Image
from PyPDF2 import PdfReader
import docx2txt
import io
from pathlib import Path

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
    "Always include this disclaimer: 'These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design.'"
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

logo_path = Path(__file__).parent / "assets" / "logo.png"

st.set_page_config(page_title="ACORN - CSU AI Curriculum Co-Pilot", layout="wide")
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
        background-color: #ed3939;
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
        border-left: 4px solid #ed3939;
    }
    </style>
""", unsafe_allow_html=True)

st.title("🌳 ACORN – CSU AI Curriculum Partner")

with st.sidebar:
    st.image(str(logo_path), use_container_width=True)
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
            system_prompt = get_system_prompt(role)
            response = query_bedrock(system_prompt, messages_for_api)
        st.markdown(response)
        st.session_state["messages"].append({"role": "assistant", "content": response})