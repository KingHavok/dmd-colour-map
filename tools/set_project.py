"""Give the project its public name and address, everywhere they are written, and make the page and the maps anew.

    python3 tools/set_project.py NAME [LINK [PAGE]]

LINK is the address of the project, PAGE that of the page online. What is left out stays as it is. All can be changed again later in the same way. Notes that other people have pasted elsewhere cannot, so choose with care.
"""
import glob
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from wpcmask import project  # noqa: E402

FILES = ("README.md", "LICENSING.md", "LICENSE-CODE", "CONTRIBUTING.md", "AGENTS.md", "contributed/README.md", "maps/*.md", "docs/*.md", ".github/ISSUE_TEMPLATE/*.yml",
         "site/home.template.html", "site/start.html", "site/names.template.html", "site/template.html", "site/llms.template.txt", "src/wpcmask/project.py")
KEPT = ("docs/decision-log.md",)       # a dated record: it keeps the name and address of its day


def files(root):
    """The paths in ``FILES``. The rest that shows the name is made from these."""
    out = sorted({os.path.relpath(p, root).replace(os.sep, "/") for pattern in FILES for p in glob.glob(os.path.join(root, *pattern.split("/")))} - set(KEPT))
    missing = [p for p in FILES if "*" not in p and p not in out]
    if missing:
        raise ValueError("not there: %s" % ", ".join(missing))
    return out


def written(path, values):
    """How the name and the addresses stand in a file: a page has ``&amp;`` for ``&``."""
    return [html.escape(v) for v in values] if path.endswith(".html") else list(values)


def swap(root, old, new):
    """Write the new name and addresses over the old ones. ``old`` and ``new``: ``(name, address, address of the page)``."""
    texts = {}
    for path in files(root):
        with open(os.path.join(root, path), encoding="utf-8") as f:
            text = f.read()
        for j, value in sorted(enumerate(written(path, old)), key=lambda x: -len(x[1])):   # by way of stand-ins, the longer first: an address often holds the name
            text = text.replace(value, "\0%d\0" % j)
        for j, value in enumerate(written(path, new)):
            text = text.replace("\0%d\0" % j, value)
        texts[path] = text
    for path, text in texts.items():
        with open(os.path.join(root, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def taken(root, old, new):
    """The files that hold a new name or address in their own words: the next change would swap those words too."""
    out = []
    for path in files(root):
        with open(os.path.join(root, path), encoding="utf-8") as f:
            text = f.read()
        for value in sorted(written(path, old), key=len, reverse=True):
            text = text.replace(value, "\0")
        if any(value in text for value in written(path, new)):
            out.append(path)
    return out


def main(argv):
    if len(argv) not in (1, 2, 3):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    old = project.NAME, project.LINK, project.PAGE
    name, link, page = new = tuple(argv) + old[len(argv):]
    if not re.match(r"[^\W_](?:[\w .'&+-]*[^\W_])?\Z", name) or "  " in name:
        print("the name may have letters, digits, spaces and . ' & + -", file=sys.stderr)
        return 2
    if not all(re.match(r"https://[a-z0-9.-]+\.[a-z]+(?:/[\w./~-]*)?\Z", x) for x in argv[1:]):
        print("the address must be a plain one that begins with https://", file=sys.stderr)
        return 2
    used = taken(ROOT, old, new)
    if used:
        print("this name or address is also an ordinary word in %s, and changing it later would spoil the text there: choose another" % ", ".join(used), file=sys.stderr)
        return 2
    swap(ROOT, old, new)
    project.NAME, project.LINK, project.PAGE = new
    project.CREDIT = project.credit(name, link)
    if link != old[1] and page == old[2]:
        print("the address of the page online is still %s: if it has moved too, run this again with NAME LINK PAGE" % page, file=sys.stderr)
    import build_site
    return build_site.main([])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
