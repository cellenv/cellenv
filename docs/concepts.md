# Concepts

```
 console / CLI / cellenv.Client
            │  HTTP
            ▼
     cellenv-server ── preflight (envelope) ── queue ── audit chain
            │  WebSocket, opened by the agent
            ▼
     device agent ── envelope again, per pulse ── Backend → Device (simulator, your hardware, ...)
```

Locally, `LocalRunner` stands in for the server and agent: `cellenv run` uses it.

## Template

A versioned experiment: an `id`, a `version`, a pydantic `Config` (the parameters and their limits), an
optional `plan`, and `run(ctx)`. Inside `run` a template only talks to the `RunContext`:

| Call | Does |
| --- | --- |
| `ctx.stim(channels, Pulse(width_us, amplitude_ua))` | Asks the guard, then the device, to deliver one pulse |
| `ctx.observe(seconds)` | Blocks and returns a `SpikeWindow` (per-channel counts plus raw events) |
| `ctx.emit(kind, **data)`, `ctx.progress(done, total)` | Events, streamed to the console and saved to `events.jsonl` |
| `ctx.config` | The validated parameters |

The template's return value is its summary. Built in: `baseline`, `stim_response`, `reservoir_features`, and the closed-loop `activity_clamp`.

## Backend and device

A `Backend` opens a `Device` with seven calls: `now`, `stim`, `observe`, `start_recording`, `stop_recording`,
`info`, `close`. Backends are found by name through the `cellenv.backends` entry point. `sim` ships with
`cellenv`; every other name comes from an adapter package you install, none of which lives in this
repository ([writing-backends.md](writing-backends.md)).

### The array it is wearing, and recordings as devices

Where a device's sites sit is geometry, and geometry is what an analysis quietly assumes: a template written
against a square grid, where every site has eight touching neighbours, behaves differently on a linear shank
with two. `cellenv.layout` holds the shapes in common use -- a grid, a grid without its corners, a dense
grid, a hexagonal array, a shank -- and the simulator wears any of them, or the geometry of a lab's own rig
read from a device spec, with `-O layout=...`. A site's neighbours are then a fact about the array rather
than about the code, and a template can meet the shape it will run on before it runs on one.

The `replay` backend goes further and hands back a recording as a device. `observe()` returns the spikes the
recording holds, on the recording's own clock, so an analysis can be run again over the same spikes -- the
same template, the same result package, with nothing delivered to anything. `stim()` raises rather than
pretending: the pulses in a recording already went out when it was made. Asked for more than the recording
covers, a replay fails the run instead of handing back quiet windows that an analysis cannot tell from real
ones, and `simulated` in the result package stays the recorded device's own answer, because a replay of a real
rig's recording is real data that cannot be stimulated ([cli.md](cli.md)).

### What a device says about itself

An adapter may also answer `spec()` with a `DeviceSpec`: where its electrodes sit, in micrometres from the
array's origin, which of the calls it really implements, how long one stim-and-observe turn takes, and how
long after a pulse its data is usable again. `cellenv backend spec <name>` prints it, `--save` writes it to a
file, and `cellenv backend check <name> --declared device.json` opens the device, measures the two timings
and says every way the device differs from what the lab wrote down: a channel map off by a row, a channel
that is not there, a call the adapter does not offer, a settling window longer than the lab assumed.

The check says what is there; it decides nothing about safety. Every probe pulse goes through the guard like
any other stimulus -- under the lab's policy narrowed by the probe's own limits, on the culture named, in the
same audit chain -- and a denied pulse is not delivered. Where the policy's rate limit is slower than the
measurement would like, the measurement waits on the device's clock rather than outrunning the limit. A
device that agrees with its declaration is not thereby safe to run on.
An adapter written before specs existed answers nothing, and the check says so rather than inventing a
layout ([writing-backends.md](writing-backends.md), [cli.md](cli.md)).

### A study, registered with a film

A study fixes a protocol, and until now that included the channel numbers, which are a fact about one rig.
A study may now register a film instead: the holes, what each is for and where each sits. The same
registration then runs on a device whose array is numbered differently, which is the whole point of a film.

Moving or turning the whole film is not a deviation. The numbers come out different and the experiment is
the same: the holes sit where they sat relative to each other. Moving one hole away from the rest is a
deviation, because that is a different experiment, and it is refused with `STUDY_MISMATCH` -- as is
submitting another film, or submitting any film under a study that registered numbers.

## Every window, as it happens

