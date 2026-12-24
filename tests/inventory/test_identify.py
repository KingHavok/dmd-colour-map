"""Identification of local sets by content, with synthetic chips and a synthetic mini-catalogue."""
import binascii
import hashlib
import io
import json
import os
import struct
import sys
import unittest
import zipfile
from contextlib import redirect_stdout

from wpcmask.inventory import cli, identify, rules

from tests.inventory import helpers, synthetic_source
from tests.inventory.helpers import TempDirMixin

CHIP = {name: synthetic_source.chip_bytes("identify-" + name, 64) for name in ("a", "b", "c", "s1", "s2", "x")}


def chip_record(name, index=None, size=None, sha1=None, crc=None, status="good"):
    data = CHIP[name]
    record = {"name": name + ".bin", "size": len(data) if size is None else size, "offset": 0,
              "crc32": crc or "%08x" % (binascii.crc32(data) & 0xFFFFFFFF),
              "sha1": sha1 or hashlib.sha1(data).hexdigest(), "status": status}
    if index is not None:
        record["index"] = index
    return record


def romset(set_name, program, supporting_set=None):
    return {"romset_id": "pinmame:" + set_name, "revision_id": "kite-run@" + set_name, "title_id": "kite-run",
            "program_image_id": rules.program_image_id(program), "program_chips": program,
            "supporting_chip_set": supporting_set}


def mini_catalogue():
    return identify.Catalogue(
        [
            romset("ab", [chip_record("a", 0), chip_record("b", 1)]),
            romset("ba", [chip_record("b", 0), chip_record("a", 1)]),
            romset("c1", [chip_record("c", 0)], "chips-1"),
            romset("c2", [chip_record("c", 0)], "chips-2"),
            romset("odd", [chip_record("x", 0, size=999)]),
            romset("nodump", [dict(chip_record("x", 0), crc32=None, sha1=None, status="no-dump")]),
        ],
        [{"supporting_chip_set_id": "chips-1", "chips": [chip_record("s1")]},
         {"supporting_chip_set_id": "chips-2", "chips": [chip_record("s2")]}],
    )


def members(**files):
    out = []
    for member, name in sorted(files.items()):
        data = CHIP[name] if name in CHIP else name.encode("ascii")
        out.append({"member": member, "size": len(data), "crc32": "%08x" % (binascii.crc32(data) & 0xFFFFFFFF),
                    "sha1": hashlib.sha1(data).hexdigest()})
    return out


