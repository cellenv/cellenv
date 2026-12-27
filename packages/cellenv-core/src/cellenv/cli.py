"""cellenv: run experiment templates on a simulator or a device, locally or through a Cellenv server.

Local (no server needed):
  cellenv templates                                     list installed templates
  cellenv schema stim_response                          parameters and safety envelope of one template
  cellenv run stim_response -P channels=[27,28] -P trials=20 --seed 1
  cellenv run stim_response -p @params.json --policy lab-policy.json
  cellenv run my_protocol --template-file my_protocol.py
  cellenv init template burst-protocol                  a new template package, ready to run
  cellenv init backend my-device                        a new device backend package
  cellenv runs                                          past local runs
  cellenv show <run>                                    a run's result, files and audit chain
  cellenv export <run>                                  a run as an RO-Crate, to share or deposit
  cellenv lake -o lake/                                 many runs as one table, for analysis across runs
  cellenv analyze lake/                                 arms compared with cultures as a random effect
  cellenv doctor                                        check the installation

Server:
  cellenv login http://127.0.0.1:8700 [--token ...]
  cellenv check stim_response -P amplitude_ua=3        preflight only, with suggested fixes
  cellenv submit stim_response -p @params.json --device MEA-A --wait
  cellenv jobs | cellenv job <id> | cellenv cancel <id> | cellenv download <id>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__

EXIT_OK, EXIT_FAILED, EXIT_REJECTED, EXIT_USAGE = 0, 1, 2, 2
DEFAULT_OUT = os.environ.get("CELLENV_RUNS_DIR", "cellenv-runs")
UNNAMED_CULTURE = "unassigned"


class UsageError(Exception):
    """A mistake in the command line: printed as one line, no traceback."""


# ---------- parameters ----------

def _value(text: str):
    """`-P` values: JSON when it parses (numbers, lists, true/false), else the plain string."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def parse_params(json_or_file: str | None, pairs: list[str] | None) -> dict:
    params: dict = {}
    if json_or_file:
        try:
            if json_or_file.startswith("@"):
                params = json.loads(Path(json_or_file[1:]).read_text())
            else:
                params = json.loads(json_or_file)
        except FileNotFoundError:
            raise UsageError(f"params file not found: {json_or_file[1:]}") from None
        except json.JSONDecodeError as e:
            raise UsageError(f"--params is not valid JSON ({e.msg} at column {e.colno}); "
                             "use -P key=value for single values") from None
        if not isinstance(params, dict):
            raise UsageError("--params must be a JSON object, e.g. '{\"channels\": [27, 28]}'")
    for pair in pairs or []:
        key, sep, raw = pair.partition("=")
        if not sep or not key:
            raise UsageError(f"-P expects key=value, got {pair!r}")
        params[key.strip()] = _value(raw)
    return params


def _kv(pair: str) -> tuple[str, str]:
    key, sep, raw = pair.partition("=")
    if not sep or not key.strip():
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {pair!r}")
    return key.strip(), raw


def _validation_lines(err) -> list[str]:
    """pydantic ValidationError -> 'param: message' lines."""
    out = []
    for e in err.errors():
        loc = ".".join(str(x) for x in e.get("loc", ())) or "params"
        msg = e.get("msg", "invalid")
        if e.get("type") == "extra_forbidden":
            msg = "unknown parameter"
        out.append(f"  {loc}: {msg}")
    return out


# ---------- templates ----------

def _templates(files: list[str] | None):
    from . import templates
    for f in files or []:
        try:
            templates.load_template_file(f)
        except (OSError, ValueError, TypeError, SyntaxError) as e:
            raise UsageError(str(e)) from None
    return templates


def _template(name: str, files: list[str] | None):
    t = _templates(files)
    try:
        return t.get(name)
    except LookupError as e:
        raise UsageError(str(e)) from None


def _isolated_template(name: str, files: list[str] | None):
    """As `_template`, but a file given with -t is never imported in this process."""
    from .isolation import TemplateError, load_isolated_file
    found = {}
    for f in files or []:
        try:
            found.update({t.id: t for t in load_isolated_file(f)})
        except (OSError, ValueError, TemplateError) as e:
            raise UsageError(f"{f}: {e}") from None
    tid, _, version = name.partition("@")
    if tid not in found:
        return _template(name, None)
    if version and version != found[tid].version:
        raise UsageError(f"template {tid!r} is at version {found[tid].version}, not {version}")
    return found[tid]


def cmd_templates(a) -> int:
    reg = _templates(a.template_file).REGISTRY
    infos = [t.info() for t in reg.values()]
    if a.json:
        print(json.dumps(infos, indent=1, ensure_ascii=False))
        return EXIT_OK
    width = max(len(f"{i['id']}@{i['version']}") for i in infos)
    for i in sorted(infos, key=lambda x: x["id"]):
        est = f"~{i['estimated_duration_s']:.0f}s" if i["estimated_duration_s"] is not None else "?"
        kind = "stim" if i["stimulates"] else "record"
        print(f"{i['id'] + '@' + i['version']:<{width}}  {kind:<6} {est:>6}  {i['title']}: {i['description']}")
    return EXIT_OK


def cmd_schema(a) -> int:
    print(json.dumps(_template(a.template, a.template_file).schema(), indent=1, ensure_ascii=False))
    return EXIT_OK


# ---------- scaffolding ----------

def cmd_init(a) -> int:
    from .scaffold import init

    try:
        root, files = init(a.kind, a.name, Path(a.dir), force=a.force)
    except (ValueError, FileExistsError) as e:
        raise UsageError(str(e)) from None
    print(f"{a.kind} package in {root}/")
    for f in files:
        print(f"  {f}")
    print(f"next: cd {root} && pip install -e . && pytest")
    return EXIT_OK


