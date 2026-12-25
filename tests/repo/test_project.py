"""The name, the address and the credit line are the same wherever they are written, and the licence files are there."""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import set_project  # noqa: E402
import stage_public  # noqa: E402
from wpcmask import contributed, project  # noqa: E402

# Where people get the masks or read what they may do: each must show the line.
SHOWN = ("README.md", "LICENSING.md", "contributed/README.md", "site/index.html", "site/llms.txt", "docs/use-with-serum.md", "docs/use-with-pin2dmd.md")
PAGES = ("index.html", "masks.html", "start.html", "names.html")
# Sentences that a report in contributed/tried.json makes untrue: the words, the file (None: any), and for which tool and place.
UNTRUE = (
    ("be the first", None, lambda tool, where: True),
    ("empty so far", None, lambda tool, where: True),
    ("So far it is one person", None, lambda tool, where: True),
    ("obody has done this by hand", None, lambda tool, where: True),
    ("Not tried by a person yet", "docs/use-with-serum.md", lambda tool, where: tool == "serum"),
    ("obody has gone through", "docs/use-with-serum.md", lambda tool, where: tool == "serum"),
    ("Not tried by a person or on a display board", "docs/use-with-pin2dmd.md", lambda tool, where: tool == "pin2dmd"),
    ("obody has gone through", "docs/use-with-pin2dmd.md", lambda tool, where: tool == "pin2dmd"),
    ("obody has coloured a screen with them", None, lambda tool, where: tool == "serum" or where != "editor"),    # with Serum the first test includes a colour
    ("obody has done this with our masks", None, lambda tool, where: where != "editor"),
    ("obody has tried", None, lambda tool, where: where != "editor"),
    ("obody has made a colourisation from it", "tools/pin2dmd_files.py", lambda tool, where: tool == "pin2dmd" and where != "editor"),       # the text in each download
    ("We know of no colourisation", None, lambda tool, where: where != "editor"),
    ("No code from our lists", None, lambda tool, where: where in ("board", "machine")),
    ("not tried on a real display", None, lambda tool, where: where in ("board", "machine")),
    ("n a real machine nothing was tested", None, lambda tool, where: where == "machine"),
    ("not yet on a real machine", None, lambda tool, where: where == "machine"),
    ("emulated games so far", None, lambda tool, where: where == "machine"),
)


def headings(path):
    """The addresses of the headings in a text, as GitHub makes them."""
    with open(path, encoding="utf-8") as f:
        return [re.sub(r"[^\w -]", "", line.lstrip("#").strip().lower()).replace(" ", "-") for line in f if line.startswith("#")]


def texts(root):
    """Every text file that may be published, but for the tests and the programs."""
    for path in stage_public.classify(root)[0]:
        if path == "tools/pin2dmd_files.py" or not path.startswith(("tests/", "src/", "tools/")):
            with open(os.path.join(root, path), encoding="utf-8") as f:
                yield path, html.unescape(f.read()) if path.endswith(".html") else f.read()


