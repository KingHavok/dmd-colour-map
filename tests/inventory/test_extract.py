"""Extraction from the original synthetic source tree."""
import unittest

from wpcmask.inventory import extract

from tests.inventory import synthetic_source
from tests.inventory.helpers import TempDirMixin


class ExtractTests(TempDirMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.root = tempfile.mkdtemp(prefix="wpcinv-extract-")
        synthetic_source.write_tree(cls.root)
        cls.facts = extract.extract(cls.root)

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.root, True)

    def blocks(self):
        result = {}
        for record in self.facts["files"].values():
            for block in record["rom_blocks"]:
                if "error" not in block:
                    result[block["set"]] = block
        return result

    def test_generations(self):
        self.assertEqual(self.facts["wpc_generations"],
                         ["GEN_WPCALPHA_1", "GEN_WPCALPHA_2", "GEN_WPCDMD", "GEN_WPCFLIPTRON", "GEN_WPCDCS",
                          "GEN_WPCSECURITY", "GEN_WPC95DCS", "GEN_WPC95"])
        self.assertEqual(self.facts["generations"]["GEN_FLIPPY"]["alias_of"], "GEN_WPCFLIPTRON")

    def test_generation_comment_dates(self):
        generations = self.facts["generations"]
        self.assertEqual(generations["GEN_WPCDMD"]["comment_dates"], ["1991-04", "1991-09"])
        self.assertEqual(generations["GEN_WPCFLIPTRON"]["comment_dates"], ["1992-01", "1993-06"])
        self.assertEqual(generations["GEN_WPCSECURITY"]["comment_dates"], ["1994-03", "1995-10"])
        self.assertEqual(generations["GEN_WPCALPHA_1"]["comment_dates"], ["1989-05"])
        self.assertEqual(generations["GEN_WPCDCS"]["comment_dates"], [])
        self.assertEqual(generations["GEN_FLIPPY"]["comment_dates"], [])

    def test_program_and_sound_chips(self):
        block = self.blocks()["cq_20"]
        _, crc, sha1 = synthetic_source.digest_args("cq_p20")
        program = block["program_chips"]
        self.assertEqual(len(program), 1)
        self.assertEqual((program[0]["name"], program[0]["size"], program[0]["crc32"], program[0]["sha1"]),
                         ("cq_main_20.rom", 0x400, crc, sha1))
        self.assertEqual(program[0]["region"], "REGION_USER2")
        self.assertEqual(block["ref"], "src/wpc/sims/wpc/full/comet.c:7")
        sound = block["supporting_chips"]
        self.assertEqual([c["name"] for c in sound], ["cq_s1.rom", "cq_s2.rom"])
        self.assertEqual([c["role"] for c in sound], ["sound", "sound"])
        self.assertEqual([c["offset"] for c in sound], [0, 0x800])
        self.assertEqual(sound[0]["via"], ["CQ_SOUND", "SYN_SOUNDROM2", "SYN_LOAD"])
        self.assertEqual(len(sound[0]["reloads"]), 1)

    def test_macro_arguments_over_several_lines(self):
        sound = self.blocks()["cq_20g"]["supporting_chips"]
        self.assertEqual([c["name"] for c in sound], ["cq_s1g.rom", "cq_s2g.rom"])
        self.assertTrue(all(c["status"] == "good" for c in sound))

    def test_extra_program_chip_keeps_order(self):
        program = self.blocks()["cq_23x"]["program_chips"]
        self.assertEqual([(c["index"], c["name"], c["offset"]) for c in program],
                         [(0, "cq_main_23a.rom", 0), (1, "cq_main_23b.rom", 0x400)])

    def test_nv_block(self):
        block = self.blocks()["tfx_1"]
        self.assertEqual(block["macro"], "WPC_ROMSTARTNV")
        self.assertEqual(block["prefix"], "tfx_1")

    def test_error_blocks(self):
        errors = []
        for record in self.facts["files"].values():
            errors.extend(b for b in record["rom_blocks"] if "error" in b)
        self.assertEqual(sorted((b["ref"], b["error"]) for b in errors), [
            ("src/wpc/sims/template/tmpl.c:3", "template placeholder without arguments"),
            ("src/wpc/sims/wpc/full/comet.c:38", "inside a disabled preprocessor branch"),
        ])

    def test_game_definitions(self):
        defs = {}
        for record in self.facts["files"].values():
            for definition in record["game_defs"]:
                defs[definition["set"]] = definition
        self.assertNotIn("cq_17", defs)
        self.assertEqual(defs["cq_21h"]["parent"], "cq_20")
        self.assertEqual(defs["cq_21h"]["long_name"], "Comet Quest (2.1H)")
        self.assertEqual(defs["cq_21h"]["year"], 1994)
        self.assertEqual(defs["gs_01"]["year_raw"], "20??")
        self.assertIsNone(defs["gs_01"]["year"])
        self.assertEqual(defs["tfx_1"]["macro"], "CORE_GAMEDEFNV")
        self.assertEqual(defs["hb_x1"]["manufacturer"], "Midway")

    def test_init_selection(self):
        functions = self.facts["files"]["src/wpc/sims/wpc/full/others.c"]["init_functions"]
        self.assertEqual(functions["init_ra"]["selection"], {"kind": "direct", "data": "raGameData"})
        hb = functions["init_hb"]["selection"]
        self.assertEqual((hb["kind"], hb["prefix"], hb["length"], hb["if_same"], hb["if_different"]),
                         ("name-prefix", "hb_x1", 5, "hbxGameData", "hbGameData"))
        nt = functions["init_nt"]["selection"]
        self.assertEqual((nt["kind"], nt["char"], nt["if_same"], nt["if_different"]),
                         ("year-first-char", "2", "ntLateGameData", "ntGameData"))
        aliases = self.facts["files"]["src/wpc/sims/wpc/full/others.c"]["init_aliases"]
        self.assertEqual(aliases["init_gs"]["target"], "init_nt")

    def test_layouts(self):
        layouts = self.facts["global_layouts"]
        self.assertEqual(layouts["wpc_dispDMD"]["dmd"], [{"height": 32, "width": 128}])
        self.assertEqual(layouts["syn_dispTall"]["dmd"], [{"height": 64, "width": 128}])
        self.assertEqual(layouts["syn_dispAlpha"]["kind"], "segment")

    def test_driver_list(self):
        entries = dict((e["set"], e) for e in self.facts["driver_entries"])
        self.assertEqual((entries["cq_20"]["model_number"], entries["cq_20"]["date"],
                          entries["cq_20"]["manufacturer_letter"]), ("SYN-901", "05/93", "W"))
        self.assertTrue(entries["cq_18"]["commented_out"])
        self.assertFalse(entries["cq_18"]["active"])
        self.assertEqual(entries["cq_21h"]["text"], "2.1H - Home version")
        self.assertEqual(entries["tfx_1"]["macro"], "DRIVERNV")
        self.assertEqual([m["model_number"] for m in self.facts["driver_model_lines"]], ["WPC-999"])

    def test_occurrences(self):
        occurrences = self.facts["occurrences"]
        self.assertEqual(len(occurrences), 19)
        self.assertEqual(sum(1 for o in occurrences if o["in_comment"]), 1)
        commented = [v for v in self.facts["commented_romstarts"].values() if v]
        self.assertEqual([c["set"] for c in commented], ["cq_18"])

    def test_platform_files(self):
        files = dict((p["file"], p["has_wpc_rom_blocks"]) for p in self.facts["platform_files"])
        self.assertFalse(files["src/wpc/otherbrd.c"])
        self.assertTrue(files["src/wpc/sims/wpc/full/comet.c"])

    def test_issues_report_disabled_definition(self):
        kinds = [(i["kind"], i["ref"]) for i in self.facts["issues"].items]
        self.assertIn(("disabled-game-definition", "src/wpc/sims/wpc/full/comet.c:40"), kinds)

    def test_missing_header_is_an_error(self):
        root = self.make_temp()
        synthetic_source.write_tree(root, {"src/wpc/gen.h": None})
        with self.assertRaises(extract.SourceError):
            extract.extract(root)


if __name__ == "__main__":
    unittest.main()
