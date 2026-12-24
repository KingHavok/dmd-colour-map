"""Catalogue build on the synthetic tree: records, scope, accounting, determinism, validation."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from wpcmask.inventory import build, jsonutil, schema_check, validate

from tests.inventory import helpers, synthetic_source
from tests.inventory.helpers import TempDirMixin, items_by, load


class SyntheticCatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="wpcinv-build-")
        cls.root, cls.out, cls.summary = helpers.build_synthetic(cls.base)
        cls.titles = items_by(cls.out, "titles.json", "title_id")
        cls.revisions = items_by(cls.out, "revisions.json", "revision_id")
        cls.romsets = items_by(cls.out, "romsets.json", "set_name")
        cls.review = items_by(cls.out, "review-queue.json", "id")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, True)

    def test_romstart_accounting(self):
        exceptions = load(self.out, "exceptions.json")
        self.assertEqual(exceptions["romstart_occurrences"], {"total": 19, "catalogued": 13, "exceptions": 6})
        kinds = sorted((e["kind"], e["ref"]) for e in exceptions["items"])
        self.assertEqual(kinds, [
            ("commented-out-rom-definition", "src/wpc/sims/wpc/full/comet.c:35"),
            ("disabled-game-definition", "src/wpc/sims/wpc/full/comet.c:40"),
            ("disabled-rom-definition", "src/wpc/sims/wpc/full/comet.c:38"),
            ("macro-definition", "src/wpc/wpc.h:4"),
            ("macro-definition", "src/wpc/wpc.h:6"),
            ("rom-definition-without-game-definition", "src/wpc/sims/wpc/full/others.c:51"),
            ("template-placeholder", "src/wpc/sims/template/tmpl.c:3"),
        ])
        self.assertEqual(len(self.romsets), 13)

    def test_titles_and_ids(self):
        self.assertEqual(sorted(self.titles), ["comet-quest", "garage-spin", "night-train", "rocket-alley",
                                               "synthetic-test-fixture-board", "the-harbor-blast"])
        harbor = self.titles["the-harbor-blast"]
        self.assertEqual(harbor["name"], "The Harbor Blast")
        self.assertEqual(sorted(a["alias"] for a in harbor["aliases"]), ["Harbor Blast", "Harbor Blast, The", "hb"])
        comet = self.titles["comet-quest"]
        self.assertEqual(comet["model_number"], "SYN-901")
        self.assertEqual(comet["root_romset"], "pinmame:cq_20")
        self.assertEqual((comet["display"]["width"], comet["display"]["height"]), (128, 32))
        self.assertEqual(comet["generation"]["flags"], ["GEN_WPCFLIPTRON"])
        self.assertEqual(self.romsets["cq_21h"]["revision_id"], "comet-quest@2.1h")
        self.assertEqual(self.romsets["cq_21h"]["parent_romset_id"], "pinmame:cq_20")
        self.assertTrue(self.romsets["cq_21h"]["parent_in_catalogue"])

    def test_revisions_are_distinct_program_images(self):
        a, b = self.romsets["cq_20"], self.romsets["cq_21h"]
        self.assertNotEqual(a["program_image_id"], b["program_image_id"])
        self.assertNotEqual(a["program_chips"][0]["sha1"], b["program_chips"][0]["sha1"])
        self.assertEqual(self.summary["counts"]["program_images"]["total"], 12)
        self.assertEqual(self.summary["counts"]["revisions"]["total"], 13)

    def test_scope(self):
        expected = {"comet-quest": ("qualify-first", "wpc-fliptronics"), "night-train": ("qualify-first", "wpc-dmd"),
                    "the-harbor-blast": ("tracked-separately", "wpc-security"), "garage-spin": ("review", "wpc-dmd"),
                    "rocket-alley": ("excluded", None), "synthetic-test-fixture-board": ("excluded", None)}
        for title_id, (decision, group) in expected.items():
            scope = self.titles[title_id]["scope"]
            self.assertEqual((scope["decision"], scope["group"]), (decision, group), title_id)
        self.assertEqual(self.romsets["hb_x1"]["scope"]["decision"], "excluded")
        self.assertEqual(self.romsets["hb_x1"]["scope"]["rules"], ["other-display-size"])
        self.assertEqual(self.romsets["hb_x1"]["game_data"]["identifier"], "hbxGameData")
        self.assertEqual(self.romsets["nt_20"]["game_data"]["identifier"], "ntLateGameData")
        self.assertEqual(self.romsets["gs_01"]["game_data"]["identifier"], "ntLateGameData")
        rules_seen = [r["rule"] for r in self.titles["garage-spin"]["scope"]["reasons"]]
        self.assertEqual(rules_seen, ["community-or-homebrew-title", "year-unknown"])
        exclusions = load(self.out, "exclusions.json")
        self.assertEqual(sorted(p["id"] for p in exclusions["platforms"]),
                         ["GEN_LATERBOARD", "GEN_ODDBOARD", "src/wpc/otherbrd.c"])
        self.assertTrue(all(p["reason"] == "not WPC" for p in exclusions["platforms"]))

    def test_release_classes(self):
        expected = {
            "comet-quest@2.0": ("unknown", "none"),
            "comet-quest@2.1h": ("home", "low"),
            "comet-quest@1.9-prototype": ("prototype", "medium"),
            "comet-quest@2.2-led-ghost-fix": ("community-modification", "medium"),
            "comet-quest@2.0-german": ("regional", "medium"),
        }
        for rid, value in expected.items():
            revision = self.revisions[rid]
            self.assertEqual((revision["release_class"], revision["release_class_confidence"]), value, rid)
        self.assertEqual(self.revisions["comet-quest@2.2-led-ghost-fix"]["origin"], "community")
        self.assertEqual(self.revisions["comet-quest@2.0-german"]["languages_stated"], ["German"])
        self.assertIn("release-class-low-confidence:comet-quest@2.1h", self.review)
        self.assertIn("release-class-unknown:comet-quest@2.0", self.review)

    def test_alias_group(self):
        groups = load(self.out, "romsets.json")["alias_groups"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["romsets"], ["pinmame:cq_20", "pinmame:cq_20g"])
        self.assertEqual(groups[0]["display_equivalence"], "unreviewed")
        self.assertEqual(groups[0]["supporting_chips"], "differ")
        self.assertEqual(self.romsets["cq_20"]["display_equivalent_candidates"], ["pinmame:cq_20g"])
        self.assertIn("display-equivalence-unreviewed:" + groups[0]["alias_group_id"], self.review)
        # aliases are linked, never merged
        self.assertIn("comet-quest@2.0", self.revisions)
        self.assertIn("comet-quest@2.0-german", self.revisions)

    def test_review_queue(self):
        for key in ("label-missing:pinmame:tfx_1", "title-scope-review:garage-spin", "year-unknown:pinmame:gs_01",
                    "documented-without-simulator-entry:cq_18", "documented-without-simulator-entry:WPC-999"):
            self.assertIn(key, self.review)
        documented = self.review["documented-without-simulator-entry:cq_18"]
        self.assertEqual(documented["details"]["kinds"], ["commented-driver-registration", "commented-rom-definition"])
        self.assertEqual(documented["details"]["title_id"], "comet-quest")

    def test_supporting_chips_are_shared(self):
        document = load(self.out, "romsets.json")
        sets = dict((s["supporting_chip_set_id"], s) for s in document["supporting_chip_sets"])
        shared = sets[self.romsets["cq_20"]["supporting_chip_set"]]
        self.assertIn("pinmame:cq_21h", shared["used_by"])
        self.assertEqual(shared["macro_refs"]["SYN_LOAD"], "src/wpc/snd.h:2")

    def test_manifest_and_coverage(self):
        manifest = load(self.out, "build-manifest.json")
        self.assertEqual(manifest["source"]["commit"], synthetic_source.SYN_COMMIT)
        self.assertEqual(manifest["source"]["commit_source"], "argument")
        self.assertIn("--source-root <PINMAME_SNAPSHOT>", manifest["extraction_command"])
        paths = [f["path"] for f in manifest["files"]]
        self.assertIn("src/wpc/driver.c", paths)
        self.assertEqual(paths, sorted(paths))
        with open(os.path.join(self.out, "coverage.md"), encoding="utf-8") as handle:
            coverage = handle.read()
        self.assertIn("Catalogue date: **2026-01-02**", coverage)
        self.assertIn("| qualify-first | official | 2 of 6 |", coverage)
        rows = dict(((r["scope"], r["origin"]), r) for r in self.summary["coverage"]["rows"])
        self.assertEqual(rows[("qualify-first", "all")]["emulator_sets"], 8)
        self.assertEqual(rows[("qualify-first", "all")]["identified_local_sets"], {"count": 0, "denominator": 8})

    def test_no_build_paths_in_output(self):
        for name in os.listdir(self.out):
            with open(os.path.join(self.out, name), encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn(self.base, text, name)
            self.assertNotIn(os.path.expanduser("~"), text, name)

    def test_validate(self):
        result = validate.validate_catalogue(self.out)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["valid"])

    def test_no_generation_date_conflict_in_base_tree(self):
        self.assertFalse([k for k in self.review if k.startswith("generation-date-conflict:")])
        self.assertFalse([k for k in self.review if k.startswith("game-data-link:")])

    def test_recipe_and_scene_cells_have_denominators(self):
        with open(os.path.join(self.out, "coverage.md"), encoding="utf-8") as handle:
            coverage = handle.read()
        self.assertIn("| 0 of 0 | 0 of 0 (no target verified) |", coverage)
        manifest = load(self.out, "build-manifest.json")
        self.assertNotIn("--evidence-status", manifest["extraction_command"])
        self.assertEqual(manifest["inputs"], {"evidence_status": None, "evidence_status_sha256": None,
                                              "manual_revisions": None, "manual_revisions_sha256": None})


class OddConstructTests(TempDirMixin, unittest.TestCase):
    """Constructs the linker or labeller cannot place become exceptions and review items, not build failures."""

    def build(self, relpath, old, new):
        texts = {"src/wpc/sims/wpc/full/others.c": synthetic_source.others_c(),
                 "src/wpc/sims/wpc/full/comet.c": synthetic_source.comet_c(),
                 "src/wpc/driver.c": synthetic_source.DRIVER_C}
        self.assertIn(old, texts[relpath])
        _, out, summary = helpers.build_synthetic(self.make_temp(), {relpath: texts[relpath].replace(old, new)})
        self.assertEqual(validate.validate_catalogue(out)["errors"], [])
        return out, summary

    def test_missing_layout(self):
        out, _ = self.build("src/wpc/sims/wpc/full/others.c",
                            "static core_tGameData ntGameData = { GEN_WPCDMD, wpc_dispDMD };",
                            "static core_tGameData ntGameData = { GEN_WPCDMD, nt_dispInvented };")
        romsets = items_by(out, "romsets.json", "set_name")
        nt = romsets["nt_10"]
        self.assertEqual(nt["display"]["kind"], "unresolved")
        self.assertIn("not found", nt["game_data"]["problem"])
        self.assertEqual((nt["scope"]["decision"], nt["scope"]["rules"]), ("review", ["game-data-link"]))
        title = items_by(out, "titles.json", "title_id")["night-train"]
        self.assertEqual(title["display"]["kind"], "unresolved")
        self.assertEqual(title["scope"]["decision"], "review")
        self.assertIn("game-data-link", [r["rule"] for r in title["scope"]["reasons"]])
        review = items_by(out, "review-queue.json", "id")
        self.assertIn("game-data-link:pinmame:nt_10", review)
        self.assertIn("title-scope-review:night-train", review)
        kinds = [(e["kind"], e.get("facts", {}).get("set")) for e in load(out, "exceptions.json")["items"]]
        self.assertIn(("game-data-link", "nt_10"), kinds)

    def test_unrecognised_init_selection(self):
        out, _ = self.build(
            "src/wpc/sims/wpc/full/others.c",
            'core_gameData = strncasecmp(Machine->gamedrv->name, "hb_x1", 5) ? &hbGameData : &hbxGameData;',
            'if (!strcmp(Machine->gamedrv->name, "hb_x1")) core_gameData = &hbxGameData; '
            'else core_gameData = &hbGameData;')
        romsets = items_by(out, "romsets.json", "set_name")
        for set_name in ("hb_10", "hb_x1"):
            self.assertEqual(romsets[set_name]["display"]["kind"], "unresolved", set_name)
            self.assertEqual(romsets[set_name]["scope"]["decision"], "review", set_name)
            self.assertIn("game-data-link:pinmame:" + set_name, items_by(out, "review-queue.json", "id"))
        self.assertEqual(items_by(out, "titles.json", "title_id")["the-harbor-blast"]["scope"]["decision"], "review")

    def test_label_without_letters_or_digits(self):
        out, _ = self.build("src/wpc/sims/wpc/full/others.c", '"Garage Spin (0.1)"', '"Garage Spin (?)"')
        romset = items_by(out, "romsets.json", "set_name")["gs_01"]
        self.assertEqual(romset["revision_id"], "garage-spin@set-gs-01")
        review = items_by(out, "review-queue.json", "id")
        self.assertEqual(review["label-unusable:pinmame:gs_01"]["details"], {"label": "?"})
        self.assertNotIn("label-missing:pinmame:gs_01", review)

    def test_commented_definition_with_other_program_chip(self):
        _, crc, sha1 = synthetic_source.digest_args("cq_p21h_old")
        comet = synthetic_source.comet_c()
        same = "// WPC_ROMSTART(cq, 20, \"cq_main_20.rom\", 0x400, %s)" % synthetic_source.digest_args("cq_p20")[0]
        other = "/* WPC_ROMSTART(cq, 21h, \"cq_main_21h_old.rom\", 0x400, %s) */" % \
            synthetic_source.digest_args("cq_p21h_old")[0]
        out, summary = self.build("src/wpc/sims/wpc/full/comet.c", "/* two program chips */",
                                  same + "\n" + other + "\n/* two program chips */")
        review = items_by(out, "review-queue.json", "id")
        item = review["commented-program-image-differs:pinmame:cq_21h"]
        self.assertEqual([(c["name"], c["crc32"], c["sha1"]) for c in item["details"]["commented_program_chips"]],
                         [("cq_main_21h_old.rom", crc, sha1)])
        self.assertEqual(item["details"]["catalogued_program_chip"]["crc32"],
                         synthetic_source.digest_args("cq_p21h")[1])
        self.assertNotIn("commented-program-image-differs:pinmame:cq_20", review)
        self.assertEqual(summary["counts"]["romstart_occurrences"], {"total": 21, "catalogued": 13, "exceptions": 8})

    def test_generation_flag_against_gen_h_dates(self):
        driver_line = "DRIVER(cq,20)       //SYN-901: 05/93 W Comet Quest (2.0)"
        out, _ = self.build("src/wpc/driver.c", driver_line, driver_line.replace("05/93", "08/91"))
        item = items_by(out, "review-queue.json", "id")["generation-date-conflict:comet-quest"]
        self.assertEqual(item["details"]["flag"], "GEN_WPCFLIPTRON")
        self.assertEqual(item["details"]["earliest_date"], "1991-08")
        self.assertEqual(item["details"]["flag_range"], ["1992-01", "1993-06"])
        self.assertEqual(item["details"]["date_inside"], {"GEN_WPCDMD": ["1991-04", "1991-09"]})
        self.assertEqual(item["refs"], ["src/wpc/driver.c:3", "src/wpc/gen.h:6", "src/wpc/gen.h:7"])
        # the scope group still follows the emulator flag
        title = items_by(out, "titles.json", "title_id")["comet-quest"]
        self.assertEqual((title["scope"]["decision"], title["scope"]["group"]), ("qualify-first", "wpc-fliptronics"))
        # a date before every stated range is not a conflict with another generation
        out, _ = self.build("src/wpc/driver.c", driver_line, driver_line.replace("05/93", "08/90"))
        self.assertNotIn("generation-date-conflict:comet-quest", items_by(out, "review-queue.json", "id"))


class DeterminismAndInputsTests(TempDirMixin, unittest.TestCase):
    def test_build_twice_is_byte_identical(self):
        base = self.make_temp()
        _, first, _ = helpers.build_synthetic(base, out_name="one")
        _, second, _ = helpers.build_synthetic(base, out_name="two")
        names = sorted(os.listdir(first))
        self.assertEqual(names, sorted(os.listdir(second)))
        self.assertIn("coverage.md", names)
        for name in names:
            with open(os.path.join(first, name), "rb") as a, open(os.path.join(second, name), "rb") as b:
                self.assertEqual(a.read(), b.read(), name)

    def test_commit_rules(self):
        base = self.make_temp()
        root = os.path.join(base, "tree")
        synthetic_source.write_tree(root)
        out = os.path.join(base, "out")
        with self.assertRaises(build.BuildError):
            build.build_catalogue(root, out, helpers.DATE, helpers.LABEL)
        with self.assertRaises(build.BuildError):
            build.build_catalogue(root, out, helpers.DATE, helpers.LABEL, source_commit="not-hex")
        with self.assertRaises(build.BuildError):
            build.build_catalogue(root, out, "2026/01/02", helpers.LABEL, source_commit=synthetic_source.SYN_COMMIT)
        with mock.patch.object(build, "git_commit", return_value="f" * 40):
            with self.assertRaises(build.BuildError):
                build.resolve_commit(root, "0123456")
            self.assertEqual(build.resolve_commit(root, "fffffff"), ("f" * 40, "git"))
            self.assertEqual(build.resolve_commit(root, None), ("f" * 40, "git"))

    def test_evidence_status_counts(self):
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": ["pinmame:cq_20"], "revisions_captured": ["comet-quest@2.0"],
                    "scenes_labelled": [], "recipes_verified": []}
        _, out, summary = helpers.build_synthetic(self.make_temp(), evidence=evidence)
        rows = dict(((r["scope"], r["origin"]), r) for r in summary["coverage"]["rows"])
        self.assertEqual(rows[("qualify-first", "official")]["identified_local_sets"]["count"], 1)
        self.assertEqual(rows[("qualify-first", "official")]["revisions_captured"]["count"], 1)
        self.assertEqual(summary["evidence_status"]["note"], "synthetic")
        self.assertEqual(load(out, "build-manifest.json")["inputs"]["evidence_status"], "evidence-status.json")

    def test_scene_and_recipe_denominators(self):
        target = "reference-binary-lsb0-crc32-v1"
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": [], "revisions_captured": [],
                    "scenes_defined": [{"scene_id": "s-attract", "revision_ids": ["comet-quest@2.0"]},
                                       {"scene_id": "s-score", "revision_ids": ["comet-quest@2.0", "comet-quest@2.1h"]},
                                       {"scene_id": "s-match", "revision_ids": ["comet-quest@2.1h"]},
                                       {"scene_id": "s-harbor", "revision_ids": ["the-harbor-blast@1.0"]}],
                    "scenes_labelled": [{"scene_id": "s-attract", "revision_ids": ["comet-quest@2.0"]},
                                        {"scene_id": "s-score", "revision_ids": ["comet-quest@2.0"]}],
                    "recipes_defined": [{"recipe_id": "r-attract", "revision_ids": ["comet-quest@2.0"]},
                                        {"recipe_id": "r-score", "revision_ids": ["comet-quest@2.0"]},
                                        {"recipe_id": "r-harbor", "revision_ids": ["the-harbor-blast@1.0"]}],
                    "recipes_verified": [{"recipe_id": "r-attract", "target": target,
                                          "revision_ids": ["comet-quest@2.0"]}]}
        _, out, summary = helpers.build_synthetic(self.make_temp(), evidence=evidence)
        rows = dict(((r["scope"], r["origin"]), r) for r in summary["coverage"]["rows"])
        row = rows[("qualify-first", "official")]
        self.assertEqual(row["scenes_labelled"], {"count": 2, "denominator": 3})
        self.assertEqual(row["recipes_verified_by_target"], {"counts": {target: 1}, "denominator": 2})
        everything = rows[("all", "all")]
        self.assertEqual(everything["scenes_labelled"], {"count": 2, "denominator": 4})
        self.assertEqual(everything["recipes_verified_by_target"]["denominator"], 3)
        tracked = rows[("tracked-separately", "all")]
        self.assertEqual(tracked["recipes_verified_by_target"], {"counts": {}, "denominator": 1})
        self.assertEqual((summary["evidence_status"]["scenes_recorded"], summary["evidence_status"]["recipes_recorded"]),
                         (4, 3))
        with open(os.path.join(out, "coverage.md"), encoding="utf-8") as handle:
            coverage = handle.read()
        self.assertIn("| 2 of 3 | %s: 1 of 2 |" % target, coverage)
        self.assertIn("| 0 of 1 (no target verified) |", coverage)
        self.assertEqual(validate.validate_catalogue(out)["errors"], [])

    def test_labelled_scenes_count_in_their_own_denominator(self):
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": [], "revisions_captured": [], "recipes_verified": [],
                    "scenes_labelled": [{"scene_id": "s-attract", "revision_ids": ["comet-quest@2.0"]}]}
        _, _, summary = helpers.build_synthetic(self.make_temp(), evidence=evidence)
        row = [r for r in summary["coverage"]["rows"] if (r["scope"], r["origin"]) == ("all", "all")][0]
        self.assertEqual(row["scenes_labelled"], {"count": 1, "denominator": 1})

    def test_optional_inputs_are_in_the_manifest(self):
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": [], "revisions_captured": [], "scenes_labelled": [],
                    "recipes_verified": []}
        manual = {"schema": "wpc-manual-revisions/0.1", "kind": "manual-revisions", "note": "none", "items": []}
        _, out, _ = helpers.build_synthetic(self.make_temp(), evidence=evidence, manual=manual)
        manifest = load(out, "build-manifest.json")
        self.assertTrue(manifest["extraction_command"].endswith(
            "--evidence-status <EVIDENCE_STATUS_JSON> --manual-revisions <MANUAL_REVISIONS_JSON>"))
        for name, key in (("evidence-status.json", "evidence_status_sha256"),
                          ("manual-revisions.json", "manual_revisions_sha256")):
            with open(os.path.join(out, name), "rb") as handle:
                self.assertEqual(manifest["inputs"][key], hashlib.sha256(handle.read()).hexdigest())
        # the same inputs passed explicitly from elsewhere give the same manifest
        base = self.make_temp()
        root = os.path.join(base, "tree")
        synthetic_source.write_tree(root)
        other = os.path.join(base, "other")
        os.makedirs(other)
        build.build_catalogue(root, other, helpers.DATE, helpers.LABEL, source_repo="https://example.invalid/synthetic",
                              source_commit=synthetic_source.SYN_COMMIT,
                              evidence_path=os.path.join(out, "evidence-status.json"),
                              manual_path=os.path.join(out, "manual-revisions.json"))
        self.assertEqual(load(other, "build-manifest.json")["extraction_command"], manifest["extraction_command"])
        self.assertEqual(load(other, "build-manifest.json")["inputs"], manifest["inputs"])

    def test_manual_revisions(self):
        manual = {"schema": "wpc-manual-revisions/0.1", "kind": "manual-revisions", "note": "synthetic", "items": [{
            "manual_revision_id": "manual-comet-quest-2-4", "title_id": "comet-quest", "release_label": "2.4",
            "release_class": "production", "release_class_basis": "synthetic citation states it",
            "confidence": "low", "sources": [{"kind": "other", "citation": "synthetic test citation", "date": None}]}]}
        _, out, _ = helpers.build_synthetic(self.make_temp(), manual=manual)
        revisions = items_by(out, "revisions.json", "revision_id")
        self.assertEqual(revisions["comet-quest@2.4"]["source_kind"], "manual")
        self.assertIsNone(revisions["comet-quest@2.4"]["romset_id"])
        self.assertIn("comet-quest@2.4", items_by(out, "titles.json", "title_id")["comet-quest"]["revisions"])
        self.assertEqual(validate.validate_catalogue(out)["errors"], [])

    def test_invalid_manual_revisions_are_refused(self):
        manual = {"schema": "wpc-manual-revisions/0.1", "kind": "manual-revisions", "note": "", "items": [{
            "manual_revision_id": "manual-x", "title_id": "comet-quest", "release_label": "2.4",
            "release_class": "production", "release_class_basis": "x", "confidence": "low", "sources": []}]}
        with self.assertRaises(build.BuildError):
            helpers.build_synthetic(self.make_temp(), manual=manual)


def _git(args, cwd):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-c", "user.name=synthetic", "-c", "user.email=synthetic@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull] + args,
                          cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)


def _tree_state(root):
    state = {}
    for base, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(files + dirs):
            path = os.path.join(base, name)
            info = os.lstat(path)
            state[os.path.relpath(path, root)] = (info.st_mtime_ns, info.st_size, info.st_mode)
    return state


@unittest.skipUnless(shutil.which("git"), "git not available")
class SourceTreeIsReadOnlyTests(TempDirMixin, unittest.TestCase):
    def test_build_from_a_git_checkout_changes_nothing_in_it(self):
        base = self.make_temp()
        root = os.path.join(base, "tree")
        synthetic_source.write_tree(root)
        try:
            _git(["init", "-q"], root)
            _git(["add", "-A"], root)
            _git(["commit", "-q", "-m", "synthetic"], root)
            head = _git(["rev-parse", "HEAD"], root).stdout.decode("ascii").strip()
        except (OSError, subprocess.CalledProcessError) as exc:
            self.skipTest("cannot create a git repository here: %s" % exc)
        before = _tree_state(root)
        out = os.path.join(base, "out")
        build.build_catalogue(root, out, helpers.DATE, helpers.LABEL, source_commit=head[:7])
        self.assertEqual(_tree_state(root), before)
        self.assertEqual(load(out, "build-manifest.json")["source"]["commit"], head)


class SchemaTests(TempDirMixin, unittest.TestCase):
    def test_schema_rejects_bad_documents(self):
        _, out, _ = helpers.build_synthetic(self.make_temp())
        titles = load(out, "titles.json")
        self.assertEqual(schema_check.validate_document(titles, "titles"), [])
        broken = jsonutil.read_json(os.path.join(out, "titles.json"))
        del broken["items"][0]["scope"]
        broken["items"][1]["title_id"] = "Not A Slug"
        broken["items"][2]["surprise"] = 1
        errors = schema_check.validate_document(broken, "titles")
        self.assertTrue(any("missing scope" in e for e in errors), errors)
        self.assertTrue(any("does not match" in e for e in errors), errors)
        self.assertTrue(any("unexpected property surprise" in e for e in errors), errors)

    def test_validate_detects_tampering(self):
        _, out, _ = helpers.build_synthetic(self.make_temp())
        path = os.path.join(out, "titles.json")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n")
        errors = validate.validate_catalogue(out)["errors"]
        self.assertTrue(any("canonical form" in e for e in errors), errors)
        self.assertTrue(any("digest" in e for e in errors), errors)

    def test_validate_detects_a_stale_evidence_status(self):
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": [], "revisions_captured": ["comet-quest@2.0"], "scenes_labelled": [],
                    "recipes_verified": []}
        _, out, _ = helpers.build_synthetic(self.make_temp(), evidence=evidence)
        self.assertEqual(validate.validate_catalogue(out)["errors"], [])
        # Edited by hand after the build: coverage.md and summary.json no longer follow from it.
        edited = dict(evidence, revisions_captured=["comet-quest@2.0", "comet-quest@2.1h"])
        jsonutil.write_json(os.path.join(out, "evidence-status.json"), edited)
        result = validate.validate_catalogue(out)
        self.assertFalse(result["valid"])
        self.assertEqual([e for e in result["errors"] if e.startswith("stale:")],
                         ["stale: evidence-status.json changed since the build (SHA-256 differs from "
                          "build-manifest.json inputs); rebuild needed"])
        # A file the build never read is stale too.
        _, bare, _ = helpers.build_synthetic(self.make_temp())
        manual = {"schema": "wpc-manual-revisions/0.1", "kind": "manual-revisions", "note": "none", "items": []}
        jsonutil.write_json(os.path.join(bare, "manual-revisions.json"), manual)
        self.assertEqual(validate.validate_catalogue(bare)["errors"],
                         ["stale: manual-revisions.json exists but the build did not read it; rebuild needed"])

    def test_validate_checks_scene_and_recipe_revisions(self):
        evidence = {"schema": "wpc-evidence-status/0.1", "kind": "evidence-status", "note": "synthetic", "as_of": None,
                    "identified_local_sets": [], "revisions_captured": [], "scenes_labelled": [],
                    "scenes_defined": [{"scene_id": "s-score", "revision_ids": ["comet-quest@9.9"]}],
                    "recipes_defined": [{"recipe_id": "r-score", "revision_ids": ["comet-quest@2.0"]}],
                    "recipes_verified": [{"recipe_id": "r-x", "target": "t", "revision_ids": ["nowhere@1.0"]}]}
        _, out, _ = helpers.build_synthetic(self.make_temp(), evidence=evidence)
        self.assertEqual(validate.validate_catalogue(out)["errors"], [
            "evidence-status scenes_defined s-score names unknown revision comet-quest@9.9",
            "evidence-status recipes_verified r-x names unknown revision nowhere@1.0"])

    def test_schema_keywords_are_supported(self):
        schema_check._cache.clear()
        schema = schema_check.load_schema()
        self.assertIn("titles_file", schema["$defs"])


if __name__ == "__main__":
    unittest.main()
