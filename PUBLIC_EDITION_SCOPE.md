# Public Edition Scope

This folder contains the public repository version of the Digital Twin IoT Bridge node that sits around DAO Hub inside the Sampo AI OS ecosystem.

This node is published separately because it gives DAO Hub a physical-world telemetry layer: digital twins, semantic mappings, anomaly detection, and synchronisation events that connect governance to real infrastructure state.

## Repository Focus

This repository includes:

- a working FastAPI backend for digital twins, telemetry, anomalies, semantic mappings, and sync events
- seeded sample twins and telemetry history for fast local evaluation
- Docker runtime files and local development setup
- a small automated test suite for the public API surface
- documentation that explains the node's role relative to DAO Hub

## Repository Boundary

This repository focuses on the telemetry, semantic mapping, and anomaly-detection application surface rather than every surrounding platform component.

## Narrative Role

In public ecosystem terms:

- DAO Hub remains the orchestration center
- this repository is one telemetry and interoperability node around that center
- both were developed within Sampo AI OS

## Safety And Operational Notes

The public edition removes hard-coded deployment secrets and uses environment-based configuration.

Seeded data is included only to make local review easier and should be treated as illustrative demo data rather than production telemetry.
