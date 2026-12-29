# CLI reference

`cellenv --help` and `cellenv <command> --help` print the same, from the installed version.

Exit codes: `0` success, `1` the run or request failed, `2` rejected (invalid parameters, a safety check,
or a command-line mistake), `130` interrupted.

## Parameters

Commands that take a template accept both, merged in this order:

- `-p '{"channels": [27, 28], "trials": 20}'` or `-p @params.json`: a JSON object.
- `-P key=value`, repeatable: `value` is read as JSON when it parses (`27`, `[27,28]`, `true`), else as a
  string. Quote brackets for your shell: `-P 'channels=[27,28]'`.

## Local commands (no server)

| Command | Does |
| --- | --- |
| `cellenv init template\|backend NAME [--dir D] [--force]` | Write a package for a new template or device backend, ready to install and test |
| `cellenv templates [--json] [-t FILE]` | Installed templates: id@version, stimulates or records, default duration, title |
| `cellenv schema TEMPLATE [-t FILE]` | JSON Schema of the parameters and the template's envelope |
| `cellenv run TEMPLATE [params] [options]` | Run once and write a result package |
| `cellenv runs [--out DIR] [--limit N]` | Local runs, newest first |
| `cellenv recover [--out DIR]` | Write the result of runs whose process died, as FAILED with `INTERRUPTED`. Runs still going are left alone |
| `cellenv show RUN [--json] [--out DIR]` | One run: state, device, parameters, charge, policy, audit chain, summary, files. `RUN` is a job id, its first characters, or a folder |
| `cellenv export RUN [-o PATH] [--license URL] [--author NAME]` | One run as an [RO-Crate](concepts.md#sharing-a-run), to share or deposit: a `.zip`, or a folder if the name does not end in `.zip`. Exits `1` if the package no longer matches its manifest |
| `cellenv lake [RUN_OR_FOLDER ...] [-o DIR] [--format parquet\|csv] [--no-verify]` | Many runs as three tables for an analysis across runs: `runs`, `trials` and `channels`, with `lake.json` saying what went in. Default: every run in the local runs folder. Parquet needs pyarrow (`pip install 'cellenv[lake]'`); CSV has the same columns. A run whose files no longer match its manifest is left out and named |
| `cellenv analyze LAKE [--response COLUMN] [--fixed COLUMN] [--group COLUMN] [--covariate COLUMN] [--reference ARM] [--study ID] [--json]` | Compares the arms over many runs with the culture as a random effect, so runs that share a culture are not counted as separate cultures. Each arm's estimate, each difference from the reference arm with its interval and p, the spread between and within cultures, and the notes the fit could not keep quiet about |
| `cellenv terms [NAME] [--json]` | What the fields of a result mean, their units, and the species, cell types and cell lines it knows. With a name (`delivered`), an identifier or a field (`safety.failed`), that one word: its meaning, what it relates to and where it is recorded ([all of them](terms.md)) |
| `cellenv doctor` | Python, installed packages, backends, templates, a simulator smoke run, the saved server login |

`cellenv run` options:

| Option | Default | Meaning |
| --- | --- | --- |
| `--backend NAME` | `sim` | Device backend; each adapter you install adds its own name |
| `--seed N` | random | Simulator seed |
| `-O KEY=VALUE` | none | Option for the adapter when the device is opened, repeatable: `-O layout=hex-61` for the simulator, `-O path=run/spikes.npz` for `replay` |
| `--policy FILE` | none | Lab policy (`cellenv-envelope/1`), intersected with the template's envelope |
| `--health X` | `1.0` | Culture health score, 0 to 1; health tiers in the policy narrow limits |
| `--culture ID` | `unassigned` | Culture id for per-culture daily charge budgets |
| `--species`, `--cell-line`, `--cell-type` | none | What the culture is: a name, an identifier, or `"name (identifier)"`. [Recorded in the result](concepts.md#what-a-culture-is-and-what-a-field-means) and used for nothing else. Needs `--culture` |
| `-t, --template-file FILE` | | Load templates from a Python file (repeatable) |
| `--isolate` | off | Run the template in its own process, without the device or the guard in reach ([what that covers](safety-envelope.md#templates-in-a-process-of-their-own)). Use it for a template you did not write |
| `--out DIR` | `cellenv-runs` | Where result packages go (`CELLENV_RUNS_DIR`) |
| `--json` | | One JSON line instead of the readable summary |

## Arrays and replays

The simulator wears any of the arrays in `cellenv.layout`, so a template can be run against the geometry it
will meet before it meets one:

```bash
cellenv run baseline --backend sim -O layout=hex-61        # 61 sites at 100 um, six neighbours each
cellenv run baseline --backend sim -O layout=probe-32      # a linear shank: two neighbours each
cellenv backend spec sim -O layout=mea-60                  # the 8x8 grid with its corners left out
cellenv backend spec cl --save rig.json                    # ... or the geometry of your own rig,
cellenv run baseline --backend sim -O layout=rig.json       # which the simulator will wear
```

| Layout | Sites | Pitch | Shape |
| --- | --- | --- | --- |
| `grid-8x8` (default) | 64 | 200 um | A square grid; what most templates are written against |
| `mea-60` | 60 | 200 um | The same grid without its four corners |
| `hd-16x16` | 256 | 17.5 um | Ten sites inside one pitch of the 200 um grid |
| `hex-61` | 61 | 100 um | Hexagonal: six neighbours rather than eight |
| `probe-32` | 32 | 50 um | A linear shank: one site either side |

Stimulation is capped by the safety envelope, not by the array: a template declares how many channels it may
touch and a policy can only narrow that, so on `hd-16x16` a run or a check that names channel 200 is refused
with `CHANNELS: channels out of range` while the template's envelope allows 64. Observation uses every site.
Widening an envelope is a safety decision, so it is written in the template or the policy on purpose, and a
template meant for a dense array declares its channel count there.

Geometry decides who hears a pulse, so the same template over the same seed gives different numbers on
different arrays. That is the point: an analysis that quietly assumes eight neighbours says so when it meets
a shank. A path in place of a name reads the layout out of a device spec, which is how a run wears the shape
of a particular rig.

The `replay` backend hands back a recording instead of a device:

```bash
cellenv run baseline --backend replay -O path=cellenv-runs/baseline-ab12/spikes.npz
cellenv backend spec replay -O path=spikes.npz             # what the recording says it came from
```

`observe()` returns the spikes the recording holds for that stretch of its own clock, so the same analysis
over the same recording gives the same answer, which is what makes a result checkable by someone who was not
there. `stim()` raises instead of pretending: the pulses in a recording already went out, at the times it
says. A template that only observes runs unchanged; one that stimulates stops with that reason. `-O path=`
takes a recording or a run folder holding one, and `-O channel_count=` names the array's size when the
recording does not carry a device spec to say it.

A run that asks for longer than the recording covers fails, with the recorded length and the length asked
for, rather than being answered with silence: a two second recording read as twenty seconds would otherwise
come out as a tenth of the firing rate and look like an ordinary result. `-O allow_short=true` asks for the
quiet windows on purpose. `simulated` in the result package is the recorded device's own answer, because a
replay of a real rig's recording is real data that simply cannot be stimulated; a recording with no device
spec is not reported as simulated, and `cellenv backend spec replay` says so.

## Device checks

```bash
cellenv backend spec sim                      # electrodes, calls and timings as the adapter reports them
cellenv backend spec sim --save device.json   # ... written out, to correct into what the lab believes
cellenv backend check sim --declared device.json   # read it, measure the timings, compare with the file
```

`check` exits 0 when the device agrees with the declaration, 2 when it differs, and prints each difference
in one line. `--channel` picks the channel to probe (0 by default), `--repeats` the probe pulses for the
round trip, `--settle-repeats` and `--settle-window` the pulses and the window for the settling measurement,
and `--no-settle` skips it. `-O key=value` passes options to the adapter when the device is opened, so
`-O seed=7` reaches the simulator.

Probe pulses are stimulation like any other, so every one of them goes through the envelope before it
reaches the device, and a denied pulse is not delivered -- the report says it was denied and stops, rather
than measuring around it. `--policy` names the lab's envelope; without one the probe runs under its own
limits alone (1 uA for 200 us, one channel, 100 nC in all), and a lab policy can only narrow those. The
command prints what it is about to deliver -- the channel, the pulse count and the charge -- before it
delivers any of it, and prints what it did deliver, under which policy, afterwards; a check whose charge
would not fit the policy's budget for one run is refused before the first pulse rather than stopped part
way. `--culture` names the culture the charge is spent on and `--health` its health score; the culture's
charge for the day is kept in `OUT/culture-charge.jsonl` (`--out`), the same ledger `cellenv run` keeps, so
checks and runs spend one budget between them. `--audit PATH` writes the probe's audit chain to a file,
the same chain a run writes; the file must not already exist.

`check` also exits 2 when a timing it set out to measure did not come back -- the policy stopped the probe,
the device refused it, or nothing was visible on the channel -- because a script reading the exit code
should not read a check that measured less than it tried for as a pass.

```bash
cellenv backend check cl --policy lab-policy.json --culture cul_8ff --channel 27 --yes
```

On a device that is not a simulator, `check` requires `--channel`, because channel 0 is a default and not a
decision, and `--yes`, so that the pulses are delivered against someone's yes rather than against a default.

The settling number is a lower bound read from spike counts, which is all a `Device` offers, so a quieter
channel or fewer pulses can only make it shorter. That is why `check` faults a device for settling slower
than the lab declared and never for settling faster.

## Validation as a run

`cellenv backend check` is for the bench: it opens a device there and then. A lab server needs the same
answers about a device that is in use, under the queue, the guard and the daily charge budget every other
run goes through -- which is what the `validation` template is.

```bash
cellenv run validation -p '{"declared": {"channel_count": 64, "layout": "grid-8x8", "calls": ["stim"]},
                            "decide_every_ms": 20, "channel": 27}'
```

It measures six things and writes them to `validation.json` beside the manifest, with the number of
repeats, the median and the quartiles for each -- and no p-values, because a check answers in measurements
and not in significance:

| # | Item | How | Refuses a submission |
| --- | --- | --- | --- |
| 1 | device spec | `spec()` against the spec the lab declared | yes |
| 2 | film placement | the distance from each hole to the electrode it was matched to | only with a film |
| 3 | limits | one pulse over the amplitude, one over the width, one on a blocked channel -- each refused for the limit it was asking about | yes |
| 4 | round trip | `round_trip_n` observations of `observe_ms`, with no pulse | only with `decide_every_ms` |
| 5 | evoked response | `trials` stimulus and `trials` sham trials, shuffled together | never |
| 6 | activity | the culture's rate before and after item 5 | never |

The round trip is timed without stimulating: five hundred probe pulses would spend the probe budget many
times over, and what a loop waits for is the data coming back. The cost including a pulse is what item 5
delivers anyway. If any of items 1 to 4 fails, item 5 is not run at all -- the culture is not stimulated to
find out more about a device that is already outside its spec.

Item 5 answers with the difference between the two kinds of trial and a 95% interval for it. An interval
that holds zero means no response was seen in these trials; it does not mean the device is at fault, or the
culture, and the record says so. An interval wholly below zero is a response too -- the culture fired less
under the pulse than without it -- and is recorded as one rather than as an absence.

Item 3 asks for each pulse on a channel the policy allows and expects the refusal to name the limit it was
asking about: an over-amplitude pulse asked for on a blocked channel is refused for the channel, and the
amplitude ceiling is never reached. A lab that has blocked every channel of a device gets `not_run` for
this item, because nothing can be taken to a limit there -- and nothing can be stimulated either.

On a lab server the declaration is the lab's, not the submitter's. A researcher who writes the spec their
own check is graded on has checked nothing, so the server fills `declared` in from what the lab registered
for that device and refuses a submission that carries one of its own:

```bash
curl -X PUT $CELLENV_URL/api/v1/devices/rig-1/declaration -H "$AUTH" \
  -d '{"declared": {"layout": "mea-60", "channel_count": 60, "calls": ["stim", "observe"]}}'
```

A declaration names the array, the channel count and the calls at the least, and nothing outside a device
spec. A lab server refuses a validation on a real device it has no declaration for
(`DECLARATION_REQUIRED`): item 1 would be unmeasured, the verdict `incomplete` whatever came back, and a
culture stimulated for an answer nobody can use. The console's device page is where an operator writes
the three fields; it shows what the device says beside them and never into them, because a declaration
filled in from the device compares the device with itself. On the bench, where you are the lab, the
template still runs without one and leaves item 1 unmeasured -- and stimulates nothing, for the same
reason. The
file `cellenv backend spec <name> --save` writes is a device spec as the adapter reports it, which does not
include `layout` -- the array is what the lab wired, not what the device knows -- so add that line before
registering it. The values are checked where they are written: a channel count that is not a whole number
is refused there rather than failing the next validation on a device that is fine.

Declaring something else afterwards retires the records taken against the old declaration, the same way a
rewired array does, and a device whose own answers changed retires one too -- but never the limit it
failed to refuse, which no field going stale can bury. Withdrawing a declaration retires records as well: until the lab registers a declaration again, a
validation can only end `incomplete`, so a device whose declaration was taken away has no record that
stands and no runs until it is declared again. What a retired record measured on the device itself is not
retired with it: a limit the device failed to refuse is a fault of the wiring and not of the sentence the
lab wrote, so it goes on refusing runs however the declaration is rewritten. A round trip that failed is the one exception to a failed check stopping a device: it
is a time, measured against whatever decision interval the person who ran the check asked for, so it
refuses the loops it is too slow for (`LOOP_TOO_SLOW`) and leaves the runs that close no loop alone.
Running the template yourself with `cellenv run validation -p '{"declared": ...}'` is still the bench case,
where you are the lab.

A lab server refuses a run on a real device that has no validation record that still stands
(`VALIDATION_REQUIRED`); a simulator needs none. A record stands until the device's array, adapter or
firmware changes, or the policy it was taken under does. A check that failed is the newest thing anybody
measured on that device, so an older pass is not read past it; a record that concluded nothing
(`incomplete`) decides neither way and an older pass still stands. Nothing expires with time -- the server shows how
old it is and leaves that call to the lab.

What the device says it is comes from the device: an agent opens it at each handshake, reads its layout,
firmware, model and adapter version, and sends them with its `hello` (never while a run is on; an adapter
that will not open, or that takes more than ten seconds, leaves the last answer in place and the device
connects anyway). An array rewired while the agent stays connected is therefore seen at its next handshake,
not the moment it is rewired, and a run assigned while that read is still going waits for it to let go of
the device rather than opening it twice. A closed loop refused for a round trip longer than its own
decision interval answers `LOOP_TOO_SLOW`, not `VALIDATION_REQUIRED`: that device has a validation, and
taking it again will not make it faster. The adapter's version is the adapter's own and
is not compared with the agent's. The policy side of the comparison is the device and lab layers the
validation ran under; the template's own envelope belongs to the run being submitted, not to the device.
A closed loop is compared once more, against the measured round trip: a run that decides every `window_ms`
is refused if 99% of the turns measured on that device took longer than one turn has.

## Server commands

| Command | Does |
| --- | --- |
| `cellenv login URL [--token T]` | Check and save the server address and token (`~/.config/cellenv/config.json`, mode 600) |
| `cellenv check TEMPLATE [params] [--device D] [--culture C] [--project P]` | Preflight only: every check, the layer that set its limit, and a one-parameter fix when there is one |
| `cellenv submit TEMPLATE [params] [--device D] ... [--wait]` | Submit; with `--wait`, block until it ends and print the summary |
| `cellenv jobs [--state S] [--limit N]` | Jobs on the server |
| `cellenv job ID` / `cancel ID [--reason R]` / `download ID [-o FILE]` | One job, cancel it, download its result bundle |

`CELLENV_URL` and `CELLENV_TOKEN` override the saved login; `CELLENV_CONFIG` moves the file.

## Other commands

| Command | Package | Does |
| --- | --- | --- |
| `cellenv-envelope show POLICY [--health X]` | cellenv-envelope | A policy as in force at a health score, with its digest |
| `cellenv-envelope combine A B ...` | cellenv-envelope | Intersection of policies |
| `cellenv-envelope verify AUDIT.jsonl [--key K]...` | cellenv-envelope | Check an audit hash chain and its signatures. Repeat `--key` for a log signed with more than one |
| `cellenv-server` | cellenv-server | Lab server; `cellenv-server device add NAME` prints an agent token |
| `cellenv-server audit verify` | cellenv-server | Check the lab's audit log, its signatures and its witness. Exit code 1 if anything does not match |
| `cellenv-agent --backend sim ...` | cellenv-protocol | A device agent for any installed backend |
