# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). All packages share one version ([GOVERNANCE.md](GOVERNANCE.md)).

## [Unreleased]

## [1.1.0] - 2026-12-31

### What 1.1.0 adds

- **An experiment can name its electrodes by where they are.** A film -- holes at positions in micrometres
  -- is laid on the array of the device a run is going to, and the same plan then runs on an array numbered
  or spaced differently. A preregistered study can fix the geometry of an experiment rather than the
  numbering of one rig.
- **The console is laid out as a lab**, and an array is drawn where its electrodes are rather than as eight
  sites to a row, which [1.0.0](#100---2026-12-30) listed as a known limit.
- The frozen surface of the 1.x line is unchanged: 9 schemas, 18 modules, 131 recorded names, 8 reason
  codes. A template, an adapter or a policy written against 1.0.0 keeps working, and everything here is an
  optional field or a new screen.

### Upgrading from 1.0.0

- **Back up the server's data folder first.** The database moves to schema 10 when the server starts
  (schema 9 records the film a run was submitted with and where each hole sat, schema 10 the film a study
  registered in place of channel numbers). A folder 1.1.0 has started once cannot be opened by a 1.0.0
  server again, which refuses a schema newer than its own, so the backup is what makes going back possible.
- **Nothing else is required.** A device agent that says nothing about its geometry is listed by channel
  number as before, a run submitted with channel numbers is unaffected, and a study registered with channel
  numbers keeps running.

### Devices

- **A film in place of channel numbers.** A run can be submitted with a film -- holes at positions in
  micrometres -- and the server works out which electrode each hole sits on from the device's own
  coordinates, records the distance for every hole, and fills the template's channel parameters in the
  film's own order. The same plan then runs on arrays that number their channels differently.
  `cellenv.film` holds the calculation, so the console draws what the server decides with.
- **A film is refused rather than quietly moved.** Two holes on one electrode, a film whose holes the
  template has no parameter for or more holes than it accepts, a submission that carries a film and channel
  numbers both, or a client whose own placement names other electrodes: all answered with
  `PLACEMENT_INVALID` and the holes at fault. A device that does not say where its electrodes are takes no
  film.
- **Every filmed run is held to the placement limit.** A validation measures the film it was run with,
  which says nothing about the next film, so each submission is refused if one of its own holes sits
  further than `CELLENV_FILM_ERROR_UM` (75 µm by default) from the electrode it lands on. `0` turns the
  check off and leaves the distances on the record.
- **A rewired rig stops a filmed run.** The film, the placement and the array it was worked out against are
  written with the run; if the electrodes move while it waits, it fails at assignment with `ARRAY_CHANGED`
  and nothing is delivered. Runs submitted with channel numbers are unaffected.
- **Validation item 2 measures.** The placement item of a validation holds every hole's distance against its
  limit (75 µm by default), names the holes that sat further out, and writes them into `validation.json`.
  A validation stimulates one electrode, and a film of one hole fills that single channel, so a check can be
  run with a film like any other run. A run that carries no film still cannot gate a submission.
- **A check cannot grade its own placement.** Where a film sat is worked out by the server from the device's
  own coordinates; a submission that states its own `placement` is refused, so item 2 is a measurement and
  not a repetition of what the run was told. A preflight now answers the matched electrodes and distances as
  well, so a screen shows what a submission would land on before anything is submitted.
- **A placement says where the film sits.** A film submitted with no placement at all, with an empty one,
  or with only one of the two coordinates, is refused: an empty one was read as the array's own origin, which is a corner, so the run stimulated
  whatever happened to sit there. A position written as `true` is refused too, rather than read as one
  micrometre, and two holes in one spot are refused while the film is being written rather than at the
  first attempt to lay it.
- **A placement without a film is refused.** It measures nothing, and would be written with the run all the
  same and read later as where the holes sat; channel 0 named beside a film is refused like any other
  channel; and a saved run's placement can be sent straight back, which is how a filmed run is repeated.
- **A hole's purpose is checked against the parameter it fills.** A template says what each of its channel
  parameters is for (`channel_params` on `Template.info()`, with each parameter's role and how many channels
  it takes), so an observation hole dropped into the stimulated parameter is refused rather than quietly
  stimulating where the plan said to listen.

### Console

- **The console is laid out as a lab.** Five rooms take the place of the sidebar: the library (studies,
  ontology), the prep room (workbench, templates), the safety gate (policy), the incubator (cultures and
  devices) and the archive (runs, audit log). The first screen is the floor plan with every room at work;
  entering one makes it large and leaves the others as its walls. Every address is the same as before.
- **The corridor says where the experiment is.** A line through the rooms shows the run in progress, or the
  one that ended in the last ten minutes: waiting, on the device, rejected and at which check, or stored.
- **A device is drawn from what it sends.** The incubator shows every device with its electrodes at their own
  positions, where each fact came from, and what was not provided. It warns when the lab policy blocks
  channels that the array does not have.
- **Buttons, cards, tables, badges and forms are one set**, and the safety policy screen explains the three
  checks a stimulus passes.
- **Every window of a run is reported as it happens, and drawn three ways against one clock.** A run now
  says, for each recording it takes, what each electrode saw, how long the device took to answer beyond the
  recording itself, and whether a pulse was delivered since the window before. The run screen draws the
  electrodes, the window totals and the round trip on the same time axis, so a slow answer and a quiet
  electrode line up by eye instead of being compared across three pictures with three scales. A device that
  answers with no wait says so rather than drawing an empty picture. A check takes hundreds of
  one-millisecond observations to measure its round trip and reports its own summary instead.
- **A film can be laid on the array by hand.** The experiment screen offers a film in place of channel
  numbers: the holes are drawn over the device's own electrodes, dragged or moved with the arrow keys (a
  quarter of a pitch, or a whole one with Shift) and turned with the bracket keys, with a hole picked out
  to be moved on its own. A table says which electrode each hole landed on and how far off it was, holes
  that clash or that sit beyond the limit are said rather than snapped, and a button moves the film onto
  the electrodes it is nearest -- pressed by a person, never by the screen. A device that does not say
  where its electrodes are says so and asks for channel numbers.
- **The five stages of an experiment.** Setting up, the safety check, waiting, running and the result are
  drawn on the experiment, run and results screens with the current one marked and one line saying what to
  do next. Which stage a screen is on comes from the run's own state, so a reload shows the same stage and
  two screens of one run never disagree.
- **A film can be laid on a check.** The film section is about the template's channel parameters rather
  than only the ones a grid can draw, so a validation -- which stimulates a single electrode -- is placed
  with a film of one hole like any other run. A film also belongs to the template it was drawn for and is
  dropped when the template changes, instead of leaving holes that fill parameters the new one does not
  have.
- **A hole is moved in the directions of the array.** A step is turned back by the film's angle before it
  is taken, so pressing right moves a hole right on a film sitting at any angle; and a hole that is picked
  out is the thing a drag moves, rather than the film sliding out from under it.
- **A film starts over the middle of the array**, on the electrode nearest its centre, instead of at the
  origin -- which is channel 0 on a grid, blocked by many policies, and a whole pitch off the corner of an
  array whose corner has no electrode.
- **The placement limit comes from the gateway** (`film_error_um`, now on `/environment`), so a film the
  screen calls fine is a film the server accepts; and no button offers to rewrite channel numbers a film
  decides, because dropping a hole would leave the rest where the policy refused them.
- **"Reuse these settings" brings the film.** A filmed run is repeated with its film and where it sat,
  rather than with the channel numbers it happened to land on.
- **A result says where the film sat.** A filmed run shows each hole, what it fills, what it is for, the
  electrode it got and how far off it was, and the combination they make. Where the run before it on the
  same culture used the same film, the electrode each hole had then stands beside it and the holes that
  moved are named: two runs of one film land on different channels when the array is another one or the
  film was laid elsewhere, and both are right. A different film is said in words rather than compared.
- **A run under a filmed study is written at the workbench.** A study that registered a film offers a way
  into the workbench with the study loaded -- the template and its fixed values locked, the film on the
  board -- because where the film sits is the one thing such a run decides and a study card has no array
  to lay it on. The server assigns the arm as it always did.
- **A run under a study cannot be written into a deviation.** No value of such a run is typed over or
  dragged in the allowed-range picture: each field says who decided it -- the study, the arm the server
  will assign, or the template -- because the gateway refuses a run that departs from the registration in
  any value, registered or left out. The film moves and turns as a whole, because a hole moved on its own
  is a deviation too. What the gateway refuses, the screen no longer offers -- the safety panel's one-click
  fixes included, because a study registered above a limit is answered by registering another one and not
  by typing over what it fixed; and leaving the study for an ordinary experiment gives the fields back.
