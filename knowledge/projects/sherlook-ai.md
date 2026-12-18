# Sherlook AI 2.0 — Enterprise Procurement Intelligence (Azure)

- **Profile Key:** `sherlook-ai`
- **Cloud / Platform:** Microsoft Azure
- **Domain:** Enterprise Procurement Intelligence
- **Source Status:** Confirmed project facts + explicit boundary between implemented and proposed components.

## Business Problem
Build a procurement intelligence platform that processes enterprise procurement records (including source Excel procurement data and RFPs) and supports supplier comparison, functional comparison, and rate benchmarking.

## Implemented & Confirmed Architecture
- **Frontend:** React (TypeScript)
- **Backend:** Python FastAPI
- **Application Hosting:** Azure App Service
- **Background Processing:** Azure Functions
- **LLM:** Azure OpenAI
- **Search & Retrieval:** Azure AI Search (semantic and vector retrieval)
- **Database:** Azure PostgreSQL
- **Document Storage:** Azure Blob Storage Gen2
- **Human-in-the-Loop Governance:** Buyer review workflows supporting approve, skip, and rerun decisions.
- **Modular Retrieval & Analysis:** Standardized retrieval tools and modular procurement analysis for supplier ranking and grounded insight generation.

## Main Workflow
1. Buyer submits a procurement request.
2. FastAPI backend receives and validates the request.
3. Source Excel procurement records and documents are ingested, extracted, and normalized.
4. Azure AI Search performs semantic and vector retrieval over vendor and procurement context.
5. Azure OpenAI synthesizes supplier comparisons and rate benchmarking insights.
6. Users review outputs and approve, skip, or rerun analysis modules.

## Proposed / Target Architecture (Not Confirmed Deployed)
- Azure Service Bus for asynchronous case queuing.
- Managed Redis for live progress caching.
- Explicit LangGraph supervisor state machine across modular procurement workers.
- API Management (APIM) gateway governance.

## Interview Focus
Excel data normalization challenges, supplier comparison, hybrid semantic vs. vector retrieval in Azure AI Search, PostgreSQL relational state vs. search index separation, human-in-the-loop review gates, and trade-offs of adding Service Bus / Redis / LangGraph supervision.