# ---------- local runs ----------

def _load_policy(path: str | None):
    if not path:
        return None
    from .envelope import Envelope
    try:
        return Envelope.load(path)
    except FileNotFoundError:
        raise UsageError(f"policy file not found: {path}") from None
    except (ValueError, KeyError, TypeError) as e:
        raise UsageError(f"invalid policy {path}: {e}") from None


def _summary_lines(summary: dict | None, limit: int = 8) -> list[str]:
    lines = []
    for k, v in (summary or {}).items():
        if isinstance(v, list) and len(v) > 8:
            v = f"[{', '.join(map(str, v[:8]))}, ... ({len(v)} values)]"
        lines.append(f"  {k}: {v}")
        if len(lines) >= limit:
            lines.append("  ...")
            break
    return lines


def cmd_run(a) -> int:
    from pydantic import ValidationError

    from .backends import load_backend
    from .envelope import CultureStore
    from .isolation import TemplateError, TemplateParamsError
    from .runner import LocalRunner

    tpl = (_isolated_template if a.isolate else _template)(a.template, a.template_file)
    params = parse_params(a.params, a.param)
    try:
        tpl.Config(**params)
    except TemplateError as e:
        raise UsageError(str(e)) from None
    except (ValidationError, TemplateParamsError) as e:
        print(f"invalid parameters for {tpl.id}:", *_validation_lines(e), sep="\n", file=sys.stderr)
        print(f"see: cellenv schema {tpl.id}", file=sys.stderr)
        return EXIT_REJECTED
    try:
        backend = load_backend(a.backend)
    except LookupError as e:
        raise UsageError(str(e)) from None
    opts = dict(a.option or [])
    for k, v in list(opts.items()):
        try:
            opts[k] = json.loads(v)
        except ValueError:
            pass
    if a.seed is not None and a.backend == "sim":
        opts["seed"] = a.seed
    policy = _load_policy(a.policy)
    capped = policy is not None and policy.max_charge_per_culture_day_nc is not None
    # A daily cap is about a culture, so it has to outlive this process. Without a name there is no culture
    # to keep a total for.
    named = a.culture != UNNAMED_CULTURE
    if capped and not named:
        print("note: the policy caps a culture's daily charge, but no --culture was named, so only this run counts",
              file=sys.stderr)
    from .terms import describe_culture
    try:
        info = describe_culture(a.species, a.cell_line, a.cell_type)
    except ValueError as e:
        raise UsageError(str(e)) from None
    if info and not named:
        raise UsageError("--species, --cell-line and --cell-type describe a culture; name it with --culture")
    store = None
    if named:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        store = CultureStore(str(Path(a.out) / "culture-charge.jsonl"))
    try:
        runner = LocalRunner(backend, a.out, device_options=opts, policy=policy, health=a.health,
                             culture_id=a.culture, store=store, isolate=a.isolate, culture_info=info)
    except ValueError as e:
        raise UsageError(str(e)) from None
    job = runner.submit(tpl, **params)
    if job.state.value == "REJECTED":
        if a.json:
            print(json.dumps({"job": job.id, "state": job.state.value, "error": job.error}))
        print(f"rejected before running: {job.error}", file=sys.stderr)
        return EXIT_REJECTED
    if not a.json:
        sim = " (simulated)" if a.backend == "sim" else ""
        print(f"running {tpl.id}@{tpl.version} on {a.backend}{sim}...", file=sys.stderr)
    job = runner.run_all()[0]
    if a.json:
        print(json.dumps({"job": job.id, "state": job.state.value, "error": job.error, "output": job.output_dir}))
    else:
        print(f"{job.state.value}  {job.id}  {job.output_dir}")
        if job.error:
            print(f"  error: {job.error}")
        print("\n".join(_summary_lines(job.summary)))
        print(f"next: cellenv show {job.id}")
    return EXIT_OK if job.state.value == "COMPLETED" else EXIT_FAILED


def _one_term(a) -> int:
    from .terms import address, definition, find, terms
    t, found = terms(), find(a.name)
    if not found:
        raise UsageError(f"no term {a.name!r}; known: {', '.join(t['concepts'])}")
    if a.json:
        print(json.dumps({k: {**t["concepts"][k], "definition": definition(k)} for k in found}, indent=1, ensure_ascii=False))
        return EXIT_OK
    name = {k: c["name"] for k, c in t["concepts"].items()}
    for k in found:
        c = t["concepts"][k]
        print(f"{c['name']}\n  {definition(k)}")
        if term := c.get("term"):
            print("  term     " + (f"{term['match']} to {term['name']} ({term['id']})" if "match" in term else term["id"])
                  + f"  {address(term['id'])}")
        if "vocabulary" in c:
            print(f"  ids from {c['vocabulary']}")
        if "one_of" in c:
            print(f"  each is  one of: {', '.join(name[x] for x in c['one_of'])}")
        for r in t["relations"]:
            if k in (r["from"], r["to"]):
                print(f"  relation {name[r['from']]} {r['name']} {name[r['to']]}")
        for f in c["fields"]:
            file, field = f.split("/", 1)
            unit = t["fields"][file][field].get("unit")
            print(f"  in       {file}: {field}" + (f" ({unit})" if unit else ""))
    return EXIT_OK


