"""Repository hygiene checks: the public tree must never carry private material.

These checks look for the patterns a leak would most likely take, in listed forms only. They do not
replace the owner's review of staged files, generated pages, archives, commit history and build logs.
With ``WPC_PRIVATE_ROOT`` set, never run them with ``--locals``, ``-l`` or ``--showlocals``: those print
the local variables of failing frames, which can hold private values.

``RepositoryHygiene`` always runs. Every public file must be on the allowlist, strict UTF-8 without
NUL bytes (so no content check is blinded by another encoding), and no file or folder may be a
symbolic link (a link would commit its target path). It fails on forbidden file types, large files,
display-dump rows (128 or more digits in a row, in any setting; a 0-9 column ruler is not a row) and
local paths in a file's path or text, also URL-decoded and in any case: the home folder (unless it is
the file-system root or three characters or fewer), paths written from the tilde or the HOME variable,
users-folder paths, common local roots, and, when ``WPC_PRIVATE_ROOT`` is set, the account name as a whole
word (at least four characters, and not a generic container account) and the private root's folder name
(at least four characters, and not one of ``PUBLIC_NAMES``).

``PrivateRootComplete`` runs when ``WPC_PRIVATE_ROOT`` is set, even to an empty value, and fails, rather
than letting the private checks below skip, if the root is missing or holds no file of a required kind
(import manifests and sidecars, ``REQUIRED_GLOBS``, the phrase list). It cannot tell that one batch's
records are missing while others remain.

``PrivateEvidenceNames`` runs when ``WPC_PRIVATE_ROOT`` points at the private evidence root. It reads
the import manifests there (``imports/*.manifest.jsonl``, ``imports/*.sha256``) and fails if a public
file repeats a SHA-256 digest of an imported file, or names a folder of an imported tree. Names are
matched in any case; plain words are matched only in code or path form, and ``PUBLIC_NAMES`` (the
private root's layout names and the scenario classes public reports repeat) and ROM set names are left
out. It checks each public file's path as well as its text.

``PrivateRecordDigests`` runs when ``WPC_PRIVATE_ROOT`` also holds this project's own run batches.
Its private digests are:

- every SHA-256 value written in this project's own records (``RECORD_GLOBS``: plans, indexes, run
  records, correction and observation records, split manifests and their sidecars, program-image
  manifests in the private ``roms*`` folders, and private reports in Markdown or JSON at most one folder
  below ``reports/``), and the digest of each of those files itself. It reads these metadata files
  only, never a capture file, and fails if a folder under the record bases cannot be listed or searched. Not
  covered: runs without a plan (such as equivalence runs), and the private ``scratch/``,
  ``capture-build/``, ``upstream/`` and ``redaction/`` folders and reports more than one folder deep;
- the digests of imported files (as above);
- the digest of every file under the private root's ``tools/`` folder (hashed whole, so a tool's
  content is read). The check fails if that folder is absent, empty, holds a linked folder or holds
  anything it cannot read.

It fails if a public file's path or text repeats one of these digests whole, as a fragment of 12 or
more hex characters, or as an 8-character prefix (at the start of any hex run, such as a shortened
digest), or as an 8-character suffix (a hex run of 8 to 11 characters); hex written in colon-separated
pairs is read without its colons. It also fails if a public file is byte-identical to a file with one
of these digests. The digest of the empty file is never counted.

One narrow exemption applies to record digests only. Records pin public files by design: the
pipeline's source (``wpcmask/<path>`` keys under ``PIN_CONTAINERS``) and the catalogue's
``catalogue/romsets.json`` (a ``file`` field naming it beside its ``sha256``). Such a digest is
exempt only while the public file at a path that pins it has exactly that digest
(``exempt_public_pins``). Every public file carrying an exempt digest must itself be pinned to it, so
the same content under another public path fails. The empty file's digest is never exempt.

``PrivateRedactionPhrases`` runs when ``WPC_PRIVATE_ROOT`` holds ``PHRASE_LIST``: case-insensitive
patterns for display text the redaction rules forbid, kept private so this public file does not
repeat them. Each public file's relative path and text are matched both as written and normalised
(``normalise``). A line may except one public file for one pattern at an exact count of matches until
resolved: more matches fail as a leak, fewer as a stale exception. With ``WPC_RELEASE_CHECK=1`` every
exception is ignored, so a release check fails while any excepted file remains.

Failures name public files as they are (a public path can itself be the leak), counts and labels.
Private files are named only by their top folder and a short hash of their relative path (``label``),
since a run ID or tool file name can carry a private token. A private file that cannot be read or
parsed, and a phrase-list line that does not compile, fail without printing their content.
"""
import hashlib
import getpass
import glob
import html
import json
import os
import re
import sys
import unicodedata
import unittest
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stage_public  # noqa: E402

FORBIDDEN_SUFFIXES = (".zip", ".rom", ".bin", ".nv", ".nvram", ".pal", ".fsq", ".pac", ".vni",
                      ".npy", ".raw", ".dmddump", ".cfg", ".dylib", ".so", ".exe", ".png", ".jpg",
                      ".gif", ".bmp")
