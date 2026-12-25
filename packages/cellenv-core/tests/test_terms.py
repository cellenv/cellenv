"""What a culture is and what a field means: looked up, recorded, and kept out of every safety decision."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from cellenv import JobState, LocalRunner, load_backend
from cellenv.cli import main
from cellenv.envelope import Guard, Policy, Pulse
from cellenv.templates import REGISTRY
from cellenv.terms import CULTURE_FIELDS, address, definition, describe_culture, find, parse_term, terms

HUMAN = {"name": "Homo sapiens", "id": "NCBITaxon:9606"}
RESULT_SCHEMA = Path(__file__).resolve().parents[3] / "proto/v1/result.schema.json"


@pytest.mark.parametrize("field,typed,want", [
    ("species", "human", HUMAN),
    ("species", " Homo Sapiens ", HUMAN),
    ("species", "NCBITaxon:9606", HUMAN),
    ("species", "human (NCBITaxon:9606)", HUMAN),
    ("species", {"name": "Homo sapiens", "id": "NCBITaxon:9606"}, HUMAN),
    ("species", "NCBITaxon:9544", {"name": None, "id": "NCBITaxon:9544"}),
    ("cell_line", "KOLF2.1J (CVCL_B5P3)", {"name": "KOLF2.1J", "id": "RRID:CVCL_B5P3"}),
    ("cell_line", "RRID:CVCL_B5P3", {"name": None, "id": "RRID:CVCL_B5P3"}),
    ("cell_line", "our line 7 (passage 12)", {"name": "our line 7 (passage 12)", "id": None}),
    ("cell_type", "Glutamatergic neuron", {"name": "glutamatergic neuron", "id": "CL:0000679"}),
    ("cell_type", "NGN2 neuron", {"name": "NGN2 neuron", "id": None}),
])
def test_a_name_an_identifier_or_both(field, typed, want):
    assert parse_term(field, typed) == want


@pytest.mark.parametrize("field,typed", [
    ("species", "CL:0000540"),                      # the right shape for another field
    ("species", "mouse (NCBITaxon:9606)"),          # a name and an identifier that disagree
    ("cell_line", "CVCL_12"),
    ("cell_type", "CL:540"),
    ("cell_type", "  "),
    ("cell_type", "two\nlines"),
    ("cell_line", "x" * 201),
    ("species", {"name": "human", "taxon": 9606}),
    ("species", {"name": 5}),
])
def test_what_cannot_be_right_is_refused(field, typed):
    with pytest.raises(ValueError, match=field):
        parse_term(field, typed)


def test_an_empty_description_is_none():
    assert describe_culture() is None and describe_culture(species="", cell_line=None) is None


def test_a_cell_line_typed_with_the_wrong_species_is_refused():
    with pytest.raises(ValueError, match=r"Neuro-2a.*Mus musculus.*not Homo sapiens"):
        describe_culture(species="human", cell_line="Neuro-2a (CVCL_0470)")
    for line in terms()["known_lines"]:
        assert describe_culture(species=line["species"], cell_line=line["id"])
    assert describe_culture(cell_line="CVCL_0470") == {"cell_line": {"name": None, "id": "RRID:CVCL_0470"}}   # not filled in
    assert describe_culture(species="human", cell_line="CVCL_0001") and describe_culture(species="human", cell_line="Neuro-2a")


def test_a_description_already_on_record_is_never_refused_for_its_species():
    """It was accepted before the line was known. Refusing it now would stop a run, or drop it from the result."""
    old = {"species": HUMAN, "cell_line": {"name": "Neuro-2a", "id": "RRID:CVCL_0470"}}
    assert describe_culture(**old) == old


# ---------- the vocabulary ----------

def test_every_relation_and_kind_leads_to_a_concept_and_every_field_belongs_to_one():
    t = terms()
    concepts, ids = t["concepts"], {k["id"] for k in t["cell_type"]}
    assert {x for r in t["relations"] for x in (r["from"], r["to"])} | {x for c in concepts.values() for x in c.get("one_of", [])} <= set(concepts)
    held = {f for c in concepts.values() for f in c["fields"]}
    assert held == {f"{file}/{name}" for file, fields in t["fields"].items() for name in fields}
    assert all(k.get("broader", k["id"]) in ids for k in t["cell_type"])
    assert {k["species"] for k in t["known_lines"]} <= {k["id"] for k in t["species"]}
    for key, c in concepts.items():
        assert definition(key) and find(key) == [key] and ("term" in c) != ("vocabulary" in c)
        assert "term" not in c or address(c["term"]["id"]).startswith("http")


def test_every_public_term_comes_with_its_own_definition():
    """The console shows it in place, so reading a term does not wait for another site. terms-check compares the wording."""
    t = terms()
    public = {c["term"]["id"] for c in t["concepts"].values() if "match" in c.get("term", {})}
    public |= {r["near"]["id"] for r in t["relations"] if "near" in r} | {k["id"] for k in t["cell_type"]}
    assert set(t["said"]) == public and all(d.strip() for d in t["said"].values())


def test_the_kinds_of_pulse_add_up_in_a_real_run(tmp_path):
    """What `one_of` claims: each requested pulse is admitted or denied, each admitted one has one outcome."""
    r = LocalRunner(load_backend("sim"), str(tmp_path), device_options={"seed": 1})
    job = r.run_one(r.submit(REGISTRY["stim_response"], channels=[27], trials=5, baseline_s=0))
    log = [json.loads(line) for line in (Path(job.output_dir) / "audit.jsonl").read_text().splitlines()]
    safety = json.loads((Path(job.output_dir) / "manifest.json").read_text())["safety"]
    of = {k: [e for e in log if e["kind"] == k] for k in ("stim", "stim_delivered", "stim_failed")}
    outcomes = [e["stim_seq"] for e in of["stim_delivered"] + of["stim_failed"]]
    assert len(outcomes) == len(set(outcomes)) and set(outcomes) <= {e["seq"] for e in of["stim"]}
    assert len(of["stim"]) == len(outcomes) + safety["unconfirmed"] == 5
    assert set(terms()["concepts"]["admitted"]["one_of"]) == {"delivered", "failed", "unconfirmed"}


def test_the_page_an_identifier_leads_to_is_up_to_date_and_has_it():
    root = Path(__file__).resolve().parents[3]
    r = subprocess.run([sys.executable, root / "scripts/docs/gen_terms.py", "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    headings = {line[4:].lower() for line in (root / "docs/terms.md").read_text(encoding="utf-8").splitlines() if line.startswith("### ")}
    assert {address(i).partition("#")[2] for i in terms()["own"]} <= headings


def test_known_names_have_identifiers_of_their_field_and_lead_to_one_thing():
    for field in ("species", "cell_type"):
        names = [n.casefold() for k in terms()[field] for n in (k["name"], *k.get("also", []))]
        assert len(names) == len(set(names))
        for k in terms()[field]:
            assert parse_term(field, k["id"]) == parse_term(field, k["name"]) == {"name": k["name"], "id": k["id"]}


def test_every_mapped_field_exists_and_every_measured_one_is_mapped(tmp_path):
    """Both ways, so a field added to a result without a meaning fails here."""
    fields, units, own = terms()["fields"], terms()["units"], terms()["own"]
    schema = json.loads(RESULT_SCHEMA.read_text())["properties"]
    in_schema = {*schema, *(f"{k}.{s}" for k in ("safety", "culture") for s in schema[k]["properties"])}
    assert set(fields["manifest.json"]) <= in_schema
    r = LocalRunner(load_backend("sim"), str(tmp_path), device_options={"seed": 1})
    job = r.run_one(r.submit(REGISTRY["stim_response"], channels=[27], trials=2, baseline_s=0))
    audit = [json.loads(line) for line in (Path(job.output_dir) / "audit.jsonl").read_text().splitlines()]
    in_audit = {k for e in audit for k in e} | {"stim", "stim_delivered", "stim_failed", "deny"}
    assert set(fields["audit.jsonl"]) <= in_audit

    def measured(names):
        return {n for n in names if n.endswith(("_nc", "_ua", "_us", "_s"))}
    assert measured(in_schema) <= set(fields["manifest.json"]) and measured(in_audit) <= set(fields["audit.jsonl"])
    for f in (f for file in fields.values() for f in file.values()):
        assert f.get("unit", "s") in units
        assert not f.get("term", "").startswith("cellenv:") or f["term"] in own
        assert f.get("term", "cellenv:").startswith("cellenv:") or f["match"] in ("close", "related")


# ---------- in a run ----------

def test_the_charge_is_defined_as_it_is_recorded():
    """Both phases of a pulse count (SPEC section 2). A definition that says one is wrong by half."""
    guard = Guard(Policy(), "C", 1.0)
    guard.admit(0.0, [1, 2], Pulse(200, 1.5))
    [pulse] = [e for e in guard.audit.entries if e["kind"] == "stim"]
    assert pulse["charge_nc"] == 2 * pulse["amplitude_ua"] * pulse["width_us"] / 1000 * len(pulse["channels"])
    t = terms()
    assert "2 times amplitude times width times channels" in \
        t["own"][t["fields"]["audit.jsonl"]["charge_nc"]["term"]]["definition"]


def test_a_description_is_recorded_and_changes_nothing_else(tmp_path):
    got = []
    for name, info in (("without", None), ("with", {"species": "human", "cell_line": "KOLF2.1J"})):
        r = LocalRunner(load_backend("sim"), str(tmp_path / name), device_options={"seed": 1}, culture_id="C-1", culture_info=info)
        job = r.run_one(r.submit(REGISTRY["stim_response"], channels=[27], trials=3))
        assert job.state is JobState.COMPLETED
        out = Path(job.output_dir)
        man = json.loads((out / "manifest.json").read_text())
        got.append((job.summary, (out / "audit.jsonl").read_text(), man["safety"]))
        assert man.get("culture") == (info and {"id": "C-1", "species": HUMAN, "cell_line": {"name": "KOLF2.1J", "id": None}})
    assert got[0] == got[1]


def test_cli_records_and_shows_the_culture(tmp_path, capsys):
    argv = ["run", "stim_response", "-P", "channels=[27]", "-P", "trials=1", "-P", "baseline_s=0", "--out", str(tmp_path)]
    what = ["--species", "human", "--cell-line", "KOLF2.1J (CVCL_B5P3)", "--cell-type", "neuron"]
    assert main([*argv, *what]) == 2 and "--culture" in capsys.readouterr().err
    assert main([*argv, "--culture", "C-1", "--species", "CL:0000540"]) == 2 and "species" in capsys.readouterr().err
    assert main([*argv, "--culture", "C-1", *what, "--json"]) == 0
    out = json.loads(capsys.readouterr().out)["output"]
    assert set(json.loads((Path(out) / "manifest.json").read_text())["culture"]) == {"id", *CULTURE_FIELDS}
    assert main(["show", out]) == 0
    assert "C-1: Homo sapiens (NCBITaxon:9606), KOLF2.1J (RRID:CVCL_B5P3), neuron (CL:0000540)" in capsys.readouterr().out


def test_cli_lists_the_terms(capsys):
    assert main(["terms"]) == 0 and "NCBITaxon:9606" in capsys.readouterr().out
    assert main(["terms", "--json"]) == 0 and json.loads(capsys.readouterr().out) == terms()


def test_cli_explains_one_term(capsys):
    assert main(["terms", "safety.failed"]) == 0
    out = capsys.readouterr().out
    assert "cellenv:FailedPulse" in out and "safety.failed" in out and "delivered pulses" not in out
    assert main(["terms", "admitted", "--json"]) == 0 and json.loads(capsys.readouterr().out)["admitted"]["definition"]
    assert main(["terms", "nothing"]) == 2 and "known:" in capsys.readouterr().err
