"""Write docs/terms.md from cellenv/terms.json: uv run python scripts/docs/gen_terms.py [--check]

The page is where a `cellenv:` identifier in an exported run leads (`cellenv.terms.address`), so it is kept in the
repository, where GitHub shows it with its diagrams, and a heading must not be renamed once a release has used it."""
import sys
from pathlib import Path

from cellenv.terms import address, definition, terms

PAGE = Path(__file__).resolve().parents[2] / "docs" / "terms.md"


def link(ident: str) -> str:
    return f"[{ident}]({'#' + ident.partition(':')[2].lower() if ident.startswith('cellenv:') else address(ident)})"


def page() -> str:
    t = terms()
    concepts, own = t["concepts"], t["own"]
    out = ["# What the records mean", "",
           "<!-- Written by scripts/docs/gen_terms.py from cellenv/terms.json. Do not edit by hand. -->", "",
           "The words a run is described with, how they relate, and which public vocabulary each one matches. The console",
           "shows the same map with the values of a run on it (**Ontology** page), and `cellenv terms <name>` explains one of them.",
           "None of it reaches the guard: see [Concepts](concepts.md#what-a-culture-is-and-what-a-field-means).", "",
           "## A run and what it is related to", "", "```mermaid", "flowchart LR"]
    pulses = [k for k, c in concepts.items() if "one_of" in c]
    shown = [r for r in t["relations"] if r["from"] not in pulses]
    for k in dict.fromkeys(x for r in shown for x in (r["from"], r["to"])):
        out.append(f'  {k}["{concepts[k]["name"]}"]')
    out += [f"  {r['from']} -- {r['name']} --> {r['to']}" for r in shown]
    out += ["```", "", "## What becomes of a requested pulse", "",
            "Every pulse in a column is exactly one of those it points to, so the counts add up.", "", "```mermaid", "flowchart LR"]
    for k in dict.fromkeys(x for p in pulses for x in (p, *concepts[p]["one_of"])):
        out.append(f'  {k}["{concepts[k]["name"]}"]')
    out += [f"  {p} --> {x}" for p in pulses for x in concepts[p]["one_of"]]
    out += ["```", "", "## The words", "", "| Word | Meaning | Matches | In a result |", "| --- | --- | --- | --- |"]
    for k, c in concepts.items():
        term = c.get("term")
        matches = f"identifiers from {c['vocabulary']}" if term is None else \
            f"{term['match']} to {term['name']}, {link(term['id'])}" if "match" in term else link(term["id"])
        fields = ", ".join(f"`{f.split('/', 1)[1]}`" for f in c["fields"])
        out.append(f"| {c['name']} | {definition(k)} | {matches} | {fields} |")
    out += ["", "A *close* match means nearly the same thing. A *related* one is a neighbouring idea, not the same.", "",
            "## Defined by Cellenv", "", "No ontology Cellenv uses has a term for these.", ""]
    for ident, term in own.items():
        out += [f"### {ident.partition(':')[2]}", "", f"`{ident}`: {term['definition']}"
                + (f" Broader: {term['broader']['name']}, {link(term['broader']['id'])}." if "broader" in term else ""), ""]
    out += ["## Cell types known by name", "", "Indented under what each is a kind of, in the Cell Ontology.", ""]

    def tree(parent: str | None, depth: int) -> None:
        for k in t["cell_type"]:
            if k.get("broader") == parent:
                out.append(f"{'    ' * depth}- {k['name']}, {link(k['id'])}")
                tree(k["id"], depth + 1)
    tree(None, 0)
    species = {k["id"]: k["name"] for k in t["species"]}
    out += ["", "## Species and cell lines", "",
            "A species that disagrees with one of these lines is refused. Any other line is kept as typed.", "",
            "| Cell line | Also called | Identifier | Species |", "| --- | --- | --- | --- |"]
    out += [f"| {k['name']} | {', '.join(k.get('also', []))} | {link(k['id'])} | {species[k['species']]}, {link(k['species'])} |"
            for k in t["known_lines"]]
    return "\n".join(out) + "\n"


def main() -> int:
    text = page()
    if "--check" in sys.argv:
        if not PAGE.is_file() or PAGE.read_text(encoding="utf-8") != text:
            print("docs/terms.md is not what terms.json says: run `uv run python scripts/docs/gen_terms.py`")
            return 1
        return 0
    PAGE.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
