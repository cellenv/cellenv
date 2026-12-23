"""What a culture is and what a field means: looked up, recorded, and kept out of every safety decision."""
import json
from pathlib import Path

import pytest

from cellenv import JobState, LocalRunner, load_backend
from cellenv.cli import main
from cellenv.envelope import Guard, Policy, Pulse
from cellenv.templates import REGISTRY
from cellenv.terms import CULTURE_FIELDS, describe_culture, parse_term, terms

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


# ---------- the vocabulary ----------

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
