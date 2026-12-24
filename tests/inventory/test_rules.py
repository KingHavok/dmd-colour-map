"""Identifier, release-class and scope rules."""
import unittest

from wpcmask.inventory import rules


class IdentifierTests(unittest.TestCase):
    def test_contract_examples(self):
        # Contract C6 examples.
        title_id = rules.slug("Twilight Zone")
        self.assertEqual(title_id, "twilight-zone")
        self.assertEqual(rules.revision_id(title_id, "9.2"), "twilight-zone@9.2")
        self.assertEqual(rules.revision_id(title_id, "9.4H"), "twilight-zone@9.4h")
        self.assertEqual(rules.romset_id("tz_92"), "pinmame:tz_92")

    def test_slug(self):
        self.assertEqual(rules.slug("Smith & Sons' Caf\u00e9: Part II"), "smith-and-sons-cafe-part-ii")
        self.assertEqual(rules.slug("  --Odd__Name--  "), "odd-name")

    def test_label_slug_keeps_inner_dots_only(self):
        self.assertEqual(rules.label_slug("1.2 LED Ghost Fix"), "1.2-led-ghost-fix")
        self.assertEqual(rules.label_slug("L-2 / S1.0"), "l-2-s1.0")
        self.assertEqual(rules.label_slug(".5 beta."), "5-beta")

    def test_split_long_name(self):
        self.assertEqual(rules.split_long_name("Kite Run (Deluxe) (1.0)"), ("Kite Run (Deluxe)", "1.0"))
        self.assertEqual(rules.split_long_name("Kite Run"), ("Kite Run", None))
        self.assertEqual(rules.split_long_name("(1.0)"), ("(1.0)", None))
        self.assertEqual(rules.split_long_name("Kite Run ()"), ("Kite Run", None))

    def test_canonical_title_and_article(self):
        self.assertEqual(rules.canonical_title("Kite Run, The"), "The Kite Run")
        self.assertEqual(rules.canonical_title("Kite Run"), "Kite Run")
        self.assertEqual(rules.without_article("The Kite Run"), "Kite Run")
        self.assertIsNone(rules.without_article("Kite Run"))

    def test_split_label(self):
        self.assertEqual(rules.split_label("2.1CH Coin Play"), ("2.1CH", "Coin Play"))
        self.assertEqual(rules.split_label("L-3"), ("L-3", None))
        self.assertEqual(rules.split_label(None), (None, None))

    def test_program_image_is_ordered(self):
        a = {"size": 16, "crc32": "00000001", "sha1": "1" * 40}
        b = {"size": 16, "crc32": "00000002", "sha1": "2" * 40}
        self.assertNotEqual(rules.program_image_id([a, b]), rules.program_image_id([b, a]))
        self.assertEqual(rules.program_image_id([a, b]), rules.program_image_id([dict(a), dict(b)]))
        self.assertIsNone(rules.program_image_id([a, {"size": 16, "crc32": None, "sha1": None}]))
        self.assertRegex(rules.program_image_id([a]), r"^pimg-[0-9a-f]{16}$")


class ReleaseClassTests(unittest.TestCase):
    def check(self, label, comment, expected_class, expected_confidence):
        decision = rules.classify_release(label, comment)
        self.assertEqual((decision["release_class"], decision["confidence"]), (expected_class, expected_confidence),
                         (label, comment, decision))
        return decision

    def test_bare_h_suffix_is_unknown(self):
        self.check("9.4H", "", "unknown", "none")
        self.check("L-5H", "L-5H", "unknown", "none")

    def test_home_only_from_comment_is_low(self):
        decision = self.check("9.4H", "9.4H - Home version", "home", "low")
        self.assertEqual(decision["basis"][0]["source"], "driver-comment")

    def test_led_ghost_fix_both_texts_is_medium(self):
        decision = self.check("1.1 LED Ghost Fix", "LED Ghost Fix", "community-modification", "medium")
        self.assertIn("led-ghost-fix", [b["rule"] for b in decision["basis"]])

    def test_prototype_and_competition_and_regional(self):
        self.check("0.9 Prototype", "", "prototype", "low")
        self.check("1.0 IFPA", "", "competition", "low")
        self.check("1.0 Tournament", "tournament edition", "competition", "medium")
        self.check("1.0 German", "German", "regional", "medium")
        self.check("1.0", "Export", "regional", "low")

    def test_mod_marker_is_case_sensitive(self):
        self.check("1.0 MOD", "", "community-modification", "low")
        self.check("1.0 mod", "", "unknown", "none")

    def test_precedence_keeps_tags(self):
        decision = self.check("0.9 Prototype LED Ghost Fix", "LED Ghost Fix prototype", "community-modification",
                              "medium")
        self.assertEqual(decision["release_tags"], ["prototype"])

    def test_weak_words_only_give_low(self):
        self.check("1.0 text patch", "patch", "community-modification", "low")
        self.check("1.0 fix", "fix", "community-modification", "low")
        self.check("1.0 Test Fixture", "", "unknown", "none")

    def test_no_production_rule(self):
        self.check("1.0 Production", "production", "unknown", "none")

    def test_origin(self):
        self.assertEqual(rules.origin_of("Williams", "unknown")[0], "official")
        self.assertEqual(rules.origin_of("Williams", "community-modification")[0], "community")
        self.assertEqual(rules.origin_of("Hobby Works", "unknown")[0], "community")
        self.assertEqual(rules.origin_of("", "unknown")[0], "unknown")

    def test_review_triggers(self):
        found = [t for t, _ in rules.review_triggers(["1.0 Coin Play", ""])]
        self.assertEqual(found, ["coin-play-variant"])