- **Smaller things.** A new hole takes the role of the parameter it fills; a hole added after another was
  removed gets a name that is free; the hole table scrolls at phone width; a hole that listens is drawn as
  a dashed outline and one dragged past the edge of the array is held at the edge rather than drawn outside
  the board; changing the template drops the placement carried in from the run that was opened; and the
  line under the submit button says a request was refused instead of saying the check is still running.

### Studies

- **A study registers a film instead of channel numbers.** What is fixed is the holes -- what each one is
  for and where it sits in micrometres -- so the same registered protocol runs on a device whose array is
  numbered differently, which a study registered with channel numbers cannot. Each run records where its
  film was laid and which electrode every hole landed on. Moving or turning the whole film is not a
  deviation even though the numbers come out different, because the geometry of the experiment is
  unchanged; moving one hole away from the rest is, and is refused with `STUDY_MISMATCH`, as is submitting
  another film, or any film at all under a study that registered numbers. A study registered before films
  existed keeps the digest it was registered with and compares channel numbers as it always did.
- **A study's film is read when it is registered.** A study cannot be edited once registered, so a film
  that cannot be read, that fills a parameter the template does not have, that stimulates one the template
  listens to, or that has more holes than a parameter takes is refused at registration rather than at every
  run under it. A run under a filmed study says where the film sits or is refused with
  `PLACEMENT_REQUIRED`; a hole recorded as moved by nothing is not a deviation; and moved holes sent as a
  list are a refusal rather than a server error.

### Documentation

- **The readme says what the console is now**, with the floor plan, the film and the windows reported while
  a run is going, and the console pictures taken again from a server on the demo lab, which now contains
  two runs of one film laid a pitch apart.

