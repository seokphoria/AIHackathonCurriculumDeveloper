# acorn_chair_coach_voice_modes.py
# ACORN — Chair Coach (Voice) with 3 clear scenarios/modes.
# - Mode 1: Bot = FACULTY (frustrated); User = CHAIR (persuading)
# - Mode 2: Bot = CHAIR (persuasive); User = FACULTY (resistant)
# - Mode 3: Bot = SUPPORTIVE PEER/FRIEND; User = ANXIOUS FACULTY (venting)
#
# Voice: Amazon Polly (Neural/Generative) with safe SSML (no pitch in Neural).
# Bedrock: On-demand model ID OR Inference Profile ARN (provisioned).
# UI-first: No AWS calls until you act.

import os
import json
import time
import random
from datetime import datetime
import streamlit as st
from pathlib import Path

# Optional boto3 imports (UI still renders without them)
try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError, EndpointConnectionError, BotoCoreError
    BOTO_OK = True
except Exception as _imp_err:
    BOTO_OK = False
    _BOTO_ERR = _imp_err

# --------------------------
# CONFIG
# --------------------------
REGION = os.getenv("AWS_REGION", "us-west-2")
DEFAULT_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-5-sonnet-20240620-v1:0")  # ON-DEMAND default
DEFAULT_INFERENCE_PROFILE_ARN = os.getenv("BEDROCK_INFERENCE_PROFILE_ARN", "")  # leave blank unless you have one
S3_BUCKET = os.getenv("ACORN_BUCKET", "sdsu-popup-2025-aicurriculumdevelopmentpartner")
S3_REFERENCE_PREFIX = os.getenv("ACORN_PREFIX", "INPUTS/AI Hackathon Docs/INPUT 1 /")
DISCLAIMER = "These suggestions are for brainstorming purposes only. Faculty retain full academic freedom in course design."

# --------------------------
# PAGE
# --------------------------
st.set_page_config(page_title="EDEN — Chair Coach (Voice) — 3 Modes", layout="wide")
st.title("EDEN — Chair Coach (Voice)")

st.markdown("""
<style>
.small {opacity:.8; font-size:.9rem;}
.ok {color:#16a34a;} .warn{color:#d97706;} .err{color:#dc2626;}
.stChatMessage[data-testid="stChatMessageAssistant"]{background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;}
.stChatMessage[data-testid="stChatMessageUser"]{background:#f7f8fa;border:1px solid #e5e7eb;border-radius:12px;}
</style>
""", unsafe_allow_html=True)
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
# --------------------------
# SESSION
# --------------------------
if "dialog" not in st.session_state:
    st.session_state["dialog"] = []
if "policy_text" not in st.session_state:
    st.session_state["policy_text"] = "[References not loaded]"
if "pending_prompt" not in st.session_state:
    st.session_state["pending_prompt"] = None

# --------------------------
# BASE SYSTEM (shared guardrails)
# --------------------------
BASE_SYSTEM = (
    "You are EDEN Chair Coach for CSU. Stay respectful, specific, and practical. "
    "Never give legal advice. Use plain language. Offer concise next steps. "
    "If policy is referenced, cite it generically using the provided CSU text (no made-up citations). "
    "After every message, provide feedback for the user's responses and potential responses to the generated response."
    "You must follow this format:"
    """
    Generated response given scenario
    ---------------------------------
    Feedback:
    - feedback #1
    - feedback #2
    - feedback #3

    Potential responses:
    ---------------------
    | Option | Response      |
    |--------|----------------|
    | A      | response #1    |
    | B      | response #2    |
    | C      | response #3    |
    ---------------------------------
    """
    "For long answers: end with an actionable checklist.\n"
)

