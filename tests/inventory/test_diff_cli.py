"""Snapshot diff and the inventory command line."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

from wpcmask.inventory import cli, diff, jsonutil

from tests.inventory import helpers, synthetic_source
from tests.inventory.helpers import TempDirMixin


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stderr
    sys.stderr = err
    try:
        with redirect_stdout(out):
            code = cli.main(argv)
    finally:
        sys.stderr = old
    text = out.getvalue()
    return code, (json.loads(text) if text.startswith("{") else text), err.getvalue()


class DiffTests(TempDirMixin, unittest.TestCase):
    def test_changes_between_snapshots(self):
        base = self.make_temp()
        _, old, _ = helpers.build_synthetic(base, out_name="old")
        others = synthetic_source.others_c()
        others = others.replace('"Night Train (2.0)", 2006', '"Night Train (2.0 Prototype)", 2006')
        others += ('\nWPC_ROMSTART(nt, 30, "nt_30.rom", 0x400, %s)\nWPC_ROMEND\n'
                   'CORE_CLONEDEF(nt, 30, 10, "Night Train (3.0)", 1997, "Bally", syn_mDMD, 0)\n'
                   % synthetic_source.digest_args("nt_30")[0])
        comet = synthetic_source.comet_c().replace(synthetic_source.digest_args("cq_s2")[0],
                                                   synthetic_source.digest_args("cq_s2_new")[0])
        _, new, _ = helpers.build_synthetic(base, out_name="new", overrides={
            "src/wpc/sims/wpc/full/others.c": others, "src/wpc/sims/wpc/full/comet.c": comet})
        result = diff.diff(old, new)
        self.assertEqual([a["id"] for a in result["romsets"]["added"]], ["pinmame:nt_30"])
        self.assertEqual(result["romsets"]["removed"], [])
        changed = dict((c["id"], c["changes"]) for c in result["romsets"]["changed"])
        self.assertIn("supporting_chips", changed["pinmame:cq_20"])
        self.assertIn("long_name", changed["pinmame:nt_20"])
        self.assertIn("revision_id", changed["pinmame:nt_20"])
        self.assertEqual([a["id"] for a in result["revisions"]["added"]],
                         ["night-train@2.0-prototype", "night-train@3.0"])
        self.assertEqual([a["id"] for a in result["revisions"]["removed"]], ["night-train@2.0"])
        self.assertEqual(result["count_changes"]["romsets.total"], {"old": 13, "new": 14, "delta": 1})
        self.assertEqual(sorted(result["source_files"]["changed"]),
                         ["src/wpc/sims/wpc/full/comet.c", "src/wpc/sims/wpc/full/others.c"])
        text = jsonutil.dumps(result) + diff.render_markdown(result)
        self.assertNotIn(base, text)
        self.assertIn("## ROM sets: 1 added, 0 removed", diff.render_markdown(result))


class CliTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.base = self.make_temp()
        self.root = os.path.join(self.base, "tree")
        synthetic_source.write_tree(self.root)
        self.out = os.path.join(self.base, "cat")

    def build(self, *extra):
        return run(["build", "--source-root", self.root, "--out", self.out, "--catalogue-date", "2026-01-02",
                    "--snapshot-label", "syn-1", "--source-commit", synthetic_source.SYN_COMMIT] + list(extra))

    def test_build_resolve_validate_view(self):
        code, result, _ = self.build()
        self.assertEqual(code, 0)
        self.assertEqual(result["romsets"], 13)
        self.assertEqual(run(["validate", "--catalogue", self.out])[0], 0)
        code, result, _ = run(["resolve", "cq_21h", "--catalogue", self.out])
        self.assertEqual((code, result["match"]["revision_id"]), (0, "comet-quest@2.1h"))
        self.assertEqual(run(["resolve", "1.0", "--catalogue", self.out])[0], 3)
        self.assertEqual(run(["resolve", "nothing here", "--catalogue", self.out])[0], 4)
        code, result, _ = run(["view", "--catalogue", self.out, "--scope", "qualify-first"])
        self.assertEqual(code, 0)
        self.assertIn("comet-quest@2.1h", result["revision_ids"])
        self.assertNotIn("rocket-alley@l-1", result["revision_ids"])

    def test_diff_command_writes_json_and_markdown(self):
        self.build()
        target = os.path.join(self.base, "same.json")
        code, result, _ = run(["diff", self.out, self.out, "--out", target])
        self.assertEqual(code, 0)
        self.assertEqual(result["romsets"], {"added": 0, "changed": 0, "removed": 0})
        self.assertTrue(os.path.isfile(os.path.join(self.base, "same.md")))

    def test_usage_errors(self):
        self.assertEqual(run([])[0], 2)
        self.assertEqual(run(["frobnicate"])[0], 2)
        self.assertEqual(run(["build", "--out", self.out])[0], 2)
        code, _, err = run(["build", "--source-root", self.root, "--out", self.out, "--catalogue-date", "today",
                            "--snapshot-label", "syn-1", "--source-commit", synthetic_source.SYN_COMMIT])
        self.assertEqual(code, 2)
        self.assertIn("YYYY-MM-DD", err)
        code, _, err = run(["build", "--source-root", self.root, "--out", self.out, "--catalogue-date", "2026-01-02",
                            "--snapshot-label", "syn-1"])
        self.assertEqual(code, 2)
        self.assertIn("--source-commit is required", err)
        self.assertEqual(run(["resolve", "x", "--catalogue", os.path.join(self.base, "missing")])[0], 2)

    def test_top_level_entry_point_delegates(self):
        from wpcmask import cli as top
        out = io.StringIO()
        with redirect_stdout(out):
            code = top.main(["inventory", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("inventory", out.getvalue())


if __name__ == "__main__":
    unittest.main()