A run records in windows, and each one is reported as it is taken: the spikes each electrode saw, how long
the device took to answer beyond the recording itself, and whether a pulse was delivered since the window
before. Three pictures are drawn from the same events against the same clock, because a reader comparing a
slow answer with a quiet electrode across three pictures with three scales is comparing three guesses at
one run.

The round trip is what the call cost beyond the recording: a device asked for a tenth of a second that
answers in a tenth of a second is not slow, and one that answers in half a second is. A device that
answers with no wait reports zero, which is the truth about it and is said in words rather than drawn as an
empty picture.

A template says whether its observations are windows of a culture's activity (`windows` on `Template`). A
validation's round-trip item takes hundreds of one-millisecond observations, which are a measurement and
not a recording, so it reports its own summary and leaves the stream alone.

## A film, in place of channel numbers

A study that names channel 27 names a place on one array and nowhere in particular on another. A **film** names
the holes instead: for each one, where it sits in micrometres, which template parameter it fills, and whether it
stimulates or only listens. A **placement** says where the film was laid -- a position, an angle, and any hole
moved on its own -- and the server works out which electrode each hole sits on from the device's own
coordinates, writing the matched channel and the distance for every hole.

The calculation lives in `cellenv.film`, in one place, because the console draws the film and the server decides
with it. A hole goes to the nearest electrode, and where two are equally near, to the lower channel. Two holes on
one electrode is a refusal (`PLACEMENT_INVALID`), naming the holes, rather than a quiet move to the next
electrode along; so is a film whose holes the template has no parameter for, or more holes than that parameter
accepts, or a submission that carries a film and channel numbers both. A client sends the sites it drew, the
server works them out again, and a disagreement is refused: the picture somebody approved and the run that
reaches the culture have to be the same experiment.

How far a hole may sit from its electrode is the lab's to set (`CELLENV_FILM_ERROR_UM`, 75 µm by default), and
every filmed submission is held to it: a validation measured the film it was run with, which says nothing about
the next one. Two electrodes within a thousandth of a micrometre of equally distant are a tie, so that a turn
whose arithmetic does not come out evenly is not rounded one way by the console and the other by the server; the
cases both read are in `tests/fixtures/film-cases.json`.

The holes decide the order the channels are passed in, because for a template that reads its inputs in order a
different order is a different experiment. The film, the placement and the array it was worked out against are
written with the run. If the rig is rewired while the run waits, the channel numbers point somewhere else, so the
run fails at assignment with `ARRAY_CHANGED` and nothing is delivered: the film is placed again by a person
rather than recalculated quietly. A device that does not say where its electrodes are takes no film, and a run
submitted with channel numbers is taken exactly as it was in 1.0.

A hole says what it is for, and a template says what each of its channel parameters is for -- a check
stimulates one electrode, an activity clamp stimulates some channels and listens on others -- so a hole
meant for listening dropped into the stimulated parameter is refused rather than quietly stimulating
where the plan said to listen. `Template.info()` lists those parameters as `channel_params`, each with
its role and how many channels it takes, and a parameter that takes a single channel is filled by a film
of one hole.

The console draws the film over the array and measures it as it is moved, which is the same calculation
the server will do when it is submitted -- `cellenv.film` and the console's `film.ts` are mirrors of each
other, and a shared fixture holds both to the same answers. Nothing is snapped: a hole that clashes or
that sits beyond the limit is said, and moving the film onto the electrodes it is nearest is a button a
person presses.

Where the film sat is the server's own answer, never the submission's. A validation's second item is
nothing but those distances held against a limit, so a run that stated its own `placement` would be
grading itself; a stated one is refused, and a filmed run is given the one the server worked out from
the device's own coordinates. A preflight answers it too, so a screen can show the matched electrodes
and the distances before anything is submitted.

## Policy, guard and envelope

A policy (`cellenv-envelope/1`) is a set of limits: amplitude, width and its step, channels per pulse,
pulses per channel per second, charge per run, charge per culture per day, blocked channels, and health tiers
that scale amplitude and charge with the culture's health score. Policies combine by intersection. The
**guard** holds the effective policy for one run and admits or denies each pulse with a reason code
(`CHANNELS`, `AMPLITUDE`, `WIDTH`, `RATE`, `RUN_BUDGET`, `CULTURE_BUDGET`, `HEALTH`).

Checks happen twice. At submit, the guard dry-runs the template's `plan` (when it has one), so an unsafe job
never enters the queue. At run time, every `ctx.stim` goes through the guard before the device. A denied pulse
raises, the run fails with `SAFETY_ENVELOPE`, and the denial is in the audit log.

## Result package and audit log