def cmd_terms(a) -> int:
    from .terms import terms
    t = terms()
    if a.name:
        return _one_term(a)
    if a.json:
        print(json.dumps(t, indent=1, ensure_ascii=False))
        return EXIT_OK
    for field, title in (("species", "species"), ("cell_type", "cell types")):
        print(f"{title} with a known id (any other name is kept as typed)")
        for k in t[field]:
            depth = 0
            up = k
            while up := next((x for x in t[field] if x["id"] == up.get("broader")), None):
                depth += 1
            print(f"  {k['id']:<17} {'  ' * depth}{k['name']}" + (f"  (or: {', '.join(k['also'])})" if k.get("also") else ""))
    print("cell lines whose species is known (a species that disagrees is refused)")
    species = {k["id"]: k["name"] for k in t["species"]}
    for k in t["known_lines"]:
        print(f"  {k['id']:<17} {k['name']}, {species[k['species']]}" + (f"  (or: {', '.join(k['also'])})" if k.get("also") else ""))
    for file, fields in t["fields"].items():
        print(file)
        for name, f in fields.items():
            what = [f.get("term"), f.get("name"), f"id from {f['vocabulary']}" if "vocabulary" in f else None,
                    f"in {f['unit']}" if "unit" in f else None]
            print(f"  {name:<27} " + "  ".join(w for w in what if w))
    print("defined here, because no ontology we use has them")
    for k, v in t["own"].items():
        print(f"  {k:<27} {v['definition']}")
    return EXIT_OK


def _run_dirs(root: str) -> list[Path]:
    base = Path(root)
    if not base.is_dir():
        return []
    dirs = [d for d in base.iterdir() if (d / "manifest.json").is_file()]
    return sorted(dirs, key=lambda d: d.stat().st_mtime, reverse=True)


def _find_run(ref: str, root: str) -> Path:
    p = Path(ref)
    if (p / "manifest.json").is_file():
        return p
    hits = [d for d in _run_dirs(root) if d.name.endswith(ref) or d.name.split("-")[-1].startswith(ref)]
    if not hits:
        raise UsageError(f"no run {ref!r} under {root}/ (see: cellenv runs)")
    if len(hits) > 1:
        raise UsageError(f"{ref!r} matches {len(hits)} runs; give more of the id")
    return hits[0]


def cmd_recover(a) -> int:
    from .runner import RunInProgress, recover_run, unfinished_runs
    found = unfinished_runs(a.out)
    if not found:
        print(f"no unfinished runs under {a.out}/")
        return EXIT_OK
    code = EXIT_OK
    for d in found:
        try:
            m = recover_run(d)
        except RunInProgress:
            print(f"{d.name}: still running, left alone")
        except (OSError, ValueError, KeyError) as e:
            print(f"{d.name}: cannot be recovered: {type(e).__name__}: {e}", file=sys.stderr)
            code = EXIT_FAILED
        else:
            s = m["safety"]
            print(f"{m['job_id']}  {m['state']}  {m['total_charge_nc']} nC admitted, "
                  f"{s['delivered_charge_nc']} nC confirmed, {s['unconfirmed']} pulses unconfirmed")
    return code


def cmd_runs(a) -> int:
    import datetime as dt

    from .runner import unfinished_runs
    dirs = _run_dirs(a.out)[: a.limit]
    if n := len(unfinished_runs(a.out)):
        print(f"{n} unfinished (still running, or cut off; `cellenv recover` closes the ones cut off)", file=sys.stderr)
    if not dirs:
        print(f"no runs under {a.out}/ yet. Try: cellenv run baseline -P duration_s=5")
        return EXIT_OK
    for d in dirs:
        m = json.loads((d / "manifest.json").read_text())
        when = dt.datetime.fromtimestamp(m.get("started_at", 0)).strftime("%Y-%m-%d %H:%M")
        sim = " SIM" if m.get("simulated") else ""
        print(f"{m['job_id']}  {m['state']:<9} {m['template']['id']:<20} {when}{sim}  {m.get('total_charge_nc', 0)} nC")
    return EXIT_OK


def cmd_show(a) -> int:
    from .envelope import verify_chain
    d = _find_run(a.run, a.out)
    m = json.loads((d / "manifest.json").read_text())
    res = json.loads((d / "cellenv_result.json").read_text()) if (d / "cellenv_result.json").is_file() else {}
    audit_path = d / "audit.jsonl"
    entries = [json.loads(line) for line in audit_path.read_text().splitlines() if line.strip()] if audit_path.is_file() else []
    # Against the manifest's head too: a chain alone does not show entries missing from its end.
    bad = verify_chain(entries, head=(m.get("safety") or {}).get("audit_head") if audit_path.is_file() else None)
    if a.json:
        print(json.dumps({"dir": str(d), "manifest": m, "result": res, "audit_intact": bad is None,
                          "audit_entries": len(entries)}, indent=1, ensure_ascii=False))
        return EXIT_OK if bad is None else EXIT_FAILED
    safety = m.get("safety", {})
    pol = safety.get("policy", {})
    print(f"run       {m['job_id']}  ({d})")
    print(f"template  {m['template']['id']}@{m['template']['version']}")
    print(f"state     {m['state']}" + (f"  error: {res.get('error')}" if res.get("error") else ""))
    print(f"device    {m['device'].get('backend')} {m['device'].get('model', '')}" + ("  [simulated]" if m.get("simulated") else ""))
    print(f"params    {json.dumps(m['params'])}")
    charge = f"charge    {m.get('total_charge_nc')} nC"
    if "delivered_charge_nc" in safety:         # not in a result written by 0.1.0
        charge += f" admitted, {safety['delivered_charge_nc']} nC confirmed by the device"
        if safety.get("unconfirmed"):
            charge += f"  ({safety['unconfirmed']} pulses UNCONFIRMED)"
    print(charge)
    print(f"policy    {pol.get('id')} v{pol.get('version')}  digest {str(pol.get('digest'))[:12]}  "
          f"culture {safety.get('culture')}  health {safety.get('health')}  denied {safety.get('denied')}")
    if m.get("culture"):
        from .terms import CULTURE_FIELDS, label
        print(f"culture   {m['culture'].get('id')}: "
              + ", ".join(label(m["culture"][k]) for k in CULTURE_FIELDS if m["culture"].get(k)))
    print(f"audit     {len(entries)} entries, chain " + ("intact" if bad is None else f"BROKEN at seq {bad}"))
    if res.get("summary"):
        print("summary")
        print("\n".join(_summary_lines(res["summary"], limit=20)))
    print("files     " + ", ".join(f["name"] for f in m.get("files", [])))
    return EXIT_OK if bad is None else EXIT_FAILED


