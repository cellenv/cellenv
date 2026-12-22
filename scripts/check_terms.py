"""Every identifier in cellenv/terms.json exists in the ontology release the file names, under that name, and is
not obsolete there. Downloads those releases (about 20 MB), so it is its own target: `make terms-check`."""
import re
import sys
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
        return {m[1]: m[2] for m in re.finditer(r'^(\w+:\w+) a [^;]*;\s*rdfs:label "([^"]+)"@en', text, re.M)}
    out = {}
    for stanza in text.split("\n[")[1:]:
        ident, name = re.search(r"^id: (\S+)", stanza, re.M), re.search(r"^name: (.+)", stanza, re.M)
        if stanza.startswith("Term]") and ident and name and "\nis_obsolete: true" not in stanza:
            out[ident[1]] = name[1].strip()
    return out


def used(node) -> list[tuple[str, str]]:
    """Every (id, name) pair in the file, wherever it is."""
    if isinstance(node, list):
        return [p for x in node for p in used(x)]
    if not isinstance(node, dict):
        return []
    ident = node.get("id") or node.get("term")
    here = [(ident, node["name"])] if ident and "name" in node else []
    return here + [p for x in node.values() for p in used(x)]


def main() -> int:
    t, bad = terms(), []
    known: dict[str, str] = {}
    covered = set()
    for key, src in t["sources"].items():
        text = fetch(src["url"])
        if "data-version:" in text and src["version"] not in re.search(r"^data-version: (.+)", text, re.M)[1]:
            bad.append(f"{key}: the file is not release {src['version']}")
        known |= {i: n for i, n in names(text).items() if i.split(":")[0] in src["covers"]}
        covered |= set(src["covers"])
    pairs = sorted(set(used({k: v for k, v in t.items() if k != "sources"})))
    for ident, name in pairs:
        if ident.split(":")[0] not in covered:
            bad.append(f"{ident}: no source covers it")
        elif known.get(ident) != name:
            bad.append(f"{ident}: called {name!r} here and {known.get(ident)!r} there")
    print("\n".join(bad) or f"terms: {len(pairs)} identifiers match " + ", ".join(f"{k} {s['version']}" for k, s in t["sources"].items()))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
