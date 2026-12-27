"""What `cellenv export` writes is a valid RO-Crate by the community's own validator. `make crate-check` runs it.

It fetches the validator from PyPI and the RO-Crate context from w3id.org, so it is its own target."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cellenv import LocalRunner, Template, TemplateConfig
from cellenv.backends.sim import SimBackend
from cellenv.crate import PROFILE, export_crate
from cellenv.templates import REGISTRY

VALIDATOR = "roc-validator==0.14.0"
TRIES = 3
# The validator fetches the RO-Crate context over the network while it runs, and those servers drop a
# connection often enough that a clean checkout fails its first attempt and passes the second. A dropped
# connection is not a crate that is invalid, so it is tried again; anything the validator actually says
# about the crate is reported the first time.
NETWORK = ("connection", "timed out", "timeout", "temporarily unavailable", "ssl", "reset by peer",
           "remote end closed", "name or service not known", "max retries exceeded", "502", "503", "504")


class Broken(Template):
    id, version = "broken", "1.0.0"

    class Config(TemplateConfig):
        pass

    def run(self, ctx):
        raise RuntimeError("the electrode came loose")


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="cellenv-crate-"))
    described = {"species": "human", "cell_line": "KOLF2.1J (CVCL_B5P3)", "cell_type": "our own neurons"}
    credit = {"license": "https://spdx.org/licenses/CC-BY-4.0", "authors": ["Ada Lovelace (0000-0002-1825-0097)"]}
    bad = 0
    for name, template, params, culture, options in (
            ("described", REGISTRY["stim_response"], {"channels": [27], "trials": 2}, described, credit),
            ("bare", REGISTRY["baseline"], {}, None, {}),
            ("failed", Broken, {}, None, {})):
        runner = LocalRunner(SimBackend(), str(work / "runs"), culture_id="C-07", culture_info=culture)
        runner.submit(template, **params)
        crate = export_crate(runner.run_all()[0].output_dir, work / f"{name}.zip", **options)
        for attempt in range(1, TRIES + 1):
            r = subprocess.run(["uvx", "--from", VALIDATOR, "rocrate-validator", "--disable-color", "validate",
                                "--verbose", "--no-paging",
                                "-p", "process-run-crate-" + PROFILE.rsplit("/", 1)[1], str(crate)],
                               text=True, capture_output=True)
            said = (r.stdout + r.stderr).lower()
            if r.returncode == 0 or attempt == TRIES or not any(w in said for w in NETWORK):
                break
            print(f"{name}: the validator could not reach what it fetches; trying again ({attempt}/{TRIES})")
            time.sleep(3 * attempt)
        print(f"{name}: " + ("valid" if r.returncode == 0 else f"NOT VALID\n{r.stdout}{r.stderr}"))
        bad += r.returncode != 0
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
