"""Name resolution without ROM files: aliases, ambiguity, precedence, no guessing."""
import os
import shutil
import tempfile
import unittest

from wpcmask.inventory import resolve

from tests.inventory import helpers

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CATALOGUE = os.path.join(REPO, "catalogue")


class ResolveSyntheticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="wpcinv-resolve-")
        _, cls.out, _ = helpers.build_synthetic(cls.base)
        cls.index = resolve.load_index(cls.out)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, True)

    def resolved(self, text):
        result = resolve.resolve(self.index, text)
        self.assertEqual(result["status"], "resolved", (text, result))
        return result["match"]

    def test_set_name_forms(self):
        for text in ("cq_21h", "cq 21h", "CQ-21H", "pinmame:cq_21h"):
            match = self.resolved(text)
            self.assertEqual((match["romset_id"], match["revision_id"], match["title_id"]),
                             ("pinmame:cq_21h", "comet-quest@2.1h", "comet-quest"), text)

    def test_long_name_and_revision_forms(self):
        for text in ("Comet Quest (2.1H)", "comet quest 2.1h", "comet-quest@2.1h", "CQ 2.1H"):
            self.assertEqual(self.resolved(text)["revision_id"], "comet-quest@2.1h", text)

    def test_title_names_and_aliases(self):
        for text in ("The Harbor Blast", "Harbor Blast", "Harbor Blast, The", "hb", "the-harbor-blast"):
            match = self.resolved(text)
            self.assertEqual((match["kind"], match["id"]), ("title", "the-harbor-blast"), text)

    def test_unique_bare_label(self):
        self.assertEqual(self.resolved("2.1H")["revision_id"], "comet-quest@2.1h")

    def test_ambiguous_label(self):
        result = resolve.resolve(self.index, "1.0")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual([c["revision_id"] for c in result["candidates"]],
                         ["night-train@1.0", "the-harbor-blast@1.0"])
        self.assertIsNone(result["match"])

    def test_no_guessing(self):
        for text in ("Comet", "Comet Quest 2", "cq_2", "harbour blast", ""):
            self.assertEqual(resolve.resolve(self.index, text)["status"], "unresolved", text)


class AmbiguityTests(unittest.TestCase):
    def test_alias_shared_by_two_titles(self):
        titles = [
            {"title_id": "kite-run", "name": "Kite Run", "aliases": [{"alias": "KR", "kind": "pinmame-game-prefix"}]},
            {"title_id": "king-rex", "name": "King Rex", "aliases": [{"alias": "kr", "kind": "pinmame-game-prefix"}]},
        ]
        index = resolve.Index(titles, [], [])
        result = resolve.resolve(index, "kr")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(sorted(c["id"] for c in result["candidates"]), ["king-rex", "kite-run"])
        self.assertEqual(resolve.resolve(index, "Kite Run")["match"]["id"], "kite-run")

    def test_normalise(self):
        self.assertEqual(resolve.normalise("  Smith & Sons' (1.0) "), "smith and sons 1.0")
        self.assertEqual(resolve.normalise("tz_94h"), resolve.normalise("TZ 94H"))


def _title(title_id, name, prefix):
    return {"title_id": title_id, "name": name, "pinmame_name": name,
            "aliases": [{"alias": prefix, "kind": "pinmame-game-prefix"}]}


def _revision(title_id, label, set_name):
    token = label.split()[0]
    return {"revision_id": "%s@%s" % (title_id, label.lower().replace(" ", "-")), "title_id": title_id,
            "romset_id": "pinmame:" + set_name, "release_label": label, "version_token": token}


def _romset(title_id, label, set_name, name):
    return {"romset_id": "pinmame:" + set_name, "set_name": set_name, "long_name": "%s (%s)" % (name, label),
            "title_id": title_id, "revision_id": "%s@%s" % (title_id, label.lower().replace(" ", "-"))}


def precedence_index():
    """Invented titles that reproduce the collisions of real labels: a full label of one revision is
    the version token of another (LH-6 / LH-6 Coin Play), a set name normalises to an alias plus a
    version token (rw_ifpa), and the same full label exists under two titles."""
    sets = [("river-run", "River Run", "rw", "LH-6", "rw_lh6"), ("river-run", "River Run", "rw", "LH-6 Coin Play", "rw_lh6c"),
            ("river-run", "River Run", "rw", "L-5", "rw_l5"), ("river-run", "River Run", "rw", "IFPA rules", "rw_ifpa"),
            ("river-run", "River Run", "rw", "IFPA rules LED Ghost Fix", "rw_ifpag"),
            ("lamp-shade", "Lamp Shade", "ls", "LH-6", "ls_lh6")]
    titles = [_title("river-run", "River Run", "rw"), _title("lamp-shade", "Lamp Shade", "ls")]
    revisions = [_revision(t, label, s) for t, _, _, label, s in sets]
    romsets = [_romset(t, label, s, name) for t, name, _, label, s in sets]
    return resolve.Index(titles, revisions, romsets)


