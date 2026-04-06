# DAO Digital Twin Bridge

DAO Digital Twin Bridge is a curated public-edition node from the Sampo AI OS ecosystem. It provides the telemetry-facing interoperability layer behind DAO Hub's digital-twin surfaces: asset twins, semantic mappings, state versioning, anomaly detection, and simulated synchronisation across platforms.

This repository should be read as a standalone node around DAO Hub, not as the hub itself. DAO Hub remains the orchestration center. This node provides one concrete telemetry subsystem that the hub can point to for industrial state visibility and semantic asset coordination.

See `PUBLIC_EDITION_SCOPE.md` for what is included here and what was intentionally left out.

![Python](https://img.shields.io/badge/Python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-service-009688)
![Docker](https://img.shields.io/badge/Docker-ready-blue)

## What This Node Does

The public edition exposes five core capability groups:

1. Digital twin registry
   Create and inspect twins for industrial or infrastructure assets.

2. Telemetry ingestion
   Ingest readings, update current twin state, and preserve state history snapshots.

3. Semantic interoperability
   Translate source telemetry into AAS-oriented property shapes using configurable mappings.

4. Anomaly detection
   Detect statistical outliers over recent telemetry windows and surface them as anomaly events.

5. Sync simulation
   Trigger synchronisation events to downstream platforms with hashed payload tracking.

## Capability Summary

- twin lifecycle and submodel management
- state hashing and delta history
- semantic mapping between source standards and AAS-aligned properties
- seeded example twins for local evaluation
- anomaly detection over telemetry windows
- dashboard summary endpoint for aggregate node state
- Docker and local dev workflow suitable for portfolio review

## Architecture Overview

The public edition is intentionally compact.

- `main.py` contains the API, models, seeding logic, anomaly detection, and semantic mapping pipeline
- `tests/test_api.py` validates the public API surface against a local SQLite database
- `seed_twins.py` provides an optional extra data seeding script

## Quick Start

### Docker

This is the fastest way to run the node.

```bash
docker compose up --build
```

By default, the service is published on `http://localhost:18008`.

Swagger UI:

```text
http://localhost:18008/docs
```

Health check:

```text
http://localhost:18008/health
```

Stop the stack:

```bash
docker compose down
```

### Local Development

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the API:

```bash
uvicorn main:app --reload --port 18008
```

Run tests:

```bash
pytest -q
```

Optionally add more illustrative data:

```bash
python seed_twins.py
```

## Configuration

The service is configured through environment variables.

- `APP_PORT`
- `DATABASE_URL`
- `SECRET_KEY`
- `ACCESS_TOKEN_EXPIRE_MINUTES`

The shipped defaults are for local demo use only.

## Authentication

The API uses Bearer tokens.

1. Request a token from `POST /api/v1/auth/token`
2. Use the returned access token for protected endpoints

Seeded local credentials:

- username: `admin`
- password: `changeme`

Example using `application/x-www-form-urlencoded`:

```text
username=admin&password=changeme
```

## Main Endpoints

Protected endpoints:

- `POST /api/v1/auth/register`
- `POST /api/v1/twins`
- `GET /api/v1/twins`
- `GET /api/v1/twins/{twin_id}`
- `PUT /api/v1/twins/{twin_id}/state`
- `POST /api/v1/twins/{twin_id}/submodels`
- `GET /api/v1/twins/{twin_id}/state/history`
- `POST /api/v1/telemetry/ingest`
- `GET /api/v1/telemetry/{twin_id}`
- `POST /api/v1/semantic/mappings`
- `GET /api/v1/semantic/mappings`
- `POST /api/v1/semantic/translate`
- `GET /api/v1/semantic/concepts`
- `GET /api/v1/anomalies`
- `PATCH /api/v1/anomalies/{anomaly_id}/resolve`
- `POST /api/v1/sync/trigger/{twin_id}`
- `GET /api/v1/sync/events`
- `GET /api/v1/dashboard`

Public endpoint:

- `GET /health`

## Example Telemetry Payload

```json
{
  "twin_id": 1,
  "source_platform": "opcua_gateway",
  "source_schema": "IEC61360",
  "readings": [
    {"property_name": "temperature", "value": 61.4, "unit": "C"},
    {"property_name": "vibration", "value": 3.1, "unit": "m/s2"}
  ]
}
```

## Relationship To DAO Hub

This repository is one Wave 1 satellite around DAO Hub.

Public narrative:

- DAO Hub is the ecosystem center
- DAO Digital Twin Bridge is a specialized telemetry and interoperability node
- both were developed within Sampo AI OS

That structure lets the hub remain the flagship while this repo shows a concrete industrial-state subsystem behind its digital-twin outputs.
