"""Integration tests against a real PinMAME snapshot. Skipped unless WPC_PINMAME_ROOT is set.

WPC_PINMAME_ROOT must point at a PinMAME checkout (or extracted snapshot) containing
``src/wpc``. Nothing from the snapshot is copied into the repository by these tests.
"""
import os
import re
import shutil
import tempfile
import unittest

from wpcmask.inventory import build, extract, jsonutil, resolve, validate

ROOT = os.environ.get("WPC_PINMAME_ROOT")
PINNED_COMMIT = "3c645a73e4747703af85516939927577fa52d113"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CATALOGUE = os.path.join(REPO, "catalogue")


def tree_state(root):
    """(mtime, size, mode) of every entry under ``root``, .git included."""
    state = {}
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files + dirs):
            path = os.path.join(base, name)
            info = os.lstat(path)
            state[os.path.relpath(path, root)] = (info.st_mtime_ns, info.st_size, info.st_mode)
    return state


@unittest.skipUnless(ROOT, "WPC_PINMAME_ROOT not set")
class PinmameSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="wpcinv-pinmame-")
        cls.first = os.path.join(cls.base, "first")
        cls.second = os.path.join(cls.base, "second")
        for out in (cls.first, cls.second):
            os.makedirs(out)
            for name in ("evidence-status.json", "manual-revisions.json"):
                if os.path.isfile(os.path.join(CATALOGUE, name)):
                    shutil.copy(os.path.join(CATALOGUE, name), out)
        cls.state_before = tree_state(ROOT)
        cls.commit = build.git_commit(ROOT)
        label = "pinmame-3c645a7" if cls.commit == PINNED_COMMIT else "pinmame-under-test"
        commit_arg = None if cls.commit else "0000000"
        for out in (cls.first, cls.second):
            build.build_catalogue(ROOT, out, "2026-12-21", label, source_repo="https://github.com/vpinball/pinmame",
                                  source_commit=cls.commit or commit_arg)
        cls.state_after = tree_state(ROOT)
        cls.romsets = dict((r["set_name"], r) for r in jsonutil.read_json(os.path.join(cls.first, "romsets.json"))["items"])
        cls.review = dict((i["id"], i) for i in jsonutil.read_json(os.path.join(cls.first, "review-queue.json"))["items"])
        cls.revisions = dict((r["revision_id"], r)
                             for r in jsonutil.read_json(os.path.join(cls.first, "revisions.json"))["items"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, True)

    def test_twilight_zone_revisions_are_distinct(self):
        tz92, tz94h = self.romsets["tz_92"], self.romsets["tz_94h"]
        self.assertEqual(tz92["revision_id"], "twilight-zone@9.2")
        self.assertEqual(tz94h["revision_id"], "twilight-zone@9.4h")
        self.assertNotEqual(tz92["revision_id"], tz94h["revision_id"])
        self.assertNotEqual(tz92["program_chips"][0]["sha1"], tz94h["program_chips"][0]["sha1"])
        self.assertNotEqual(tz92["program_image_id"], tz94h["program_image_id"])
        self.assertEqual(tz94h["parent_set"], "tz_92")
        self.assertEqual(tz94h["parent_romset_id"], "pinmame:tz_92")
        for record in (tz92, tz94h):
            self.assertEqual(record["title_id"], "twilight-zone")
            self.assertEqual(record["game_data"]["generation_flags"], ["GEN_WPCFLIPTRON"])
            self.assertEqual((record["display"]["width"], record["display"]["height"]), (128, 32))
            self.assertEqual((record["scope"]["decision"], record["scope"]["group"]),
                             ("qualify-first", "wpc-fliptronics"))
        self.assertEqual(self.revisions["twilight-zone@9.4h"]["release_class_confidence"], "low")
        self.assertEqual(self.revisions["twilight-zone@9.2"]["release_class"], "unknown")

    def test_rebuild_is_byte_identical(self):
        names = sorted(os.listdir(self.first))
        self.assertEqual(names, sorted(os.listdir(self.second)))
        for name in names:
            with open(os.path.join(self.first, name), "rb") as a, open(os.path.join(self.second, name), "rb") as b:
                self.assertEqual(a.read(), b.read(), name)

    def test_every_romstart_occurrence_is_accounted_for(self):
        pattern = re.compile(r"\bWPC_ROMSTART(?:NV)?\b")
        expected = []
        wpc = os.path.join(ROOT, "src", "wpc")
        for directory, subdirs, files in os.walk(wpc):
            subdirs[:] = [d for d in subdirs if not d.startswith(".")]
            for name in files:
                if name.startswith("."):
                    continue
                path = os.path.join(directory, name)
                if os.path.islink(path):
                    continue
                with open(path, "rb") as handle:
                    data = handle.read()
                text = data.decode("utf-8", "replace") if b"WPC_ROMSTART" in data else ""
                relpath = os.path.relpath(path, ROOT).replace(os.sep, "/")
                for line_number, line in enumerate(text.split("\n"), 1):
                    for _ in pattern.finditer(line):
                        expected.append("%s:%d" % (relpath, line_number))
        exceptions = jsonutil.read_json(os.path.join(self.first, "exceptions.json"))
        accounting = exceptions["romstart_occurrences"]
        self.assertEqual(accounting["total"], len(expected))
        self.assertEqual(accounting["catalogued"] + accounting["exceptions"], accounting["total"])
        self.assertEqual(accounting["catalogued"], len(self.romsets))
        covered = [r["source_refs"]["rom_definition"] for r in self.romsets.values()]
        occurrence_kinds = ("commented-out-rom-definition", "macro-definition", "template-placeholder",
                            "disabled-rom-definition", "unterminated-rom-definition", "unparsed-rom-definition",
                            "rom-definition-without-game-definition", "duplicate-set-name",
                            "duplicate-game-definition", "unmatched-occurrence")
        covered += [e["ref"] for e in exceptions["items"] if e["kind"] in occurrence_kinds]
        self.assertEqual(sorted(covered), sorted(expected))

    def test_resolve_without_roms(self):
        index = resolve.load_index(self.first)
        self.assertEqual(resolve.resolve(index, "tz_94h")["match"]["romset_id"], "pinmame:tz_94h")
        self.assertEqual(resolve.resolve(index, "tz 94h")["match"]["romset_id"], "pinmame:tz_94h")
        self.assertEqual(resolve.resolve(index, "Twilight Zone (9.4H)")["match"]["revision_id"], "twilight-zone@9.4h")
        self.assertEqual(resolve.resolve(index, "TZ")["match"]["id"], "twilight-zone")
        self.assertEqual(resolve.resolve(index, "TZ 9.2")["match"]["revision_id"], "twilight-zone@9.2")

    def test_build_leaves_the_snapshot_untouched(self):
        changed = sorted(k for k in set(self.state_before) | set(self.state_after)
                         if self.state_before.get(k) != self.state_after.get(k))
        self.assertEqual(changed, [])

    def test_resolve_precedence_on_real_labels(self):
        index = resolve.load_index(self.first)
        for text, revision_id in (("ww_lh6", "white-water@lh-6"), ("White Water (LH-6)", "white-water@lh-6"),
                                  ("white-water@lh-6", "white-water@lh-6"), ("taf_l5", "the-addams-family@l-5"),
                                  ("the-addams-family@l-5", "the-addams-family@l-5"),
                                  ("Fish Tales (L-5)", "fish-tales@l-5"), ("tz_ifpa", "twilight-zone@ifpa-rules")):
            result = resolve.resolve(index, text)
            self.assertEqual((result["status"], result["match"]["revision_id"]), ("resolved", revision_id), text)

    def test_generation_flag_date_conflicts_are_queued(self):
        for title_id, flag in (("hurricane", "GEN_WPCFLIPTRON"), ("the-party-zone", "GEN_WPCFLIPTRON")):
            item = self.review["generation-date-conflict:" + title_id]
            self.assertEqual(item["details"]["flag"], flag)
            self.assertIn("GEN_WPCDMD", item["details"]["date_inside"])
        self.assertNotIn("generation-date-conflict:twilight-zone", self.review)

    def test_commented_program_images_of_catalogued_sets_are_queued(self):
        for set_name in ("dm_lx4c", "dm_h6c", "tom_13c", "taf_l5c", "cftbl_l4c", "jd_l1d", "sttng_x8", "tafg_i3bs",
                         "jy_12c"):
            self.assertIn("commented-program-image-differs:pinmame:" + set_name, self.review)
        self.assertEqual(len(self.review["commented-program-image-differs:pinmame:dm_lx4c"]["details"][
            "commented_program_chips"]), 2)

    def test_catalogue_validates(self):
        self.assertEqual(validate.validate_catalogue(self.first)["errors"], [])

    def test_committed_catalogue_matches_pinned_rebuild(self):
        if self.commit != PINNED_COMMIT:
            self.skipTest("WPC_PINMAME_ROOT is not the pinned commit")
        manifest = jsonutil.read_json(os.path.join(self.first, "build-manifest.json"))
        for name in sorted(manifest["outputs"]) + ["build-manifest.json"]:
            with open(os.path.join(self.first, name), "rb") as a, open(os.path.join(CATALOGUE, name), "rb") as b:
                self.assertEqual(a.read(), b.read(), name)

    def test_extract_reads_only_src_wpc(self):
        facts = extract.extract(ROOT)
        self.assertTrue(all(path.startswith("src/wpc/") for path in facts["loader"].read))


if __name__ == "__main__":
    unittest.main()