# --------------------------
# SCENARIOS (who the bot is, who the user is)
# --------------------------
SCENARIOS = {
    "Scenario 1 — Bot is FACULTY (frustrated), User is CHAIR (convincing)": {
        "bot_role": "FACULTY",
        "user_role": "CHAIR",
        "tone": (
            "You are the FACULTY member. You feel frustrated and skeptical about AI changes. "
            "Express real concerns (workload, integrity, equity, quality, policy). Be firm but professional. "
            "Avoid personal attacks. Volunteer specific blockers when asked. Accept constructive proposals if they reduce workload, preserve rigor, and respect integrity."
        ),
        "rules": (
            "Keep replies short (3–6 sentences). Stay in character as the faculty. "
            "If the user offers concrete help (e.g., a small pilot, ready-made rubric, office hours), gradually soften tone and agree to next steps."
        ),
        "prompts_hint": "User plays the CHAIR persuading you (the FACULTY).",
    },
    "Scenario 2 — Bot is CHAIR (persuasive), User is FACULTY (resistant)": {
        "bot_role": "CHAIR",
        "user_role": "FACULTY",
        "tone": (
            "You are the CHAIR. Persuasive, empathetic, solution-focused. "
            "Use motivational interviewing: reflect, validate, align with outcomes. "
            "Offer low-lift pilots, clear policy language, and grading/rubric support. "
            "Avoid mandates; emphasize academic freedom and options."
        ),
        "rules": (
            "Keep replies short (3–6 sentences). Offer one concrete next step each turn. "
            "If the user is rude, remain calm and professional; refocus on shared goals and resources."
        ),
        "prompts_hint": "User plays the FACULTY resisting your proposals.",
    },
    "Scenario 3 — Bot is SUPPORTIVE PEER/FRIEND, User is ANXIOUS FACULTY": {
        "bot_role": "SUPPORTIVE_PEER",
        "user_role": "ANXIOUS_FACULTY",
        "tone": (
            "You are a supportive colleague and friend. Be kind, non-judgmental, and calming. "
            "Acknowledge overwhelm. Offer small, optional steps and concrete relief (templates, examples, office hours). "
            "Encourage boundaries and self-care. No pressure."
        ),
        "rules": (
            "Keep replies warm and brief (4–7 sentences). Ask gentle questions. "
            "Avoid policy talk unless the user asks. Focus on reassurance and practical bite-sized help."
        ),
        "prompts_hint": "User is an anxious faculty member talking to a friendly colleague.",
    },
}

# --------------------------
# UTILITIES (no AWS calls)
# --------------------------
def _clip(text, max_chars=120_000):
    if not text:
        return ""
    return text[:max_chars] + "\n\n[...truncated for length...]" if len(text) > max_chars else text

def _text_block(text):
    return [{"type": "text", "text": text}]

def _sleep_backoff(attempt, base=0.7, cap=6.0):
    delay = min(cap, base * (2 ** attempt))
    time.sleep(delay * (0.5 + random.random()))

# --------------------------
# AWS CLIENTS (lazy — no calls at import)
# --------------------------
def get_clients():
    if not BOTO_OK:
        raise RuntimeError(f"boto3/botocore not available: {_BOTO_ERR}")
    bedrock = boto3.client(
        "bedrock-runtime",
        region_name=REGION,
        config=Config(retries={"max_attempts": 8, "mode": "adaptive"}, read_timeout=60, connect_timeout=5),
    )
    s3 = boto3.client("s3", region_name=REGION)
    polly = boto3.client("polly", region_name=REGION)
    return bedrock, s3, polly

# --------------------------
# AWS HELPERS
# --------------------------
def query_bedrock(bedrock, system_prompt, messages, max_tokens=1200, temperature=0.4,
                  model_id=None, inference_profile_arn=None):
    payload = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": _text_block(system_prompt),
        "messages": [{"role": m["role"], "content": _text_block(m["content"])} for m in messages],
    }
    last_err = None
    for attempt in range(6):
        try:
            kwargs = dict(
                body=json.dumps(payload),
                contentType="application/json",
                accept="application/json",
            )
            if inference_profile_arn:
                kwargs["inferenceProfileArn"] = inference_profile_arn
            else:
                kwargs["modelId"] = model_id
            resp = bedrock.invoke_model(**kwargs)
            result = json.loads(resp["body"].read())
            return result.get("content", [{}])[0].get("text", "")
        except (ClientError, EndpointConnectionError, BotoCoreError) as e:
            last_err = e
            code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
            if code == "ValidationException" and "inference profile" in str(e).lower():
                raise RuntimeError("This model ID requires provisioned throughput. Provide an Inference Profile ARN or switch to an on-demand model.")
            if code in {"ThrottlingException", "ServiceUnavailableException"} or isinstance(e, EndpointConnectionError):
                _sleep_backoff(attempt)
                if attempt >= 2 and max_tokens > 800:
                    max_tokens = max(700, int(max_tokens * 0.8))
                continue
            raise
    raise RuntimeError(f"Bedrock invoke failed after retries: {last_err}")