- **A DOI to cite.** Zenodo archives each GitHub release from 1.0.0 on. The READMEs, `ATTRIBUTION.md`, `CITATION.cff` and
  `codemeta.json` give the DOI that stands for every version, [10.5281/zenodo.25771076](https://doi.org/10.5281/zenodo.25771076); 1.0.0 itself is
  [10.5281/zenodo.25771077](https://doi.org/10.5281/zenodo.25771077).

### Devices

- **An array is drawn where its electrodes are.** A device agent now says where the sites sit at its
  handshake (`electrodes`, `pitch_um`, and what the adapter supports), so the console draws the array the
  lab is wired to instead of eight sites to a row. On a 60-channel MEA the missing corners stay missing; on
  a hexagonal array the centre site is in the centre; a linear probe is drawn as a line and says when it has
  been laid on its side. The channel map, the chip on the culture picture and the per-channel heatmap all
  read the same geometry, an arrow key moves to the neighbour that lies that way rather than to the channel
  number plus eight, and every picture carries a scale bar because a pitch can be 17.5 um or 200 um.
- **A device whose geometry nobody has read is listed by channel number**, and says so, rather than being
  drawn as a grid that would be a guess.
- **A finished run is drawn as it was run.** The array is written into the run's provenance when the run is
  assigned, so rewiring a rig, or editing a lab's own device spec, does not move the electrodes of a result
  that already exists. Both are optional fields: an agent or a run from before this says nothing and is
  listed by number.

## [1.0.0] - 2026-12-30

### What 1.0.0 means

- The public surface of the four packages is frozen: the names recorded in `scripts/check_contracts.py`
  (9 schemas, 17 modules, 118 names, 8 reason codes) keep their meaning for the whole 1.x line, and CI
  refuses a change to them. A template, an adapter or a policy written against 1.0.0 keeps working.
- Result packages, the audit chain, the agent protocol and the policy format stay readable by later 1.x
  releases; a reason code is added, never repurposed.
- What is *not* frozen: the console's screens, the contents of `scripts/`, and anything a release note
  marks as provisional.

### What 1.0.0 does not include

- **Adapter setup from the console is v1.1.** An adapter is still configured from a file; the console shows
  what a device says and what the lab declared, and that is as far as it goes. The film over the array --
  registering its holes and recording the distance from each hole to the nearest electrode -- comes with it,
  which is why a validation's placement item reads "not run" for every run in this release.
- **No real hardware has been validated yet.** Every number in this repository comes from the simulator or a
  replay. The hardware items stay in [ROADMAP.md](ROADMAP.md) under v1.x, where they wait on a vendor.
- **Known limit: the console draws an 8x8 array.** The array picture places 64 sites on a square grid
  whatever the device's layout is, so on `mea-60`, `hex-61` or a lab's own spec two sites can look like
  neighbours when they are not. The coordinates in the result package and in `cellenv backend spec` are the
  device's own and are unaffected; v1.1 draws the picture from them.
- The v1.1 work is added as optional fields and new screens, so nothing frozen here moves
  ([docs/compatibility.md](docs/compatibility.md)).

### Upgrading from 0.5.0

- **Back up the server's data folder first.** The database moves to schema 8 when the server starts (schema 8
  adds `devices.declared`, the spec the lab declares for a device), and 0.5.0 refuses a folder that has
  been opened by 1.0.0.
- **A real device now needs a declaration before it can be validated or run on.** Register the array, the
  channel count and the calls on the device's page in the console, or with
  `PUT /api/v1/devices/{id}/declaration`, before the first run after the upgrade. Simulators and replays
  need none.

### Devices

- **A device says whether it has been validated.** The record that stands for a device -- its verdict, how
  old it is and the round trip measured -- is on the device page, with "runs are refused" where there is
  none, so an operator does not have to search the run list for it; `GET /devices` answers with it. A
  validation's own result page reads the record: the verdict, and for each of the six items what it
  measured and whether a failure refuses a run. The README shows both screens.
- **A check with nothing to compare does not stimulate a culture.** A lab server refuses a validation on a
  real device it has declared no spec for (`DECLARATION_REQUIRED`, with where to register one), and the
  template delivers nothing when it is run without a declaration anyway: item 1 is unmeasured either way,
  so the verdict was `incomplete` whatever the trials came back with and the charge was spent for nothing.
  The console's device page is where the lab writes the array, the channel count and the calls; it shows
  what the device said beside the fields and never into them, warns once when the two differ or when a
  call is one no adapter has, and leaves the choice with the operator; a declaration the server would not
  take is left in the fields rather than thrown away. A simulator and a replay are told they need none. A limit the device failed to refuse now also survives the device's own
  answers changing -- a firmware stepped up on a rig whose handshake has not been read leaves the old
  answer on the server, and a failure must not be buried by a field going stale.
- **The simulator wears other arrays.** `cellenv.layout` holds the shapes in common use -- `grid-8x8` (the
  default, unchanged), `mea-60`, `hd-16x16`, `hex-61`, `probe-32` -- and `-O layout=<name>`, on `cellenv run`
  and `cellenv backend`, opens the simulator on any of them, or on the geometry of a lab's own rig read from
  a device spec file. A pulse is felt by the sites the array puts next to it: eight on a square grid, six on
  a hexagonal array, two on a shank. `cellenv run` now takes `-O KEY=VALUE` for adapter options at all.
- **A recording can be replayed as a device.** `cellenv run --backend replay -O path=spikes.npz` hands the
  recorded spikes back through `observe()`, on the recording's own clock, so the same analysis over the same
  recording gives the same answer -- a result someone who was not there can check, and a changed analysis can
  be run over yesterday's data. `stim()` raises rather than pretending: the pulses in a recording went out
  when it was made. A recording made by `start_recording` now carries the device spec, so a replay knows the
  array it came from.
- The simulator's `observe()` reports one event per spike, not one per millisecond bin that had any, so
  `counts` and `events` agree and a recording holds every spike of the run it came from.
- A recording now stores the stretch of time it covers, not only its spikes, and a replay asked for more than
  that fails with the recorded length and the length asked for rather than answering with silence that was
  never recorded. A replay reports the recorded device's own `simulated`, because a replay of a real
  recording is real data that simply cannot be stimulated. `cellenv backend check` does not stimulate a
  device that does not list `stim` among its calls at all, so an adapter that left it out is never probed on
  a guess; the check ends at 2 with that as the reason. A replay opened with `-O allow_short=true` is
  recorded as such in the manifest, which now keeps the device's own account of the run as it finished. An
  option an adapter cannot take names the ones it can (`device_class` on the backend), and only opening the
  device reads a `TypeError` as bad input -- past that it is a bug and says so. An option whose value the
  adapter cannot hold (`-O seed=abc`) names the option and what went wrong, on `cellenv run` as well, and a
  replay reads its own options before it opens the recording. The message names the options and never their
  values, because an adapter's options carry tokens and a failed open is printed, written into the result
  package and sent on with the run's error. The simulator checks its numbers when it opens, so a value that
  is not one names the option it came from.

- **A device is checked by a run, not only at the bench.** The `validation` template measures the device
  against the spec the lab declared, asks the guard for three pulses that break its limits, times five
  hundred turns of a loop without stimulating, and compares stimulus trials with sham trials on the same
  channel -- through the same queue, the same guard, the same daily charge budget and the same audit chain
  as any other run. The result package carries `validation.json`: every item with its repeats, median and
  quartiles, and no p-values, because a check answers in measurements and not in significance. If the
  device or its limits fail, the culture is not stimulated at all. A lab server now refuses a run on a real
  device that has no validation record that still stands (`VALIDATION_REQUIRED`, off with
  `CELLENV_REQUIRE_VALIDATION=false`); a simulator needs none, and a record stands until the array, the
  adapter, the firmware or the policy changes. An agent now reads the device's own layout, firmware, model
  and adapter version at each handshake and sends them with its `hello`, so an array rewired between two
  sessions is seen before the next run rather than after it; it is never read while a run is on, an adapter
  that will not open or that takes more than ten seconds leaves the last answer in place, and a value a
  numpy array hands over is sent as the plain number or text it is. A run assigned while that read is
  still going waits for it to let go of the device instead of opening the same device twice, and the two
  sides of the comparison are read the same way, so a firmware the adapter spells `(1, 2)` and the record
  holds as `[1, 2]` is still the same firmware. A closed loop refused for a round trip longer than its own
  decision interval now answers `LOOP_TOO_SLOW` rather than `VALIDATION_REQUIRED`: that device has a
  validation, and taking it again will not make it faster. A reconnection while a read is still going waits
  on that read instead of starting a second one, and a run waiting for a read answers a cancel or a lease
  that ends while it waits rather than after the adapter finally opens. A run given back that way ends as
  `CANCELLED`, or `LEASE_EXPIRED` when it was the lease: nobody found anything wrong with it, and showing
  it as a refusal told an operator to go and check device limits over a run they had stopped themselves.
  The audit log says the run was given back rather than that a device check refused it, and the console no
  longer promises a record of a run that never started. The console shows a declared spec as its own
  fields, with a list of electrodes as a count rather than a row of `[object Object]`, and no longer
  carries the server's own declaration back into a run submitted from the parameters of an earlier one.
  What the lab declared is the lab's: a server fills item 1's declaration in from what was registered for
  that device (`PUT /api/v1/devices/{id}/declaration`) and refuses a submission that carries one of its
  own, because a researcher who writes the spec their own check is graded on has checked nothing. A
  declaration names the array, the channel count and the calls at the least, and nothing outside a device
  spec, and its values are checked where a person writes them rather than failing the next validation on a
  device that is fine. Declaring something else afterwards retires the records taken against the old
  declaration, and so does withdrawing one, but only what a record says about the declaration is retired
  with it: a limit the device failed to refuse is a fault of the wiring, so it goes on refusing runs
  however the declaration is rewritten, and writing an old declaration back no longer brings a pass from
  before that failure back with it; the same holds for the policy it was taken under, which retires what a
  record proves about a device that passed and not a limit the device failed to refuse. A preflight (`POST /api/v1/jobs:validate`) now answers what a
  submission would about the device itself, so `VALIDATION_REQUIRED` and `LOOP_TOO_SLOW` are on the screen
  before the button rather than after it. A round trip that failed refuses only the loops it is too slow for, because it is a time
  measured against whatever interval the person who ran the check asked for: one strict check would
  otherwise have taken a whole rig out of service for runs that close no loop. Item 3 asks for each pulse on a channel the policy allows and expects the refusal to name the limit
  it asked about, so a lab that had blocked the channel the check was given no longer passes it on three
  refusals that were all about the channel. A check that failed is the newest thing anybody measured on a
  device, so an older pass is not read past it. Item 5 reports an interval wholly below zero as the
  response it is -- a culture that fired less under the pulse -- rather than as no response seen.
  A closed loop is compared once more against the measured round trip: a run that decides every `window_ms`
  is refused when 99% of the turns measured on that device took longer than one turn has. The validation
  runs the same in a process of its own, which is how an agent runs templates by default: the policy in
  force, the charge the guard has let through and the adapter's own spec are all reachable over the pipe.
- `make crate-check` tries the validator again when it cannot reach what it fetches while it runs, which
  on a slow network was failing a clean checkout's first attempt and passing its second.

- **A device can say what it is, and a lab can check it.** An adapter may answer `spec()` with its electrode
  positions in micrometres, the calls it really implements and its own timings. `cellenv backend spec <name>`
  prints that and `--save` writes it out; `cellenv backend check <name> --declared device.json` opens the
  device, measures how long one stim-and-observe turn takes and how long a pulse stays visible afterwards,
  and names every way the device differs from what the lab wrote down -- a channel map off by a row, a
  channel that is not there, a call the adapter does not offer, a settling window longer than assumed -- and
  exits 2 when it differs. Settling is read from spike counts, so it is a lower bound: a device is faulted
  for settling slower than declared, never for settling faster. The check says what is there and decides
  nothing about safety: every probe pulse goes through the guard first, under the lab's policy (`--policy`)
  narrowed by the probe's own limits, on the culture named (`--culture`, `--health`) and in the same audit
  chain a run writes (`--audit`). The culture's charge for the day is the same ledger `cellenv run` keeps,
  so a check cannot hand a culture its daily cap again by being run twice. A pulse the policy denies is not
  delivered and the check says which code denied it; where a rate limit is slower than the measurement would
  like, the measurement waits on the device's clock. The command prints the channel, the pulse count and
  the charge before it delivers any of it, refuses a check whose charge would not fit the policy's budget
  for one run, exits 2 when a timing it set out to measure did not come back, and requires `--channel` and `--yes` on any
  device that does not say it is a simulator. An adapter written before
  this keeps working, and the check says the layout is unknown instead of inventing one.
- `Guard.wait_s(t_s, channels)` says how long until a channel may be stimulated again under the rate limit,
  so a caller with a choice about when to stimulate can wait out a `RATE` denial rather than take it.

### Console

- **A refused request is read by its code, in the operator's language.** The console had Korean words for
  some reasons and fell back to the server's English sentence for the rest, so a researcher saw a mix.
  Every reason the server answers with now has Korean and English text and a line on what to do about it,
  and the pages that show a refusal -- submission, policy, the lab, studies, sharing -- show that instead of
  the raw message. The server's own `message` is unchanged: it is what the audit log and a bug report carry.
  A code that stands for a whole status, such as a plain 409, keeps the server's sentence beside those
  words, because "that cannot be done in the current state" does not say that the name is already taken or
  that a loop would run late. A test fails the build when the server grows a code the console has no words
  for, when a status-wide code drops that sentence, or when a reason sends an operator to a screen the
  console does not have. That test read only the codes a route puts in a `detail` dict, and not the ones a
  service error carries beside its message, so five were still English on a Korean screen -- a study with
  too few runs to compare its arms, one with no finished run, an export that could not be gathered, and
  the two about an ethics approval. They have words now, and the test reads both ways a code travels.
- **One wording across the console.** The Korean and English text was read end to end: the same thing now has the
  same name on every screen (a policy or protocol fingerprint, charge used, charge left, unfinished runs, export
  checks), labels are short, and instructions say what to do. Two mistakes went with it: the English study page
  called the fingerprint a "digest", and the Korean ontology page called the amplitude limit "strength".

### Fixed

- A device whose channel count is a numpy integer -- which an adapter built on arrays has -- no longer
  fails the run it finished. The count narrowed the policy, and the policy could not be written out,
  because its digest is taken from JSON. A number a result package cannot hold is now written as the
  number it is, and anything else still raises rather than being turned into text.
- A run whose adapter described itself with something other than an object could not be packaged for
  sharing: `cellenv crate` answered 500. The package is readable from whatever manifest the adapter left.
- An adapter whose `info()` answers with a numpy array -- a firmware reported as `array([1, 2])` -- no
  longer fails the run it finished. An array of more than one number cannot be asked for its `item()`, and
  every road those numbers travel now carries them as the list they already are. A template of your own may
  answer with an array and `ctx.emit` may carry one, isolated or not, on a lab server as much as on a
  runner: the run turns what it measured into plain data once, as it leaves, rather than at each place it
  is written -- the result package, the run's own events, a caller watching live, the message an agent
  sends its server and the row that server keeps.
- An `info()` that answers with something other than a dict, or raises, is read as having said nothing
  everywhere it is read (`cellenv.device.info_of`), so a validation on such an adapter measures the device
  instead of failing on how it describes itself.
- **An adapter written from `cellenv init backend` put its options in every result manifest**, values and
  all, so a token or a password given as `-O` was written into the result package and sent on to a server.
  The template now lists the option *names* and says why. **If you generated an adapter before this,
  change its `info()`**: `"options": sorted(self.options)`, never `self.options`.
- A replay run no longer touches the culture's record. Playing a recording back delivers nothing to a
  culture and observes nothing of it, so it does not move the culture's health, its rest after a run, or a
  hold on a template, and a study arm cannot be filled from a recording (`REPLAY_DEVICE`).
- A result whose adapter describes itself with something other than an object no longer stops the device
  it came from. One such manifest left the job in `RUNNING`, took the device `unreachable` and held every
  job behind it in the queue; a run whose adapter answers `info()` with nothing, or with a line of text,
  now finishes and still records the size of its array.
- A run that turns out to have been a replay leaves the study it was submitted under, with
  `REPLAY_DEVICE` in the audit, instead of filling an arm. The check at submission reads the device's own
  account of itself, which a device that has never connected has not given yet.
- A replay's result names the recording it came from and the digest of its bytes, not the path it was read
  from, which carried whoever's home directory it sat in into a package made to be shared.
- The run manifest records the device's channel count even when the adapter's own `info()` does not
  mention it; every device has one, and a reader that needs the size of the array has nowhere else to look.
- A culture's health is scored against the array the run was actually on, read from the run's own result
  package, rather than against the channel count an agent reports at handshake -- which is its safety
  policy's ceiling on stimulation, 64 by default, and says nothing about a 32 site shank or a 256 site
  array. A shank with every site alive scored 0.71 and had its daily charge halved; a dense array scored
  full marks with three quarters of it silent. The share of the array that is alive is also never above 1,
  so a wrong count cannot earn a culture a bonus, and a device records what its array held once a run on it
  finishes.

## [0.5.0] - 2026-12-27

### Upgrading from 0.4.0

- **Back up the server's data folder first.** The database moves to schema 7 when the server starts (schema 6 adds
  the `studies` table with `study_id` and `arm` on jobs, schema 7 the approval a study runs under), and 0.4.0 refuses
  to open it afterwards. Results, cultures, devices, tokens, jobs and signed audit entries carry over.
