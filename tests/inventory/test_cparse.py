"""Unit tests for the C macro reader, on original synthetic snippets."""
import unittest

from wpcmask.inventory import cparse


def texts(tokens):
    return [t.text for t in tokens]


def macro_table(source_text):
    source = cparse.SourceFile("syn/macros.h", source_text)
    table = {}
    for directive in source.directives:
        if directive.name == "define":
            macro = cparse.parse_define(directive, source.relpath)
            table[macro.name] = macro
    return table


class TokenizeTests(unittest.TestCase):
    def test_skips_whitespace_and_line_continuations(self):
        tokens = cparse.tokenize('ALPHA(1,\\\n "b") << 2')
        self.assertEqual(texts(tokens), ["ALPHA", "(", "1", ",", '"b"', ")", "<<", "2"])
        self.assertEqual([t.kind for t in tokens][:5], ["ident", "punct", "number", "punct", "string"])

    def test_positions_include_base(self):
        tokens = cparse.tokenize("x y", base=100)
        self.assertEqual([t.pos for t in tokens], [100, 102])


class SourceFileTests(unittest.TestCase):
    def test_comments_are_blanked_but_strings_kept(self):
        text = 'A("not // a comment") // real comment\nB /* block\ncomment */ C\n'
        source = cparse.SourceFile("syn/a.c", text)
        self.assertIn('"not // a comment"', source.code)
        self.assertNotIn("real comment", source.code)
        self.assertNotIn("block", source.code)
        self.assertEqual(len(source.code), len(text))
        self.assertTrue(source.in_comment(text.index("real")))
        self.assertFalse(source.in_comment(text.index("not")))
        self.assertEqual(source.line_of(text.index("C\n")), 3)
        self.assertEqual(source.ref(text.index("B")), "syn/a.c:2")

    def test_directives_with_continuations(self):
        text = "#define TWO(a, b) \\\n  a + b\nint x;\n"
        source = cparse.SourceFile("syn/b.h", text)
        self.assertEqual(len(source.directives), 1)
        directive = source.directives[0]
        self.assertEqual((directive.name, directive.line, directive.end_line), ("define", 1, 2))
        macro = cparse.parse_define(directive, source.relpath)
        self.assertEqual(macro.params, ["a", "b"])
        self.assertEqual(texts(macro.body), ["a", "+", "b"])
        self.assertNotIn("define", source.body)

    def test_disabled_branches(self):
        text = "#if 0\nA\n#else\nB\n#endif\n#if 1\nC\n#else\nD\n#endif\n#ifdef X\nE\n#endif\n"
        source = cparse.SourceFile("syn/c.c", text)
        self.assertTrue(source.disabled(2))
        self.assertFalse(source.disabled(4))
        self.assertFalse(source.disabled(7))
        self.assertTrue(source.disabled(9))
        self.assertFalse(source.disabled(12))
        self.assertEqual(source.conditions(12), ["ifdef X"])


class ExpandTests(unittest.TestCase):
    def test_object_and_function_like(self):
        table = macro_table("#define SIZE 0x40\n#define LOADX(n) LOADPRIM(n, SIZE)\n")
        out = cparse.expand(cparse.tokenize("LOADX(\"p.bin\")"), table, terminal=("LOADPRIM",))
        self.assertEqual(texts(out), ["LOADPRIM", "(", '"p.bin"', ",", "0x40", ")"])
        self.assertEqual(out[0].chain, ("LOADX",))
        self.assertEqual(out[4].chain, ("LOADX", "SIZE"))

    def test_paste_and_stringize(self):
        table = macro_table("#define JOIN(a, b) a##_##b\n#define STR(x) #x\n")
        self.assertEqual(texts(cparse.expand(cparse.tokenize("JOIN(kite, 12)"), table)), ["kite_12"])
        self.assertEqual(texts(cparse.expand(cparse.tokenize("STR(a + b)"), table)), ['"a + b"'])

    def test_variadic(self):
        table = macro_table("#define ALL(first, ...) WRAP(first; __VA_ARGS__)\n")
        out = cparse.expand(cparse.tokenize("ALL(1, 2, 3)"), table)
        self.assertEqual(texts(out), ["WRAP", "(", "1", ";", "2", ",", "3", ")"])

    def test_self_reference_stops(self):
        table = macro_table("#define LOOP LOOP + 1\n")
        self.assertEqual(texts(cparse.expand(cparse.tokenize("LOOP"), table)), ["LOOP", "+", "1"])

    def test_terminal_names_are_not_expanded(self):
        table = macro_table("#define REGION(a) nope\n")
        out = cparse.expand(cparse.tokenize("REGION(1)"), table, terminal=("REGION",))
        self.assertEqual(texts(out), ["REGION", "(", "1", ")"])

    def test_function_like_name_without_call_is_left(self):
        table = macro_table("#define F(a) a\n")
        self.assertEqual(texts(cparse.expand(cparse.tokenize("F + 1"), table)), ["F", "+", "1"])


class HelperTests(unittest.TestCase):
    def test_collect_call_nested(self):
        tokens = cparse.tokenize("(a, (b, c), d) tail")
        args, after = cparse.collect_call(tokens, 0)
        self.assertEqual([texts(a) for a in args], [["a"], ["(", "b", ",", "c", ")"], ["d"]])
        self.assertEqual(tokens[after].text, "tail")
        self.assertEqual(cparse.collect_call(cparse.tokenize("()"), 0)[0], [])
        self.assertIsNone(cparse.collect_call(cparse.tokenize("(a, b"), 0)[0])

    def test_evaluate_int(self):
        def ev(text):
            return cparse.evaluate_int(cparse.tokenize(text))
        self.assertEqual(ev("0x400 + 0x20"), 0x420)
        self.assertEqual(ev("1 << 4 | 1"), 17)
        self.assertEqual(ev("(2 + 3) * 4"), 20)
        self.assertEqual(ev("16UL"), 16)
        self.assertIsNone(ev("SIZE + 1"))
        self.assertIsNone(ev("1 +"))

    def test_strings(self):
        self.assertEqual(cparse.string_value(cparse.tokenize('"ab" "cd"')), "abcd")
        self.assertEqual(cparse.decode_string('"a\\"b"'), 'a"b')
        self.assertIsNone(cparse.string_value(cparse.tokenize("name")))


if __name__ == "__main__":
    unittest.main()