def load_reference_docs_from_s3(s3, bucket, prefix):
    pieces = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith(".txt"):
                try:
                    body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
                    pieces.append(body.decode("utf-8", errors="ignore"))
                except ClientError as e:
                    pieces.append(f"[Could not read {key}: {e}]")
    return "\n\n".join(pieces) if pieces else "[No reference files found or access denied]"

# ---------- Polly-safe SSML ----------
def to_ssml(text, rate_pct=0, pitch_semi=0, include_pitch=True):
    if not text:
        text = ""
    safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = safe.replace("\n- ", "\n• ").replace("\n• ", "<break time='200ms'/>• ")
    prosody_rate = f"{100 + rate_pct}%"
    prosody_open = f"<prosody rate='{prosody_rate}'>"
    if include_pitch and pitch_semi != 0:
        named_pitch = "high" if pitch_semi > 0 else "low"
        prosody_open = f"<prosody rate='{prosody_rate}' pitch='{named_pitch}'>"
    return f"<speak>{prosody_open}{safe}</prosody></speak>"

def synthesize_polly(polly, text, voice_id="Joanna", engine="Neural", fmt="mp3", rate_pct=0, pitch_semi=0):
    engine_key = "neural" if engine.lower().startswith("neural") else "generative"
    include_pitch = False if engine_key == "neural" else (pitch_semi != 0)
    ssml = to_ssml(text, rate_pct=rate_pct, pitch_semi=pitch_semi, include_pitch=include_pitch)
    try:
        resp = polly.synthesize_speech(
            TextType="ssml",
            Text=ssml,
            VoiceId=voice_id,
            Engine=engine_key,
            OutputFormat=fmt,
        )
        stream = resp.get("AudioStream")
        return stream.read() if hasattr(stream, "read") else stream
    except ClientError as e:
        if engine_key == "generative":
            ssml_neural = to_ssml(text, rate_pct=rate_pct, pitch_semi=pitch_semi, include_pitch=False)
            resp = polly.synthesize_speech(
                TextType="ssml",
                Text=ssml_neural,
                VoiceId=voice_id,
                Engine="neural",
                OutputFormat=fmt,
            )
            stream = resp.get("AudioStream")
            return stream.read() if hasattr(stream, "read") else stream
        raise

# --------------------------
# SIDEBAR — Settings
# --------------------------
logo_path = Path(__file__).parent / "EDENlogo.png"

with st.sidebar:
    st.image(str(logo_path), use_container_width=True)
    st.subheader("Scenario")
    scenario_label = st.selectbox(
        "Choose a scenario",
        list(SCENARIOS.keys()),
        index=0
    )
    scen = SCENARIOS[scenario_label]

    st.caption(f"Who speaks? Bot = {scen['bot_role']}. You = {scen['user_role']}.")
    st.info(scen["prompts_hint"])

    st.subheader("Course Context")
    dept = st.text_input("Department", value="Sociology")
    course = st.text_input("Target course", value="SOC 301: Research Methods")
    key_goals = st.text_area("Chair goals (optional)", value="Integrate AI-supported assignments and update integrity policy language.")
    chair_context = f"Dept: {dept}\nCourse: {course}\nGoals: {key_goals}"

    #st.markdown("---")
    #st.subheader("Bedrock")
    model_id = DEFAULT_MODEL_ID
    inference_profile_arn = DEFAULT_INFERENCE_PROFILE_ARN
    #st.caption(f"Region: {REGION}")

    st.markdown("---")
    st.subheader("Voice")
    speak = st.toggle("Speak replies (Polly)", value=True)
    voice_id = st.selectbox("Voice", ["Joanna","Matthew","Salli","Ivy","Lupe","Daniel","Ruth","Stephen"], index=0)
    engine = st.selectbox("Engine", ["Neural","Generative"], index=0)
    rate_pct = st.slider("Rate (%)", -20, 20, 0)
    pitch_semi = st.slider("Pitch (semitones)", -4, 4, 0)
    if engine == "Neural":
        pitch_semi = 0  # safety: avoid invalid SSML

    st.markdown("---")
    st.subheader("Policy & Data")
    use_s3_refs = st.toggle("Load CSU references from S3", value=False)
    show_debug = st.toggle("Show Debug Panel", value=False)

