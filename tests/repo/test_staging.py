"""A staged copy must pass the public checks a fresh checkout passes (milestone 5 exit test).

The staged tree is checked with its own copy of the hygiene tests, run in a separate process
with no private inputs, so the check sees exactly what a reviewer would receive.
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stage_public  # noqa: E402


class Staging(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="wpcstage-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.out = os.path.join(self.base, "stage")

    def stage(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return stage_public.main([self.out])

    def test_staged_tree_holds_only_allow_listed_files_and_passes_the_hygiene_tests(self):
        self.assertEqual(self.stage(), 0)
        allowed, _ = stage_public.classify(ROOT)
        staged_allowed, staged_refused = stage_public.classify(self.out)
        self.assertEqual(staged_refused, [])
        self.assertEqual(staged_allowed, allowed)
        manifest = stage_public.manifest_path(self.out)
        self.assertTrue(os.path.isfile(manifest))
        with open(manifest, encoding="utf-8") as handle:
            listed = [line.split("  ", 1)[1] for line in handle.read().splitlines()]
        self.assertEqual(listed, allowed)
        env = dict((k, v) for k, v in os.environ.items() if not k.startswith("WPC_"))
        env["PYTHONPATH"] = "src"
        proc = subprocess.run([sys.executable, "-m", "unittest", "tests.repo.test_privacy"], cwd=self.out,
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])

    def test_refuses_existing_tree_or_manifest(self):
        os.makedirs(self.out)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.stage(), 2)
        os.rmdir(self.out)
        with open(stage_public.manifest_path(self.out), "w") as handle:
            handle.write("")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.stage(), 2)
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
