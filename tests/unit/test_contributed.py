"""The check of files with masks that people sent in."""
import copy
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from wpcmask import cli, contributed

GOOD = {"format": "contributed-masks/1", "game": "Toy", "maker": "Toys", "display": [192, 64], "by": "me", "date": "2026-02-28", "agreed": True, "how": "by hand",
        "masks": [{"id": "A1", "keep": [[0, 0, 192, 64], [5, 5, 6, 6]], "screens": [{"name": "Score", "versions": ["1.0"], "codes": {"serum": "0A1B2C3D"}, "note": "x"}, {"name": "Other", "versions": ["1.0", "1.1"]}]}]}


class Check(unittest.TestCase):
    def test_a_complete_file(self):
        self.assertEqual(contributed.check(GOOD), [])

    def test_each_mistake_is_named(self):
        def broken(change):
            data = copy.deepcopy(GOOD)
            change(data)
            return contributed.check(data)
        mask, screen = (lambda d: d["masks"][0]), (lambda d: d["masks"][0]["screens"][0])
        for word, change in (
                ("maker", lambda d: d.pop("maker")), ("agreed", lambda d: d.update(agreed=False)), ("agreed", lambda d: d.update(agreed=1)), ("agreed", lambda d: d.update(agreed="yes")),
                ("date", lambda d: d.update(date="2026-02-30")), ("date", lambda d: d.update(date="2026-2-3")), ("date", lambda d: d.update(date=None)), ("format", lambda d: d.update(format="x")),
                ("display", lambda d: d.update(display=[128])), ("display", lambda d: d.update(display=[True, 32])), ("masks", lambda d: d.update(masks=[])), ("masks", lambda d: d.update(masks={})),
                ("by", lambda d: d.update(by=" ")), ("e-mail", lambda d: d.update({"e-mail": "x"})), ("mask number 1", lambda d: d.update(masks=["x"])),
                ("twice", lambda d: d["masks"].append(copy.deepcopy(d["masks"][0]))), ("keep", lambda d: mask(d).update(keep=[])), ("id", lambda d: mask(d).update(id=3)),
                ("[0, 0, 193, 64]", lambda d: mask(d).update(keep=[[0, 0, 193, 64]])), ("[4, 0, 4, 9]", lambda d: mask(d).update(keep=[[4, 0, 4, 9]])), ("[0, 0, 9]", lambda d: mask(d).update(keep=[[0, 0, 9]])),
                ("[-1, 0, 4, 9]", lambda d: mask(d).update(keep=[[-1, 0, 4, 9]])), ("[0, 0, 1.5, 9]", lambda d: mask(d).update(keep=[[0, 0, 1.5, 9]])),
                ("no screen", lambda d: mask(d).update(screens=[])), ("no name", lambda d: screen(d).update(name="")), ("versions", lambda d: screen(d).update(versions="1.0")),
                ("versions", lambda d: screen(d).pop("versions")), ("codes", lambda d: screen(d).update(codes={"serum": "0a1b2c3d"})), ("codes", lambda d: screen(d).update(codes={"other": "0A1B2C3D"})),
                ("codes", lambda d: screen(d).update(codes=["0A1B2C3D"])), ("note", lambda d: screen(d).update(note=""))):
            wrong = broken(change)
            self.assertEqual(len(wrong), 1, (word, wrong))
            self.assertIn(word, wrong[0])
        for data in (None, [], "x", {}):
            self.assertTrue(contributed.check(data), data)

    def test_files_by_the_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(name, text):
                path = os.path.join(tmp, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                out = io.StringIO()
                with redirect_stdout(out):
                    return cli.main(["map", "check", path]), out.getvalue()
            self.assertEqual(run("toy-me.json", json.dumps(GOOD))[0], 0)
            for name, text, word in (("Toy me.json", json.dumps(GOOD), "file's name"), ("toy-me.json", "{", "cannot be read"), ("toy-me.json", json.dumps(GOOD)[:-1] + ', "by": "you"}', "twice"),
                                     ("toy-me.json", "\ufeff" + json.dumps(GOOD), "without a BOM"), ("toy-me.json", "[" * 200000, "cannot be read")):
                status, out = run(name, text)
                self.assertEqual(status, 1)
                self.assertIn(word, out)
            self.assertIn("cannot be read", contributed.check_file(os.path.join(tmp, "missing.json"))[0])


if __name__ == "__main__":
    unittest.main()
