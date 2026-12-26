"""Check what is about to go to Hugging Face, or what is already there.

    uv run --with safetensors --with huggingface_hub python hf/check.py          # hf/out: data, model and cards
    uv run --with safetensors --with huggingface_hub python hf/check.py --live   # and that the Hub serves the same files

Offline by default. `--live` only reads.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from cellenv_envelope.conformance import load as load_cases
from cellenv_envelope.conformance import run as run_cases
from cellenv_protocol.conformance import load as load_signing
from cellenv_protocol.conformance import run as run_signing

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "hf" / "out"
sys.path.insert(0, str(ROOT / "hf" / "model"))
FOLDERS = {"space": ("space", "envelope-playground", OUT / "space"), "dataset": ("dataset", "sim-runs", OUT / "dataset"),
           "conformance": ("dataset", "envelope-conformance", OUT / "conformance"),
           "signing": ("dataset", "gateway-signing-conformance", OUT / "signing"),
           "evoked": ("dataset", "sim-evoked", OUT / "evoked"), "model": ("model", "sim-evoked-baseline", OUT / "model"),
           "card": ("space", "README", ROOT / "hf" / "org-card")}


def need(ok, what: str) -> None:
    if not ok:
        raise AssertionError(what)


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def says(path: Path, *phrases: str) -> None:
    text = " ".join(path.read_text().split())
    for p in phrases:
        need(p in text, f"{path.relative_to(ROOT)} does not say {p!r}")


def hashes(folder: Path) -> None:
    for name, digest in json.loads((folder / "stats.json").read_text())["files"].items():
        need(hashlib.sha256((folder / "data" / name).read_bytes()).hexdigest() == digest, f"{name} is not the file in stats.json")


def cards() -> str:
    """Front matter parses, the files it names exist, and every cellenv repository a card links to is one we publish."""
    from huggingface_hub import RepoCard
    known = {name for _, name, _ in FOLDERS.values()}
    for kind, name, folder in FOLDERS.values():
        text = (folder / "README.md").read_text()
        meta = RepoCard(text, ignore_metadata_errors=False).data.to_dict()
        need("{{" not in text, f"{name}: a placeholder was left in the card")
        need(name == "README" or meta.get("license"), f"{name}: no licence in the card")
        for cfg in meta.get("configs", []):
            files = cfg["data_files"]
            for path in [files] if isinstance(files, str) else [f["path"] for f in files]:
                need((folder / path).is_file(), f"{name}: the card names {path}, which is not there")
        links = set(re.findall(r"huggingface\.co/(?:datasets/|spaces/)?cellenv/([\w.-]+)", text))
        links |= {d.split("/")[1] for d in meta.get("datasets", []) if d.startswith("cellenv/")}
        need(links <= known, f"{name}: links to {links - known}, which nothing here publishes")
        if kind == "space":
            need(meta.get("sdk") == "static", f"{name}: not a static Space")
    return f"{len(FOLDERS)} cards"


def space() -> str:
    html = (OUT / "space" / "index.html").read_text()
    wheel = re.search(r'const WHEEL = "([^"]+)"', html).group(1)
    need((OUT / "space" / wheel).is_file(), f"the page loads {wheel}, which is not there")
    says(ROOT / "hf/space/README.md", f"conformance suite of {len(list(load_cases()))} cases")
    return wheel


def dataset() -> str:
    d = OUT / "dataset"
    hashes(d)
    runs, trials, control = (rows(d / "data" / f"{n}.jsonl") for n in ("runs", "trials", "control"))
    by_id = {r["run_id"]: r for r in runs}
    need(len(by_id) == len(runs), "run_id is not unique")
    need(all(r["state"] == "COMPLETED" and r["simulated"] for r in runs), "a run did not complete")
    counts, pulses = defaultdict(list), defaultdict(list)
    for t in trials:
        c = json.loads(t["counts"])
        need(len(c) == 64 and sum(c) == t["spikes"], f"{t['run_id']} trial {t['i']}: counts and spikes disagree")
        counts[t["run_id"]].append(c)
    for t in control:
        pulses[t["run_id"]].append(t["pulses"])
    for run_id, r in by_id.items():
        s = json.loads(r["summary"])
        if r["template"] == "stim_response":
            need(np.allclose(np.mean(counts.pop(run_id), axis=0), s["mean_per_channel"], atol=6e-4), f"{run_id}: trials and summary disagree")
        if r["template"] == "activity_clamp":
            p = pulses.pop(run_id)
            need(p == sorted(p) and p[-1] == s["pulses"], f"{run_id}: control rows and summary disagree")
            need(len(p) == 100 and s["windows"] == 200, f"{run_id}: not the 100 of 200 windows the card states")
    need(not counts and not pulses, "rows that belong to no run")
    n = f"{len(runs)} runs"
    says(d / "README.md", n, f"{len(trials):,} stimulus trials", f"{len(control):,} rows sampled")
    says(ROOT / "README.md", f"{len(runs)} simulator runs and {len(trials):,} trials")
    says(ROOT / "README.ko.md", f"실행 {len(runs)}개, 시행 {len(trials):,}개")
    return f"{n}, {len(trials)} trials, {len(control)} control rows"


def conformance() -> str:
    """The rows alone rebuild the suite in the package, and the rebuilt suite passes."""
    d = OUT / "conformance"
    got = rows(d / "data" / "cases.jsonl")
    want = [{k: v for k, v in c.items() if k != "file"} for c in load_cases()]
    need([json.dumps(json.loads(r["case"]), sort_keys=True) for r in got]
         == [json.dumps({k: v for k, v in c.items() if k in json.loads(r["case"])}, sort_keys=True)
             for r, c in zip(got, want, strict=True)], "the rows are not the package's cases")
    with tempfile.TemporaryDirectory() as tmp:
        for name in {r["file"] for r in got}:
            cases = [json.loads(r["case"]) for r in got if r["file"] == name]
            (Path(tmp) / name).write_text(json.dumps({"cases": cases}))
        failed = [r.name for r in run_cases(Path(tmp)) if not r.ok]
    need(not failed, f"cases fail: {failed}")
    kinds = json.loads((d / "stats.json").read_text())["kinds"]
    says(d / "README.md", f"{len(got)} cases", *(f"| `{k}` | {n} |" for k, n in kinds.items()))
    return f"{len(got)} cases pass"


def signing() -> str:
    """The rows are the package's cases, and the Python and JavaScript implementations both pass them."""
    d = OUT / "signing"
    got = rows(d / "data" / "cases.jsonl")
    need([json.loads(r["case"]) for r in got] == list(load_signing()), "the rows are not the package's cases")
    failed = [r.name for r in run_signing(d / "suite") if not r.ok]
    need(not failed, f"cases fail: {failed}")
    kinds = json.loads((d / "stats.json").read_text())["kinds"]
    says(d / "README.md", f"{len(got)} cases", *(f"| `{k}` | {n} |" for k, n in kinds.items()))
    if not (node := shutil.which("node")):
        return f"{len(got)} cases pass in Python (no node here: JavaScript not checked)"
    js = subprocess.run([node, d / "verify.mjs"], capture_output=True, text=True)
    need(js.returncode == 0, f"verify.mjs: {js.stdout}{js.stderr}")
    return f"{len(got)} cases pass in Python and JavaScript"