MAX_BYTES = 2 * 1024 * 1024
# A row of display levels, as written by a display dump: 128 or more digits in a row, in any setting
# (a bare line, a quoted string, a bytes literal, a JSON value). Real rows use levels 0-3, so a column
# ruler made of the repeating digits 0-9 is not a row.
DIGIT_RUN = re.compile(r"(?<![0-9])[0-9]{128,}(?![0-9])")
GENERIC_ACCOUNTS = {"root", "admin", "user", "users", "ubuntu", "runner", "node", "test", "build", "circleci",
                    "jenkins", "vscode", "codespace", "docker", "travis", "gitlab"}


def dump_rows(text):
    """Digit runs of 128 or more that are not a 0-9 column ruler."""
    return [m.group(0) for m in DIGIT_RUN.finditer(text)
            if m.group(0) not in "0123456789" * (len(m.group(0)) // 10 + 2)]


def text_of(path):
    with open(os.path.join(ROOT, path), "rb") as handle:
        return handle.read().decode("utf-8", errors="replace")


class RepositoryHygiene(unittest.TestCase):
    def setUp(self):
        self.files = list(stage_public.repository_files(ROOT))

    def test_every_file_is_on_the_allowlist(self):
        _, refused = stage_public.classify(ROOT)
        self.assertEqual(refused, [], "files outside publish-allowlist.txt")

    def test_no_forbidden_file_types(self):
        bad = [p for p in self.files if p.lower().endswith(FORBIDDEN_SUFFIXES)]
        self.assertEqual(bad, [])

    def test_no_large_files(self):
        big = [p for p in self.files if os.path.getsize(os.path.join(ROOT, p)) > MAX_BYTES]
        self.assertEqual(big, [])

    def test_text_files_are_strict_utf8(self):
        bad = []
        for path in self.files:
            with open(os.path.join(ROOT, path), "rb") as handle:
                data = handle.read()
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                bad.append(path)
                continue
            if b"\x00" in data:
                bad.append(path)
        self.assertEqual(bad, [], "public files that are not strict UTF-8 or hold NUL bytes")

    def test_no_symbolic_links(self):
        links = [p for p in self.files if os.path.islink(os.path.join(ROOT, p))]
        # A link to a folder is listed by os.walk but never entered, so look at folders too, before any skip.
        for directory, subdirs, _names in os.walk(ROOT):
            for name in subdirs:
                if os.path.islink(os.path.join(directory, name)):
                    links.append(os.path.relpath(os.path.join(directory, name), ROOT).replace(os.sep, "/"))
            subdirs[:] = [d for d in subdirs if d not in stage_public.SKIP_DIRS]
        self.assertEqual(sorted(links), [], "public files or folders that are symbolic links")

    def test_no_local_paths_or_account_names(self):
        self.assertEqual(local_path_hits(self.files), [])

    def test_no_display_dump_rows(self):
        hits = [p for p in self.files if dump_rows(text_of(p))]
        self.assertEqual(hits, [])


def local_path_needles():
    """``[(pattern, label)]`` for local paths and names. Built at run time so this file does not match itself."""
    needles = []
    home = os.path.normpath(os.path.expanduser("~"))
    if home not in ("/", "", ".") and len(home) > 3:
        needles.append((re.compile(re.escape(home), re.IGNORECASE), "home path"))
    needles += [
        (re.compile(r"(?<![\w.])" + "~" + "/"), "tilde path"),
        (re.compile(re.escape("$" + "HOME") + r"\b|\$\{" + "HOME" + r"\}"), "HOME variable"),
        (re.compile("/" + "users" + "/", re.IGNORECASE), "Users path"),
        (re.compile(re.escape("C:" + "\\" + "Users" + "\\"), re.IGNORECASE), "Windows Users path"),
        (re.compile("/(?:" + "|".join(["Volumes", "private", "var/" + "folders", "tmp", "home"]) + ")/", re.IGNORECASE),
         "local root path"),
    ]
    try:
        user = getpass.getuser()
    except Exception:  # pragma: no cover
        user = ""
    if PRIVATE_ROOT_SET and len(user) >= 4 and user.lower() not in GENERIC_ACCOUNTS:      # not for visitors: an account may be named like a word
        needles.append((re.compile(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(user), re.IGNORECASE),
                        "account name"))
    if PRIVATE_ROOT:
        base = os.path.basename(os.path.normpath(PRIVATE_ROOT))
        if len(base) >= 4 and base not in PUBLIC_NAMES:
            needles.append((re.compile(r"(?<![A-Za-z0-9_-])%s(?![A-Za-z0-9_-])" % re.escape(base), re.IGNORECASE),
                            "private root folder name"))
    return needles


def local_path_hits(files):
    """``[(public path, label)]``: each public file's path and text, also URL-decoded, against the needles."""
    hits, needles = [], local_path_needles()
    for path in files:
        body = path + "\n" + text_of(path)
        bodies = (body, urllib.parse.unquote(body))
        for pattern, name in needles:
            if any(pattern.search(b) for b in bodies):
                hits.append((path, name))
    return hits


# The release check: phrase-list exceptions are ignored, so a release cannot pass while any excepted file remains.
RELEASE_CHECK = os.environ.get("WPC_RELEASE_CHECK") == "1"

# Set but empty counts as set: the completeness check then fails instead of every private check skipping.
PRIVATE_ROOT_SET = "WPC_PRIVATE_ROOT" in os.environ
PRIVATE_ROOT = os.environ.get("WPC_PRIVATE_ROOT")
# Folder names that may legitimately appear in public files although an import uses them too:
# the layout of this project's own private root, and the scenario classes that the public
# corpus report repeats from the capture records (guides README, source key "Import summary").
# The private root's layout (runs, roms*, labels, reports, tools, redaction, ...) is public: commands
# and these checks name private inputs relative to WPC_PRIVATE_ROOT.
PUBLIC_NAMES = {"runs", "captures", "labels", "reports", "scratch", "imports", "upstream", "roms", "nvram",
                "cfg", "challenge", "idle", "scripted", "alternate", "other"}
NAME_CHARS = "A-Za-z0-9._-"


def label(root, path):
    """How a private file appears in failures: its top folder under the private root and a short hash of its
    relative path. A run ID, tool file name or folder name can itself carry a private token, so none is printed."""
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    return "%s/... #%s" % (rel.split("/", 1)[0], hashlib.sha256(rel.encode("utf-8")).hexdigest()[:6])


class private_file:
    """Open a private text file; failing to read it names only its path relative to ``root``."""

    def __init__(self, root, path, encoding="utf-8", errors="strict"):
        self.root, self.path, self.encoding, self.errors = root, path, encoding, errors

    def __enter__(self):
        try:
            self.handle = open(self.path, encoding=self.encoding, errors=self.errors)
        except OSError as error:
            raise AssertionError("private file cannot be read: %s (%s)"
                                 % (label(self.root, self.path), type(error).__name__)) from None
        return self.handle

    def __exit__(self, kind, value, traceback):
        self.handle.close()
        if isinstance(value, (UnicodeDecodeError, OSError)):
            raise AssertionError("private file cannot be read: %s (%s)"
                                 % (label(self.root, self.path), kind.__name__)) from None
        return False


def handover_digests():
    """The two files of the handover example are published on purpose, with their digests (``tests/handover/PROVENANCE.md``;
    ``tests/handover/test_digests.py`` guards them). A private copy of the project they came from does not make them a leak."""
    return {sha256_of(os.path.join(ROOT, "tests", "handover", name)) for name in ("fixture.json", "test_reference.py")}


def private_import_facts(root):
    """``(digests, folder_names)`` from the private import manifests under ``root/imports``."""
    digests, names = set(), set()
    for path in sorted(glob.glob(os.path.join(root, "imports", "*.manifest.jsonl"))):
        with private_file(root, path) as handle:
            for number, line in enumerate(handle):
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    raise AssertionError("private manifest does not parse: %s line %d"
                                         % (label(root, path), number + 1)) from None
                if not isinstance(entry, dict):
                    raise AssertionError("private manifest line is not an object: %s line %d"
                                         % (label(root, path), number + 1))
                if number == 0:
                    for selected in entry.get("selected_dirs", []):
                        names.update(part for part in selected.split("/") if part)
                    if entry.get("dest_root"):
                        names.add(entry["dest_root"])
                    continue
                if isinstance(entry.get("sha256"), str):
                    digests.add(entry["sha256"].lower())
                copy = entry.get("copy")
                if isinstance(copy, str):
                    names.update(part for part in copy.split("/")[:-1] if part)
    for path in sorted(glob.glob(os.path.join(root, "imports", "*.sha256"))):
        with private_file(root, path) as handle:
            for line in handle:
                match = re.match(r"^([0-9a-fA-F]{64})\s", line)
                if match:
                    digests.add(match.group(1).lower())
    return digests, names


def name_patterns(name):
    """How a folder name would appear in a leak: quoted as code, or as a path component.

    Distinctive names (with a digit, '.' or '_', at least five characters) are also matched as
    a standalone word; plain words such as a number word are matched only in code or paths.
    """
    e = re.escape(name)
    patterns = ["`%s`" % e, "`%s/" % e, "/%s`" % e, "(?<=/)%s(?![%s])" % (e, NAME_CHARS),
                "(?<![/%s])%s/(?=[%s])" % (NAME_CHARS, e, NAME_CHARS)]
    if len(name) >= 5 and re.search(r"[0-9._]", name):
        patterns.append("(?<![%s])%s(?![%s])" % (NAME_CHARS, e, NAME_CHARS))
    # Case-insensitive: macOS paths ignore case.
    return [re.compile(p, re.IGNORECASE) for p in patterns]


def import_name_hits(files, names):
    """``[(public path, count of names)]``. A helper, so a failing test frame holds no private name."""
    compiled = [name_patterns(name) for name in names]
    hits = []
    for path in files:
        body = "/" + path + "\n" + text_of(path)
        count = sum(1 for patterns in compiled if any(p.search(body) for p in patterns))
        if count:
            hits.append((path, count))
    return hits


HEX64 = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])")
HEX_START = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{8,}")
FRAGMENT = 12
PREFIX = 8
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


