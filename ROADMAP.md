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

## v0.5: research track

Goal: a lab can register the question before it runs it, and what leaves the lab says what it was run under.

- [x] A study registered before it runs: the question, the template at a version, the fixed parameters and the
      arms with how many runs each plans for, under a digest; the server draws the arm, and a run that departs
      from the plan is refused and recorded
- [x] Many runs as one table: `cellenv lake` and `GET /api/v1/studies/{id}/lake` write `runs`, `trials` and
      `channels` as Parquet or CSV, with what went in and what was left out
- [x] Arms compared without counting runs twice: `cellenv analyze` fits `response ~ arm + (1|culture)` by REML,
      names what it cannot settle, and the console shows it on the study
- [x] The ethics approval a study runs under, fixed in the digest, carried with every export, and a stop on new
      runs once it has run out

## v1.0: stable

Goal: the contracts are frozen, and a lab can see from the console whether a device is what it was declared
to be. Setting an adapter up from the console, rather than from a configuration file, is v1.1.

- [x] Freeze `proto/v1`, the result format and the public Python API; publish a deprecation policy
      ([docs/compatibility.md](docs/compatibility.md), checked by `make contracts` against
      [contracts/v1.json](contracts/v1.json))
- [x] What a device is and whether it is wired up as the lab thinks: an adapter says its electrode coordinates,
      which calls it supports, its round-trip and how long a stimulus takes to settle; `cellenv backend check`
      reads that back from a device and compares it with what the lab declared
- [x] Simulators for other electrode layouts (`cellenv.layout`, `-O layout=hex-61`), and a replay adapter that
      plays a recorded session back, so an analysis can be checked against a known answer
- [x] Verification as a run kind of its own, queued and recorded like any other run, so a lab can show when a
      device was last checked (the `validation` template, and the device page showing the record that stands)
- [x] Fuzzing of policy evaluation, signed releases and an SBOM
      (property-based tests over generated policies in `packages/cellenv-envelope/tests/test_properties.py`;
      keyless Sigstore signatures and a CycloneDX SBOM on each release,
      [docs/release/verifying.md](docs/release/verifying.md))

## v1.1: the adapter in the console

Goal: a lab sets a device up, film and all, from the console, and sees one experiment through from composing
to results on one screen each.

- [ ] Adapter setup in the console: what an adapter offers, what the lab's limits make of it, and what one
      experiment goes through from composing to results, on one screen each
- [ ] The film over the array: a film registered with its holes, the distance from each hole to the nearest
      electrode recorded with the run, and the result package carrying both
- [ ] Electrodes drawn where they are: the console's array picture reads the layout's coordinates instead of
      assuming an 8x8 grid, so neighbours on screen are neighbours on the array
- [ ] What a device reports back, on screen: the electrode coordinates from `hello`, and per-channel spikes
      and round-trip time for each window of a run

Everything here is added as optional fields and new screens, so the surfaces frozen in 1.0 stay as they are
([docs/compatibility.md](docs/compatibility.md)).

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