def evoked() -> str:
    d = OUT / "evoked"
    hashes(d)
    cultures = {c["culture"]: c for c in rows(d / "data" / "cultures.jsonl")}
    seen, total = {}, 0
    for split in ("train", "validation", "test"):
        data = rows(d / "data" / f"{split}.jsonl")
        total += len(data)
        seen[split] = {r["culture"] for r in data}
        need(seen[split] == {k for k, c in cultures.items() if c["split"] == split}, f"{split}: cultures do not match")
        for r in data:
            need(len(r["counts"]) == 64 and min(r["counts"]) >= 0 and r["simulated"], f"{split}: bad counts")
            need(1 <= len(set(r["channels"])) == len(r["channels"]) <= 4 and all(0 <= c < 64 for c in r["channels"]), f"{split}: bad channels")
            need(0.5 <= r["amplitude_ua"] <= 3 and 100 <= r["width_us"] <= 400, f"{split}: stimulus outside the stated range")
        need(len({(r["culture"], r["condition"], r["trial"]) for r in data}) == len(data), f"{split}: repeated trials")
    need(sum(map(len, seen.values())) == len(cultures), "a culture is in two splits")
    says(d / "README.md", f"{total:,} stimulation trials on {len(cultures)} simulated cultures",
         "({} train, {} validation, {} test)".format(*(len(s) for s in seen.values())))
    return f"{total} trials, no culture in two splits"


