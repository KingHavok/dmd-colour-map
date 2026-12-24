"""``inventory view`` output feeds every ``--revisions`` consumer, and suffixed revision IDs work end to end.

These tests connect the catalogue tools with the record validator, the matcher and the capture
checker, using the committed catalogue (public) and a synthetic catalogue built in a temporary
directory. No private input is read.
"""
import os
import shutil
import tempfile
import unittest

from wpcmask import jsonio, records
from wpcmask.capture import identity, pinmame_txt
from wpcmask.inventory import validate
from tests.inventory import helpers, synthetic_source
from tests.synthetic import factory as fx
from tests.synthetic.test_milestone1_exit import run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CATALOGUE = os.path.join(ROOT, "catalogue")


def tz_record(**changes):
    record = fx.record(fx.REAL, id="tz.indicator.v1", title_id="twilight-zone", revision_ids=["twilight-zone@9.2"],
                       romset_ids=["pinmame:tz_92"], scene_id="tz.indicator", geometry=fx.FIXTURE["geometry"],
                       keys_hex=["f688171d"])
    record.update(changes)
    return record


class Workspace(object):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wpcview-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def write_json(self, name, obj):
        path = self.path(name)
        jsonio.write_json(path, obj)
        return path

    def view(self, catalogue, *options):
        code, data, err = run("inventory", "view", "--catalogue", catalogue, *options)
        self.assertEqual(code, 0, err)
        return data

    def dump(self, name="run.txt"):
        rows = [["0"] * 128 for _ in range(32)]
        rows[0][0] = rows[0][7] = "2"
        path = self.path(name)
        jsonio.write_text(path, pinmame_txt.render([(1, ["0" * 128] * 32), (2, ["".join(r) for r in rows])]))
        return path


class CommittedCatalogueView(Workspace, unittest.TestCase):
    def test_view_is_read_by_record_validate_match_and_capture_check(self):
        for options in (("--scope", "qualify-first"), ("--full",)):
            with self.subTest(options=options):
                data = self.view(CATALOGUE, *options)
                self.assertEqual(len(data), 1, "only the documented key")
                view_path = self.write_json("view.json", data)
                parsed = records.CatalogueView.from_json(data)
                self.assertIn("twilight-zone@9.2", parsed)
                good = self.write_json("good.json", tz_record())
                code, result, err = run("record", "validate", good, "--revisions", view_path)
                self.assertEqual((code, result["status"]), (0, "valid"), err)
                unknown = self.write_json("unknown.json", tz_record(revision_ids=["twilight-zone@9.9"]))
                code, result, _ = run("record", "validate", unknown, "--revisions", view_path)
                self.assertEqual(code, 1)
                self.assertIn("unknown-revision", [u["code"] for u in result["unknown"]])
                bank = self.write_json("bank.json", [tz_record()])
                code, result, err = run("match", "--bank", bank, "--capture", self.dump(), "--plane-map", "binary=lit",
                                        "--revisions", view_path, "--title-id", "twilight-zone",
                                        "--revision-id", "twilight-zone@9.2", "--romset-id", "pinmame:tz_92")
                self.assertEqual((code, result["status"], result["counts"]["raw_hits"]), (0, "evaluated", 1), err)
                code, result, _ = run("capture", "check", self.dump(), "--summary", "--revisions", view_path,
                                      "--revision-id", "twilight-zone@9.2")
                self.assertEqual((code, result["catalogue_check"]["status"]), (0, "consistent"))

    def test_full_view_catches_a_contradictory_identity_before_it_is_sealed(self):
        view_path = self.write_json("full.json", self.view(CATALOGUE, "--full"))
        out = self.path("mismatch.jsonl")
        code, result, _ = run("capture", "check", self.dump(), "--revisions", view_path, "--title-id", "twilight-zone",
                              "--revision-id", "twilight-zone@9.2", "--romset-id", "pinmame:tz_94h", "--convert", out)
        self.assertEqual((code, result["catalogue_check"]["status"]), (1, "refused"))
        self.assertEqual([p["code"] for p in result["catalogue_check"]["problems"]], ["capture-identity-mismatch"])
        self.assertFalse(os.path.exists(out))
        code, result, _ = run("capture", "check", self.dump(), "--revisions", view_path,
                              "--revision-id", "twilight-zone@9.2", "--romset-id", "pinmame:tz_99")
        self.assertEqual([p["code"] for p in result["catalogue_check"]["problems"]], ["unknown-romset"])
        code, result, _ = run("capture", "check", self.dump(), "--revisions", view_path, "--title-id", "fixture",
                              "--revision-id", "fixture-v1")
        self.assertEqual([p["code"] for p in result["catalogue_check"]["problems"]], ["unknown-revision"])
        code, result, _ = run("capture", "check", self.dump(), "--summary", "--revisions", view_path)
        self.assertEqual((code, result["catalogue_check"]["status"]), (0, "no-identity-to-check"))
        bank = self.write_json("bank.json", [tz_record()])
        code, result, _ = run("match", "--bank", bank, "--capture", self.dump(), "--plane-map", "binary=lit",
                              "--revisions", view_path, "--title-id", "twilight-zone",
                              "--revision-id", "twilight-zone@9.2", "--romset-id", "pinmame:tz_94h")
        self.assertEqual((code, result["status"]), (1, "capture-identity-mismatch"))
        # Without a view the contradiction is not detectable, and it is sealed as declared.
        code, _, _ = run("capture", "check", self.dump(), "--revision-id", "twilight-zone@9.2",
                         "--romset-id", "pinmame:tz_94h", "--convert", out)
        self.assertEqual(code, 0)

    def test_committed_catalogue_validates(self):
        result = validate.validate_catalogue(CATALOGUE)
        self.assertEqual(result["errors"], [])
        self.assertTrue(result["valid"])


