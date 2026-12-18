# Lastenheft Assistant — GenAI Specification Document Generation (Red Hat OpenShift)

- **Profile Key:** `lastenheft-assistant`
- **Cloud / Platform:** Red Hat OpenShift / Kubernetes
- **Domain:** GenAI Engineering Specification Document Generation
- **Source Status:** Confirmed technical context + explicit cluster-detail boundaries.

## Business Problem
Generate structured engineering specification documents (Lastenheft) from complex functional and system requirements using an LLM-supported document intelligence workflow with quality checks.

## Implemented & Confirmed Technical Context
- **LLM & Framework:** OpenAI GPT-4o, LangChain, Python, FastAPI
- **Structured Contracts:** Pydantic structured output validation
- **Agentic Workflow:** Planner–Executor workflow with reflection and self-correction loops
- **Quality & Tooling:** Evaluation-driven feedback loops and MCP-style tool augmentation for validation, formatting, and enrichment
- **Hosting & Security:** Red Hat OpenShift / Kubernetes, JWT Auth, async processing
- **Observability & Feature Control:** OpenTelemetry, Prometheus, Grafana, Unleash feature flags

## Main Workflow
1. Engineering user submits requirements.
2. Planner decomposes requirements into structured specification tasks.
3. Executor generates specification sections using GPT-4o.
4. Pydantic validates structured output contracts.
5. Reflection and self-correction loops inspect completeness and refine sections before delivering the final specification document.

## Proposed / Target Architecture (Not Confirmed Deployed)
- Specific OpenShift namespace names, ingress routes, storage classes, or horizontal pod autoscaling rules beyond the confirmed OpenShift hosting context must not be fabricated.

## Interview Focus
Planner–Executor–Reflection loops, Pydantic contract enforcement, evaluation-driven feedback, Unleash feature flags for prompt/model rollouts, and OpenShift Kubernetes deployment with OpenTelemetry monitoring.
