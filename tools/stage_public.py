"""Copy allow-listed repository files into a fresh staging directory for owner review.

Staging never publishes anything. It refuses to write into an existing directory, skips git
internals, reports every tracked-looking file that the allowlist does not cover, and writes
a SHA-256 manifest so the reviewed contents can be compared with whatever is released later.

The manifest is written beside the staged tree, as ``OUTPUT_DIR.sha256``, never inside it:
the staged tree holds exactly the allow-listed files, so it passes the same checks as a fresh
checkout (``tests/repo/test_privacy.py`` refuses any file that is not on the allowlist).

    python3 tools/stage_public.py OUTPUT_DIR
"""
import fnmatch
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", "staging", "private", ".venv"}


def load_patterns(root=ROOT):
    with open(os.path.join(root, "publish-allowlist.txt"), encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip() and not line.startswith("#")]


def matches(path, patterns):
    for pattern in patterns:
        if fnmatch.fnmatchcase(path, pattern):
            return True
        if "/**/" in pattern and fnmatch.fnmatchcase(path, pattern.replace("/**/", "/")):
            return True
    return False


def repository_files(root=ROOT):
    for directory, subdirs, files in os.walk(root):
        subdirs[:] = sorted(d for d in subdirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name == ".DS_Store" or name.endswith(".pyc"):
                continue
            yield os.path.relpath(os.path.join(directory, name), root).replace(os.sep, "/")


def classify(root=ROOT):
    patterns = load_patterns(root)
    allowed, refused = [], []
    for path in repository_files(root):
        (allowed if matches(path, patterns) else refused).append(path)
    return allowed, refused


def manifest_path(out):
    """Where the SHA-256 manifest of a staged tree ``out`` is written: beside it, not inside it."""
    return os.path.normpath(out) + ".sha256"


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    out = os.path.abspath(argv[0])
    manifest = manifest_path(out)
    if os.path.exists(out):
        print("refusing to reuse existing directory: %s" % out, file=sys.stderr)
        return 2
    if os.path.exists(manifest):
        print("refusing to overwrite existing manifest: %s" % manifest, file=sys.stderr)
        return 2
    if out == ROOT or out.startswith(ROOT + os.sep):
        print("staging directory must be outside the repository", file=sys.stderr)
        return 2
    allowed, refused = classify()
    lines = []
    for path in allowed:
        target = os.path.join(out, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, path), target)
        with open(target, "rb") as handle:
            lines.append("%s  %s" % (hashlib.sha256(handle.read()).hexdigest(), path))
    with open(manifest, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("staged %d files; %d not on the allowlist; manifest beside the tree: %s"
          % (len(allowed), len(refused), os.path.basename(manifest)))
    for path in refused:
        print("  not staged: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