def cmd_export(a) -> int:
    from .crate import export_crate
    d = _find_run(a.run, a.out)
    dest = Path(a.output or f"{d.resolve().name}.crate.zip")
    try:
        export_crate(d, dest, license=a.license, authors=a.author)
    except FileExistsError as e:
        raise UsageError(f"{e}; choose another name with -o") from None
    except (OSError, ValueError, KeyError) as e:
        print(f"cellenv: not exported: {e}", file=sys.stderr)
        return EXIT_FAILED
    print(f"wrote {dest}")
    if not a.license:
        print("note: no --license was given, and the crate says so; others cannot reuse the data without one",
              file=sys.stderr)
    return EXIT_OK


def cmd_lake(a) -> int:
    """Many runs as rows. The reason this exists: one study asks the same question of dozens of runs, and
    an analysis of dozens cannot start by opening dozens of folders."""
    from .lake import LakeError, export_lake
    roots = a.runs or [a.out]
    try:
        record = export_lake(roots, a.output, fmt=a.format, verify=not a.no_verify)
    except LakeError as e:
        print(f"cellenv: {e}", file=sys.stderr)
        return EXIT_FAILED
    if a.json:
        print(json.dumps(record, indent=1))
        return EXIT_OK
    print(f"wrote {a.output}/ from {record['runs']} runs"
          + (f", {len(record['studies'])} studies" if record["studies"] else ""))
    for name in ("runs", "trials", "channels"):
        t = record["tables"][name]
        print(f"  {t['file']:20} {t['rows']:>7} rows")
    for s in record["skipped"]:
        print(f"left out {s['run']}: {s['why']}", file=sys.stderr)
    return EXIT_OK


def cmd_analyze(a) -> int:
    """Arms compared over many runs. The reason this exists: several runs sit on one culture, and comparing
    the averages of the arms treats each run as a fresh culture, which is how a screening result that looked
    settled fails to repeat."""
    from .mixed import AnalysisError, analyze_lake, report, to_json
    try:
        fit = analyze_lake(a.lake, response=a.response, group=a.group, fixed=a.fixed,
                           covariates=a.covariate, reference=a.reference, study=a.study)
    except AnalysisError as e:
        print(f"cellenv: {e}", file=sys.stderr)
        return EXIT_FAILED
    print(to_json(fit) if a.json else report(fit))
    return EXIT_OK


def cmd_env(a) -> int:
    """What software is here, and what changed since a recorded environment.

    The reason this exists: a result package records the digest of the environment its run was carried out
    under, and the question that follows months later is whether the machine in front of you is still that
    environment. `--against` answers it with the component that moved, not just a different hash.
    """
    from . import provenance
    env = provenance.environment()

    recorded = None
    if a.against:
        src = Path(a.against)
        if src.is_dir():                       # a run directory: take the environment it recorded
            for name in ("environment.json", "manifest.json"):
                if (src / name).is_file():
                    doc = json.loads((src / name).read_text())
                    recorded = doc.get("environment", doc)
                    break
            if recorded is None:
                print(f"cellenv: {src} has no environment record", file=sys.stderr)
                return EXIT_FAILED
        elif src.is_file():
            doc = json.loads(src.read_text())
            recorded = doc.get("environment", doc)
        else:
            print(f"cellenv: no such run or file: {src}", file=sys.stderr)
            return EXIT_FAILED

    diff = provenance.compare(recorded, env) if recorded is not None else None

    if a.save:
        Path(a.save).write_text(json.dumps(env, indent=1) + "\n")
        print(f"wrote {a.save}")

    if a.json:
        print(json.dumps({"environment": env, "compared_with": recorded and recorded.get("digest"),
                          "difference": diff}, indent=1))
        return EXIT_OK if diff is None or diff["same"] else EXIT_FAILED

    print(f"digest    {env['digest']}")
    print(f"python    {env['python']} ({env['implementation']}) on {env['platform']}")
    print("cellenv   " + ", ".join(f"{k} {v}" for k, v in sorted(env["cellenv"].items())))
    print(f"installed {env['component_count']} components")
    if diff is None:
        return EXIT_OK
    if diff["same"]:
        print("same      this is the environment that was recorded")
        return EXIT_OK
    print(f"CHANGED   recorded {diff['recorded_digest'][:12]} -> here {diff['current_digest'][:12]}")
    if diff["python"]["recorded"] != diff["python"]["current"]:
        print(f"  python  {diff['python']['recorded']} -> {diff['python']['current']}")
    for c in diff["changed"]:
        print(f"  changed {c['name']} {c['from']} -> {c['to']}")
    for c in diff["added"]:
        print(f"  added   {c['name']} {c['version']}")
    for c in diff["removed"]:
        print(f"  removed {c['name']} {c['version']}")
    if diff.get("note"):
        print(f"  note    {diff['note']}")
    return EXIT_FAILED


