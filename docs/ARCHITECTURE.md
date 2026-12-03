# Architecture and invariants

## Boundaries

- **Transport adapter:** one neutral API contract and normalized identity projection; no provider-specific status codes or routes in core policy.
- **Scheduler:** independent V3/V4 and per-service minute reservations. Auth, contract reconciliation, cancellation proof, incident evaluation and notification delivery are separate work streams.
- **Persistence:** SQLite WAL, unique `(version, service, slot)` evidence, unique `(version, slot)` order reservations, one account token cache, durable events/deliveries and review batches.
- **Lifecycle:** normalized accepted receipt + hash, optional asynchronous order ID, contract evidence, cancellation reservation and HTTP acknowledgement, independent three-lookup final proof.
- **Presentation:** authenticated report JSON, recent follow-up/archives/contract observations, full CSV archive, browser dashboard and native Android UI.

## Core invariants

1. Only a successfully reserved minute can emit a primary probe. A missing quote, invalid token or disabled writes produces `BLOCKED`, not a synthetic API response.
2. A create reservation is persisted before network I/O; no retry of the same ambiguous write is issued. Read-only correlation recovery may identify an order without reconstructing a missing receipt; it goes to review. After 60 minutes uncertainty is handed off to review.
3. Automatic cancellation targets a monitor-owned, receipt-bound, issued order, validates all three current read-only projections, then commits a one-time reservation before I/O. It does not choose reviewed historical items. A successful response is an acknowledgement only.
4. Final proof needs the exact receipt projection and consistent barcode/order/contract/correlation identity with authoritative `cancelled` state from all three reads. A missing receipt is not fabricated. Read-only attempts are audited with normalized status/HTTP/timing evidence, not raw payloads.
5. Review batches are explicit run-ID sets and revocable. They exclude items from daily follow-up and automatic cancellation, not from full history or independent verification. They do not write `verified_at` or mutate the provider.
6. Incident and delivery operations do not change business state. Missing evidence is not service failure. Each service/version has separate streaks.

## State model

```mermaid
stateDiagram-v2
    [*] --> CREATE_RESERVED
    CREATE_RESERVED --> ACCEPTED: validated receipt
    CREATE_RESERVED --> CREATE_UNCERTAIN: missing or invalid acknowledgement
    CREATE_RESERVED --> REVIEW: crash / 60-minute handoff
    CREATE_UNCERTAIN --> REVIEW: recovered identity or 60-minute handoff
    ACCEPTED --> ISSUED: valid contract
    ACCEPTED --> EXPIRED_UNVERIFIED: bound reached
    ISSUED --> CANCEL_RESERVED: triple active proof + one-time reservation
    CANCEL_RESERVED --> CANCEL_ACK: valid response
    CANCEL_RESERVED --> CANCEL_UNCERTAIN: uncertain response
    CANCEL_ACK --> CANCEL_VERIFIED: independent terminal proof
    CANCEL_UNCERTAIN --> CANCEL_VERIFIED: independent terminal proof
    CANCEL_RESERVED --> CANCEL_VERIFIED: independent terminal proof
    ISSUED --> CANCEL_VERIFIED: externally cancelled and independently proven
    EXPIRED_UNVERIFIED --> CANCEL_VERIFIED: independently proven later
```

## Scaling and limitations

SQLite provides a low-dependency single-host reference. WAL reduces reader/writer contention but is not a distributed queue. Short transactions and unique claims are intentional. Worker scan limits must be tuned against outstanding order volume, provider quotas and execution duration. No cluster-wide scheduler or global rate limiter is included; use a reviewed deployment scheduler and rate policy for a real integration. Transport timeouts bound individual socket operations, not a universal end-to-end deadline. In-flight requests can complete after the minute; the evaluator applies its independent deadline. A process killed after mutation reservation is recovered conservatively, not replayed. Device registration uses a shared operator dashboard token; a multi-tenant deployment should implement individual identities and revocation. This is not a replacement for a production security review.
