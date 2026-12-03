# Incident policy and evidence semantics

The independent key is `(version, service)`. All storage slots use UTC minute boundaries. A sample is reserved before request execution. Completed measured failures and business-invalid responses are `BAD`; a valid slow response is `SLOW`; a successful cancellation acknowledgement is `HTTP_OK`; ordinary successful probes are `GOOD`. `BLOCKED` records a known local prerequisite failure, `MISSING` means no sample exists, and `UNFINISHED` means a reserved or late result was not ready for evaluation. `UNVERIFIED` is evidence that cannot be classified safely. None of the last four are counted as a failure or a success.

| Signal | Warning | Critical | Recovery |
| --- | ---: | ---: | ---: |
| Pricing / Create / Tracking | 3 | 6 | 2 |
| Cancel | 15 | 30 | 2 |

Bad observations increment the consecutive bad streak; good observations reset it. Gaps and incomplete evidence reset both streaks without closing a critical incident. A warning that recovers before escalation closes silently. A critical incident closes only after two consecutive good observations and generates one recovery event. One warning, one critical and one recovery transition per incident are enforced by unique event identifiers. The dashboard's raw evidence view is not rewritten if a late observation arrives after evaluation.

A response slower than 6000 ms is recorded as `SLOW`; only services listed in `slow_alert_services` count it as bad for alerts. The template lists pricing only. To enable the policy for every primary service explicitly set `["pricing", "create", "tracking", "cancel"]`. The dashboard includes measured slow successes in coverage and success counts, but marks them amber. No coverage alerts or independent authentication outage alerts are emitted by default.

The evaluator runs every 15 seconds and processes at most the two most recent eligible minute slots. Each slot is eligible 90 seconds after its start. Older gaps are not backfilled as historical incident notifications; they break consecutive continuity. The unique evaluations table prevents double processing.

## Per-order contract absence

The initial contract lookup is not part of the retry streak. Subsequent explicit absent responses for the exact order identity in consecutive five-minute slots increment it. Warning occurs after 6 eligible retries, critical after 12, and no green event is generated when a contract is eventually issued. Invalid, missing, delayed or mismatched results break the streak. An order still accepted after 24 hours or 288 total contract checks becomes `EXPIRED_UNVERIFIED`; this does not assert permanent absence. Read-only cancellation proof continues independently. Bounded worker capacity and scheduler jitter can reduce eligibility and therefore extend alert timing beyond the nominal 30/60 minutes.

## Delivery

State transitions and outbox insertion occur within the same database transaction. Active destinations receive per-event delivery records. FCM/webhook delivery is retried up to eight times with exponential backoff; the external delivery boundary is at-least-once. Devices joining later do not receive historical events. Android uses event IDs as notification tags. A delivery failure is not an API failure.