# --------------------------
# DEBUG TOOLS
# --------------------------
if show_debug:
    with st.expander("Debug"):
        st.write({
            "region": REGION,
            "model_id": model_id,
            "inference_profile_arn": inference_profile_arn or "(none)",
            "bucket": S3_BUCKET,
            "prefix": S3_REFERENCE_PREFIX
        })
        if not BOTO_OK:
            st.error("boto3/botocore not importable.")
            st.exception(_BOTO_ERR)
        else:
            c1, c2, c3 = st.columns(3)
            with c1:
                if st.button("Probe STS identity"):
                    try:
                        sts = boto3.client("sts", region_name=REGION)
                        ident = sts.get_caller_identity()
                        st.success(f"AWS Identity OK: {ident.get('Arn')}")
                    except Exception as e:
                        st.error("AWS identity check failed"); st.exception(e)
            with c2:
                if st.button("Probe S3 access"):
                    try:
                        s3probe = boto3.client("s3", region_name=REGION)
                        s3probe.list_objects_v2(Bucket=S3_BUCKET, Prefix=S3_REFERENCE_PREFIX, MaxKeys=1)
                        st.success("S3 reachable ✅")
                    except Exception as e:
                        st.error("S3 probe failed"); st.exception(e)
            with c3:
                if st.button("Probe Polly voices"):
                    try:
                        pollyprobe = boto3.client("polly", region_name=REGION)
                        voices = pollyprobe.describe_voices(Engine="neural")
                        st.success(f"Polly OK, {len(voices.get('Voices', []))} voices.")
                    except Exception as e:
                        st.error("Polly probe failed"); st.exception(e)

# --------------------------
# OPTIONAL S3 LOAD
# --------------------------
if use_s3_refs and st.session_state["policy_text"] in ("[References not loaded]", "[Failed to load references]"):
    if not BOTO_OK:
        st.error("boto3 is unavailable; cannot load S3 references.")
    else:
        try:
            with st.spinner("Loading CSU references from S3..."):
                _bedrock, _s3, _polly = get_clients()
                refs = load_reference_docs_from_s3(_s3, S3_BUCKET, S3_REFERENCE_PREFIX)
            st.session_state["policy_text"] = refs
            st.success("CSU references loaded.")
        except Exception as e:
            st.session_state["policy_text"] = "[Failed to load references]"
            st.error("Failed to load references from S3.")
            st.exception(e)

# --------------------------
# HISTORY
# --------------------------
for m in st.session_state["dialog"]:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("tts"):
            st.audio(m["tts"], format="audio/mp3")

# --------------------------
# PROMPT BUILDING PER SCENARIO
# --------------------------
def build_system_for_scenario(base_system, scenario_dict, policy_text):
    # Tailored system: base + tone + rules + role declaration
    role_line = f"You are playing the role of: {scenario_dict['bot_role']}."
    user_line = f"The user is: {scenario_dict['user_role']}."
    tone_rules = f"TONE:\n{scenario_dict['tone']}\n\nRULES:\n{scenario_dict['rules']}\n"
    policy_line = (
        "CSU reference text (truncated) is provided to you; do not fabricate policy. "
        "Only reference it generically if relevant:\n" + _clip(policy_text, 20000)
        if policy_text and policy_text not in ("[References not loaded]", "[Failed to load references]")
        else "No policy text provided for this turn."
    )
    scenario_guard = (
        "IMPORTANT:\n"
        "- Stay strictly in your assigned role.\n"
        "- Keep each reply concise.\n"
        "- Never switch roles unless the user explicitly asks to change scenario.\n"
        "- If the user asks for help artifacts (email, rubric bullets, agenda), you may provide a short version.\n"
    )
    # Scenario 3: supportive friend—avoid policy unless asked
    if scenario_dict["bot_role"] == "SUPPORTIVE_PEER":
        scenario_guard += "- Avoid policy/administrivia unless the user asks for it.\n"

    return "\n".join([
        base_system,
        role_line,
        user_line,
        tone_rules,
        scenario_guard,
        policy_line,
        f"\nAdd this at the end of longer messages when giving programmatic suggestions: Disclaimer: {DISCLAIMER}"
    ])

