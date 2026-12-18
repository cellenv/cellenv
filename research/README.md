# research/ (Part B, 연구 트랙)

Research code lives here and nowhere else. Code in `packages/`, `agents/` and `services/` never imports
from `research/`. A result moves into a package only after it meets the graduation criteria in the
design doc (Part B, 졸업 기준), with its tests.

One folder per research question, named `rqN-<slug>/`, each with:

* `README.md` – question, hypothesis, protocol (template id@version, parameters, policy digest), status
* `notebooks/` or scripts – analyses read `cellenv-result/1` folders, never device APIs directly
* `results/` is git-ignored; record run ids and manifests' sha256 instead of committing data

`shared/` holds helpers used by more than one question (loading result folders, plotting).

Planned questions (design doc Part B): culture drift and health scoring, ensembles of cultures,
multi-vendor equivalence, value over silicon baselines, closed loop, edge sites.
