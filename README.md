# Logistics API Scenario Monitor

**Version-aware synthetic monitoring for transactional logistics APIs.**

Python 3.11+ · SQLite / WAL · REST / HTTPS · Cron · Java 17 / Android · Firebase Cloud Messaging

[Architecture](docs/ARCHITECTURE.md) · [API adapter contract](docs/API_CONTRACT.md) · [Alert policy](docs/ALERT_POLICY.md) · [Deployment](docs/DEPLOYMENT.md) · [Security](SECURITY.md) · [Validation](docs/VALIDATION.md)

## Why scenario monitoring?

A successful health check does not prove that a logistics transaction can complete. A quote may succeed while order submission fails; an asynchronous order may return an accepted receipt without ever producing a contract; a cancellation acknowledgement may arrive before the cancellation is committed. A reliable observability system must separate transport availability, business semantics and evidence of final state.

This repository provides a carrier-neutral reference implementation of a scheduled synthetic monitoring platform. It runs **two independent API generations (V3 and V4)** in parallel. Each minute it schedules four distinct probes per generation: pricing, order creation, barcode tracking and cancellation. The asynchronous order lifecycle is reconciled separately, with bounded retries, identity-aware cancellation verification, and durable notification delivery. An authenticated web dashboard and a native Android application surface service evidence, coverage and incident transitions.

> **Safety and scope:** This is an independently generalized reference implementation, not a copy of a live integration. The API contract is illustrative and fully executable against the included local mock. No carrier-specific API endpoints, business codes, customer records, accounts, credentials or production fixtures are distributed. Live mode requires an authorized adapter, explicit mutation approval, dedicated synthetic fixtures and a private deployment review. Never direct this project at real customer shipments.

## Capabilities

| Domain | Implementation |
| --- | --- |
| Multi-version probes | Eight independent minute signals across V3 and V4; no shared incident counters |
| Transactional scenarios | Same-slot pricing prerequisite, unique order reservation, fixed tracking anchor, eligible cancellation candidate |
| Synchronous / asynchronous APIs | V3 returns order identity; V4 may return an accepted receipt and reconcile contract issuance later |
| Lifecycle reconciliation | Per-order contract polling, authenticated callback hints, correlation lookup for uncertain writes and bounded review handoff |
| Safe mutations | Durable slot and mutation reservations, correlation/idempotency keys, no automatic replay of ambiguous writes, triple-lookup preflight |
| Cancellation evidence | Separate HTTP acknowledgement and final business-state proof, receipt projection integrity, exact identity and status checks |
| Incident detection | Per-service state machine, configurable latency policy, distinct missing/blocked evidence, deduplicated event transitions |
| Notifications | Durable per-destination outbox, FCM HTTP v1 delivery to registered Android devices, optional generic HTTPS webhook |
| Web dashboard | Eight minute-level heatmaps, response/coverage KPIs, mean and p95 latency, incident history, contract lifecycle, follow-up and CSV archive |
| Android | Native service cards and minute grids, authenticated HTTPS API, Android Keystore credential storage, push notification registration |
| Operations | POSIX cron, a loopback-only local demo, configuration templates, integration tests, CI and a security checklist |

## System architecture

```mermaid
flowchart LR
    C[Minute cron scheduler] --> A[Shared token manager]
    C --> W3[V3 independent workers]
    C --> W4[V4 independent workers]
    A --> W3
    A --> W4
    W3 --> G[Versioned API adapter]
    W4 --> G
    G --> R[Authorized logistics API or local mock]
    W3 --> D[(Evidence and order store)]
    W4 --> D
    H[Signed callback hints] --> D
    D --> Q[Contract reconciliation]
    D --> V[Cancellation verification]
    Q --> G
    V --> G
    Q --> D
    V --> D
    D --> I[Incident evaluator]
    I --> O[Durable notification outbox]
    O --> F[FCM HTTP v1]
    O --> X[Optional HTTPS webhook]
    D --> B[Authenticated report API]
    B --> U[Web dashboard]
    B --> M[Native Android client]
    F --> M
```

### Minute scenario lifecycle

