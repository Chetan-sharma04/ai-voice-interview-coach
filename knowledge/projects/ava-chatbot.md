# AVA Chatbot — Multimodal Document Intelligence Assistant (Azure)

- **Profile Key:** `ava-chatbot`
- **Cloud / Platform:** Microsoft Azure Context
- **Domain:** Automotive Engineering Multimodal Knowledge Assistant
- **Source Status:** Confirmed technical pipeline + explicit Azure resource boundaries.

## Business Problem
Build a domain-specific assistant for automotive engineering knowledge and standards capable of understanding native PDFs, scanned images, and text queries through dynamic retrieval and OCR pipelines.

## Implemented & Confirmed Technical Context
- **Backend & Orchestration:** Python, FastAPI, LangChain
- **Document & OCR Extraction:** PyMuPDF (native PDF parsing) and EasyOCR (scanned documents and images)
- **Vector Retrieval & Deep Learning:** FAISS vector index, Hugging Face Transformers, PyTorch embeddings
- **Agentic Routing:** Dynamic tool selection classifying input payloads and routing across OCR, document parsing, FAISS retrieval, and LLM reasoning via an MCP-inspired tool orchestration layer
- **Grounding:** RAG combined with agent reasoning and grounding validation
- **Hosting Context:** Azure-hosted project context

## Main Workflow
1. User uploads a PDF, scanned image, or asks a natural-language question.
2. Input classification selects appropriate extraction/retrieval tools dynamically.
3. PyMuPDF extracts native PDF content and EasyOCR extracts text from images/scans.
4. Extracted chunks are embedded with Transformers/PyTorch and indexed in FAISS.
5. Top-k context is retrieved and synthesized into a knowledge-grounded response.

## Proposed / Target Architecture (Not Confirmed Deployed)
- Specific Azure resource instances such as Azure AI Search, Blob Storage, Key Vault, and Azure Monitor must not be claimed as confirmed deployed resources without separate verification.

## Interview Focus
Dynamic multimodal tool routing, pairing PyMuPDF with EasyOCR for digital vs. scanned documents, FAISS vector indexing trade-offs vs. managed vector databases, and grounding validation.