def model() -> str:
    """The files as published load, and give the numbers in the card on the dataset that is published with them."""
    from modeling import EvokedModel
    from train import evaluate, load
    d = OUT / "model"
    need((d / "modeling.py").read_text() == (ROOT / "hf/model/modeling.py").read_text(), "modeling.py is not the one checked here")
    metrics = json.loads((d / "metrics.json").read_text())
    need(metrics["dataset_files"] == json.loads((OUT / "evoked" / "stats.json").read_text())["files"], "trained on another build of sim-evoked")
    m = EvokedModel.from_pretrained(d)
    need(np.isfinite(m.kernel).all() and (m.kernel >= 0).all(), "weights are not finite and non-negative")
    got = evaluate(m, load("test", OUT / "evoked"))
    need(got == metrics["test"], f"test metrics are {got}, metrics.json says {metrics['test']}")
    for name, g in got.items():
        need(0.9 < g["share_of_ceiling"] < 1 and g["rmse"] < g["rmse_no_pulse"] / 2, f"{name}: the model is not a useful baseline: {g}")
    says(d / "README.md", *(f"| {g['trials']:,} | {g['share_of_ceiling']:.3f} | {g['rmse']:.3f} | {g['rmse_no_pulse']:.3f} |" for g in got.values()))
    low, high = (m.predict([2.0] * 64, [27], a, 200) for a in (1.0, 2.0))
    need((high >= low).all() and high[27] > low[27] > 0.2, "more charge does not give more spikes")
    return f"share of ceiling {got['all']['share_of_ceiling']}"


def live(org: str) -> str:
    """Every file on the Hub is byte for byte the one built here."""
    from huggingface_hub import HfApi, hf_hub_download
    api, wrong = HfApi(), []
    for kind, name, folder in FOLDERS.values():
        repo = f"{org}/{name}"
        try:
            there = set(api.list_repo_files(repo, repo_type=kind)) - {".gitattributes"}
        except Exception as exc:
            wrong.append(f"{kind} {repo}: {type(exc).__name__}")
            continue
        here = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
        wrong += [f"{kind} {repo}: {f} is only {'here' if f in here else 'on the Hub'}" for f in sorted(here ^ there)]
        wrong += [f"{kind} {repo}: {f} differs" for f in sorted(here & there)
                  if Path(hf_hub_download(repo, f, repo_type=kind)).read_bytes() != (folder / f).read_bytes()]
    need(not wrong, "\n    ".join(["the Hub and this build differ", *wrong]))
    return f"{len(FOLDERS)} repositories match"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="also compare the Hub with hf/out")
    ap.add_argument("--org", default="cellenv")
    a = ap.parse_args()
    checks = {f.__name__: f for f in (cards, space, dataset, conformance, signing, evoked, model)}
    if a.live:
        checks["live"] = lambda: live(a.org)
    bad = 0
    for name, check in checks.items():
        try:
            print(f"ok    {name}: {check()}")
        except Exception as exc:
            bad += 1
            print(f"FAIL  {name}: {exc if isinstance(exc, AssertionError) else repr(exc)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
