# Vehicle Health Maintenance — Predictive Maintenance & Sensor Analytics

- **Profile Key:** `vehicle-health-maintenance`
- **Cloud / Platform:** Python / SQL / Time-Series ML (Escorts Kubota foundation, complemented by equipment time-series predictive maintenance & FleetPulse Nexus context)
- **Domain:** Predictive Vehicle & Equipment Health Maintenance
- **Source Status:** Strictly verified historical project facts from CV — never fabricate metrics or unconfirmed infrastructure.

## Business Problem
Forecast potential failures in critical vehicle/tractor components ahead of unexpected breakdowns using multi-sensor telemetry so maintenance teams can intervene proactively and reduce downtime.

## Implemented & Confirmed Context (Escorts Kubota — Tractor Predictive Maintenance)
- **Sensor Telemetry Sources:** ECU, Engine, Radiator, and Transmission hub sensor streams
- **Core Stack:** Python, SQL, Scikit-learn, Pandas, NumPy, Matplotlib, Seaborn, Time-series modeling
- **Measured Verified Outcome:** Reduced unexpected breakdowns by **30%**, contributing to significant cost savings and increased operational efficiency.
- **Related Industrial Predictive Maintenance Experience:** Designed time-series sensor predictive maintenance models for manufacturing equipment (Applied Materials via HCL Tech using Python, TensorFlow, FastAPI, Docker, Azure ML) and later evolved cloud-native agentic vehicle health workflows in FleetPulse Nexus.

## Main Workflow
1. Collect and align multi-sensor time-series data across ECU, engine, radiator, and transmission hub signals using SQL and Pandas.
2. Engineer temporal degradation features and anomaly indicators.
3. Train and validate supervised/time-series classification and failure forecasting models in Scikit-learn.
4. Flag at-risk components early so maintenance actions occur prior to unplanned breakdown.

## Proposed / Target Architecture (Extensions)
- Cloud-native real-time streaming ingestion (AWS IoT Core / Kafka), RUL estimation on SageMaker, and multi-agent LangGraph maintenance coordination represent the evolved target/modern architecture (implemented separately in FleetPulse Nexus) rather than the original Escorts Kubota batch/time-series stack.

## Interview Focus
Multi-sensor time-series feature engineering, handling noisy diagnostic telemetry and class imbalance, translating ML failure forecasts into maintenance cost reduction (verified 30% breakdown reduction), and evolving classical ML predictive maintenance into modern agentic systems.