class Project(unittest.TestCase):
    def check_credit(self, root, name, link):
        line = "Uses detection masks from %s (%s). The masks are under CC BY 4.0." % (name, link)
        shown = set()
        for path, text in texts(root):
            for start in (m.start() for m in re.finditer("Uses detection masks from", text)):
                self.assertEqual(text[start:start + len(line)], line, path)
                shown.add(path)
            for value, blank in ((name, "[project name]"), (link, "[project link]")):       # one that is chosen has no stand-in left
                if value != blank:
                    self.assertNotIn(blank, text, path)
        maps = {p for p, text in texts(root) if re.match(r"maps/[a-z0-9-]+\.json\Z", p) and '"wpc-mask-map/' in text[:60]}
        self.assertGreaterEqual(len(maps), 13)
        self.assertEqual(sorted((set(SHOWN) | maps) - shown), [])

    def check_page(self, root, name, page):
        """The texts lead to the page online, and what a link preview shows of it is the project's name."""
        for path in ("README.md", "maps/README.md"):
            with open(os.path.join(root, path), encoding="utf-8") as f:
                self.assertIn("](%s)" % page, f.read(), path)
        with open(os.path.join(root, "site", "index.html"), encoding="utf-8") as f:
            self.assertIn("<title>%s</title>" % html.escape(name), f.read(5000))
        for path in PAGES:
            with open(os.path.join(root, "site", path), encoding="utf-8") as f:
                self.assertIn(html.escape(name), f.read(5000), path)

    def test_the_credit_line_is_the_same_everywhere(self):
        self.check_credit(ROOT, project.NAME, project.LINK)
        self.check_page(ROOT, project.NAME, project.PAGE)

    def test_the_page_leads_to_files_that_are_there(self):
        with open(os.path.join(ROOT, "site", "template.html"), encoding="utf-8") as f:
            places = re.findall(r'<a (?:id="steps" )?data-at="([^"]*)">', f.read())
        files = [p[len("/blob/HEAD/"):] for p in places if p != "/issues"]
        self.assertGreaterEqual(len(files), 3)
        for place in files:
            path, _, heading = place.partition("#")
            there = headings(os.path.join(ROOT, path))
            self.assertTrue(not heading or heading in there, place)

    def test_every_link_between_the_pages_and_into_the_project_leads_somewhere(self):
        """GitHub shows the files, so the pages link to them by their address there. A link that is wrong would only be noticed online."""
        ids, made = {}, ["preview.png"]       # made when the pages are published
        for path in PAGES:
            with open(os.path.join(ROOT, "site", path), encoding="utf-8") as f:
                ids[path] = set(re.findall(r'\bid="([^"$]+)"', f.read()))
        with open(os.path.join(ROOT, "maps", "settings.json"), encoding="utf-8") as f:
            games = json.load(f)["games"]
        ids["masks.html"] |= set(games)
        made += ["pin2dmd/%s-pin2dmd.zip" % g for g in games]
        blob, raw, form, seen = project.LINK + "/blob/HEAD/", project.files(project.LINK) + "/", project.LINK + "/issues/new?template=", 0
        sources = [os.path.join("site", p) for p in PAGES + ("llms.txt", "games.json")] + [p for p, _ in texts(ROOT) if p.endswith((".md", ".yml")) and not p.startswith("docs/decision-log")]
        for path in sources:
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                text = html.unescape(f.read())
            links = re.findall(r'(?:href|src|content)="([^"$]+)"', text) if path.endswith(".html") else [x.rstrip(".,;:") for x in re.findall(r"https://[^\s)`\"'<>]+", text)]
            for link in links:
                with self.subTest(path=path, link=link):
                    place, _, at = link.replace("/GAME.json", "/white-water.json").partition("#")
                    if link.startswith((blob, raw)):
                        place = place[len(blob if link.startswith(blob) else raw):]
                        self.assertTrue(os.path.isfile(os.path.join(ROOT, place)), "no such file")
                        self.assertTrue(not at or at in headings(os.path.join(ROOT, place)), "no such heading")
                    elif link.startswith(form):
                        self.assertTrue(os.path.isfile(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", link[len(form):])), "no such form")
                    elif link.startswith(project.PAGE) or path.endswith(".html") and re.match(r"[\w./-]*\.(html|css|svg|txt|json)\b", link) or path.endswith(".html") and link.startswith("#"):
                        place = place[len(project.PAGE):] if link.startswith(project.PAGE) else place
                        place = place or ("index.html" if link.startswith(project.PAGE) else os.path.basename(path))
                        self.assertTrue(place in made or os.path.isfile(os.path.join(ROOT, "site", place)) or place.startswith("maps/") and os.path.isfile(os.path.join(ROOT, place)), "no such page")
                        self.assertTrue(not at or at.split("/")[0] in ids[place], "no such place on the page")
                    else:
                        continue
                    seen += 1
        self.assertGreater(seen, 80)

    def test_the_status_is_said_the_same_way_wherever_figures_are(self):
        for path in ("README.md", "site/index.html", "site/masks.html", "maps/RESULTS.md", "site/llms.txt"):
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                self.assertRegex(f.read().lower(), r"tested on emulated games|on emulated games only", path)

    def untrue(self, reports):
        """Where the texts say what is no longer true after these reports. llms.txt says "except as listed here", so it stays true."""
        return [(path, row) for path, text in texts(ROOT) if path not in ("docs/decision-log.md", "site/llms.txt", "site/llms.template.txt")
                for row in UNTRUE if row[1] in (None, path) and row[0] in text and any(row[2](r["tool"], r["where"]) for r in reports)]

    def test_nothing_says_untried_once_someone_has_tried(self):
        with open(os.path.join(ROOT, "contributed", "tried.json"), encoding="utf-8") as f:
            reports = json.load(f)["reports"]
        self.assertEqual([(path, row[0]) for path, row in self.untrue(reports)], [], "someone has: say so there")
        if not reports:         # nobody has reworded a sentence without the words above
            found = [row for _, row in self.untrue([{"tool": tool, "where": "machine"} for tool in ("serum", "pin2dmd")])]
            self.assertEqual([row[:2] for row in UNTRUE if row not in found], [], "reworded: change UNTRUE too")

    def test_the_file_for_assistants_is_short(self):
        self.assertLess(os.path.getsize(os.path.join(ROOT, "site", "llms.txt")), 9000)

    def test_a_new_name_and_address_reach_every_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in stage_public.classify(ROOT)[0]:
                if not path.startswith("tests/"):
                    os.makedirs(os.path.dirname(os.path.join(tmp, path)), exist_ok=True)
                    shutil.copy(os.path.join(ROOT, path), os.path.join(tmp, path))
            env, now, there = dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), project.LINK, project.PAGE
            for name, link, page in (("Tryout", None, None), ("Dotty", "https://example.org/Dotty/Dotty", None), ("R&D Dots 2", "https://example.org/r", "https://r.example.org/r/"), ("Dotty 3", None, None)):        # an address may hold the name
                r = subprocess.run([sys.executable, os.path.join(tmp, "tools", "set_project.py"), name] + [x for x in (link, page) if x], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
                self.assertEqual(r.returncode, 0, r.stdout)
                now, there = link or now, page or there       # what is not given stays
                self.check_credit(tmp, name, now)
                self.check_page(tmp, name, there)
                if there != project.PAGE:
                    with open(os.path.join(tmp, "README.md"), encoding="utf-8") as f:
                        self.assertNotIn(project.PAGE.split("//")[1].rstrip("/"), f.read())
                r = subprocess.run([sys.executable, os.path.join(tmp, "tools", "build_site.py"), "--check"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
                self.assertEqual((r.returncode, r.stdout), (0, "up to date\n"))

    def test_names_and_addresses_that_would_break_a_file_are_refused(self):
        for name, link, *page in (("", "https://example.org/a"), ('A "B"', "https://example.org/a"), ("[A]", "https://example.org/a"), ("A\\B", "https://example.org/a"),
                           ("A\n", "https://example.org/a"), ("dots", "https://example.org/a"), ("masks", "https://example.org/a"), ("A", "http://example.org"), ("A", "https://example.org/a b"), ("A", "https://example.org/a)"), ("A", "example.org"), ("A", "https://example.org/a", "example.org/page")):
            with open(os.devnull, "w") as quiet:
                old, sys.stderr = sys.stderr, quiet
                try:
                    self.assertEqual(set_project.main([name, link] + page), 2, (name, link))
                finally:
                    sys.stderr = old

    @unittest.skipUnless(os.environ.get("WPC_RELEASE_CHECK") == "1", "only before a release")
    def test_a_release_has_a_name_and_an_address(self):
        self.assertTrue(project.chosen(project.NAME) and project.chosen(project.LINK), "run tools/set_project.py first")


class MaskPage(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node runs the script of the page")
    def test_every_address_shows_a_list(self):
        r = subprocess.run(["node", os.path.join(ROOT, "tests", "repo", "page_addresses.js"), os.path.join(ROOT, "site", "masks.html")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        got = json.loads(r.stdout)
        with open(os.path.join(ROOT, "maps", "settings.json"), encoding="utf-8") as f:
            games = json.load(f)["games"].values()
        self.assertEqual(got["bad"], [])
        self.assertGreater(got["tried"], sum(2 * (len(g["versions"]) + 1) + 1 for g in games))      # each game, tool and version, and the odd ones


class Licences(unittest.TestCase):
    def test_the_texts_are_there(self):
        for path, first in (("LICENSE", "Attribution 4.0 International\n"), ("LICENSE-CODE", "MIT License\n")):
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                self.assertEqual(f.readline(), first)

    def test_every_folder_has_its_licence(self):
        with open(os.path.join(ROOT, "LICENSING.md"), encoding="utf-8") as f:
            table = f.read().split("## Which licence covers what")[1].split("\n## ")[0]
        for folder in sorted({p.split("/")[0] for p in stage_public.classify(ROOT)[0] if "/" in p}):
            self.assertEqual(table.count("`%s/`" % folder), 1, folder)

    def test_the_form_asks_for_the_same_as_the_guide(self):
        """GitHub's forms have no parser here, so this looks at the text: three ticks, all needed."""
        with open(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", "masks.yml"), encoding="utf-8") as f:
            ticks = f.read().split("type: checkboxes")[1]
        self.assertEqual((ticks.count("- label:"), ticks.count("required: true")), (3, 3))


class SentIn(unittest.TestCase):
    def test_every_file_is_complete(self):
        folder = os.path.join(ROOT, "contributed")
        for name in sorted(os.listdir(folder)):
            if name not in ("README.md", "tried.json", ".DS_Store"):       # tried.json: what people report, checked by tools/build_site.py
                self.assertEqual(contributed.check_file(os.path.join(folder, name)), [], name)

    def test_the_example_in_the_readme_is_complete(self):
        with open(os.path.join(ROOT, "contributed", "README.md"), encoding="utf-8") as f:
            examples = [json.loads(x.split("```")[0]) for x in f.read().split("```json\n")[1:]]
        self.assertEqual([contributed.check(x) for x in examples if "masks" in x], [[]])


if __name__ == "__main__":
    unittest.main()
