# research/ (Part B, 연구 트랙)

Research code lives here and nowhere else. Code in `packages/` and `services/` never imports
from `research/`. A result moves into a package only after it meets the graduation criteria in the
design doc (Part B, 졸업 기준), with its tests.

One folder per research question, named `rqN-<slug>/`, each with:

* `README.md` – question, hypothesis, protocol (template id@version, parameters, policy digest), status
* `notebooks/` or scripts – analyses read `cellenv-result/1` folders, never device APIs directly
* `results/` is git-ignored; record run ids and manifests' sha256 instead of committing data

`shared/` holds helpers used by more than one question (loading result folders, plotting).

`cellenv lake -o lake/` (or `GET /api/v1/studies/{id}/lake` for one study) turns the runs into `runs`,
`trials` and `channels` tables, so an analysis starts from three files instead of dozens of folders. Keep
the tables out of git with the rest of `results/`; record the run ids and the study digest instead.

`cellenv analyze lake/` compares the arms of those tables with the culture as a random effect, so several
runs on one culture are not counted as several cultures, and refuses rather than guesses when an arm has one
run or sits on a culture of its own. The lab server fits the same model for one study at
`GET /api/v1/studies/{id}/analysis`. Use it to see whether a question is worth pursuing; the analysis a paper
needs belongs in that question's own notebook, with the model it argues for.

Register the question with the lab server before running it (`POST /api/v1/studies`, or the console's
**Studies** screen): the protocol, the arms and how many runs each plans for are fixed in a digest before
the first run, the server gives each run its arm, and a run that would depart from the plan is refused.
Three designs are ready to fill in under `examples/studies/`, each with a block for the ethics approval the
work runs under -- the board, the approval number, the dates -- which is fixed in the digest with the rest
and travels with every table exported from the study. Put
that study id in the question's README; every run of it carries the id, the arm and the digest in its
provenance, so an analysis can tell the arms apart without a spreadsheet kept on the side.

Planned questions (design doc Part B): culture drift and health scoring, ensembles of cultures,
multi-vendor equivalence, value over silicon baselines, closed loop, edge sites.
