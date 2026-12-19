"""The frozen surface is part of the build, not a document someone remembers to read.

scripts/check_contracts.py is the gate; these tests keep the gate honest, because a check that cannot fail
is worse than no check at all -- it reads as a promise that nothing is behind.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "check_contracts.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=ROOT)


def test_the_recorded_surface_still_holds():
    r = run()
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_removed_reason_code_is_caught(monkeypatch):
    """The codes are what a gateway or UI switches on, so losing one breaks callers silently."""
    import cellenv_envelope.decision as d
    monkeypatch.setattr(d, "CODES", tuple(c for c in d.CODES if c != "RATE"))
    sys.modules.pop("scripts.check_contracts", None)
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import importlib

        import check_contracts
        importlib.reload(check_contracts)
        surface = check_contracts.surface()
        assert "RATE" not in surface["codes"]
        breaking, added = [], []
        import json
        baseline = json.loads((ROOT / "contracts" / "v1.json").read_text())["surface"]
        check_contracts._compare(baseline, surface, "", breaking, added)
        assert any("RATE" in b for b in breaking), breaking
    finally:
        sys.path.remove(str(ROOT / "scripts"))


def test_every_public_module_in_the_list_imports():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import importlib

        import check_contracts
        for name in check_contracts.PUBLIC_MODULES:
            importlib.import_module(name)
    finally:
        sys.path.remove(str(ROOT / "scripts"))
