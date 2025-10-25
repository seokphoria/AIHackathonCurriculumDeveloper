# 🌱 **EDEN — CSU AI Curriculum Partner**

> **Empowering Faculty and Department Chairs to Integrate AI Across the Curriculum**

**EDEN (Educator’s Digital ENabler)** is an interactive Streamlit application designed to help California State University (CSU) faculty and department chairs assess, redesign, and enhance their courses for **AI readiness**.  
It uses **AWS Bedrock (Anthropic Claude)** and **S3 integration** to analyze course syllabi, recommend AI-aligned outcomes, and generate turnkey faculty documents.

---

## 🚀 **Key Features**

### 🧾 **Updated Course with AI Initiatives**
- Automatically redesigns syllabi to integrate AI-focused learning outcomes and assignments.  
- Maps revisions to CSU frameworks such as **AACU**, **NACE**, or both.  
- Generates revised syllabi aligned with student employability and ethical AI literacy goals.

### 📊 **AI Readiness Score Report**
- Calculates original and revised **AI readiness scores** for each course.  
- Provides department-wide summaries showing where AI learning outcomes are strong or need improvement.  
- Highlights top courses for redesign or faculty support.

### 🧑‍🏫 **Faculty Preparation Document**
- Generates a full **Faculty Prep Kit** for instructors with limited AI experience.  
- Includes:
  - AI tool overviews (e.g., ChatGPT, Claude, Perplexity, Canva AI)
  - Ready-to-use activities, readings, and discussion prompts  
  - **Framework Mapping** to AACU/NACE competencies  
  - Plain-language pedagogy and ethical considerations

### 🎓 **Chairperson Dashboard**
- Aggregates results across multiple courses.  
- Produces **department-wide alignment tables** (DLO/PLO vs. AI integration).  
- Summarizes AI-readiness trends and strategic recommendations.

### 🧠 **AI Assignment Suggestions**
- On-demand assignment generation for various levels: Introductory, Intermediate, Advanced.  
- Aligned with learning frameworks and inclusive pedagogy best practices.  
- Rubric templates and learning assessment criteria included.

### 🔊 **Text-to-Speech Voice Coach**
- Verbal coach that can train faculty or chairpersons on AI fluency and dealing with other staff's concerns.  
- Aids accessibility and auditory learning for faculty and chairpersons.

---

## 🧰 **Tech Stack**

| Layer | Tools / Frameworks |
|-------|--------------------|
| **Frontend** | [Streamlit](https://streamlit.io/), Custom HTML/CSS Styling |
| **Backend / Logic** | Python 3.11, [boto3 (AWS SDK)](https://boto3.amazonaws.com/v1/documentation/api/latest/index.html), `botocore` |
| **AI / LLM Integration** | AWS Bedrock (Anthropic Claude Sonnet 4), JSON-based message streaming |
| **Storage** | Amazon S3 (syllabi, reference docs, faculty prep outputs) |
| **File Parsing** | `PyPDF2`, `docx2txt`, UTF-8 text ingestion |
| **Data Formats** | Markdown (for faculty documents), JSON (for API payloads), PDF/DOCX/TXT uploads |
| **Voice Integration** | AWS Polly (Text-to-Speech) |
| **Framework Alignment** | CSU AI Policy, AACU, and NACE competency mappings |

---

## ⚙️ **Setup & Quick Start**

### 1. **Clone the Repository**
```bash
git clone https://github.com/<your-org>/eden-ai-curriculum-partner.git
cd eden-ai-curriculum-partner
```

### 2. **Create a Virtual Environment**
```bash
python3 -m venv .venv
source .venv/bin/activate  # (Mac/Linux)
.venv\Scripts\activate     # (Windows)
```

### 3. **Install Dependencies**
```bash
pip install -r requirements.txt
```

Example requirements.txt:
```bash
streamlit
boto3
botocore
PyPDF2
docx2txt
```

### 4. **Set Up AWS Credentials**
Make sure your environment has permission to use AWS Bedrock and S3:
```bash
aws configure
# Enter your AWS Access Key, Secret Key, and default region (e.g., us-west-2)
```

### 5. **Run the Application**
```bash
streamlit run app.py
```
Then open your browser at http://localhost:8501

---

## 🧩 **Configuration**

| Variable | Description |
|-----------|-------------|
| `REGION` | AWS region for Bedrock and S3 services |
| `MODEL_ID` | Claude model endpoint ID |
| `S3_BUCKET` | S3 bucket where course/reference documents are stored |
| `S3_REFERENCE_PREFIX` | Path prefix for CSU AI reference materials |
| `FRAMEWORK` | Alignment framework (AACU, NACE, Both, Neither) |

You can also store configuration securely in a `.env` file:
```bash
AWS_ACCESS_KEY_ID=your_aws_access_key
AWS_SECRET_ACCESS_KEY=your_aws_secret_key
AWS_DEFAULT_REGION=us-west-2
BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-20250514-v1:0
S3_BUCKET=sdsu-popup-2025-aicurriculumdevelopmentpartner
S3_REFERENCE_PREFIX=INPUTS/AI Hackathon Docs/INPUT 1 /
```
---

## 🧭 **Usage Workflow**

1. **Upload course syllabi** (PDF, DOCX, or TXT).  
2. **Select your role:** Faculty or Chairperson.  
3. **Choose the AI framework alignment.**  
4. **Generate reports or redesigned syllabi.**  
5. Optionally, **download faculty prep documents** in Markdown format.  

---

## 🧑‍💼 **Roles**

### 👩‍🏫 Faculty Mode
- Get tailored **AI-enhanced syllabi**, assignment ideas, and course redesign guidance.  
- Includes rubrics, framework mapping, and tool recommendations.

### 🪑 Chairperson Mode
- Analyze **department-wide AI readiness**.  
- Generate DLO/PLO alignment matrices.  
- Identify courses needing AI integration support.

---

## 🧾 **Example Outputs**

- Department AI Readiness Table  
- DLO/PLO Alignment Matrices  
- Faculty Preparation Document  
- Framework Mapping to AACU or NACE  
- AI Assignment Recommendations  

---

## 🏛️ **Acknowledgments**

Developed in collaboration with:  
- **California State University AI Curriculum Development Initiative (2025)**  
- **AWS Educate / Bedrock Team**  
- **SDSU Department of Sociology and Anthropology**
