"""Every identifier in cellenv/terms.json exists in the ontology release the file names, under that name, and is
not obsolete there, a `broader` term is an ancestor there, what `said` quotes is the definition there word for word,
and each known cell line has the name and the species Cellosaurus gives it. Downloads those releases (about 20 MB),
so it is its own target: `make terms-check`."""
import os
import re
import sys
import urllib.error
import urllib.request

from cellenv.terms import terms


def fetch(url: str) -> str:
    """A download that stalls is dropped after 20 s and started again."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return r.read().decode()
        except OSError:
            if attempt == 3:
                raise
    raise AssertionError


def names(text: str) -> dict[str, str]:
    """id -> name of every current term, from an OBO file or from Turtle with rdfs:label."""
    if "[Term]" not in text:
        return {m[1]: m[2] for m in re.finditer(r'^\s*(\w+:\w+) (?:a|rdf:type) [^;]*;\s*rdfs:label "([^"]+)"@en', text, re.M)}
    out = {}
    for stanza in text.split("\n[")[1:]:
        ident, name = re.search(r"^id: (\S+)", stanza, re.M), re.search(r"^name: (.+)", stanza, re.M)
        if stanza.startswith("Term]") and ident and name and "\nis_obsolete: true" not in stanza:
            out[ident[1]] = name[1].strip()
    return out


def definitions(text: str) -> dict[str, str]:
    """id -> the definition as the ontology words it, from an OBO file or from Turtle with skos:definition."""
    out = {}
    if "[Term]" not in text:
        for block in re.split(r"\n\s*\n", text):
            ident, said = re.match(r"\s*(\w+:\w+) a ", block), re.search(r'skos:definition "((?:[^"\\]|\\.)*)"@en', block)
            if ident and said:
                out[ident[1]] = re.sub(r"\\(.)", r"\1", said[1])
        return out
    for stanza in text.split("\n[")[1:]:
        ident, said = re.search(r"^id: (\S+)", stanza, re.M), re.search(r'^def: "((?:[^"\\]|\\.)*)"', stanza, re.M)
        if stanza.startswith("Term]") and ident and said:
            out[ident[1]] = re.sub(r"\\(.)", r"\1", said[1])
    return out


def parents(text: str) -> dict[str, list[str]]:
    """id -> the terms an OBO file says it is a kind of."""
    out = {}
    for stanza in text.split("\n[")[1:]:
        if stanza.startswith("Term]") and (ident := re.search(r"^id: (\S+)", stanza, re.M)):
            out[ident[1]] = re.findall(r"^is_a: (\S+)", stanza, re.M)
    return out


def is_kind_of(ident: str, broader: str, up: dict[str, list[str]]) -> bool:
    seen, todo = set(), [ident]
    while todo:
        for p in up.get(todo.pop(), []):
            if p == broader:
                return True
            if p not in seen:
                seen.add(p)
                todo.append(p)
    return False


def check_line(line: dict) -> str | None:
    """Cellosaurus has no pinned release to download, so this asks for the entry as it is now."""
    accession = line["id"].removeprefix("RRID:")
    entry = fetch(f"https://www.cellosaurus.org/{accession}.txt")
    name, taxa = re.search(r"^ID\s+(.+)", entry, re.M), re.findall(r"^OX\s+NCBI_TaxID=(\d+)", entry, re.M)
    if not name or not taxa:
        return f"{line['id']}: could not read its Cellosaurus entry"
    if name[1].strip() != line["name"] or [f"NCBITaxon:{x}" for x in taxa] != [line["species"]]:
        return f"{line['id']}: {line['name']!r}, {line['species']} here and {name[1].strip()!r}, taxon {', '.join(taxa)} there"
    return None


def used(node) -> list[tuple[str, str]]:
    """Every (id, name) pair in the file, wherever it is."""
    if isinstance(node, list):
        return [p for x in node for p in used(x)]
    if not isinstance(node, dict):
        return []
    ident = node.get("id") or node.get("term")
    here = [(ident, node["name"])] if isinstance(ident, str) and "name" in node else []
    return here + [p for x in node.values() for p in used(x)]


def check_lines(lines: list[dict]) -> tuple[list[str], str | None]:
    """What is wrong with the known cell lines, and why the rest was not checked. A site that cannot be reached says
    nothing about terms.json, so it is reported and does not fail the check; an entry that is gone does."""
    bad = []
    for n, line in enumerate(lines):
        try:
            problem = check_line(line)
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (404, 410):
                problem = f"{line['id']}: Cellosaurus has no such entry"
            else:
                return bad, f"{len(lines) - n} of {len(lines)} cell lines not checked, Cellosaurus cannot be reached: {e}"
        if problem:
            bad.append(problem)
    return bad, None


def main() -> int:
    t, bad = terms(), []
    known: dict[str, str] = {}
    said: dict[str, str] = {}
    up: dict[str, list[str]] = {}
    covered = set()
    for key, src in t["sources"].items():
        text = fetch(src["url"])
        if "data-version:" in text and src["version"] not in re.search(r"^data-version: (.+)", text, re.M)[1]:
            bad.append(f"{key}: the file is not release {src['version']}")
        up |= parents(text)
        known |= {i: n for i, n in names(text).items() if i.split(":")[0] in src["covers"]}
        said |= {i: d for i, d in definitions(text).items() if i.split(":")[0] in src["covers"]}
        covered |= set(src["covers"])
    pairs = sorted(set(used({k: v for k, v in t.items() if k not in ("sources", "known_lines")})))
    for ident, name in pairs:
        if ident.split(":")[0] not in covered:
            bad.append(f"{ident}: no source covers it")
        elif known.get(ident) != name:
            bad.append(f"{ident}: called {name!r} here and {known.get(ident)!r} there")
    bad += [f"{i}: not the definition it has there" for i, d in t["said"].items() if said.get(i) != d]
    bad += [f"{k['id']}: {k['broader']} is not above it" for k in t["cell_type"]
            if "broader" in k and not is_kind_of(k["id"], k["broader"], up)]
    wrong, unchecked = check_lines(t["known_lines"])
    bad += wrong
    if unchecked:
        print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "warning: ") + unchecked)
    lines = "" if unchecked else f" and {len(t['known_lines'])} cell lines match Cellosaurus,"
    print("\n".join(bad) or f"terms: {len(pairs)} identifiers{lines or ' match'} " + ", ".join(f"{k} {s['version']}" for k, s in t["sources"].items()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