RECORD_GLOBS = ("runs/*/plan.json", "runs/*/index.jsonl", "runs/*/*/*/run.json", "runs/*/corrections/*.json",
                "runs/*/observations/*.json", "labels/*.json", "labels/*.sha256", "reports/*.md", "reports/*/*.md",
                "reports/*.json", "reports/*/*.json", "roms*/*.json")
REQUIRED_GLOBS = ("runs/*/plan.json", "runs/*/index.jsonl", "runs/*/*/*/run.json", "runs/*/corrections/*.json",
                  "runs/*/observations/*.json", "labels/*.json", "labels/*.sha256", "reports/*.json",
                  "reports/*/*.md", "reports/*/*.json", "roms*/*.json")
RECORD_BASES = ("runs", "labels", "reports", "roms*")
# Record keys whose value maps "wpcmask/<path>" to the digest of public file src/wpcmask/<path>.
PIN_CONTAINERS = ("public_pipeline_at_plan", "pipeline_files_sha256", "public_pipeline_sha256")
CATALOGUE_PIN = "catalogue/romsets.json"
HEX64_ONLY = re.compile(r"^[0-9a-fA-F]{64}$")


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def private_sha256(root, path):
    """Digest of a private file; failing to read it names only its path relative to ``root``."""
    try:
        return sha256_of(path)
    except OSError as error:
        raise AssertionError("private file cannot be read: %s (%s)"
                             % (label(root, path), type(error).__name__)) from None