class PrecedenceTests(unittest.TestCase):
    def setUp(self):
        self.index = precedence_index()

    def check(self, text, tier, revision_id):
        result = resolve.resolve(self.index, text)
        self.assertEqual(result["status"], "resolved", (text, result))
        self.assertEqual((result["match_tier"], result["match"]["revision_id"]), (tier, revision_id), text)
        return result

    def test_exact_identifiers_beat_version_tokens(self):
        result = self.check("river-run@lh-6", "exact-id", "river-run@lh-6")
        self.assertEqual([c["id"] for c in result["lower_precedence_candidates"]], ["river-run@lh-6-coin-play"])
        self.assertEqual(result["lower_precedence_candidates"][0]["tier"], "version-token")
        self.check("pinmame:rw_lh6", "exact-id", "river-run@lh-6")
        self.check("rw_lh6", "exact-id", "river-run@lh-6")
        self.check("RW_LH6", "exact-id", "river-run@lh-6")

    def test_long_name_beats_version_token(self):
        result = self.check("River Run (LH-6)", "identifier", "river-run@lh-6")
        self.assertEqual(result["match"]["romset_id"], "pinmame:rw_lh6")
        self.check("River Run (LH-6 Coin Play)", "identifier", "river-run@lh-6-coin-play")

    def test_set_name_that_looks_like_alias_and_token(self):
        result = self.check("rw_ifpa", "exact-id", "river-run@ifpa-rules")
        self.assertEqual(result["match"]["romset_id"], "pinmame:rw_ifpa")
        self.check("rw ifpa", "identifier", "river-run@ifpa-rules")

    def test_full_label_beats_version_token(self):
        self.check("RW LH-6", "name-or-label", "river-run@lh-6")
        self.check("RW LH-6 Coin Play", "name-or-label", "river-run@lh-6-coin-play")
        self.check("RW IFPA rules", "name-or-label", "river-run@ifpa-rules")

    def test_weaker_tier_never_breaks_a_tie(self):
        result = resolve.resolve(self.index, "LH-6")
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["match_tier"], "name-or-label")
        self.assertEqual([c["revision_id"] for c in result["candidates"]], ["lamp-shade@lh-6", "river-run@lh-6"])

    def test_version_token_alone_is_ambiguous_when_shared(self):
        result = resolve.resolve(self.index, "IFPA")
        self.assertEqual((result["status"], result["match_tier"]), ("ambiguous", "version-token"))
        self.assertEqual([c["revision_id"] for c in result["candidates"]],
                         ["river-run@ifpa-rules", "river-run@ifpa-rules-led-ghost-fix"])
        self.assertEqual(resolve.resolve(self.index, "RW IFPA")["status"], "resolved")  # set name rw_ifpa

    def test_every_identifier_resolves_to_itself(self):
        for romset in self.index.romsets.values():
            for text in (romset["romset_id"], romset["set_name"], romset["long_name"]):
                result = resolve.resolve(self.index, text)
                self.assertEqual((result["status"], result["match"]["romset_id"]), ("resolved", romset["romset_id"]),
                                 text)
        for revision_id in self.index.revisions:
            result = resolve.resolve(self.index, revision_id)
            self.assertEqual((result["status"], result["match"]["revision_id"]), ("resolved", revision_id))


@unittest.skipUnless(os.path.isfile(os.path.join(CATALOGUE, "romsets.json")), "committed catalogue not present")
class CommittedCatalogueResolveTests(unittest.TestCase):
    """Regression tests on the committed catalogue: exact identifiers must resolve."""

    @classmethod
    def setUpClass(cls):
        cls.index = resolve.load_index(CATALOGUE)

    def test_starting_sample(self):
        for text, revision_id in (("ww_lh6", "white-water@lh-6"), ("White Water (LH-6)", "white-water@lh-6"),
                                  ("white-water@lh-6", "white-water@lh-6"), ("taf_l5", "the-addams-family@l-5"),
                                  ("the-addams-family@l-5", "the-addams-family@l-5"),
                                  ("Addams Family, The (L-5)", "the-addams-family@l-5"),
                                  ("ft_l5", "fish-tales@l-5"), ("Fish Tales (L-5)", "fish-tales@l-5"),
                                  ("tz_ifpa", "twilight-zone@ifpa-rules"), ("tz_92", "twilight-zone@9.2"),
                                  ("tz 94h", "twilight-zone@9.4h"), ("Twilight Zone (9.4H)", "twilight-zone@9.4h"),
                                  ("TZ 9.4H", "twilight-zone@9.4h")):
            result = resolve.resolve(self.index, text)
            self.assertEqual(result["status"], "resolved", (text, result["candidates"]))
            self.assertEqual(result["match"]["revision_id"], revision_id, text)

    def test_every_catalogue_identifier_resolves(self):
        long_names = {}
        for romset in self.index.romsets.values():
            long_names.setdefault(resolve.normalise(romset["long_name"]), []).append(romset["romset_id"])
        failures = []
        for romset in self.index.romsets.values():
            texts = [romset["romset_id"], romset["set_name"]]
            if len(long_names[resolve.normalise(romset["long_name"])]) == 1:
                texts.append(romset["long_name"])
            for text in texts:
                result = resolve.resolve(self.index, text)
                if result["status"] != "resolved" or result["match"]["romset_id"] != romset["romset_id"]:
                    failures.append(text)
        for revision_id in self.index.revisions:
            result = resolve.resolve(self.index, revision_id)
            if result["status"] != "resolved" or result["match"]["revision_id"] != revision_id:
                failures.append(revision_id)
        for title_id in self.index.titles:
            result = resolve.resolve(self.index, title_id)
            if result["status"] != "resolved" or result["match"]["title_id"] != title_id:
                failures.append(title_id)
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
