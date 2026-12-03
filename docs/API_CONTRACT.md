# Provider adapter contract

The paths, JSON shapes and status words below are an invented neutral reference protocol, not the documentation of a real carrier. `monitor/adapter.py` is the integration boundary. The local mock implements these examples. An authorized live integration must map its own protocol to the normalized fields, reject ambiguous/multiple matches and ensure final state semantics are authoritative.

All requests use JSON over HTTPS in live mode, with an account-scoped bearer access token except for authentication. Redirects are rejected. The mock uses loopback HTTP. The transport records HTTP status and elapsed time, rejects non-JSON and oversized responses, and does not log raw bodies.

| Method | Reference path | Purpose / validated response |
| --- | --- | --- |
| POST | `/auth/token` | `access_token`, `refresh_token`, integer `expires_in` |
| POST | `/v3/quotes` or `/v4/quotes` | `quote_id`, non-negative integer `amount_minor` |
| POST | `/{version}/orders` | `accepted: true`, `barcode`, exact `correlation`, `order_id` required for V3; optional for V4 |
| GET | `/{version}/tracking/{barcode}` | exact `barcode`, valid `order_id`; full identity/status required for cancel proof |
| GET | `/{version}/contracts/by-barcode/{barcode}` | either exact barcode/correlation and `issued: false`, or `issued: true` plus exact identity, contract and status |
| GET | `/{version}/tracking/by-contract/{contract_id}` | exact barcode, order ID, contract ID, correlation, status |
| GET | `/{version}/orders/by-correlation/{correlation}` | read-only recovery of identity after ambiguous write; never creates a receipt |
| POST | `/{version}/orders/{order_id}/cancel` | `accepted: true`, exact `order_id`; not final proof |

`{version}` is `v3` or `v4`. IDs are non-empty, bounded strings with alphanumeric characters, hyphens, underscores or periods. A mutation request includes an `Idempotency-Key` and an order request includes a durable correlation identifier. The server must honor the provider's idempotency/ownership semantics; this reference never retries an ambiguous mutation.

Example V4 receipt (entirely synthetic):

```json
{"accepted":true,"barcode":"demo-sample","correlation":"demo-correlation"}
```

Reference authoritative tracking/contract projection:

```json
{"barcode":"demo-sample","order_id":"demo-order","contract_id":"demo-contract","correlation":"demo-correlation","status":"cancelled","issued":true}
```

All three reads must agree on barcode, order, contract, correlation and terminal state to establish cancellation. `active` is the only normalized state eligible for automatic cancellation. Empty JSON, missing fields, multiple matches or inconsistent identifiers are insufficient; never convert them to an absent contract or a cancelled state. The normalized receipt projection is hashed and checked against the locally stored identity. This is a local integrity check, not a cryptographic signature from the provider. The database and key file must be protected by the operator.

## Callback ingress

`POST /api/callback` accepts `{ "event_id": "...", "correlation": "...", "kind": "issued" }`, where kind is `accepted`, `failed`, or `issued`. The headers `X-Event-Timestamp` (Unix seconds) and `X-Event-Signature` (hex HMAC-SHA256 of `timestamp + '.' + raw_request_body`) are required. The timestamp must be within 300 seconds; event IDs are deduplicated. Callbacks are retained as hints, not used to establish cancellation or contract issuance. The periodic read-only worker remains authoritative. Adapt the signing scheme only after checking the actual provider protocol.