```mermaid
sequenceDiagram
    participant C as Cron
    participant P as Pricing worker
    participant S as Create worker
    participant A as Versioned adapter
    participant D as Evidence store
    participant V as Lifecycle worker
    C->>P: Start version-specific minute slot
    P->>D: Reserve unique pricing sample
    P->>A: Request synthetic quote
    A-->>P: Valid quote or measured failure
    P->>D: Persist quote and evidence
    C->>S: Start independent create slot
    S->>D: Check same-minute quote and reserve write
    alt Prerequisites valid and writes approved
        S->>A: Create once with correlation and idempotency key
        A-->>S: Accepted receipt or uncertain result
        S->>D: Persist normalized receipt or uncertainty
    else Precondition unavailable
        S->>D: Record BLOCKED (no create request)
    end
    C->>V: Poll contract and verify identity
    V->>A: Read-only reconciliation
    V->>D: Record verified or insufficient evidence
```

Tracking is deliberately independent of current order creation: a configured reference barcode checks tracking availability even if creation fails. Cancellation operates only on approved monitor-generated orders whose receipt, contract and current state agree. Each minute is reserved exactly once per version/service. An uncertain historical write never blocks new minute reservations.

## Evidence and notification policy

| Signal | Warning | Critical | Recovery |
| --- | ---: | ---: | ---: |
| Pricing | 3 | 6 | 2 |
| Order creation | 3 | 6 | 2 |
| Barcode tracking | 3 | 6 | 2 |
| Cancellation | 15 | 30 | 2 |
| Contract absence (per order) | 6 eligible retries | 12 eligible retries | No recovery notification |

Thresholds count consecutive valid observations, not wall-clock intervals. A warning and a critical event are emitted at most once per incident. Recovery is emitted only after a critical incident and two consecutive good observations. Missing, blocked, unfinished and unverified evidence break consecutive streaks but do not declare an API outage or recovery.

A latency above **6000 ms** is recorded as `SLOW`. By default, only pricing uses latency as an alert trigger; `slow_alert_services` makes the behavior explicit and configurable for the other three services. Contract polling is scheduled in five-minute UTC slots; the initial check does not increment the absence streak, and unresolved accepted orders expire after 24 hours or the configured implementation limit of 288 total checks. The independent verification worker can still revisit expired records. See the [complete policy](docs/ALERT_POLICY.md).

**Coverage is not availability.** A minute with no valid result is grey rather than red or green. The dashboard calculates observed coverage separately from measured success. A cancellation response can be `HTTP_OK` while the order remains in the follow-up list. A manual review exclusion changes visibility, never the underlying proof.

## Quick start — entirely local

Requirements: Python 3.11 or later, a POSIX environment (Linux or macOS), and three terminal sessions. Windows users can use WSL. No external API or Firebase account is required for the local demo.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export MONITOR_CONFIG="$PWD/config/demo.json"
python -m monitor init
```

Terminal 1 (local mock provider):

```bash
source .venv/bin/activate
python -m monitor.mock
```

Terminal 2 (web server):

```bash
source .venv/bin/activate
python -m monitor --config config/demo.json web
```

Terminal 3 (parallel V3/V4 demo scenarios):

```bash
source .venv/bin/activate
python -m monitor --config config/demo.json demo-loop
```

Open `http://127.0.0.1:8080`. The demo API listens only on `127.0.0.1:8081`. The loop records real requests against the synthetic local API, not pre-populated performance numbers. The dashboard uses completed minutes only, so the first samples become visible in the next minute. V4 contract issuance is asynchronous by design. Stop the processes with Ctrl+C. Mock order state is in memory; use a fresh state directory for a fresh demo after restarting the mock.

To run exactly one cycle instead, use `python -m monitor --config config/demo.json cycle`. For independent scheduled processes rather than the convenience demo loop, use the commands in [deploy/crontab.example](deploy/crontab.example).

## Private deployment

