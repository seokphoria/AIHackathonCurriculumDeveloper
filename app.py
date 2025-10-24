# app.py

import boto3
import json
import streamlit as st
from PyPDF2 import PdfReader
import docx2txt
import io

# -----------------------
# CONFIG: AWS + MODEL + S3
# -----------------------
REGION = "us-west-2"
MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"

s3 = boto3.client("s3", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)

# IMPORTANT: Prefix must be a KEY prefix, not an s3:// URL
S3_BUCKET = "sdsu-popup-2025-aicurriculumdevelopmentpartner"
S3_REFERENCE_PREFIX = "INPUTS/AI Hackathon Docs/INPUT 1 /"  # <-- key prefix only

# -----------------------
# SYSTEM PROMPT (top-level)
# -----------------------
SYSTEM_PROMPT = (
    "You are an expert curriculum designer helping CSU faculty incorporate AI in teaching. "
    "When proposing assignment changes, include this note: "
    "\"These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design.\""
)

# -----------------------
# HELPERS
# -----------------------
def _text_block(text: str) -> list:
    """Bedrock Anthropic content block helper."""
    return [{"type": "text", "text": text}]

def _clip(text: str, max_chars: int = 200_000) -> str:
    """Prevent oversized requests. Adjust as needed based on your quotas."""
    if text and len(text) > max_chars:
        return text[:max_chars] + "\n\n[...truncated for length...]"
    return text or ""

@st.cache_data(show_spinner=False)
def load_reference_docs_from_s3(bucket: str, prefix: str) -> str:
    """
    Reads all .txt and .docx under the S3 prefix.
    NOTE: prefix must NOT start with 's3://'; use key path only.
    """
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
                    # write to in-memory buffer to avoid temp files on disk
                    buf = io.BytesIO(body)
                    text = docx2txt.process(buf)
                    pieces.append(text)

    return "\n\n".join(pieces)

def extract_text_from_file(uploaded_file) -> str:
    if uploaded_file.type == "application/pdf":
        reader = PdfReader(uploaded_file)
        pages = []
        for page in reader.pages:
            try:
                t = page.extract_text() or ""
            except Exception:
                t = ""
            if t.strip():
                pages.append(t)
        return "\n".join(pages)

    elif uploaded_file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        # docx2txt can read file-like object
        return docx2txt.process(uploaded_file) or ""

    else:
        # TXT or others
        try:
            return uploaded_file.read().decode("utf-8", errors="ignore")
        except Exception:
            # some Streams can be re-read
            uploaded_file.seek(0)
            return uploaded_file.read().decode("utf-8", errors="ignore")

def query_bedrock(system_prompt: str, messages: list[dict], max_tokens: int = 2000, temperature: float = 0.7) -> str:
    """
    messages: list of {"role": "user"|"assistant", "content": str}
    Conforms to Anthropic Messages API over Bedrock:
      - Top-level `system` field (array of blocks)
      - `messages[*].content` must be a list of blocks
    """
    payload = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": _text_block(system_prompt),
        "messages": [{"role": m["role"], "content": _text_block(m["content"])} for m in messages],
    }

    resp = bedrock.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps(payload),
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(resp["body"].read())

    # Typical shape: {"content":[{"type":"text","text":"..."}], ...}
    if "content" in result and result["content"]:
        for block in result["content"]:
            if block.get("type") == "text":
                return block.get("text", "")
    # Fallback
    return result.get("output_text") or json.dumps(result)

# -----------------------
# STREAMLIT APP
# -----------------------
st.set_page_config(page_title="AI Curriculum Reviewer Chat", layout="wide")
st.title("📚 AI Curriculum Reviewer with CSU Policy Reference (Chat + Memory)")

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []  # list of {"role":"user"|"assistant","content": str}
if "course_text" not in st.session_state:
    st.session_state.course_text = ""
if "ref_text" not in st.session_state:
    with st.spinner("Loading CSU policy reference from S3..."):
        try:
            st.session_state.ref_text = load_reference_docs_from_s3(S3_BUCKET, S3_REFERENCE_PREFIX)
        except Exception as e:
            st.session_state.ref_text = ""
            st.error(f"Failed to load S3 reference docs. Check bucket/prefix and IAM permissions.\n\n{e}")

# -----------------------
# SIDEBAR: Upload + Controls
# -----------------------
with st.sidebar:
    st.header("📂 Course Materials")
    files = st.file_uploader(
        "Upload PDF, DOCX, or TXT (multiple allowed)",
        type=["pdf", "docx", "txt"],
        accept_multiple_files=True
    )

    if files:
        combined = []
        for f in files:
            with st.spinner(f"Reading {f.name}..."):
                try:
                    combined.append(extract_text_from_file(f))
                except Exception as e:
                    st.warning(f"Could not read {f.name}: {e}")
        st.session_state.course_text = "\n\n".join(combined)
        st.success("✅ Course materials loaded")

    st.divider()
    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.success("Chat cleared.")

    if st.button("🔄 Reload CSU Reference"):
        with st.spinner("Reloading S3 reference..."):
            try:
                st.session_state.ref_text = load_reference_docs_from_s3(S3_BUCKET, S3_REFERENCE_PREFIX)
                st.success("Reference reloaded.")
            except Exception as e:
                st.error(f"Reload failed: {e}")

# -----------------------
# Context Preview (read-only)
# -----------------------
with st.expander("📄 Combined Syllabus Preview (truncated)"):
    st.text_area(
        label="Course materials",
        value=_clip(st.session_state.course_text, max_chars=3000),
        height=200
    )

with st.expander("🏛️ CSU Policy Reference (truncated)"):
    st.text_area(
        label="CSU reference",
        value=_clip(st.session_state.ref_text, max_chars=3000),
        height=200
    )

# -----------------------
# Render prior conversation
# -----------------------
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

# -----------------------
# Chat input
# -----------------------
user_query = st.chat_input("Ask about the syllabus, CSU policies, or AI integration...")

if user_query:
    # Show user turn
    st.chat_message("user").markdown(user_query)
    st.session_state.messages.append({"role": "user", "content": user_query})

    # Build a single context message (as the FIRST message for the API)
    context_text = (
        "Context for this conversation.\n\n"
        "Combined course documents:\n"
        f"{_clip(st.session_state.course_text, 120_000)}\n\n"
        "CSU-wide AI policies and references:\n"
        f"{_clip(st.session_state.ref_text, 80_000)}\n"
    )
    context_message = {"role": "user", "content": context_text}

    # Assemble messages for API: [context] + full running chat history
    messages_for_api = [context_message] + st.session_state.messages

    # Call the model
    with st.chat_message("assistant"):
        with st.spinner("Analyzing with Claude..."):
            try:
                answer = query_bedrock(SYSTEM_PROMPT, messages_for_api)
            except Exception as e:
                st.error(
                    "Bedrock InvokeModel failed. Confirm model ID, region, and IAM permissions.\n\n"
                    f"{e}"
                )
                answer = ""

        if answer:
            st.markdown(answer)
            st.session_state.messages.append({"role": "assistant", "content": answer})
