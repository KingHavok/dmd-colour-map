"""The mask finder, the map it makes and the published maps."""
import base64
import collections
import concurrent.futures
import glob
import gzip
import io
import json
import os
import random
import re
import shutil
import struct
import sys
import tempfile
import threading
import time
import unittest
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
from xml.etree import ElementTree

from tests.synthetic import toygame
from wpcmask import cli, find as F, keys, mapping, mapuse, project

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_site  # noqa: E402
import demo  # noqa: E402
import pin2dmd_files  # noqa: E402


class Dots(unittest.TestCase):
    def test_rectangles(self):
        self.assertEqual(F.popcount(F.rect(3, 4, 10, 6)), 14)
        self.assertEqual(F.bounds(F.rect(3, 4, 10, 6)), (3, 4, 10, 6))
        self.assertEqual(set(F.maximal_rects(F.rect(0, 0, 5, 5) | F.rect(0, 0, 9, 2))), {(0, 0, 5, 5), (0, 0, 9, 2)})

    def test_pictures_are_found_again(self):
        """Whatever block they are in, among others with the same check sum, and after the table of them has grown."""
        rng = random.Random(6)
        for many, crc in ((3 * F.BLOCK + 1, lambda raw: raw[0] & 3), (3000, zlib.crc32)):
            raws, store = [struct.pack("<I", i) + rng.getrandbits(8 * F.FRAME_BYTES - 32).to_bytes(F.FRAME_BYTES - 4, "little") for i in range(many)], F.Store()
            with mock.patch.object(F.zlib, "crc32", crc):
                for i, raw in enumerate(raws):
                    self.assertIsNone(store.find(raw))
                    self.assertEqual(store.add(raw), i)
                self.assertEqual([store.find(raw) for raw in raws], list(range(many)))
                self.assertIsNone(store.find(bytes(F.FRAME_BYTES - 1) + b"x"))
                self.assertEqual(F.Index(store)[int.from_bytes(raws[-1], "little")], many - 1)
            self.assertEqual((len(store), list(store)), (many, [int.from_bytes(raw, "little") for raw in raws]))
            self.assertRaises(IndexError, store.__getitem__, many)

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_fast_search_with_any_number_of_pictures(self):
        """The last block is seldom full."""
        words = [toygame.patch(j, 10, 2, 50, 15) for j in range(3)]
        for many in (0, 1, F.BLOCK - 1, F.BLOCK, F.BLOCK + 1, 3 * F.BLOCK):
            p = F.Pictures(none=(255,))
            p.add("play-0", [(100 * i, (words[i % 3] | toygame.patch(9 + i, 0, 20, 128, 12)).to_bytes(F.FRAME_BYTES, "little"), 5, 0, 9999) for i in range(many)])
            self.assertEqual(len(p.pics), many)
            with tempfile.TemporaryDirectory() as tmp:
                fast = F.FastSearch(p, tmp)
                for j, word in enumerate(words):
                    sel = F.full(F.rect(10, 2, 60, 17))
                    self.assertEqual(list(fast.matches(sel, word & sel)), list(range(j, many, 3)))
                self.assertEqual(list(fast.matches(0, 0)), list(range(many)))

    def test_serum_code_is_the_crc_of_the_kept_dots(self):
        pic = sum((i % 4) << 2 * i for i in range(F.DOTS))
        kept = bytes(((128 * y + x) % 4) for y in range(2, 5) for x in range(9, 20))
        self.assertEqual(keys.serum(pic, F.rect(9, 2, 20, 5)), zlib.crc32(kept))
        self.assertEqual(keys.serum(pic, F.rect(9, 2, 20, 5), True), zlib.crc32(bytes(min(1, v) for v in kept)))

    def test_plane_code_is_the_crc_of_the_masked_plane(self):
        pic = 2 << 2 * (128 * 3 + 9) | 3 << 2 * 5 | 1 << 2 * 6
        low, high = bytearray(512), bytearray(512)
        low[0] = high[0] = 1 << 5
        low[0] |= 1 << 6
        high[16 * 3 + 1] = 1 << 1
        self.assertEqual(keys.plane(pic, F.ALL, 0), zlib.crc32(bytes(low)))
        self.assertEqual(keys.plane(pic, F.ALL, 1), zlib.crc32(bytes(high)))
        self.assertEqual(keys.plane(pic, F.rect(60, 0, 70, 9), 1), keys.BLANK_PLANE)
        self.assertEqual(zlib.crc32(bytes(512)), keys.BLANK_PLANE)

    def test_a_plane_is_packed_eight_dots_to_a_byte(self):
        rng = random.Random(5)
        for _ in range(5):
            page = rng.getrandbits(2 * F.DOTS) & F.ALL
            self.assertEqual(mapuse.packed(page).to_bytes(512, "little"), bytes(sum((page >> 2 * (8 * b + k) & 1) << k for k in range(8)) for b in range(512)))
            self.assertEqual(mapping.spread(mapuse.packed(page).to_bytes(512, "little")), page)

    def test_reader_codes_match_the_reference(self):
        rng = random.Random(4)
        for _ in range(10):
            raw = bytes(rng.randrange(256) for _ in range(F.FRAME_BYTES))
            keep = [(rng.randrange(60), rng.randrange(15), rng.randrange(61, 129), rng.randrange(16, 33)) for _ in range(3)]
            pic = int.from_bytes(raw, "little")
            self.assertEqual(mapuse.levels(raw), bytes(keys.levels(pic)))
            self.assertEqual(mapuse.code(mapuse.levels(raw), mapuse.slices(keep)), keys.serum(pic, F.rects(keep)))


