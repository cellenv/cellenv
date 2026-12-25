"""What the records mean, in terms other people's software already knows.

`terms.json` holds names for common species and cell types with their identifiers in public ontologies, what each
measured field of a result is and its unit, definitions of the few ideas no ontology has a term for (an admitted
pulse, a denied one), and how the ideas a run is described with relate to each other (`concepts`, `relations`).
`make terms-check` compares it with the ontology releases it names. docs/terms.md is written from it.

This describes a run and never decides one. The guard does not see any of it: an ontology treats what it was
not told as unknown, and a safety check has to treat it as a reason to refuse."""
from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path

# field -> (how its identifier looks, an example for the error message)
_IDS = {
    "species": (re.compile(r"NCBITaxon:[1-9][0-9]*"), "NCBITaxon:9606"),
    "cell_line": (re.compile(r"RRID:CVCL_[0-9A-Z]{4}"), "RRID:CVCL_B5P3"),
    "cell_type": (re.compile(r"CL:[0-9]{7}"), "CL:0000540"),
}
CULTURE_FIELDS = tuple(_IDS)
_LOOKS_LIKE_ID = re.compile(r"[A-Za-z]+:\S+|CVCL_\S*")
_NAME_AND_ID = re.compile(r"(.+?)\s*\(([^()]+)\)")
_MAX = 200


@cache
def terms() -> dict:
    return json.loads(Path(__file__).with_name("terms.json").read_text(encoding="utf-8"))


def parse_term(field: str, value: str | dict) -> dict:
    """`{"name", "id"}` for what a person typed: a name ("mouse"), an identifier ("NCBITaxon:10090"), or both
    ("KOLF2.1J (RRID:CVCL_B5P3)"). A name nothing is known about is kept with no identifier, because a lab's own
    cell line has none; an identifier of the wrong kind raises ValueError."""
    if isinstance(value, dict):
        name, ident = value.get("name"), value.get("id")
        if set(value) - {"name", "id"} or not all(v is None or isinstance(v, str) for v in (name, ident)):
            raise ValueError(f"{field}: expected a name and an id, both text")
        name, ident = (name or "").strip() or None, (ident or "").strip() or None
    else:
        text = str(value).strip()
        both = _NAME_AND_ID.fullmatch(text)
        if both and _LOOKS_LIKE_ID.fullmatch(both[2].strip()):
            name, ident = both[1], both[2].strip()
        elif _LOOKS_LIKE_ID.fullmatch(text):
            name, ident = None, text
        else:
            name, ident = text or None, None
    if not (name or ident):
        raise ValueError(f"{field}: empty")
    if len(name or "") > _MAX or not (name or "").isprintable():
        raise ValueError(f"{field}: a name is one line of at most {_MAX} characters")
    if ident is not None:
        if ident.startswith("CVCL_"):
            ident = "RRID:" + ident
        pattern, example = _IDS[field]
        if not pattern.fullmatch(ident):
            raise ValueError(f"{field}: {ident!r} is not an identifier for this field (example: {example})")
    if isinstance(value, dict) and name and ident:
        return {"name": name, "id": ident}      # already looked up once, by whoever recorded it
    known = terms().get(field, [])
    by_name = next((k for k in known if name and name.casefold() in
                    [n.casefold() for n in (k["name"], *k.get("also", []))]), None)
    if by_name:
        if ident not in (None, by_name["id"]):
            raise ValueError(f"{field}: {name!r} is {by_name['id']}, not {ident}")
        return {"name": by_name["name"], "id": by_name["id"]}
    if name is None:
        name = next((k["name"] for k in known if k["id"] == ident), None)
    return {"name": name, "id": ident}


def describe_culture(species=None, cell_line=None, cell_type=None) -> dict | None:
    """The description a result carries: the fields that were given, each as `parse_term` returns it. A species
    typed with a cell line that is known to come from another one raises ValueError."""
    given = {k: v for k, v in (("species", species), ("cell_line", cell_line), ("cell_type", cell_type)) if v not in (None, "")}
    out = {k: parse_term(k, v) for k, v in given.items()}
    # Only while someone is typing it. A description already on record is passed on as it is, so that a line
    # added to terms.json later cannot stop a run or take the description out of its result.
    if any(isinstance(v, str) for v in given.values()):
        _same_species(out)
    return out or None


def _same_species(d: dict) -> None:
    stated, line = d.get("species", {}).get("id"), d.get("cell_line", {}).get("id")
    known = next((k for k in terms()["known_lines"] if k["id"] == line), None)
    if known and stated not in (None, known["species"]):
        origin = parse_term("species", known["species"])
        raise ValueError(f"cell_line: {known['name']} ({line}) comes from {label(origin)}, not {label(d['species'])}")


def address(ident: str) -> str:
    """Where an identifier used here can be read about."""
    prefix, _, local = ident.partition(":")
    return terms()["prefixes"][prefix] + (local.lower() if prefix == "cellenv" else local)


def definition(concept: str) -> str:
    """What one of `terms()["concepts"]` means."""
    c = terms()["concepts"][concept]
    return c.get("definition") or terms()["own"][c["term"]["id"]]["definition"]


def find(text: str) -> list[str]:
    """The concepts `text` names: by their key, name, identifier, or a field of a result that holds them."""
    want, out = text.strip().casefold(), []
    for key, c in terms()["concepts"].items():
        fields = [f.split("/", 1)[1] for f in c["fields"]]
        ident = c.get("term", {}).get("id", "")
        names = [key, c["name"], ident, ident.partition(":")[2], *fields, *(f.rpartition(".")[2] for f in fields)]
        if want and want in (n.casefold() for n in names):
            out.append(key)
    return out


def label(term: dict) -> str:
    """A term for people to read."""
    return f"{term['name']} ({term['id']})" if term.get("name") and term.get("id") else term.get("name") or term["id"]