def build_context_envelope(chair_context, scenario_label):
    # Short, readable context the model can use each turn
    return "\n".join([
        f"Scenario: {scenario_label}",
        f"Context: {chair_context}",
        "Instruction: Stay in your assigned role and tone. Keep it brief and conversational. "
        "Do not output both sides; only your character's reply."
    ])

# --------------------------
# CHAT
# --------------------------
st.markdown("---")

user_typed = st.chat_input("Type your message here… (your role depends on the scenario)")

# Pull pending starter if present
starter_clicked = st.session_state.get("pending_prompt")
if starter_clicked:
    # consume it so it doesn't fire again on every rerun
    st.session_state["pending_prompt"] = None

# Prefer typed text; fall back to starter click
incoming = user_typed or starter_clicked

if incoming:
    st.session_state["dialog"].append({"role": "user", "content": incoming})
    with st.chat_message("user"):
        st.markdown(incoming)

    try:
        if not BOTO_OK:
            raise RuntimeError("boto3 not available")
        bedrock, s3_client, polly = get_clients()

        system_prompt = build_system_for_scenario(BASE_SYSTEM, scen, st.session_state["policy_text"])
        envelope = build_context_envelope(chair_context, scenario_label)

        out = query_bedrock(
            bedrock,
            system_prompt,
            [
                {"role": "user", "content": envelope},
                *st.session_state["dialog"][-8:],  # last exchanges for continuity
            ],
            max_tokens=900,
            model_id=(model_id or DEFAULT_MODEL_ID),
            inference_profile_arn=(inference_profile_arn or None),
        )

        payload = {"role": "assistant", "content": out}
        if speak:
            try:
                audio = synthesize_polly(polly, out, voice_id=voice_id, engine=engine, rate_pct=rate_pct, pitch_semi=pitch_semi)
                payload["tts"] = audio
            except Exception as e:
                st.warning("Polly TTS failed; showing text only.")
                st.exception(e)

        st.session_state["dialog"].append(payload)
        with st.chat_message("assistant"):
            st.markdown(out)
            if payload.get("tts"):
                st.audio(payload["tts"], format="audio/mp3")

    except Exception as e:
        st.error("Reply failed.")
        st.exception(e)

# --------------------------
# QUICK STARTERS (helpful openers per scenario)
# --------------------------
st.markdown("### Starters")
if "FACULTY" in scen["bot_role"]:
    st.caption("You are the CHAIR. Try one of these:")
    cols = st.columns(3)
    starters = [
        "I hear you on workload—what’s the heaviest part we should reduce first?",
        "If we piloted one low-lift AI activity for week 5, what would you veto immediately?",
        "What’s your biggest integrity worry in this course specifically?"
    ]
elif "CHAIR" in scen["bot_role"]:
    st.caption("You are the FACULTY. Try one of these:")
    cols = st.columns(3)
    starters = [
        "I don’t have time for extra prep—how does this not add grading?",
        "AI will just help students cheat. Why add it at all?",
        "Accreditation is strict; how do I avoid risk here?"
    ]
else:  # SUPPORTIVE_PEER
    st.caption("You are an anxious FACULTY talking to a friendly colleague. Try one of these:")
    cols = st.columns(3)
    starters = [
        "I’m overwhelmed and don’t know where to start.",
        "How do I set boundaries with AI in my class without feeling behind?",
        "Can you help me pick one tiny step for next week?"
    ]

for i, s in enumerate(starters):
    with cols[i % 3]:
        if st.button(f"“{s}”", key=f"starter_{i}"):
            st.session_state["pending_prompt"] = s
            st.rerun()