def unreadable_record_folders(root):
    """Labels of folders under the record bases that cannot be listed: their records would drop out silently."""
    refused = []
    for pattern in RECORD_BASES:
        for base in sorted(glob.glob(os.path.join(root, pattern))):
            if os.path.isdir(base):
                for directory, _subdirs, _names in os.walk(base, onerror=lambda error: refused.append(label(root, error.filename))):
                    # A folder that can be listed but not searched hides files a literal glob component names.
                    if not os.access(directory, os.R_OK | os.X_OK):
                        refused.append(label(root, directory))
    return sorted(refused)


def record_files(root):
    return [path for pattern in RECORD_GLOBS for path in sorted(glob.glob(os.path.join(root, pattern)))]


def private_record_digests(root):
    """SHA-256 values written in this project's own private records under ``root``, and each record's own digest."""
    digests = set()
    for path in record_files(root):
        with private_file(root, path, errors="replace") as handle:
            digests.update(m.group(0).lower() for m in HEX64.finditer(handle.read()))
        digests.add(private_sha256(root, path))
    return digests


def public_pins(root):
    """``{public path: digests}`` that the JSON records under ``root`` pin by design (see module notes)."""
    pins = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in PIN_CONTAINERS and isinstance(value, dict):
                    for rel, digest in value.items():
                        if rel.startswith("wpcmask/") and isinstance(digest, str) and HEX64_ONLY.match(digest):
                            pins.setdefault("src/" + rel, set()).add(digest.lower())
            name, digest = node.get("file"), node.get("sha256")
            if (isinstance(name, str) and isinstance(digest, str) and HEX64_ONLY.match(digest)
                    and (name == CATALOGUE_PIN or name.startswith(CATALOGUE_PIN + " "))):
                pins.setdefault(CATALOGUE_PIN, set()).add(digest.lower())
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in record_files(root):
        if path.endswith((".json", ".jsonl")):
            with private_file(root, path, encoding="utf-8-sig") as handle:
                text = handle.read()
            try:
                for chunk in (text.splitlines() if path.endswith(".jsonl") else [text]):
                    if chunk.strip():
                        walk(json.loads(chunk))
            except ValueError as error:
                raise AssertionError("private record does not parse: %s (%s)"
                                     % (label(root, path), type(error).__name__)) from None
    return pins


def exempt_public_pins(pins, current):
    """Digests exempt from the record set: pinned under a public path whose file has that digest now.

    ``pins`` maps a public path to the digests records pin for it; ``current`` maps each public path
    to its digest now.
    """
    return {digest for path, digest in current.items() if digest in pins.get(path, ())} - {EMPTY_SHA256}


def private_tool_digests(root):
    """``(digests, unchecked)`` for every file under ``root/tools`` (empty files left out).

    ``unchecked`` lists, relative to ``root``, linked folders and files that cannot be read (such as
    a broken link): the check cannot vouch for them.
    """
    digests, unchecked = set(), []
    if not os.path.isdir(os.path.join(root, "tools")):
        return digests, unchecked

    def refused(error):
        unchecked.append(label(root, error.filename))

    for base, dirs, names in os.walk(os.path.join(root, "tools"), onerror=refused):
        unchecked.extend(label(root, os.path.join(base, d)) for d in dirs if os.path.islink(os.path.join(base, d)))
        for name in names:
            try:
                digests.add(sha256_of(os.path.join(base, name)))
            except OSError:
                unchecked.append(label(root, os.path.join(base, name)))
    return digests - {EMPTY_SHA256}, sorted(unchecked)


