# Governance

[English](GOVERNANCE.md) | [한국어](GOVERNANCE.ko.md)

## Roles

| Role | Can | How to become one |
|---|---|---|
| Contributor | Open issues and pull requests, review | Anyone |
| Committer | Approve and merge pull requests, triage issues | Nominated by a maintainer after five or more substantial merged pull requests |
| Maintainer | Release, set the roadmap, handle security reports, grant roles | Chosen from committers by agreement of the maintainers |

The founder is the only maintainer for now. The decision rules below apply in full once there are three maintainers;
until then the founder reviews every change.

## Decisions

- Regular pull requests: one committer approval.
- **Safety changes** (label `safety`): anything in `cellenv-envelope`, the Guard, policy stacking, health tiers,
  budgets or the audit chain. They need a test that fails without the change and two approvals, at least one from a
  maintainer.
- **Contract changes** (label `contract`): `proto/v1`, the result format or the agent protocol. They follow the
  versioning rules below and need a maintainer approval.
- Changes to the license, this document or the safety review rules: agreement of all maintainers, after a public
  discussion of at least 7 days.
- If maintainers cannot agree, a majority vote decides; on a tie, the founder decides.

## Versioning and compatibility

Cellenv follows [Semantic Versioning](https://semver.org/). All five packages share one version number and are
released together. Besides the Python API, these are part of the public contract:

| Contract | Where | A breaking change means |
|---|---|---|
| Policy format `cellenv-envelope/1` | `proto/v1/envelope.schema.json` | a new spec version (`cellenv-envelope/2`); `/1` files keep loading |
| Result package `cellenv-result/1` | `proto/v1/result.schema.json` | a new spec version; readers keep reading `/1` |
| Agent protocol v1 | `proto/v1/messages.md` | a new protocol version, negotiated at connect |
| Template ids and versions | `id@version` | a new template version; old versions stay runnable |
| Denial reason codes | `cellenv_envelope.decision.CODES` | codes are never renamed or reused |

| Change | While 0.x | From 1.0 |
|---|---|---|
| Bug fix | Patch | Patch |
| A limit that was not enforced is now enforced (a safety fix) | Patch, listed under "Safety" in the changelog | Patch, listed under "Safety" |
| New template, backend or reason code | Minor | Minor |
| Breaking Python API or contract change | Minor | Major |

A safety fix can make a job that used to pass be rejected. That is never treated as a regression: failing closed is
the intended behavior.

## Releases

- Pushing a tag `vX.Y.Z` runs `.github/workflows/release.yml`: `make verify`, build, install test of the wheels,
  PyPI (Trusted Publishing with attestations), GitHub Release, container image and Hugging Face.
- Release notes come from [CHANGELOG.md](CHANGELOG.md). Step by step: [docs/release/publishing.md](docs/release/publishing.md).

## Name and trademark

The maintainers manage the project name and logo. See [TRADEMARKS.md](TRADEMARKS.md).