Every run, completed or not, writes a folder with `manifest.json` (`cellenv-result/1`) and the files it lists
with their SHA-256. `audit.jsonl` is a hash chain: each entry carries the hash of the previous one, so an edit,
deletion or reordering breaks it; with a key, each entry is also HMAC-signed. `cellenv show` and
`cellenv-envelope verify` check it.

Two more files make the package checkable on its own. `policy.json` is the policy that actually applied --
the stack of lab, device and template limits, which exists nowhere else as a file -- so the digest in the
manifest can be verified without hunting for the policy it was taken from. `environment.json` is the
software the run was carried out under, with its digest in the manifest; `cellenv env --against <run>` says
what has moved since, and the same digest is what a device agent reports and what the SBOM of a release
carries.

## What a culture is, and what a field means

A result can say what was in the dish: species, cell line and cell type, each with a name and an identifier other
software knows (NCBITaxon, a [Cellosaurus](https://www.cellosaurus.org) RRID, the Cell Ontology). Give them to
`cellenv run --culture C-07 --species human --cell-line "KOLF2.1J (CVCL_B5P3)"`, or on a server to
`cellenv-server culture add` or `culture describe`, or on the console's culture page. All are optional. A common
name is looked up, and a name nothing is known about, such as a lab's own cell line, is kept without an identifier.
A species that disagrees with the identifier of a cell line Cellenv knows (human, with Neuro-2a) is refused when it is
typed; a line it does not know is not checked. They are in the manifest under `culture`; each run keeps the description its culture had when it was assigned.

`cellenv terms` lists what the measured fields of a result are, with their units, and defines the few ideas no
ontology we use has a term for, such as an admitted pulse and a denied one. `cellenv terms delivered` explains one
word, and [What the records mean](terms.md) has all of them with diagrams. The console's **Ontology** page draws a run
as a cell: each stretch of the membrane is one safety limit, denied pulses stop outside at the limit that denied them,
admitted ones come in, and the branches lead to the species, cell line and cell type the lab stated. It can play the run
back, and show a culture's runs as rings. An exported run carries the definitions it uses. The identifiers are checked against the
ontology releases named in
[terms.json](https://github.com/cellenv/cellenv/blob/main/packages/cellenv-core/src/cellenv/terms.json) by
`make terms-check`.

None of this reaches the guard. An ontology treats what it was not told as unknown; a safety check has to treat it
as a reason to refuse. A description can be wrong or missing and no pulse is allowed or denied because of it.

## Sharing a run

`cellenv export <run> --license https://spdx.org/licenses/CC-BY-4.0 --author "Ada Lovelace (0000-0002-1825-0097)"`
writes `<run folder>.crate.zip`: the result package plus `ro-crate-metadata.json`, which describes it as an
[RO-Crate](https://www.researchobject.org/ro-crate/) (version 1.3, Process Run Crate profile 0.6). Data repositories
and other tools that read RO-Crates can then tell what each file is, what ran with which parameters, how it ended,
what the culture was and what the charge totals mean, without knowing Cellenv. For a run on a server, unpack what
`cellenv download` gives you and export that folder.

- The run is only read. Every file is compared with the manifest, and the audit chain with its head, before anything
  is written; a package that does not match is not exported.
- The description says when a run was simulated, in its first word.
- It does not guess. Without `--license` it says that no licence was stated, and it does not name who operated the
  run, because the result does not say.
- Everything in the package goes along, including the parameters, the policy and the list of installed software.
  Look at it before you publish.

The console offers the same export on a run's **Share or export** page, after checking its files, chain and numbers.

`make crate-check` runs the community's validator over a described run, a bare one and a failed one.

## Preregistration and control arms

A **study** is what a question was planned as, registered before the first run of it: the question, the
hypothesis, the template at a version, the parameters the protocol fixes, and the arms with how many runs
each plans for. An arm differs from the others only in the parameters it overrides, and the arm that
overrides nothing is usually the control. Registering fixes a digest over all of it; nothing in a study
changes afterwards, so a different protocol is a different study.

A run submitted under a study (`POST /api/v1/jobs` with `study` and the template that study registered, and
no parameters of its own) is given its arm by the server, drawn among the arms that are furthest from their planned number of runs. A
request that asks for another template, or for a parameter the study or the arm fixed, is refused with
`STUDY_MISMATCH` and recorded in the audit log: a deviation leaves a trace instead of quietly becoming the
result. The job keeps its study and arm, and so does the provenance in its result package. The console's
**Studies** screen registers a study, shows how far each arm is, and submits the next run.

A run that was refused never reached a culture, so it leaves its arm open for the next one. Runs are counted
per arm as given and as finished, and a study can be closed to new runs with a reason at any time.

### The approval a study runs under

A study may record its ethics approval: the board, the approval (IRB) number as the board writes it, the day
it was given, the last day it covers, and what it covers. It is part of the digest, so the number cannot be
put on afterwards or quietly changed, and `study.json` carries it into every lake export while the `runs`
table repeats it on each row -- a table that leaves the lab says which approval the work was carried out
under. The console asks for it when a study is registered and shows how many days are left.

An approval that has run out stops the server from giving an arm to a new run (`APPROVAL_EXPIRED`), at the
moment of allocation rather than at the device: runs already given an arm keep it, and the finished runs
keep their place in the study. An approval cannot be registered once it has run out, and a renewal is a new
approval, so the study that follows it is registered anew. The days left are counted in the server's own
calendar, not in UTC, because a board writes its dates in the lab's. `CELLENV_REQUIRE_APPROVAL=1` makes the record a
condition of registering at all, for a lab whose rules say no study is preregistered without one. cellenv
checks the dates a lab entered; it cannot check that a board gave the approval.

Three designs are ready to fill in under `examples/studies/`: a rest-interval comparison, an amplitude
dose-response and a counting-window comparison. Each is a registration body with the parts only a lab can
fill in left in angle brackets -- the approval, and the channels of its own array.

## Many runs as one table

A result package answers questions about one run; a study asks the same question of dozens. `cellenv lake`
reads result folders and writes three tables side by side:

| Table | A row is | Columns |
| --- | --- | --- |
| `runs` | one run | the template at its version, the culture, the study and arm, the stimulus, the times, the charge, the baselines, the summary's headline numbers, the policy digest and the audit head |
| `trials` | one trial of one run | run, culture, study, arm, the trial's index, when it happened, how many spikes it evoked |
| `channels` | one channel of one run | the same keys, the channel's mean spikes per trial, and whether it was stimulated |

The keys an analysis groups by are repeated on every row, so the common questions need no join. Nothing is
recomputed: every column is copied from what the run recorded, and a package whose files no longer match its
manifest is left out and named in `lake.json` rather than quietly averaged in with the rest.

Parquet is the default output and needs pyarrow (`pip install "cellenv[lake]"`); `--format csv` writes the
same columns without it. A lab server serves the same thing for one study at
`GET /api/v1/studies/{id}/lake`, as a zip with the registration in `study.json` beside the tables, and the
console offers it on the study.

## Comparing arms without counting runs twice

Four runs of an arm on one culture are not four cultures. Averaging the runs of each arm and comparing the
averages treats every run as a fresh culture, and the difference comes out better determined than the runs
can show -- the usual way a screening result fails to repeat. `cellenv analyze lake/` fits a linear model
with one random intercept per culture instead:

    y = arm + (1|culture)

by REML, and reports each arm's estimate, each difference from the control arm with a 95% interval and a
p-value, and the spread between cultures against the spread within one (the ICC). Degrees of freedom are
between-within: an arm that was assigned per culture is judged against the number of cultures, not the
number of runs. `--covariate div_days` holds a numeric column constant; `--group` and `--fixed` name other
columns to compare by.

The fit says what it cannot settle rather than printing a number anyway: an arm with a single run, every arm
sitting on its own culture (where arm and culture cannot be told apart), one culture in the whole study, or
runs that did not finish and were left out. A run that recorded no culture at all is left out beside runs
that did record one -- it can be placed neither with them nor on its own -- and when no run recorded one,
the fit says so instead of calling them one culture. Where there is no culture term to fit, the culture
spread and the ICC are reported as not estimated rather than as zero, which would read as a finding the
study cannot make. One culture is reported for what it is: the result is about that culture only, and the
study cannot say whether another would show the same. Each caveat carries a code beside its English
wording, so a console says it in the reader's language rather than matching on the text. A lab server fits
the same model for one study at `GET /api/v1/studies/{id}/analysis`, which is what the console's **Compare the arms** shows, because the
server is the only place that knows which culture each run was on. It is a screening tool, not a substitute
for the analysis a paper needs.

## Server, agents and roles

`cellenv-server` adds what a lab shares: devices, cultures with health scores and rest periods, users with
roles (researcher, approver, operator, admin), lab and project policies with two-person approval, a job queue,
and a lab-wide audit chain. Device agents (`cellenv-agent`, `cellenv-agent-cl`) connect out over WebSocket,
re-check every assignment against their own device limits, and stop by themselves if their lease runs out.
The messages are in [proto/v1/messages.md](https://github.com/cellenv/cellenv/blob/main/proto/v1/messages.md).
