"""An exported run says what the result says, in RO-Crate terms, and a package that was changed is not exported.
Whether the format itself is right is for the community's validator: `make crate-check`."""
import json
import zipfile
from pathlib import Path

import pytest

from cellenv import LocalRunner, Template, TemplateConfig
from cellenv.backends.sim import SimBackend
from cellenv.cli import main
from cellenv.crate import METADATA, PackageError, export_crate
from cellenv.templates import REGISTRY
from cellenv.terms import address


class Broken(Template):
    id, version = "broken", "1.0.0"

    class Config(TemplateConfig):
        pass

    def run(self, ctx):
        raise RuntimeError("the electrode came loose")


def run(tmp_path, template=REGISTRY["stim_response"], culture=None, **params):
    if template is REGISTRY["stim_response"]:
        params = {"channels": [27, 28], "trials": 2, **params}
    r = LocalRunner(SimBackend(), str(tmp_path / "runs"), culture_id="C-07", culture_info=culture)
    r.submit(template, **params)
    return Path(r.run_all()[0].output_dir)


def graph(crate: Path) -> dict:
    return {e["@id"]: e for e in json.loads((crate / METADATA).read_text(encoding="utf-8"))["@graph"]}


def refs(node):
    if isinstance(node, list):
        return [r for x in node for r in refs(x)]
    if isinstance(node, dict):
        return [node["@id"]] if set(node) == {"@id"} else [r for x in node.values() for r in refs(x)]
    return []


