"""Print the CHANGELOG.md section for a version (used as the GitHub Release body).

    python scripts/release_notes.py 0.1.0
"""
import re
import sys
from pathlib import Path

version = sys.argv[1].removeprefix("v")
text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text()
sections = re.split(r"^## ", text, flags=re.M)
for s in sections[1:]:
    head = s.splitlines()[0]
    if re.match(rf"\[?{re.escape(version)}\]?(\s|$)", head):
        print(s.split("\n", 1)[1].strip())
        break
else:
    sys.exit(f"release_notes: no '## [{version}]' section in CHANGELOG.md")
print("\nInstall: `pip install cellenv` · Docs: https://github.com/cellenv/cellenv#readme")
