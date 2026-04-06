# Public Edition Scope

This folder contains the curated public-edition version of the Digital Twin IoT Bridge node that sits around DAO Hub inside the Sampo AI OS ecosystem.

This node is published separately because it gives DAO Hub a physical-world telemetry layer: digital twins, semantic mappings, anomaly detection, and synchronisation events that connect governance to real infrastructure state.

## Included

This public edition intentionally includes:

- a working FastAPI backend for digital twins, telemetry, anomalies, semantic mappings, and sync events
- seeded sample twins and telemetry history for fast local evaluation
- Docker runtime files and local development setup
- a small automated test suite for the public API surface
- documentation that explains the node's role relative to DAO Hub

## Intentionally Excluded

This repository does not include:

- the placeholder HTML template from the original snapshot
- any deeper private orchestration logic beyond this node boundary
- unpublished ecosystem planning, sales, or strategy artifacts
- broader private implementation layers that would reveal disproportionate IP relative to portfolio value

## Narrative Role

In public ecosystem terms:

- DAO Hub remains the orchestration center
- this repository is one telemetry and interoperability node around that center
- both were developed within Sampo AI OS

## Safety And Operational Notes

The public edition removes hard-coded deployment secrets and uses environment-based configuration.

Seeded data is included only to make local review easier and should be treated as illustrative demo data rather than production telemetry.