def fragments(digests):
    return {d[i:i + FRAGMENT] for d in digests for i in range(len(d) - FRAGMENT + 1)}


def prefixes(digests):
    return {d[:PREFIX] for d in digests}


def suffixes(digests):
    return {d[-PREFIX:] for d in digests}


COLON_HEX = re.compile(r"(?<![0-9a-fA-F:])(?:[0-9a-fA-F]{2}:){3,}[0-9a-fA-F]{2}(?![0-9a-fA-F:])")


def fragment_hits(body, private_fragments, private_prefixes=frozenset(), private_suffixes=frozenset()):
    """Count hex runs in ``body`` that contain a 12-character fragment of a private digest, that start
    with a private digest's 8-character prefix (a shortened digest such as ``0123abcd...``), or that are
    8 to 11 characters long and end with a private digest's 8-character suffix. Hex written in
    colon-separated pairs is read without its colons."""
    body = COLON_HEX.sub(lambda m: m.group(0).replace(":", ""), body)
    count = 0
    for run in HEX_START.finditer(body):
        text = run.group(0).lower()
        if (text[:PREFIX] in private_prefixes
                or any(text[i:i + FRAGMENT] in private_fragments for i in range(len(text) - FRAGMENT + 1))
                or (len(text) < FRAGMENT and text[-PREFIX:] in private_suffixes)):
            count += 1
    return count


@unittest.skipUnless(PRIVATE_ROOT and os.path.isdir(os.path.join(PRIVATE_ROOT, "imports")),
                     "WPC_PRIVATE_ROOT unset or incomplete: private name and digest check skipped")
class PrivateEvidenceNames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = list(stage_public.repository_files(ROOT))
        cls.digests, names = private_import_facts(PRIVATE_ROOT)
        cls.digests -= handover_digests()
        romsets = set()
        with open(os.path.join(ROOT, "catalogue", "romsets.json"), encoding="utf-8") as handle:
            for item in json.load(handle)["items"]:
                romsets.add(item["romset_id"].split(":", 1)[1])
        # ROM set names are public catalogue facts, even when an import folder carries one.
        cls.names = sorted(n for n in names if n not in PUBLIC_NAMES and n not in romsets)

    def test_manifests_were_read(self):
        self.assertTrue(self.digests)
        self.assertTrue(self.names)

    def test_no_digest_of_an_imported_file(self):
        hits = []
        for path in self.files:
            found = set(m.group(0).lower() for m in HEX64.finditer(path + "\n" + text_of(path)))
            count = len(found & self.digests)
            if count:
                hits.append((path, count))
        self.assertEqual(hits, [], "public files repeat digests of private imported files (file, count)")

    def test_no_folder_name_of_an_imported_tree(self):
        self.assertEqual(import_name_hits(self.files, self.names), [],
                         "public files name private import folders (file, count of names)")


@unittest.skipUnless(PRIVATE_ROOT and glob.glob(os.path.join(PRIVATE_ROOT or "", "runs", "*", "plan.json")),
                     "WPC_PRIVATE_ROOT unset or incomplete: private record digest check skipped")
class PrivateRecordDigests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = list(stage_public.repository_files(ROOT))
        cls.current = {path: sha256_of(os.path.join(ROOT, path)) for path in cls.files}
        cls.imported, _names = private_import_facts(PRIVATE_ROOT)
        cls.records = private_record_digests(PRIVATE_ROOT)
        cls.pins = public_pins(PRIVATE_ROOT)
        cls.exempt = exempt_public_pins(cls.pins, cls.current)
        cls.tools, cls.unchecked_tools = private_tool_digests(PRIVATE_ROOT)
        cls.digests = ((cls.records - cls.exempt) | cls.imported | cls.tools) - {EMPTY_SHA256} - handover_digests()
        cls.fragments = fragments(cls.digests)
        cls.prefixes = prefixes(cls.digests)
        cls.suffixes = suffixes(cls.digests)

    def test_records_were_read(self):
        for pattern in REQUIRED_GLOBS:
            self.assertTrue(glob.glob(os.path.join(PRIVATE_ROOT, pattern)), pattern)
        self.assertGreater(len(self.records - self.imported), 100)
        self.assertTrue(self.tools, "the private tools folder was read")
        self.assertEqual(unreadable_record_folders(PRIVATE_ROOT), [], "private record folders that cannot be listed")
        self.assertEqual(self.unchecked_tools, [], "linked folders or unreadable files under the private tools folder")

    def test_no_private_digest_or_fragment(self):
        hits = []
        for path in self.files:
            count = fragment_hits(path + "\n" + text_of(path), self.fragments, self.prefixes, self.suffixes)
            if count:
                hits.append((path, count))
        self.assertEqual(hits, [], "public files repeat private digests, fragments or prefixes (file, count)")

    def test_no_private_file_copied(self):
        hits = [path for path in self.files if self.current[path] in self.digests]
        self.assertEqual(hits, [], "public files byte-identical to private files (paths)")

    def test_exemption_only_for_pinned_paths(self):
        unpinned = sorted(path for path, now in self.current.items()
                          if now in self.exempt and now not in self.pins.get(path, ()))
        self.assertEqual(unpinned, [], "public files carry an exempt digest without being pinned to it (paths)")


