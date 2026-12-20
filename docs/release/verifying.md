# Verifying a release

Every release publishes four wheels, their source distributions, and an SBOM, and signs each of them. This
page is for the person who has to answer "where did this file come from?" before it is installed on a
machine that can stimulate a culture.

Nothing here needs a key from us. The signatures are keyless: Sigstore records the identity of the workflow
that produced the file — this repository, `release.yml`, and the tag — in a public transparency log, so the
question a signature answers is not "does this match a key someone holds?" but "was this built by that
pipeline, from that tag?".

## The release files

```bash
gh release download v1.0.0 --repo cellenv/cellenv
```

| File | What it is |
|---|---|
| `*.whl`, `*.tar.gz` | The four packages, exactly as published to PyPI |
| `cellenv-<version>-sbom.cdx.json` | CycloneDX SBOM of the installed runtime: every component, version and licence |
| `*.sigstore.json` | One signature bundle per file above |

## Checking a signature

```bash
uvx sigstore verify identity \
  --cert-identity "https://github.com/cellenv/cellenv/.github/workflows/release.yml@refs/tags/v1.0.0" \
  --cert-oidc-issuer "https://token.actions.githubusercontent.com" \
  cellenv-1.0.0-py3-none-any.whl
```

The tag in `--cert-identity` is the release you are checking; a signature made for a different tag does not
verify against it, which is the point. If verification fails, do not install the file.

## Checking what PyPI served

Installing from PyPI does not use the files above. PyPI publishes its own attestations
([PEP 740](https://peps.python.org/pep-0740/)), generated when this pipeline uploads through Trusted
Publishing, and `pip` checks them when it is told to:

```bash
pip install --require-hashes -r requirements.txt   # with hashes you pinned yourself
pip download cellenv==1.0.0 --no-deps              # then verify the files as above
```

A hash you pinned is the stronger check of the two in day-to-day use, because it is yours. The signature
answers a different question: who built it.

## Reading the SBOM

```bash
python3 -c "import json;d=json.load(open('cellenv-1.0.0-sbom.cdx.json'));print(len(d['components']))"
uvx cyclonedx-py --help   # the same tool that generated it
```

It is generated from an environment synced with `--no-dev`, so it describes what an install actually pulls
in rather than what the repository needs to develop. Regenerate it yourself with
`uv run python scripts/sbom.py`; the component list should match, though the timestamp and serial number
are per build.

## The container image

```bash
docker pull ghcr.io/cellenv/cellenv-server:1.0.0
docker inspect ghcr.io/cellenv/cellenv-server:1.0.0 --format '{{json .Config.Labels}}'
```

The labels carry the source repository, licence and version. The image is not signed yet; it is built in
the same pipeline from the same tag.

## What this does not tell you

A signature says a file came from this pipeline. It says nothing about whether the limits in a policy file
are safe for a given culture, and nothing about the hardware. Those are the lab's call, and
[the validation and verification page](../vnv.md) says what we check and what we do not.
