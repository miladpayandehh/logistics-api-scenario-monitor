# Security policy

This repository is a provider-neutral reference implementation, not a production integration. Report vulnerabilities privately to the repository maintainer; do not attach customer data, runtime configuration, authentication material, database files, notification tokens or raw request bodies to a public issue. Verify the maintainer's contact channel independently.

## Release safety

- Live mode requires HTTPS and refuses redirects; demo services bind to loopback. The live mutation switch is disabled in the committed configuration template.
- Secrets are supplied privately at runtime. The access/refresh pair is encrypted with a local Fernet key; Android stores its dashboard token using the Android Keystore. Neither local storage mechanism protects against a fully compromised host.
- `.gitignore` excludes private runtime configuration, database/log/key state, Android signing files, FCM configuration, caches and build outputs. Do not use `git add -f` on these files. Run the release checker and an independent secret scanner before publication. Review commit history too.
- Reports/device registration require a bearer token in live mode. The shared token is intended for a trusted single-operator environment, not multi-tenancy. Rotate it when access is revoked and deactivate old destination registrations. Use TLS and least-privilege accounts.
- Callbacks require an HMAC signature and bounded timestamp; repeated event IDs are deduplicated. A callback cannot by itself prove a business outcome.
- Mutation claims are persisted before I/O and ambiguous writes are not replayed automatically. Final proof is based on independent identity and state checks; it is not inferred from HTTP status alone.
- Generic webhook receivers must be configured by a trusted administrator and restricted to approved destinations. Do not let untrusted users supply network endpoints. Use a firewall and provider rate limits.

## Known limitations

No penetration test, external secret-scanning service, live-provider evaluation or FCM production validation has been performed. The reference application has a single-host SQLite store, a shared operator token, bounded retries and a simple HTTP server intended to run behind a supervised TLS reverse proxy. A production deployment must add its own network hardening, fine-grained authorization, monitoring, data retention and incident procedures. Private state and exports can contain operational identifiers even when the source repository does not.
