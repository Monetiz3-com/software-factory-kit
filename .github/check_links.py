"""Every link and picture in the documents that names a file of this repository must exist,
and so must the heading it points to. Links to other sites are not opened."""

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]*`", re.M | re.S)


def headings(path):
    """The names GitHub gives to the headings of a file, for links such as `page.md#name`."""
    names, seen = set(), {}
    text = re.sub(r"^(```|~~~).*?^\1", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
    for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", text, re.M):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        name = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = seen.get(name, 0)
        seen[name] = count + 1
        names.add(f"{name}-{count}" if count else name)
    return names


def broken(root):
    for page in sorted(root.rglob("*.md")):
        if ".git" in page.relative_to(root).parts:
            continue
        for link in LINK.findall(CODE.sub("", page.read_text(encoding="utf-8"))):
            if re.match(r"[a-z][a-z0-9+.-]*:|//", link, re.I):
                continue
            name, _, part = unquote(link).partition("#")
            target = (root / name[1:] if name.startswith("/") else page.parent / name) if name else page
            if not target.exists():
                yield f"{page.relative_to(root)}: {link}: no such file"
            elif part and target.suffix == ".md" and part.lower() not in headings(target):
                yield f"{page.relative_to(root)}: {link}: no such heading"


if __name__ == "__main__":
    found = list(broken(ROOT))
    print("\n".join(found) or "every link leads somewhere")
    sys.exit(bool(found))