PHRASE_LIST = os.path.join(PRIVATE_ROOT or "", "redaction", "forbidden-phrases.txt")


def _compile_phrase(text):
    try:
        return re.compile(text, re.IGNORECASE)
    except (re.error, OverflowError, RecursionError):
        return None


def _parse_phrase_list(handle):
    """``(patterns, exceptions, None)``, or ``(None, None, bad line number)``. Kept apart from the caller so a
    failing frame holds no pattern text."""
    patterns, order, exceptions = [], {}, {}
    for number, line in enumerate(handle, 1):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        text, _, allow = line.partition("\tallow:")
        if text not in order:
            compiled = _compile_phrase(text)
            if compiled is None:
                return None, None, number
            order[text] = len(patterns)
            patterns.append(compiled)
        if allow:
            target, _, count = allow.strip().rpartition(":")
            if not target or not count.isdigit() or int(count) < 1:
                return None, None, number
            exceptions.setdefault(order[text], {})[target] = int(count)
    return patterns, exceptions, None


def read_phrase_list(path, root=None):
    """``(patterns, exceptions)``: compiled patterns in file order, and ``{index: {public path: matches allowed}}``.

    An exception line is ``<pattern><TAB>allow:<public path>:<count>``: the file is excepted only while it has
    exactly that many matches of that pattern. A line that does not compile or parse fails with its line number
    only, never its text.
    """
    with private_file(root or os.path.dirname(path), path) as handle:
        patterns, exceptions, bad = _parse_phrase_list(handle)
    del handle
    if bad is not None:
        raise AssertionError("phrase list line %d is not valid" % bad)
    return patterns, exceptions


TAG = re.compile(r"<[^<>\n]{1,40}>")
UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))


def normalise(text):
    """Text as a reader would see it: escapes and entities decoded, short markup tags and invisible characters
    removed, compatibility forms folded, literal backslash-n and backslash-t and every run of white space read
    as one space."""
    text = UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)
    text = html.unescape(text)
    text = urllib.parse.unquote(text)
    text = TAG.sub("", text)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\\n", " ").replace("\\t", " ").translate(INVISIBLE)
    return re.sub(r"\s+", " ", text)


def phrase_counts(path, patterns):
    """``{pattern index: matches}`` in the public file's path and text, raw or normalised, whichever finds more."""
    raw = path + "\n" + text_of(path)
    plain = normalise(raw)
    counts = {}
    for index, pattern in enumerate(patterns):
        found = max(len(pattern.findall(raw)), len(pattern.findall(plain)))
        if found:
            counts[index] = found
    return counts


@unittest.skipUnless(PRIVATE_ROOT_SET, "WPC_PRIVATE_ROOT not set: private root completeness check skipped")
class PrivateRootComplete(unittest.TestCase):
    """With ``WPC_PRIVATE_ROOT`` set, even to an empty value, the private checks must run: a missing input fails
    here instead of skipping."""

    def test_root_and_inputs_exist(self):
        self.assertTrue(PRIVATE_ROOT and os.path.isdir(PRIVATE_ROOT), "WPC_PRIVATE_ROOT is empty or not a folder")
        self.assertTrue(glob.glob(os.path.join(PRIVATE_ROOT, "imports", "*.manifest.jsonl")), "imports/*.manifest.jsonl")
        self.assertTrue(glob.glob(os.path.join(PRIVATE_ROOT, "imports", "*.sha256")), "imports/*.sha256")
        for pattern in REQUIRED_GLOBS:
            self.assertTrue(glob.glob(os.path.join(PRIVATE_ROOT, pattern)), pattern)
        self.assertTrue(os.path.isfile(PHRASE_LIST), "the private phrase list")


@unittest.skipUnless(PRIVATE_ROOT and os.path.isfile(PHRASE_LIST),
                     "WPC_PRIVATE_ROOT unset or incomplete: phrase check skipped")
class PrivateRedactionPhrases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = list(stage_public.repository_files(ROOT))
        cls.patterns, cls.exceptions = read_phrase_list(PHRASE_LIST, PRIVATE_ROOT)
        if RELEASE_CHECK:
            cls.exceptions = {}
        cls.counts = {path: phrase_counts(path, cls.patterns) for path in cls.files}

    def test_list_was_read(self):
        self.assertTrue(self.patterns)

    def test_no_forbidden_phrase(self):
        hits = {}
        for path, counts in self.counts.items():
            for index, found in counts.items():
                if found > self.exceptions.get(index, {}).get(path, 0):
                    hits[path] = hits.get(path, 0) + 1
        self.assertEqual(sorted(hits.items()), [], "public files carry phrases the redaction rules forbid (file, count of patterns)")

    def test_exceptions_still_exact(self):
        stale = sorted(path for index, allowed in self.exceptions.items() for path, count in allowed.items()
                       if self.counts.get(path, {}).get(index, 0) < count)
        self.assertEqual(stale, [], "phrase-list exceptions with fewer matches than allowed: lower or remove them (paths)")