def cmd_backend(a) -> int:
    """What a device says about itself, and whether it is the device the lab declared.

    The reason this exists: a lab writes down its array once -- 64 electrodes at 200 um, a 100 ms settling
    window -- and then runs for months on that belief. A channel map off by a row, or an adapter whose
    blanking window is longer than the analysis assumes, does not announce itself; it comes out as a result
    that will not repeat."""
    from . import calibration
    from .device import DeviceSpec
    from .envelope import AuditLog, CultureStore

    options = dict(a.option or [])
    for k, v in list(options.items()):
        try:
            options[k] = json.loads(v)
        except ValueError:
            pass
    if a.cmd == "spec":
        from .backends import open_device
        from .device import spec_of
        # A layout file that is not one, or a recording that is truncated, is the operator's typo and not a
        # fault of ours: it comes back as a line and exit 2, like any other bad argument. Only opening the
        # device is read that way -- a TypeError from further in is a bug, and says so.
        try:
            dev = open_device(a.backend, options)
        except (ValueError, LookupError, OSError) as e:
            print(f"cellenv: {e}", file=sys.stderr)
            return EXIT_USAGE
        try:
            spec = spec_of(dev)
        finally:
            dev.close()
        out = spec.as_dict()
        if a.save:
            Path(a.save).write_text(json.dumps(out, indent=2) + "\n")
            print(f"wrote {a.save}")
            return EXIT_OK
        if a.json:
            print(json.dumps(out, indent=2))
            return EXIT_OK
        print(_spec_report(spec))
        return EXIT_OK

    declared: DeviceSpec | None = None
    if a.declared:
        try:
            declared = calibration.load_declared(a.declared)
        except (OSError, ValueError) as e:
            print(f"cellenv: cannot read {a.declared}: {e}", file=sys.stderr)
            return EXIT_USAGE
    policy = _load_policy(a.policy) if a.policy else None
    # The same ledger `cellenv run` keeps, so a day's charge on a culture is one total however it was spent:
    # a check that forgot what an earlier check delivered would hand the culture its daily cap again.
    named = a.culture != UNNAMED_CULTURE
    store = None
    if named:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        store = CultureStore(str(Path(a.out) / "culture-charge.jsonl"))
    if policy is not None and policy.max_charge_per_culture_day_nc is not None and not named:
        print("note: the policy caps a culture's daily charge, but no --culture was named, so only this "
              "check counts", file=sys.stderr)
    if a.settle_window is not None and a.settle_window <= 0:
        print("cellenv: --settle-window must be longer than 0 seconds", file=sys.stderr)
        return EXIT_USAGE
    if a.settle_repeats is not None and a.settle_repeats < 1:
        print("cellenv: --settle-repeats must be at least 1", file=sys.stderr)
        return EXIT_USAGE
    if a.repeats < 1:
        print("cellenv: --repeats must be at least 1", file=sys.stderr)
        return EXIT_USAGE

    # Said before anything is delivered, because this is the one command that stimulates without a template
    # in front of it, and what it spends is small but not nothing.
    settle_repeats = 40 if a.settle_repeats is None else a.settle_repeats
    charge = calibration.planned_charge_nc(calibration.PROBE, a.repeats, not a.no_settle, settle_repeats)
    pulses = a.repeats + 1 + (settle_repeats if not a.no_settle else 0)
    room = calibration.PROBE_POLICY.max_charge_per_run_nc if policy is None else min(
        calibration.PROBE_POLICY.max_charge_per_run_nc, policy.max_charge_per_run_nc)
    if charge > room + 1e-9:
        # A run that cannot finish should not start, and this is known before the first pulse.
        print(f"cellenv: this check would deliver {charge:.3g} nC and the policy allows {room:.3g} nC in one "
              f"run, so it would stop part way; lower --repeats or --settle-repeats, or raise the policy's "
              f"charge per run", file=sys.stderr)
        return EXIT_USAGE
    if not a.json:
        print(f"Probing channel {0 if a.channel is None else a.channel} on {a.backend}: up to {pulses} pulses "
              f"of {calibration.PROBE.amplitude_ua:g} uA for {calibration.PROBE.width_us} us, "
              f"{charge:.3g} nC in all, each one through the envelope"
              + (f" from {a.policy}" if a.policy else "")
              + (f" on culture {a.culture}" if a.culture != "unassigned" else "") + ".")
    try:
        audit = AuditLog(path=a.audit) if a.audit else None
    except OSError as e:
        raise UsageError(f"cannot write the audit chain to {a.audit}: {e}") from None
    try:
        report = calibration.check(a.backend, options=options, declared=declared, repeats=a.repeats,
                                   with_settle=not a.no_settle, channel=a.channel,
                                   settle_repeats=a.settle_repeats, settle_window_s=a.settle_window,
                                   policy=policy, culture_id=a.culture, health=a.health, audit=audit,
                                   confirmed=a.yes, store=store)
    except (ValueError, LookupError, OSError) as e:
        print(f"cellenv: {e}", file=sys.stderr)
        return EXIT_USAGE
    finally:
        if audit is not None:
            audit.close()
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        spec = DeviceSpec.from_dict(report["spec"])
        print(_spec_report(spec))
        m, d = report["measured"], report["delivered"]
        rt = "not measured" if m["round_trip_ms"] is None else (
            f"{m['round_trip_ms']:.3g} ms (spread {m['round_trip_spread_ms']:.3g} ms over {m['repeats']})")
        # A lower bound, so it is printed as one: the measurement rests on spike counts, and a quieter
        # channel can only shorten it.
        st = "not measured" if m["settle_ms"] is None else f"at least {m['settle_ms']:.3g} ms"
        print(f"  measured here  round trip {rt}")
        print(f"                 settling   {st}")
        for n in m["notes"]:
            print(f"    - {n}")
        print(f"  delivered      {d['pulses']} pulses, {d['charge_nc']:.3g} nC on channel {d['channel']} "
              f"under {d['policy']['id']} ({d['policy']['digest'][:12]})")
        if d["denied"]:
            # Only CHANNELS is answered by another channel; a spent budget follows the culture, not the pad.
            hint = ("; name a channel the policy allows with --channel"
                    if not d["pulses"] and set(d["denied"]) == {"CHANNELS"} else "")
            print(f"    - the envelope denied {len(d['denied'])} pulse(s): "
                  f"{', '.join(sorted(set(d['denied'])))}{hint}")
        if a.audit:
            print(f"    - audit chain written to {a.audit}")
        if declared is None:
            print("\nNo declaration given, so nothing was compared. Write one with "
                  "`cellenv backend spec --save device.json`, correct it to what the lab believes, and pass it "
                  "as --declared.")
        elif report["agrees"]:
            print(f"\nAgrees with {a.declared}.")
        else:
            print(f"\nDiffers from {a.declared}:")
            for d in report["differences"]:
                print(f"  - {d['message']}")
    if not report["measured_everything_tried"]:
        # A timing that was tried and did not come back -- the policy stopped it part way, the device
        # refused, nothing was visible on the channel -- leaves the check with less than it set out to
        # measure. A script that only reads the exit code has to be able to see that.
        return EXIT_REJECTED
    if declared is not None and not report["agrees"]:
        return EXIT_REJECTED
    return EXIT_OK