1. Copy `config/config.example.json` to the ignored `config/config.json` and `config/runtime.env.example` to the ignored `config/runtime.env`. Keep the runtime files and state directory private.
2. Implement the authorized provider mapping in `monitor/adapter.py` using the [reference contract](docs/API_CONTRACT.md). Blank credentials are intentionally not usable. Set your own dedicated synthetic quote/order fixtures and tracking anchors. Confirm receipt semantics, cancellation ownership checks, timeout handling, idempotency and contract proof on a sandbox first.
3. Initialize the schema and key with `deploy/run-worker.sh init`; validate authentication using `deploy/run-worker.sh auth`. Do not enable mutations until the integration review is complete. `enable_mutations` defaults to `false` in the live template.
4. Install the example cron schedule after adjusting the installation path and validating rate limits. Each primary signal has its own cron entry, while authentication and background reconciliation are separate. The evaluator and notification sender have four scheduled opportunities per minute.
5. Run the web service as an unprivileged user behind a properly configured HTTPS reverse proxy. The reference HTTP process binds to loopback. Provision a high-entropy private dashboard bearer token, separate callback signing secret, and optional notification configuration. Do not expose the demo server.

The full [deployment guide](docs/DEPLOYMENT.md) includes schedule offsets, verification checks, a systemd example and manual review procedures.

## Android and Firebase

The `android/` directory contains the complete native Java application source, Gradle build configuration, manifest, and resources. It consumes the same authenticated reporting API as the web dashboard. HTTPS is required; the client refuses redirects and does not include a built-in endpoint or token. It stores the access token using AES-GCM with an Android Keystore key, and supports notification permission, device registration and revocation.

Build using JDK 17, Android SDK 36 and Gradle 8.11.1 (or the corresponding supported Android Studio configuration):

```bash
cd android
gradle :app:assembleDebug
```

For push delivery, create your own Firebase Android application for `io.github.logisticsmonitor`, place its private `google-services.json` at `android/app/google-services.json` (ignored), install `requirements-fcm.txt` on the server and configure the FCM project and service account path privately. Enter the HTTPS dashboard origin and your dashboard token in the app, then enable push notifications. The app builds without the configuration and leaves push disabled until it is supplied. No APK, signing key or Firebase project configuration is committed. The Android build and real FCM delivery need verification in an appropriately configured environment.

## Repository map

```text
.
├── monitor/                 # API adapter, workers, persistence, policies, web API, demo mock
├── database/schema.sql      # Empty schema, uniqueness constraints and evidence tables
├── web/                     # Responsive web dashboard (HTML / CSS / JS)
├── android/                 # Java / Gradle native Android client
├── config/                  # Blank private configuration and safe local demo
├── deploy/                  # Cron schedule, worker launcher, service examples
├── docs/                    # Architecture, contract, policy, deployment, validation
├── tests/                   # Deterministic state-machine and local integration tests
├── scripts/                 # Release and test helpers
├── .github/workflows/       # Backend tests and Android build workflow
├── README.md
├── SECURITY.md
└── CONTRIBUTING.md
```

## Testing and verification

```bash
python -m unittest discover -s tests -v
python -m compileall -q monitor
node --check web/app.js
sh -n deploy/run-worker.sh
python scripts/check_release.py
```

The integration suite starts ephemeral loopback HTTP services and isolated SQLite databases. Tests exercise both API generations, the actual request/response path, deduplication, blocked versus failed probes, contract absence, receipt integrity, cancellation proof, manual visibility review, incident independence, delivery state, encrypted token storage and callback authentication. No real API or external notification request is required by these tests. The CI workflow is provided but its remote execution has not yet been observed. See [validation](docs/VALIDATION.md) for what was and was not tested.

## Design boundaries

This version intentionally chooses a portable Python/SQLite backend and a new native Android client. It is not a drop-in replacement for any private PHP/MySQL installation, and it does not migrate historical databases. The adapter contract, fixtures and status vocabulary are newly defined generic examples. A live integration must independently verify provider-specific semantics, cancellation safety and authorization. A callback is only a hint; no callback, empty response or HTTP status alone proves final business state. The reference delivery pipeline is at-least-once; exactly-once external delivery cannot be guaranteed. Hosting capacity, actual throughput and Android/FCM behavior must be measured in the target environment.

## Responsible use and publication

Use this project only with authorized test accounts, dedicated synthetic shipments and a verified cleanup procedure. Treat the runtime database, credential store and exports as sensitive. The included reference implementation contains no organization-specific assets or operational data. No open-source license has been assigned automatically; select a license only after confirming the necessary publication rights. See [SECURITY.md](SECURITY.md) and [NOTICE.md](NOTICE.md).