class SharedLabel(Workspace, unittest.TestCase):
    """Two sets of one title with the same label: both revision IDs take '~<set>' (decision log D-012)."""

    def build(self):
        others = synthetic_source.others_c().replace('"Night Train (2.0)", 2006', '"Night Train (1.0)", 2006')
        self.assertNotEqual(others, synthetic_source.others_c())
        _, out, _ = helpers.build_synthetic(self.tmp, overrides={"src/wpc/sims/wpc/full/others.c": others})
        return out

    def test_suffixed_ids_pass_every_validator(self):
        out = self.build()
        revisions = helpers.items_by(out, "revisions.json", "revision_id")
        suffixed = sorted(r for r in revisions if r.startswith("night-train@"))
        self.assertEqual(suffixed, ["night-train@1.0~nt_10", "night-train@1.0~nt_20"])
        queue = helpers.load(out, "review-queue.json")["items"]
        self.assertEqual(sorted(i["subject"]["id"] for i in queue if i["category"] == "revision-label-collision"),
                         ["pinmame:nt_10", "pinmame:nt_20"])
        self.assertTrue(validate.validate_catalogue(out)["valid"])
        for revision in suffixed:
            self.assertEqual(records.revision_title(revision), "night-train")
        code, result, _ = run("inventory", "resolve", "night-train@1.0~nt_20", "--catalogue", out)
        self.assertEqual((code, result["match"]["romset_id"]), (0, "pinmame:nt_20"))

        view_path = self.write_json("view.json", self.view(out, "--full"))
        record = tz_record(id="nt.indicator.v1", title_id="night-train", revision_ids=["night-train@1.0~nt_20"],
                           romset_ids=["pinmame:nt_20"], scene_id="nt.indicator")
        record_path = self.write_json("record.json", record)
        code, result, err = run("record", "validate", record_path, "--revisions", view_path)
        self.assertEqual((code, result["status"]), (0, "valid"), err)
        wrong = self.write_json("wrong.json", dict(record, romset_ids=["pinmame:nt_10"]))
        code, result, _ = run("record", "validate", wrong, "--revisions", view_path)
        self.assertEqual((code, result["status"]), (1, "invalid"))

        converted = self.path("nt.jsonl")
        code, result, err = run("capture", "check", self.dump(), "--revisions", view_path, "--title-id", "night-train",
                                "--revision-id", "night-train@1.0~nt_20", "--romset-id", "pinmame:nt_20",
                                "--convert", converted)
        self.assertEqual((code, result["catalogue_check"]["status"]), (0, "consistent"), err)
        code, result, _ = run("capture", "check", converted, "--summary")
        self.assertEqual((code, result["capture"]["revision_id"]), (0, "night-train@1.0~nt_20"))
        bank = self.write_json("bank.json", [record])
        code, result, err = run("match", "--bank", bank, "--capture", converted, "--plane-map", "binary=lit",
                                "--revisions", view_path)
        self.assertEqual((code, result["status"], result["counts"]["raw_hits"]), (0, "evaluated", 1), err)

    def test_declaration_accepts_the_suffix_and_checks_its_title(self):
        rows = ["0" * 128] * 32
        cap = pinmame_txt.parse(pinmame_txt.render([(1, rows)]).encode("ascii"), "run.txt")
        self.assertEqual(identity.declare(cap, title_id="night-train", revision_id="night-train@1.0~nt_20"),
                         ["revision_id", "title_id"])
        other = pinmame_txt.parse(pinmame_txt.render([(1, rows)]).encode("ascii"), "run.txt")
        with self.assertRaises(ValueError):
            identity.declare(other, title_id="comet-quest", revision_id="night-train@1.0~nt_20")
        for bad in ("night-train@1.0~", "night-train@1.0~NT", "night-train@1.0~nt-20", "night-train@~nt_20"):
            with self.assertRaises(ValueError):
                identity.declare(pinmame_txt.parse(pinmame_txt.render([(1, rows)]).encode("ascii"), "r.txt"),
                                 revision_id=bad)


if __name__ == "__main__":
    unittest.main()