def _spec_report(spec) -> str:
    sim = " (simulated)" if spec.is_simulated else ""
    pitch = "unknown" if spec.pitch_um is None else f"{spec.pitch_um:.0f} um"
    lines = [f"{spec.backend or '?'} {spec.model or ''}{sim}".rstrip(),
             f"  channels       {spec.channel_count}",
             f"  layout         {len(spec.electrodes)} electrodes, pitch {pitch}"
             if spec.electrodes else "  layout         not reported by the adapter",
             f"  calls          {', '.join(spec.calls) or 'none'}",
             f"  adapter says   round trip "
             f"{'unknown' if spec.round_trip_ms is None else f'{spec.round_trip_ms:.3g} ms'}, settling "
             f"{'unknown' if spec.settle_ms is None else f'{spec.settle_ms:.3g} ms'}"]
    lines += [f"    - {n}" for n in spec.notes]
    return "\n".join(lines)


def cmd_doctor(a) -> int:
    import platform
    from importlib.metadata import PackageNotFoundError, entry_points, version
    ok = True

    def line(good: bool | None, what: str, detail: str = ""):
        nonlocal ok
        mark = {True: "ok  ", False: "FAIL", None: "--  "}[good]
        ok = ok and good is not False
        print(f"{mark} {what}" + (f": {detail}" if detail else ""))

    line(sys.version_info >= (3, 11), "python", f"{platform.python_version()} ({sys.executable})")
    for dist in ("cellenv", "cellenv-envelope", "cellenv-protocol", "cellenv-server"):
        try:
            line(True, dist, version(dist))
        except PackageNotFoundError:
            line(None, dist, "not installed" + ("" if dist in ("cellenv", "cellenv-envelope") else " (optional)"))
    backends = ["sim"] + [ep.name for ep in entry_points(group="cellenv.backends") if ep.name != "sim"]
    line(True, "backends", ", ".join(backends))
    from . import provenance
    env = provenance.environment(full=False)
    line(True, "environment", f"{env['digest'][:12]} ({env['component_count']} components) - cellenv env")
    try:
        reg = _templates(None).REGISTRY
        line(True, "templates", ", ".join(sorted(reg)))
    except Exception as e:
        line(False, "templates", str(e))
    try:
        from .backends import load_backend
        dev = load_backend("sim").open(seed=0)
        dev.observe(0.1)
        dev.close()
        line(True, "simulator", "opened and observed 0.1 s")
    except Exception as e:
        line(False, "simulator", f"{type(e).__name__}: {e}")
    from .client import CONFIG, CellenvError, Client
    if CONFIG.is_file() or os.environ.get("CELLENV_URL"):
        try:
            c = Client()
            me = c.me()
            line(True, "server", f"{c.url} as {me.get('name')} [{me.get('role')}]")
        except CellenvError as e:
            line(False, "server", str(e))
    else:
        line(None, "server", "not logged in (optional: cellenv login <url>)")
    return EXIT_OK if ok else EXIT_FAILED


# ---------- server ----------

