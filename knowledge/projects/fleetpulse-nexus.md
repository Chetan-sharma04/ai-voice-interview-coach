# FleetPulse Nexus — Agentic Fleet Intelligence & Predictive Maintenance (AWS)

- **Profile Key:** `fleetpulse-nexus`
- **Cloud / Platform:** Amazon Web Services (AWS)
- **Domain:** Agentic Fleet Intelligence & Vehicle Uptime
- **Source Status:** Confirmed AWS & LangGraph architecture + explicit target-service boundaries.

## Business Problem
Identify vehicles at risk using streaming telemetry and diagnostic trouble codes (DTCs), estimate Remaining Useful Life (RUL), identify likely failing components, and recommend maintenance actions with human governance.

## Implemented & Confirmed Architecture
- **Telemetry Ingestion:** AWS IoT Core
- **Application Hosting:** Amazon ECS
- **Predictive ML:** Amazon SageMaker for numerical Remaining Useful Life (RUL) execution
- **Database:** Amazon RDS for PostgreSQL
- **Agent Orchestration:** LangGraph multi-agent orchestration with conditional routing:
  - Vehicle Health Agent
  - Risk Agent
  - Root Cause Agent
  - Maintenance Planning Agent
  - Workshop Coordination Agent
  - Alert Agent
  - Fleet Copilot (natural-language tool calling for diagnosis, workshop & spare-parts lookup, and part-order drafting)
- **Domain Capabilities:** Unified cross-brand DTC taxonomy normalization, human-in-the-loop (HITL) approval gates with audit trails and override reasons, role-based Fleet Manager and Workshop Lead views, and WhatsApp driver notifications & workshop booking with parts-availability-driven ETA.

## Main Workflow
1. Vehicle telemetry and DTCs arrive via AWS IoT Core.
2. Data is normalized across the unified cross-brand DTC taxonomy.
3. Amazon SageMaker predicts vehicle failure risk and RUL.
4. LangGraph coordinates specialist agents for root-cause analysis and maintenance planning.
5. Human approval gate captures manager sign-off or override reasons before notifications, calls, or parts orders execute.
6. Workshop coordination and WhatsApp driver notifications follow with persistent audit logs in RDS PostgreSQL.

## Proposed / Target Architecture (Not Confirmed Deployed)
- Amazon MSK, Managed Flink, Amazon EKS, Amazon Bedrock, pgvector, DynamoDB, SQS, and EventBridge belong to the proposed/reference target architecture unless separately confirmed as deployed.

## Interview Focus
Separating deterministic numerical ML (SageMaker RUL) from agentic reasoning (LangGraph), cross-brand DTC normalization, HITL governance and auditability, and streaming vs. synchronous telemetry handling.