- **Nothing is required of a device agent.** A 0.4.0 agent works with a 0.5.0 server and a 0.5.0 agent with a 0.4.0
  server; the signed bytes of an assignment have not changed.
- **A template or backend package made with `cellenv init` now pins `cellenv>=0.5,<0.6`.** One published against the
  0.4 series has to be released again before it installs beside this version.
- **Parquet needs pyarrow**: `pip install "cellenv[lake]"`, or `cellenv-server[lake]` on a server. `--format csv`
  writes the same columns without it.
- Studies are optional. A lab that registers none runs exactly as it did in 0.4.0, and no safety limit or decision of
  the guard has changed.

### Agent protocol

- What a gateway signature covers is now defined byte for byte in `proto/v1/messages.md`, with conformance cases in
  `cellenv_protocol/conformance/` for an agent or a gateway in another language, and on Hugging Face as
  `cellenv/gateway-signing-conformance` with a JavaScript implementation. The signed bytes have not changed.

### Research track

- **A study says which ethics approval it runs under.** Registering a study can record the board, the
  approval (IRB) number, the day it was given and the last day it covers. The record is part of the
  protocol digest, so it cannot be put on afterwards or quietly changed; it travels with every lake export,
  on `study.json` and on each row of `runs`; and once the approval has run out the server stops giving arms
  to new runs (`APPROVAL_EXPIRED`) while the runs already given one keep theirs. `CELLENV_REQUIRE_APPROVAL=1`
  makes it a condition of registering at all. The console asks for it and shows the days left. Three
  designs are ready to fill in under `examples/studies/`: a rest-interval comparison, an amplitude
  dose-response and a counting-window comparison.
- **Arms compared without counting runs twice.** `cellenv analyze lake/` fits `response ~ arm + (1|culture)`
  by REML over an exported lake: each arm's estimate, each difference from the control arm with a 95%
  interval and a p-value, and the spread between cultures against the spread within one. Degrees of freedom
  are between-within, so an arm assigned per culture is judged against the number of cultures rather than
  the number of runs, and the fit names what it cannot settle (an arm with one run, an arm confounded with a
  culture, one culture in the whole study) instead of printing a number anyway. Each caveat carries a code,
  so the console says it in the reader's language. No new dependency: the fit
  is in the standard library. `GET /api/v1/studies/{id}/analysis` fits the same model for one study, and the
  console shows it on the study as **Compare the arms**.

- **Many runs as one table.** `cellenv lake` reads result folders -- a local runs folder, a lab server's
  `runs/`, a single run -- and writes `runs`, `trials` and `channels` side by side, with `lake.json` saying
  what went in and what was left out. The keys an analysis groups by (culture, study, arm) are repeated on
  every row, so the common questions need no join, and nothing is recomputed: every column is copied from
  what the run recorded. A package whose files no longer match its manifest is left out and named, unless
  `--no-verify` says to take it as it is. Parquet is the default and needs pyarrow
  (`pip install "cellenv[lake]"`, or `cellenv-server[lake]` on a server); `--format csv` writes the same
  columns without it. `GET /api/v1/studies/{id}/lake` serves one study's finished runs as a zip, with the
  registration in `study.json` beside the tables, and the console offers it on the study.

- **A question is registered before it is run.** A study fixes the question, the hypothesis, the template at
  a version, the parameters the protocol fixes and the arms with how many runs each plans for, and a digest
  over all of it. Nothing in a study changes afterwards; a different protocol is a different study.
  `POST /api/v1/studies`, `GET /api/v1/studies`, `GET /api/v1/studies/{id}`, `POST /api/v1/studies/{id}:close`,
  and the console's new **Studies** screen, which also submits the next run.
- **The server decides which arm a run is**, drawn among the arms furthest from their planned number of runs,
  so whoever submits does not choose which arm a culture goes into. The job and its result's provenance keep
  the study, the arm and the digest.
- **A run that would depart from the plan is refused and recorded.** Another template, or a parameter the
  study or the arm fixed, is turned down with `STUDY_MISMATCH`; a closed study with `STUDY_CLOSED`, and one
  with every arm filled with `STUDY_COMPLETE`. The registration, every arm given out, every refusal and the
  close are entries in the lab's audit chain, under the new `study` stage. A refused run never reached a
  culture, so it leaves its arm open for the next one.

### Documentation

- **What credit the licences require, and what is only asked.** `ATTRIBUTION.md` (and in Korean) says which licence covers
  the code, the specification, the datasets and the model, what each asks of someone who passes them on, and the wording
  we suggest for a paper, a product or another implementation. No licence has changed.
- `CITATION.cff` names the author as a person, so a generated citation reads "Ji, M.", and gives the release date.
  `codemeta.json` carries the same for software indexes, and `check_versions.py` keeps both in step with the changelog.
- The copyright holder is written the same way everywhere: `Myeongjin Ji` in every `NOTICE` and in the packages'
  metadata, matching the citation files. Only the spelling of the name changed.

### Fixed

- A reason of its own in a job error (`NO_ELIGIBLE_CULTURE`, and now the study codes) is answered as
  `detail.code`, where clients and the console's own messages read it, instead of a level deeper.

## [0.4.0] - 2026-12-26

### Upgrading from 0.3.0

- **Back up the server's data folder first.** The database moves to schema 5 when the server starts, and 0.3.0 refuses to
  open it afterwards. Results, cultures, devices, tokens and signed audit entries carry over.
- **A 0.3.0 device agent works with a 0.4.0 server**, and a 0.4.0 agent with a 0.3.0 server. Nothing new is required of
  either side: signed assignments start only once `CELLENV_GATEWAY_KEY` is set on the server and the same key is given to
  the agents, and an agent with no key runs as before.
- **A template or backend package made with `cellenv init` pins `cellenv>=0.3,<0.4`**, so it has to be released again with
  `>=0.4,<0.5` before it installs beside this version.