class SyntheticPrivateRoot(unittest.TestCase):
    """Invented content only: checks the digest collection and the exemption without private inputs."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, data):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode())
        return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()

    def test_records_reports_pins_and_tools(self):
        public_src = hashlib.sha256(b"invented public module").hexdigest()
        public_cat = hashlib.sha256(b"invented public catalogue").hexdigest()
        script = hashlib.sha256(b"invented input script").hexdigest()
        capture = hashlib.sha256(b"invented capture").hexdigest()
        plan = self.write("runs/b/plan.json", json.dumps({"public_pipeline_at_plan": {"wpcmask/x.py": public_src}}))
        run = self.write("runs/b/open/r1/run.json", json.dumps({
            "outputs": {"input.script": {"sha256": script}},
            "capture_software": {"pipeline_files_sha256": {"wpcmask/x.py": public_src}}}))
        fix = self.write("runs/b/corrections/r1.correction-1.json", json.dumps(
            {"basis": {"file": CATALOGUE_PIN + " (public repo)", "sha256": public_cat}}))
        report = self.write("reports/corpus/c.json", json.dumps({"captures": [{"source_sha256": capture}]}))
        deep = self.write("reports/inventory/label/build-manifest.json", json.dumps({"x": "1" * 64}))
        tool = self.write("tools/capture/t.py", "print('invented tool')\n")
        self.write("tools/capture/__init__.py", b"")
        records = private_record_digests(self.root)
        for digest in (public_src, public_cat, script, capture, plan, run, fix, report):
            self.assertIn(digest, records)
        self.assertNotIn("1" * 64, records)
        self.assertNotIn(deep, records)
        pins = public_pins(self.root)
        self.assertEqual(pins, {"src/wpcmask/x.py": {public_src}, CATALOGUE_PIN: {public_cat}})
        current = {"src/wpcmask/x.py": public_src, CATALOGUE_PIN: public_cat,
                   "src/wpcmask/planted.py": script, "src/wpcmask/copy.py": public_cat}
        self.assertEqual(exempt_public_pins(pins, current), {public_src, public_cat})
        current["src/wpcmask/x.py"] = hashlib.sha256(b"edited module").hexdigest()
        self.assertEqual(exempt_public_pins(pins, current), {public_cat})
        tools, unchecked = private_tool_digests(self.root)
        self.assertEqual((tools, unchecked), ({tool}, []))
        manifest = self.write("roms/invented.json", json.dumps({"archive_sha256": "2" * 64}))
        variant = self.write("roms-other/invented.json", json.dumps({"source_archive_sha256": "3" * 64}))
        seen = self.write("runs/b/observations/r1.observation-1.json", json.dumps({"observes": {"record_sha256": "4" * 64}}))
        records = private_record_digests(self.root)
        for digest in ("2" * 64, manifest, "3" * 64, variant, "4" * 64, seen):
            self.assertIn(digest, records)

    def test_empty_file_digest_is_never_exempt(self):
        empty = hashlib.sha256(b"").hexdigest()
        self.write("runs/b/plan.json", json.dumps({"public_pipeline_at_plan": {"wpcmask/__init__.py": empty}}))
        pins = public_pins(self.root)
        self.assertEqual(exempt_public_pins(pins, {"src/wpcmask/__init__.py": empty}), set())

    def test_unparsable_record_names_only_a_relative_path(self):
        self.write("runs/b/plan.json", "{ not json")
        with self.assertRaises(AssertionError) as caught:
            public_pins(self.root)
        self.assertIn(label(self.root, os.path.join(self.root, "runs", "b", "plan.json")), str(caught.exception))
        self.assertNotIn(self.root, str(caught.exception))
        self.assertNotIn("plan.json", str(caught.exception))

    @unittest.skipIf(os.name != "posix" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs POSIX permissions")
    def test_unreadable_record_and_tool_folder_are_named_relatively(self):
        self.write("runs/b/plan.json", "{}")
        locked = os.path.join(self.root, "runs", "b", "plan.json")
        os.chmod(locked, 0)
        self.write("tools/locked/t.py", "print('invented')\n")
        os.chmod(os.path.join(self.root, "tools", "locked"), 0)
        try:
            for collect in (private_record_digests, public_pins):
                with self.assertRaises(AssertionError) as caught:
                    collect(self.root)
                self.assertIn(label(self.root, locked), str(caught.exception))
                self.assertNotIn(self.root, str(caught.exception))
            tools, unchecked = private_tool_digests(self.root)
            self.assertEqual(unchecked, [label(self.root, os.path.join(self.root, "tools", "locked"))])
            os.chmod(locked, 0o644)
            os.makedirs(os.path.join(self.root, "runs", "b", "open"))
            os.chmod(os.path.join(self.root, "runs", "b", "open"), 0)
            self.assertEqual(unreadable_record_folders(self.root),
                             [label(self.root, os.path.join(self.root, "runs", "b", "open"))])
            os.chmod(os.path.join(self.root, "runs", "b", "open"), 0o600)
            self.assertEqual(unreadable_record_folders(self.root),
                             [label(self.root, os.path.join(self.root, "runs", "b", "open"))])
        finally:
            os.chmod(locked, 0o644)
            os.chmod(os.path.join(self.root, "tools", "locked"), 0o755)
            if os.path.isdir(os.path.join(self.root, "runs", "b", "open")):
                os.chmod(os.path.join(self.root, "runs", "b", "open"), 0o755)

    def test_broken_tool_link_is_reported_label(self):
        os.makedirs(os.path.join(self.root, "tools"))
        os.symlink(os.path.join(self.root, "missing"), os.path.join(self.root, "tools", "gone.py"))
        tools, unchecked = private_tool_digests(self.root)
        self.assertEqual((tools, unchecked), (set(), [label(self.root, os.path.join(self.root, "tools", "gone.py"))]))

    def test_phrase_list_exceptions(self):
        path = os.path.join(self.root, "phrases.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("# comment\nnorth\\W?gate\nnorth\\W?gate\tallow:docs/a.md:2\nsouth\n")
        patterns, exceptions = read_phrase_list(path)
        self.assertEqual(len(patterns), 2)
        self.assertEqual(exceptions, {0: {"docs/a.md": 2}})
        self.assertTrue(patterns[0].search("the North-Gate text"))
        for bad in ("ok\n(unclosed\n", "ok\nok\tallow:docs/a.md\n", "ok\nok\tallow:docs/a.md:0\n"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(bad)
            with self.assertRaises(AssertionError) as caught:
                read_phrase_list(path)
            self.assertEqual(str(caught.exception), "phrase list line 2 is not valid")

    def test_normalise_reveals_hidden_layouts(self):
        # Invented words only: this file is public.
        wanted = re.compile(r"north gate", re.IGNORECASE)
        for hidden in ("north\n        gate", "north&nbsp;gate", "north&#160;gate", "north\\u00a0gate",
                       "north%20gate", "<b>north</b> gate", "north\u200b gate", "north\\n gate",
                       "\uff4e\uff4f\uff52\uff54\uff48 gate", "nor\u00adth gate"):
            self.assertTrue(wanted.search(normalise(hidden)), repr(hidden))

    def test_import_name_patterns(self):
        # Invented names only: this file is public.
        patterns = name_patterns("north-gate")
        for leak in ("hint `north-gate` only", "under north-gate/x", "a/north-gate/b", "a/north-gate",
                     "see `north-gate/`", "in `x/north-gate`", "A/NORTH-GATE/b"):
            self.assertTrue(any(p.search(leak) for p in patterns), leak)
        for prose in ("north, gate", "a north-gateway", "the north-gate-x run"):
            self.assertFalse(any(p.search(prose) for p in patterns), prose)
        self.assertTrue(any(p.search("see shelf9 here") for p in name_patterns("shelf9")))
        self.assertFalse(any(p.search("seven or eight players") for p in name_patterns("seven")))

    def test_dump_rows_and_rulers(self):
        row = "0123" * 32
        for form in (row, '    "%s",' % row, "x = b'%s'" % row, '{"r": "%s"}' % row, row + "\r", row + " "):
            self.assertTrue(dump_rows(form), form[:12])
        self.assertFalse(dump_rows("0123456789" * 13))
        self.assertFalse(dump_rows("1" * 127))

    def test_missing_tools_folder_gives_nothing(self):
        self.assertEqual(private_tool_digests(self.root), (set(), []))


class FragmentMatching(unittest.TestCase):
    def test_fragment_matching(self):
        # Invented digest only: this file is public.
        digest = hashlib.sha256(b"invented private file").hexdigest()
        frags = fragments({digest})
        self.assertEqual(fragment_hits("id " + digest + " end", frags), 1)
        self.assertEqual(fragment_hits("short `" + digest[20:32] + "` prefix", frags), 1)
        self.assertEqual(fragment_hits("only " + digest[:11] + " chars", frags), 0)
        self.assertEqual(fragment_hits("unrelated " + "0" * 64, frags), 0)
        heads = prefixes({digest})
        self.assertEqual(fragment_hits("short " + digest[:8] + "\u2026 form", frags, heads), 1)
        self.assertEqual(fragment_hits("short " + digest[:8] + "... form", frags, heads), 1)
        self.assertEqual(fragment_hits("inner " + digest[1:9] + "...", frags, heads), 0)
        self.assertEqual(fragment_hits("seven " + digest[:7] + "...", frags, heads), 0)
        # A prefix at the start of any hex run, a short suffix, and colon-separated pairs.
        self.assertEqual(fragment_hits("run " + digest[:8] + "0000 end", frags, heads), 1)
        tails = suffixes({digest})
        self.assertEqual(fragment_hits("tail " + digest[-8:] + " end", frags, heads, tails), 1)
        self.assertEqual(fragment_hits("tail " + digest[-8:] + " end", frags, heads), 0)
        pairs = ":".join(digest[i:i + 2] for i in range(0, 16, 2))
        self.assertEqual(fragment_hits("pairs " + pairs + " end", frags), 1)


if __name__ == "__main__":
    unittest.main()