def snapshot(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_a_crate_holds_the_whole_package_and_says_what_ran(tmp_path):
    d = run(tmp_path)
    before = snapshot(d)
    g = graph(export_crate(d, tmp_path / "crate"))
    m = json.loads((d / "manifest.json").read_text())
    copied = snapshot(tmp_path / "crate")
    assert copied.pop(METADATA) and copied == before == snapshot(d)
    assert {p["@id"] for p in g["./"]["hasPart"]} == set(before)
    assert all(g[f["name"]]["sha256"] == f["sha256"] for f in m["files"])
    action = g[f"#run-{m['job_id']}"]
    assert action["actionStatus"].endswith("/CompletedActionStatus") and "error" not in action
    assert g["#param-trials"]["value"] == 2 and json.loads(g["#param-channels"]["value"]) == [27, 28]
    assert (g["#total_charge_nc"]["value"], g["#total_charge_nc"]["unitText"]) == (m["total_charge_nc"], "nC")
    assert g["#total_charge_nc"]["propertyID"] == "cellenv:AdmittedPulse" and g["#total_charge_nc"]["description"]
    assert address("cellenv:AdmittedPulse") in refs(g["./"]["mentions"])       # and the term itself is defined in the crate
    for value in (e for e in g.values() if str(e.get("propertyID", "")).startswith("cellenv:")):
        term = g[address(value["propertyID"])]
        assert (term["termCode"], term["description"]) == (value["propertyID"], value["description"])


def test_nothing_is_referred_to_that_is_not_described(tmp_path):
    d = run(tmp_path, culture={"species": "human", "cell_type": "our own neurons"})
    g = graph(export_crate(d, tmp_path / "c", "https://spdx.org/licenses/CC-BY-4.0", ["Ada Lovelace", "Grace Hopper"]))
    described = set(g) | {"https://w3id.org/ro/crate/1.3"}
    assert not {r for e in g.values() for r in refs(e)} - described


def test_a_simulated_run_says_so_first(tmp_path):
    g = graph(export_crate(run(tmp_path), tmp_path / "c"))
    assert g["./"]["description"].startswith("Simulated") and "simulated" in g["./"]["name"]
    assert g["#simulated"]["value"] is True


def test_a_failed_run_carries_its_error(tmp_path):
    g = graph(export_crate(run(tmp_path, Broken), tmp_path / "c"))
    action = next(e for e in g.values() if e["@type"] == "CreateAction")
    assert action["actionStatus"].endswith("/FailedActionStatus") and "the electrode came loose" in action["error"]


def test_the_culture_is_named_by_identifiers_that_resolve(tmp_path):
    d = run(tmp_path, culture={"species": "human", "cell_line": "KOLF2.1J (CVCL_B5P3)", "cell_type": "our own neurons"})
    g = graph(export_crate(d, tmp_path / "c"))
    assert g["./"]["about"] == {"@id": "#culture"}
    assert g["#culture"]["taxonomicRange"] == {"@id": "http://purl.obolibrary.org/obo/NCBITaxon_9606"}
    assert g["https://www.cellosaurus.org/CVCL_B5P3"]["termCode"] == "RRID:CVCL_B5P3"
    assert "termCode" not in g["#cell_type"] and g["#cell_type"]["name"] == "our own neurons"


def test_what_nobody_stated_is_not_made_up(tmp_path):
    d = run(tmp_path)
    g = graph(export_crate(d, tmp_path / "bare"))
    assert g["./"]["license"] == {"@id": "#no-licence"} and "author" not in g["./"] and "about" not in g["./"]
    assert not any("agent" in e for e in g.values())
    g = graph(export_crate(d, tmp_path / "full", "https://spdx.org/licenses/CC-BY-4.0", ["Ada (0000-0002-1825-0097)"]))
    assert g["./"]["license"] == {"@id": "https://spdx.org/licenses/CC-BY-4.0"}
    assert g[g["./"]["author"]["@id"]]["name"] == "Ada" and "https://orcid.org/0000-0002-1825-0097" in g
    assert not any("agent" in e for e in g.values())


@pytest.mark.parametrize("damage", ["edited", "missing", "audit", "outside", "link", "unfinished"])
def test_a_package_that_does_not_match_is_not_exported(tmp_path, damage):
    d = run(tmp_path)
    mf = d / "manifest.json"
    m = json.loads(mf.read_text())
    if damage == "edited":
        (d / "cellenv_result.json").write_text("{}")
    elif damage == "missing":
        (d / "events.jsonl").unlink()
    elif damage == "audit":                      # the chain and the file agree, the recorded head does not
        m["safety"]["audit_head"] = "0" * 64
        mf.write_text(json.dumps(m))
    elif damage == "outside":
        m["files"].append({"name": "../culture-charge.jsonl", "bytes": 0, "sha256": ""})
        mf.write_text(json.dumps(m))
    elif damage == "link":
        (tmp_path / "secret").write_bytes((d / "policy.json").read_bytes())
        (d / "policy.json").unlink()
        try:
            (d / "policy.json").symlink_to(tmp_path / "secret")
        except OSError:
            pytest.skip("no symbolic links here")
    else:
        mf.unlink()
    with pytest.raises(PackageError):
        export_crate(d, tmp_path / "out" / "c.zip")
    assert list((tmp_path / "out").iterdir()) == []


def test_nothing_is_overwritten(tmp_path):
    d = run(tmp_path)
    (tmp_path / "c.zip").write_text("mine")
    with pytest.raises(FileExistsError):
        export_crate(d, tmp_path / "c.zip")
    assert (tmp_path / "c.zip").read_text() == "mine"


def test_the_command(tmp_path, monkeypatch, capsys):
    d = run(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert main(["export", d.name.split("-")[-1], "--out", "runs"]) == 0
    out = capsys.readouterr()
    assert f"{d.name}.crate.zip" in out.out and "--license" in out.err
    assert METADATA in zipfile.ZipFile(f"{d.name}.crate.zip").namelist()
    assert main(["export", str(d)]) == 2                                    # it is there already
    assert main(["export", str(d), "-o", "x", "--license", "MIT"]) == 1     # not an address
    (d / "policy.json").write_text("{}")
    assert main(["export", str(d), "-o", "y"]) == 1 and "policy.json" in capsys.readouterr().err
    assert not Path("x").exists() and not Path("y").exists()


def test_a_run_whose_adapter_describes_itself_oddly_still_packages(tmp_path):
    """A package made to be shared has to be readable from whatever manifest an adapter left."""
    out = run(tmp_path)
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["device"] = "rig-7"                      # an adapter whose info() answers with a line of text
    (out / "manifest.json").write_text(json.dumps(manifest))

    nodes = graph(Path(export_crate(out, tmp_path / "crate")))

    assert nodes["#device"]["name"] == "unnamed device"
    assert "on None" in nodes["./"]["description"] or "ran the template" in nodes["./"]["description"]
