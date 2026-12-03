# Validation record

The reference edition was checked locally using the bundled loopback mock and temporary SQLite databases. The tests do not require a live account, real shipment, or external notification service.

| Check | Result |
| --- | --- |
| Python compilation | Passed |
| JavaScript syntax | Passed |
| POSIX worker-launcher syntax | Passed |
| Python unit and integration suite | 17 tests passed |
| CLI smoke test: init + one demo cycle | Passed; 8 sample rows, 2 synthetic orders |
| Android XML parsing | Passed |
| Known source branding and operational identifier patterns | No matches in release tree |
| Common-secret and private-artifact checks | Passed on the release tree |
| Android APK build | Not executed locally; SDK/Gradle unavailable |
| GitHub Actions remote execution | Not executed; workflow provided |
| FCM external delivery | Not executed; outbox delivery path tested with a stub |
| Real logistics API / production load | Not executed; requires authorized adapter and deployment |

The loopback integration suite exercises real HTTP requests for both API versions, simulated accepted/issued/cancelled transitions, measured HTTP failure, missing pricing, disabled mutations, no repeated same-slot write, receipt tampering, contract absence and eventual issuance, manual review/revocation, independent incident counters, outbox records, encrypted token cache and callback signatures. It demonstrates functional behavior of the reference contract, not performance or reliability of a real provider. Source checks are not a full security audit. No unmeasured availability, throughput, or coverage claim is made.