def layout(kind, dmd=(), identifier="syn_layout"):
    return {"identifier": identifier, "kind": kind, "dmd": [{"height": h, "width": w} for h, w in dmd]}


class ScopeTests(unittest.TestCase):
    def test_generation_policy(self):
        self.assertEqual(rules.generation_scope(["GEN_WPCFLIPTRON"]), ("qualify-first", "wpc-fliptronics"))
        self.assertEqual(rules.generation_scope(["GEN_WPCDMD"]), ("qualify-first", "wpc-dmd"))
        for flag, group in (("GEN_WPCDCS", "wpc-dcs"), ("GEN_WPCSECURITY", "wpc-security"),
                            ("GEN_WPC95DCS", "wpc95-dcs"), ("GEN_WPC95", "wpc95")):
            self.assertEqual(rules.generation_scope([flag]), ("tracked-separately", group))
        self.assertEqual(rules.generation_scope(["GEN_WPCALPHA_1"]), ("excluded", "wpc-alphanumeric"))
        self.assertEqual(rules.generation_scope(["GEN_WPCDMD", "GEN_WPC95"]), (None, None))
        self.assertEqual(rules.generation_scope([]), (None, None))
        self.assertEqual(rules.generation_scope(["GEN_SOMETHINGELSE"]), (None, None))

    def test_exclusion_reasons(self):
        dmd = layout("dmd", [(32, 128)])
        self.assertEqual(rules.exclusion_reasons(["GEN_WPCFLIPTRON"], dmd, "Kite Run (1.0)", "", "src/wpc/x.c"), [])
        alpha = rules.exclusion_reasons(["GEN_WPCALPHA_2"], layout("segment"), "Kite Run (1.0)", "", "src/wpc/x.c")
        self.assertEqual([r["rule"] for r in alpha], ["alphanumeric-generation", "no-dot-matrix"])
        tall = rules.exclusion_reasons(["GEN_WPC95"], layout("dmd", [(64, 128)]), "Kite Run (1.0)", "", "src/wpc/x.c")
        self.assertEqual([r["rule"] for r in tall], ["other-display-size"])
        fixture = rules.exclusion_reasons(["GEN_WPCDMD"], dmd, "Board Test Fixture (1)", "", "src/wpc/x.c")
        self.assertEqual([r["rule"] for r in fixture], ["test-fixture"])
        bowl = rules.exclusion_reasons(["GEN_WPCDMD"], dmd, "Kite Run (1.0)", "", "src/wpc/bowlgames.c")
        self.assertEqual([r["rule"] for r in bowl], ["non-pinball-file"])
        redemption = rules.exclusion_reasons(["GEN_WPC95"], dmd, "Kite Run (1.0)", "Redemption game", "src/wpc/x.c")
        self.assertEqual([r["rule"] for r in redemption], ["non-pinball-word"])

    def test_possible_non_pinball_is_only_a_flag(self):
        self.assertEqual(rules.possible_non_pinball(["Ticket Kite"]), "Ticket")
        self.assertIsNone(rules.possible_non_pinball(["Kite Run"]))

    def test_unresolved_layout_has_no_display_exclusion(self):
        self.assertEqual(rules.display_summary(None), (None, None, None))
        self.assertEqual(rules.exclusion_reasons(["GEN_WPCDMD"], None, "Kite Run (1.0)", "", "src/wpc/x.c"), [])
        self.assertEqual(rules.DISPLAY_UNRESOLVED, "unresolved")


class DateTests(unittest.TestCase):
    def test_month_year(self):
        self.assertEqual(rules.month_year("08/91"), "1991-08")
        self.assertEqual(rules.month_year("1/05"), "2005-01")
        self.assertEqual(rules.month_year("12/1994"), "1994-12")
        for text in ("??/??", "?05/96", "13/91", "", None, "1991"):
            self.assertIsNone(rules.month_year(text), text)

    def test_month_years_in_text(self):
        self.assertEqual(rules.month_years_in("Kite Run 4/91 - Lantern Bay 10/91*/"), ["1991-04", "1991-10"])
        self.assertEqual(rules.month_years_in("a 3/94/1 b 1/2/3"), [])


if __name__ == "__main__":
    unittest.main()