- No safety limit and no decision of the guard has changed. A run of 0.3.0 verifies against 0.4.0 unchanged.

### Runner

- **A stop takes at most two seconds.** A cancel, a lease ending or the server shutting down used to wait for the
  observation in progress, which can be ten minutes; a recording longer than `max_stop_s`
  (`CELLENV_MAX_STOP_S`, `cellenv-agent --max-stop`) is now taken in slices of that length, with the stop looked
  at in between. The window a template receives is the same as before. A stop never interrupts a pulse. A stop
  while the run's closing baseline is being recorded cuts that recording short and keeps what it measured, so
  the run still completes.
- **A template's process is kept small.** It starts in a scratch folder of its own, removed when the run ends, so
  what a template writes without saying where no longer lands in the result folder or wherever the server was
  started. It runs under limits on address space (4 GiB), open files (256), file size (8 GiB) and core dumps, set
  by the process on itself before the template is loaded, as hard limits, so the template cannot raise them again
  and never above what the agent itself was given; `LocalRunner(isolation_limits=Limits(...))` changes them. A
  template that takes more than its limit fails its own run and leaves the gateway and the other runs as they
  were. Not every system sets every limit: Windows has none of this, and macOS refuses to cap address space -- a
  limit on the heap is tried instead, and on the macOS this was checked on (26) that is refused too, so no memory
  limit applies there. What a system would not set is named in the lab's log when a run starts, and
  `isolation.unsupported_limits()` answers it without starting a run. The other limits hold on every POSIX system
  tried.
- What a template prints to stderr now stays with its process instead of going to the lab's log, and the end of it
  is quoted in the record when the template crashes, so a crash says what the template was doing.

### Agent protocol

- **The gateway can sign what it tells a device to do.** With `CELLENV_GATEWAY_KEY` on the server and the same key
  on an agent (`--gateway-key-file`, `CELLENV_AGENT_GATEWAY_KEYS`), every `assign`, `cancel` and `upload` carries an
  HMAC-SHA256 signature over the whole message. An agent given a key runs nothing that is unsigned, signed with
  another key, more than 300 s old or more than 300 s ahead of its own clock, and answers with
  `reject SIGNATURE_INVALID` without stimulating the culture;
  a gateway that cannot sign turns such an agent away at the handshake rather than after a run is set up. An agent
  with no key behaves as before, so both sides can be given the key one at a time, and holding two keys at once is
  how a key is replaced. `/environment` names the key in force (`gateway_key_id`); no key is ever sent over the wire.
  Whatever a frame holds, `verify_message` answers with a refusal and nothing else: a signature or a time of the
  wrong type, a time that is not a finite number, and a time outside the window either way are all turned down.

### Lab server

