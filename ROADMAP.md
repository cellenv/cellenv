# Roadmap

Where Cellenv is going and what "done" means for each release. Dates are not promised; the order is.
Discuss changes in an issue before large pull requests.

## v0.1.0: first public release

Goal: a researcher who has never seen Cellenv reads only the README and, within five minutes, runs a
template on the simulator, watches the envelope reject an unsafe job, and verifies an audit log.

- [x] Packages: `cellenv-envelope`, `cellenv`, `cellenv-protocol`, `cellenv-server`, with PyPI
      metadata, Apache-2.0 notices and Trusted Publishing
- [x] Lab server and console; device agents over an outbound connection
- [x] CLI for first use: `--version`, `-P key=value`, readable errors, `runs`, `show`, `doctor`, `--policy`
- [x] Your own templates without forking: `--template-file` and the `cellenv.templates` entry point
- [x] Examples that run in CI: quickstart, custom template, safety envelope, server client
- [x] English README and guides: getting started, concepts, CLI, safety envelope, templates, backends
- [x] `make dist-smoke`: wheels in a fresh venv run the quickstart and examples (Python 3.11 to 3.14)
- [x] Lint in CI and in `make verify`
- [x] `v0.1.0` tag, and all four packages on PyPI: `cellenv`, `cellenv-envelope`, `cellenv-protocol`,
      `cellenv-server`. `pip install cellenv-server` pulls the four of them
      ([docs/release/publishing.md](docs/release/publishing.md) records what the release ran into:
      a pending publisher is spent on creating a project, so new names go up one at a time)
- [x] Public repository

## v0.2: community

Goal: someone outside the project can build an adapter for their own device and contribute it.

- [x] Documentation site (MkDocs) with an API reference generated from docstrings
- [x] English console, with a Korean/English switch
- [x] Hugging Face: an envelope playground Space and a dataset of simulator runs (CC-BY-4.0)
- [x] A closed-loop template (`activity_clamp`)
- [x] Notebook examples with plots of result packages
- [x] `cellenv init` to scaffold a template or adapter package

## v1.0: stable

Goal: the contracts are frozen, and setting up a device adapter is something a lab can see and do from the
console rather than from a configuration file.

- [x] Freeze `proto/v1`, the result format and the public Python API; publish a deprecation policy
      ([docs/compatibility.md](docs/compatibility.md), checked by `make contracts` against
      [contracts/v1.json](contracts/v1.json))
- [ ] Adapter setup in the console: what an adapter offers, what the lab's limits make of it, and what one
      experiment goes through from composing to results, on one screen each
- [x] Fuzzing of policy evaluation, signed releases and an SBOM
      (property-based tests over generated policies in `packages/cellenv-envelope/tests/test_properties.py`;
      keyless Sigstore signatures and a CycloneDX SBOM on each release,
      [docs/release/verifying.md](docs/release/verifying.md))

## v1.x: real hardware

Goal: the system has run on real hardware, with more than one device behind it. Both items wait on a vendor,
so they are not what 1.0 is held back for.

- [ ] Validation runs on real hardware, published with their result packages (the adapter is held back until
      its vendor confirms redistribution in writing, so this is reported, not shipped, from here)
- [ ] A second hardware adapter

## Not planned

These are not gaps waiting to be filled. Each one is declined, and saying so is what keeps the rest small
enough to read, implement twice and audit.

- Clinical or in-vivo use. Cellenv is a research tool for in-vitro cultures and is not a medical device.
- Multi-tenancy, quotas, usage metering and billing. The lab server here runs one lab in one process.
- A hosted service in this repository. Hosting builds on these packages elsewhere; this repository never
  depends on it, and nothing here is shaped around it.
- A vendor's device adapter. The backend interface, `cellenv init backend` and entry-point discovery are
  public; each adapter is its own package under its own vendor's terms. Keeping one here would put that
  vendor's SDK terms on a tree that is otherwise Apache-2.0 and readable by anyone.
- A vendor's published limits hard-coded as a device's limits. A lab declares them; a figure copied from a
  datasheet goes stale and then reads as a safety claim that is wrong.