class IdentifyLogicTests(unittest.TestCase):
    def setUp(self):
        self.catalogue = mini_catalogue()

    def test_wrong_order_sets_conflict_and_positions_follow_catalogue_order(self):
        result = identify.identify(self.catalogue, members(**{"first.bin": "b", "second.bin": "a"}))
        self.assertEqual(result["status"], "conflicting")
        self.assertIsNone(result["match"])
        by_id = dict((c["romset_id"], c) for c in result["candidates"])
        self.assertEqual([p["satisfied_by"] for p in by_id["pinmame:ab"]["program_chips"]],
                         [["second.bin"], ["first.bin"]])
        self.assertEqual([p["satisfied_by"] for p in by_id["pinmame:ba"]["program_chips"]],
                         [["first.bin"], ["second.bin"]])

    def test_partial(self):
        result = identify.identify(self.catalogue, members(**{"only.bin": "a"}))
        self.assertEqual(result["status"], "partial")
        ab = dict((c["romset_id"], c) for c in result["candidates"])["pinmame:ab"]
        self.assertEqual([p["state"] for p in ab["program_chips"]], ["present", "missing"])

    def test_unknown(self):
        result = identify.identify(self.catalogue, members(**{"ab.bin": "random synthetic bytes"}))
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(result["candidates"], [])
        self.assertEqual([m["member"] for m in result["unmatched_members"]], ["ab.bin"])

    def test_size_mismatch_is_reported_not_matched(self):
        result = identify.identify(self.catalogue, members(**{"x.bin": "x"}))
        odd = dict((c["romset_id"], c) for c in result["candidates"])["pinmame:odd"]
        position = odd["program_chips"][0]
        self.assertEqual(position["state"], "missing")
        self.assertEqual(position["diagnostics"][0]["kind"], "size-mismatch")
        self.assertEqual(result["status"], "partial")

    def test_digest_conflict(self):
        catalogue = identify.Catalogue([romset("bad", [chip_record("a", 0, sha1="0" * 40)])], [])
        result = identify.identify(catalogue, members(**{"a.bin": "a"}))
        self.assertEqual(result["status"], "partial")
        diagnostics = result["candidates"][0]["program_chips"][0]["diagnostics"]
        self.assertEqual([d["kind"] for d in diagnostics], ["digest-conflict"])

    def test_supporting_chips_narrow_shared_program(self):
        result = identify.identify(self.catalogue, members(**{"p.bin": "c", "snd.bin": "s2"}))
        self.assertEqual((result["status"], result["match"]), ("full-match", "pinmame:c2"))
        self.assertTrue(result["notes"])
        result = identify.identify(self.catalogue, members(**{"p.bin": "c"}))
        self.assertEqual(result["status"], "conflicting")

    def test_two_distinct_complete_images_conflict_even_with_supporting_chips(self):
        # c1 has every supporting chip present, but the images of ab and ba are complete too.
        result = identify.identify(self.catalogue, members(**{"p.bin": "c", "snd.bin": "s1", "x.bin": "a",
                                                              "y.bin": "b"}))
        self.assertEqual(result["status"], "conflicting")
        self.assertIsNone(result["match"])
        self.assertEqual(len(result["complete_images"]), 3)
        self.assertEqual([i["romsets"] for i in result["complete_images"]],
                         [["pinmame:ab"], ["pinmame:ba"], ["pinmame:c1", "pinmame:c2"]])
        self.assertIn("3 distinct program images", result["notes"][0])
        self.assertNotIn("supporting chip present", " ".join(result["notes"]))

    def test_complete_image_plus_program_chip_of_another_image_conflicts(self):
        catalogue = identify.Catalogue([romset("one", [chip_record("a", 0)]),
                                        romset("two", [chip_record("b", 0), chip_record("c", 1)])], [])
        result = identify.identify(catalogue, members(**{"a.bin": "a", "b.bin": "b"}))
        self.assertEqual(result["status"], "conflicting")
        self.assertEqual([i["romsets"] for i in result["complete_images"]], [["pinmame:one"]])
        self.assertIn("b.bin", result["notes"][0])
        self.assertIn("pinmame:two", result["notes"][0])
        # without the foreign chip the same input is a full match
        result = identify.identify(catalogue, members(**{"a.bin": "a", "other.bin": "x"}))
        self.assertEqual((result["status"], result["match"]), ("full-match", "pinmame:one"))

    def test_supporting_chips_only_choose_within_one_image(self):
        result = identify.identify(self.catalogue, members(**{"p.bin": "c", "snd.bin": "s1"}))
        self.assertEqual((result["status"], result["match"]), ("full-match", "pinmame:c1"))
        self.assertEqual(result["complete_images"], [{"program_image_id": rules.program_image_id(
            [chip_record("c", 0)]), "romsets": ["pinmame:c1", "pinmame:c2"]}])
        self.assertIn("2 ROM sets share this program image", result["notes"][0])

    def test_full_match_ignores_names(self):
        catalogue = identify.Catalogue([romset("ab", [chip_record("a", 0), chip_record("b", 1)])], [])
        result = identify.identify(catalogue, members(**{"b.bin": "a", "a.bin": "b", "ab.bin": "x"}))
        self.assertEqual((result["status"], result["match"]), ("full-match", "pinmame:ab"))
        self.assertEqual([p["satisfied_by"] for p in result["candidates"][0]["program_chips"]], [["b.bin"], ["a.bin"]])
        self.assertEqual([m["member"] for m in result["unmatched_members"]], ["ab.bin"])

    def test_no_dump_chip_is_unverifiable(self):
        position = identify._match_chip(self.catalogue.romsets[5]["program_chips"][0], [], {}, {})
        self.assertEqual(position[0], "unverifiable")


