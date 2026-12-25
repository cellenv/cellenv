# Security Policy

[English](SECURITY.md) | [한국어](SECURITY.ko.md)

## Supported versions

| Version | Security fixes |
|---|---|
| Latest 0.x minor release | Yes |
| Older releases | No |

## Reporting a vulnerability

Do not open a public issue. Use **Security > Report a vulnerability** on the repository page to report privately.
We aim to acknowledge within 3 business days and to share a first assessment within 14 days.

## Threats that matter for this project

The SDK sits between a person and living tissue. A bug that lets stimulation exceed the declared policy is treated
as a security issue, even with no attacker.

| Threat | What can happen | Mitigation |
|---|---|---|
| Policy bypass | A job stimulates beyond the lab's limits | Checked twice (server preflight, then the device agent per pulse); the agent's check is final; tests in `docs/vnv.md` |
| Audit tampering | Records of what was applied are edited or deleted | Hash chain, optional HMAC keys that can be replaced, `audit_head` in every result manifest, a witness file outside the data folder |
| Stolen device token | Someone else connects as a device agent | Tokens are shown once and stored hashed; revoke by re-registering the device |
| Exposed lab server | The server is reachable without a token | It refuses to bind beyond localhost without `CELLENV_API_TOKEN` |
| Supply chain | A dependency or release is tampered with | Few runtime dependencies (see THIRD_PARTY_NOTICES.md); releases use PyPI Trusted Publishing with attestations |

Report anything that lets stimulation pass a check it should fail, or that hides it from the audit chain.