class ToyGame(unittest.TestCase):
    """Two versions of a made-up game, one map."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp)
        for name, first, shift in (("toy", 0, 0), ("toy_b", 300, 2)):
            toygame.write(cls.at("build", name), range(first, first + 12), shift)
            toygame.write(cls.at("test", name), range(first + 100, first + 106), shift)
        os.makedirs(cls.at("maps", "names"))
        for name, data in (("settings.json", toygame.CONF), ("names/toys.json", toygame.NAMES)):
            with open(cls.at("maps", *name.split("/")), "w") as f:
                json.dump(data, f)
        cls.seen = {}
        cls.map = mapping.make("toys", cls.at("build"), cls.at("test"), cls.at("toys.json"), cls.at("maps"), 2,
                               lambda pics, found, *rest: cls.seen.update(pics=pics, found=found))
        cls.conf = mapping.settings(cls.at("maps", "settings.json"), "toys")

    @classmethod
    def at(cls, *parts):
        return os.path.join(cls.tmp, *parts)

    def rows(self):
        return {s["number"]: s for s in self.map["screens"]}

    def records(self, folder="test"):
        """All records of a folder, with shared numbers: ``(version, tick, picture, screen, previous, age)``."""
        for v, version in enumerate(self.conf["versions"]):
            for path in sorted(glob.glob(self.at(folder, version["set"], "*.bin"))):
                for rec in mapping.renumber(F.read_fast(path), version):
                    yield (v,) + rec

    def test_every_screen_is_caught_on_unseen_recordings_of_both_versions(self):
        rows = self.rows()
        self.assertEqual(sorted(rows), [2, 3, 4] + list(range(10, 22)) + [31] + list(toygame.BUSY))
        for n, s in rows.items():
            if n == 16:
                continue
            self.assertTrue(s["triggers"], n)
            count, (caught, alone) = s["test"]["appearances"], s["test"]["serum"]
            self.assertEqual(caught, count, n)
            self.assertGreaterEqual(alone, 0.9 * count, n)
            self.assertEqual(sum(v[0] for v in s["test"]["versions"].values()), count)
            self.assertEqual({v: x[1] for v, x in s["test"]["versions"].items()}, {v: x[0] for v, x in s["test"]["versions"].items()})
            if n not in (2, 3):
                self.assertEqual({t["right"] for t in s["triggers"] if t["fired"]}, {100.0}, n)
                self.assertFalse([t for t in s["triggers"] if t["elsewhere"]], n)
            self.assertNotIn("shown_in", s)
        self.assertEqual((rows[10]["name"], rows[10]["note"]), ("Award", "A value below"))
        self.assertEqual(rows[11]["name"], "Screen 11")
        self.assertEqual(self.map["summary"]["serum"]["with_trigger"], len(rows) - 1)
        self.assertEqual(self.map["summary"]["missing"], [])

    def test_one_list_for_both_versions(self):
        """Only the screen on which the versions have nothing in common gets triggers of their own, on masks that all versions use."""
        some = {n: [t["only_in"] for t in s["triggers"] if "only_in" in t] for n, s in self.rows().items()}
        self.assertEqual({n for n, x in some.items() if x}, {20})
        self.assertEqual(sorted(some[20]), [["toy"], ["toy_b"]])
        for t in self.rows()[20]["triggers"]:
            self.assertEqual((t["why"], "could_share" in t), ("codes", False))
        self.assertFalse([m for m in self.map["masks"] if "only_in" in m])
        alone = self.seen["found"]["alone"]
        self.assertEqual({key[1] for key in alone}, {20})
        masks = {m["id"]: F.rects(m["keep"]) for m in self.map["masks"]}
        self.assertTrue(all(masks[t["mask"]] & ~F.rect(4, 22, 44, 29) == 0 or masks[t["mask"]] & F.rect(4, 22, 44, 29) for t in self.rows()[21]["triggers"]))
        s = self.map["summary"]
        self.assertEqual((sum(s["serum"]["in_some_versions"].values()), s["serum"]["in_every_version"] > 20), (2, True))
        self.assertEqual({v: x["screens"] for v, x in s["versions"].items()}, {"toy": len(some), "toy_b": len(some)})
        for x in s["versions"].values():
            self.assertEqual(x["serum"]["with_trigger"], len(some) - 1)
            self.assertGreater(x["serum"]["right"], 97)

    def test_a_mask_must_tell_similar_screens_apart(self):
        # 13 and 14 have a large picture in common; only a word at the right tells them apart
        rows, masks = self.rows(), {m["id"]: m["keep"] for m in self.map["masks"]}
        for t in rows[13]["triggers"] + rows[14]["triggers"]:
            self.assertTrue(F.rects(masks[t["mask"]]) & F.rect(96, 6, 108, 13))
            self.assertEqual(t["also_on"], [])
            self.assertLess(t["nearest"], 70)

    def test_a_shared_border_is_no_mask(self):
        row = self.rows()[16]
        self.assertEqual(row["triggers"], [])
        self.assertEqual({11, 12} - set(row["not_unique"][0]["also_on"]), set())
        self.assertEqual((row["test"]["serum"], row["test"]["pin2dmd"]), ([0, 0], [0, 0]))

    def test_a_screen_drawn_over_the_score_says_so(self):
        rows = self.rows()
        self.assertEqual(set(rows[17]["also_shows"]), {2, 3})
        self.assertTrue(all(t["also_on"] == [] for t in rows[17]["triggers"]))
        for t in rows[2]["triggers"]:
            self.assertEqual(list(t["elsewhere"])[0], "17")
            self.assertLess(sum(v for n, v in t["elsewhere"].items() if n != "17"), 1)
            self.assertTrue(80 < t["right"] < 99, t["right"])

    def test_the_search_knows_which_screens_are_drawn_over_others(self):
        over = {tuple(sorted(it["screens"])): it["over"] for it in self.seen["found"]["items"]}
        self.assertEqual(over[2, 3], {17})
        self.assertEqual({k: v for k, v in over.items() if v and not {2, 3} & set(k)}, {})

    def test_the_figures_come_from_the_test_recordings(self):
        self.assertEqual(self.map["summary"]["test_recordings"], 12)

    def test_shared_pictures_are_listed_on_both_screens(self):
        rows = self.rows()
        self.assertTrue(all(3 in t["also_on"] for t in rows[2]["triggers"]))
        self.assertEqual({tuple(t["also_on"]) for t in rows[4]["triggers"]}, {(), (15,)})      # its title, and the page of 15
        self.assertEqual({tuple(t["also_on"]) for t in rows[15]["triggers"]}, {(4,)})
        self.assertEqual(self.map["summary"]["serum"]["sharing"], 1)

    def test_no_code_for_a_plane_that_cannot_tell_screens_apart(self):
        """18 and 19 show the same word at different brightness, so their word has no code for PIN2DMD."""
        rows = self.rows()
        for n in (18, 19):
            self.assertEqual({tuple(t["codes"]) for t in rows[n]["triggers"] if "serum" in t["for"]}, {("serum",)})
        self.assertEqual([t["for"] for t in rows[19]["triggers"]], [["serum"]])
        self.assertEqual((rows[19]["test"]["pin2dmd"], rows[19]["test"]["shape"]), ([0, 0], [0, 0]))
        # but 18 has a still picture at times, and a whole picture needs no mask
        self.assertIn(None, [t["mask"] for t in rows[18]["triggers"]])

    def test_the_list_for_pin2dmd_comes_first_and_is_short(self):
        rows, s = self.rows(), self.map["summary"]
        ids = [m["id"] for m in self.map["masks"]]
        self.assertEqual(ids, ["M%02d" % (j + 1) for j in range(len(ids))])
        for kind, most in (("pin2dmd", 25), ("serum", 64)):
            used = {t["mask"] for r in rows.values() for t in r["triggers"] if kind in t["for"]} - {None}
            self.assertLessEqual(used, set(ids[:most]))
            self.assertEqual(used, {m["id"] for m in self.map["masks"] if kind in m["for"]})
            self.assertEqual((s[kind]["masks"], s[kind]["with_trigger"]), (len(used), sum(1 for r in rows.values() if any(kind in t["for"] for t in r["triggers"]))))
            got = sum(r["test"][kind][0] for r in rows.values())
            self.assertEqual(s[kind]["caught"], round(100.0 * got / s["test_appearances"], 1))

    def test_every_code_fits_what_the_screen_shows(self):
        """Each Serum code, worked out here from the recordings, is met on its screen and only there."""
        runs = {m["id"]: mapuse.slices(m["keep"]) for m in self.map["masks"]}
        runs[None] = [(0, F.DOTS)]
        wanted = collections.defaultdict(set)
        for s in self.map["screens"]:
            for t in s["triggers"]:
                for form, value in t["codes"].items():
                    if form.startswith("serum"):
                        wanted[t["mask"], form, value].add(s["number"])
        met = collections.defaultdict(set)
        for _, _, raw, n, _, age in self.records():
            if age < 400:
                continue
            dots = mapuse.levels(raw)
            for m, kept in runs.items():
                some = b"".join(dots[a:b] for a, b in kept)
                for form, value in (("serum", zlib.crc32(some)), ("serum_shape", zlib.crc32(bytes(min(v, 1) for v in some)))):
                    if (m, form, "%08X" % value) in wanted:
                        met[m, form, "%08X" % value].add(n)
        self.assertEqual(set(met), set(wanted))
        for key, screens in met.items():
            self.assertTrue(screens & wanted[key], key)
            # 4 and 15 share a page, and the score shows under 17 and stays up when no screen is set
            self.assertFalse(screens - wanted[key] - {2, 3, 4, 15, 17, 255}, key)

    def test_every_pin2dmd_code_is_safe_through_every_mask(self):
        """A PIN2DMD code is not tied to its mask. Worked out here: whatever mask of the pack, or none, is laid over either page, the
        code only comes up on its own screens."""
        masks = {m["id"]: F.rects(m["keep"]) for m in self.map["masks"] if "pin2dmd" in m["for"]}
        masks[None] = F.ALL
        wanted = collections.defaultdict(set)
        for s in self.map["screens"]:
            for t in s["triggers"]:
                for form, value in t["codes"].items():
                    if form.startswith("plane"):
                        self.assertIn("pin2dmd", t["for"])
                        wanted[value].add(s["number"])
        met = collections.defaultdict(set)
        for _, _, raw, n, _, age in self.records():
            pic = int.from_bytes(raw, "little")
            for dots in masks.values() if age >= 400 else ():
                for page in (pic & dots, pic >> 1 & dots):
                    value = "%08X" % zlib.crc32(mapuse.packed(page).to_bytes(512, "little"))
                    if value in wanted:
                        met[value].add(n)
        self.assertEqual(set(met), set(wanted))
        for value, screens in met.items():
            self.assertTrue(screens & wanted[value], value)
            self.assertFalse(screens - wanted[value] - {2, 3, 4, 15, 17, 255}, value)

    def test_frame_masks_make_frames_repeat(self):
        for n, s in self.rows().items():
            f = s["frame_mask"]
            self.assertLess(f["test_without"], 80 if n in (4, 17, 18) else 20)      # these also have a still picture
            if n == 16 or n in toygame.BUSY:       # nothing but noise: no frame mask can help
                self.assertEqual(f["hide"], [])
                self.assertLess(f["test"], 5)
            else:
                self.assertTrue(f["hide"], n)
                self.assertGreater(f["test"], 90)
                if n == 17:     # shows the score for a while
                    self.assertEqual(set(f["also_on"]), {2, 3})
                elif n not in (2, 3, 4, 15):
                    self.assertGreater(f["right"], 99, n)

    def test_masks_come_most_useful_first(self):
        hard = sum(1 for m in self.map["masks"] if "pin2dmd" in m["for"])
        for name in mapping.PACKS:
            gains = [m["covered_so_far"][name] for m in self.map["masks"] if name in m["for"]]
            self.assertEqual(gains, sorted(gains))
            self.assertTrue(gains[0] > 100.0 / len(gains) and gains[-1] <= 100.0, gains)
            self.assertEqual({tuple(sorted(m["for"])) for m in self.map["masks"]}, {tuple(sorted(m["covered_so_far"])) for m in self.map["masks"]})
        steps = [m["covered_so_far"]["pin2dmd"] for m in self.map["masks"][:hard]]
        steps = [b - a for a, b in zip(steps, steps[1:])]
        self.assertTrue(all(b <= a + 0.21 for a, b in zip(steps, steps[1:])), steps)
        self.assertTrue(all("pin2dmd" in m["for"] for m in self.map["masks"][:hard]))

    def test_written_map_is_the_returned_map(self):
        with open(self.at("toys.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(self.map)))
        check_map(self, self.map)

    def test_same_result_without_other_processes(self):
        again = mapping.make("toys", self.at("build"), self.at("test"), self.at("again.json"), self.at("maps"), 1)
        self.assertEqual(json.dumps(again), json.dumps(self.map))

    def test_masks_of_an_earlier_map_are_tried_too(self):
        path = self.at("toys.json")
        masks = mapping.masks_of([path, path])
        self.assertEqual(masks, [tuple(tuple(r) for r in m["keep"]) for m in self.map["masks"]])
        again = mapping.make("toys", self.at("build"), self.at("test"), self.at("again.json"), self.at("maps"), 2, earlier=[path])
        for tool in mapping.PACKS:
            self.assertGreaterEqual(again["summary"][tool]["caught"], self.map["summary"][tool]["caught"], tool)
        for keep in ([], [[0, 0, 129, 4]], [[4, 4, 4, 8]]):
            with open(self.at("bad.json"), "w") as f:
                json.dump({"masks": [{"id": "M01", "keep": keep}]}, f)
            self.assertRaises(ValueError, mapping.masks_of, [self.at("bad.json")])

    def test_reader_names_the_screens_of_a_text_dump(self):
        for v, name in enumerate(("toy", "toy_b")):
            path = glob.glob(self.at("test", name, "*.bin"))[0]
            with open(self.at("dump.txt"), "w") as f:
                f.write(toygame.text_dump(F.read_fast(path)))
            for tool in mapping.PACKS:
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(cli.main(["map", "read", self.at("toys.json"), self.at("dump.txt"), "--tool", tool]), 0)
                self.assertIn("Award", out.getvalue())
                reader, has = mapuse.Reader(self.map, tool), {n for n, s in self.rows().items() if any(tool in t["for"] for t in s["triggers"])}
                for _, raw, n, _, age in mapping.renumber(F.read_fast(path), self.conf["versions"][v]):
                    if age >= 300 and n in has - {17, 18}:       # 17 is drawn over the score, 18 has a code for its still picture only
                        self.assertIn(n, reader.screens(raw), (tool, name))

    def test_a_single_version_needs_no_folder_of_its_own(self):
        """One version by itself: nothing in the map speaks of versions."""
        with tempfile.TemporaryDirectory() as tmp:
            data = mapping.make("toy", self.at("build", "toy"), self.at("test", "toy"), os.path.join(tmp, "toy.json"), self.at("maps"), 2)
        self.assertEqual((len(data["versions"]), data["summary"]["serum"]["with_trigger"]), (1, len(data["screens"]) - 1))
        self.assertNotIn("versions", data["summary"])
        self.assertFalse([s for s in data["screens"] if "shown_in" in s or "versions" in s["test"] or any("only_in" in t for t in s["triggers"])])
        check_map(self, data)

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler")
    def test_fast_search_equals_plain_search(self):
        pics, found = self.seen["pics"], self.seen["found"]
        items, compared, far, rivals = found["items"], 0, 0, 0
        views = F.sample_views(pics, {it["layout"].screen for it in items}, random.Random(1))
        times = [(i, sum(x[0] for x in s.values())) for i, s in enumerate(pics.seen)]
        with tempfile.TemporaryDirectory() as tmp:
            plain, fast = F.Search(pics), F.FastSearch(pics, tmp)
            for turn, shape in enumerate(random.Random(5).sample(found["shapes"], min(60, len(found["shapes"])))):
                some = [it for it in items if F.fits(F.rects(shape), it["layout"])]
                # take screens away from some items, so that there is something to clash with
                some += [dict(it, screens=set()) for it in some]
                for form in F.FORMS:
                    a = plain.clash_by(shape, some, form, apart=turn % 2 == 0)
                    self.assertEqual(a, fast.clash_by(shape, some, form, apart=turn % 2 == 0), form)
                    compared += sum(1 for rows in a for x in rows if x[0])
                    far += sum(1 for rows in a for x in rows if x[4])
                both = ("plane0", "plane1")
                self.assertEqual(plain.clash_by(shape, some, both, apart=True), fast.clash_by(shape, some, both, apart=True))
                for planes in (None, [both] * len(some)):
                    self.assertEqual(plain.cover(shape, some, views, planes), fast.cover(shape, some, views, planes), planes)
                sel = F.full(F.rects(shape))
                for least in (0, 1000, 60000) if turn % 4 == 0 else ():
                    self.assertEqual(list(plain.looks([sel, F.full(F.ALL)], times, least)), list(fast.looks([sel, F.full(F.ALL)], times, least)), least)
                for it in some:
                    self.assertEqual(plain.margin(shape, it), fast.margin(shape, it))
                    self.assertEqual(plain.margin(shape, it, F.AMPLE), fast.margin(shape, it, F.AMPLE))
                    form = ("levels", "plane0", "plane1")[turn % 3]
                    look, areas = F.seen_as(it["layout"].ref, F.ALL, form), [F.rect(*r) for r in F.maximal_rects(it["layout"].stable)[:20]]
                    for part in (shape, shape[:1], ()):
                        left, rows = plain.rivals(F.rects(part), it, form, 200)
                        self.assertEqual((left, rows), fast.rivals(F.rects(part), it, form, 200))
                        self.assertEqual(plain.ruled_out(look, rows, areas, form), fast.ruled_out(look, rows, areas, form))
                        rivals += len(rows)
            few = dict(random.Random(6).sample(times, min(150, len(times))))
            steps = [max(1, int(x * sum(few.values()))) for x in F.SHARES]
            for it in items:
                lay = it["layout"]
                self.assertEqual(plain.agreeing(lay.ref, few, steps), fast.agreeing(lay.ref, few, steps))
                self.assertEqual(plain.agreeing(lay.ref & F.ALL, few, steps, True), fast.agreeing(lay.ref & F.ALL, few, steps, True))
                ids = plain.matches(lay.stable_dots, lay.stable_value)
                self.assertEqual(ids, list(fast.matches(lay.stable_dots, lay.stable_value)))
                for own in ([{lay.screen}] * pics.versions, [set()] * pics.versions):
                    self.assertEqual(plain.taken(ids, own), fast.taken(ids, own))
        self.assertGreater(min(compared, far, rivals), 0)

    def test_a_compiler_that_does_not_work_is_done_without(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = os.path.join(tmp, "cc")
            with open(broken, "w") as f:
                f.write("#!/bin/sh\nexit 1\n")
            os.chmod(broken, 0o755)
            with mock.patch.dict(os.environ, PATH=tmp), redirect_stderr(io.StringIO()) as said:
                search = mapping._search(self.seen["pics"], tmp)
        self.assertIs(type(search), F.Search)
        self.assertIn("compiler", said.getvalue())

    def test_missing_folders_are_noticed_before_the_search(self):
        for test, out in ((self.at("nothing"), self.at("x.json")), (self.at("test"), self.at("nowhere", "x.json"))):
            with mock.patch.object(mapping, "load", side_effect=AssertionError("searched first")), self.assertRaises(ValueError):
                mapping.make("toy", self.at("build"), test, out, self.at("maps"))


class Scoring(unittest.TestCase):
    """A recording made by hand, with every figure worked out by hand."""
    CONF = dict(not_screens=[0, 255], nobody=[255], alike=[], weights={}, sequences=[], versions=[dict(set="one", table=None)])
    A, B, C = toygame.patch(1, 10, 5, 40, 9), toygame.patch(2, 10, 5, 40, 9), toygame.patch(3, 60, 20, 40, 9, 2)
    SHAPES = [((10, 5, 50, 14),), ((60, 20, 100, 29),)]

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def record(self, *rows, **more):
        """Rows of (tick, picture, screen, previous). The age of the number is worked out from them."""
        out, since = [], 0
        for j, (tick, pic, n, before) in enumerate(rows):
            since = tick if j == 0 or rows[j - 1][2] != n else since
            out.append(struct.pack("<I1024sBBH", tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, before, tick - since))
        folder = os.path.join(self.tmp, more.get("version", ""))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, more.get("name", "play-1") + ".bin"), "wb") as f:
            f.write(b"".join(out))

    def found(self, borrowed=None, over=None):
        """Screen 5 is known by A with mask 0, screen 6 by B with mask 0 and, for PIN2DMD, by C with mask 1, screen 7 by nothing."""
        items = []
        for n, pic, shape in ((5, self.A, 0), (6, self.B, 0), (6, self.C, 1)):
            lay = F.Layout(n, self.SHAPES[shape][0], pic, 1, {0, 1})
            lay.settle([pic], [1000])
            items.append(dict(layout=lay, screens={n}))
        keys_ = [(0, 0), (0, 1), (1, 2)]
        return dict(items=items, shapes=self.SHAPES, bank=[0, 1], gains={"serum": {0: .6}, "pin2dmd": {0: .6, 1: .8}}, played={5: 1, 6: 1, 7: 0}, borrowed=borrowed or {},
                    over=over or {}, some_only={"serum": {}, "pin2dmd": {}}, visible={},
                    showing={5: {0: 9000}, 6: {0: 9000}, 7: {0: 9000}}, counts={5: 1, 6: 1, 7: 1}, alone={},
                    serum={5: [(0, 0, 1, 1, 9)], 6: [(0, 1, .5, .5, 9)]}, pin2dmd={5: [(0, 0, 1, 1, 9)], 6: [(0, 1, .5, .5, 9), (1, 2, .5, .5, 9)]},
                    shared={7: [(1, 2, .6, .6, {6: 900, 5: 10})]},
                    forms={k: [f for f in ("levels", "shape", "plane0", "plane1") if (k, f) != ((1, 2), "plane0")] for k in keys_},  # C has nothing on the low plane
                    where={name: {k: {} for k in keys_} for name in ("serum", "pin2dmd")},
                    hide={n: ([], 0, 0) for n in (5, 6, 7)})

    def test_a_screen_the_trigger_belongs_to_somewhere_is_not_among_those_it_fills(self):
        """Through mask 0, 7 shows A as well, but only in the second version. In the first, A is there for most of its time without being its own."""
        conf = dict(self.CONF, versions=[dict(set="one", table=None), dict(set="two", table=None)])
        for v in ("one", "two"):
            self.record((0, self.A, 5, 0), (4000, 0, 255, 5), version=v)
        found = self.found()
        found["items"][0]["screens_in"] = {0: {5}, 1: {5, 7}}
        found["showing"] = {n: {0: 9000, 1: 9000} for n in (5, 6, 7)}
        for name in mapping.PACKS:
            found["where"][name][0, 0] = {5: 9000, 5 | 1 << 8: 9000, 7 | 1 << 8: 5000}
        found["fills"] = {name: {(0, 0): {6, 7}} for name in mapping.PACKS}       # both in the first version
        found["alone"] = {}
        data, rows = self.score(found, conf)
        for name in mapping.PACKS:
            row = [t for t in rows[5]["triggers"] if name in t["for"]][0]
            self.assertEqual((row["also_on"], row["also_in"], row.get("fills")), ([7], {"7": ["two"]}, [6]), name)

    def test_a_whole_picture_of_its_own_on_another_number_is_no_mistake(self):
        def searched(*rows):
            pics = F.Pictures()
            pics.add("play-0", [(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, before, tick - since) for tick, pic, n, before, since in rows])
            return pics
        both = self.A | F.rect(100, 20, 120, 30)       # through mask 0 it is A, but it is another picture
        self.record((0, self.A, 5, 0), (3000, 0, 7, 5), (6000, self.A, 7, 5), (8000, both, 7, 5), (9000, 0, 255, 7))
        seen = searched((0, self.A, 5, 0, 0), (3000, self.B, 6, 5, 3000), (5000, 0, 6, 5, 3000))
        for pics, right, elsewhere, same in ((None, 50.0, {"7": 3.0}, None), (seen, 75.0, {"7": 1.0}, {"7": 2.0})):
            for name in ("serum", "pin2dmd"):
                row = [t for t in self.score(self.found(), pics=pics)[1][5]["triggers"] if name in t["for"]][0]
                self.assertEqual((row["right"], row["elsewhere"], row.get("same_on")), (right, elsewhere, same), name)
        # A was up on 5 only while it was going, and on 6 for long: it is a picture of 6
        less = searched((0, self.A, 5, 0, 0), (500, self.B, 6, 5, 500), (2000, self.A, 6, 5, 500), (20000, 0, 6, 5, 500))
        self.assertEqual(mapping.shown_on(less, self.A), {6})
        # the last picture of the screen before just stays up
        stays = searched((0, self.A, 5, 0, 0), (2000, self.A, 6, 5, 2000), (4000, self.B, 6, 5, 2000), (5000, 0, 6, 5, 2000))
        self.assertEqual((mapping.shown_on(stays, self.A), mapping.shown_on(stays, self.B), mapping.shown_on(stays, both)), ({5}, {6}, set()))

    def test_a_screen_reached_by_playing_is_judged_by_play(self):
        """Called up on purpose, 7 shows A, which it never does in play. That counts only as long as 7 was seen too seldom in play."""
        for times, right, count in ((2, 85.7, 3), (3, 100.0, 3)):
            for r in range(times):
                self.record((0, self.A, 5, 0), (3000, self.C | F.rect(0, 0, 3 + r, 3), 7, 5), (6000, 0, 255, 7), name="play-%d" % r)
            self.record((0, self.B, 7, 0), (1000, self.A, 7, 0), (2000, 0, 255, 7), name="sweep-0007")
            data, rows = self.score(self.found())
            for name in mapping.PACKS:
                self.assertEqual([t["right"] for t in rows[5]["triggers"] if name in t["for"]], [right], name)
            self.assertEqual(rows[7]["test"]["appearances"], count)

    def test_a_start_that_recordings_share_counts_once(self):
        """Three recordings are the same for 10 s, and one of them goes on alone."""
        same = [(0, self.A, 5, 0), (2000, 0, 7, 5), (6000, self.A, 7, 5), (7000, 0, 6, 7), (10000, self.B, 5, 6)]
        for r, more in enumerate(([(12000, 0, 255, 5)], [(12000, 0, 255, 5)], [(15000, self.A, 5, 6), (17000, 0, 255, 5)])):
            self.record(*(same + more), name="play-%d" % r)
        data, rows = self.score(self.found())
        self.assertEqual([rows[n]["test"]["appearances"] for n in (5, 6, 7)], [3, 1, 1])       # the last screen of all is not over at the same time
        self.assertEqual({name: t["elsewhere"] for t in rows[5]["triggers"] for name in t["for"]}, dict.fromkeys(mapping.PACKS, {"7": 1.0}))

    def test_a_short_screen_that_a_trigger_takes_over_is_told(self):
        """A is on 5 for minutes and for 2 s of the 10 s that 7 is up, which is next to nothing for the trigger."""
        for up, told in ((2000, {"7": 2.0}), (400, None)):
            self.record((0, self.A, 5, 0), (300000, 0, 7, 5), (302000, self.A, 7, 5), (302000 + up, 0, 7, 5), (310000, 0, 255, 7))
            old = mapping.test_triggers(self.found(), self.tmp, self.CONF, 1)
            self.record((0, self.A, 5, 0), (4000, 0, 255, 5))
            new, frames = mapping.test_triggers(self.found(), self.tmp, self.CONF, 1), {n: (1, {}, 1, 1, (1, {}, None, 1)) for n in (5, 6, 7)}
            row = {s["number"]: s for s in mapping.make_map(self.found(), self.CONF, {}, {}, F.Pictures(), new, frames, old)["screens"]}[5]["triggers"][0]
            self.assertEqual((row.get("search_elsewhere"), row.get("search_right")), (told, told and 99.3))

    def test_a_picture_left_over_from_another_screen_is_no_excuse(self):
        """The big picture is 7's. It blinks, the number goes on to 5, and 7 is drawn once more before 5 is."""
        big = self.A | F.rect(100, 20, 120, 30) | F.rect(60, 20, 90, 30)
        pics = F.Pictures()
        pics.add("play-0", [(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, 7, tick - since) for tick, pic, n, since in
                            ((0, big, 7, 0), (9500, 0, 7, 0), (9700, 0, 5, 9700), (9800, big, 5, 9700), (10500, self.A, 5, 9700), (14000, 0, 5, 9700))])
        self.assertEqual(mapping.shown_on(pics, big), {5, 7})
        self.record((0, self.A, 5, 0), (1000, 0, 7, 5), (3000, big, 7, 5), (33000, 0, 255, 7))
        for name in ("serum", "pin2dmd"):
            row = [t for t in self.score(self.found(), pics=pics)[1][5]["triggers"] if name in t["for"]][0]
            self.assertEqual((row["right"], row["elsewhere"], "same_on" in row), (3.2, {"7": 30.0}, False), name)
        # nor on a third screen that shows it too
        pics = F.Pictures()
        pics.add("play-0", [(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, was, tick - since) for tick, pic, n, was, since in
                            ((0, big, 8, 0, 0), (3000, 0, 7, 8, 3000), (3100, big, 7, 8, 3000), (9000, 0, 7, 8, 3000), (9200, 0, 5, 7, 9200),
                             (9300, big, 5, 7, 9200), (10000, self.A, 5, 7, 9200), (14000, 0, 5, 7, 9200))])
        self.record((0, self.A, 5, 0), (1000, 0, 8, 5), (3000, big, 8, 5), (33000, 0, 255, 8))
        for name in ("serum", "pin2dmd"):
            row = [t for t in self.score(self.found(), pics=pics)[1][5]["triggers"] if name in t["for"]][0]
            self.assertEqual((row["right"], row["elsewhere"], "same_on" in row), (3.2, {"8": 30.0}, False), name)

    def test_clashes_seen_in_the_search_are_told(self):
        self.record((0, self.A, 5, 0), (4000, 0, 7, 5), (6000, self.A, 7, 5), (7000, 0, 255, 7))
        found, frames = self.found(), {n: (1, {}, 1, 1, (1, {}, None, 1)) for n in (5, 6, 7)}
        old = mapping.test_triggers(found, self.tmp, self.CONF, 1)
        self.record((0, self.A, 5, 0), (4000, 0, 255, 5))
        new = mapping.test_triggers(found, self.tmp, self.CONF, 1)
        for searched, extra in ((old, (80.0, {"7": 1.0})), (new, (None, None)), (None, (None, None))):
            row = {s["number"]: s for s in mapping.make_map(found, self.CONF, {}, {}, F.Pictures(), new, frames, searched)["screens"]}[5]["triggers"][0]
            self.assertEqual((row["right"], row["elsewhere"], row.get("search_right"), row.get("search_elsewhere")), (100.0, {}) + extra)
        # the same whole picture, met on another number in the search but not in the test
        known = F.Pictures()
        known.add("play-0", [(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, 7, 9999) for tick, pic, n in ((0, self.A, 5), (4000, self.B, 6), (5000, 0, 255))])
        self.record((0, self.A, 5, 0), (4000, 0, 7, 5), (6000, self.A, 7, 5), (7000, 0, 255, 7))
        old = mapping.test_triggers(found, self.tmp, self.CONF, 1, known)
        for tested, same, extra in ((new, None, {"7": 1.0}), (old, {"7": 1.0}, None)):
            row = {s["number"]: s for s in mapping.make_map(found, self.CONF, {}, {}, F.Pictures(), tested, frames, old)["screens"]}[5]["triggers"][0]
            self.assertEqual((row.get("same_on"), row.get("search_same_on"), "search_right" in row), (same, extra, False))

    def score(self, found, conf=None, pics=None):
        conf = conf or self.CONF
        tested = mapping.test_triggers(found, self.tmp, conf, 1, pics)
        frames = {n: (1, {}, 1, 1, (.5, {7: .5}, "low", .25) if n == 5 else (1, {}, None, 1)) for n in (5, 6, 7)}
        data = mapping.make_map(found, conf, {}, {}, F.Pictures(), tested, frames)
        return data, {s["number"]: s for s in data["screens"]}

    def test_every_figure(self):
        self.record((0, self.A, 5, 0), (2000, self.B, 6, 5),            # 5 caught for 2 s, 6 caught
                    (5000, self.B | self.C, 6, 5),                       # still B through mask 0
                    (6000, 0, 7, 6), (8000, self.A, 7, 6),               # 7: nothing of its own; A fires there for 1 s
                    (9000, 0, 5, 7), (9300, self.A, 6, 5), (9500, 0, 6, 5),     # 5 for 0.3 s only; 6 without its picture
                    (12000, self.B, 5, 6), (14000, self.A, 5, 6),        # 6's picture stays up into 5 for 2 s, then 5 itself
                    (15000, self.C, 5, 6), (15050, 0, 9, 5), (16000, 0, 255, 9))
        data, rows = self.score(self.found())
        s = data["summary"]
        self.assertEqual((s["screens"], s["test_recordings"], s["test_appearances"]), (3, 1, 6))
        self.assertEqual([(s[k]["with_trigger"], s[k]["masks"], s[k]["triggers"]) for k in ("serum", "pin2dmd", "shape")], [(2, 1, 2), (2, 2, 3), (2, 1, 2)])
        self.assertEqual(rows[5]["test"], dict(appearances=2, serum=[2, 1], pin2dmd=[2, 1], shape=[2, 1], time=dict.fromkeys(mapping.PACKS, round(100 * 3000 / 5050.0, 1)), delay_ms=2000))
        self.assertEqual({k: rows[6]["test"][k] for k in ("appearances", "serum", "pin2dmd", "delay_ms")}, dict(appearances=2, serum=[1, 1], pin2dmd=[1, 1], delay_ms=0))
        self.assertEqual(rows[7]["test"]["serum"], [0, 0])
        self.assertEqual(rows[7]["triggers"], [])
        self.assertEqual(rows[7]["not_unique"], [dict(keep=[[60, 20, 100, 29]], time=60.0, also_on=[6])])
        a, b = rows[5]["triggers"][0], rows[6]["triggers"][0]
        # A: 2 s and 1 s on 5. Of its second on 7 the last 0.2 s come just before the change to 5; its 0.2 s on 6 follow 5 directly. Those are left out.
        self.assertEqual((a["right"], a["elsewhere"], a["fired"]), (round(100 * 3000 / 3800.0, 1), {"7": 0.8}, 2))
        # B: 4 s on 6, and 2 s on 5 right after it. The first 1.5 s of those are left out, the rest is not.
        self.assertEqual((b["right"], b["elsewhere"], b["fired"]), (88.9, {"5": 0.5}, 1))
        self.assertNotIn("right_shape", a)
        self.assertEqual([t["for"] for t in rows[6]["triggers"]], [["serum", "pin2dmd"], ["pin2dmd"]])
        # C, only for PIN2DMD: 1 s on 6 beside B, and 0.05 s on 5, too long after the change to 5 to be left out
        c = rows[6]["triggers"][1]
        self.assertEqual((c["fired"], c["right"], c["elsewhere"], sorted(c["codes"])), (1, 95.2, {}, ["plane1"]))
        self.assertEqual([rows[n]["seen"] for n in (5, 6, 7)], ["played"] * 3)      # 7 only in the test recordings
        self.assertEqual([m["for"] for m in data["masks"]], [["serum", "pin2dmd"], ["pin2dmd"]])
        self.assertEqual([m["covered_so_far"] for m in data["masks"]], [{"serum": 60.0, "pin2dmd": 60.0}, {"pin2dmd": 80.0}])
        self.assertEqual((s["serum"]["caught"], s["serum"]["alone"]), (50.0, 33.3))        # 3 of 6: 5 twice, 6 once
        self.assertEqual(s["serum"]["right"], round(100 * 7000 / 8300.0, 1))
        self.assertEqual(s["pin2dmd"]["right"], round(100 * 15000 / 17650.0, 1))        # both planes of A and B, one of C
        self.assertEqual((s["serum"]["reliable"], s["pin2dmd"]["reliable"]), (0, 1))
        self.assertEqual(s["missing"], [9])

    def test_a_trigger_for_pin2dmd_only_is_judged_by_its_plane_codes(self):
        low = sum(1 << 2 * i for i in range(F.DOTS) if self.C >> 2 * i & 3)     # C has level 2 only: this has the same shape on the other plane
        self.record((0, self.C, 6, 0), (1000, 0, 7, 6), (3000, low, 7, 6), (6000, 0, 255, 7))
        c = self.score(self.found())[1][6]["triggers"][1]
        self.assertEqual((c["for"], c["fired"], c["right"], c["elsewhere"]), (["pin2dmd"], 1, 25.0, {"7": 3.0}))
        self.record((0, 0, 7, 0), (1000, 0, 255, 7))
        c = self.score(self.found())[1][6]["triggers"][1]
        self.assertEqual((c["fired"], c["right"], c["elsewhere"]), (0, None, {}))

    def test_a_pin2dmd_code_fires_through_any_mask(self):
        """A code belongs to no mask: it also counts where another mask of the pack, or none, leaves just its dots."""
        wide, dot = toygame.patch(9, 100, 1, 20, 5), 3 << 2 * (128 * 29 + 70)
        found = self.found()
        found["shapes"] = [self.SHAPES[0], ((60, 20, 100, 30),)]        # one row more, so that this mask sees the dot
        self.record((0, self.C | wide, 7, 0), (1000, 0, 7, 0), (1500, self.C, 7, 0), (3000, self.C | wide | dot, 7, 0), (6000, 0, 255, 7))
        self.assertEqual(self.score(found)[1][6]["triggers"][1]["elsewhere"], {"7": 2.5})
        lay = F.Layout(5, (60, 20, 100, 29), toygame.patch(12, 60, 20, 40, 9), 1, {0})
        lay.settle([lay.value], [1000])
        found["items"].append(dict(layout=lay, screens={5}))
        found["shapes"].append(self.SHAPES[1])                          # a mask for another trigger that hides the dot
        found["bank"] = [0, 1, 2]
        found["pin2dmd"][5].append((2, 3, 1, 1, 9))
        found["forms"][2, 3], found["where"]["pin2dmd"][2, 3] = ["levels", "plane0", "plane1"], {}
        self.assertEqual(self.score(found)[1][6]["triggers"][1]["elsewhere"], {"7": 5.5})

    def test_the_pages_the_machine_sent_count_if_recorded(self):
        """Three pages that all differ: C is on one of them, but on neither bit plane of the picture they add up to."""
        one = F.lit(self.C)
        two, three = [F.lit(toygame.patch(j, 0, 0, 128, 32)) for j in (21, 22)]
        total = sum((sum(page >> 2 * i & 1 for page in (one, two, three))) << 2 * i for i in range(F.DOTS))
        self.record((0, total, 7, 0), (1000, 0, 7, 0), (2000, 0, 255, 7))
        self.assertEqual(self.score(self.found())[1][6]["triggers"][1]["elsewhere"], {})
        with open(os.path.join(self.tmp, "play-1.raw"), "wb") as f:
            f.write(struct.pack("<I", 0) + b"".join(mapuse.packed(page).to_bytes(512, "little") for page in (one, two, three)))
        self.assertEqual(self.score(self.found())[1][6]["triggers"][1]["elsewhere"], {"7": 1.0})
        with open(os.path.join(self.tmp, "play-1.raw"), "ab") as f:
            f.write(b"x")
        with self.assertRaises(ValueError):
            self.score(self.found())

        # a picture that another one stands for has no pages, even if the two are alike in one bit plane
        self.assertTrue(mapping._made_of(total, one, two, three))
        self.assertFalse(mapping._made_of(total & F.ALL, one, two, three))
        self.assertFalse(mapping._made_of(total ^ 1, one, two, three))

    def test_a_look_of_two_screens_is_no_mistake_on_what_covers_either(self):
        """A is a picture of 5 and of 8. 6 is drawn over 8, and A may show there, although it was found on 5."""
        self.record((0, self.A, 5, 0), (3000, self.B, 6, 5), (4000, self.A, 6, 5), (6000, 0, 255, 6))
        for over, clean in (({}, 0), ({(8, 0): frozenset({6})}, 1), ({(5, 0): frozenset({6})}, 1), ({(8, 0): frozenset({7})}, 0)):
            found = self.found(over=over)
            found["items"][0].update(screens={5, 8}, screens_in={0: {5, 8}})
            some = mapping.test_triggers(found, self.tmp, self.CONF, 1)["screens"][6]
            self.assertEqual([(some["caught"][name], some["clean"][name]) for name in ("serum", "pin2dmd")], [(1, clean)] * 2, over)

    def test_a_flash_gives_no_error_rate(self):
        for ms, right, away in ((90, None, {}), (110, 0.0, {"7": 0.1})):
            self.record((0, 0, 7, 0), (3000, self.A, 7, 0), (3000 + ms, 0, 7, 0), (6000, 0, 255, 7))
            a = self.score(self.found())[1][5]["triggers"][0]
            self.assertEqual((a["fired"], a["right"], a["elsewhere"]), (0, right, away))

    def test_the_old_picture_counts_as_wrong_after_a_moment(self):
        spot = toygame.patch(9, 110, 2, 10, 5)
        self.record((0, self.A, 5, 0), (1000, self.A, 6, 5), (4000, self.A | spot, 6, 5), (6000, 0, 255, 6))
        a = self.score(self.found())[1][5]["triggers"][0]
        self.assertEqual((a["right"], a["elsewhere"]), (round(100 * 1 / 4.5, 1), {"6": 3.5}))     # 5 s on 6, less the first 1.5 s

    def test_the_next_screen_may_be_up_a_moment_early(self):
        self.record((0, 0, 7, 0), (1000, self.A, 7, 0), (1150, self.A, 5, 7), (2150, 0, 255, 5))
        a = self.score(self.found())[1][5]["triggers"][0]
        self.assertEqual((a["right"], a["elsewhere"]), (100.0, {}))
        self.record((0, 0, 7, 0), (1000, self.A, 7, 0), (2000, self.A, 5, 7), (3000, 0, 255, 5))
        a = self.score(self.found())[1][5]["triggers"][0]
        self.assertEqual((a["right"], a["elsewhere"]), (55.6, {"7": 0.8}))        # 1 s of 1.8

    def test_a_screen_called_up_on_purpose_is_not_played(self):
        self.record((0, self.A, 5, 0), (1000, 0, 7, 5), (3000, 0, 255, 7), name="sweep-0007")
        self.assertEqual(self.score(self.found())[1][7]["seen"], "forced")
        self.record((0, 0, 7, 0), (300, 0, 255, 7))
        self.assertEqual(self.score(self.found())[1][7]["seen"], "forced")      # up for too short a time
        self.record((0, 0, 7, 0), (400, 0, 255, 7))
        self.assertEqual(self.score(self.found())[1][7]["seen"], "played")

    def test_a_trigger_of_several_screens_counts_once(self):
        self.record((0, self.A, 5, 0), (3000, self.B, 6, 5), (4000, self.B, 5, 6), (6500, 0, 255, 5))
        found = self.found()
        self.assertEqual(self.score(found)[0]["summary"]["serum"]["right"], 80.0)       # A 3 s, B 1 s right and 1 s wrong
        found["items"].append(dict(found["items"][0], layout=F.Layout(7, self.SHAPES[0][0], self.A, 1, {0, 1})))
        found["items"][3]["layout"].settle([self.A], [1000])
        found["serum"][7], found["forms"][0, 3], found["where"]["serum"][0, 3] = [(0, 3, 1, 1, 9)], ["levels"], {}
        data, rows = self.score(found)
        s = data["summary"]["serum"]
        self.assertEqual((len(rows[7]["triggers"]), s["right"]), (1, 80.0))
        # 5 and 7 have the same trigger and nothing else; said to be variants, they do not count as unrelated
        self.assertEqual((s["sharing"], s["sharing_variants"]), (2, 0))
        s = self.score(found, dict(self.CONF, alike=[{5, 7}]))[0]["summary"]["serum"]
        self.assertEqual((s["sharing"], s["sharing_variants"]), (0, 2))

    def test_nothing_tested_is_no_figure(self):
        self.record((0, 0, 255, 0))
        s = self.score(self.found())[0]["summary"]
        self.assertEqual((s["test_recordings"], s["test_appearances"]), (1, 0))
        for name in ("serum", "pin2dmd", "shape"):
            self.assertEqual([s[name][k] for k in ("caught", "alone", "right")], [None] * 3)

    def test_an_empty_recording_is_left_out(self):
        self.record((0, 0, 255, 0))
        self.record(name="play-2")
        with redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.score(self.found())[0]["summary"]["test_recordings"], 1)
        self.assertIn("play-2", said.getvalue())
        self.record()
        with redirect_stderr(io.StringIO()), self.assertRaises(ValueError):
            self.score(self.found())

    def test_another_trigger_firing_as_well_is_counted(self):
        self.record((0, self.A, 5, 0), (1000, self.B, 5, 0), (3000, 0, 5, 0), (4000, 0, 255, 5))
        data, rows = self.score(self.found())
        self.assertEqual(rows[5]["test"]["serum"], [1, 0])
        self.assertEqual(rows[6]["triggers"][0]["elsewhere"], {"5": 2.0})
        # not against 5 if 5 is drawn over 6
        data, rows = self.score(self.found(borrowed={5: {6: 0.4}}, over={(6, 0): {5}}))
        self.assertEqual((rows[5]["also_shows"], rows[5]["test"]["serum"]), ([6], [1, 1]))
        self.assertEqual(rows[6]["triggers"][0]["right"], 0.0)

    def test_only_screens_seen_with_the_picture_are_listed(self):
        self.record((0, self.A, 5, 0), (1000, 0, 255, 5))
        found = self.found()
        found["items"][0]["screens"] = {5, 6, 7}
        found["where"]["serum"][0, 0] = {5: 9000, 6: 900, 7: 30}
        self.assertEqual(self.score(found)[1][5]["triggers"][0]["also_on"], [6])

    def test_each_kind_of_code_is_scored_by_itself(self):
        low = sum(1 << 2 * i for i in range(F.DOTS) if self.A >> 2 * i & 3)      # A at level 1: another picture, the same shape and low plane
        self.record((0, self.A, 5, 0), (1000, 0, 7, 5), (3000, low, 7, 5), (6000, 0, 255, 7))
        data, rows = self.score(self.found())
        t = rows[5]["triggers"][0]
        self.assertEqual((t["for"], t["right"], t["right_shape"], t["elsewhere"]), (["serum"], 100.0, 25.0, {}))
        t = rows[5]["triggers"][1]      # the same mask and picture: a row of its own, because it does worse
        self.assertEqual((t["for"], t["right"], t["elsewhere"], "right_shape" in t), (["pin2dmd"], 25.0, {"7": 3.0}, False))
        self.assertEqual((data["summary"]["serum"]["right"], data["summary"]["pin2dmd"]["right"], data["summary"]["shape"]["right"]), (100.0, 25.0, 25.0))
        self.assertEqual((data["summary"]["serum"]["reliable"], data["summary"]["pin2dmd"]["reliable"]), (1, 0))

    def test_two_looks_with_the_same_lit_dots_count_once_in_shape_mode(self):
        """5 also comes up with all its dots at level 1: two triggers in four levels, one in shape mode. On 7 the same dots are up at level 2."""
        low = sum(1 << 2 * i for i in range(F.DOTS) if self.A >> 2 * i & 3)
        found, lay = self.found(), F.Layout(5, self.SHAPES[0][0], low, 1, {0, 1})
        lay.settle([low], [1000])
        found["items"].append(dict(layout=lay, screens={5}))
        found["serum"][5].append((0, 3, 1, 1, 9))
        found["forms"][0, 3], found["where"]["serum"][0, 3] = ["levels", "shape"], {}
        self.record((0, self.A, 5, 0), (1000, low, 5, 0), (4000, 0, 7, 5), (6000, 2 * low, 7, 5), (8000, self.B, 6, 7), (12000, 0, 255, 6))
        data, rows = self.score(found)
        ours = [t for t in rows[5]["triggers"] if "serum" in t["for"]]
        self.assertEqual((len({t["codes"]["serum"] for t in ours}), len({t["codes"]["serum_shape"] for t in ours})), (2, 1))
        self.assertEqual([(t["right"], t["right_shape"]) for t in ours], [(100.0, 66.7)] * 2)
        # 4 s of 6 s for the one of 5, 4 s of 4 s for the one of 6
        self.assertEqual((data["summary"]["serum"]["right"], data["summary"]["shape"]["right"]), (100.0, 80.0))

    def two(self):
        """The same by two versions of the game. Only the first has C on 6."""
        conf = dict(self.CONF, versions=[dict(set="one", table=None), dict(set="two", table={3: 5, 4: 6, 9: 7})])
        found = self.found()
        found.update(showing={5: {0: 9000, 1: 9000}, 6: {0: 9000, 1: 9000}, 7: {0: 9000}}, alone={("pin2dmd", 6, 1, 2): {1: (0.012, 0.9, False)}}, some_only={"serum": {}, "pin2dmd": {1: [0]}},
                     where={name: {(0, 0): {5: 9000, 5 | 256: 9000}, (0, 1): {6: 900, 6 | 256: 900}, (1, 2): {6: 900, 6 | 256: 10}} for name in ("serum", "pin2dmd")})
        return found, conf

    def test_figures_are_kept_per_version(self):
        found, conf = self.two()
        self.record((0, self.A, 5, 0), (2000, self.B, 6, 5), (4000, 0, 255, 6), version="one")
        self.record((0, self.A, 3, 0), (2000, self.B, 4, 3), (4000, self.A, 9, 4), (5000, 0, 9, 4), (5500, 0, 77, 9), version="two")     # shared numbers 5, 6, 7, none
        data, rows = self.score(found, conf)
        self.assertEqual(rows[5]["test"]["versions"], {"one": [1, 1, 1], "two": [1, 1, 1]})
        self.assertEqual(rows[5]["test"]["serum"], [2, 2])
        # 2 s on 5 in each version, and in the second 1 s on 7: judged by the version where it does worst
        self.assertEqual((rows[5]["triggers"][0]["right"], rows[5]["triggers"][0]["elsewhere"]), (66.7, {"7": 1.0}))
        v = data["summary"]["versions"]
        self.assertEqual({k: (x["screens"], x["test_appearances"], x["serum"]["right"], x["pin2dmd"]["with_trigger"]) for k, x in v.items()},
                         {"one": (3, 2, 100.0, 2), "two": (3, 3, 80.0, 2)})      # 7 turned up in the second only in the test
        self.assertEqual(data["summary"]["serum"]["right"], round(100 * 8 / 9.0, 1))

    def test_what_works_in_some_versions_only_says_why(self):
        found, conf = self.two()
        self.record((0, 0, 255, 0), version="one")
        self.record((0, 0, 255, 0), version="two")
        data, rows = self.score(found, conf)
        a, b, c = rows[5]["triggers"] + rows[6]["triggers"]
        self.assertEqual([t.get("only_in") for t in (a, b, c)], [None, None, ["one"]])
        self.assertEqual((c["could_share"], c["why"]), (1.2, "apart"))
        for limit, why in ((0.4, "partly"), (0.9, "not found")):
            found["alone"]["pin2dmd", 6, 1, 2] = {1: (limit, 0.3, False)}
            self.assertEqual(self.score(found, conf)[1][6]["triggers"][1]["why"], why)
        found["alone"]["pin2dmd", 6, 1, 2] = {1: (None, 0.02, False)}      # shared triggers catch 98% of the screen there, so there is no need
        c = self.score(found, conf)[1][6]["triggers"][1]
        self.assertEqual((c["why"], "could_share" in c, c["uncaught"]), ("extra", False, 2.0))
        found["alone"] = {}         # the other version was only seen in the test
        c = self.score(found, conf)[1][6]["triggers"][1]
        self.assertEqual((c["why"], "could_share" in c), ("not found", False))
        self.assertEqual([m.get("only_in") for m in data["masks"]], [None, {"pin2dmd": ["one"]}])       # nothing else uses that mask
        self.assertEqual((rows[7]["shown_in"], "shown_in" in rows[5]), (["one"], False))
        s = data["summary"]["pin2dmd"]
        self.assertEqual((s["masks"], s["shared_masks"], s["in_every_version"], s["in_some_versions"]), (2, 1, 2, {"apart": 1, "partly": 0, "not found": 0, "codes": 0, "extra": 0}))
        self.assertEqual([data["summary"]["versions"][v]["pin2dmd"]["masks"] for v in ("one", "two")], [2, 1])

    def test_the_reason_when_several_versions_lack_a_trigger(self):
        """What the hardest of them needs counts. Those that are served anyway do not."""
        apart, partly, open_, codes, extra = (0.0, 0.6, False), (0.5, 0.3, False), (1.0, 0.4, False), (None, 0.7, True), (None, 0.01, False)
        for some, want in (((extra, apart), ("apart", 0.0, 60.0)), ((open_, partly, codes), ("partly", 50.0, 40.0)), ((extra, open_), ("not found", 100.0, 40.0)),
                           ((codes, extra), ("codes", None, None)), ((extra, extra), ("extra", None, 1.0)), ((None, partly), ("partly", None, None))):
            got = mapping._why(list(some))
            self.assertEqual((got["why"], got.get("could_share"), got.get("uncaught")), want)

    def test_a_version_with_nothing_to_catch_does_not_count(self):
        """The second version shows an empty picture under number 6 for most of the time."""
        found, conf = self.two()
        found["where"]["pin2dmd"][1, 2] = {6: 9000, 6 | 256: 700}
        self.record((0, 0, 255, 0), version="one")
        self.record((0, 0, 255, 0), version="two")
        for visible, only in (({}, ["one"]), ({6: {0: 9000, 1: 800}}, None), ({6: {0: 9000, 1: 200}}, None), ({6: {0: 9000, 1: 9000}}, ["one"])):
            found["visible"] = visible
            self.assertEqual(self.score(found, conf)[1][6]["triggers"][1].get("only_in"), only)

    def test_a_look_that_two_screens_share_in_one_version_only(self):
        """5 and 7 both show A in the first version. In the second, A on 7 is a wrong match."""
        found, conf = self.two()
        found["items"][0].update(screens={5, 7}, screens_in={0: {5, 7}, 1: {5}})
        for v, a, b in (("one", 5, 7), ("two", 3, 9)):       # shared numbers 5 and 7
            self.record((0, self.A, a, 0), (3000, self.A, b, a), (9000, 0, 255, b), version=v)
        t = self.score(found, conf)[1][5]["triggers"][0]
        self.assertEqual((t["right"], t["elsewhere"], t["also_on"]), (40.0, {"7": 4.5}, [7]))      # the picture may stay up for a moment

    def test_reading_gives_the_right_times(self):
        self.record((0, 0, 1, 0))
        data = self.score(self.found())[0]
        reader = mapuse.Reader(data)

        def rows(*ticks):
            return [(t, p.to_bytes(F.FRAME_BYTES, "little"), 0, 0, 65535) for t, p in ticks]
        dump = rows((0, self.A), (1000, 0), (1200, self.A), (2000, 0), (2600, self.B), (4000, self.A), (5000, 0), (5100, 0))
        self.assertEqual([s[:3] for s in mapuse.spans(reader, dump)], [(0, 2000, [5]), (2600, 4000, [6]), (4000, 5000, [5])])
        # a second run appended to the dump
        self.assertEqual([s[:3] for s in mapuse.spans(reader, dump[4:6] + dump[:2])], [(2600, 4000, [6]), (4000, 4016, [5]), (0, 1000, [5])])
        # frames are numbered from 0 and a picture seen before keeps its number
        more = rows((5200, self.B | self.C), (8000, 0))
        got = {reader.triggers[t][0]: (tick, ms, dict(frames)) for t, (tick, ms, frames) in mapuse.matches(reader, dump + more).items()}
        self.assertEqual(got, {5: (0, 2800, {0: 2800}), 6: (2600, 4200, {2: 1400, 3: 2800})})

    def test_what_old_firmware_with_ten_masks_catches(self):
        """The first mask is 5's, then come nine that only 6 needs, and the mask of 7 is the eleventh. Its code also shows through no mask, but here
        the picture has more on it."""
        spots = [(12 * (j % 10), 20, 12 * (j % 10) + 10, 28) for j in range(9)]
        pics = [self.A] + [toygame.patch(20 + j, *spots[j][:2], 10, 8) for j in range(9)] + [toygame.patch(3, 60, 5, 40, 9)]
        shapes = [((10, 5, 50, 14),)] + [(box,) for box in spots] + [((60, 5, 100, 14),)]
        items = []
        for n, pic, shape in zip([5] + [6] * 9 + [7], pics, shapes):
            lay = F.Layout(n, shape[0], pic, 1, {0, 1})
            lay.settle([pic], [1000])
            items.append(dict(layout=lay, screens={n}))
        keys_ = [(j, j) for j in range(11)]
        rows = {5: [(0, 0, 1, 1, 9)], 6: [(j, j, .1, .1, 9) for j in range(1, 10)], 7: [(10, 10, 1, 1, 9)]}
        found = dict(self.found(), items=items, shapes=shapes, bank=list(range(11)), serum=rows, pin2dmd=rows, shared={}, gains={"serum": {}, "pin2dmd": {}},
                     forms={key: ["levels", "plane0", "plane1"] for key in keys_}, where={name: {key: {} for key in keys_} for name in mapping.PACKS})
        self.assertEqual(mapping.first_ten(found), set(range(10)) | {None})
        dot = F.rect(120, 0, 121, 1)
        self.record((0, self.A | dot, 5, 0), (2000, pics[3] | dot, 6, 5), (4000, pics[10] | dot, 7, 6), (6000, pics[10] | dot, 7, 6), (8000, 0, 255, 7))
        data = self.score(found)[0]
        self.assertEqual((data["summary"]["pin2dmd"]["caught"], data["summary"]["pin2dmd"]["first_ten"], data["summary"]["pin2dmd"]["first_ten_caught"]), (100.0, 2, 66.7))
        self.assertEqual({s["number"]: s["frame_mask"].get("right_pin2dmd") for s in data["screens"]}, {5: 50.0, 6: None, 7: None})
        self.assertEqual([(s["frame_mask"].get("plane"), s["frame_mask"].get("right_wrong_plane")) for s in data["screens"]], [("low", 25.0), (None, None), (None, None)])

    def test_the_two_codes_of_a_pin2dmd_trigger_are_listed_apart(self):
        """The PIN2DMD editor counts every frame of a dump, repeats too. A code that is the same for both planes is one trigger."""
        self.record((0, 0, 1, 0))
        data = self.score(self.found())[0]
        rows = [t for s in data["screens"] if s["number"] == 5 for t in s["triggers"] if "pin2dmd" in t["for"]]
        self.assertEqual(len(rows), 1)
        low, high = [F.lit(pic) for pic in (self.A, self.B)]
        rows[0]["codes"].update({form: "%08X" % (zlib.crc32(mapuse.packed(x).to_bytes(F.DOTS // 8, "little")) & 0xFFFFFFFF) for form, x in (("plane0", low), ("plane1", high))})
        for s in data["screens"]:
            s["triggers"] = [t for t in s["triggers"] if t is rows[0]]
        dump = [(t, p.to_bytes(F.FRAME_BYTES, "little"), 0, 0, 65535) for t, p in ((0, 0), (100, 0), (200, low), (300, low), (400, high), (900, 0), (1000, low), (1100, 0))]
        reader = mapuse.Reader(data, "pin2dmd")
        got = {reader.triggers[t][2]: (tick, ms, dict(frames)) for t, (tick, ms, frames) in mapuse.matches(reader, dump).items()}
        self.assertEqual(got, {rows[0]["codes"]["plane0"]: (200, 300, {2: 300}), rows[0]["codes"]["plane1"]: (400, 500, {4: 500})})
        self.assertEqual(reader.screens(dump[2][1]), [5])
        rows[0]["codes"]["plane1"] = rows[0]["codes"]["plane0"]
        self.assertEqual(len(mapuse.Reader(data, "pin2dmd").triggers), 1)

    def test_reading_the_end_of_an_appended_dump(self):
        self.record((0, 0, 1, 0))
        reader = mapuse.Reader(self.score(self.found())[0], "pin2dmd")
        a, b = [p.to_bytes(F.FRAME_BYTES, "little") for p in (self.A | self.C, self.A)]      # triggers of 5 and 6 fire on the first
        self.assertEqual(mapuse.spans(reader, [(100, a, 0, 0, 0), (3, b, 0, 0, 0)]), [(100, 116, [5, 6], []), (3, 19, [5], [])])

    def test_a_stretch_goes_to_the_screen_with_a_trigger_of_its_own(self):
        """Both screens fire all the time. The code of 6 is listed for 7 as well, the one of 5 for no other."""
        both = (self.A | self.C).to_bytes(F.FRAME_BYTES, "little")
        self.record((0, 0, 1, 0))
        data = self.score(self.found())[0]
        rows = {s["number"]: [t for t in s["triggers"] if "pin2dmd" in t["for"]] for s in data["screens"]}
        for five, six, first in (([], [7], 5), ([7], [], 6)):
            for t in rows[5]:
                t["also_on"] = five
            for t in rows[6]:
                t["also_on"] = six
            reader = mapuse.Reader(data, "pin2dmd")
            self.assertEqual((reader.alone(both), mapuse.spans(reader, [(0, both, 0, 0, 0), (2000, bytes(F.FRAME_BYTES), 0, 0, 0)])[0][2][0]), ({first}, first))

    def test_look_alike_screens_are_read_as_one_stretch(self):
        shape, pics = F.rect(10, 5, 50, 14), (self.A, self.B)

        def screen(n, *looks):
            return {"number": n, "name": "Screen", "test": dict(appearances=1), "triggers": [{"mask": "M01", "for": ["serum"], "also_on": also, "codes": dict(
                serum="%08X" % keys.serum(pics[j], shape))} for j, also in looks]}

        def read(*screens):
            reader = mapuse.Reader(dict(masks=[dict(id="M01", keep=[[10, 5, 50, 14]])], screens=list(screens)))
            return mapuse.spans(reader, [(t, pics[j].to_bytes(F.FRAME_BYTES, "little"), 0, 0, 0) for t, j in ((0, 0), (1000, 1), (3000, 0), (3500, 1))])
        # A is listed for 1, B for 2, and each is said to be on the other screen too: one stretch, named after the one up longest
        self.assertEqual(read(screen(1, (0, [2])), screen(2, (1, [1]))), [(0, 3516, [2, 1], [])])
        # without that they are different screens
        self.assertEqual([s[:3] for s in read(screen(1, (0, [])), screen(2, (1, [])))], [(0, 1000, [1]), (1000, 3000, [2]), (3000, 3500, [1]), (3500, 3516, [2])])
        # 1 explains both pictures, 2 only the longer one
        self.assertEqual(read(screen(1, (0, []), (1, [2])), screen(2, (1, [1]))), [(0, 3516, [1, 2], [])])

    def test_reader_puts_the_common_screen_first(self):
        data = dict(masks=[dict(id="M01", keep=[[10, 5, 50, 14]])], screens=[
            {"number": n, "name": "Screen", "test": dict(appearances=seen), "triggers": [{"mask": "M01", "for": ["serum"], "also_on": [1, 2, 3], "codes": dict(
                serum="%08X" % keys.serum(self.A, F.rect(10, 5, 50, 14)))}]} for n, seen in ((1, 4), (2, 90))])
        raw = self.A.to_bytes(F.FRAME_BYTES, "little")
        self.assertEqual(mapuse.Reader(data).screens(raw), [2, 1])
        self.assertEqual(mapuse.spans(mapuse.Reader(data), [(0, raw, 0, 0, 0)]), [(0, 16, [2, 1], [3])])

    def test_the_read_command(self):
        self.record((0, 0, 1, 0))
        found = self.found()
        found["free"] = 2       # B as a whole picture, which needs no mask
        found["shapes"] = self.SHAPES + [(F.WHOLE,)]
        found["items"].append(dict(layout=F.whole_picture(6, self.B, 1, {0, 1}), screens={6}, whole=True))
        found["serum"][6].append((2, 3, .3, .3, 9))
        found["forms"][2, 3], found["where"]["serum"][2, 3] = ["levels"], {}
        data = self.score(found)[0]
        data.update(title="Toy", versions=[dict(set="toy", revision="L-1"), dict(set="toy_b", revision="L-2")])
        data["screens"][0]["triggers"][0]["also_on"] = [7]
        rows = [(t, p.to_bytes(F.FRAME_BYTES, "little"), 0, 0, 65535) for t, p in ((0, self.A), (1000, 0), (5000, self.B | self.C), (7000, self.B), (7100, 0))]
        paths = {name: os.path.join(self.tmp, name) for name in ("map.json", "dump.txt", "blank.txt")}
        with open(paths["map.json"], "w") as f:
            json.dump(data, f)
        for name, part in (("dump.txt", rows), ("blank.txt", rows[1:2])):
            with open(paths[name], "w") as f:
                f.write(toygame.text_dump(part))
        paths["dump.txt.gz"] = os.path.join(self.tmp, "dump.txt.gz")
        with open(paths["dump.txt"], "rb") as f, gzip.open(paths["dump.txt.gz"], "wb") as packed:
            packed.write(f.read())

        def read(dump, *more):
            out, apart = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(apart):
                code = mapuse.main(["read", paths["map.json"], paths[dump]] + list(more))
            self.assertEqual(project.CREDIT in apart.getvalue(), code == 0)      # apart from the list, which may go to another program
            return code, out.getvalue().splitlines()
        code, plain = read("dump.txt")
        self.assertEqual((code, len(plain)), (0, 2))
        self.assertRegex(plain[0], r"^ +0\.00 s +1\.00 s +5  Screen 5  \(also matches 7\)$")
        self.assertRegex(plain[1], r"^ +5\.00 s +2\.10 s +6  Screen 6$")
        self.assertEqual(read("dump.txt.gz"), (0, plain))        # packed, as the PIN2DMD editor wants it
        a, b = [keys.serum(p, F.rects(shape)) for p, shape in ((self.A, self.SHAPES[0]), (self.B, self.SHAPES[0]))]
        code, lines = read("dump.txt", "--triggers")
        self.assertEqual((code, len(lines)), (0, 4))
        self.assertEqual([line.split() for line in lines[1:]], [
            ["0.00", "1.00", "1", "0", "0", "M01", "%08X" % a, "5", "Screen", "5", "(also", "matches", "7)"],
            ["5.00", "2.10", "2", "2", "2", "M01", "%08X" % b, "6", "Screen", "6"],
            ["7.00", "0.10", "1", "3", "3", "none", "%08X" % keys.serum(self.B, F.ALL), "6", "Screen", "6"]])
        code, lines = read("dump.txt", "--triggers", "--tool", "pin2dmd")
        codes = {n: "%08X" % keys.plane(p, F.ALL, 0) for n, p in ((5, self.A), (6, self.B))}      # both planes are the same
        self.assertEqual([line.split()[5:8] for line in lines[1:]], [["M01", codes[5], "5"], ["M01", codes[6], "6"], ["M02", "%08X" % keys.plane(self.C, F.ALL, 1), "6"]])
        code, lines = read("blank.txt")
        self.assertEqual((code, len(lines)), (1, 1))
        self.assertIn("no screen recognised", lines[0])
        self.assertIn("L-1 or L-2", lines[0])

    def test_the_number_of_processes_is_checked_first(self):
        for jobs in ("0", "-1", "two"):
            with redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
                mapuse.main(["make", "toy", "--build", "x", "--test", "x", "--out", "x", "--jobs", jobs])
            self.assertEqual(end.exception.code, 2)
            self.assertIn("number of processes", said.getvalue())


def plain_view(count):
    """What there is to catch of a screen: so many pictures, all of one version."""
    return list(range(count)), [], {}, {0: ((1 << count) - 1, 0)}


class WholeSearches(unittest.TestCase):
    """Small games made up to go wrong in one way, searched from start to end. A version is given as ``{screen: (picture(rng, j, count), count)}``."""
    CONF = dict(not_screens=[0, 255], nobody=[255], alike=[], weights={}, sequences=[])

    @staticmethod
    def around(rng, *parts):
        """A busy picture with fixed pieces in it: ``(box, dots)``."""
        pic = rng.getrandbits(2 * F.DOTS)
        for box, dots in parts:
            pic = pic & ~F.full(F.rect(*box)) | dots
        return pic

    def search(self, versions, recordings=3, step=500, **settings):
        p = F.Pictures(none=self.CONF["nobody"])
        for v, screens in enumerate(versions):
            for r in range(recordings):
                rng, rows, t = random.Random((1000 + v) * 100 + r), [], 0
                for n in rng.sample(sorted(screens), len(screens)):
                    draw, count = screens[n]
                    rows += [(t + step * j, draw(rng, j, count).to_bytes(F.FRAME_BYTES, "little"), n, 255, min(65535, 2000 + step * j)) for j in range(count)]
                    rows.append((t + step * count, bytes(F.FRAME_BYTES), 255, n, 0))
                    t += step * count + 2000
                p.add("play-%d-%d" % (v, r), rows, v)
        return p, mapping.find_masks(p, dict(self.CONF, **settings), 1)

    def test_what_is_drawn_for_one_screen_does_not_depend_on_the_others(self):
        """The weight of the score used to change which appearances of all other screens were looked at, and with them their triggers."""
        rng, p = random.Random(3), F.Pictures(none=[255])
        for r in range(100):
            rows = [(k * 500, rng.getrandbits(2 * F.DOTS).to_bytes(F.FRAME_BYTES, "little"), 5 + k // 4, 255, 2000 + k * 500) for k in range(12)]
            p.add("play-%d" % r, rows + [(6000, bytes(F.FRAME_BYTES), 255, 7, 0)], 0)
        for shows in (60, F.MANY):
            one, other, few = [F.sample_views(p, on, random.Random(1), shows=shows, weight=w) for on, w in (({5, 6, 7}, None), ({5, 6, 7}, {5: 3}), ({6, 7}, None))]
            self.assertNotEqual(len(one[5][1]) if shows == 60 else len(one[5][0]), len(other[5][1]) if shows == 60 else len(other[5][0]))
            for n in (6, 7):
                self.assertEqual(one[n], other[n])
                self.assertEqual(one[n], few[n])

    def test_many_appearances_are_looked_at_once_the_masks_are_chosen(self):
        """In The Getaway, a kind of car wipe that was one in twelve was not among the 60 looked at, and lost its trigger. One in thirty is seen now."""
        drawn, real = [], F.sample_views
        def spy(*args, **more):
            drawn.append(real(*args, **more))
            return drawn[-1]
        box, title = (2, 1, 46, 12), toygame.patch(70, 2, 1, 44, 11)
        F.sample_views = spy
        try:
            p = F.Pictures(none=[255])
            for r in range(3):
                rng, rows = random.Random(r), []
                for j in range(120):
                    rows += [(j * 2000, self.around(rng, (box, title)).to_bytes(F.FRAME_BYTES, "little"), 1, 255, 0), (j * 2000 + 1000, bytes(F.FRAME_BYTES), 255, 1, 0)]
                p.add("play-%d" % r, rows, 0)
            mapping.find_masks(p, dict(self.CONF), 1)
        finally:
            F.sample_views = real
        self.assertEqual([60, F.MANY], sorted({len(v[1][1]) for v in drawn}))

    def test_the_chosen_masks_take_on_rarer_looks_too(self):
        """Screen 1 shows one title for most of its time and three others for 5% each. That is not worth a mask, but the mask of the first
        tells two of them as well. The third is the title of screen 2, so it is not for screen 1 alone."""
        box, titles = (2, 1, 46, 12), [toygame.patch(60 + j, 2, 1, 44, 11) for j in range(5)]
        turn = {j + d: k for k, j in enumerate((20, 50, 80), 1) for d in range(5)}
        p, found = self.search([{1: (lambda rng, j, n: self.around(rng, (box, titles[turn.get(j, 0)])), 100),
                                 2: (lambda rng, j, n: self.around(rng, (box, titles[3])), 100),
                                 3: (lambda rng, j, n: self.around(rng, (box, titles[4])), 100)}])
        first = mapping.choose_masks(p, self.CONF, 1)

        def looks(some, tool, n):
            return {titles.index(t) for m, k in {t[:2] for t in some[tool][n]} for t in titles if t == some["items"][k]["layout"].ref & F.full(F.rect(*box))}
        for tool in ("serum", "pin2dmd"):
            self.assertLess(looks(first, tool, 1), {0, 1, 2}, tool)
            self.assertLessEqual({0, 1, 2}, looks(found, tool, 1), tool)
            for m, k in {t[:2] for t in found[tool][1]}:
                if 3 in looks(dict(found, **{tool: {1: [(m, k)]}}), tool, 1):
                    self.assertIn(2, found["items"][k]["screens"])
        self.assertEqual({first["shapes"][m] for m in first["bank"]}, {found["shapes"][m] for m in found["bank"]})
        self.assertEqual(mapping.fill(first, p, self.CONF, 1)["serum"], found["serum"])

    def test_a_flash_at_the_start_does_not_push_the_title_out(self):
        """5 shows a word for its first second and then its title. 6 is drawn over it and still shows the title for a while. A trigger for the
        word is there each time 5 comes up, but that is no reason to leave out the title."""
        box = (2, 1, 102, 24)
        title, word, six, seven = [toygame.patch(60 + j, 2, 1, 100, 23) for j in range(4)]
        _, found = self.search([{5: (lambda rng, j, n: self.around(rng, (box, word if j < 2 else title)), 100),
                                 6: (lambda rng, j, n: self.around(rng, (box, title if j < 10 else six)), 50),
                                 7: (lambda rng, j, n: self.around(rng, (box, seven)), 60)}])
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 5), 0.9, tool)

    def test_whole_pictures_do_not_stand_in_for_a_mask(self):
        """5 has one word all the time, on a few still backgrounds and on noise. 6 shows the word for a moment, brighter, which a bit plane does
        not tell. The codes of the still pictures are worth too little to do without a mask that strays by so little."""
        word, six, seven = [toygame.patch(j, 2, 1, 44, 11, 1) for j in (60, 80, 81)]
        area, still = F.full(F.rect(0, 14, 128, 32)), [toygame.patch(200 + j, 0, 14, 128, 18) for j in range(5)]

        def five(rng, j, n):
            k = 0 if j < 36 else 1 + (j - 36) // 2
            return word | (still[k] if k < 5 else rng.getrandbits(2 * F.DOTS) & area)
        _, found = self.search([{5: (five, 50), 6: (lambda rng, j, n: (word * 3 if j == 50 else six) | rng.getrandbits(2 * F.DOTS) & area, 100),
                                 7: (lambda rng, j, n: seven | rng.getrandbits(2 * F.DOTS) & area, 60)}], step=50)
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 5), 0.95, tool)

    def test_a_digit_of_the_score_is_no_trigger_of_a_screen_drawn_over_it(self):
        """5 starts with the score still up and then shows its title. For part of the time the score ends in the same digits."""
        zeros, others = [[toygame.patch(60 + 10 * k + j, 90, 20, 29, 9) for j in range(count)] for k, count in enumerate((1, 40))]
        score, title, six = toygame.patch(63, 2, 14, 57, 15), toygame.patch(61, 2, 1, 44, 11), toygame.patch(62, 2, 1, 44, 11)

        def two(rng, j, n):
            return score | (zeros[0] if j % 3 == 0 else rng.choice(others))
        games = [{2: (two, 400), 5: (lambda rng, j, n: two(rng, j % 5 // 3, n) if j < 40 else title | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(60, 0, 128, 14)), 100),
                  6: (lambda rng, j, n: six, 100)}]
        for weights, shared in (({}, True), ({2: 3}, False)):
            _, found = self.search(games, weights=weights)
            for tool in mapping.PACKS:
                self.assertEqual(any(2 in found["items"][k]["screens"] for m, k, *_ in found[tool][5] if m != found["free"]), shared, (tool, weights))
                self.assertTrue(found[tool][2])
                self.assertGreater(sum(1 for _, k, *_ in found[tool][5] if found["items"][k]["layout"].ref & title == title), 0)

    def test_short_pages_of_the_attract_sequence_get_triggers(self):
        """4 runs through one long page and ten short ones, 0.6% of its time each, that a mask in the list tells apart."""
        box, pages = (2, 1, 46, 12), [toygame.patch(60 + j, 2, 1, 44, 11) for j in range(12)]

        def four(rng, j, n):
            return self.around(rng, (box, pages[0 if j < 470 else 1 + (j - 470) // 3]))
        counts = {}
        for some in ([], [4]):
            _, found = self.search([{4: (four, 500), 5: (lambda rng, j, n: self.around(rng, (box, pages[11])), 100)}], sequences=some)
            counts[bool(some)] = [len({found["items"][k]["layout"].ref & F.full(F.rect(*box)) for _, k, *_ in found[tool][4]}) for tool in mapping.PACKS]
        self.assertGreater(min(counts[True]), max(counts[False]) + 3)

    @staticmethod
    def caught(found, tool, n, version=0):
        """The largest share of a screen that one trigger catches."""
        return max([found["parts"][m, k].get(version, 0) for m, k, *_ in found[tool].get(n, ())], default=0)

    def test_a_picture_shared_in_one_version_is_no_excuse_in_another(self):
        """In the first version 20 and 21 are the same picture. In the others they differ by a line, so a mask must hold that line."""
        logo, one, two = toygame.patch(701, 6, 2, 34, 14), toygame.patch(702, 50, 2, 60, 9), toygame.patch(703, 50, 2, 60, 9)

        def still(*parts):
            return lambda rng, j, count: sum(parts) | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(10, 22, 110, 30)), 6
        rest = {n: still(toygame.patch(720 + n, 6, 2, 34, 14), toygame.patch(740 + n, 50, 2, 60, 9)) for n in (30, 31)}
        same, unlike = dict(rest), dict(rest)
        same.update({20: still(logo, one), 21: still(logo, one)})
        unlike.update({20: still(logo, one), 21: still(logo, two)})
        _, found = self.search([same, unlike, unlike])
        for tool in mapping.PACKS:
            for n, other in ((20, 21), (21, 20)):
                self.assertTrue(all(self.caught(found, tool, n, v) > 0.95 for v in range(3)))
                for m, k, *_ in found[tool][n]:
                    fired = found["where"][tool][m, k]
                    self.assertFalse(any(fired.get(other | v << 8) and fired.get(n | v << 8) for v in (1, 2)))

    def test_a_screen_of_one_version_gets_a_free_place_for_either_tool(self):
        """Screen 60 is in the last version only and has a caption for a third of the time: little for the whole game, but all there is."""
        box, caption = (30, 20, 98, 29), toygame.patch(901, 30, 20, 68, 9)
        rest = {n: (lambda rng, j, count, pic=toygame.patch(910 + n, 10, 2, 100, 16): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 24, 128, 32)), 10) for n in (50, 51)}
        late = {60: (lambda rng, j, count: self.around(rng, *([(box, caption)] if j >= 20 else [])), 30)}
        _, found = self.search([rest] * 6 + [dict(list(rest.items()) + list(late.items()))])
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 60, 6), 0.1)

    def test_a_mask_struck_off_beside_a_wrong_code_comes_back(self):
        """20, 21 and 24 have a title of their own nearly always and a word at one place for 70% of the time. Beside the titles the words are
        not needed. But the title of 20 is also what the mask of 23 leaves of 22, so its bit-plane codes go, and PIN2DMD needs the word after all."""
        place, first, second, short = (80, 20, 124, 31), (4, 2, 40, 18), (50, 2, 80, 18), (4, 2, 40, 12)
        title = {20: (first, toygame.patch(61, 4, 2, 36, 10)), 21: (second, toygame.patch(62, 50, 2, 30, 16)), 24: (second, toygame.patch(63, 50, 2, 30, 16))}

        def titled(n):
            word = place, toygame.patch(46 + n, 80, 20, 44, 11)
            return lambda rng, j, count: self.around(rng, *([title[n]] if j not in (40, 41, 42) else []) + ([word] if j % 10 < 7 or j in (40, 41, 42) else [])), 100
        screens = {n: titled(n) for n in title}
        screens[23] = lambda rng, j, count: self.around(rng, (short, toygame.patch(64, 4, 2, 36, 10))), 20
        screens[22] = lambda rng, j, count: self.around(rng, (first, title[20][1] | toygame.patch(65, 4, 13, 36, 5))), 20
        _, found = self.search([screens])
        self.assertGreater(self.caught(found, "serum", 20), 0.95)
        self.assertGreater(self.caught(found, "pin2dmd", 20), 0.6)

    @staticmethod
    def two_words(part, twin):
        """Screen 20 has one title in both versions for a ``part`` of the time, and all the time a small word, another one in each version. A block
        moves over it. With a ``twin``, screen 21 is just that title."""
        title, words = toygame.patch(91, 4, 14, 120, 16), (toygame.patch(92, 4, 1, 30, 10), toygame.patch(93, 90, 1, 30, 10))

        def moving(rng):
            x, y = rng.randrange(40, 76), rng.randrange(1, 7)
            return F.full(F.rect(x, y, x + 4, y + 4))
        rest = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 15, 100, 14): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 0, 128, 14)), 10) for n in (50, 51)}
        if twin:
            rest[21] = (lambda rng, j, count: title), 20
        return [dict(list(rest.items()) + [(20, ((lambda rng, j, count, word=word: word | moving(rng) | (title if j < part * count else 0)), 20))]) for word in words]

    def test_masks_for_one_version_go_however_many_there_are(self):
        """Each turn leaves out the best of many like it, until all of them are left out at once."""
        _, found = self.search(self.two_words(0.8, False), 4)
        self.assertEqual(found["some_only"], {"serum": {}, "pin2dmd": {}})
        for tool in mapping.PACKS:
            self.assertTrue(all(self.caught(found, tool, 20, v) > 0.75 for v in (0, 1)))

    def test_a_shared_title_is_no_reason_to_mix_up_two_screens(self):
        """Only its word tells 20 from 21, and the versions have different words. No code that serves both is as safe, however much it catches."""
        for part in (0.8, 0.95):
            _, found = self.search(self.two_words(part, True), 4)
            for tool in mapping.PACKS:
                for v in (0, 1):
                    fired = [found["where"][tool][m, k] for m, k, *_ in found[tool][20]]
                    self.assertGreater(max(x.get(20 | v << 8, 0) for x in fired if not any(place & 255 == 21 for place in x)), 0.9 * 4 * 20 * 500)
                self.assertGreater(found["told"][tool][20][1], 0.95)
                why = [mapping._why([x])["why"] for (name, n, _, _), by in found["alone"].items() if (name, n) == (tool, 20) for x in by.values()]
                self.assertTrue(why and set(why) <= {"apart", "partly", "codes"}, why)      # one mask may serve both, with a code for each word

    def test_a_look_of_its_own_is_searched_for_where_a_shared_one_catches_all(self):
        """20 to 23 share a title. Of three words 21 to 23 show two each, and only 20 all three, for 80% of its time."""
        title, words = toygame.patch(91, 2, 1, 60, 10), [toygame.patch(92 + j, 4 + 30 * j, 18, 26, 10) for j in range(3)]
        noise = F.full(F.rect(30, 18, 34, 28) | F.rect(60, 18, 64, 28))

        def screen(on, part=1.0):
            return (lambda rng, j, count: title | rng.getrandbits(2 * F.DOTS) & noise | sum(words[i] for i in (on if j < part * count else ()))), 20
        rest = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 3, 100, 14): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 0, 128, 2)), 10) for n in (50, 51)}
        rest.update({20: screen((0, 1, 2), 0.8), 21: screen((0, 1)), 22: screen((1, 2)), 23: screen((0, 2))})
        _, found = self.search([rest], 4)
        for tool in mapping.PACKS:
            caught, alone, most = found["told"][tool][20]
            self.assertTrue(caught > 0.95 and alone > 0.75, (tool, caught, alone, most))

    def test_a_code_that_is_listed_with_a_variant_beside_it_serves_that_one_too(self):
        """21 is a variant of 20 that is up for a moment only. Both always show a label, and 21 has a few dots of its own besides. 22 shows the label for
        1.5 s: more than the short look of 21 may stray, but not the long one of 20, whose code is listed with 21 beside it anyway."""
        label, dots = toygame.patch(91, 4, 20, 60, 9), F.rect(100, 4, 103, 7)

        def moving(rng, *still):
            return rng.getrandbits(2 * F.DOTS) & ~F.full(F.rects(((4, 20, 64, 29),) + still))
        screens = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 15, 100, 14): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 0, 128, 14)), 10) for n in (50, 51)}
        screens.update({20: (lambda rng, j, count: label | moving(rng), 900), 21: (lambda rng, j, count: label | dots | moving(rng, (100, 4, 103, 7)), 6),
                        22: (lambda rng, j, count: (label if j == 9 else toygame.patch(93, 4, 20, 60, 9)) | moving(rng), 200)})
        with mock.patch.object(self, "CONF", dict(self.CONF, alike=[{20, 21}])):
            _, found = self.search([screens])
        look, own = mapping.looks(found)
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 21), 0.95, tool)
            self.assertLessEqual({m for m, *_ in found[tool][21]}, {m for m, *_ in found[tool][20]}, tool)      # no mask for 21 alone
            self.assertTrue(all(own[look[m, k]][0] == {20, 21} for m, k, *_ in found[tool][21]))

    def crowded(self, labels, weight=None, step=500):
        """The score, 20, shows some labels, and so does the award 30, which has a word of its own. ``labels``: for each the share of the pictures of 20 and of 30."""
        box, own = (4, 2, 48, 13), {n: toygame.patch(200 + n, 80, 19, 40, 10) for n in (30, 50, 51)}
        looks = [toygame.patch(100 + j, 4, 2, 44, 11) for j in range(len(labels))]

        def with_label(which, *more):
            def draw(rng, j, count):
                at = 0
                for look, some in zip(looks, labels):
                    at += some[which]
                    if j < round(at * count):
                        return self.around(rng, (box, look), *more)
                return self.around(rng, *more)
            return draw
        word = (79, 18, 121, 30)
        screens = {20: (with_label(0), 500), 30: (with_label(1, (word, own[30])), 100)}
        screens.update({n: (lambda rng, j, count, n=n: self.around(rng, (word, own[n])), 20) for n in (50, 51)})
        return self.search([screens], step=step)[1]

    def test_the_trigger_that_makes_a_screen_crowded_goes_not_the_best_one(self):
        """Three labels take 24% of the award between them. Without either of the small ones it is 19%, so the big one can stay."""
        for labels, share in ((((.6, .14), (.2, .05), (.2, .05)), .75), (((.6, .1), (.2, .04), (.2, .04)), .95)):
            found = self.crowded(labels)
            for tool in mapping.PACKS:
                self.assertGreater(sum(found["parts"][m, k][0] for m, k, *_ in found[tool][20]), share, tool)
                self.assertEqual(len(found[tool][20]), 2 + (share > .9), tool)

    def test_other_masks_for_a_look_that_is_left_out_are_not_tried_one_by_one(self):
        with mock.patch.object(F, "choose_bank", wraps=F.choose_bank) as chosen:
            found = self.crowded([(1 / 12.0, 1 / 12.0)] * 12)
        self.assertIn(len(found["serum"][20]), (1, 2))        # each takes 8% of the award
        self.assertLess(chosen.call_count, 60)

    def test_the_score_gets_codes_for_rare_lines_too(self):
        """Its line has a rare form for 0.9% of the time. A mask is there already, so a code for it costs no place."""
        usual, rare = toygame.patch(91, 4, 20, 60, 9), toygame.patch(92, 4, 20, 60, 9)
        moving = F.full(F.rect(0, 0, 128, 16))
        screens = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 15, 100, 14): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 0, 128, 14)), 10) for n in (50, 51)}
        screens[20] = lambda rng, j, count: (rare if j >= 991 else usual) | rng.getrandbits(2 * F.DOTS) & moving, 1000
        for weight, codes in ((1, 1), (3, 2)):
            with mock.patch.object(self, "CONF", dict(self.CONF, weights={20: weight})):
                _, found = self.search([screens])
            for tool in mapping.PACKS:
                self.assertEqual(len(found[tool][20]), codes, (tool, weight))
                self.assertEqual(len({m for m, *_ in found[tool][20]}), 1)

    def test_a_look_that_another_screen_has_at_times_is_not_its_own(self):
        """20 has a title all the time and a word for 90% of it. 21 shows the title for 44% of its time, too little to be a look of its own."""
        title, word, other = [(box, toygame.patch(92 + j, box[0], box[1], box[2] - box[0] - 4, box[3] - box[1])) for j, box in enumerate(((4, 18, 40, 28), (60, 2, 124, 14), (4, 2, 40, 12)))]
        screens = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 15, 100, 12): self.around(rng, ((10, 15, 110, 27), pic)), 10) for n in (50, 51)}
        screens[20] = lambda rng, j, count: self.around(rng, title, *([word] if j < 0.9 * count else [])), 60
        screens[21] = lambda rng, j, count: self.around(rng, other, *([title] if j >= 5 else [])), 9
        _, found = self.search([screens], 4)
        for tool in mapping.PACKS:
            self.assertTrue(0.85 < found["told"][tool][20][1] < 0.97, found["told"][tool][20])
            self.assertTrue(any(set(found["where"][tool][m, k]) == {20} for m, k, *_ in found[tool][20]), tool)

    def test_two_numbers_of_one_picture_can_share_a_mask(self):
        """20 and 21 always show the same picture. Its word differs from version to version, but one in the middle is the same."""
        box = ((2, 4, 42, 20), (86, 4, 126, 20))
        same, words = toygame.patch(91, 48, 18, 32, 12), [toygame.patch(92 + v, b[0], b[1], 40, 16) for v, b in enumerate(box)]

        def draw(v):
            return lambda rng, j, count: words[v] | (same if j >= 0.15 * count else 0)
        rest = [(n, (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 22, 100, 8): pic, 10)) for n in (50, 51)]
        _, found = self.search([dict(rest + [(20, (draw(v), 40)), (21, (draw(v), 40))]) for v in (0, 1)], 4)
        for n in (20, 21):
            self.assertTrue(any({n, n | 1 << 8} <= set(found["where"]["serum"][m, k]) for m, k, *_ in found["serum"][n]), n)
        self.assertFalse([key for key, by in found["alone"].items() if any(mapping._why([x])["why"] == "apart" for x in by.values())])

    @staticmethod
    def emblem(part, versions):
        """Screen 5 is a busy picture with a word at another place in each version, and with one small emblem in all of them for a ``part`` of the time."""
        at = [(4, 2, 44, 12), (80, 2, 120, 12), (4, 18, 44, 28), (80, 18, 120, 28)]
        sign, rest = ((56, 12, 72, 22), toygame.patch(77, 56, 12, 16, 10)), {}
        for n in (50, 51):
            rest[n] = (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 2, 100, 26): pic | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 29, 128, 32))), 10
        out = []
        for v in range(versions):
            word = at[v], toygame.patch(60 + v, at[v][0], at[v][1], 40, 10)
            out.append(dict(rest, **{}))
            out[-1][5] = (lambda rng, j, count, word=word: WholeSearches.around(rng, word, *([sign] if j % 20 < part * 20 else []))), 40
        return out

    def test_a_version_gets_back_what_no_shared_mask_catches(self):
        """The words cannot be shared, though on so busy a picture nothing proves it. The emblem can, but is not there for long, or only for
        the first half of each time, so that it is seen every time but not caught for as long."""
        for part, versions in ((0.15, 2), (0.55, 3)):
            _, found = self.search(self.emblem(part, versions), 3)
            for tool in mapping.PACKS:
                self.assertTrue(all(self.caught(found, tool, 5, v) > 0.95 for v in range(versions)), (tool, part))

    def test_a_version_keeps_the_little_it_had(self):
        """Screen 5 has dots that both versions share, too scattered for a mask, a right half that is still in one version, and a left half that is
        in the other, but only for a moment. No mask can be shared, and the second version has nothing else."""
        spots = [2 * (y * F.WIDTH + x) for y in range(0, 20, 3) for x in list(range(0, 60, 3)) + list(range(64, 124, 3))]
        mesh, grid = sum(3 << s for s in spots), sum((1 + (s // 2) % 3) << s for s in spots)
        left, right = ((0, 0, 60, 20), toygame.patch(90, 0, 0, 60, 20)), ((64, 0, 124, 20), toygame.patch(154, 64, 0, 60, 20))
        rest = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 10, 22, 100, 9): self.around(rng, ((10, 22, 110, 31), pic)), 10) for n in (50, 51)}
        first = lambda rng, j, count: self.around(rng, *([left] if 10 <= j < 13 else [])) & ~mesh | grid
        second = lambda rng, j, count: self.around(rng, right) & ~mesh | grid
        _, found = self.search([dict(list(rest.items()) + [(5, (draw, 40))]) for draw in (first, second)], 4)
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 5, 0), 0.02, tool)

    def test_a_small_version_is_searched_even_if_the_large_ones_are_badly_covered(self):
        """In two versions screen 40 is mostly a moving picture. In the third it is up only briefly, but with a title all of the time."""
        big, small = ((8, 3, 68, 13), toygame.patch(801, 8, 3, 60, 10)), ((70, 18, 120, 28), toygame.patch(802, 70, 18, 50, 10))
        rest = {n: (lambda rng, j, count, pic=((8, 3, 68, 13), toygame.patch(810 + n, 8, 3, 60, 10)): self.around(rng, pic), 6) for n in (50, 51)}
        versions = [dict(rest), dict(rest), dict(rest)]
        for v in (0, 1):
            versions[v][40] = lambda rng, j, count: self.around(rng, *([big] if j < 0.3 * count else [])), 600
        versions[2][40] = lambda rng, j, count: self.around(rng, small), 3
        _, found = self.search(versions)
        self.assertGreater(self.caught(found, "serum", 40, 2), 0.95)

    def test_codes_that_are_not_listed_do_not_count_as_caught(self):
        """Screen 70 shows 30 stills that come back in every game, all with one box that another shows at times too. Only a few whole
        pictures are listed, so the box is still needed."""
        box = (6, 3, 40, 11)
        stills, order = [self.around(random.Random(5000 + j), (box, F.full(F.rect(*box)))) for j in range(30)], []

        def still(rng, j, count):
            if j % 30 == 0:
                order[:] = rng.sample(range(30), 30)
            return stills[order[j % 30]]
        screens = {70: (still, 80), 71: (lambda rng, j, count: self.around(rng, *([(box, F.full(F.rect(*box)))] if j < 6 else [])), 150)}
        _, found = self.search([screens], recordings=20)
        for tool in mapping.PACKS:
            self.assertGreater(self.caught(found, tool, 70), 0.6)

    def halves(self, word=None, steady=1.0):
        """A game whose screen 5 has single dots that both versions share, each up for ``steady`` of the time by itself, and one half that stays
        the same: the left in one version, the right in the other. With ``word``, a title for that share of its time too."""
        left, right, title = (0, 0, 60, 20), (64, 0, 124, 20), (20, 22, 100, 31)
        spots = [2 * (y * F.WIDTH + x) for y in range(0, 20, 3) for x in list(range(0, 60, 3)) + list(range(64, 124, 3))]
        mesh = sum(3 << s for s in spots)

        def draw(half):
            fixed = [(half, toygame.patch(90 + half[0], half[0], 0, 60, 20))] + ([] if word is None else [(title, toygame.patch(91, 20, 22, 80, 9))])

            def five(rng, j, count):
                pic = self.around(rng, *(fixed if word and j < word * count else fixed[:1]))
                return pic & ~mesh | sum((1 + (s // 2) % 3 if steady == 1 or rng.random() < steady else 0) << s for s in spots)
            return five, 40
        # the other screens have their mark in a corner of its own, so that no mask of theirs, which serves both versions, does for a half as well
        rest = {n: (lambda rng, j, count, pic=toygame.patch(920 + n, 104, 20, 24, 12): self.around(rng, ((104, 20, 128, 32), pic)), 10) for n in (50, 51)}
        return [dict(list(rest.items()) + [(5, draw(half))]) for half in (left, right)]

    def serving(self, found, tool):
        """The versions that each trigger of screen 5 serves."""
        return sorted(sorted(v for v, x in found["parts"][m, k].items() if x > 0.2) for m, k, *_ in found[tool][5])

    def test_a_mask_for_some_versions_needs_a_reason(self):
        """The dots that both versions share flicker one by one. Each is right for most of the time, so a shared mask is not ruled out, but
        there are never enough of them at once."""
        for word in (None, 0.8):
            _, found = self.search(self.halves(word, steady=0.85))
            for tool in mapping.PACKS:
                parts = self.serving(found, tool)
                if word is None:        # each version needs its own
                    self.assertEqual(parts, [[0], [1]])
                    self.assertTrue(found["some_only"][tool])
                else:                   # the title serves both
                    self.assertIn([0, 1], parts)
                    self.assertFalse(found["some_only"][tool])

    def test_single_dots_that_two_versions_share_make_a_mask(self):
        """Where the same dots stand still, a mask of many small pieces serves both versions, and neither gets one of its own."""
        _, found = self.search(self.halves())
        for tool in mapping.PACKS:
            self.assertEqual(self.serving(found, tool), [[0, 1]])
            self.assertFalse(found["some_only"][tool])

    def test_a_mask_that_holds_every_dot_is_the_whole_picture(self):
        """The whole picture needs no place in the list, so it is never listed as a mask."""
        core, word, art = (40, 0, 80, 18), toygame.patch(1, 40, 0, 40, 18, 1), toygame.patch(2, 0, 20, 128, 12)
        parts = [toygame.patch(20 + q, 32 * q, 4, 30, 20) for q in range(4)]
        p = F.Pictures(none=[255])
        for j in range(3):
            rows = [(0, word | art, 5, 0, 9999), (9000, word | toygame.patch(50 + j, 0, 20, 128, 12), 5, 0, 9999), (12000, word * 3 | toygame.patch(9, 0, 20, 128, 12), 7, 0, 9999),
                    (15000, sum(parts), 8, 0, 9999)] + [(18000 + 3000 * q, sum(parts) ^ parts[q], 9 + q, 0, 9999) for q in range(4)] + [(30000, 0, 255, 12, 0)]
            p.add("play-%d" % j, [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, x, n, b, a in rows])
        items = [dict(layout=Rules.layout(5, core, word | art, (0, 1, 2), F.ALL), screens={5}, shown={0: 27000})]
        for n, pic in [(5, word | art), (8, sum(parts))] + [(9 + q, sum(parts) ^ parts[q]) for q in range(4)]:
            items.append(dict(layout=F.whole_picture(n, pic, 1.0, {0, 1, 2}), screens={n}, shown={0: 9000}, whole=True))
        found = F.solve(items, p, random.Random(1))
        self.assertFalse(any(F.rects(found["shapes"][m]) == F.ALL for m in found["bank"]))
        self.assertTrue(all(found[tool][n] for tool in mapping.PACKS for n in (5, 8, 9, 10, 11, 12)))


class Rules(unittest.TestCase):
    CONF = dict(not_screens=[0, 255], nobody=[255], alike=[], weights={})

    def searches(self, p):
        """The plain search and, where there is a C compiler, the fast one."""
        if not hasattr(Rules, "folder"):
            Rules.folder = tempfile.mkdtemp()
            self.addClassCleanup(shutil.rmtree, Rules.folder)
        return [F.Search(p)] + ([F.FastSearch(p, Rules.folder)] if shutil.which("cc") else [])

    @staticmethod
    def layout(n, core, pic, runs=(0, 1), stable=None):
        lay = F.Layout(n, core, pic & F.full(F.rect(*core)), 1, set(runs))
        lay.ref, lay.stable = pic, F.rect(*core) if stable is None else stable
        lay.marks, lay.stable_dots = F.lit(pic) & lay.stable, F.full(lay.stable)
        lay.stable_value = pic & lay.stable_dots
        return lay

    def test_a_change_of_screen_excuses_a_moment_not_a_picture(self):
        """The same small word on 5 and, in quite another picture, on 6 right after it."""
        word, core = toygame.patch(1, 10, 5, 40, 9), (10, 5, 50, 14)
        one, two = word | toygame.patch(2, 0, 16, 128, 16), word | toygame.patch(3, 0, 16, 128, 16)
        p = self.pictures([(0, one, 5, 0, 9999), (3000, two, 6, 5, 0), (13000, 0, 255, 6, 0)])
        item = dict(layout=self.layout(5, core, one, stable=F.ALL), screens={5})
        for search in self.searches(p):
            # 1.5 s after the change the old screen can no longer be the reason
            self.assertEqual(search.clash((core,), [item])[0], (8500, 1, 3000, 8500))
            self.assertLess(search.margin((core,), item), F.DOTS + 1)
        # the last picture of 5 staying up under 6 is no clash for as long as it does, but after 1.5 s it is time elsewhere
        p = self.pictures([(0, one, 5, 0, 9999), (3000, one ^ toygame.patch(4, 60, 5, 9, 9), 6, 5, 0), (13000, 0, 255, 6, 0)])
        for search in self.searches(p):
            self.assertEqual(search.clash((core,), [item])[0], (0, 0, 3000, 8500))
            self.assertEqual(search.clash((core,), [dict(item, over={6})])[0], (0, 0, 3000, 8500))
            self.assertEqual(search.clash((core,), [dict(item, screens={5, 6})])[0], (0, 0, 12800, 0))

    def test_a_picture_that_stays_up_until_its_own_number_returns_is_no_old_one(self):
        """7's picture is still up under 5, and then the number goes back to 7."""
        pic, own = F.rect(10, 5, 40, 12) | F.rect(60, 20, 90, 30), F.rect(5, 15, 30, 25)
        rows = ((0, pic, 7, 255, 0), (5000, pic, 5, 7, 5000), (7000, own, 5, 7, 5000), (12000, 0, 255, 5, 12000), (13000, pic, 7, 255, 13000), (15000, pic, 5, 7, 15000),
                (16500, pic, 7, 5, 16500), (30000, 0, 255, 7, 30000))
        p = F.Pictures(none=(255,))
        p.add("play-0", [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, was, t - since) for t, x, n, was, since in rows])
        alone = sum(ms for (place, others), ms in p.under[p.index[pic]].items() if place == 7 and 5 not in others)
        self.assertGreaterEqual(alone, 4800 + 1800 + 13500 - 1500 - 2 * F.EARLY_MS)

    def test_what_recordings_share_from_the_start(self):
        """Every way to go on from a shared start belongs to one recording, whatever the size of the blocks they are read in."""
        rng, size = random.Random(3), F.RECORD.size
        for _ in range(60):
            texts = ["".join(rng.choice("ab" if rng.random() < .3 else "a") for _ in range(rng.randint(1, 12))) for _ in range(rng.randint(1, 7))]
            with tempfile.TemporaryDirectory() as tmp:
                paths = {}
                for j, text in enumerate(texts):
                    paths[os.path.join(tmp, "%d.bin" % j)] = text
                    with open(os.path.join(tmp, "%d.bin" % j), "wb") as f:
                        f.write(b"".join(c.encode() * size for c in text))
                for block in (1, 3, 256):
                    got = mapping.starts(list(paths), block)
                    self.assertEqual(set(got), set(paths))
                    ways = collections.Counter()
                    for path, text in paths.items():
                        others = [os.path.commonprefix([text, other]) for at, other in paths.items() if at != path]
                        self.assertLessEqual(got[path], max(map(len, others), default=0))
                        ways.update(text[:j + 1] for j in range(got[path], len(text)))
                    self.assertEqual(set(ways), {text[:j + 1] for text in texts for j in range(len(text))})        # nothing is left out
                    last = collections.Counter(os.path.commonprefix([a, b]) for i, a in enumerate(texts) for b in texts[:i])
                    self.assertFalse([way for way, times in ways.items() if times > 1 and way not in last], (texts, got))    # only the last one they share counts again

    def test_the_time_of_a_shared_start_counts_once(self):
        one, two, end = F.rect(10, 5, 40, 12), F.rect(60, 20, 90, 30), F.rect(5, 15, 30, 25)
        rows = [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, 255, 9999) for t, x, n in ((0, one, 5), (3000, two, 6), (5000, end, 6), (9000, 0, 255))]
        p = F.Pictures(none=(255,))
        for r, shared in enumerate((0, 2, 4)):
            p.add("play-%d" % r, rows, 0, shared)
        self.assertEqual([p.seen[p.index[x]][n][::2] for x, n in ((one, 5), (two, 6), (end, 6))], [[3000, {0, 1, 2}], [2000, {0, 1, 2}], [8000, {0, 1, 2}]])
        self.assertEqual([sum(p.under[p.index[x]].values()) for x in (one, two, end)], [3000, 2000, 8000])
        self.assertEqual([(place, run) for place, _, _, run in p.shows], [(5, 0), (6, 0)])

    def test_pictures_with_the_same_times_share_the_tables_of_them(self):
        """Until one of them is seen again."""
        one, two, three = [x.to_bytes(F.FRAME_BYTES, "little") for x in (F.rect(10, 5, 40, 12), F.rect(60, 20, 90, 30), F.rect(5, 15, 30, 25))]
        p = F.Pictures(none=(255,))
        p.add("play-0", [(0, one, 5, 0, 9999), (100, two, 5, 0, 9999), (200, three, 5, 0, 9999), (900, bytes(F.FRAME_BYTES), 255, 5, 0)])
        for tables in (p.seen, p.under):
            self.assertIs(tables[0], tables[1])
            self.assertNotEqual(tables[0], tables[2])
        p.add("play-1", [(0, two, 5, 0, 9999), (50, bytes(F.FRAME_BYTES), 255, 5, 0)])
        self.assertEqual([p.seen[i][5] for i in range(3)], [[100, 0, {0}], [150, 0, {0, 1}], [700, 0, {0}]])
        self.assertEqual([sum(p.under[i].values()) for i in range(3)], [100, 150, 700])

    def test_what_a_screen_shows_only_when_called_up_counts_less(self):
        """5 is reached by playing, 6 is not."""
        one, two = F.rect(10, 5, 40, 12), F.rect(60, 20, 90, 30)
        for n, weight in ((5, 1000), (6, 4000)):
            p = F.Pictures(none=(255,))
            p.add("play-0", [(0, one.to_bytes(F.FRAME_BYTES, "little"), 5, 255, 9999), (6000, bytes(F.FRAME_BYTES), 255, 5, 0)])
            p.add("sweep-0005", [(0, two.to_bytes(F.FRAME_BYTES, "little"), n, 255, 9999), (4000, bytes(F.FRAME_BYTES), 255, n, 0)], called=True)
            self.assertEqual(p.reached(), {5})
            self.assertEqual(p.weigh(p.index[two], n), weight)
        self.assertEqual(p.weigh(p.index[one], 5), 6000)

    def test_a_screen_that_only_keeps_the_old_picture_does_not_own_it(self):
        """After the score, 80 was called up but the game drew nothing. The score is up for longer under 80 than under its own number."""
        look, own = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 15, 60, 9)
        p = self.pictures([(0, look, 3, 0, 9999), (4000, look, 80, 3, 4000), (24000, own, 80, 3, 4000), (30000, 0, 255, 80, 0)])
        totals = collections.Counter({place: sum(s[place][0] for s in p.seen if place in s) for place in (3, 80)})
        conf = dict(self.CONF, sequences=[])
        for core, pic, screens in (((10, 5, 70, 14), look, [3]), ((10, 15, 70, 24), own, [80])):
            for n in (3, 80):
                of = mapping._belongs(dict(layout=self.layout(n, core, pic), screens={n}), F.Search(p), p, conf, {0: totals})
                self.assertEqual(sorted(of[0]["screens"]), screens)

    def test_a_look_that_others_have_in_play_and_this_screen_only_when_called_up(self):
        """1 is reached by playing and looks quite different then. Called up, it shows the score."""
        score, end = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 15, 60, 9)
        for up, screens in ((8000, [2]), (3000, [1, 2])):       # 3 s in play are too little to tell
            p = F.Pictures(none=(255,))
            p.add("play-0", [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, 0, 9999) for t, x, n in ((0, score, 2), (5000, end, 1), (5000 + up, 0, 255))])
            p.add("sweep-0001", [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, 0, 9999) for t, x, n in ((0, end, 1), (100, score, 1), (6000, 0, 255))], called=True)
            totals = collections.Counter({place: sum(s[place][0] for s in p.seen if place in s) for place in (1, 2)})
            of = mapping._belongs(dict(layout=self.layout(1, (10, 5, 70, 14), score), screens={1}), F.Search(p), p, dict(self.CONF, sequences=[]), {0: totals})
            self.assertEqual(sorted(of[0]["screens"]), screens)

    def test_a_trigger_that_only_flashes_by_catches_nothing(self):
        """A picture for 60 ms at the start of a screen, or in two that both match."""
        flash, more, rest = F.rect(10, 5, 40, 12), F.rect(10, 5, 40, 12) | F.rect(60, 20, 90, 30), F.rect(5, 15, 30, 25)
        for second, caught in ((rest, 0), (more, 60)):
            p = F.Pictures(none=(255,))
            for r in range(60):
                p.add("play-%d" % r, [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, 255, t - s) for t, x, n, s in
                                      ((0, 0, 5, 0), (300, flash, 5, 0), (360, second, 5, 0), (420, rest, 5, 0), (3000, 0, 255, 3000))])
            lay = F.Layout(5, (10, 5, 40, 12), flash, 1.0, {0, 1})
            lay.settle([flash, more], [1, 1])
            views = F.sample_views(p, {5}, random.Random(1))
            for planes in (None, [("plane0",)]):
                self.assertEqual(F.popcount(F.cover(((10, 5, 40, 12),), [dict(layout=lay, screens={5})], p, views, planes)[0][1]), caught)

    def test_a_trigger_never_takes_much_of_another_screen(self):
        """A bar is up on 5 for hours. The same bar, on quite another picture, is up for a third or a tenth of the 9 s that 6 is seen."""
        bar, own, other = F.rect(10, 5, 60, 12), F.rect(70, 5, 120, 30), F.rect(5, 15, 65, 30)
        for share, much in ((0.3, True), (0.1, False)):
            rows = [(0, bar | own, 5, 255, 0), (3600000, 0, 255, 5, 0), (3610000, bar | other, 6, 255, 0)]
            rows += [(3610200 + int(9000 * share), other, 6, 255, 5000), (3619200, 0, 255, 6, 0)]
            p = self.pictures(rows)
            look = F.Layout(5, (10, 5, 60, 12), bar, 1.0, {0, 1})
            look.settle([bar | own, bar | other], [3600000, 1])
            look.stable = F.rect(10, 5, 60, 12)         # nothing else of it stays the same, so the picture of 6 passes for it
            look.stable_dots, look.stable_value = F.full(look.stable), bar
            item = dict(layout=look, screens={5}, shown={0: 3600000})
            for search in self.searches(p):
                self.assertEqual([row[4] for row in search.clash_by(((8, 3, 62, 14),), [item])[0]], [much])
                self.assertEqual(search.barred(bar | own, [F.rect(8, 3, 62, 14)], [{5}], [10 ** 9]), [much])
                self.assertEqual([row[4] for row in search.clash_by(((8, 3, 62, 14),), [dict(item, screens={5, 6})])[0]], [False])

    @staticmethod
    def frames(script, seed=1, step=100):
        """Records of one recording from ``[(number, ms, function that draws)]``, a picture every ``step`` ms."""
        rng, rows, t, was = random.Random(seed), [], 0, 255
        for n, ms, draw in script:
            rows += [(t + at, draw(rng).to_bytes(F.FRAME_BYTES, "little"), n, was, at) for at in range(0, ms, step)]
            t, was = t + ms, n
        return rows

    @staticmethod
    def drawn(*parts):
        """A function that draws these pieces, ``(box, dots)``, on a picture that is never the same."""
        def draw(rng):
            pic = rng.getrandbits(2 * F.DOTS)
            for box, dots in parts:
                pic = pic & ~F.full(F.rect(*box)) | dots
            return pic
        return draw

    def test_a_screen_that_always_follows_another_is_not_taken_over(self):
        """21 comes after 20 every time, for 1.2 s, so that 20's picture might still be up all that time. It repeats the title, but has a word of its own."""
        words = [((x, y, x + 40, y + 10), toygame.patch(900 + j, x, y, 40, 10)) for j, (x, y) in enumerate(((2, 1), (4, 19), (80, 19), (2, 1), (2, 1)))]
        one, two = self.drawn(words[0], words[1]), self.drawn(words[0], words[2])
        script = [x for _ in range(6) for x in ((20, 4000, one), (21, 1200, two), (30, 4000, self.drawn(words[3])), (31, 4000, self.drawn(words[4])))]
        p = F.Pictures(none=self.CONF["nobody"])
        for r in range(3):
            p.add("play-%d" % r, self.frames(script, r))
        for search in self.searches(p):
            self.assertEqual(search.caps([{20}])[21], (int(F.TAKES * 3 * 6 * 1000), True))
            lay = self.layout(20, words[0][0], words[0][1])
            self.assertEqual([row[4] for row in search.clash_by((words[0][0],), [dict(layout=lay, screens={20}, shown={0: 72000})])[0]], [True])
        found = mapping.find_masks(p, self.CONF, 1)
        for tool in mapping.PACKS:
            self.assertTrue(found[tool][20] and found[tool][21], tool)
            for m, k, *_ in found[tool][20]:
                dots, look = F.full(F.rects(found["shapes"][m])), found["items"][k]["layout"].ref
                self.assertFalse(any((pic ^ look) & dots == 0 for i, pic in enumerate(p.pics) if 21 in p.on(i)), tool)

    def taken_together(self, p, found, tool, n, other):
        """The share of ``other`` that all triggers of ``n`` match between them. A PIN2DMD code counts through every mask of the pack."""
        masks, some = [F.rects(found["shapes"][m]) for m in found["bank"][:found["hard"]]] + [F.ALL], set()
        for m, k, *_ in found[tool].get(n, ()):
            dots, ref = F.rects(found["shapes"][m]), found["items"][k]["layout"].ref
            if tool == "serum":
                some |= {i for i, pic in enumerate(p.pics) if (pic ^ ref) & F.full(dots) == 0}
            for form in found["forms"][m, k] if tool == "pin2dmd" else ():
                if form.startswith("plane"):
                    value = F.seen_as(ref, dots, form)
                    some |= {i for i, pic in enumerate(p.pics) for seen in [dots] + [x for x in masks if not value & ~x] for q in (0, 1) if pic >> q & seen == value}
        return sum(p.time(i, other) for i in some) / float(sum(p.time(i, other) for i in range(len(p.pics))))

    def test_all_triggers_of_a_screen_together_leave_the_others_alone(self):
        """The score shows one of five labels. An award with a word of its own shows each of them for 16% of its time, so one trigger for each
        would take 80% of it."""
        labels = [((2, 1, 46, 12), toygame.patch(930 + j, 2, 1, 44, 11)) for j in range(5)]
        words = {n: ((80, 19, 120, 29), toygame.patch(940 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        award = [(30, 1600, self.drawn(words[30], one)) for one in labels] + [(30, 2000, self.drawn(words[30]))]
        script = [(2, 20000, self.drawn(one)) for one in labels] + [(50, 3000, self.drawn(words[50]))] + award + [(51, 3000, self.drawn(words[51]))]
        p = F.Pictures(none=self.CONF["nobody"])
        for r in range(3):
            rows = self.frames(script * 3, r)
            for j in range(1, len(rows)):       # one appearance, although it is drawn in parts
                if rows[j][2] == rows[j - 1][2]:
                    rows[j] = rows[j][:3] + rows[j - 1][3:4] + (rows[j - 1][4] + 100,)
            p.add("play-%d" % r, rows)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertTrue(found[tool][2] and found[tool][30], tool)
            self.assertLessEqual(self.taken_together(p, found, tool, 2, 30), F.TAKES, tool)

    def recordings(self, script, *others, **how):
        """Four recordings of the same script, or of others after it, one appearance for each stretch."""
        p = F.Pictures(none=self.CONF["nobody"])
        for r, rows in enumerate((list(others) + [script] * 4)[:4]):
            rows = self.frames(rows, r, **how)
            for j in range(1, len(rows)):       # one appearance, although it is drawn in parts
                if rows[j][2] == rows[j - 1][2]:
                    rows[j] = rows[j][:3] + rows[j - 1][3:4] + (rows[j - 1][4] + rows[j][0] - rows[j - 1][0],)
            p.add("play-%d" % r, rows)
        return p

    def test_the_best_trigger_stays_where_all_together_take_too_much(self):
        """The score shows one label for 60% of its time and four for 10% each. An award shows the first for 12% of its own time and each other for
        5%, 32% in all. Without the first there would be room for the four, but they catch less."""
        labels = [((2, 1, 46, 12), toygame.patch(970 + j, 2, 1, 44, 11)) for j in range(5)]
        words = {n: ((80, 19, 120, 29), toygame.patch(980 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        score = [(2, ms, self.drawn(one)) for one, ms in zip(labels, (60000, 10000, 10000, 10000, 10000))]
        award = [(30, ms, self.drawn(words[30], one)) for one, ms in zip(labels, (1200, 500, 500, 500, 500))] + [(30, 6800, self.drawn(words[30]))]
        p = self.recordings((score + [(50, 3000, self.drawn(words[50]))] + award + [(51, 3000, self.drawn(words[51]))]) * 3)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertLessEqual(self.taken_together(p, found, tool, 2, 30), F.TAKES, tool)
            self.assertGreater(sum(found["parts"][m, k][0] for m, k, *_ in found[tool][2]), 0.65, tool)

    def test_one_greedy_trigger_does_not_push_out_many_good_ones(self):
        """The score shows eight labels, the first for twice as long as each other. An award shows the first for 17% of its time and each other for 2.5%."""
        labels = [((2, 1, 46, 12), toygame.patch(1000 + j, 2, 1, 44, 11)) for j in range(8)]
        words = {n: ((80, 19, 120, 29), toygame.patch(1010 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        score = [(2, 12000 if not j else 6000, self.drawn(one)) for j, one in enumerate(labels)]
        award = [(30, 1360 if not j else 200, self.drawn(words[30], one)) for j, one in enumerate(labels)] + [(30, 5240, self.drawn(words[30]))]
        p = self.recordings((score + [(50, 3000, self.drawn(words[50]))] + award + [(51, 3000, self.drawn(words[51]))]) * 3, step=50)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertLessEqual(self.taken_together(p, found, tool, 2, 30), F.TAKES, tool)
            self.assertGreater(sum(found["parts"][m, k][0] for m, k, *_ in found[tool][2]), 0.7, tool)

    def test_the_last_resort_takes_little_time_in_all(self):
        """10 has nothing but its label. A mask for it would match a long screen for 40% of its time, or a short one that always follows it."""
        label = (2, 1, 46, 12), toygame.patch(990, 2, 1, 44, 11)
        words = {n: ((80, 19, 120, 29), toygame.patch(1020 + n, 80, 19, 40, 10)) for n in (20, 30, 50, 51)}
        a, b = [(n, 4000, self.drawn(words[n])) for n in (50, 51)]
        long = [(10, 10000, self.drawn(label)), a, (20, 8000, self.drawn(words[20], label)), (20, 12000, self.drawn(words[20])), b] * 3
        after = [a, (10, 3000, self.drawn(label)), (30, 600, self.drawn(words[30], label)), (30, 800, self.drawn(words[30])), b] * 5
        for script, other in ((long, 20), (after, 30)):
            p = self.recordings(script, step=50)
            found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
            for tool in mapping.PACKS:
                self.assertFalse(found[tool].get(10), (tool, other))
                self.assertGreater(WholeSearches.caught(found, tool, other), 0.4, (tool, other))

    def test_a_code_that_was_let_in_stays_when_triggers_are_added(self):
        """The bit planes of 5's label are up on 30 as well for a moment. That is allowed where 5 has little else, and four still pictures seemed little
        while the masks were chosen. In The Getaway they were enough once smaller triggers counted, and the mask lost its codes."""
        box, sides = (2, 1, 46, 12), [toygame.patch(seed, 2, 1, 44, 11) & F.ALL for seed in (1000, 2000, 3000, 4000)]
        label, low, high = [(box, a | b << 1) for a, b in ((sides[0], sides[1]), (sides[0], sides[2]), (sides[3], sides[1]))]
        words = {n: ((80, 19, 120, 29), toygame.patch(1020 + n, 80, 19, 40, 10)) for n in (30, 50)}
        stills = [self.drawn(label)(random.Random(70 + j)) for j in range(4)]
        script = [(5, 4000, lambda rng, pic=pic: pic) for pic in stills] + [(5, 1000, self.drawn(label)), (30, 4000, self.drawn(words[30])),
                  (30, 400, self.drawn(words[30], low)), (30, 400, self.drawn(words[30], high)), (30, 4000, self.drawn(words[30])), (50, 2000, self.drawn(words[50]))]
        p = self.recordings(script * 2, step=50)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        k = next(j for j, it in enumerate(found["items"]) if it["layout"].screen == 5 and not it.get("whole"))
        for listed in ({}, {(0, k): ["plane0", "plane1"]}):
            got = F.solve(found["items"], p, random.Random(1), extra=F.FILL, screens=[5, 30, 50], bank=[(box,)], hard=1, listed=listed)
            self.assertEqual(bool(listed), any(m == 0 for m, *_ in got["pin2dmd"][5]), listed)
            self.assertTrue(any(m == 0 for m, *_ in got["serum"][5]))

    def test_the_last_resort_is_checked_for_every_kind_of_code(self):
        """10 has nothing but its label. 30, which always follows it, shows it too for a moment, and so do eight more, in other shades: in four
        levels that is little, but the low bit plane, or the dots that are lit, would take all nine."""
        box, area = (2, 1, 46, 12), F.rect(2, 1, 46, 12)
        for same in ("plane0", "shape"):
            low, high = [toygame.patch(seed, 2, 1, 44, 11) & F.ALL for seed in (1000, 2000)]
            shades = [(box, low | high << 1)]
            for j in range(8):
                other = toygame.patch(2001 + j, 2, 1, 44, 11) & F.ALL & area
                # the same low plane under another high one, or the same dots lit in other levels
                shades.append((box, low | other << 1 if same == "plane0" else (low | high) & ~other | ((low | high) & other) << 1))
            words = {n: ((80, 19, 120, 29), toygame.patch(1020 + n, 80, 19, 40, 10)) for n in list(range(30, 39)) + [50, 51]}
            script = []
            for n in range(30, 39):
                script += [(50, 2000, self.drawn(words[50])), (10, 3000, self.drawn(shades[0])), (n, 750, self.drawn(words[n], shades[n - 30])),
                           (n, 850, self.drawn(words[n])), (51, 2000, self.drawn(words[51]))]
            p = self.recordings(script, step=50)
            found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
            self.assertTrue(found["serum"].get(10), same)
            search = F.Search(p)
            for tool in mapping.PACKS:
                for m, k, *_ in found[tool].get(10, ()):
                    dots, it = F.rects(found["shapes"][m]), found["items"][k]
                    forms = [f for f in found["forms"][m, k] if f.startswith("plane") == (tool == "pin2dmd")]
                    self.assertTrue(forms, (same, tool))
                    for form in forms:
                        taken = search.taken(search.matching(it["layout"].ref, dots, form), F._own(it, dots, form))
                        self.assertLess(sum(taken.values()), 0.1 * 9 * 3000, (same, tool, form))

    def test_pin2dmd_triggers_are_weighed_by_what_they_catch_there(self):
        """One label blinks in fourteen shades with the same low bit plane, which is one PIN2DMD code. The award that shows two other labels, and
        this one, leaves room for only some of them: PIN2DMD keeps the one that catches the most."""
        box, area = (2, 1, 46, 12), F.rect(2, 1, 46, 12)
        low = toygame.patch(1000, 2, 1, 44, 11) & F.ALL
        shades = [(box, low | (toygame.patch(2000 + j, 2, 1, 44, 11) & F.ALL & area) << 1) for j in range(14)]
        a, b, c = [(box, toygame.patch(1001 + j, 2, 1, 44, 11)) for j in range(3)]
        words = {n: ((80, 19, 120, 29), toygame.patch(3000 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        script = [(2, 3000, self.drawn())] + [(2, 5800, self.drawn(one)) for one in shades] + [(2, 25000, self.drawn(a)), (2, 21000, self.drawn(b)), (2, 45000, self.drawn(c)), (2, 3000, self.drawn()),
                  (50, 3000, self.drawn(words[50])), (30, 1000, self.drawn(words[30])), (30, 300, self.drawn(words[30], shades[0])),
                  (30, 200, self.drawn(words[30], a)), (30, 200, self.drawn(words[30], b)), (30, 500, self.drawn(words[30])), (51, 3000, self.drawn(words[51]))]
        p = self.recordings(script, step=50)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        search, some = F.Search(p), set()
        for m, k, *_ in found["pin2dmd"][2]:
            for form in found["forms"][m, k]:
                if form.startswith("plane"):
                    some |= search.matching(found["items"][k]["layout"].ref, F.rects(found["shapes"][m]), form)
        time = [sum(p.seen[i].get(2, (0,))[0] for i in ids) for ids in (some, range(len(p.pics)))]
        self.assertGreater(time[0] / float(time[1]), 0.6)
        self.assertLessEqual(self.taken_together(p, found, "pin2dmd", 2, 30), F.TAKES)

    def test_a_short_flash_does_not_take_a_long_screen_its_only_mask(self):
        """20 has one label on a busy picture. 30 was up once, for 1.1 s right after it, and for the first 0.45 s 20 still ran under the
        new number. That is more than a fifth of all there is of 30, but 20 has nothing else to go by."""
        label = (2, 1, 46, 12), toygame.patch(990, 2, 1, 44, 11)
        words = {n: ((80, 19, 120, 29), toygame.patch(991 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        score, rest = self.drawn(label), [(n, 3000, self.drawn(words[n])) for n in (50, 51)]
        plain = [x for _ in range(3) for one in rest for x in ((20, 30000, score), one)]
        flash = [(20, 20000, score), (30, 450, score), (30, 650, self.drawn(words[30])), (20, 20000, score)]
        found = mapping.find_masks(self.recordings(plain, plain + flash, step=50), dict(self.CONF, sequences=[]), 1)
        self.assertEqual({n for some in found["fills"].values() for at in some.values() for n in at}, set())
        for tool in mapping.PACKS:
            self.assertGreater(WholeSearches.caught(found, tool, 20), 0.95, tool)

    def test_a_mask_that_fills_a_short_screen_says_so(self):
        """20 has nothing but its label, and 30 shows that too for the one second that it is up. 20 keeps its mask, and the map names 30."""
        label = (2, 1, 46, 12), toygame.patch(990, 2, 1, 44, 11)
        words = {n: ((80, 19, 120, 29), toygame.patch(991 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        score, rest = self.drawn(label), [(n, 3000, self.drawn(words[n])) for n in (50, 51)]
        plain = [x for _ in range(3) for one in rest for x in ((20, 30000, score), one)]
        flash = [(20, 20000, score), (30, 1100, self.drawn(label, words[30])), (20, 20000, score)]
        found = mapping.find_masks(self.recordings(plain, plain + flash, step=50), dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertGreater(WholeSearches.caught(found, tool, 20), 0.95, tool)
            self.assertIn({30}, [found["fills"][tool][m, k] for m, k, *_ in found[tool][20]], tool)

    def test_a_flash_does_not_cost_a_mask_that_can_avoid_it(self):
        """The same, but 20 has a small sign too, which the flash never shows: too small for a mask by itself, but beside the label it makes a clean one."""
        label, sign = ((2, 1, 46, 12), toygame.patch(990, 2, 1, 44, 11)), ((99, 2, 109, 8), toygame.patch(995, 100, 3, 8, 4))
        words = {n: ((80, 19, 120, 29), toygame.patch(991 + n, 80, 19, 40, 10)) for n in (30, 50, 51)}
        score, rest = self.drawn(label, sign), [(n, 3000, self.drawn(words[n])) for n in (50, 51)]
        plain = [x for _ in range(3) for one in rest for x in ((20, 30000, score), one)]
        flash = [(20, 20000, score), (30, 1100, self.drawn(label, words[30])), (20, 20000, score)]
        p = self.recordings(plain, plain + flash, step=50)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertGreater(WholeSearches.caught(found, tool, 20), 0.95, tool)
            self.assertEqual(self.taken_together(p, found, tool, 20, 30), 0, tool)

    def test_a_picture_that_stays_after_its_screen_is_still_its_own(self):
        """30 shows 20's label beside a word of its own, always in the middle of 20, and its picture stays up for a moment once the number is 20
        again. 40 shows the same, and there too it stays. That does not make it a picture of 20."""
        label, word = ((2, 1, 46, 12), toygame.patch(990, 2, 1, 44, 11)), ((60, 14, 120, 30), toygame.patch(996, 60, 14, 60, 16))
        still = label[1] | word[1]
        script = [(20, 5000, self.drawn(label)), (30, 1100, lambda rng: still), (20, 400, lambda rng: still), (20, 5000, self.drawn(label)),
                  (40, 3000, lambda rng: still), (20, 600, lambda rng: still)]
        p = self.recordings(script * 3, step=50)
        i, caps = p.index[still], F.Search(p).caps([frozenset([20])])
        for search in self.searches(p):
            self.assertEqual(search.taken([i], [frozenset([20])])[30], p.seen[i][30][0])
            lay = self.layout(20, label[0], label[1] | F.rect(100, 0, 101, 1))
            self.assertTrue(search.clash_by((label[0],), [dict(layout=lay, screens={20}, shown={0: 10000})])[0][0][4])
        self.assertTrue(caps[30][1])
        # but a picture that 20 drew itself, and that only stays up into 30, is 20's
        p = self.recordings([(20, 5000, self.drawn(label)), (20, 600, lambda rng: still), (30, 400, lambda rng: still), (30, 700, self.drawn(word))] * 3, step=50)
        for search in self.searches(p):
            self.assertEqual(search.taken([p.index[still]], [frozenset([20])]), {})

    def test_a_plane_code_takes_little_through_all_masks_together(self):
        """The score has a label with black below it and beside it. An award shows the label for 15% of its time with black below it only, and for
        15% with black beside it only: the one code of the score would fire there through a tall mask and through a wide one."""
        tall, wide, word = (1, 1, 47, 31), (1, 1, 93, 13), ((84, 19, 124, 29), toygame.patch(950, 84, 19, 40, 10))
        label = toygame.patch(951, 2, 2, 44, 10)
        rest = {n: (tall, label | toygame.patch(960 + n, 2, 14, 44, 16)) for n in (40, 41, 44)}
        rest.update({n: (wide, label | toygame.patch(960 + n, 48, 2, 44, 10)) for n in (42, 43, 45)})
        award = [(30, 1600, self.drawn(word)), (30, 1200, self.drawn(word, (tall, label))), (30, 1200, self.drawn(word, (wide, label))), (30, 4000, self.drawn(word))]
        score = self.drawn((tall, label), (wide, label))
        script = [(2, 4000, score)] + award + [(n, 4000, self.drawn(some)) for n, some in rest.items()]
        p = F.Pictures(none=self.CONF["nobody"])
        for r in range(3):
            p.add("play-1%d" % r, [(t, raw, n, was, 5000 + age) for t, raw, n, was, age in self.frames([(2, 900000, score)], 50 + r, 900)])     # up for hours
        for r in range(3):
            rows = self.frames(script, r)
            for j in range(1, len(rows)):
                if rows[j][2] == rows[j - 1][2]:
                    rows[j] = rows[j][:3] + rows[j - 1][3:4] + (rows[j - 1][4] + 100,)
            p.add("play-%d" % r, rows)
        found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertTrue(found[tool][2] and found[tool][30], tool)
            self.assertLessEqual(self.taken_together(p, found, tool, 2, 30), F.TAKES, tool)

    def test_a_moment_at_the_end_does_not_make_a_mask_unsafe(self):
        """30 follows the score for 1.6 s, and the score is drawn again for the last 0.1 s. That is most of what lies beyond the change-over, but
        next to nothing of the screen."""
        label, word = ((2, 1, 46, 12), toygame.patch(910, 2, 1, 44, 11)), ((62, 1, 106, 12), toygame.patch(911, 62, 1, 44, 11))
        script = [x for _ in range(5) for x in ((2, 30000, self.drawn(label)), (30, 1500, self.drawn(word)), (30, 100, self.drawn(label)), (255, 100, lambda rng: 0))]
        p = F.Pictures(none=self.CONF["nobody"])
        rows = self.frames(script)
        for j, row in enumerate(rows):          # the last part goes on under the same number
            if j and row[2] == 30 and rows[j - 1][2] == 30 and row[4] == 0:
                rows[j] = row[:3] + (2, 1500)
        p.add("play-0", rows)
        for search in self.searches(p):
            row = search.clash_by((label[0],), [dict(layout=self.layout(2, *label), screens={2}, shown={0: 150000})])[0][0]
            self.assertEqual((row[3] > 0, row[4]), (True, False))

    def test_the_proof_holds_for_a_mask_of_fewer_screens(self):
        """7 may still show 6 for half of its time. A mask that is for 5 alone may match more of 7 than one for 5 and 6: the proof has to allow for that."""
        bar, own = F.rect(10, 5, 60, 12), F.rect(70, 5, 120, 30)
        rows = [(0, bar | own, 5, 255, 0), (900000, 0, 255, 5, 0), (901000, own, 6, 255, 0), (906000, own, 7, 6, 0), (911800, 0, 7, 6, 5800), (915500, bar, 7, 6, 9500),
                (916800, 0, 7, 6, 10800), (917000, 0, 255, 7, 0)]
        p = self.pictures(rows)
        for search in self.searches(p):
            free = sum(ms for was, ms in search.spans[7].items() if 6 not in was)
            self.assertLess(F.TAKES * free, 1300)
            self.assertLess(1300, search.caps([{5}])[7][0])
            self.assertEqual(search.barred(bar | own, [F.rect(8, 3, 62, 14)], [{5, 6}], [10 ** 6]), [False])

    def test_rectangles_are_added_until_no_other_screen_is_taken_over(self):
        """5 always has three boxes, 6 two of them at a time, each pair for a quarter of its time. Measured by 5's own time that is little, but a mask
        on two of them takes too much of 6."""
        boxes = [((x, y, x + 12, y + 8), toygame.patch(920 + j, x, y, 12, 8)) for j, (x, y) in enumerate(((4, 4), (50, 20), (100, 8)))]
        p = F.Pictures(none=self.CONF["nobody"])
        for r in range(4):
            p.add("play-%d" % r, [(t + 0, raw, n, was, 5000 + age) for t, raw, n, was, age in self.frames([(5, 250000, self.drawn(*boxes))], r)])
        pairs = [self.drawn(*[b for j, b in enumerate(boxes) if j != leave]) for leave in range(3)] + [self.drawn()]
        p.add("play-9", [(t, raw, 6, 255, 5000 + t) for t, raw, _, _, _ in self.frames([(6, 1600, draw) for draw in pairs], 9)])
        lay = F.Layout(5, boxes[0][0], boxes[0][1], 1.0, {0, 1, 2, 3})
        ids = [i for i in range(len(p.pics)) if 5 in p.on(i)]
        lay.settle([p.pics[i] for i in ids], [p.time(i, 5) for i in ids])
        for search in self.searches(p)[-1:]:
            found = F.solve([dict(layout=lay, screens={5}, screens_in={0: {5}}, shown={0: 1000000})], p, random.Random(1), search, screens=[5, 6])
            for tool in mapping.PACKS:
                self.assertEqual([len(found["shapes"][m]) for m, *_ in found[tool][5]], [3], tool)

    def test_a_flash_does_not_count_for_longer_on_a_busy_screen(self):
        """A picture for 34 ms among 48 others in the first moments."""
        word = F.rect(10, 5, 40, 12)
        for at in (3, 4, 5):
            p = F.Pictures(none=(255,))
            for r in range(5):
                p.add("play-%d" % r, [(34 * j, (word if j == at else F.rect(50 + j, 15, 60 + j, 25)).to_bytes(F.FRAME_BYTES, "little"), 5, 255, 34 * j) for j in range(48)])
            lay = self.layout(5, (10, 5, 40, 12), word)
            views = F.sample_views(p, {5}, random.Random(1))
            self.assertEqual(F.cover(((10, 5, 40, 12),), [dict(layout=lay, screens={5})], p, views)[0][1], 0, at)

    def test_a_picture_that_is_left_over_from_the_other_screen_is_no_excuse(self):
        """The award 6 is up for 1.1 s in the middle of 5, with the label of 5 on it. Its picture stays for a moment after the number has changed back."""
        label = toygame.patch(1, 10, 5, 60, 9)
        award = label | toygame.patch(2, 60, 18, 50, 12)
        for stays in (150, 400):
            rows = [(500 * j, label | F.rect(90, 1 + j % 28, 99, 3 + j % 28), 5, 0, 9999) for j in range(40)]
            rows += [(20000, award, 6, 5, 0), (21100, award, 5, 6, 0), (21100 + stays, label, 5, 6, stays), (30000, 0, 255, 5, 0)]
            p = self.pictures(rows)
            item = dict(layout=self.layout(5, (10, 5, 70, 14), label), screens={5})
            for search in self.searches(p):
                self.assertTrue(search.clash_by(((10, 5, 70, 14),), [item])[0][0][4], stays)
                self.assertEqual(search.taken([p.index[award]], [frozenset([5])]), {6: 900})       # without its last 0.2 s

    def test_a_mask_is_made_larger_where_only_the_moment_after_a_change_is_in_the_way(self):
        """6 follows 5 and is up for a second, the same but for a small sign. The four words around take the place of the sign if nothing says what matters."""
        title, sign, other = toygame.patch(1, 1, 1, 44, 11), F.rect(100, 3, 106, 5), F.rect(100, 7, 106, 9)
        words = [toygame.patch(10 + j, 4 + 30 * j, 18, 18, 10) for j in range(4)]
        still = title | sum(words)
        moving = [toygame.patch(50 + j, 60, 3, 30, 9) for j in range(40)]
        p = self.pictures([(500 * j, still | sign | pic, 5, 0, 9999) for j, pic in enumerate(moving)] + [(20000, still | other | moving[0], 6, 5, 0), (21100, 0, 255, 6, 0)])
        stable = F.rect(0, 0, 47, 13) | F.rect(98, 1, 110, 12) | F.rects([(3 + 30 * j, 17, 23 + 30 * j, 29) for j in range(4)])
        lay = self.layout(5, (0, 0, 47, 13), still | sign, stable=stable)
        own = [(0, 0, 47, 13)] + [F.bounds(F.lit(w)) for w in words]
        for search in self.searches(p):
            found = F.solve([dict(layout=lay, screens={5}, shown={0: 20000}, own=own)], p, random.Random(1), search)
            for tool in mapping.PACKS:
                self.assertEqual(len(found[tool][5]), 1, tool)

    def test_what_the_masks_of_the_list_show_elsewhere_is_offered(self):
        """Nothing was found for 6, but through the mask for 5 it has a line of its own a third of the time."""
        one, two = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 5, 60, 9)
        rng = random.Random(1)

        def busy(line):
            return line | rng.getrandbits(2 * F.DOTS) & F.full(F.ALL & ~F.rect(10, 5, 70, 14))
        p = self.pictures(*[[(500 * j, busy(one if j < 30 else two if j % 3 == 0 else toygame.patch(100 * r + j, 10, 5, 60, 9)), 5 if j < 30 else 6, 0, 9999) for j in range(60)]
                            + [(30000, 0, 255, 6, 0)] for r in range(3)])
        items = [dict(layout=self.layout(5, (10, 5, 70, 14), one), screens={5}, shown={0: 45000})]
        for search in self.searches(p):
            found = F.solve(list(items), p, random.Random(1), search, screens=[5, 6],
                            common=lambda lays: [dict(layout=lay, screens={lay.screen}, screens_in={0: {lay.screen}}, shown={0: 15000}) for lay in lays])
            for tool in mapping.PACKS:
                self.assertEqual([t[0] for t in found[tool][6]], [t[0] for t in found[tool][5]], tool)
                self.assertEqual(len(found[tool][6]), 1)
            self.assertEqual(len(found["bank"]), 1)

    def test_an_even_area_counts_only_with_the_rest_of_the_picture(self):
        """A door is up all the time, and the light that breaks up into another picture fills the same area for a moment."""
        area, door = F.rect(40, 10, 60, 18), F.rect(40, 10, 60, 18) | toygame.patch(1, 5, 3, 30, 20)
        burst = F.rect(30, 5, 80, 28)
        for shape, caught in (((40, 10, 60, 18), 1), ((5, 3, 60, 23), 1)):
            p = F.Pictures(none=(255,))
            for r in range(6):
                p.add("play-%d" % r, [(t, x.to_bytes(F.FRAME_BYTES, "little"), 5, 255, t) for t, x in ((0, burst if r % 2 else door), (300, door if r % 2 == 0 else 0), (5000, 0))])
            views = F.sample_views(p, {5}, random.Random(1))
            lay = self.layout(5, (5, 3, 60, 23), door)
            for planes in (None, [("plane0",)]):
                self.assertEqual(F.popcount(F.cover((shape,), [dict(layout=lay, screens={5})], p, views, planes)[0][1]), 3, (shape, planes))
        self.assertTrue(F.blank(area, door))
        self.assertFalse(F.blank(area, area * 3 & ~F.rect(40, 10, 43, 18)))
        self.assertFalse(F.blank(F.rect(0, 0, 60, 30), F.rect(40, 10, 60, 18)))      # a mask that is mostly dark tells more than that

    def test_a_busy_screen_has_first_moments_of_the_same_length(self):
        """A picture every 17 ms. The word comes up after 1.2 s and stays."""
        word, p = F.rect(10, 5, 40, 12), F.Pictures(none=(255,))
        for r in range(5):
            p.add("play-%d" % r, [(17 * j, (word if j >= 70 else F.rect(50 + j, 15, 53 + j, 25)).to_bytes(F.FRAME_BYTES, "little"), 5, 255, 17 * j) for j in range(100)])
        views = F.sample_views(p, {5}, random.Random(1))
        self.assertEqual(F.popcount(F.cover(((10, 5, 40, 12),), [dict(layout=self.layout(5, (10, 5, 40, 12), word), screens={5})], p, views)[0][1]), 5)

    def test_a_number_in_between_does_not_own_the_old_picture(self):
        """7's picture stays up while the number goes from 5 to none and back to 5."""
        pic, own = F.rect(10, 5, 40, 12) | F.rect(60, 20, 90, 30), F.rect(5, 15, 30, 25)
        for between in (255, 6):
            p = self.pictures([(0, pic, 7, 255, 0), (5000, pic, 5, 7, 0), (5300, pic, between, 5, 0), (5600, pic, 5, between, 0), (9000, own, 5, between, 3400), (12000, 0, 255, 5, 0)])
            self.assertFalse([was for (place, was), ms in p.under[p.index[pic]].items() if place == 5 and 7 not in was], between)

    def test_the_old_screen_is_gone_once_little_of_it_is_left(self):
        # each picture is much like the one before, but the last ones have nothing in common with the old screen
        full = toygame.patch(1, 0, 0, 128, 32)
        steps = [full & F.full(F.rect(16 * j, 0, 128, 32)) | toygame.patch(2, 0, 0, 128, 32) & F.full(F.rect(0, 0, 16 * j, 32) if j else 0) for j in range(9)]
        p = self.pictures([(0, steps[0], 5, 0, 9999)] + [(2000 + 2000 * j, v, 6, 5, 2000 * j) for j, v in enumerate(steps)] + [(20000, 0, 255, 6, 0)])
        late = [p.under[i].get((6, frozenset()), 0) for i in range(9)]
        self.assertEqual((late[1], late[6:]), (0, [2000] * 3))

    def test_the_stable_part_is_seen_in_more_than_one_recording(self):
        """The second recording shows the look for a moment only. What was up beside it in the first is still no part of it."""
        word, pics = toygame.patch(1, 10, 5, 40, 9), []
        for j in range(2):
            pics.append(word | toygame.patch(2 + j, 60, 5, 40, 9))
        for order in ((0, 1), (1, 0)):
            lay = F.Layout(5, (10, 5, 50, 14), word, 1, {0, 1})
            lay.settle([pics[j] for j in order], [(2000, 17)[j] for j in order], [{j} for j in order])
            self.assertEqual((lay.ref, F.popcount(lay.stable & F.differ(*pics))), (pics[0], 0))
            self.assertEqual(lay.marks & F.lit(word), F.lit(word))

    def test_a_line_that_unlike_screens_share_does_not_make_one_drawn_over_the_other(self):
        """5 and 6 have a line in common that is mostly on 6. Apart from it they are nothing alike."""
        line = toygame.patch(1, 0, 30, 128, 2)
        five, six = line | toygame.patch(2, 5, 3, 90, 20), line | toygame.patch(3, 5, 3, 90, 20)
        near = six ^ toygame.patch(4, 5, 3, 10, 5)
        for own, others in ((five, set()), (near, {6})):
            p = self.pictures([(0, six, 6, 0, 9999), (79000, toygame.patch(9, 0, 0, 128, 28), 7, 0, 9999), (80000, own, 5, 0, 9999), (82000, five, 5, 0, 9999),
                               (90000, 0, 255, 5, 0)])
            item = dict(layout=self.layout(5, (0, 30, 128, 32), line), screens={5})
            of = mapping._belongs(item, F.Search(p), p, dict(self.CONF, sequences=[]), {0: {5: 90000, 6: 80000}})
            self.assertEqual((list(of), of[0]["screens"]), ([0], others))

    def test_a_mask_of_three_rectangles_where_two_are_too_few(self):
        """Three words, and three other screens that show two of them each."""
        rects = [(4, 2, 44, 10), (60, 6, 100, 14), (20, 20, 60, 28)]
        words = [toygame.patch(j, x0, y0, x1 - x0, y1 - y0) for j, (x0, y0, x1, y1) in enumerate(rects)]
        other = [toygame.patch(10 + j, x0, y0, x1 - x0, y1 - y0) for j, (x0, y0, x1, y1) in enumerate(rects)]
        noise = [toygame.patch(20 + j, 104, 0, 20, 32) for j in range(8)]
        shown = {5: sum(words)}
        shown.update({6 + j: sum(words) - words[j] + other[j] for j in range(3)})
        runs = []
        for run in range(2):
            rows, before = [], 0
            for j, n in enumerate(sorted(shown)):
                rows.append((5000 * j, 0, 255, before, 0))
                rows.append((5000 * j + 1000, shown[n] | noise[2 * j + run], n, 255, 0))
                before = n
            runs.append(rows + [(20000, 0, 255, before, 0)])
        p = self.pictures(*runs)
        layout = self.layout(5, rects[0], shown[5], stable=F.rect(*rects[0]) | F.rect(*rects[1]) | F.rect(*rects[2]))
        for search in self.searches(p):
            found = F.solve([dict(layout=layout, screens={5}, shown={0: 7000})], p, random.Random(1), search)
            self.assertEqual([found["shapes"][m] for m, _, _, _, _ in found["serum"][5]], [tuple(sorted(rects))])
        # with the words of only one screen in the way, one more rectangle is enough
        p = self.pictures(*[[r for r in rows if r[2] not in (7, 8)] for rows in runs])
        found = F.solve([dict(layout=layout, screens={5}, shown={0: 7000})], p, random.Random(1))
        self.assertLess(len(found["shapes"][found["serum"][5][0][0]]), 3)

    def test_a_solid_block_speaks_for_its_own_screen_only(self):
        block, core = F.full(F.rect(10, 5, 20, 12)), (10, 5, 20, 12)
        one, two = block | toygame.patch(1, 30, 3, 60, 20), block | toygame.patch(2, 30, 3, 60, 20)
        p = self.pictures([(0, one, 5, 0, 9999), (3000, two, 6, 0, 9999), (5000, one, 6, 0, 9999), (9000, 0, 255, 6, 0)])
        item = dict(layout=self.layout(5, core, one, stable=F.ALL), screens={5, 6}, group=frozenset([5]))
        self.assertTrue(F.solid(F.rect(*core), item["layout"]))
        self.assertFalse(F.solid(F.rect(10, 5, 40, 12), item["layout"]))
        self.assertEqual(F.screens_of(item, F.rect(*core)), {5})
        self.assertEqual(F.screens_of(item, F.rect(10, 5, 40, 12)), {5, 6})
        for search in self.searches(p):
            self.assertEqual(search.clash((core,), [item])[0], (6000, 2, 3000, 6000))
            self.assertEqual(search.clash(((10, 5, 40, 12),), [item])[0], (0, 0, 7000, 0))
            # its variants are its own
            self.assertEqual(search.clash((core,), [dict(item, group=frozenset([5, 6]))])[0], (0, 0, 9000, 0))
        # seen as lit or not, a block of mixed brightness is solid too
        mixed = self.layout(5, core, F.rect(10, 5, 15, 12) | F.full(F.rect(15, 5, 20, 12)))
        self.assertEqual([F.solid(F.rect(*core), mixed, form) for form in ("levels", "shape", "plane0", "plane1")], [False, True, True, False])

    def test_few_candidates_are_solid_blocks(self):
        bars = sum(F.full(F.rect(4 + 20 * j, 2, 10 + 20 * j, 30)) for j in range(6))
        lay = self.layout(5, (4, 2, 110, 30), bars, stable=F.lit(bars))
        got = F.candidates(lay)
        self.assertEqual(sum(1 for r in got if F.solid(F.rect(*r), lay)), 3)
        self.assertGreater(len(got), 3)

    def test_a_weak_trigger_is_left_out_beside_a_clean_one(self):
        """5 always shows two words. The left one is also up on 6 for long, which the rules allow because 6 is drawn over 5."""
        left, right = toygame.patch(1, 4, 3, 30, 10), toygame.patch(2, 60, 3, 50, 14)
        p = self.pictures(*[[(0, left | right, 5, 0, 9999), (2000, left, 5, 0, 9999), (2600, left | toygame.patch(3, 60, 3, 50, 14), 6, 0, 9999), (9000, 0, 255, 6, 0)]] * 2)
        items = [dict(layout=self.layout(5, core, pic), screens={5}, over={6}, shown={0: 5000}) for core, pic in (((4, 3, 34, 13), left), ((60, 3, 110, 17), right))]
        self.assertEqual([k for _, k, _, _, _ in F.solve(items[:1], p, random.Random(1))["serum"][5]], [0])       # better than nothing
        found = F.solve(items, p, random.Random(1))
        self.assertEqual([k for _, k, _, _, _ in found["serum"][5]], [1])
        self.assertEqual(len(found["bank"]), 1)

    def test_the_search_is_asked_again_for_what_no_mask_catches(self):
        line, word = toygame.patch(1, 0, 28, 128, 3), toygame.patch(2, 10, 5, 60, 9)
        p = self.pictures(*[[(0, line | word, 5, 0, 9999), (2000, line, 5, 0, 9999), (4000, line, 6, 0, 9999), (9000, 0, 255, 6, 0)]] * 2)
        items, asked = [dict(layout=self.layout(5, (0, 28, 128, 31), line), screens={5}, shown={0: 8000})], []

        def again(left):
            asked.append(left)
            return [dict(layout=self.layout(5, (10, 5, 70, 14), word), screens={5}, shown={0: 4000})] if len(asked) == 1 else []
        found = F.solve(items, p, random.Random(1), again=again, screens=[5, 6])
        both, bare = p.index[line | word], p.index[line]
        self.assertEqual({n: (sorted(ids), lays) for n, (ids, lays) in asked[0].items()}, {5: (sorted([both, bare]), []), 6: ([bare], [])})
        self.assertEqual({n: ids for n, (ids, _) in asked[1].items()}, {5: [bare], 6: [bare]})
        self.assertIs(asked[1][5][1][0], items[1]["layout"])
        self.assertEqual([k for _, k, _, _, _ in found["serum"][5]], [1])
        self.assertEqual(found["serum"][6], [])

    def test_a_mask_that_better_ones_replace_is_left_out(self):
        """One mask catches 60% of both screens and so comes first. Then each gets a mask that always works: the first is not needed."""
        shared, own = (4, 3, 34, 13), {5: (60, 3, 90, 13), 6: (94, 3, 124, 13)}
        word = {n: toygame.patch(n, 4, 3, 30, 10) for n in own}
        title = {n: toygame.patch(n + 2, own[n][0], 3, 30, 10) for n in own}
        run = []
        for j in range(10):
            for n in own:
                run.append((2000 * len(run), title[n] | (word[n] if j < 6 else 0) | toygame.patch(100 + j, 0, 20, 128, 10), n, 0, 9999))
        p = self.pictures(*[run + [(2000 * len(run), 0, 255, 6, 0)]] * 2)
        items = [dict(layout=self.layout(n, core, pic), screens={n}, shown={0: 20000}) for n in own for core, pic in ((shared, word[n]), (own[n], title[n]))]
        views = F.sample_views(p, set(own), random.Random(1))
        found = F.solve(items, p, random.Random(1))
        first = found["shapes"].index((shared,))
        covers = {(m, k): F.cover(shape, [items[k]], p, views)[0] for m, shape in enumerate(found["shapes"]) for k in range(4) if F.fits(F.rects(shape), items[k]["layout"])}
        self.assertEqual(F.choose_bank(found["shapes"], items, covers, list(covers), views)[0][0], first)
        self.assertNotIn(first, found["bank"])
        self.assertEqual(len(found["bank"]), 2)
        self.assertEqual({n: [k for _, k, _, _, _ in found["serum"][n]] for n in own}, {5: [1], 6: [3]})
        # a number that stands for several scenes gets a larger sample
        self.assertEqual([F.solve(items, p, random.Random(1), weight={6: 2})["views"][n][0] for n in own], [300, 600])

    def test_a_caption_that_flashes_inside_a_border_is_found(self):
        rng, conf = random.Random(4), dict(self.CONF, weights={})
        border, word = toygame.patch(1, 0, 0, 128, 4) | toygame.patch(2, 0, 28, 128, 4), toygame.patch(3, 30, 10, 60, 10)
        pics = [border | (word if j % 2 else 0) | rng.getrandbits(40) << 2 * (128 * 24 + 5) for j in range(60)]
        p = self.pictures(*[[(500 * j, v, 5, 0, 9999) for j, v in enumerate(pics[k::3])] for k in range(3)])
        with mock.patch.dict(mapping._G, pics=p, by=mapping.by_screen(p, conf), conf=conf):
            first = mapping._mine(5)
            self.assertFalse([it for it in first if it["layout"].shows(border | word) and not it["layout"].shows(border)])
            blank = F.lit(border)
            again = mapping._mine_again((5, blank, set(range(len(p.pics))), 1.0, None))
        lay = again[0]["layout"]
        self.assertTrue(lay.shows(border | word) and not lay.shows(border))
        self.assertGreater(F.popcount(lay.marks & F.lit(word)), 100)

    def test_who_may_vouch_for_a_look(self):
        conf = dict(self.CONF, alike=[{5, 6}], split=dict(number=31, scenes={"1:2": 100}))
        self.assertTrue(mapping.supports("play-0007", 5, conf))
        self.assertEqual([n for n in (5, 6, 7, 31, 100) if mapping.supports("sweep-1005", n, conf)], [5, 6])
        self.assertEqual([n for n in (5, 31, 100) if mapping.supports("sweep-2031", n, conf)], [31, 100])
        # a look seen only while another screen was called up gives way to one with better support
        words = [toygame.patch(j, 10, 3, 60, 10) for j in (1, 2)]
        p = F.Pictures(none=[255])
        for name, w in (("play-1", 0), ("play-2", 0), ("sweep-0007", 1), ("sweep-1007", 1)):
            p.add(name, [(t, (words[w] | toygame.patch(t, 0, 20, 60, 8)).to_bytes(F.FRAME_BYTES, "little"), 5, 0, 9999) for t in range(0, 5000, 500)])
        with mock.patch.dict(mapping._G, pics=p, by=mapping.by_screen(p, conf), conf=conf):
            first = mapping._mine(5)
            self.assertEqual({w for w in words for it in first if it["layout"].shows(w)}, {words[0]})
            # searched by itself later, it is still known for what it is
            only = {i for i, pic in enumerate(p.pics) if pic & F.full(F.rect(10, 3, 70, 13)) == words[1]}
            again = mapping._mine_again((5, 0, only, 0.5, None))
            self.assertEqual(({it["vouched"] for it in first}, {it["vouched"] for it in again}), ({True}, {False}))

    def test_a_frame_mask_is_judged_by_its_time_on_the_wrong_screen(self):
        one, two = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 5, 60, 9)

        def check(*rows, **more):
            built = self.pictures([(0, one, 5, 0, 9999), (2000, 0, 255, 5, 0)])
            seen = self.pictures(list(rows) + [(90000, 0, 255, 9, 0)])
            new = [(i, s[5][0]) for i, s in enumerate(seen.seen) if 5 in s and s[5][0]]
            return F.frame_check(5, [], {0: 2000}, built, seen, new, **more)
        self.assertEqual(check((0, one, 5, 0, 9999), (10000, two, 5, 0, 9999), (15000, one, 6, 0, 9999), (17500, 0, 7, 6, 0))[:4], (0.8, {6: 0.2}, 2 / 3.0, 2 / 3.0))
        self.assertEqual(check((0, one, 5, 0, 9999), (10000, two, 6, 0, 9999), (12000, one, 6, 0, 9999), (14500, 0, 7, 6, 0), alike={6})[:4], (1.0, {}, 1.0, 1.0))
        # the old picture staying up into the next screen, or the next one being up just before the change, does not count
        self.assertEqual(check((0, one, 5, 0, 9999), (10000, one, 6, 5, 0), (11400, two, 6, 5, 1400), (20000, 0, 7, 6, 0))[:2], (1.0, {}))
        self.assertEqual(check((0, two, 6, 0, 9999), (10000, one, 6, 0, 9999), (10150, one, 5, 6, 0), (20000, 0, 7, 5, 0))[:2], (1.0, {}))
        # nor is the last picture of the screen before a frame of this one
        built = self.pictures([(0, two, 6, 0, 9999), (3000, two, 5, 6, 0), (4000, one, 5, 6, 1000), (6000, 0, 255, 5, 0)])
        seen = self.pictures([(0, two, 6, 0, 9999), (3000, one, 5, 0, 9999), (4000, 0, 255, 5, 0)])
        self.assertEqual(F.frame_check(5, [], {0: 1000, 1: 2000}, built, seen, [(1, 1000)])[:2], (1.0, {}))
        self.assertEqual(F.frame_check(5, [], {0: 2000}, built, self.pictures([(0, 0, 5, 0, 9999), (900, 0, 255, 5, 0)]), []), (None, {}, None, None, (None, {}, None, None)))

    def test_a_frame_mask_is_judged_by_its_bit_planes_for_pin2dmd(self):
        """5's frame and 6's have the same low plane, and 7's shows 5's high plane as its low one. Each frame has the plane that is seen less on others."""
        low, high, other = [F.lit(toygame.patch(j, 10, 5, 60, 9)) for j in (1, 2, 3)]
        five, six, seven = low | high << 1, low | other << 1, high | other << 1
        built = self.pictures([(0, five, 5, 0, 9999), (2000, 0, 255, 5, 0)])

        def check(*rows, **more):
            seen = self.pictures([(0, five, 5, 0, 9999), (6000, 0, 255, 5, 0)], list(rows) + [(90000, 0, 255, 9, 0)])
            got = F.frame_check(5, [], {0: 2000}, built, seen, [(0, 6000)], **more)
            self.assertEqual(got[:2], (1.0, {}))
            return got[4]
        # the low plane would be wrong for 4 s of 10, so the map has to name the high one
        self.assertEqual(check((0, six, 6, 0, 9999), (4000, 0, 255, 6, 0)), (1.0, {}, "high", 0.6))
        self.assertEqual(check((0, six, 6, 0, 9999), (4000, seven, 7, 6, 9999), (6000, 0, 255, 7, 0)), (0.75, {7: 0.25}, "high", 0.6))
        self.assertEqual(check((0, other | high << 1, 6, 0, 9999), (4000, 0, 255, 6, 0)), (1.0, {}, "low", 0.6))
        self.assertEqual(check((0, other | other << 1, 6, 0, 9999), (4000, 0, 255, 6, 0)), (1.0, {}, None, 1.0))

    def test_a_frame_code_can_fire_through_another_mask(self):
        """6 shows 5's picture with more below it. Compared whole they differ, but a trigger mask of the project that leaves out the rest lets 5's code
        fire there."""
        pic, more = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 20, 60, 9)
        built = self.pictures([(0, pic, 5, 0, 9999), (2000, 0, 255, 5, 0)])
        seen = self.pictures([(0, pic, 5, 0, 9999), (6000, pic | more, 6, 5, 9999), (8000, 0, 255, 6, 0)])
        got = [F.frame_check(5, [], {0: 2000}, built, seen, [(0, 6000)], masks=masks) for masks in ((), (F.rect(10, 5, 60, 14),), (F.rect(10, 5, 70, 14),))]
        self.assertEqual([g[:2] for g in got], [(1.0, {})] * 3)
        self.assertEqual([g[4][:2] for g in got], [(1.0, {}), (1.0, {}), (0.75, {6: 0.25})])

    def test_frames_that_need_different_bit_planes(self):
        low, high, a, b = [F.lit(toygame.patch(j, 10, 5, 60, 9)) for j in (1, 2, 3, 4)]
        one, two = low | high << 1, a | b << 1             # 6 has the low plane of the first frame, and the high one of the second
        built = self.pictures([(0, one, 5, 0, 9999), (2000, two, 5, 0, 9999), (4000, 0, 255, 5, 0)])
        c, d = [F.lit(toygame.patch(j, 10, 5, 60, 9)) for j in (5, 6)]
        seen = self.pictures([(0, one, 5, 0, 9999), (2000, two, 5, 0, 9999), (4000, low | c << 1, 6, 5, 9999), (6000, d | b << 1, 6, 5, 9999), (8000, 0, 255, 6, 0)])
        self.assertEqual(F.frame_check(5, [], {0: 2000, 1: 2000}, built, seen, [(0, 2000), (1, 2000)])[4], (1.0, {}, "each", 0.5))

    def test_a_busy_screen_gets_a_larger_sample(self):
        p = self.pictures(*[[(0, toygame.patch(j, 10, 5, 60, 9), 5, 0, 9999), (900, toygame.patch(j, 10, 5, 60, 9), 6, 0, 9999), (1800, 0, 255, 6, 0)] for j in range(200)])
        views = F.sample_views(p, {5, 6}, random.Random(1), weight={6: 3})
        self.assertEqual([(len(views[n][0]), len(views[n][1])) for n in (5, 6)], [(300, 60), (900, 180)])
        ids, shows, bits, _ = views[5]
        self.assertEqual(sum(t for t, *_ in bits.values()), 2 ** 300 - 1)
        self.assertTrue(all(bits[i][0] >> j & 1 for j, i in enumerate(ids)) and all(bits[i][2 if i in brief else 1] >> j & 1 for j, (show, brief) in enumerate(shows) for i in show))

    def pictures(self, *runs):
        p = F.Pictures(none=self.CONF["nobody"])
        for j, records in enumerate(runs):
            p.add("play-%d" % j, [(t, v.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, v, n, b, a in records])
        return p

    def test_a_mask_has_to_be_safe_in_every_version(self):
        """The same word on 5 and, in the second version only, on 6 now and then. Over both versions together it would be little enough."""
        word, core = toygame.patch(1, 10, 5, 40, 9), (10, 5, 50, 14)
        one, two = word | toygame.patch(2, 60, 5, 40, 9), word | toygame.patch(3, 60, 5, 40, 9)
        p = F.Pictures(none=self.CONF["nobody"])
        for v, (long, short) in enumerate(((400000, 0), (20000, 500))):
            for j in range(2):
                rows = [(0, one, 5, 0, 9999), (long, 0, 7, 5, 0), (long + 2000, two if short else 0, 6, 7, 9999), (long + 2000 + short, 0, 255, 6, 0)]
                p.add("play-%d-%d" % (v, j), [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, x, n, b, a in rows], v)
        item = dict(layout=self.layout(5, core, one, stable=F.rect(10, 5, 100, 14)), screens={5}, shown={0: 800000, 1: 40000})
        for search in self.searches(p):
            self.assertEqual(search.clash_by((core,), [item])[0], [(0, 0, 800000, 0, False), (1000, 1, 40000, 1000, True)])
            self.assertLess(search.clash((core,), [item])[0][0], F.allowed(item, 0))
            self.assertGreater(search.clash_by((core,), [item])[0][1][0], F.allowed(item, 1))
            found = F.solve([dict(item)], p, random.Random(1), search)
            self.assertNotIn((core,), [found["shapes"][m] for m, _, _, _, _ in found["serum"][5]])

    def test_the_next_screen_may_be_up_a_moment_before_its_number(self):
        one = toygame.patch(1, 10, 5, 40, 9)
        p = self.pictures([(0, 0, 6, 0, 9999), (1000, one, 6, 0, 9999), (1300, one, 5, 6, 0), (4000, 0, 255, 5, 0)])
        i = p.index[one]
        self.assertEqual({k: ms for k, ms in p.under[i].items() if k[0] == 6}, {(6, frozenset()): 100, (6, frozenset([5])): 200})
        item = dict(layout=self.layout(5, (10, 5, 50, 14), one), screens={5})
        for search in self.searches(p):
            self.assertEqual(search.clash_by(((10, 5, 50, 14),), [item])[0][0][3], 100)

    def test_every_moment_is_counted_once(self):
        rng, pics = random.Random(6), [toygame.patch(j, 10, 5, 60, 20) for j in range(5)]
        for _ in range(20):
            rows, tick, n, before, since = [], 0, 5, 0, 0
            for _ in range(60):
                if rng.random() < 0.3:
                    n, before, since = rng.choice([x for x in (5, 6, 7, 255) if x != n]), n, tick
                rows.append((tick, rng.choice(pics), n, before, tick - since))
                tick += rng.choice((17, 50, 150, 400, 1700))
            p = self.pictures(rows)
            for i, s in enumerate(p.seen):
                for place, v in s.items():
                    self.assertEqual(sum(ms for (at, _), ms in p.under[i].items() if at == place), v[0])
            self.assertEqual(sum(v[0] + v[1] for s in p.seen for v in s.values()), rows[-1][0] + 16)

    def test_versions_with_other_screen_numbers(self):
        def shared(numbers, table):
            rows, was = [], 0
            for j, n in enumerate(numbers):
                rows.append((100 * j, b"", n, was, 0))
                was = n
            return [(r[2], r[3]) for r in mapping.renumber(rows, dict(table=table))]
        table = mapping._table([[1, 39, 1], [40, 43, 41]])
        self.assertEqual((table[39], table[40], table[43], 44 in table), (39, 41, 44, False))
        self.assertEqual(shared([5, 40, 60, 170, 255], table), [(5, 0), (41, 5), (0, 41), (170, 0), (255, 170)])
        self.assertEqual(shared([5, 40], None), [(5, 0), (40, 5)])
        # 85 is a screen unless the memory test goes on to 170
        self.assertEqual(shared([5, 85, 7], None), [(5, 0), (85, 5), (7, 85)])
        self.assertEqual(shared([5, 85, 170, 7], None), [(5, 0), (0, 5), (170, 0), (7, 170)])
        # a menu's number is set long before the menu is drawn: until the picture changes nothing of it is up
        rows = [(0, b"a", 7, 0, 0), (900, b"a", 5, 7, 0), (4000, b"b", 5, 7, 3100), (5000, b"a", 5, 7, 4100), (6000, b"a", 8, 5, 0)]
        self.assertEqual([r[2:] for r in mapping.renumber(rows, dict(table=None, late=[5]))], [(7, 0, 0), (0, 7, 0), (5, 7, 3100), (5, 7, 4100), (8, 5, 0)])
        self.assertEqual([r[2] for r in mapping.renumber(rows, dict(table=None))], [7, 5, 5, 5, 8])
        # the old screen may draw one more frame just after the number is set, and that one stays up
        rows = [(0, b"a", 7, 0, 0), (900, b"a", 5, 7, 0), (916, b"c", 5, 7, 16), (4000, b"a", 5, 7, 3100), (4100, b"b", 5, 7, 3200), (4200, b"c", 5, 7, 3300)]
        self.assertEqual([r[2] for r in mapping.renumber(rows, dict(table=None, late=[5]))], [7, 0, 0, 0, 5, 5])
        rows[2] = (1100, b"c", 5, 7, 200)
        self.assertEqual([r[2] for r in mapping.renumber(rows, dict(table=None, late=[5]))], [7, 0, 5, 5, 5, 5])
        # a forced screen is known by its shared number
        self.assertEqual(mapping.run_name("x/sweep-3040.bin", dict(table=table)), "sweep-3041")
        self.assertEqual(mapping.run_name("x/play-3040.bin", dict(table=table)), "play-3040")

    def test_what_a_called_up_screen_left_standing_does_not_count_for_it(self):
        old, own = F.rect(10, 4, 30, 9), F.rect(60, 4, 80, 9)
        rows = [(0, old, 3, 0, 9000), (500, old, 7, 3, 0), (900, own, 7, 3, 400), (1500, old, 7, 3, 1000), (1750, old, 3, 7, 0), (2500, own, 7, 3, 0)]
        with tempfile.TemporaryDirectory() as folder:
            def numbers(name, **version):
                path = os.path.join(folder, name)
                with open(path, "wb") as f:
                    for tick, pic, n, was, age in rows:
                        f.write(F.RECORD.pack(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, was, age))
                return [r[2] for r in mapping.recording(path, dict(dict(table=None, leftovers=[7]), **version))]
            self.assertEqual(numbers("sweep-1007.bin"), [3, 0, 7, 0, 3, 7])
            self.assertEqual(numbers("sweep-1007.bin", leftovers=[8]), [3, 7, 7, 7, 3, 7])
            self.assertEqual(numbers("sweep-1003.bin"), [3, 7, 7, 7, 3, 7])      # another screen was called up
            self.assertEqual(numbers("play-1007.bin"), [3, 7, 7, 7, 3, 7])
            # one that is drawn over the old picture goes by play alone
            self.assertEqual(numbers("sweep-1007.bin", play_only=[7]), [3, 0, 0, 0, 3, 0])
            self.assertEqual(numbers("play-1007.bin", play_only=[7]), [3, 7, 7, 7, 3, 7])
            # the version calls it 5 and has the shared number 7
            rows = [(t, p, 5 if n == 7 else n, w, a) for t, p, n, w, a in rows]
            self.assertEqual(numbers("sweep-1005.bin", table={3: 3, 5: 7}), [3, 0, 7, 0, 3, 7])

    def test_a_called_up_screen_that_takes_turns_with_the_old_one_is_not_cut_up(self):
        """The screen, drawn while its number was still unknown, takes turns with one bit plane of the old picture and with both mixed. It also stays
        up for a moment after the number has moved on."""
        old, own = F.full(F.rect(10, 4, 30, 9)), F.rect(60, 4, 80, 9)
        plane = old & F.ALL
        rows = [(0, old, 3, 0, 9000), (400, own, 255, 3, 0), (500, own, 7, 3, 0), (600, own | plane << 1, 7, 3, 100), (617, plane, 7, 3, 117), (680, own | plane << 1, 7, 3, 180),
                (700, own, 7, 3, 200), (900, plane, 7, 3, 400), (1200, own, 7, 3, 700), (1300, own, 4, 7, 0), (1317, old, 4, 7, 17), (2000, own, 7, 4, 0), (2100, plane, 7, 4, 100)]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sweep-0007.bin")
            with open(path, "wb") as f:
                for tick, pic, n, was, age in rows:
                    f.write(F.RECORD.pack(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, was, age))
            seen = mapping.recording(path, dict(table=None, leftovers=[7]))
        self.assertEqual([r[2] for r in seen], [3, 255, 7, 7, 7, 7, 7, 0, 7, 4, 4, 7, 0])
        self.assertEqual({int.from_bytes(r[1], "little") for r in seen if r[2] == 7}, {own})
        self.assertEqual([(r[0], r[4]) for r in seen], [(t, a) for t, _, _, _, a in rows])
        # the old screen draws something new just after the number has changed, twice: it is gone when the screen comes up again, but the screen's own picture is not
        late = F.rect(20, 20, 60, 25)
        rows = rows[:3] + [(520, late, 7, 3, 20), (540, own, 7, 3, 40), (560, late, 7, 3, 60), (580, own, 7, 3, 80)] + rows[3:]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "sweep-0007.bin")
            with open(path, "wb") as f:
                for tick, pic, n, was, age in rows:
                    f.write(F.RECORD.pack(tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, was, age))
            seen = mapping.recording(path, dict(table=None, leftovers=[7]))
        self.assertEqual({int.from_bytes(r[1], "little") for r in seen if r[2] == 7}, {own})

    def test_a_page_that_several_screens_show_gets_its_own_number(self):
        def row(tick, pic, n, was, age):
            return (tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, was, age)
        page, other = F.rect(10, 4, 30, 9), F.rect(60, 4, 80, 9)
        low = page | F.rect(50, 20, 60, 25)         # the same text above another value
        bright = page | page << 1                   # and in another brightness
        keep = [8, 3, 40, 10]
        version = dict(table=None, pages=[(100, F.rects([keep]), mapping.page_code(page, F.rects([keep])))])
        rows = [row(0, other, 3, 0, 9000), row(500, other, 7, 3, 0), row(530, page, 7, 3, 30), row(700, low, 7, 3, 200), row(900, bright, 7, 3, 400),
                row(1600, other, 7, 3, 1100), row(3000, page, 8, 7, 0), row(3300, other, 8, 7, 300), row(4000, page, 0, 8, 0), row(4100, other, 0, 8, 100)]
        got = [(r[0],) + r[2:] for r in mapping.renumber(rows, version)]
        self.assertEqual(got, [(0, 3, 0, 9000), (500, 7, 3, 0), (530, 100, 7, 0), (700, 100, 7, 170), (900, 100, 7, 370), (1600, 7, 100, 0),
                               (3000, 100, 7, 0), (3300, 8, 100, 0), (4000, 0, 8, 0), (4100, 0, 8, 100)])
        self.assertEqual([r[1] for r in mapping.renumber(rows, version)], [r[1] for r in rows])
        self.assertEqual([r[2] for r in mapping.renumber(rows, dict(table=None, pages=[]))], [r[2] for r in rows])
        conf = mapping.settings(os.path.join(ROOT, "maps", "settings.json"), "hurricane")
        self.assertEqual([n for n, _, _ in conf["versions"][0]["pages"]], [100])

    def test_a_pair_that_no_mask_can_share_is_proved(self):
        """Both versions of a screen have a word in common, at the same place. Whether a mask on it is safe depends on the other screens."""
        word = toygame.patch(1, 10, 3, 40, 9)
        one, two = word | toygame.patch(2, 60, 3, 50, 20), word | toygame.patch(3, 60, 3, 50, 20)
        bare = 0
        apart = F.full(F.differ(one, two))
        rows = {0: [(0, one, 5, 0, 9999), (5000, 0, 255, 5, 0)], 1: [(0, two, 5, 0, 9999), (5000, 0, 6, 5, 9999)]}
        for last, free in ((toygame.patch(6, 0, 0, 128, 32), True), (one & ~apart | toygame.patch(7, 60, 3, 50, 20) & apart, False)):
            p = F.Pictures(none=self.CONF["nobody"])
            for v in (0, 1):
                run = rows[v] + [(9000, last, 6, 0, 9999), (12000, 0, 255, 6, 0)]
                p.add("play-%d" % v, [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, x, n, b, a in run], v)
            for search in self.searches(p):
                sets = [F.ALL & ~F.differ(one, x) for x in (two, bare)]
                self.assertEqual(search.barred(one, sets, [{5}, {5}], [100, 100]), [not free, True])      # too few lit dots in common with the last
                self.assertEqual(search.barred(one, sets[:1], [{5}, {5, 6}], [100, 100]), [not free])      # in the first version 6 is still another screen
                self.assertEqual(search.barred(one, sets[:1], [{5, 6}, {5, 6}], [100, 100]), [False])
                limit, best = F.unite({p.index[one]: 5000}, {p.index[two]: 5000}, p, search, [{5}, {5}], [100, 100])
                self.assertEqual((limit, [x[0] for x in best]), (1.0, [1.0]) if free else (0.0, []))

    def versions(self, *runs):
        """Pictures of one recording per version, from rows as in :meth:`pictures`."""
        p = F.Pictures(none=self.CONF["nobody"])
        for v, rows in enumerate(runs):
            for j in (0, 1):
                p.add("play-%d-%d" % (v, j), [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, x, n, b, a in rows], v)
        return p

    def test_a_look_belongs_to_its_screens_version_by_version(self):
        """One version shows the look mostly on 6 and now and then on 5, the other has it on 5 alone."""
        look, two = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 15, 60, 9)
        p = self.versions([(0, look, 6, 0, 9999), (60000, look, 5, 6, 9999), (63000, two, 5, 0, 9999), (160000, 0, 255, 5, 0)],
                          [(0, look, 5, 0, 9999), (4000, 0, 255, 5, 0)])
        item = dict(layout=self.layout(5, (10, 5, 70, 14), look), screens={5})
        totals = [collections.Counter(), collections.Counter()]
        for s in p.seen:
            for place, v in s.items():
                totals[place >> 8][place & 255] += v[0]
        of = mapping._belongs(item, F.Search(p), p, dict(self.CONF, sequences=[]), dict(enumerate(totals)))
        self.assertEqual({v: sorted(x["screens"]) for v, x in of.items()}, {0: [6], 1: [5]})

    def test_numbers_that_never_share_a_look(self):
        """6 briefly shows the picture of 5, for as much of its time as if it owned it. The settings say that it does not."""
        look, two = toygame.patch(1, 10, 5, 60, 9), toygame.patch(2, 10, 15, 60, 9)
        p = self.versions([(0, look, 5, 0, 9999), (10000, 0, 255, 5, 0), (12000, look, 6, 0, 9999), (14000, two, 6, 0, 9999), (15000, 0, 255, 6, 0)])
        totals = {0: collections.Counter({5: 10000, 6: 3000})}
        for apart, want in ((None, [5, 6]), ([({5}, {6})], [5]), ([({7}, {5})], [5, 6]), ([({6}, {4, 5})], [5])):
            conf = dict(self.CONF, sequences=[], **({"apart": apart} if apart else {}))
            item = dict(layout=self.layout(5, (10, 5, 70, 14), look), screens={5})
            got = mapping._belongs(item, F.Search(p), p, conf, totals)[0]
            self.assertEqual((sorted(got["screens"]), sorted(got["like"])), (want, want), apart)

    def test_a_screen_shown_under_another_number_is_told_for_every_version_with_that(self):
        """5 is up under 6 all the time in the second version, so there its look belongs to 6 as well and is not drawn ``over`` by it."""
        found = dict(over={(5, 0): {6}}, played={5: True, 6: True}, borrowed={6: {5: 0.4}}, items=[
            dict(layout=self.layout(5, (10, 5, 70, 14), 0), screens_in={0: {5}, 1: {5, 6}, 2: {5}}),
            dict(layout=self.layout(5, (10, 5, 70, 14), 0), screens_in={2: {5, 6}}, detail=True)])
        self.assertEqual(mapping.behind(found, 6), [(5, {0, 1})])
        self.assertEqual(mapping.behind(found, 5), [])

    def test_a_look_that_a_few_recordings_share_by_chance_is_no_trigger(self):
        """20 shows a value that is another one in every recording but the first three, and nothing else. 21 has the same value but for two dots."""
        box = 10, 5, 50, 14
        value = [toygame.patch(1000 + j, 10, 5, 40, 9) for j in range(9)]
        near = value[0] ^ F.full(F.rect(12, 6, 14, 7) & F.lit(value[0]) | F.rect(30, 9, 31, 10))
        self.assertLessEqual(F.popcount(F.differ(value[0], near)), 2)

        def busy(pic):
            return self.drawn((box, pic))
        found = {}
        for same in (3, 9):
            p = F.Pictures(none=self.CONF["nobody"])
            for r in range(9):
                p.add("play-%d" % r, self.frames([(20, 6000, busy(value[0 if r < same else r])), (21, 6000, busy(near)), (22, 6000, busy(toygame.patch(1020, 10, 5, 40, 9)))], r))
            found[same] = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
        for tool in mapping.PACKS:
            self.assertEqual((found[3][tool][20], bool(found[9][tool][20])), ([], True), tool)

    def test_an_unsure_trigger_that_adds_no_appearance_is_left_out(self):
        """20 has one label for most of the time and then another. The first catches every appearance. The second is only worth it if it is
        sure, or if it adds enough time."""
        one, two, rest = [((2, 1, 46, 12), toygame.patch(1030 + j, 2, 1, 44, 11)) for j in range(3)]
        for long, short, unsure in ((19300, 700, 1), (18400, 1600, 2), (6000, 4000, 2)):
            p = self.recordings([(20, long, self.drawn(one)), (20, short, self.drawn(two)), (30, 3000, self.drawn(rest))] * 3)
            for surely, count in ((F.SURELY, 2), (1.1, unsure)):         # no trigger is right for more than all of its time
                with mock.patch.object(F, "SURELY", surely):
                    found = mapping.find_masks(p, dict(self.CONF, sequences=[]), 1)
                self.assertEqual([len(found[tool][20]) for tool in mapping.PACKS], [count, count])

    def test_an_unsure_trigger_does_not_stay_for_one_rare_appearance(self):
        """20 ends with a second label each time it is up, and once in 120 times it shows nothing else."""
        one, two, rest = [((2, 1, 46, 12), toygame.patch(1040 + j, 2, 1, 44, 11)) for j in range(3)]
        script = [(20, 3400, self.drawn(one)), (20, 100, self.drawn(two)), (30, 1000, self.drawn(rest))] * 30
        p, conf = self.recordings(script, [(20, 600, self.drawn(two))] + script[2:], step=50), dict(self.CONF, sequences=[])
        found = mapping.find_masks(p, conf, 1)
        for surely, count in ((F.SURELY, 2), (1.1, 1)):
            with mock.patch.object(F, "SURELY", surely):
                more = mapping.fill(found, p, conf, 1)
            self.assertEqual([len(more[tool][20]) for tool in mapping.PACKS], [count, count])

    def test_unsure_triggers_are_not_left_out_one_by_one_until_much_is_lost(self):
        """20 goes through four more labels, each for 3% of its time. Two of them could go without losing 5%, but not all four."""
        main, *more = [((2, 1, 46, 12), toygame.patch(1050 + j, 2, 1, 44, 11)) for j in range(5)]
        script = ([(20, 8800, self.drawn(main))] + [(20, 300, self.drawn(one)) for one in more] + [(30, 2000, self.drawn(((2, 1, 46, 12), toygame.patch(1060, 2, 1, 44, 11))))]) * 6
        p, conf = self.recordings(script, step=50), dict(self.CONF, sequences=[])
        found = mapping.find_masks(p, conf, 1)
        with mock.patch.object(F, "SURELY", 1.1):
            some = mapping.fill(found, p, conf, 1)
        self.assertEqual([len(some[tool][20]) for tool in mapping.PACKS], [4, 4])

    def test_of_two_equal_masks_the_smaller_one_is_taken(self):
        """10 has six words, 11 and 12 have two of them each. 11 is mostly up without them, so there a mask may stray a little more. Two masks are
        worth the same, but only if what they catch on the three screens is added up in the same order: sums of fractions depend on it."""
        places = [(2, 2, 20, 8), (24, 2, 44, 9), (50, 2, 66, 8), (72, 2, 90, 8), (96, 2, 112, 8), (2, 20, 20, 27)]

        def word(n, j, at):
            r = random.Random("%d %d" % (n, j))
            return sum(r.randrange(1, 4) << 2 * (y * F.WIDTH + x) for y in range(at[1], at[3]) for x in range(at[0], at[2]) if r.random() < .6)
        words = {n: [word(n, j, at) for j, at in enumerate(places)] for n in (10, 11, 12)}
        for seed in (10, 20, 21):       # in these games the last digits decide
            r = random.Random(seed)
            share, p = {10: r.uniform(.5, 1), 11: r.uniform(.3, .45), 12: r.uniform(.5, 1)}, F.Pictures(none=(255,))

            def noise(at=(0, 0, 128, 32)):
                return r.getrandbits(2 * F.DOTS) & F.full(F.rect(*at))
            for j in range(4):
                script, rows, tick = [], [], 0
                for n, times in ((10, 100), (11, 50), (12, 50)):
                    script += [(n, 500, (sum(words[n] if n == 10 else words[n][:2]) | noise((30, 12, 128, 32))) if r.random() < share[n] else noise()) for _ in range(times)]
                script += [(20, 75, sum(words[10][:k] + words[10][k + 1:]) | noise((30, 12, 128, 32))) for k in range(6)] + [(20, 75, words[11][1] | noise((30, 12, 128, 32)))]
                script += [(20, 500, noise()) for _ in range(20)]
                for n, ms, pic in script:
                    rows.append((tick, pic.to_bytes(F.FRAME_BYTES, "little"), n, n, 60000))
                    tick += ms
                p.add("play-%d" % j, rows)
            items = []
            for n, some in ((10, places), (11, places[:2]), (12, places[:2])):
                around = F.full(F.rect(20, 0, 24, 32) | F.rect(0, 9, 24, 12))
                pic = next(x for x in p.pics if all(words[n][k] == x & F.full(F.rect(*at)) for k, at in enumerate(some)) and not x & around)
                lay = self.layout(n, some[0], pic, runs=range(4), stable=F.rects(some))
                lay.core_dots, lay.value = lay.stable_dots, lay.stable_value
                items.append(dict(layout=lay, screens={n}, group=frozenset([n]), shown={0: sum(ms[0] for i, x in enumerate(p.seen) for at, ms in x.items() if at == n and lay.same(p.pics[i]))}))
            for search in self.searches(p)[-1:]:        # the plain one takes long for so many pictures
                found = F.solve(items, p, random.Random(seed), search)
                self.assertEqual([found["shapes"][m] for m in found["bank"]], [(places[0],)], seed)

    def test_threads_may_ask_for_a_sample_at_the_same_time(self):
        """From Python 3.12 on, two threads can each make the dictionary for the samples, and the later one takes the place of the other."""
        times = F.Times({1: 5, 2: 7, 3: 9})

        class Replaced(dict):
            def __setitem__(self, key, value):
                super().__setitem__(key, value)
                vars(times)["_drawn"] = {}
        vars(times)["_drawn"] = Replaced()
        self.assertEqual(times.sample(10), {1: 5, 2: 7, 3: 9})

    def test_threads_share_one_list_of_the_pictures(self):
        """The plain search keeps the pictures as integers. Threads that ask for them at the same time must not each make a list."""
        made, together = [], threading.Barrier(6)

        class Slow(list):
            def __iter__(self):
                made.append(1)
                time.sleep(0.05)
                return super().__iter__()
        p = self.pictures([(0, 1, 5, 0, 9999), (3000, 0, 255, 5, 0)])
        search = F.Search(p)
        p.pics = Slow(p.pics)

        def ask(_):
            together.wait(5)
            return search.pics
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            got = list(pool.map(ask, range(6)))
        self.assertEqual(len(made), 1)
        self.assertTrue(all(x is got[0] for x in got))

    def test_a_solid_block_in_two_layouts_is_one_trigger(self):
        block, one, two = (2, 1, 30, 12), (40, 1, 60, 12), (40, 18, 60, 29)
        lit = F.full(F.rect(*block))
        parts = [[(block, lit), (at, toygame.patch(1080 + j, *(at[:2] + (20, 11))))] for j, at in enumerate((one, two))]
        draws = [self.drawn(*some) for some in parts]
        p = self.recordings([(5, 3000, draws[0]), (6, 3000, self.drawn()), (5, 2000, draws[1]), (6, 3000, self.drawn())] * 3, step=50)
        items = []
        for draw, at in zip(draws, (one, two)):
            items.append(dict(layout=self.layout(5, block, draw(random.Random(9)), runs=(0,), stable=F.rects((block, at))), screens={5}, shown={0: 24000}))
        for search in self.searches(p):
            found = F.solve(items, p, random.Random(1), search, bank=[(block,)], hard=1)
            rows = [t for t in found["serum"][5] if t[0] != found["free"]]
            self.assertEqual(len(rows), 1)
            self.assertGreater(rows[0][2], 0.9)

    def test_a_mask_given_is_tried_once(self):
        """One that the search does not come up with is among those tried, one that it has already is not there twice."""
        core, own = (2, 1, 46, 12), ((7, 2, 41, 9),)
        draw = self.drawn((core, toygame.patch(1070, 2, 1, 44, 11)))
        p = self.recordings([(5, 3000, draw), (6, 3000, self.drawn())] * 2, step=50)
        items = [dict(layout=self.layout(5, core, draw(random.Random(9)), runs=(0,)), screens={5}, shown={0: 24000})]
        plain = F.solve(items, p, random.Random(1))["shapes"]
        self.assertNotIn(own, plain)
        tried = F.solve(items, p, random.Random(1), also=[own, plain[0]])["shapes"]
        self.assertEqual((tried.count(own), tried.count(plain[0])), (1, 1))

    def test_a_trigger_that_counts_in_one_version_only_is_taken(self):
        """It adds 3 of 100 pictures, but those are 3 of the 10 that the second version has."""
        def some(first, count):
            return ((1 << count) - 1 << first, 0)
        view = list(range(100)), [], {}, {0: some(0, 90), 1: some(90, 10)}
        main, few = (some(0, 90), 1.0, 0.0, 0, "main"), (some(95, 3), 1.0, 0.0, 0, "few")
        self.assertEqual([c[4] for c in F.take([main, few], view, 0.04, 0.04)[0]], ["main", "few"])
        self.assertEqual([c[4] for c in F.take([main, few], plain_view(100), 0.04, 0.04)[0]], ["main"])
        # the same for masks, as long as the list has room
        shapes, items = [((0, 0, 9, 9 + j),) for j in range(3)], [dict(layout=F.Layout(n, (0, 0, 9, 9), 0, 1, {0})) for n in (5, 6)]
        covers = {(0, 0): some(0, 90), (1, 0): some(95, 3), (2, 1): some(0, 100)}
        views = {5: view, 6: plain_view(100)}
        self.assertEqual(sorted(F.choose_bank(shapes, items, covers, list(covers), views)[0]), [0, 1, 2])
        self.assertEqual(sorted(F.choose_bank(shapes, items, covers, list(covers), views, most=2)[0]), [0, 2])

    def test_a_picture_with_next_to_nothing_on_it_needs_no_sharing(self):
        """The second version shows a few dots for most of the time. No mask can have those, so they are not held against it."""
        word, dot = toygame.patch(1, 10, 3, 40, 9), F.rect(90, 20, 93, 22)
        p = self.versions([(0, word, 5, 0, 9999), (5000, 0, 6, 5, 9999), (6000, toygame.patch(2, 0, 0, 128, 32), 6, 0, 9999), (9000, 0, 255, 6, 0)],
                          [(0, dot, 5, 0, 9999), (90000, word, 5, 0, 9999), (95000, toygame.patch(2, 0, 0, 128, 32), 6, 5, 9999), (99000, 0, 255, 6, 0)])
        for search in self.searches(p):
            found = F.solve([dict(layout=self.layout(5, (10, 3, 50, 12), word), screens={5}, shown={0: 10000, 1: 10000})], p, random.Random(1), search, common=lambda lays: [])
            self.assertEqual((len(found["serum"][5]), found["alone"]), (1, {}))

    def test_sharing_is_judged_for_each_tool(self):
        """5 has one word in both versions, but the second draws it brighter: a shared code for the high plane, none for four levels."""
        word, back = toygame.patch(1, 10, 3, 40, 9, 1), toygame.patch(3, 0, 0, 128, 32)
        dim, bright = word * 2, word * 3
        p = self.versions(*[[(0, pic, 5, 0, 9999), (5000, back, 6, 5, 9999), (9000, 0, 255, 6, 0)] for pic in (dim, bright)])
        for search in self.searches(p):
            items = [dict(layout=self.layout(5, (10, 3, 50, 12), pic), screens={5}, shown={0: 10000, 1: 10000}) for pic in (dim, bright)]
            found = F.solve(items, p, random.Random(1), search, common=lambda lays: [])
            self.assertEqual(sorted(k for _, k, _, _, _ in found["serum"][5]), [0, 1])
            self.assertEqual(len(found["pin2dmd"][5]), 1)       # one code catches both
            self.assertEqual({(key[0], tuple(by)) for key, by in found["alone"].items()}, {("serum", (0,)), ("serum", (1,))})
            # the same mask serves both versions with a code for each
            self.assertEqual({x for by in found["alone"].values() for x in by.values()}, {(None, 1.0, True)})
            self.assertEqual(found["some_only"], {"serum": {}, "pin2dmd": {}})
            mine, others = [{p.index[pic]: 5000} for pic in (dim, bright)]
            self.assertEqual([F.unite(mine, others, p, search, [{5}, {5}], [100, 100], 0.05, planes)[0] for planes in (False, True)], [0.0, 1.0])
            (m, k), some = list(found["where"]["pin2dmd"].items())[0]
            self.assertEqual(some, {5: 10000, 261: 10000})

    def test_a_version_is_searched_by_itself(self):
        """A look that fills a third of one version's time on a screen is a hundredth of what all versions show there."""
        word, rng = toygame.patch(1, 10, 3, 40, 9), random.Random(3)
        busy = [(1000 * j, toygame.patch(100 + j, 0, 14, 128, 18), 5, 0, 9999) for j in range(300)] + [(300000, 0, 255, 5, 0)]
        few = [(1000 * j, (word if j % 3 == 0 else 0) | toygame.patch(900 + j, 0, 14, 128, 18), 5, 0, 9999) for j in range(6)] + [(6000, 0, 255, 5, 0)]
        p = self.versions(busy, few)
        by = mapping.by_screen(p, self.CONF)
        rows = mapping.in_version(5, 1, p, by)
        self.assertEqual((len(rows), sum(w for _, w, _ in rows)), (6, 12000))
        only = {i for i, _, _ in by[5]}
        with mock.patch.dict(mapping._G, pics=p, by=by, conf=self.CONF):
            got = mapping._mine_again((5, 0, only, 1.0, 1))
        self.assertTrue(any(it["layout"].shows(word) for it in got))

    def test_an_even_sample_of_the_time(self):
        self.assertEqual(F.sample({3: 500, 1: 20}, 2), {3: 500, 1: 20})
        some = {i: 10 for i in range(1000)}
        some[1000] = 10000
        got = F.sample(some, 200)
        self.assertEqual((sum(got.values()), got[1000]), (200, 100))
        self.assertEqual(sum(1 for i in got if i < 500), 50)
        # two looks that take turns: a sample taken at even steps would only see one of them
        got = F.sample({i: 10 for i in range(800)}, 400)
        self.assertTrue(150 < sum(ms for i, ms in got.items() if i % 2) < 250, got)

    def test_where_a_trigger_works(self):
        self.assertEqual(F.works({0: 5000, 1: 9000}, {0: 5000, 1: 90000}), {0, 1})
        self.assertEqual(F.works({0: 5000, 1: 8900}, {0: 5000, 1: 90000}), {0})
        # a short animation: a tenth of what it does in the best version is enough to say that it works
        self.assertEqual(F.works({0: 600, 1: 60, 2: 50}, {0: 6000, 1: 6000, 2: 6000}), {0, 1})
        self.assertEqual((F.works({}, {0: 600}), F.works({1: 9}, {0: 600})), (set(), set()))

    def test_adding_up_per_dot(self):
        rng = random.Random(8)
        rows = [(rng.choice((1, 5, 700, 60000)), rng.getrandbits(2 * F.DOTS) & F.ALL) for _ in range(40)]
        sums = [sum(number for number, dots in rows if dots >> 2 * d & 1) for d in range(F.DOTS)]
        tallied = F.tally(rows)
        for least in (1, 2, 700, 60001, 300000, 10 ** 7):
            self.assertEqual(F.reaching(tallied, least), sum(1 << 2 * d for d, n in enumerate(sums) if n >= least))
        self.assertEqual((F.tally([]), F.reaching([], 1)), ([], 0))

    def test_no_mask_catches_more_than_the_proven_limit(self):
        """Checked against every mask there is, for screens of 6 blocks that are each all in one of 3 levels: a mask is a set of blocks."""
        rng = random.Random(4)
        looks = [[F.rect(20 * j, 3, 20 * j + 18, 12) * (k + 1) for k in range(3)] for j in range(6)]
        blocks = [F.full(F.rect(20 * j, 3, 20 * j + 18, 12)) for j in range(6)]

        def some(count):
            return [sum(looks[j][rng.randrange(3)] for j in range(6)) for _ in range(count)]
        limits = []
        for turn in range(30):
            sides, others = [some(4), some(5)], some((2, 12, 60)[turn % 3])
            if turn % 2:       # the same block in both versions on most of their pictures
                sides = [[pic & ~blocks[turn % 6] | looks[turn % 6][0] for pic in side[1:]] + side[:1] for side in sides]
            rows = []
            for side in sides:      # some pictures stay up much longer than others
                at, run = 0, []
                for pic in side:
                    run.append((at, pic, 5, 0, 9999))
                    at += rng.choice((200, 1000, 3000)) if turn % 5 else 1000
                rows.append(run + [(at, 0, 255, 5, 0)])
            p = F.Pictures(none=self.CONF["nobody"])
            for v in (0, 1):
                run = rows[v] + [(22000 + 1000 * j, pic, 6, 0, 9999) for j, pic in enumerate(others)] + [(90000, 0, 255, 6, 0)]
                p.add("play-%d" % v, [(t, x.to_bytes(F.FRAME_BYTES, "little"), n, b, a) for t, x, n, b, a in run], v)
            times = [{i: s[place][0] for i, s in enumerate(p.seen) if place in s} for place in (5, 261)]
            for search in self.searches(p):
                own = [{5}, {5}]
                limit = F.unite(times[0], times[1], p, search, own, [100, 100])[0]
                most = F.unite(times[0], times[1], p, search, own, [100, 100], 0.05)[0]     # of the first, by a mask that catches a twentieth of the others
                code = F.unite(times[0], times[1], p, search, own, [100, 100], 0.05, True)[0]       # the same with one bit plane
            best = top = plane = 0
            for mask in range(1, 64):
                dots = sum(b for j, b in enumerate(blocks) if mask >> j & 1)
                shown = [collections.Counter() for _ in times]
                for side, count in zip(times, shown):
                    for i, ms in side.items():
                        count[p.pics[i] & dots] += ms / float(sum(side.values()))
                bad = {pic & dots for pic in others}
                best = max([best] + [min(x, shown[1][value]) for value, x in shown[0].items() if value not in bad])
                top = max([top] + [x for value, x in shown[0].items() if value not in bad and shown[1][value] >= 0.05])
                shown = [collections.Counter() for _ in times]
                for side, count in zip(times, shown):
                    for i, ms in side.items():
                        for value in {p.pics[i] >> q & F.ALL & dots for q in (0, 1)}:
                            count[value] += ms / float(sum(side.values()))
                bad = {pic >> q & F.ALL & dots for pic in others for q in (0, 1)} | {0}
                plane = max([plane] + [x for value, x in shown[0].items() if value not in bad and shown[1][value] >= 0.05])
            self.assertGreaterEqual(limit + 1e-9, best)
            self.assertGreaterEqual(most + 1e-9, top)
            self.assertGreaterEqual(code + 1e-9, plane)
            limits.append((limit, best))
        self.assertTrue(any(best == 0 for _, best in limits) and any(best > 0.5 for _, best in limits), limits)
        gaps = [limit - best for limit, best in limits]
        self.assertTrue(max(gaps) <= 0.3 and sum(gaps) / len(gaps) <= 0.1, gaps)       # and it says something

    def test_a_still_picture_needs_no_mask(self):
        """5 shows one still picture whose every part some other screen has; only the whole of it is its own."""
        parts = [toygame.patch(j, 32 * j, 4, 30, 20) for j in range(4)]
        whole = parts[0] | parts[1] | parts[2] | parts[3]
        runs = [[(0, whole, 5, 0, 9999)] + [(3000 * (j + 1), whole ^ parts[j], 6 + j, 0, 9999) for j in range(4)] + [(15000, 0, 255, 9, 0)] for _ in range(3)]
        p = self.pictures(*runs)
        items = [dict(layout=self.layout(5, F.WHOLE, whole), screens={5}, shown={0: 9000}),
                 dict(layout=F.whole_picture(5, whole, 1.0, {0, 1, 2}), screens={5}, shown={0: 9000}, whole=True)]
        self.assertEqual([it["layout"].stable == F.ALL for it in items], [True, True])
        found = F.solve(items[1:], p, random.Random(1))
        for name in ("serum", "pin2dmd"):
            self.assertEqual([(m, k) for m, k, _, _, _ in found[name][5]], [(found["free"], 0)])
        self.assertEqual((found["bank"], found["hard"]), ([], 0))

    def test_time_without_a_screen_is_nobodys(self):
        one, two = toygame.patch(1, 10, 5, 40, 9), toygame.patch(2, 10, 5, 40, 9)
        p = self.pictures([(0, one, 5, 0, 9999), (900, one, 255, 9, 9999), (5000, two, 6, 255, 9999)])
        lay = F.Layout(5, (10, 5, 50, 14), one, 1, {0})
        lay.settle([one], [900])
        self.assertEqual(F.Search(p).clash(((10, 5, 50, 14),), [dict(layout=lay, screens={5})]), [(0, 0, 900, 0)])
        self.assertNotIn(255, mapping.by_screen(p, self.CONF))

    def test_a_number_that_only_flashes_by_is_no_screen(self):
        pic = toygame.patch(1, 10, 5, 40, 9)
        p = self.pictures([(0, pic, 5, 0, 9999), (3000, pic, 6, 5, 9999), (3017, pic, 7, 6, 9999), (3300, pic ^ 1, 7, 6, 9999), (3417, 0, 255, 7, 0)])
        self.assertEqual(sorted(mapping.by_screen(p, self.CONF)), [5, 7])

    def test_a_look_belongs_to_the_screens_it_fills(self):
        conf = dict(self.CONF, alike=[{2, 3}], sequences=[4])
        total = {2: 50000, 3: 1000000, 4: 400000, 27: 3000, 73: 20000, 90: 9000}
        # the score line showing under an award drawn over it is the score's
        self.assertEqual(mapping.owners({3: 900000, 2: 40000, 73: 6000}, total, conf), ({2, 3}, False))
        # a page of the attract sequence and the screen it comes from share it
        self.assertEqual(mapping.owners({4: 90000, 27: 2900}, total, conf), ({4, 27}, False))
        # a border that half a dozen screens have is nobody's, or the last resort of a screen it fills
        self.assertEqual(mapping.owners({90: 4000, 73: 1900, 3: 6000, 27: 200}, total, conf), (set(), True))
        self.assertEqual(mapping.owners({90: 8000, 73: 6000, 3: 3000, 27: 200}, total, conf), ({90}, True))
        # the old picture staying up into many other screens does not make it theirs
        self.assertEqual(mapping.owners({90: 3000, 73: 300, 3: 3000, 27: 60}, total, conf), ({90}, False))

    def test_a_list_for_tools_that_compare_planes(self):
        """5 and 6 show one word at different brightness, which a single bit plane cannot tell apart. 5 has another word too."""
        left, right = (4, 3, 34, 13), (60, 3, 100, 13)
        word, one, two, other = toygame.patch(1, 4, 3, 30, 10, 1), *[toygame.patch(j, 60, 3, 40, 10) for j in (2, 3, 4)]
        p = self.pictures(*[[(0, word | one, 5, 0, 9999), (1000, word | two, 5, 0, 9999), (2000, word * 3, 6, 0, 9999), (3000, other, 7, 0, 9999), (4000, 0, 255, 7, 0)]] * 2)
        items = []
        for n, core, pic in ((5, left, word), (5, right, one), (5, right, two), (6, left, word * 3), (7, right, other)):
            lay = F.Layout(n, core, pic, 1, {0, 1})
            lay.ref, lay.stable = pic, F.rect(*core)
            lay.marks, lay.stable_dots = F.lit(pic) & lay.stable, F.full(lay.stable)
            lay.stable_value = pic & lay.stable_dots
            items.append(dict(layout=lay, screens={n}, shown={0: 2000}))
        found = F.solve(items, p, random.Random(1))

        def words(ts):
            return sorted(k for _, k, _, _, _ in ts)
        self.assertEqual(len(found["bank"]), 2)
        self.assertEqual({n: words(ts) for n, ts in found["serum"].items()}, {5: [0], 6: [3], 7: [4]})
        self.assertEqual({n: words(ts) for n, ts in found["pin2dmd"].items()}, {5: [1, 2], 6: [], 7: [4]})
        self.assertEqual(found["hard"], 1)
        self.assertEqual({k: forms for (_, k), forms in found["forms"].items()},
                         {0: ["levels"], 1: ["levels", "shape", "plane0", "plane1"], 2: ["levels", "shape", "plane0", "plane1"], 3: ["levels"], 4: ["levels", "shape", "plane0", "plane1"]})

    def test_masks_are_chosen_with_bit_planes_in_mind(self):
        # two masks do equally well with four levels; the one that also has a code for a plane wins
        lay = F.Layout(5, (0, 0, 9, 9), 0, 1, {0})
        views, covers = {5: plain_view(4)}, {(0, 0): (15, 0), (1, 0): (15, 0)}
        shapes, items = [((0, 0, 9, 9),), ((0, 0, 9, 10),)], [dict(layout=lay)]
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views)[0], [0])
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views, planes={(1, 0): (15, 0)}), ([1], {1: 1.0}, 1))
        # what may be used with four levels and with a plane is told apart
        self.assertEqual(F.choose_bank(shapes, items, covers, [(0, 0)], views, planes={(1, 0): (15, 0)})[0], [1, 0])

    def test_a_mask_left_out_for_serum_alone_does_not_change_the_choice_for_pin2dmd(self):
        lay, views, shapes = F.Layout(5, (0, 0, 9, 9), 0, 1, {0}), {5: plain_view(8)}, [((0, 0, 9, 9),), ((0, 0, 9, 10),)]
        covers, planes = {(0, 0): (255, 0), (1, 0): (15, 0)}, {(0, 0): (15, 0), (1, 0): (15, 0)}

        def first(pairs, **more):
            bank, _, hard = F.choose_bank(shapes, [dict(layout=lay)], covers, pairs, views, planes=planes, **more)
            return bank[:hard]
        self.assertEqual((first(list(covers)), first([(1, 0)]), first([(1, 0)], side=list(covers))), ([0], [1], [0]))

    def test_no_screen_goes_without_for_a_small_gain(self):
        """A mask that catches 3 of 100 pictures is not worth a place in the list, unless its screen has nothing else."""
        lay, other = F.Layout(5, (0, 0, 9, 9), 0, 1, {0}), F.Layout(6, (0, 0, 9, 9), 0, 1, {0})
        views, few = {n: plain_view(100) for n in (5, 6)}, (1 << 3) - 1
        shapes, items = [((0, 0, 9, 9),), ((0, 0, 9, 10),), ((0, 0, 9, 11),)], [dict(layout=lay), dict(layout=other)]
        covers = {(0, 0): (few << 50, 0), (1, 1): (few, 0), (2, 0): (few >> 2, 0)}
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views)[0], [0, 1])
        covers[0, 1] = ((1 << 50) - 1, 0)
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views)[0], [0])
        # two masks taken for another screen catch 2 pictures of this one together, but neither enough for a trigger
        covers = {(0, 1): ((1 << 50) - 1, 0), (0, 0): (1 << 90, 0), (1, 1): ((1 << 50) - 1 << 50, 0), (1, 0): (1 << 91, 0), (2, 0): (few, 0)}
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views)[0], [0, 1, 2])
        covers = {(2, 0): (few >> 2, 0)}
        self.assertEqual(F.choose_bank(shapes, items, covers, list(covers), views)[0], [])

    def test_no_screen_goes_without_so_that_others_are_told_apart(self):
        """Twelve titles, each on two screens, 24 words, each on one of those only, one of 81's own, and a look that 80 and 81 share for 40% of the
        time. For 80 there is nothing else."""
        times, shows, item = 300, 60, collections.namedtuple("Lay", "screen")

        def some(part, alone):
            bits = (1 << int(times * part)) - 1, (1 << int(shows * part)) - 1
            return bits + (bits if alone else (0, 0))
        numbers = list(range(24)) + [80, 81]
        views = {n: ([0] * times, [0] * shows, {}, {0: some(1, False)[:2]}) for n in numbers}
        rows = [[(2 * q, 1, False), (2 * q + 1, 1, False)] for q in range(12)] + [[(n, 1, True)] for n in range(24)] + [[(80, 0.4, False), (81, 0.4, False)], [(81, 1, True)]]
        shapes = [((m, 0, m + 10, 5),) for m in range(len(rows))]
        covers = {(m, numbers.index(n)): some(part, alone) for m, row in enumerate(rows) for n, part, alone in row}
        bank, _, hard = F.choose_bank(shapes, [{"layout": item(n)} for n in numbers], covers, sorted(covers), views, planes=dict(covers))
        self.assertEqual(hard, 25)
        self.assertIn(36, bank[:hard])
        self.assertEqual({n for m in bank[:hard] for n, _, _ in rows[m]}, set(numbers))

    def test_a_better_kind_of_trigger_does_not_hide_one_that_catches_more(self):
        def some(first, count):
            return ((1 << count) - 1 << first, 0)
        view = plain_view(100)
        main, fine, plain = (some(0, 80), 1.0, 0.0, 0, "main"), (some(80, 3), 1.0, 0.06, 0, "fine"), (some(85, 5), 1.0, 0.0, 0, "plain")

        def names(*args):
            return [c[4] for c in F.take(*args)[0]]
        self.assertEqual(names([main, fine, plain], view, 0.02, 0.04), ["main", "plain"])
        self.assertEqual(names([fine, plain], view, 0.02, 0.04), ["fine", "plain"])      # the first may add less
        self.assertEqual(names([fine], view, 0.04, 0.04), [])
        self.assertEqual(names([main, (some(0, 85), 0.9, 0.0, 0, "often wrong")], view, 0.02, 0.04), ["main", "often wrong"])
        self.assertEqual(names([main, (some(0, 85), 0.7, 0.0, 0, "often wrong")], view, 0.02, 0.04), ["main"])
        self.assertEqual(F.take([main, plain], view, 0.02, 0.04, some(0, 80)), ([plain], (some(0, 80)[0] | some(85, 5)[0], 0)))

    def test_a_list_holds_no_more_masks_than_the_tools(self):
        """Every mask catches some of the 100 pictures of one of five screens."""
        self.assertEqual((F.PIN2DMD_MASKS, F.SERUM_MASKS), (25, 64))
        shapes = [((0, 0, 9, 9 + j),) for j in range(20)] * 5
        views = {n: plain_view(100) for n in range(5, 10)}
        items = [dict(layout=F.Layout(n, (0, 0, 9, 9), 0, 1, {0})) for n in sorted(views)]
        covers = {(20 * k + j, k): (((1 << j + 5) - 1) << 24 * (j % 4), 0) for k in range(5) for j in range(20)}

        def bank(**more):
            return F.choose_bank(shapes, items, covers, list(covers), views, least=0.001, **more)
        self.assertGreater(len(bank()[0]), 7)
        few, _, hard = bank(most=7)
        self.assertTrue(5 <= len(few) <= 7 and not hard, few)
        self.assertEqual({m // 20 for m in few}, set(range(5)))
        # those with a code for a bit plane come first, but no more than fit
        planes = {(m, k): bits for (m, k), bits in covers.items() if k < 3}
        both, _, hard = bank(planes=planes, hard=2, most=7)
        self.assertEqual((hard, len(both) <= 7), (2, True))
        self.assertTrue(all((m, m // 20) in planes for m in both[:2]))
        self.assertEqual({m // 20 for m in both}, set(range(5)))
        # a screen that whole pictures catch gives way first when the list is full
        whole = {n: ((1 << 100) - 1 if n == 9 else 0, 0) for n in views}
        self.assertEqual({m // 20 for m in bank(most=4, base=(whole, {n: (0, 0) for n in views}))[0]}, set(range(4)))

    def test_the_search_prefers_a_mask_with_a_plane_code(self):
        """5 always shows two words. The left one is there on 6 as well, only brighter: fine for four levels, not for a plane."""
        left, right = toygame.patch(1, 4, 3, 30, 10, 1), toygame.patch(2, 60, 3, 50, 14)
        p = self.pictures(*[[(0, left | right, 5, 0, 9999), (2000, left * 3 | toygame.patch(3, 60, 3, 50, 14), 6, 0, 9999), (4000, 0, 255, 6, 0)]] * 2)
        items = []
        for core, pic in (((4, 3, 34, 13), left), ((60, 3, 110, 17), right)):
            lay = F.Layout(5, core, left | right, 1, {0})
            lay.ref, lay.stable = left | right, F.rect(*core)
            lay.marks, lay.stable_dots = F.lit(pic), F.full(lay.stable)
            lay.stable_value = pic
            items.append(dict(layout=lay, screens={5}, shown={0: 2000}))
        found = F.solve(items, p, random.Random(1))
        self.assertEqual([k for _, k, _, _, _ in found["serum"][5]], [1])
        self.assertEqual([found["forms"][m, k] for m, k, _, _, _ in found["serum"][5]], [["levels", "shape", "plane0", "plane1"]])

    def test_a_plane_code_may_stray_a_little_if_there_is_nothing_else(self):
        """5 has one word, which 6 shows brighter for a hundredth of that time. A plane cannot tell the two apart, four levels can. But it
        must not be most of what 6 shows."""
        word, fill = toygame.patch(1, 4, 3, 30, 10, 1), [toygame.patch(10 + j, 0, 16, 128, 14) for j in range(4)]
        item = dict(layout=self.layout(5, (4, 3, 34, 13), word), screens={5}, shown={0: 200000})
        for away, rest, codes in ((300, 9000, 1), (1000, 9000, 1), (1000, 100, 0), (60000, 9000, 0)):
            rows = [(25000 * j, word | fill[j], 5, 0, 9999) for j in range(4)] + [(100000, word * 3, 6, 0, 9999), (100000 + away, fill[0], 6, 0, 9999),
                                                                                  (100000 + away + rest, fill[0], 7, 0, 9999), (190000, 0, 255, 6, 0)]
            p = self.pictures(rows, rows)
            for search in self.searches(p):
                found = F.solve([dict(item)], p, random.Random(1), search)
                self.assertEqual([len(found[name][5]) for name in ("serum", "pin2dmd")], [1, codes], (away, rest))

    def test_a_larger_mask_is_made_for_planes(self):
        """5 shows two words at level 1. 6 and 7 show one of them each, only brighter: either word will do for four levels, but a plane needs both."""
        words = toygame.patch(1, 4, 3, 30, 10, 1), toygame.patch(2, 60, 3, 50, 14, 1)
        last = toygame.patch(4, 60, 3, 50, 14), toygame.patch(5, 4, 3, 30, 10)
        p = self.pictures(*[[(0, sum(words), 5, 0, 9999), (2000, words[0] * 3 | last[0], 6, 0, 9999), (4000, words[1] * 3 | last[1], 7, 0, 9999), (6000, 0, 255, 6, 0)]] * 2)
        items = []
        for core, pic in (((4, 3, 34, 13), words[0]), ((60, 3, 110, 17), words[1])):
            lay = F.Layout(5, core, sum(words), 1, {0})
            lay.ref, lay.stable = sum(words), F.rect(4, 3, 34, 13) | F.rect(60, 3, 110, 17)
            lay.marks, lay.stable_dots = F.lit(sum(words)), F.full(lay.stable)
            lay.stable_value = sum(words)
            items.append(dict(layout=lay, screens={5}, shown={0: 4000}))
        for search in self.searches(p):
            found = F.solve([dict(it) for it in items], p, random.Random(1), search)
            # one mask with both words serves both tools
            self.assertEqual({name: [(len(found["shapes"][m]), found["forms"][m, k][:1]) for m, k, _, _, _ in found[name][5]] for name in ("serum", "pin2dmd")},
                             {"serum": [(2, ["levels"])], "pin2dmd": [(2, ["levels"])]})
            m, k = found["pin2dmd"][5][0][:2]
            self.assertIn("plane0", found["forms"][m, k])
            self.assertEqual(len(found["bank"]), 1)

    def test_a_screen_drawn_over_another_is_no_clash_for_it(self):
        pic = toygame.patch(1, 10, 5, 40, 9)
        p = self.pictures([(0, pic, 5, 0, 9999), (3000, pic | toygame.patch(2, 60, 20, 40, 9), 6, 0, 9999), (6000, 0, 255, 6, 0)])
        lay = F.Layout(5, (10, 5, 50, 14), pic, 1, {0})
        lay.settle([pic], [3000])
        shape = ((10, 5, 50, 14),)
        with tempfile.TemporaryDirectory() as tmp:
            for search in [F.Search(p)] + ([F.FastSearch(p, tmp)] if shutil.which("cc") else []):
                self.assertEqual(search.clash(shape, [dict(layout=lay, screens={5})])[0][1], 1)
                self.assertEqual(search.clash(shape, [dict(layout=lay, screens={5}, over={6})])[0], (0, 0, 3000, 3000))

    def test_unlike_screens_do_not_share_a_look(self):
        line = toygame.patch(1, 0, 30, 128, 2)
        one, two = line | toygame.patch(2, 5, 3, 90, 20), line | toygame.patch(3, 5, 3, 90, 20)
        near = one ^ toygame.patch(4, 5, 3, 10, 5)
        p = self.pictures([(0, one, 5, 0, 9999), (900, two, 6, 0, 9999), (1800, near, 7, 0, 9999), (2700, 0, 255, 7, 0)])
        rows = {n: [(900, i)] for i, n in enumerate((5, 6, 7))}
        self.assertEqual(mapping.unlike(rows, 5, {5, 6, 7}, p, self.CONF), {6})
        self.assertEqual(mapping.unlike(rows, 5, {5, 6, 7}, p, dict(self.CONF, alike=[{5, 6}])), set())

    def test_a_frame_mask_must_leave_something_to_see(self):
        word = toygame.patch(1, 4, 24, 60, 6)
        rng, pics = random.Random(3), []
        for _ in range(60):
            pics.append(rng.choice((word, 0)) | sum(rng.randrange(1, 4) << 2 * (y * 128 + x) for y in range(2, 14) for x in range(20, 90)))
        runs = [{j} for j in range(60)]
        # with the values hidden, half of the pictures are empty: they do repeat, but that is no use
        self.assertAlmostEqual(F.repeats(range(60), [1] * 60, runs, pics, F.rect(0, 0, 128, 20)), sum(1 for p in pics if p & word == word) / 60.0)
        self.assertEqual(F.repeats(range(60), [1] * 60, runs, pics, F.rect(0, 0, 128, 20), [word]), F.repeats(range(60), [1] * 60, runs, pics, F.rect(0, 0, 128, 20)) / 2)
        p = self.pictures(*[[(0, v, 5, 0, 9999), (900, 0, 255, 5, 0)] for v in pics])
        numbers = [p.index[v] for v in pics]
        _, _, known, _, _ = F.frame_check(5, [(0, 0, 128, 20)], {i: 1 for i in numbers}, p, p, [(i, 1) for i in numbers])
        self.assertAlmostEqual(known, sum(1 for v in pics if v & word == word) / 60.0)

    def test_a_frame_mask_leaves_titles_to_be_seen(self):
        """A value on two lines around a title: hiding all of it in one block would lose the title for nothing."""
        rng, title = random.Random(3), toygame.patch(1, 34, 2, 60, 12)
        pics = [title | toygame.number(rng, 0, 1) | toygame.number(rng, 98, 1) | toygame.number(rng, 40, 17) for _ in range(300)]
        self.assertEqual(F.steady(pics, [1] * 300, range(300), rng) & F.rect(34, 2, 94, 14), F.lit(title))
        self.assertLess(F.popcount(F.steady(pics, [1] * 300, range(300), rng) & ~F.lit(title)), 80)      # dots that most digits have
        hide, before, after = F.hide_mask(pics, [1] * 300, [{j % 9} for j in range(300)], random.Random(1))
        self.assertEqual((before < 0.1, after > 0.95), (True, True))
        self.assertEqual(F.rects(hide) & F.lit(title), 0)
        # and a cut that would show some of the value is not made
        everything = [(0, 0, 128, 26)]
        self.assertEqual(F.spare(everything, F.lit(title), lambda dots: 1.0 if dots & F.rect(34, 2, 94, 14) else 0.5, 0.9), everything)
        self.assertEqual(F.rects(F.spare(everything, F.lit(title), lambda dots: 1.0, 0.9)) & F.lit(title), 0)

    def test_a_screen_whose_frames_repeat_needs_no_frame_mask(self):
        pics = [toygame.patch(1, 0, 0, 128, 12)] + [toygame.patch(j, 0, 0, 128, 32) for j in range(2, 12)]
        self.assertEqual(F.hide_mask(pics, [95] + [1] * 10, [{0, 1}] + [{0}] * 10, random.Random(1)), ([], 95 / 105.0, 95 / 105.0))

    def test_cutting_a_part_out_of_a_rectangle(self):
        for r, b in (((0, 0, 20, 10), (5, 2, 9, 7)), ((0, 0, 20, 10), (0, 0, 9, 7)), ((3, 3, 9, 9), (0, 0, 128, 32)), ((3, 3, 9, 9), (20, 20, 30, 30))):
            rest = F._without(r, b)
            self.assertEqual(F.rects(rest), F.rect(*r) & ~F.rect(*b))
            self.assertEqual(sum(F.popcount(F.rect(*x)) for x in rest), F.popcount(F.rects(rest)))

    def test_long_shown_pictures_count_once_in_a_frame_mask(self):
        # one picture up for a quarter of the time in every game, thousands that never come back: a quarter repeats
        rng = random.Random(8)
        same = toygame.patch(1, 0, 0, 128, 12)
        pics = [same] + [toygame.patch(2, 0, 0, 128, 12) | rng.getrandbits(2 * F.DOTS) & F.full(F.rect(0, 12, 128, 32)) for _ in range(12000)]
        _, before, _ = F.hide_mask(pics, [4000] + [1] * 12000, [{0, 1}] + [{j % 7} for j in range(12000)], random.Random(1))
        self.assertTrue(0.15 < before < 0.35, before)

    def test_a_look_shown_in_many_short_pictures_is_found(self):
        # 1,000 long-shown pictures with one word and 8,000 brief ones with another: the second has 7% of the time
        rng = random.Random(2)
        words = [toygame.patch(1, 10, 2, 50, 8), toygame.patch(2, 10, 2, 50, 8)]
        pics = [words[j >= 1000] | rng.getrandbits(1400) << 2 * 128 * 14 for j in range(9000)]
        lays, _ = F.mine(pics, [100] * 1000 + [1] * 8000, [{j % 9} for j in range(9000)], random.Random(1), screen=5)
        self.assertEqual({w for w in words for lay in lays if lay.shows(w)}, set(words))

    def test_a_code_must_not_match_the_other_plane_of_another_screen(self):
        low = toygame.patch(1, 10, 5, 40, 9, 1)
        p = self.pictures([(0, low, 5, 0, 9999), (3000, low << 1, 6, 0, 9999)])
        lay = F.Layout(5, (10, 5, 50, 14), low, 1, {0})
        lay.settle([low], [3000])
        item, shape = dict(layout=lay, screens={5}), ((10, 5, 50, 14),)
        search = F.Search(p)
        self.assertEqual(search.clash(shape, [item])[0][0], 0)
        self.assertEqual(search.clash(shape, [item], "plane0")[0][1], 1)
        self.assertEqual(search.clash(shape, [item], "shape")[0][1], 1)
        # a picture that matches on both planes is still one picture
        both = self.pictures([(0, low, 5, 0, 9999), (3000, low * 3, 6, 0, 9999)])
        ms, count = F.Search(both).clash(shape, [item], "plane0")[0][:2]
        self.assertEqual((ms, count), (both.seen[1][6][0], 1))


def check_map(case, data):
    """What every published map must satisfy."""
    case.assertEqual(data["format"], mapping.FORMAT)
    masks, versions = {m["id"]: m for m in data["masks"]}, [v["set"] for v in data["versions"]]
    case.assertEqual(len(masks), len(data["masks"]))
    case.assertEqual(len(set(versions)), len(versions))
    case.assertLessEqual(len(masks), F.SERUM_MASKS)
    case.assertLessEqual(sum(1 for m in data["masks"] if "pin2dmd" in m["for"]), F.PIN2DMD_MASKS)
    for m in data["masks"]:
        case.assertEqual(m["dots"], F.popcount(F.rects([tuple(r) for r in m["keep"]])))
        case.assertLess(m["dots"], F.DOTS, m)        # one that hides nothing is no mask
        case.assertEqual(set(m["covered_so_far"]), set(m["for"]))
        case.assertTrue(set(m.get("only_in", {})) <= set(m["for"]) and all(0 < len(x) < len(versions) for x in m.get("only_in", {}).values()), m)
        for x0, y0, x1, y1 in m["keep"]:
            case.assertTrue(0 <= x0 < x1 <= 128 and 0 <= y0 < y1 <= 32, m)
    case.assertEqual(len({F.rects([tuple(r) for r in m["keep"]]) for m in data["masks"]}), len(masks))
    hard = ["pin2dmd" in m["for"] for m in data["masks"]]
    case.assertEqual(hard, sorted(hard, reverse=True))       # those for PIN2DMD come first
    numbers = [s["number"] for s in data["screens"]]
    case.assertEqual(numbers, sorted(set(numbers)))
    owner, also, needed = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    for s in data["screens"]:
        case.assertTrue(s["name"] and s["kind"] and s["seen"] in ("played", "forced"))
        shown = s.get("shown_in", versions)
        case.assertFalse(set(shown) - set(versions))
        for tool in mapping.PACKS:          # no trigger twice
            codes = [tuple(sorted(x for x in t["codes"].items() if x[0].startswith("plane") == (tool == "pin2dmd"))) + ((t["mask"],) if tool == "serum" else ()) for t in s["triggers"] if tool in t["for"]]
            case.assertEqual(len(codes), len(set(codes)), s["number"])
        if "test" in s:
            for caught, alone in (s["test"][k] for k in ("serum", "pin2dmd", "shape")):
                case.assertTrue(0 <= alone <= caught <= s["test"]["appearances"], s)
        for t in s["triggers"]:
            case.assertTrue(t["for"] and not set(t["for"]) - set(mapping.PACKS), t)
            case.assertTrue(t["mask"] is None or t["mask"] in masks)
            needed[t["mask"]].update(t["for"])
            if "only_in" in t:
                case.assertTrue(t["only_in"] and set(t["only_in"]) < set(shown), (s["number"], t))
                case.assertIn(t["why"], mapping.WHY)
                case.assertEqual("could_share" in t, t["why"] in ("apart", "partly") or "could_share" in t and t["why"] == "not found", (s["number"], t))
                case.assertTrue(0 <= t.get("could_share", 0) <= 100 and 0 <= t.get("uncaught", 0) <= 100, (s["number"], t))
            case.assertTrue(t["right"] is None or 0 <= t["right"] <= 100)
            case.assertEqual("search_right" in t, "search_elsewhere" in t, (s["number"], t))
            case.assertTrue(0 <= t.get("search_right", 0) <= 100 and (t.get("search_right", 0) < mapping.SURE or t["search_elsewhere"]), (s["number"], t))
            case.assertFalse(set(t.get("fills", ())) & {s["number"], *t["also_on"]} or set(t.get("fills", ())) - set(numbers), (s["number"], t))
            case.assertEqual("right_shape" in t, "elsewhere_shape" in t, (s["number"], t))
            for some in (t["elsewhere"], t.get("same_on", {}), t.get("search_same_on", {}), t.get("search_elsewhere", {}), t.get("elsewhere_shape", {})):
                case.assertTrue(all(o.isdigit() and int(o) != s["number"] and sec > 0 for o, sec in some.items()), (s["number"], t))
            case.assertTrue(t["right"] is not None or not t["elsewhere"], (s["number"], t))
            case.assertEqual({"pin2dmd" if name.startswith("plane") else "serum" for name in t["codes"]}, set(t["for"]))
            case.assertFalse(set(t["also_on"]) - set(numbers), s["number"])
            for other, some in t.get("also_in", {}).items():
                case.assertTrue(int(other) in t["also_on"] and set(some) < set(versions), (s["number"], t))
            for name, code in t["codes"].items():
                case.assertRegex(code, r"^[0-9A-F]{8}$")
                case.assertNotEqual(int(code, 16), keys.BLANK_PLANE)
                # a PIN2DMD code counts for the whole pack, a Serum code for its mask
                key = (code,) if name.startswith("plane") else (name, t["mask"], code)
                owner[key].add(s["number"])
                also[key].update(t["also_on"])
        for x0, y0, x1, y1 in s["frame_mask"]["hide"]:
            case.assertTrue(0 <= x0 < x1 <= 128 and 0 <= y0 < y1 <= 32, s)
    for name, m in masks.items():       # every mask is needed, for just the tools it is listed for
        case.assertEqual(set(m["for"]), needed[name], name)
        for tool in m.get("only_in", {}):       # and one for some versions only says why
            case.assertTrue({t["why"] for s in data["screens"] for t in s["triggers"] if t["mask"] == name and tool in t["for"] and "why" in t} - {"codes"}, m)
    # one code leads to one screen, or to screens the map itself says look alike
    for key, found in owner.items():
        if len(found) > 1:
            case.assertLessEqual(found, also[key], key)


class Demo(unittest.TestCase):
    """The invented game on the front page must show what it says."""
    def test_the_mask_knows_the_screen_and_the_bad_one_mixes_two_up(self):
        film = demo.film()
        codes = {}
        for name, version, _, whole, inside, bad in film["frames"]:
            for key, value in (("whole", whole), ("inside", inside), ("bad", bad), ("version", version)):
                codes.setdefault((name, key), set()).add(value)
        self.assertEqual((len(codes["ferry", "inside"]), len(codes["storm", "inside"])), (1, 1))       # one code each, whatever the score
        self.assertNotEqual(codes["ferry", "inside"], codes["storm", "inside"])
        self.assertEqual(codes["ferry", "version"], {"A", "B"})                                       # in both versions of the game
        self.assertEqual((len(codes["ferry", "bad"]), codes["ferry", "bad"]), (1, codes["storm", "bad"]))
        self.assertGreater(len(codes["ferry", "whole"]), 15)                                          # without a mask nearly every picture is new

    def test_the_readme_has_the_words_to_the_pictures(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = f.read()
        for n, still in enumerate(demo.STILLS, 1):
            self.assertIn("\n%d. %s\n" % (n, still[3]), text)

    def test_the_codes_are_those_a_serum_editor_would_make(self):
        rows = demo.score(1250000, 0)
        a, b, c, d = demo.BOX
        dots = sum(1 << 2 * (y * 128 + x) for y in range(b, d) for x in range(a, c))
        pic = sum(demo.INK[ch][0] << 2 * i for i, ch in enumerate("".join(rows)))
        self.assertEqual(demo.codes(rows, demo.BOX)[1], "%08X" % keys.serum(pic, dots))


class FormatGuide(unittest.TestCase):
    def test_the_worked_example(self):
        """``maps/FORMAT.md`` gives a picture, a box and four codes for others to check their programs against."""
        with open(os.path.join(ROOT, "maps", "FORMAT.md"), encoding="utf-8") as f:
            text = f.read()
        pic = sum((x // 4 + y) % 4 << 2 * (y * 128 + x) for y in range(32) for x in range(128))
        dots = sum(1 << 2 * (y * 128 + x) for y in range(12, 23) for x in range(3, 27))
        self.assertIn("box = (3, 12, 27, 23)", text)
        for code in (keys.serum(pic, dots), keys.serum(pic, dots, True), keys.plane(pic, dots, 0), keys.plane(pic, dots, 1)):
            self.assertIn("%08X" % code, text)
        program = text.split("```python\n")[1].split("```")[0]
        out = io.StringIO()
        with redirect_stdout(out):
            exec(compile(program, "FORMAT.md", "exec"), {})
        self.assertIn(out.getvalue().strip(), text.replace("\r", ""))


class PublishedMaps(unittest.TestCase):
    def test_maps(self):
        with open(os.path.join(ROOT, "maps", "settings.json"), encoding="utf-8") as f:
            games = json.load(f)["games"]
        with open(os.path.join(ROOT, "catalogue", "romsets.json"), encoding="utf-8") as f:
            catalogue = {r["romset_id"]: r for r in json.load(f)["items"]}
        found = [path for path, _ in build_site.load()]
        self.assertEqual(sorted(os.path.basename(p)[:-5] for p in found), sorted(games))
        for path in found:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            with self.subTest(data["game"]):
                self.assertEqual(os.path.basename(path), data["game"] + ".json")
                self.assertEqual([v["set"] for v in data["versions"]], [v["set"] for v in games[data["game"]]["versions"]])
                for v in data["versions"]:
                    self.assertEqual(catalogue["pinmame:" + v["set"]]["revision_id"], v["revision_id"])
                    self.assertTrue(v["revision_id"].split("@")[0].startswith(data["game"]))       # Gold is a title of its own in the catalogue
                check_map(self, data)
                with open(os.path.join(ROOT, "maps", "names", data["game"] + ".json"), encoding="utf-8") as f:
                    names = json.load(f)
                for s in data["screens"]:
                    known = names[str(s["number"])]
                    self.assertEqual({k: s.get(k) for k in ("name", "kind", "note", "unsure")}, {k: known.get(k) for k in ("name", "kind", "note", "unsure")})
                    self.assertNotRegex((s["name"] + ". " + s.get("note", "")).lower(), r"forced only|only (seen )?(when )?forced|never appeared", s["number"])
                self.assertFalse([s["number"] for s in data["screens"] if s["name"].startswith("Screen ")])

    def test_no_screen_depends_on_the_25th_mask_for_pin2dmd(self):
        """A display board may take only 24. The pages and the guide say that every screen with a trigger still has one then."""
        for _, data in build_site.load():
            masks = [m["id"] for m in data["masks"] if "pin2dmd" in m["for"]]
            self.assertLessEqual(len(masks), 25, data["game"])
            for v in data["versions"]:
                for s in data["screens"]:
                    used = {t["mask"] for t in s["triggers"] if "pin2dmd" in t["for"] and v["set"] in t.get("only_in", [v["set"]])}
                    self.assertFalse(used and used <= set(masks[24:]), (data["game"], v["set"], s["number"]))

    def test_no_other_files_among_the_maps(self):
        """A map left over from an older format would be published without anyone looking at it."""
        folder = os.path.join(ROOT, "maps")
        with open(os.path.join(folder, "settings.json"), encoding="utf-8") as f:
            games = json.load(f)["games"]
        known = {"README.md", "FORMAT.md", "METHOD.md", "RESULTS.md", "CHANGES.md", "settings.json"} | {g + ".json" for g in games} | {os.path.join("names", g + ".json") for g in games}
        there = {os.path.relpath(os.path.join(base, name), folder) for base, _, names in os.walk(folder) for name in names if name != ".DS_Store"}
        self.assertEqual(sorted(there - known), [])

    @staticmethod
    def copy(tmp):
        for part in ("maps", "site"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(tmp, part))
        return os.path.join(tmp, "maps", "names", "doctor-who.json")

    def test_a_corrected_name_reaches_the_map_and_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.copy(tmp)
            with open(path, encoding="utf-8") as f:
                names = json.load(f)
            names["4"].update(name="A better name", note="A better note")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(names, f)
            maps = [data for _, data in build_site.load(tmp)]
            row = [s for m in maps if m["game"] == "doctor-who" for s in m["screens"] if s["number"] == 4][0]
            self.assertEqual((row["name"], row["note"]), ("A better name", "A better note"))
            self.assertIn("A better name", build_site.page(maps, tmp))

    def test_a_game_without_names_does_not_stop_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.remove(self.copy(tmp))
            maps = [data for _, data in build_site.load(tmp)]
        self.assertEqual(len([m for m in maps if m["game"] == "doctor-who"]), 1)

    def test_page_and_table_are_up_to_date(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(build_site.main(["--check"]), 0, "run python3 tools/build_site.py")

    def test_screens_that_need_an_often_wrong_trigger(self):
        """The page tells to leave out triggers that are often wrong, but for these screens: each must still have one."""
        with open(os.path.join(ROOT, "site", "template.html"), encoding="utf-8") as f:
            needed = json.loads(re.search(r"const NEEDED = (\{.*\});", f.read()).group(1))
        self.assertEqual(needed, {k: list(v) for k, v in mapuse.NEEDED.items()})       # ``map list`` goes by the same screens
        screens = {(m["game"], x["number"]): x for _, m in build_site.load() for x in m["screens"]}
        for game, numbers in needed.items():
            for n in numbers:
                shares = [t[k] for t in screens[game, n]["triggers"] for k in ("right", "search_right") if t.get(k) is not None]
                self.assertLess(min(shares), 90, (game, n))

    def test_the_list_for_one_version_has_only_screens_seen_in_it(self):
        for path, m in build_site.load():
            for tool in ("serum", "pin2dmd"):
                for v in m["versions"]:
                    shown = {s["number"] for s in m["screens"] if v["set"] in s.get("shown_in", [v["set"]])}
                    main = [(w["mask"], t) for w in mapuse.worklist(m, tool, v["set"]) for t in w["triggers"]]
                    rest = [(w["mask"], t) for w in mapuse.worklist(m, tool, v["set"], others=True) for t in w["triggers"]]
                    self.assertEqual({t["screen"] for _, t in main} - shown, set(), (m["game"], tool, v["set"]))
                    made = {(mask, json.dumps(t["codes"])) for mask, t in main}
                    self.assertEqual([t for mask, t in rest if (mask, json.dumps(t["codes"])) in made], [])      # nothing twice

    def test_the_list_for_one_version_and_tool(self):
        path = os.path.join(ROOT, "maps", "white-water.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(["map", "list", path] + list(args))
            return code, out.getvalue(), err.getvalue()
        code, text, _ = run("--version", "L-5", "--tool", "pin2dmd", "--json")
        self.assertEqual(code, 0)
        got = json.loads(text)
        by_set = json.loads(run("--version", "ww_l5", "--tool", "pin2dmd", "--json")[1])
        self.assertEqual(dict(by_set, version="L-5"), got)       # the ROM set names the same version
        boxes = {k["id"]: k["keep"] for k in data["masks"] if "pin2dmd" in k["for"]}
        self.assertEqual({k["mask"] for k in got["masks"] if k["mask"]}, set(boxes))
        other = {t["codes"].get("plane0") for s in data["screens"] for t in s["triggers"] if "ww_l5" not in t.get("only_in", ["ww_l5"])}
        shared = {t["codes"].get("plane0") for s in data["screens"] for t in s["triggers"] if "ww_l5" in t.get("only_in", ["ww_l5"])}
        listed, apart = json.dumps(got["masks"]), json.dumps(got["listed_for_other_versions_only"])
        self.assertTrue(other - shared - {None})
        for code_ in filter(None, other - shared):
            self.assertNotIn(code_, listed)
            self.assertIn(code_, apart)             # a code of another version only: named, but apart
        self.assertIn("Listed for other versions only", run("--version", "L-5")[1])
        self.assertNotIn("Listed for other versions only", run()[1])          # all versions at once: nothing is left out
        self.assertIn("M01", run("--tool", "serum")[1])
        code, *said = run("--version", "L-9")
        self.assertEqual((code, "L-9" in "".join(said)), (1, True))

    def test_what_people_report_reaches_the_front_page(self):
        maps = [data for _, data in build_site.load()]
        row = dict(game="fish-tales", version="L-5", tool="pin2dmd", where="editor", right=2, wrong=1, by="A <b> person", date="2027-01-02")
        with tempfile.TemporaryDirectory() as tmp:
            self.copy(tmp)
            os.mkdir(os.path.join(tmp, "contributed"))
            def put(*rows):
                with open(os.path.join(tmp, "contributed", "tried.json"), "w", encoding="utf-8") as f:
                    json.dump(dict(format="dmd-colour-map-tried/1", reports=rows), f)
            put(row)
            page = build_site.home(maps, tmp)
            self.assertIn("2 right, 1 wrong (A &lt;b&gt; person, 2027-01-02)", page)
            self.assertEqual(page.count('<span class="not">not yet</span>'), len(maps) - 1)
            self.assertEqual([g["tried_for_real"] for g in json.loads(build_site.index(maps, tmp))["games"] if g["tried_for_real"]], [[row]])
            self.assertIn("1 so far", build_site.assistants(maps, tmp))
            for wrong in (dict(game="x"), dict(version="L-9"), dict(tool="other"), dict(where="moon"), dict(by=""), dict(date="yesterday"), dict(right=0, wrong=0), dict(right="2")):
                put(dict(row, **wrong))
                with self.assertRaises(ValueError, msg=wrong):
                    build_site.home(maps, tmp)

    def test_the_mask_to_begin_with_is_a_plain_one(self):
        """People try this one first, so nothing about it may be special: one box, one code for both planes, no other screen like it."""
        for _, m in build_site.load():
            with self.subTest(m["game"]):
                t = build_site.first_try(m)
                s = [x for x in m["screens"] if x["number"] == t["number"]][0]
                same = [(x["number"], y["mask"]) for x in m["screens"] for y in x["triggers"] if t["pin2dmd"] in (y["codes"].get("plane0"), y["codes"].get("plane1")) and y["mask"] == t["mask"]]
                self.assertEqual({n for n, _ in same}, {s["number"]})
                self.assertGreaterEqual(t["fired"], .98 * t["n"])

    def test_what_goes_online_is_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "page")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(build_site.main(["--publish", out]), 0)
            there = {os.path.relpath(os.path.join(b, n), out).replace(os.sep, "/") for b, _, names in os.walk(out) for n in names}
            with open(os.path.join(ROOT, "maps", "settings.json"), encoding="utf-8") as f:
                games = json.load(f)["games"]
            self.assertEqual(there, {"index.html", "masks.html", "start.html", "names.html", "style.css", "games.json", "llms.txt", "demo.svg", "preview.png"} | {"maps/%s.json" % g for g in games}
                             | {"pin2dmd/%s-pin2dmd.zip" % g for g in games})
            with open(os.path.join(out, "preview.png"), "rb") as f:
                self.assertEqual(f.read(24)[-8:], struct.pack(">II", 1200, 630))

    def test_the_pin2dmd_projects_hold_the_lists_and_nothing_else(self):
        for _, m in build_site.load():
            with self.subTest(m["game"]):
                packed = pin2dmd_files.pack(m)
                self.assertEqual(packed, pin2dmd_files.pack(m))
                with zipfile.ZipFile(io.BytesIO(packed)) as z:
                    name = m["game"] + "-pin2dmd"
                    self.assertEqual(z.namelist(), [name + "/" + n for n in (name + ".xml", "stand-in.txt.gz", "README.txt")])
                    root = ElementTree.fromstring(z.read(z.namelist()[0]))
                    invented, readme = gzip.decompress(z.read(z.namelist()[1])).decode("ascii"), z.read(z.namelist()[2]).decode("utf-8")
                got = []
                for place in root.find("masks"):
                    data = base64.b64decode(place.findtext("data"))
                    self.assertEqual((len(data), place.findtext("locked")), (512, "false"))
                    got.append({(n % 128, n // 128) for n in range(4096) if data[n // 8] & 128 >> n % 8})
                want = [{(x, y) for a, b, c, d in k["keep"] for x in range(a, c) for y in range(b, d)} for k in m["masks"] if "pin2dmd" in k["for"]]
                self.assertEqual((len(got), got[:len(want)]), (25, want))
                self.assertTrue(all(len(rest) == 4096 for rest in got[len(want):]))        # places nobody has drawn in
                self.assertEqual([len(root.find(part)) for part in ("palMappings", "scenes", "recordingNameMap", "bookmarksMap")], [0] * 4)
                self.assertEqual([x.text for x in root.find("inputFiles")], ["stand-in.txt.gz"])
                self.assertEqual(len({tuple(c.text for c in rgb) for rgb in root.iter("rgb")}), 64)
                rows = [r for r in invented.split("\r\n") if r and not r.startswith("0x")]
                self.assertEqual(rows, ["".join("3" if x in (0, 127) or y in (0, 31) else "1" if k and (x + y) % 8 == 0 else "0" for x in range(128)) for k in (0, 1) for y in range(32)])
                self.assertIn(project.CREDIT, readme)
                self.assertIn("M%02d is mask %d" % (len(want), len(want) - 1), readme)
                self.assertNotRegex(readme, r"[{}]")
                self.assertEqual([k["id"] for k in m["masks"] if "pin2dmd" in k["for"]], ["M%02d" % (n + 1) for n in range(len(want))])      # M01 is mask 0, and so on without a gap

    def test_a_project_for_one_list_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, path = os.path.join(tmp, "x.zip"), os.path.join(ROOT, "maps", "doctor-who.json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(pin2dmd_files.main([path, out]), 0)
            self.assertTrue(zipfile.is_zipfile(out))
            with self.assertRaises(FileExistsError):        # nothing is written over
                pin2dmd_files.main([path, out])

    def test_pictures_never_go_into_the_repository(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(build_site.main(["--pictures", "x.json"]), 2)
            self.assertEqual(build_site.main(["--pictures", "x.json", "--out", os.path.join(ROOT, "site", "x.html")]), 2)
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(build_site.main(["--pictures", os.path.join(ROOT, "x.json"), "--out", os.path.join(tmp, "x.html")]), 2)
                os.symlink(os.path.join(ROOT, "site"), os.path.join(tmp, "link"))
                self.assertEqual(build_site.main(["--pictures", "x.json", "--out", os.path.join(tmp, "link", "x.html")]), 2)
        for name in os.listdir(os.path.join(ROOT, "site")):        # publish-allowlist.txt takes every page in there
            if name.endswith(".html"):
                with open(os.path.join(ROOT, "site", name), encoding="utf-8") as f:
                    text = f.read()
                self.assertEqual(text.count("const PICTURES = /*PICTURES*/null;"), int(name in ("masks.html", "template.html")), name)
                self.assertNotRegex(text, r"(?i)do not share|private copy", name)

    def test_every_row_finds_its_own_picture(self):
        """One code can stand on several rows: other screens, or a row with one bit plane in common."""
        def trigger(**codes):
            return dict(mask="M01", codes=codes)
        maps = [dict(game="g", screens=[dict(number=1, triggers=[trigger(serum="A", plane0="B")]), dict(number=2, triggers=[trigger(serum="A", plane0="B")]),
                                        dict(number=3, triggers=[trigger(plane0="C", plane1="D"), trigger(plane0="C", plane1="E")])])]
        whole = {"g": {"t": {"A": "", "2/M01/A/B": "", "C": "", "3/M01/C/E": ""}, "f": {"1": "", "2": "", "3": ""}}}
        self.assertEqual(build_site.without(maps, whole), {})
        self.assertEqual(build_site.without(maps, {"g": {"t": {"3/M01/C/E": ""}, "f": {"1": ""}}}), {"g": [3, 2]})
        self.assertEqual(build_site.without(maps, {}), {"g": [4, 3]})


if __name__ == "__main__":
    unittest.main()