class IdentifyFilesTests(TempDirMixin, unittest.TestCase):
    """End to end on a catalogue built from the synthetic tree; archives are generated at runtime."""

    def setUp(self):
        self.base = self.make_temp()
        _, self.out, _ = helpers.build_synthetic(self.base)

    def write_zip(self, name, files):
        path = os.path.join(self.base, name)
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in sorted(files.items()):
                archive.writestr(member, data)
        return path

    def run_cli(self, *argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = cli.main(list(argv))
        return code, (json.loads(buffer.getvalue()) if buffer.getvalue() else None)

    def test_zip_full_match_by_content_not_name(self):
        path = self.write_zip("cq_20.zip", {
            "renamed_program.bin": synthetic_source.chip_bytes("cq_p21h"),
            "cq_s1.rom": synthetic_source.chip_bytes("cq_s1"),
        })
        code, result = self.run_cli("identify", path, "--catalogue", self.out)
        self.assertEqual(code, 0)
        self.assertEqual(result["match"], "pinmame:cq_21h")
        self.assertEqual(result["input_kind"], "zip")

    def test_directory_and_misleading_names(self):
        folder = os.path.join(self.base, "cq_21h")
        os.makedirs(folder)
        with open(os.path.join(folder, "cq_main_21h.rom"), "wb") as handle:
            handle.write(b"\x00" * 0x400)
        code, result = self.run_cli("identify", folder, "--catalogue", self.out)
        self.assertEqual(code, 5)
        self.assertEqual(result["status"], "unknown")

    def test_shared_program_image_without_sound_is_conflicting(self):
        path = self.write_zip("x.zip", {"p.bin": synthetic_source.chip_bytes("cq_p20")})
        code, result = self.run_cli("identify", path, "--catalogue", self.out)
        self.assertEqual((code, result["status"]), (3, "conflicting"))
        path = self.write_zip("y.zip", {"p.bin": synthetic_source.chip_bytes("cq_p20"),
                                        "s1.bin": synthetic_source.chip_bytes("cq_s1g"),
                                        "s2.bin": synthetic_source.chip_bytes("cq_s2g")})
        code, result = self.run_cli("identify", path, "--catalogue", self.out)
        self.assertEqual((code, result["match"]), (0, "pinmame:cq_20g"))

    def test_mixed_program_images_in_one_zip_conflict(self):
        # cq_20's program with cq_20g's sound chips, plus cq_21h's different program image
        path = self.write_zip("mixed.zip", {"p1.bin": synthetic_source.chip_bytes("cq_p20"),
                                            "s1.bin": synthetic_source.chip_bytes("cq_s1g"),
                                            "s2.bin": synthetic_source.chip_bytes("cq_s2g"),
                                            "p2.bin": synthetic_source.chip_bytes("cq_p21h")})
        code, result = self.run_cli("identify", path, "--catalogue", self.out)
        self.assertEqual((code, result["status"], result["match"]), (3, "conflicting", None))
        self.assertEqual(sorted(r for i in result["complete_images"] for r in i["romsets"]),
                         ["pinmame:cq_20", "pinmame:cq_20g", "pinmame:cq_21h"])
        self.assertIn("2 distinct program images", result["notes"][0])

    def test_partial_two_chip_set(self):
        path = self.write_zip("z.zip", {"a.bin": synthetic_source.chip_bytes("cq_p23a")})
        code, result = self.run_cli("identify", path, "--catalogue", self.out)
        self.assertEqual((code, result["status"]), (4, "partial"))

    def run_cli_err(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        old = sys.stderr
        sys.stderr = stderr
        try:
            with redirect_stdout(stdout):
                code = cli.main(list(argv))
        finally:
            sys.stderr = old
        return code, stdout.getvalue(), stderr.getvalue()

    def assert_refused(self, path, member="a.bin"):
        code, out, err = self.run_cli_err("identify", path, "--catalogue", self.out)
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertIn(repr(member), err)
        self.assertIn("nothing was identified", err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn(self.base, err)
        return err

    def corrupt_zip(self, name, compression, patch):
        data = synthetic_source.chip_bytes("cq_p21h")
        path = os.path.join(self.base, name)
        with zipfile.ZipFile(path, "w", compression) as archive:
            archive.writestr("a.bin", data)
        with open(path, "rb") as handle:
            raw = bytearray(handle.read())
        patch(raw)
        with open(path, "wb") as handle:
            handle.write(bytes(raw))
        return path

    @staticmethod
    def _data_offset(raw):
        name_length, extra_length = struct.unpack("<HH", bytes(raw[26:30]))
        return 30 + name_length + extra_length

    @staticmethod
    def _central(raw):
        return bytes(raw).index(b"PK\x01\x02")

    def test_corrupt_stored_member_is_refused(self):
        def flip(raw):
            raw[self._data_offset(raw) + 10] ^= 0xFF
        err = self.assert_refused(self.corrupt_zip("badcrc.zip", zipfile.ZIP_STORED, flip))
        self.assertIn("BadZipFile", err)

    def test_corrupt_deflate_stream_is_refused(self):
        def garble(raw):
            raw[self._data_offset(raw)] = 0xFF  # final block with the reserved block type
        err = self.assert_refused(self.corrupt_zip("badzlib.zip", zipfile.ZIP_DEFLATED, garble))
        self.assertIn("zlib.error", err)

    def test_encrypted_member_is_refused(self):
        def encrypt_flag(raw):
            raw[6] |= 0x01
            raw[self._central(raw) + 8] |= 0x01
        err = self.assert_refused(self.corrupt_zip("enc.zip", zipfile.ZIP_STORED, encrypt_flag))
        self.assertIn("RuntimeError", err)

    def test_unsupported_compression_is_refused(self):
        def method(raw):
            struct.pack_into("<H", raw, 8, 99)
            struct.pack_into("<H", raw, self._central(raw) + 10, 99)
        err = self.assert_refused(self.corrupt_zip("method.zip", zipfile.ZIP_STORED, method))
        self.assertIn("NotImplementedError", err)

    def test_truncated_zip_is_refused(self):
        path = self.write_zip("ok.zip", {"a.bin": synthetic_source.chip_bytes("cq_p21h")})
        with open(path, "rb") as handle:
            raw = handle.read()
        with open(path, "wb") as handle:
            handle.write(raw[:len(raw) // 2])
        code, out, err = self.run_cli_err("identify", path, "--catalogue", self.out)
        self.assertEqual((code, out), (2, ""))
        self.assertNotIn("Traceback", err)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read unreadable files")
    def test_unreadable_directory_member_is_refused(self):
        folder = os.path.join(self.base, "dir")
        os.makedirs(folder)
        target = os.path.join(folder, "a.bin")
        with open(target, "wb") as handle:
            handle.write(synthetic_source.chip_bytes("cq_p21h"))
        os.chmod(target, 0)
        self.addCleanup(os.chmod, target, 0o600)
        self.assert_refused(folder)

    def test_bad_input(self):
        path = os.path.join(self.base, "not-a-zip.txt")
        with open(path, "w") as handle:
            handle.write("plain text")
        stderr = io.StringIO()
        old = sys.stderr
        sys.stderr = stderr
        try:
            code = cli.main(["identify", path, "--catalogue", self.out])
        finally:
            sys.stderr = old
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