- **Queued runs are taken in a fair order, not the order they arrived.** Each culture has a score, health ×
  (1 − the share of today's charge budget it has used), and the queue takes the highest first; runs on the same
  score keep arrival order. A culture that has been worked hard all day no longer keeps a device while a rested
  one waits behind it. A culture with no health score yet, or under no daily cap, scores as if unused. The score
  is in the audit log on each assignment, and the console says it on the workbench and on a queued run.
- **A template that leaves a culture much less active is put on hold for it.** The server compares the activity recorded
  before and after each completed run. If a template that stimulates loses more than 30% of it
  (`CELLENV_ACTIVITY_DROP_HOLD`), that template takes no more runs on that culture, queued ones included, until an operator
  says what was checked and releases it. Other templates and recording without stimulation still run. The hold and the
  release are in the audit log and on the Cultures page. Runs without a recording before and after, and runs that did not
  complete, are not judged. 30% has been tried on the simulator only.
- The database moves to schema 5 when the server starts. Back up the data folder first: 0.3.0 refuses to open it afterwards.

## [0.3.0] - 2026-12-25

### Upgrading from 0.2.0

- **Back up the server's data folder first.** The database moves to schema 4 when the server starts, and 0.2.0 refuses to
  open it afterwards. Results, cultures, devices, tokens and signed audit entries carry over.
- **If your audit log is signed, keep `CELLENV_AUDIT_KEY` set**, for `cellenv-server` commands too: neither starts without
  it now. If device agents sign with a key of their own, add it to the server's `CELLENV_AUDIT_VERIFY_KEYS` first.
- **A template or backend package made with `cellenv init` pins `cellenv>=0.2,<0.3`**, so it has to be released again with
  `>=0.3,<0.4` before it installs beside this version.
- A 0.2.0 device agent works with a 0.3.0 server. No safety limit and no decision of the guard has changed.

### Console

- **Nothing runs off the side any more.** At phone and small-laptop widths, tables left their cards and the page
  scrolled sideways, and the workbench cut off what its menus had selected. `make ui-smoke` now checks every screen for
  this at 1280, 1024 and 390 px. The language switch is also there on a phone.
- **The Korean text is rewritten, and the English follows it.** One word for one thing on every screen (a submitted
  experiment is a run, "실행"), template and parameter descriptions in Korean, reasons in sentences instead of codes,
  numbers with separators, and the same units everywhere. Audit entries stay as they were recorded.
- **The reservoir and activity-clamp templates open ready to submit.** Their input and sense channels started empty, so
  the workbench began with an error and said it was waiting for a check.
- **A run waiting for a device that is not connected says so,** on its page and before submitting. It used to say
  it would start soon.
- **Loading an earlier run shows the allowed range** also when that run left its pulse at the defaults.
- **A run's page lists its settings by name and unit** instead of raw JSON, and its history without a line per trial.
- **A policy for a new project** is picked from the list and named there; typing a name and pressing Enter gave no sign
  of having worked.

### Added

- **A signing key can be replaced.** Signed audit entries name their key (`key_id`), and `CELLENV_AUDIT_VERIFY_KEYS`
  holds the keys that only check: the ones replaced, and those device agents sign with. Changing `CELLENV_AUDIT_KEY`
  used to make the whole lab log read as broken, and so did setting one on a lab that had been running unsigned.
  `verify_chain` takes several keys, and `cellenv-envelope verify` several `--key`.
- **The end of the lab's audit log can be recorded outside the data folder.** With `CELLENV_AUDIT_WITNESS`, entries cut
  from the end, or a data folder put back to an earlier copy, are found
  ([docs/safety-envelope.md](docs/safety-envelope.md)).
- `cellenv-server audit verify`: check the lab's log, its signatures and its witness, beside a running server or on a
  copy of the data.
- **A model and two datasets for Hugging Face.** `cellenv/sim-evoked`: 7,680 single-pulse trials on 24 simulated cultures,
  split by culture. `cellenv/sim-evoked-baseline`: a small model of the evoked response trained on it, scored
  against both ignoring the pulse and the simulator's own rates. `cellenv/envelope-conformance`: the conformance
  suite, one row per case. The data and the model are simulated, not from living cells.
- `make hf` checks what it builds (`hf/check.py`): the data agrees with itself, the model loads and gives the numbers in
  its card, and the cards state the real counts. CI runs it on every pull request, and `--live` compares the Hub with the build.
- **The console's ontology page** (`/ontology`): a run drawn as a cell. Each stretch of the membrane is one safety limit,
  coloured as far as the run came towards it, and a denied pulse stops outside at the limit that denied it. A slider plays the
  run back by its own clock. The branches lead to what public vocabularies call the culture. A second view lays the runs of a
  culture down as rings. Select a name for its meaning and relations, or search the list of every term.
- An identifier on that page opens its definition in place, as the ontology words it, so reading it does not depend on
  another site being up. `make terms-check` compares the wording with the releases.
- `GET /api/v1/jobs/{id}/pulses`: every pulse a run asked for, what became of it, and the limits in force. A culture's
  timeline gives the health each run was held to. A number on the share page links to its place there.
- `terms.json` says how its terms relate (`concepts`, `relations`), which cell type is a kind of which, and where each
  identifier can be read about. Eleven more cell types are known by name. `cellenv terms NAME` explains one term,
  `GET /api/v1/terms` serves them, and [docs/terms.md](docs/terms.md) is the page a `cellenv:` identifier leads to.
- The console suggests known species, cell lines and cell types while a culture is described.

### Changed

- **A server whose audit log is signed does not start without a key**, nor does a `cellenv-server` command. Either used
  to add unsigned entries, after which the log no longer verified with its key.
- A device agent that signs with a key the server does not have is refused when it connects. Its results used to be
  turned down after the culture had been stimulated.
- A run's log is also compared with the head the server recorded when it accepted the result, so a log rewritten
  together with its manifest is found, and not exported.
- **A species that disagrees with a known cell line is refused** (human, with the RRID of Neuro-2a). It applies to what is
  typed from now on: a description already on record is kept, and its runs go ahead.
- An exported RO-Crate defines the `cellenv:` terms it uses, so it can be read without looking them up.

### Fixed

- **`stim_response` lists `top_channels` in the same order on every machine.** Channels with equal means came out in an
  order that depended on the processor, so the same seed could give two different summaries. Ties now go to the lower channel.
- The `sim-runs` card said `control` had a row per control window. It has every second one, and its `spikes` are from that
  window, not the one before. The card now also says that runs sharing a seed share part of their noise, and the README
  gives the right number of runs (120).
- `cellenv-server user add`, `device add` and `culture` commands, used while the server was running a job on its built-in
  simulator, marked that job as interrupted.

## [0.2.0] - 2026-12-24

**Upgrade if you run 0.1.0, device agents included.** In 0.1.0 a template could reach the device without the guard,
and several checks could be passed by a value they did not expect. The safety section below lists them.

### Upgrading from 0.1.0

- **Upgrade the device agents too.** A 0.1.0 agent keeps working with a 0.2.0 server, but the last safety check is the
  agent's own, so the fixes below hold on a device only once its agent runs 0.2.0.
- **Back up the server's data folder first.** The database moves to schema 3 when the server starts, and 0.1.0 refuses
  to open it afterwards. Results, cultures, devices and tokens carry over; runs made by 0.1.0 can be shown and exported.
- **A template or backend package made with `cellenv init` pins `cellenv>=0.1,<0.2`**, so it has to be released again
  with `>=0.2,<0.3` before it installs beside this version.
- **On a device agent a template sees only what `ctx` offers.** One that needs more fails there; `--no-isolate`
  restores the old way of running it.
- **A health score is a number from 0 to 1.** A script that passed a percentage is now refused.

### Safety: stimulations that used to go through and are now denied

- **`ctx.device.stim` goes through the guard.** A template that called it instead of `ctx.stim` reached the
  device with no policy check, no charge counted and nothing in the audit log. `ctx.device` is now a guarded
  view with the `Device` interface; a backend's extra attributes are no longer reachable from a template, and
  `ctx.device.close()` raises. It prevents a mistake and is not a sandbox
  ([docs/safety-envelope.md](docs/safety-envelope.md)).
- **The daily culture budget holds when several processes share a ledger file.** Each used to count only what
  it had read at start, so two could each spend the whole budget. `CultureStore.spend` checks and records under
  a file lock (a `.lock` file beside the ledger).
- **A device clock that reads NaN or infinity is denied with `RATE`.** Every comparison with NaN is false, so it
  switched the rate limit off, for that pulse and for the next one on the channel.
- **A channel listed twice in one pulse is denied with `RATE`, and one that is not a whole number with
  `CHANNELS`.** Channel 5.5 was in range and was not caught by a block on channel 5.
- **A channel the open device does not have is denied.** The runner used only the policy's `channel_count`, so a
  32-channel device under the default policy was sent channel 60. The device's own count is now one more layer,
  and the policy recorded with the run names it.
- **A health score outside 0 to 1 is refused.** `--health 50`, meant as a percentage, counted as perfect health.
- **`cellenv run --culture NAME` keeps the culture's daily charge across runs**, in `culture-charge.jsonl` in the
  runs folder. Each run used to start from zero, so `max_charge_per_culture_day_nc` never held from one command
  to the next. Without `--culture` there is no culture to keep a total for, and a policy with a daily cap says so.
- **A pulse the device reports delivering late moves the rate limit's clock** to the delivery.

### Added

- **The console's workbench, in place of the old "New experiment" page.** It opens on the culture: a column for each
  of the last 14 days, as tall as that day's charge limit, with the runs in it, what low health took off the limit
  and the experiment being written on top of today. Below it, pulse width against amplitude with the area every
  limit leaves open; drag the point, or let it move to the nearest allowed one. Pointing at an earlier run shows
  where it was. The server's check still decides and is shown beside it. Links to `/compose` work as before.
- **Share or export a run from the console** (from a run's results). The run is told in sentences; select a number to
  see where it is stated, the value counted again from the audit log, and the entries behind it. Below it, what to
  settle before it leaves the lab: files, chain, numbers, and what nobody has stated yet (culture, licence, authors).
  It downloads the RO-Crate that `cellenv export` writes; nothing is uploaded.
- `GET /api/v1/jobs/{id}/share` and `GET /api/v1/jobs/{id}/crate`. A run whose files, audit chain or stated numbers do
  not match its own records is not exported (409), whoever asks.
- `GET /api/v1/cultures/{id}/timeline`: a culture day by day in UTC, which is how the daily budget counts, with the
  charge, the limit that was in force, health and the runs. A past day without a run has no limit on record.
- **A result can say what was in the dish**: species, cell line and cell type, each a name and an identifier
  (NCBITaxon, Cellosaurus RRID, Cell Ontology). `cellenv run --species --cell-line --cell-type`,
  `cellenv-server culture add` and `culture describe`, `PUT /api/v1/cultures/{id}/description`, and the console's
  culture page. Optional, recorded under `culture` in the manifest, and never read by the guard.
- `cellenv export RUN`: a finished run as an RO-Crate (1.3, Process Run Crate 0.6), so a data repository or another
  tool can read what ran, how it ended and what was in the dish. The package is checked against its manifest first,
  and one that does not match is not exported.
- `cellenv terms`: what the measured fields of a result mean, their units, and definitions of the ideas no
  ontology we use has a term for. `make terms-check` compares the identifiers with the releases they come from.
- **A template can run in a process of its own**, which holds no device, guard, budget or audit log: `cellenv run
  --isolate`, `LocalRunner(isolate=True)`. Code that got around the guard from inside the same process finds
  nothing to get around, a hung template ends on a cancel or an expired lease, and a crash is recorded as
  `TEMPLATE_CRASHED`. With `--isolate`, a `-t` file is not imported by the runner. It is not an operating-system
  sandbox ([docs/safety-envelope.md](docs/safety-envelope.md)). The manifest says `safety.isolated`.
- **A run leaves a record however it ends.** The audit log and events are written as they happen, each audit entry
  before the pulse it admits. A device that fails to open, close or stop recording, a summary that is not JSON,
  and Ctrl-C now end in a result package instead of an exception and an unexplained folder.
- `cellenv recover`, `recover_run` and `unfinished_runs`: close a run whose process died, as FAILED with
  `INTERRUPTED`, from what it had written. A device agent does this when it starts and sends the result; the lab
  server does it for its in-process runs.
- A `stim_delivered` audit entry with the device's delivery time, and `safety.delivered_charge_nc` and
  `safety.unconfirmed` in the manifest. `total_charge_nc` is still what was admitted, which is what budgets count.
- A `stim_failed` audit entry, and `safety.failed` in the manifest, when the device raises on an admitted
  pulse. The charge stays counted.
- `verify_chain(..., head=)`, `chain_is_intact(..., head=)` and `cellenv-envelope verify --head`: catch entries
  cut from the end of a log. `cellenv show` and the lab server now compare with the manifest's `audit_head`.
- `Policy.warnings()`, shown when a policy file is loaded and recorded when one is proposed on a server: health
  tiers whose scale falls as health rises. They stay valid, as the specification says.
- Tests for the device agent's runtime, the part that stands next to a culture and holds the only copy of a
  result until the gateway has it. They check the three promises its module docstring makes: its own safety
  check is final however permissive the policy the gateway sent, a finished run survives the connection
  going away and is offered again after reconnecting, and the lease ends a run without the gateway saying so
  ([packages/cellenv-protocol/tests/test_agent_runtime.py](packages/cellenv-protocol/tests/test_agent_runtime.py)).

### Fixed

- The safety panel said "limits unchanged" for a culture whose low health had halved them, and offered fewer trials
  as "set to 333 nC".
- A device agent assigned the same `run_id` again (its answer was lost on the way) offers the result it has, or
  repeats its `ack`, instead of stimulating the culture a second time. Two assignments arriving together can no
  longer both start.
- A template file edited within a second of its last import could run as it was before the edit.

### Changed

- **A device agent runs templates in a process of their own.** `--no-isolate` or `CELLENV_AGENT_ISOLATE=0` turns
  it off. A template that used more than `ctx` offers fails there.
- A run whose device cannot be closed, or whose recording cannot be stopped, is FAILED and not COMPLETED, because
  nobody has confirmed the state the device was left in. Its summary is kept.
- `LocalRunner.run_one` refuses a job whose folder already holds a run, instead of writing over it.
- The `image` job asks the GitHub API about the package before it pushes, and pushes one tag per step. GHCR
  answers "denied" to a push for several unrelated reasons and the push itself does not say which, so the log
  now names the state: whether the package exists at all, and whether it is linked to a repository -- the
  thing that decides whether any repository's Actions token may write to it.
- [docs/release/publishing.md](docs/release/publishing.md) says how to create more than one new PyPI name
  from one repository: one at a time. Four pending publishers registered with the same owner, repository,
  workflow and environment cannot be told apart, and PyPI refuses the uploads it cannot match. That is how
  `v0.1.0` published `cellenv-envelope` and `cellenv-protocol` and refused the other two.
- [DISCLAIMER.md](DISCLAIMER.md) and [DISCLAIMER.ko.md](DISCLAIMER.ko.md) state in one place what has been
  established and what has not: this is an independent research and software project, validated on the
  simulator only, not for clinical use, with example policy values that are not validated biological safety
  limits, and no affiliation with any hardware vendor. The READMEs, the documentation home and the Hugging
  Face cards say it in a line and link there, in place of asserting a regulatory classification.
- The architecture and release documents described an `agents-ci` workflow and a vendor example app that
  were removed with the adapter. A description of this repository that does not match it is the kind of
  claim the disclaimer above exists to avoid, so both were corrected.

## [0.1.0] - 2026-12-20

First release. On PyPI: **cellenv-envelope**, **cellenv**, **cellenv-protocol** and **cellenv-server**.
Hardware adapters are released from their own repositories, not from here.

### Added

- **Which software a run was carried out under, as one identity asked in four places.** A result package
  already recorded which policy was in force, down to a digest, because "what limited this stimulation?"
  has to be answerable months later. "What enforced it?" had no answer beyond the version of one package.
  `cellenv.provenance` gives the environment the same treatment: a SHA-256 over the installed packages and
  the Python version, and over nothing else, so two machines running the same software agree on it.
  The same digest now appears in a run's `manifest.json` (with the full component list in
  `environment.json` beside it), in what a device agent reports at handshake, in `GET /api/v1/environment`
  for the gateway and every device attached to it, and as a property on the CycloneDX SBOM published with
  a release.
- `cellenv env` for the operations side of that: what is installed here, and `--against <run>` for what has
  moved since a run was carried out -- the package and the versions it moved between, not only a different
  hash, because a hash is not what you need when a result will not reproduce. `--save` records a baseline,
  and `cellenv doctor` now prints the digest so the first command an operator runs already names it.
- `policy.json` in every result package: the policy that actually applied. The policy in force on a device
  is the stack of lab, device and template limits, which exists nowhere else as a file, so a package that
  recorded only its digest could not be re-examined without hunting for the inputs. The digest in the
  manifest is now checkable from the package alone.
- **A whole lab on one machine**, in `deploy/compose/compose.lab.yaml`: a gateway, a device agent against
  the simulator, the registration a device needs before it can be sent work, and optionally JupyterLab
  against the running gateway. `make lab-up`, `make lab-notebook`, `make lab-logs`, `make lab-down`.
  `deploy/compose/compose.yaml` still runs the gateway the way a lab deploys it; this is the one that makes
  the whole path real for research and development. [docs/lab-stack.md](docs/lab-stack.md).
- **`make lab-check`**, which proves the running stack works and that what it produced holds together:
  the gateway is ready, an agent is online and reports its software, a real `stim_response` job goes to the
  device it asked for and completes, the manifest validates against `proto/v1/result.schema.json`, every
  file is present at the size and digest it claims, the audit chain verifies and its head is the recorded
  one, the recorded policy is the one its digest names, what applied is no more permissive than the lab
  policy, the run actually stimulated, and the environment it ran under is the one the agent reports.
  Sixteen checks, each against something the stack itself says. Confirmed to bite by breaking two of them.
- `cellenv-server culture add LABEL --device ID`. Registering a device was not enough to run anything -- a
  job needs an active culture on it -- and the error when there is none is a long way from the command that
  fixes it. Found by bringing the stack up for the first time.

- **Property-based tests over generated policies**, in
  `packages/cellenv-envelope/tests/test_properties.py`: twenty invariants taken from the specification --
  stacking is never more permissive and does not depend on the order or grouping of the layers, health
  scaling never raises a ceiling, a digest survives a round trip, the guard never admits what the policy
  forbids, a channel is never stimulated faster than its rate limit, `check` spends nothing, preflight
  agrees with the run it predicts, and an edit to any recorded stimulation breaks the audit chain.
  `make properties` runs them at four thousand examples each; the default pass runs two hundred.
- **Signed releases and an SBOM.** Each release now publishes a CycloneDX SBOM of the installed runtime
  (`make sbom`, generated from an environment synced without the dev and docs groups, so it describes what
  an install actually pulls in) and signs the wheels, sdists and SBOM with keyless Sigstore signatures.
  No key is stored: the bundle records which repository, workflow and tag built the file.
  [docs/release/verifying.md](docs/release/verifying.md) is the page for whoever has to check that before
  installing on a machine that can stimulate a culture.
- `chain_is_intact(entries, key=None)`, a plain yes or no about an audit log. `verify_chain` returns `None`
  when the log is good, so `if verify_chain(entries):` reads as "if verified" and means the opposite; this
  is the reading that cannot be got backwards. `verify_chain` stays, and is still the one to call when you
  need to know *where* a log broke. Found by getting it backwards while writing the properties above.
- Six conformance cases for the policies that must now be refused, so another implementation is held to the
  same rules. 54 cases in total.

- **The contracts are frozen, and the freeze is checked.** `docs/compatibility.md` states what this project
  promises not to break inside a major version -- the `proto/v1` schemas, the policy format, the eight
  reason codes, the public Python API and `/api/v1` -- what counts as breaking, and the notice period a
  breaking change has to serve (announce with a warning, wait at least two minor releases and 90 days,
  remove only in a major release). `contracts/v1.json` records that surface down to each method's parameter
  list, and `make contracts` fails the build on a change that would break a caller. Additions pass;
  `--update` is the reviewed step that records them, and the diff of that file is what a reviewer reads.
  Checked by breaking each kind of contract in turn: a removed reason code, a renamed parameter, a removed
  export and a newly required schema field are all caught, while a new optional field passes.
- A note in `docs/compatibility.md` about the case that looks additive and is not: adding a safety check can
  turn a stimulation that used to be admitted into one that is denied. That ships in a minor release,
  because a missing check is a bug, but it goes in the changelog with its reason rather than silently.
- **`cellenv-envelope/1` is a specification with a conformance suite**, not only a package
  ([spec/cellenv-envelope-1/SPEC.md](spec/cellenv-envelope-1/SPEC.md)). It defines the policy format and its
  digest, intersection, health tiers, the eight reason codes and the order they are reported in, what a
  guard must refuse, and the audit chain. 54 JSON cases in
  [`packages/cellenv-envelope/src/cellenv_envelope/conformance`](packages/cellenv-envelope/src/cellenv_envelope/conformance) decide whether an
  implementation conforms; `cellenv-envelope conformance` runs them, `--list` says what each covers, and the
  suite ships inside the wheel so it runs from an install. The reference implementation is checked against
  it in its own test run, so the document and the code cannot drift apart silently.
- The envelope can now be implemented a second time, on a device, in the language its SDK speaks, and
  checked rather than trusted. A run's audit log can be verified from the document alone, with none of this
  project's code.

- Documentation site (MkDocs Material) with an API reference generated from the code. `make docs` builds it,
  `make docs-serve` previews it, and CI builds it in strict mode, so a broken link or a renamed symbol fails
  the build. It is published to GitHub Pages only when the repository variable `PUBLISH_DOCS` is `true`: on a
  free plan a Pages site is public even for a private repository.
- Example notebooks (`examples/notebooks/`): reading and plotting a result package, and a closed loop with the
  limits around it. `make notebooks` runs them in CI.
- `cellenv init template|backend NAME`: writes a package that installs, imports and passes its own tests
  before a line is changed, with the entry point, safety-aware defaults and `TODO`s where your code goes.
- `activity_clamp`, the first closed-loop template: stimulates whenever spikes on the sense channels fall
  below a target. Its `plan()` is the worst case, so preflight checks every pulse it could deliver.
- Console: list parameters (such as `sense_channels`) are edited as comma-separated numbers.
- Console in English and Korean. The language follows the browser, `?lang=en|ko`, or the switch in the sidebar.
  `make ui-smoke` with `CELLENV_UI_LANG=en` fails on any Korean text left on a screen.

- CLI: `cellenv --version`, `-P key=value` (JSON values), `cellenv runs`, `cellenv show`, `cellenv doctor`, `cellenv run --policy/--health/--culture/--json`, readable errors with exit code 2 instead of tracebacks.
- User templates without forking: `cellenv run -t my_template.py` and the `cellenv.templates` entry point (`cellenv.templates.register/get/load_template_file`).
- Examples 01-04 (simulator quickstart, custom template, safety envelope, server client), run in CI.
- English README and guides in `docs/` (getting started, concepts, CLI, safety envelope, writing templates, writing backends), `ROADMAP.md`. The Korean README is `README.ko.md`.
- `make dist-smoke`: builds the wheels, installs them in a fresh venv and runs the quickstart, examples and a server. CI runs it on Python 3.11 and 3.14 (Linux) and 3.12 (macOS); the release workflow runs it on the files it publishes.
- Issue templates (bug, feature, new device adapter) and a pull request checklist.
- `make lint` (ruff, configured in `pyproject.toml`) in `make verify` and CI.
- Release pipeline: tag `vX.Y.Z` → version check → verify → build → smoke test of the exact files → PyPI (Trusted Publishing) → GitHub Release with CHANGELOG notes → `ghcr.io/cellenv/cellenv-server` image → Hugging Face. A manual run publishes to TestPyPI only.
- CI: CodeQL, DCO sign-off check, dependabot, weekly license re-check, Windows in the install smoke test, container readiness check.
- Hugging Face (`hf/`): organization card, envelope playground Space (the real `cellenv-envelope` in the browser via Pyodide), `sim-runs` dataset (104 simulator runs, CC-BY-4.0, deterministic).
- `scripts/check_versions.py` (`make versions`), `docs/release/publishing.md`.
- `cellenv-server` 0.1.0: 설치형 로컬 서버 (FastAPI). 작업 제출·조회, 결과 manifest, 감사 체인 검증, 정책, 장비 API (`/api/v1`).
- 작업 기록 SQLite 저장과 재시작 복구, 배양체 일일 예산 파일 저장.
- JSON 로그와 요청 ID, `/health`·`/ready`, API 토큰 인증, 감사 기록 HMAC 서명 설정.
- 콘솔 (Vite + React + TS): 대시보드, 실험 작성, 작업, 작업 상세, 안전 정책, 감사 로그.
- 배포 묶음: 콘솔을 포함한 `cellenv-server` wheel, Dockerfile, compose.yaml.
- `cellenv`: `LocalRunner.run_one(job)` 공개 API.

- 공개 준비: LICENSE·NOTICE·제3자 고지, SECURITY·CONTRIBUTING·CODE_OF_CONDUCT·TRADEMARKS·CITATION, PyPI 메타데이터, 릴리스 워크플로, `make license-report`.

### Changed

- **A device agent now refuses a gateway address it cannot finish a job with.** The address is used twice:
  converted to `ws://` for the control socket, and as given to upload the result package over HTTP. A
  `ws://` address passed the first use and failed the second, so the agent connected, accepted a job,
  stimulated a culture, and only then found it could not deliver what it had recorded. That is the wrong
  order in which to discover a typo, so the address is checked at startup. Found while bringing up the
  local stack, where it did exactly that.
- `GET /api/v1/devices` and the device list served by the inventory report `status`, which is what they
  always meant; an `online` key was never populated. Anything reading `online` was reading `null`.

- **A malformed policy is now refused when it is constructed, not when it reaches a pulse.** Writing the
  properties above turned up three defects, all in policies a format check would have let through:
  - A health tier scale above 1 multiplied `max_amplitude_ua` **upward**. A policy stating a 3 µA ceiling
    admitted 25 µA, while the file an operator reviews still read 3. Scaling may now only tighten, and the
    specification says so.
  - `width_step_us: 0` and `max_pulses_per_channel_per_s: 0` reached the guard as a `ZeroDivisionError`
    rather than a denial. An exception out of the guard is worse than a denial, because whether the device
    then fails closed is up to whoever happens to catch it.
  `Policy` now validates its whole field set and raises `ValueError` naming the field. Policies that used to
  load and misbehave now fail at load. This is a behaviour change, and by the rule in
  [docs/compatibility.md](docs/compatibility.md) a missing safety check is a bug worth fixing in a minor
  release, with its reason in the changelog rather than silently.
- Stacking two policies no longer produces one that the format would refuse: the union of blocked channels
  is clipped to the channels the stacked policy still has. A channel at or above the new `channel_count` is
  already denied by the range check, so nothing becomes available.

- **Vendor-neutral by design.** The Cortical Labs adapter and the `agents/` tree are no longer in this
  repository. A vendor adapter here pulls that vendor's SDK terms onto a tree that is otherwise Apache-2.0
  and readable by anyone, and no amount of gating in the release workflow answers that. The backend
  interface and `cellenv init backend` are public, so an adapter is a few dozen lines in its own package,
  discovered through the `cellenv.backends` entry point. Nothing a user does changes: `cellenv run
  --backend NAME` still finds any adapter they install.
- `make license` now fails if **any** file in this repository imports a vendor SDK, rather than allowing
  one directory to. `make e2e-cl`, the `agents-ci` workflow, the `PUBLISH_CL` variable and the image's
  `WITH_CL` build argument are gone with the adapter.
- `cellenv_protocol.limits` no longer ships a vendor's published figures as a device's limits. A device
  kind with no declared limits gets one plain placeholder profile, and a lab declares the real limits on
  the device record or in a policy file. A number copied from a datasheet goes stale, and a stale number
  in that position reads as a safety claim.

- Built-in template titles are English; the console keeps Korean names through its i18n table.
- `cellenv run` prints a readable summary; `--json` keeps the one-line JSON output.
- 저장소를 `packages/` (라이브러리) + `services/server`, `web/console` (애플리케이션) 구조로 정리.
- 연구실 정책 예시를 `examples/policies/lab-policy.example.json`으로 이동.

### Fixed

- The release job uploaded both projects in one go. A trusted-publishing token is scoped to the project its
  publisher is registered for, so an upload carrying two projects' files is checked against one token and the
  other project's files come back as `OIDC scoped token is not valid for project 'cellenv'`, a 403 that fails
  the whole upload. The second `v0.1.0` attempt failed there, again with nothing uploaded. PyPI is now one
  job per project name, so each upload carries one project and each refusal names the project whose publisher
  does not match, instead of taking the other one down with it.
- The release job staged the SBOM for PyPI. `dist/` holds the SBOM as well as the distributions, and its
  name begins with a project name (`cellenv-0.1.0-sbom.cdx.json`), so the filter that picks "files for this
  project" picked it up too; PyPI accepts only wheels and sdists, and the publish action refused the whole
  upload. The first `v0.1.0` attempt failed there, with nothing uploaded. The step now takes `.whl` and
  `.tar.gz` only, and runs `twine check --strict` over what it staged, so a file PyPI would refuse fails the
  job where the message names it rather than inside the publish action. The build job's own check stopped
  globbing `dist/*` for the same reason.


- Two server tests asserted a job's state in the response to its own submission. Submitting wakes the
  scheduler before the handler reads the row back, so with an agent online the job can be assigned, run and
  finished before the caller sees the response: on a loaded CI runner a submit came back `COMPLETED`. They
  now assert that the submission was accepted and check the end state, which is what proves preflight
  passed. Confirmed by making the scheduler win the race on purpose: the old assertions failed three tests,
  the new ones pass.
- CI could not start: every workflow used `astral-sh/setup-uv@v10`, and that action publishes no moving
  `v10` tag, so each job failed at "Set up job" before running a step. Pinned to `v10.4.2`.
- `scripts/check_actions.py` checks that every `uses:` in `.github/workflows` names a tag or branch that
  exists, and runs in CI, so a version that nobody published cannot reach `main` again.
- CodeQL failed on every run with "Resource not accessible by integration": the workflow lacked the
  `actions: read` permission the action needs to look up its own run. It now also waits until the
  repository is public, because uploading results from a private repository needs GitHub Advanced
  Security.

## 프로토타입 v3 (2026-12-17)
- `cellenv-envelope`, `cellenv`, `cellenv-cl` 첫 프로토타입.
