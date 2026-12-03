# Contributing

Keep adapter-specific integrations outside the public core. Changes should preserve the minute reservation invariant, version-specific incident independence, the distinction between acknowledgement and final proof, and the rule against replaying uncertain mutations. Use synthetic fixtures only. Do not paste private payloads or operational credentials into issues, tests or documentation.

Before submitting a pull request, run `scripts/test.sh` and `python scripts/check_release.py`. Add deterministic tests for new policy transitions and use the loopback mock for integration coverage. Describe changes to request safety, schema, policy, deployment and Android compatibility in the PR. Keep documentation consistent with observed behavior rather than claiming unmeasured production performance.