def cmd_remote(a) -> int:
    from .client import CellenvError, Client, save_login
    if a.cmd == "login":
        c = Client(a.url, a.token)
        try:
            me = c.me()
        except CellenvError as e:
            print(f"login failed: {e}", file=sys.stderr)
            return EXIT_FAILED
        path = save_login(c.url, a.token)
        print(f"logged in to {c.url} ({me.get('lab')}) as {me['name']} [{me['role']}]; saved to {path}")
        return EXIT_OK
    c = Client()
    try:
        if a.cmd == "jobs":
            for j in c.jobs(a.state, a.limit):
                sim = " SIM" if j["simulated"] else ""
                print(f"{j['id']}  {j['state']:<9} {j['template']:<20} {j['device_name']}/{j['culture_label']}{sim}  {j.get('code') or ''}")
        elif a.cmd == "job":
            print(json.dumps(c.job(a.id), indent=1, ensure_ascii=False))
        elif a.cmd == "cancel":
            print(c.cancel(a.id, a.reason)["state"])
        elif a.cmd == "download":
            print(c.download(a.id, a.out or f"{a.id}.tar.gz"))
        elif a.cmd == "check":
            v = c.validate(a.template, parse_params(a.params, a.param), a.device, a.culture, a.project)
            for ch in v["checks"]:
                print(f"{'ok ' if ch['ok'] else 'NO '} {ch['code']:<15} {ch['message']}  [{', '.join(ch['source'])}]")
            for err in v["spec_errors"]:
                print(f"NO  SPEC_INVALID    {err}")
            for code, f in v.get("fixes", {}).items():
                print(f"fix {code}: set {f['param']} = {f['value']}")
            return EXIT_OK if v["allowed"] else EXIT_REJECTED
        elif a.cmd == "submit":
            job = c.submit(a.template, parse_params(a.params, a.param), a.device, a.culture, a.project)
            if job["state"] == "REJECTED":
                print(f"{job['id']} REJECTED {job['error']}", file=sys.stderr)
                return EXIT_REJECTED
            print(f"{job['id']} {job['state']}", file=sys.stderr)
            if a.wait:
                job = c.wait(job["id"])
            print(json.dumps({"job": job["id"], "state": job["state"], "error": job["error"], "simulated": job["simulated"],
                              "summary": job.get("summary")}, ensure_ascii=False))
            return EXIT_OK if job["state"] in ("COMPLETED", "QUEUED", "ASSIGNED", "RUNNING") else EXIT_FAILED
    except CellenvError as e:
        print(f"server error: {e}", file=sys.stderr)
        return EXIT_FAILED
    return EXIT_OK


