# Deployment and operations

## Configuration

Copy the blank live templates to `config/config.json` and `config/runtime.env`; set permissions `600`. The state directory contains the database, local encryption key and logs. Own the installation with a non-root service account and restrict read/write access. `MONITOR_CONFIG` and `MONITOR_STATE` can override defaults; use separate directories for demo and live. Generate your dashboard token and callback secret with a secure random generator, not with example strings. A live API base must be HTTPS. `enable_mutations` defaults to false. Do not activate writes until you have a dedicated synthetic account, approved fixtures, safe cancellation rules and a tested cleanup procedure.

`deploy/run-worker.sh` loads the private environment file and runs the Python module in `.venv`. Install `requirements.txt` first. The optional FCM dependency file is separate. All times are stored UTC; a report cell is one completed UTC minute. Local demo and live databases must not be shared. The initial local key encrypts the cached access/refresh pair; protect it with filesystem permissions and backups. It is not a hardware-backed vault.

## Cron jobs

Install `deploy/crontab.example` only after adapting the example root and confirming the host clock, provider rate limits and permission boundaries. It contains 21 cron entries, including eight primary probes, four reconciliation workers, one token worker and eight notification/evaluation invocations. The timing is illustrative rather than a production SLA.

| Worker | V3 offset | V4 offset | Cadence |
| --- | ---: | ---: | --- |
| Authentication | 0 s | shared | every minute |
| Pricing | 3 s | 5 s | every minute |
| Tracking | 6 s | 8 s | every minute |
| Create | 16 s | 18 s | every minute |
| Contracts | 24 s | 26 s | scheduler every minute; eligible order every 5 minutes |
| Cancel | 34 s | 36 s | every minute |
| Verify | 47 s | 49 s | scheduler every minute; age-based retry |
| Alerts | 0, 15, 30, 45 s | shared | every 15 s |
| Delivery | 2, 17, 32, 47 s | shared | every 15 s |

The primary workers use the clock at invocation. A skipped cron leaves a missing observation; a missed pricing prerequisite blocks create. Do not backfill fake successes. `cron.log` contains command/result summaries without payloads or credentials. Rotate private logs and monitor disk usage. Configure an independent host/cron health monitor if coverage is operationally critical. The default scan bounds are examples and do not guarantee coverage under load.

## Web and mobile deployment

Run `deploy/run-worker.sh web` under a supervised process. An illustrative systemd unit is included in `deploy/monitor-web.service.example`. Place it behind a trusted HTTPS reverse proxy; the Python process binds to loopback. Preserve Authorization headers; restrict inbound callback ingress as appropriate and enforce request size/time limits. Do not serve the repository directory, database, config, or key file as static content. Use a valid TLS certificate, separate secrets and private network access. The dashboard requires a bearer token in live mode and never stores it in browser persistent storage. The report endpoint supports 60, 360 and 1440 completed minutes. Order lists show the latest 200 rows; the authenticated archive CSV export includes all rows and should be handled as private operational evidence.

Android requires a trusted HTTPS origin and the dashboard token. Optional FCM requires your own Firebase config and server credentials. To add an authorized generic notification receiver, set the private `MONITOR_NOTIFICATION_WEBHOOK` variable and run `deploy/run-worker.sh add-webhook`. It receives a JSON event with an idempotency key. A chat bot can implement this receiving boundary; no specific messaging-provider account or bot protocol is bundled.

## Manual follow-up review

After investigating the actual provider state, create a private text file containing explicit monitor run IDs (one per line). Do not use barcode alone, age alone or an arbitrary status as proof. Keep failed or unreviewed cases visible. Run:

```bash
deploy/run-worker.sh review --ids-file /private/reviewed-ids.txt --note 'Reviewed by operator; external action documented'
```

The output identifies a reversible review batch. Restore visibility with `deploy/run-worker.sh revoke-review BATCH_ID`. This action neither calls the provider nor claims cancellation. Before review, coordinate with any in-flight cancellation worker; an already-reserved mutation cannot be revoked remotely by a reporting change. The full history and proof worker remain intact. Never delete original evidence merely to reset a dashboard count.

## Preflight checklist

- Verify configuration and independent V3/V4 reference responses in a sandbox.
- Run all local tests; verify the live-mode read-only tracking and pricing first.
- Confirm mutation ownership, exactly-one reservation, no automatic retries, and cleanup policy with the authorized API owner.
- Validate actual contract issuance timing and three-way identity/status semantics.
- Measure cron and provider load for a full observation window; examine missing/blocked evidence rather than assuming an SLA.
- Build the Android APK with your own configuration, test token registration, notifications and revocation, then verify FCM delivery end to end.
