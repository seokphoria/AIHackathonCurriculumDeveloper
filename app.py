# import boto3
# import json
# import streamlit as st

# # Set up Bedrock connection
# bedrock = boto3.client(service_name="bedrock-runtime", region_name="us-west-2")

# # Model ID for Claude Sonnet (updated for Messages API)
# model_id = "us.anthropic.claude-sonnet-4-20250514-v1:0"

# def query_bedrock(prompt):
#     payload = {
#         "anthropic_version": "bedrock-2023-05-31",
#         "max_tokens": 500,
#         "temperature": 0.7,
#         "messages": [
#             {
#                 "role": "user",
#                 "content": prompt
#             }
#         ]
#     }

#     response = bedrock.invoke_model(
#         modelId=model_id,
#         body=json.dumps(payload),
#         contentType="application/json",
#         accept="application/json"
#     )

#     result = json.loads(response['body'].read())
#     return result['content'][0]['text']

# # Streamlit UI
# st.title("🤖 AI Curriculum Reviewer (Demo)")
# user_input = st.text_area("Ask a question about your course or syllabus:")

# if st.button("Submit"):
#     if user_input.strip():
#         result = query_bedrock(user_input)
#         st.subheader("🧠 AI Response:")
#         st.write(result)
#     else:
#         st.warning("Please type something first.")



# Version 2

import boto3
import json
import streamlit as st
from PyPDF2 import PdfReader
import docx2txt

# --- AWS S3 Setup ---
s3 = boto3.client("s3")
s3_bucket = "sdsu-popup-2025-aicurriculumdevelopmentpartner"  # Replace with your actual bucket
s3_reference_prefix = "s3://sdsu-popup-2025-aicurriculumdevelopmentpartner/INPUTS/AI Hackathon Docs/INPUT 1 /"

# --- Bedrock Setup ---
bedrock = boto3.client(service_name="bedrock-runtime", region_name="us-west-2")
model_id = "us.anthropic.claude-sonnet-4-20250514-v1:0"


# --- Load Reference Docs from S3 ---
def load_reference_docs_from_s3():
    all_text = ""
    response = s3.list_objects_v2(Bucket=s3_bucket, Prefix=s3_reference_prefix)
    for obj in response.get("Contents", []):
        key = obj["Key"]
        if key.endswith(('.txt', '.docx')):
            s3_obj = s3.get_object(Bucket=s3_bucket, Key=key)
            if key.endswith(".txt"):
                all_text += s3_obj["Body"].read().decode("utf-8") + "\n"
            elif key.endswith(".docx"):
                with open("temp.docx", "wb") as f:
                    f.write(s3_obj["Body"].read())
                all_text += docx2txt.process("temp.docx") + "\n"
    return all_text


# --- Claude API Query ---
def query_bedrock(prompt):
    payload = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 2000,
        "temperature": 0.7,
        "messages": [
            {"role": "user", "content": prompt}
        ]
    }
    response = bedrock.invoke_model(
        modelId=model_id,
        body=json.dumps(payload),
        contentType="application/json",
        accept="application/json"
    )
    result = json.loads(response['body'].read())
    return result['content'][0]['text']


# --- File Text Extraction ---
def extract_text_from_file(uploaded_file):
    if uploaded_file.type == "application/pdf":
        reader = PdfReader(uploaded_file)
        return "\n".join(page.extract_text() for page in reader.pages if page.extract_text())
    elif uploaded_file.type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return docx2txt.process(uploaded_file)
    else:
        return uploaded_file.read().decode("utf-8", errors="ignore")


# --- Streamlit UI ---
st.set_page_config(page_title="AI Curriculum Reviewer", layout="wide")
st.title("📚 AI Curriculum Reviewer with CSU Policy Reference")

uploaded_files = st.file_uploader("Upload one or more course documents (PDF, DOCX, TXT)", type=["pdf", "docx", "txt"], accept_multiple_files=True)

if uploaded_files:
    course_text = ""
    for file in uploaded_files:
        course_text += extract_text_from_file(file) + "\n\n"

    ref_text = load_reference_docs_from_s3()

    st.success("✅ All uploaded documents and CSU policy references are loaded.")
    st.text_area("📄 Combined Syllabus Preview:", value=course_text[:1500] + "...", height=300)

    user_query = st.text_area("💬 Ask something about the uploaded documents:", placeholder="e.g., Suggest AI enhancements for this curriculum")

    if st.button("Submit to Claude"):
        if user_query.strip():
            full_prompt = f"""
You are an expert curriculum designer helping CSU faculty incorporate AI in teaching.

Here is the combined set of course documents uploaded by a professor:
{course_text}

Here are the CSU-wide AI policies and reference documents:
{ref_text}

Instruction:
{user_query}

Provide suggestions clearly. When proposing assignment changes, include this note:
"These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design."
"""
            with st.spinner("Analyzing with Claude..."):
                answer = query_bedrock(full_prompt)
            st.subheader("🧠 Claude’s Response:")
            st.write(answer)
        else:
            st.warning("Please enter a question before submitting.")
