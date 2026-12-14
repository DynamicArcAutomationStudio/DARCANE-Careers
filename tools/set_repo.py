"""Fill in the GitHub address (owner/name) everywhere it is needed, before the first push.

    python tools/set_repo.py yourname/jobhunt
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "__GITHUB_REPO__"
SKIP = {".git", "build", "dist", "__pycache__"}

if len(sys.argv) != 2 or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", sys.argv[1]):
    sys.exit(__doc__)
changed = 0
for path in ROOT.rglob("*"):
    if path.is_file() and not SKIP & set(path.relative_to(ROOT).parts) and path.suffix in {
            ".md", ".yml", ".yaml", ".ps1", ".sh", ".iss", ".py", ".txt", ".cmd"} and path.name != "set_repo.py":
        text = path.read_text(encoding="utf-8")
        if PLACEHOLDER in text:
            path.write_text(text.replace(PLACEHOLDER, sys.argv[1]), encoding="utf-8")
            changed += 1
            print("updated", path.relative_to(ROOT))
print(f"{changed} file(s) updated")