# ---------- argument parsing ----------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cellenv", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-V", "--version", action="version", version=f"cellenv {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    tf = argparse.ArgumentParser(add_help=False)
    tf.add_argument("-t", "--template-file", action="append", metavar="FILE",
                    help="load templates from a Python file (repeatable)")
    params = argparse.ArgumentParser(add_help=False)
    params.add_argument("-p", "--params", help="parameters as a JSON object, or @file.json")
    params.add_argument("-P", "--param", action="append", metavar="KEY=VALUE",
                        help="one parameter; VALUE is JSON if it parses (27, [27,28], true), else a string. Repeatable")
    js = argparse.ArgumentParser(add_help=False)
    js.add_argument("--json", action="store_true", help="machine-readable output")
    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--out", default=DEFAULT_OUT, help=f"local runs folder (default {DEFAULT_OUT}, env CELLENV_RUNS_DIR)")

    s = sub.add_parser("templates", parents=[tf, js], help="list installed templates")
    s.set_defaults(fn=cmd_templates)
    s = sub.add_parser("schema", parents=[tf], help="print a template's parameter schema and envelope")
    s.add_argument("template")
    s.set_defaults(fn=cmd_schema)
    r = sub.add_parser("run", parents=[tf, params, js, out], help="run a template locally (simulator by default)")
    r.add_argument("template")
    r.add_argument("--backend", default="sim", help="device backend (default sim; adapters add more, e.g. cl)")
    r.add_argument("--seed", type=int, help="simulator seed, for reproducible runs")
    r.add_argument("-O", "--option", action="append", type=_kv, metavar="KEY=VALUE",
                   help="option passed to the adapter when the device is opened, e.g. -O layout=hex-61 "
                        "for the simulator or -O path=run/spikes.npz for replay")
    r.add_argument("--policy", help="lab policy JSON (cellenv-envelope/1), intersected with the template's envelope")
    r.add_argument("--health", type=float, default=1.0, help="culture health score 0-1; policies narrow limits as it drops")
    r.add_argument("--culture", default=UNNAMED_CULTURE,
                   help="culture id; its charge per day is kept in OUT/culture-charge.jsonl across runs")
    r.add_argument("--species", help="what the culture is, for the record: a name (human) or an id (NCBITaxon:9606)")
    r.add_argument("--cell-line", help='for the record: a name, a Cellosaurus id, or both ("KOLF2.1J (CVCL_B5P3)")')
    r.add_argument("--cell-type", help="for the record: a name (glutamatergic neuron) or an id (CL:0000679)")
    r.add_argument("--isolate", action="store_true",
                   help="run the template in its own process, without the device or the guard in reach; "
                        "use it for a template you did not write")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("terms", parents=[js], help="what the fields of a result mean, and known species and cell types")
    s.add_argument("name", nargs="?", help="explain one: a name (delivered), an identifier, or a field of a result (safety.failed)")
    s.set_defaults(fn=cmd_terms)
    s = sub.add_parser("runs", parents=[out], help="list local runs, newest first")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_runs)
    s = sub.add_parser("recover", parents=[out], help="write the result of runs whose process died")
    s.set_defaults(fn=cmd_recover)
    s = sub.add_parser("show", parents=[js, out], help="show a local run: result, safety, audit chain")
    s.add_argument("run", help="job id (or its first characters) or a run folder")
    s.set_defaults(fn=cmd_show)
    s = sub.add_parser("export", parents=[out], help="write a local run as an RO-Crate, to share or deposit")
    s.add_argument("run", help="job id (or its first characters) or a run folder")
    s.add_argument("-o", "--output", metavar="PATH", help="a .zip, or a folder (default: <run folder>.crate.zip here)")
    s.add_argument("--license", metavar="URL", help="the licence of the data, e.g. https://spdx.org/licenses/CC-BY-4.0")
    s.add_argument("--author", action="append", metavar="NAME",
                   help='who to credit, optionally with an ORCID iD: "Ada Lovelace (0000-0002-1825-0097)". Repeatable')
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("lake", parents=[js, out], help="write many runs as runs/trials/channels tables, for analysis")
    s.add_argument("runs", nargs="*", metavar="RUN_OR_FOLDER",
                   help="run folders, or folders of runs (default: the local runs folder)")
    s.add_argument("-o", "--output", default="lake", metavar="DIR", help="where to write the tables (default lake/)")
    s.add_argument("--format", choices=["parquet", "csv"], default="parquet",
                   help="parquet (needs pyarrow: pip install 'cellenv[lake]') or csv, same columns either way")
    s.add_argument("--no-verify", action="store_true",
                   help="include a run whose files no longer match its manifest (they are left out by default)")
    s.set_defaults(fn=cmd_lake)
    s = sub.add_parser("analyze", parents=[js], help="compare the arms of a study, with cultures as a random effect")
    s.add_argument("lake", help="a folder written by `cellenv lake`, or the runs table itself")
    s.add_argument("--response", default="mean_evoked_spikes_per_trial", help="the column to explain")
    s.add_argument("--fixed", default="arm", help="the column that names the groups being compared")
    s.add_argument("--group", default="culture_id", help="the column whose repeated measurements are not independent")
    s.add_argument("--covariate", action="append", default=[], metavar="COLUMN",
                   help="a numeric column to hold constant, e.g. div_days (repeatable)")
    s.add_argument("--reference", help="the arm the others are compared with (default: control, else the first)")
    s.add_argument("--study", help="keep only this study's runs")
    s.set_defaults(fn=cmd_analyze)
    s = sub.add_parser("init", help="write a new template or backend package, ready to run")
    s.add_argument("kind", choices=["template", "backend"])
    s.add_argument("name", help="package name, e.g. burst-protocol")
    s.add_argument("--dir", default=".", help="where to create it (default: here)")
    s.add_argument("--force", action="store_true", help="write into a folder that already exists")
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("env", parents=[js], help="what software is installed here, and what changed since a run")
    s.add_argument("--against", metavar="RUN_OR_FILE",
                   help="a run directory or an environment/manifest JSON to compare with")
    s.add_argument("--save", metavar="PATH", help="write this environment to a file, as a baseline")
    s.set_defaults(fn=cmd_env)
    s = sub.add_parser("doctor", help="check the installation, backends, templates and server login")
    s.set_defaults(fn=cmd_doctor)
    bk = sub.add_parser("backend", parents=[js], help="what a device says about itself, and whether it is what the lab declared")
    bks = bk.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("spec", "read a device's electrodes, calls and timings"),
                           ("check", "read it, measure the timings and compare with the lab's declaration")):
        x = bks.add_parser(name, parents=[js], help=helptext)
        x.add_argument("backend", help="backend name, e.g. sim")
        x.add_argument("-O", "--option", action="append", type=_kv, metavar="KEY=VALUE",
                       help="option passed to the adapter when the device is opened")
        if name == "spec":
            x.add_argument("--save", metavar="PATH", help="write the spec to a file, to correct and declare")
        else:
            x.add_argument("--declared", metavar="PATH", help="what the lab declared, as JSON")
            x.add_argument("--channel", type=int, help="channel to probe (default 0)")
            x.add_argument("--repeats", type=int, default=5, help="probe pulses for the round trip (default 5)")
            x.add_argument("--settle-repeats", type=int, metavar="N",
                           help="pulses averaged for the settling window (default 40)")
            x.add_argument("--settle-window", type=float, metavar="SECONDS",
                           help="how long after a pulse to watch (default 0.5)")
            x.add_argument("--no-settle", action="store_true", help="skip the settling measurement")
            x.add_argument("--policy", metavar="PATH", help="the lab's envelope; every probe pulse goes "
                           "through it (default: probe limits only, 1 uA at 200 us, 100 nC in all)")
            x.add_argument("--culture", default="unassigned", metavar="ID",
                           help="the culture being probed, for the charge budget and the audit record")
            x.add_argument("--health", type=float, default=1.0, metavar="SCORE",
                           help="the culture's health score, which scales the policy (default 1.0)")
            x.add_argument("--audit", metavar="PATH", help="write the probe's audit chain to this file, "
                           "which must not already exist")
            x.add_argument("--out", default=DEFAULT_OUT, metavar="PATH",
                           help=f"runs folder holding the culture's charge ledger (default {DEFAULT_OUT})")
            x.add_argument("--yes", action="store_true",
                           help="confirm the probe on a device that is not a simulator")
        x.set_defaults(fn=cmd_backend)

    lg = sub.add_parser("login", help="save a server address and token")
    lg.add_argument("url"); lg.add_argument("--token")
    js_ = sub.add_parser("jobs", help="list jobs on the server")
    js_.add_argument("--state"); js_.add_argument("--limit", type=int, default=30)
    j1 = sub.add_parser("job", help="show one job on the server"); j1.add_argument("id")
    cn = sub.add_parser("cancel", help="cancel a job on the server"); cn.add_argument("id"); cn.add_argument("--reason", default="")
    dl = sub.add_parser("download", help="download a job's result bundle"); dl.add_argument("id"); dl.add_argument("-o", "--out")
    for name, helptext in (("check", "preflight a job on the server without submitting"), ("submit", "submit a job to the server")):
        x = sub.add_parser(name, parents=[params], help=helptext)
        x.add_argument("template"); x.add_argument("--device"); x.add_argument("--culture"); x.add_argument("--project")
        if name == "submit":
            x.add_argument("--wait", action="store_true", help="wait until the job ends")
    for name in ("login", "jobs", "job", "cancel", "download", "check", "submit"):
        sub.choices[name].set_defaults(fn=cmd_remote)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a)
    except UsageError as e:
        print(f"cellenv: {e}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
