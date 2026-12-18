"""Seed editable project profiles and default app settings."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.entities import AppSetting, ProjectProfile

SEEDED_PROJECT_PROFILES: list[dict] = [
    {
        "slug": "sherlook-ai",
        "name": "Sherlook AI",
        "domain": "Enterprise Procurement Intelligence",
        "cloud_platform": "Microsoft Azure",
        "business_problem": (
            "Build a procurement intelligence platform that processes enterprise procurement records "
            "(source Excel procurement data and RFP documents) and supports supplier comparison, "
            "functional comparison, and rate benchmarking."
        ),
        "implemented_architecture_json": [
            "Frontend: React (TypeScript)",
            "Backend: Python FastAPI",
            "Application hosting: Azure App Service",
            "Background processing: Azure Functions",
            "LLM: Azure OpenAI",
            "Search: Azure AI Search (semantic and vector retrieval)",
            "Database: Azure PostgreSQL",
            "Document storage: Azure Blob Storage Gen2",
            "Human review: Approve, skip, and rerun workflows",
        ],
        "proposed_architecture_json": [
            "Azure Service Bus for asynchronous case queuing (proposed improvement, not confirmed deployed)",
            "Managed Redis for live progress caching (proposed improvement, not confirmed deployed)",
            "Explicit LangGraph supervisor orchestration (proposed improvement, not confirmed deployed)",
            "Azure API Management governance layer (proposed improvement, not confirmed deployed)",
        ],
        "main_workflow_json": [
            "User submits a procurement request.",
            "FastAPI backend receives and validates the request.",
            "Source Excel procurement data is processed, normalized, and prepared for retrieval.",
            "Azure AI Search supports semantic and vector retrieval.",
            "Azure OpenAI supports AI-assisted comparison and benchmarking analysis.",
            "Comparison and benchmarking results are presented for human review (approve, skip, or rerun).",
        ],
        "interview_focus_json": [
            "Excel procurement data processing and normalization challenges",
            "Supplier comparison and rate benchmarking",
            "RAG with semantic vs. vector retrieval in Azure AI Search",
            "Separating Azure PostgreSQL transactional state from Azure AI Search",
            "Human-in-the-loop review workflows and scalability trade-offs",
        ],
        "source_accuracy_notes": (
            "Service Bus, Redis, and an explicit LangGraph supervisor are proposed improvements, "
            "not confirmed deployed components. Never fabricate procurement savings or latency numbers."
        ),
    },
    {
        "slug": "beetlebot",
        "name": "BeetleBot",
        "domain": "Enterprise Agentic RAG Chatbot",
        "cloud_platform": "AWS / Kubernetes Context",
        "business_problem": (
            "Build an enterprise chatbot supporting asynchronous document ingestion, grounded knowledge "
            "retrieval, conversational memory, tool execution, and observable AI workflows."
        ),
        "implemented_architecture_json": [
            "Backend & orchestration: Python, FastAPI, LangChain, and LangGraph",
            "Agent workflow: Planner-executor-retriever pattern with tool calling and conversation memory",
            "LLM Gateway: Model routing, fallback handling, and token optimization",
            "Ingestion pipeline: Kafka-based document upload, extraction, and embedding pipeline",
            "Vector retrieval: MongoDB-compatible DocumentDB storage",
            "Observability & runtime context: Prometheus, Grafana, OpenTelemetry, Langfuse, Docker, Kubernetes, and Argo Workflows",
        ],
        "proposed_architecture_json": [
            "Amazon EKS, Amazon MSK, Amazon S3, Amazon RDS, AWS WAF, and Amazon Bedrock appeared in the proposed AWS target architecture and must not be claimed as verified production deployments without confirmation.",
        ],
        "main_workflow_json": [
            "User uploads enterprise documents.",
            "Kafka supports asynchronous extraction, chunking, and embedding indexing.",
            "User submits a question through FastAPI and the LLM Gateway.",
            "LangGraph coordinates planning, retrieval, and enterprise tool execution.",
            "Grounded response is generated while OpenTelemetry, Prometheus, Grafana, and Langfuse capture observability traces.",
        ],
        "interview_focus_json": [
            "Agentic RAG and planner-executor-retriever orchestration in LangGraph",
            "Kafka asynchronous ingestion pipeline vs. synchronous uploads",
            "LLM Gateway model routing, fallback strategies, and cost control",
            "Conversation memory and DocumentDB vector retrieval",
            "End-to-end observability with OpenTelemetry and Langfuse",
        ],
        "source_accuracy_notes": (
            "Do not claim EKS, MSK, S3, RDS, WAF, or Bedrock as deployed without confirmation. "
            "These appeared in the proposed AWS target architecture."
        ),
    },
    {
        "slug": "lastenheft-assistant",
        "name": "Lastenheft Assistant",
        "domain": "GenAI Specification Document Generation",
        "cloud_platform": "Red Hat OpenShift",
        "business_problem": (
            "Generate structured engineering specification documents (Lastenheft) from requirements "
            "using an LLM-supported document intelligence workflow with quality verification."
        ),
        "implemented_architecture_json": [
            "LLM & framework: GPT-4o, LangChain, Python, FastAPI",
            "Structured contracts: Pydantic structured output validation",
            "Workflow pattern: Planner-executor workflow with reflection and self-correction loops",
            "Evaluation & tooling: Evaluation-driven feedback loops and MCP-style validation/formatting tools",
            "Hosting & runtime: Red Hat OpenShift Kubernetes hosting, JWT Auth, async processing",
            "Observability & flags: OpenTelemetry, Prometheus, Grafana, Unleash feature flags",
        ],
        "proposed_architecture_json": [
            "Specific OpenShift namespaces, ingress topology, storage classes, or horizontal autoscaling configuration are not documented beyond OpenShift hosting context and must not be fabricated.",
        ],
        "main_workflow_json": [
            "User provides engineering requirements.",
            "Planner identifies required specification sections and tasks.",
            "Executor processes tasks and generates structured content with GPT-4o.",
            "Reflection and self-correction loops evaluate quality and refine omissions.",
            "Pydantic validates structured output before producing the final specification document.",
        ],
        "interview_focus_json": [
            "Structured generation with Pydantic contracts",
            "Planner-executor pattern with reflection and self-correction loops",
            "Evaluation-driven feedback and Unleash feature flags",
            "OpenShift Kubernetes hosting and OpenTelemetry/Prometheus observability",
        ],
        "source_accuracy_notes": (
            "Do not invent OpenShift namespaces, ingress rules, storage details, or autoscaling thresholds."
        ),
    },
    {
        "slug": "fleetpulse-nexus",
        "name": "FleetPulse Nexus",
        "domain": "Agentic Fleet Intelligence and Predictive Maintenance",
        "cloud_platform": "Amazon Web Services (AWS)",
        "business_problem": (
            "Identify vehicles at risk using telemetry and diagnostic trouble codes (DTCs), "
            "estimate Remaining Useful Life (RUL), identify likely failing components, and recommend maintenance actions."
        ),
        "implemented_architecture_json": [
            "Vehicle telemetry ingestion: AWS IoT Core",
            "Application hosting: Amazon ECS",
            "RUL prediction: Amazon SageMaker",
            "Database: Amazon RDS for PostgreSQL",
            "Agent orchestration: LangGraph specialist agents (Health, Risk, Root Cause, Maintenance Planning, Workshop Coordination, Alert Agent) + Fleet Copilot",
            "Domain workflows: Multi-brand DTC normalization, human-in-the-loop (HITL) approvals with audit trail, role-based Fleet Manager & Workshop Lead views, WhatsApp driver notifications & workshop booking",
        ],
        "proposed_architecture_json": [
            "Amazon MSK, Managed Flink, Amazon EKS, Amazon Bedrock, pgvector, DynamoDB, SQS, and EventBridge belong to the proposed/reference architecture unless separately confirmed as deployed.",
        ],
        "main_workflow_json": [
            "Vehicle telemetry and DTC data are ingested via AWS IoT Core.",
            "Diagnostic codes are normalized via unified cross-brand DTC taxonomy.",
            "Amazon SageMaker predicts failure risk and Remaining Useful Life (RUL).",
            "LangGraph coordinates specialist agents to diagnose root cause and draft maintenance plans.",
            "Human-in-the-loop approval is captured before workshop coordination and WhatsApp driver notifications execute.",
        ],
        "interview_focus_json": [
            "Separating deterministic SageMaker RUL scoring from LangGraph agent reasoning",
            "Multi-brand DTC normalization and predictive maintenance",
            "Multi-agent conditional routing and Fleet Copilot tool calling",
            "Human-in-the-loop approvals, override reasons, and auditability",
        ],
        "source_accuracy_notes": (
            "MSK, Managed Flink, EKS, Bedrock, pgvector, DynamoDB, SQS, and EventBridge belong to the "
            "proposed/reference architecture unless separately confirmed as deployed."
        ),
    },
    {
        "slug": "ava-chatbot",
        "name": "AVA Chatbot",
        "domain": "Automotive Engineering Multimodal Knowledge Assistant",
        "cloud_platform": "Microsoft Azure Context",
        "business_problem": (
            "Build a domain-specific assistant for automotive engineering knowledge and standards "
            "using PDF, scanned image, and text processing with retrieval."
        ),
        "implemented_architecture_json": [
            "Backend & orchestration: Python, FastAPI, LangChain",
            "Document & OCR extraction: PyMuPDF (PDF) and EasyOCR (scanned images)",
            "Vector retrieval & embeddings: FAISS vector index, Hugging Face Transformers, PyTorch",
            "Agent routing: Dynamic tool selection classifying input type across OCR, document parsing, FAISS retrieval, and reasoning",
            "Grounding: RAG + agent reasoning and grounding validation in Azure-hosted project context",
        ],
        "proposed_architecture_json": [
            "Specific Azure resources such as Azure AI Search, Blob Storage, Key Vault, and Azure Monitor must not be claimed as confirmed deployed without separate verification.",
        ],
        "main_workflow_json": [
            "User provides a PDF document, scanned image, or question.",
            "Dynamic tool selection routes input to PyMuPDF, EasyOCR, or FAISS retrieval.",
            "Text and visual OCR regions are normalized and embedded via Transformers/PyTorch.",
            "FAISS performs similarity retrieval over indexed chunks.",
            "LLM synthesizes a knowledge-grounded answer.",
        ],
        "interview_focus_json": [
            "Multimodal document intelligence pairing PyMuPDF with EasyOCR",
            "Dynamic tool selection based on input classification",
            "FAISS local vector indexing vs. managed search services",
            "Retrieval quality and grounding validation",
        ],
        "source_accuracy_notes": (
            "Exact Azure resources such as Azure AI Search, Blob Storage, Key Vault, and Azure Monitor "
            "must not be claimed as deployed without confirmation."
        ),
    },
    {
        "slug": "vehicle-health-maintenance",
        "name": "Vehicle Health Maintenance",
        "domain": "Predictive Vehicle & Equipment Health Maintenance",
        "cloud_platform": "Python / SQL Time-Series ML (plus Azure ML / Edge POC context)",
        "business_problem": (
            "Forecast potential failures in vehicle and tractor components ahead of unplanned breakdowns "
            "using multi-sensor telemetry to improve uptime and maintenance efficiency."
        ),
        "implemented_architecture_json": [
            "Telemetry & sensor streams: ECU, Engine, Radiator, and Transmission hub sensors (Escorts Kubota Tractor Predictive Maintenance)",
            "Stack: Python, SQL, Scikit-learn, Pandas, NumPy, Matplotlib, Seaborn, Time-series forecasting",
            "Verified outcome: Reduced unexpected breakdowns by 30%, leading to cost savings and improved operational efficiency",
            "Related manufacturing predictive maintenance: Time-series sensor predictive maintenance and edge MVP architecture (Python, TensorFlow, FastAPI, Docker, Azure ML)",
        ],
        "proposed_architecture_json": [
            "Real-time cloud streaming buses (AWS IoT Core / MSK), SageMaker RUL pipelines, and automated LangGraph maintenance dispatch represent the modern cloud-agentic evolution (FleetPulse Nexus) rather than the historical Escorts Kubota ML implementation.",
        ],
        "main_workflow_json": [
            "Collect time-series telemetry from ECU, Engine, Radiator, and Transmission hub sensors via SQL and Pandas.",
            "Normalize readings and extract temporal health indicators.",
            "Train and evaluate Scikit-learn predictive maintenance models to flag component failure risk.",
            "Trigger proactive maintenance scheduling prior to component breakdown.",
        ],
        "interview_focus_json": [
            "Multi-sensor time-series modeling across ECU, engine, radiator, and transmission data",
            "Handling telemetry noise, missing readings, and failure class imbalance",
            "Delivering the verified 30% reduction in unexpected breakdowns",
            "Bridging classical Scikit-learn predictive maintenance with modern agentic RUL platforms",
        ],
        "source_accuracy_notes": (
            "Only claim the verified 30% reduction in unexpected breakdowns from the Escorts Kubota tractor "
            "predictive maintenance project. Do not invent fleet counts or unverified monetary savings."
        ),
    },
]


DEFAULT_APP_SETTINGS: dict[str, tuple[object, bool]] = {
    "openai_responses_model": (settings.openai_responses_model, False),
    "openai_fast_model": (settings.openai_fast_model, False),
    "openai_transcription_provider": (settings.openai_transcription_provider, False),
    "openai_transcription_model": (settings.openai_transcription_model, False),
    "openai_tts_model": (settings.openai_tts_model, False),
    "openai_tts_voice": (settings.openai_tts_voice, False),
    "openai_embedding_model": (settings.openai_embedding_model, False),
    "auto_generate_answers": (True, False),
    "auto_speak_questions": (True, False),
    "auto_speak_feedback": (False, False),
    "require_explicit_audio_consent": (True, False),
    "mic_device_id": (None, False),
    "system_audio_device_id": (None, False),
    "window_opacity": (1.0, False),
    "always_on_top": (False, False),
    "compact_mode": (False, False),
    "shortcuts": (
        {
            "toggle_compact": "CommandOrControl+Shift+Space",
            "toggle_always_on_top": "CommandOrControl+Shift+A",
            "toggle_pause_resume": "CommandOrControl+Shift+R",
            "toggle_visibility": "CommandOrControl+Shift+H",
        },
        False,
    ),
}


def seed_initial_data(db: Session) -> None:
    """Idempotently seed the 6 editable project knowledge profiles and default settings."""
    for profile_data in SEEDED_PROJECT_PROFILES:
        existing = db.scalar(
            select(ProjectProfile).where(ProjectProfile.slug == profile_data["slug"])
        )
        if existing is None:
            db.add(ProjectProfile(**profile_data, is_seeded=True))

    for key, (value, is_secret) in DEFAULT_APP_SETTINGS.items():
        existing_setting = db.scalar(select(AppSetting).where(AppSetting.key == key))
        if existing_setting is None:
            db.add(AppSetting(key=key, value_json=value, is_secret=is_secret))

    db.commit()
