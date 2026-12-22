"""What the records mean, in terms other people's software already knows.

`terms.json` holds three things: names for common species and cell types with their identifiers in public
ontologies, what each measured field of a result is and its unit, and definitions of the few ideas no ontology
has a term for (an admitted pulse, a denied one). `make terms-check` compares it with the ontology releases it
names.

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
    """The description a result carries: the fields that were given, each as `parse_term` returns it."""
    given = {"species": species, "cell_line": cell_line, "cell_type": cell_type}
    return {k: parse_term(k, v) for k, v in given.items() if v not in (None, "")} or None


def label(term: dict) -> str:
    """A term for people to read."""
    return f"{term['name']} ({term['id']})" if term.get("name") and term.get("id") else term.get("name") or term["id"]
