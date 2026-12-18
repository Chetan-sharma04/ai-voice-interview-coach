# BeetleBot — Enterprise Agentic RAG Chatbot Platform (AWS)

- **Profile Key:** `beetlebot`
- **Cloud / Platform:** AWS / Kubernetes Context
- **Domain:** Enterprise Agentic RAG Chatbot
- **Source Status:** Confirmed project technologies + explicit target-architecture boundaries.

## Business Problem
Build an enterprise conversational AI platform that supports asynchronous document ingestion, grounded knowledge retrieval, multi-turn conversational memory, tool calling across enterprise APIs, and observable AI workflows.

## Implemented & Confirmed Technologies & Capabilities
- **Backend & Orchestration:** Python, FastAPI, LangChain, LangGraph
- **Agent Pattern:** Planner–Executor–Retriever workflow with MCP-inspired tool-calling interfaces and session/contextual memory
- **LLM Gateway:** Model routing, fallback strategies, tool selection, and token optimization
- **Ingestion Pipeline:** Kafka-based asynchronous document upload, extraction, chunking, and embedding pipeline
- **Vector Storage:** Vector retrieval using MongoDB-compatible DocumentDB storage
- **Observability & Runtime Context:** Prometheus, Grafana, OpenTelemetry, Langfuse, Docker, Kubernetes, Argo Workflows

## Main Workflow
1. User uploads enterprise documents.
2. Kafka decouples upload from asynchronous extraction, chunking, and embedding workers.
3. Vector indexes are updated for grounded retrieval.
4. User submits a query through FastAPI and the LLM Gateway.
5. LangGraph coordinates planning, retrieval, and enterprise tool execution with failure handling and retries.
6. Grounded response is returned while OpenTelemetry, Prometheus, Grafana, and Langfuse capture traces and metrics.

## Proposed / Target Architecture (Not Confirmed Deployed)
- Managed AWS services including Amazon EKS, Amazon MSK, Amazon S3, Amazon RDS, AWS WAF, and Amazon Bedrock appeared in the proposed AWS target architecture and must not be claimed as automatically verified production deployments without confirmation.

## Interview Focus
Agentic RAG, LangGraph planner–executor–retriever orchestration, Kafka asynchronous ingestion vs. synchronous APIs, LLM Gateway routing and fallback, session memory, and OpenTelemetry + Langfuse observability.
