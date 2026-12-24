"""Extract WPC facts from a PinMAME source snapshot.

The extractor reads only the snapshot directory it is given. It returns plain Python data
(dictionaries, lists, strings and integers) with ``file:line`` references relative to the
snapshot root. Interpretation (titles, revisions, scope, release classes) happens in
:mod:`wpcmask.inventory.model`.

Everything that cannot be parsed, or that looks unusual, is reported as an *issue* with a
reference and a reason. Nothing is dropped silently.
"""
import hashlib
import os
import re

from . import cparse, rules

WPC_DIR = "src/wpc"
GEN_HEADER = WPC_DIR + "/gen.h"
CORE_HEADER = WPC_DIR + "/core.h"
WPC_HEADER = WPC_DIR + "/wpc.h"
WPC_SOURCE = WPC_DIR + "/wpc.c"
DRIVER_LIST = WPC_DIR + "/driver.c"

ROMSTART_NAMES = ("WPC_ROMSTART", "WPC_ROMSTARTNV")
ROMEND_NAMES = ("WPC_ROMEND", "ROM_END")
DEF_MACROS = ("CORE_GAMEDEF", "CORE_CLONEDEF", "CORE_GAMEDEFNV", "CORE_CLONEDEFNV")
DEF_PARAM_ROLES = {
    "name": "name",
    "ver": "ver",
    "clonever": "parent_ver",
    "cl": "parent_set",
    "longname": "long_name",
    "year": "year",
    "manuf": "manufacturer",
    "machine": "machine",
    "flag": "flags",
}
REGION_OPS = ("ROM_REGION", "NORMALREGION", "NORMALREGIONE", "SOUNDREGION", "SOUNDREGIONE")
LOAD_OPS = ("ROM_LOAD", "ROM_LOAD16_BYTE", "ROM_LOAD16_WORD", "ROM_LOAD16_WORD_SWAP",
            "ROM_LOAD_NIB_HIGH", "ROM_LOAD_NIB_LOW", "ROM_LOAD_OPTIONAL")
TAIL_OPS = ("ROM_RELOAD", "ROM_CONTINUE")
NOTE_OPS = ("ROM_FILL", "ROM_COPY")
HASH_WORDS = ("CRC", "SHA1", "NO_DUMP", "BAD_DUMP")
TERMINAL = frozenset(REGION_OPS + LOAD_OPS + TAIL_OPS + NOTE_OPS + HASH_WORDS + ROMSTART_NAMES + ROMEND_NAMES)
STRUCTURAL_WORDS = frozenset(ROMSTART_NAMES + ROMEND_NAMES + DEF_MACROS + ("core_tGameData", "core_gameData"))
OCCURRENCE_RE = re.compile(r"\bWPC_ROMSTART(?:NV)?\b")
HEX8_RE = re.compile(r"^[0-9a-fA-F]{8}$")
HEX40_RE = re.compile(r"^[0-9a-fA-F]{40}$")


class SourceError(Exception):
    """The snapshot does not have the structure the extractor relies on."""


class Loader(object):
    """Read-only access to a snapshot directory, recording a digest of every file read."""

    def __init__(self, root):
        self.root = root
        self._sources = {}
        self.read = {}

    def path(self, relpath):
        return os.path.join(self.root, *relpath.split("/"))

    def exists(self, relpath):
        return os.path.isfile(self.path(relpath))

    def raw(self, relpath, role="scanned"):
        with open(self.path(relpath), "rb") as handle:
            data = handle.read()
        entry = self.read.setdefault(relpath, {"sha256": hashlib.sha256(data).hexdigest(), "roles": set()})
        entry["roles"].add(role)
        return data

    def text(self, relpath, role="parsed"):
        data = self.raw(relpath, role)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1")

    def source(self, relpath):
        if relpath not in self._sources:
            self._sources[relpath] = cparse.SourceFile(relpath, self.text(relpath, "parsed"))
        else:
            self.read[relpath]["roles"].add("parsed")
        return self._sources[relpath]

    def list_files(self, subdir):
        base = self.path(subdir)
        found = []
        for directory, subdirs, files in os.walk(base):
            subdirs[:] = sorted(d for d in subdirs if not d.startswith("."))
            for name in sorted(files):
                if name.startswith("."):
                    continue
                full = os.path.join(directory, name)
                if os.path.islink(full):
                    continue
                rel = os.path.relpath(full, self.root).replace(os.sep, "/")
                found.append(rel)
        return sorted(found)


class Issues(object):
    """Collects parse exceptions with references; the build turns them into exceptions.json."""

    def __init__(self):
        self.items = []

    def add(self, ref, kind, reason, **facts):
        item = {"ref": ref, "kind": kind, "reason": reason}
        if facts:
            item["facts"] = facts
        self.items.append(item)


# -- small token helpers ---------------------------------------------------------------------

def _compact(tokens):
    return "".join(t.text for t in tokens)


def _idents(tokens):
    return [t.text for t in tokens if t.kind == "ident"]


def parse_hash(tokens):
    """Parse ``CRC(x) SHA1(y)`` style digest arguments. Returns a dict."""
    result = {"crc32": None, "sha1": None, "flags": []}
    position = 0
    while position < len(tokens):
        token = tokens[position]
        if token.kind == "ident" and token.text in ("CRC", "SHA1"):
            args, after = cparse.collect_call(tokens, position + 1)
            if args is None or len(args) != 1:
                result["flags"].append("malformed-" + token.text.lower())
                position += 1
                continue
            value = _compact(args[0])
            if token.text == "CRC" and HEX8_RE.match(value):
                result["crc32"] = value.lower()
            elif token.text == "SHA1" and HEX40_RE.match(value):
                result["sha1"] = value.lower()
            else:
                result["flags"].append("malformed-" + token.text.lower())
            position = after
            continue
        if token.kind == "ident" and token.text in ("NO_DUMP", "BAD_DUMP"):
            result["flags"].append(token.text.lower().replace("_", "-"))
        elif token.kind == "ident":
            result["flags"].append("unknown-" + token.text)
        position += 1
    return result


def chip_status(digest):
    if "no-dump" in digest["flags"]:
        return "no-dump"
    if "bad-dump" in digest["flags"]:
        return "bad-dump"
    if digest["crc32"] and digest["sha1"]:
        return "good"
    return "incomplete"


# -- global headers ---------------------------------------------------------------------------

def _comment_dates(line_text):
    """Month/year dates in the comment of a ``#define`` line, as 'YYYY-MM', in order."""
    positions = [i for i in (line_text.find("/*"), line_text.find("//")) if i >= 0]
    if not positions:
        return []
    return rules.month_years_in(line_text[min(positions):])


def parse_generations(loader):
    """GEN_ flag values from gen.h: name -> {value, line, alias_of}."""
    if not loader.exists(GEN_HEADER):
        raise SourceError("missing %s" % GEN_HEADER)
    source = loader.source(GEN_HEADER)
    flags = {}
    pending_alias = {}
    for directive in source.directives:
        if directive.name != "define":
            continue
        macro = cparse.parse_define(directive, source.relpath)
        if macro is None or not macro.name.startswith("GEN_") or macro.params is not None:
            continue
        body = macro.body
        texts = [t.text for t in body]
        if len(body) == 4 and texts[0] == "U64" and texts[1] == "(" and texts[3] == ")":
            value = cparse.evaluate_int([body[2]])
            if value is not None:
                flags[macro.name] = {"value": value, "line": directive.line, "alias_of": None,
                                     "comment_dates": _comment_dates(source.line_text(directive.line))}
                continue
        if len(body) == 1 and body[0].kind == "ident" and body[0].text.startswith("GEN_"):
            pending_alias[macro.name] = (body[0].text, directive.line)
            continue
    for name, (target, line) in sorted(pending_alias.items()):
        if target in flags:
            flags[name] = {"value": flags[target]["value"], "line": line, "alias_of": target, "comment_dates": []}
    if "GEN_ALLWPC" not in flags:
        raise SourceError("gen.h does not define GEN_ALLWPC")
    return flags


def wpc_generation_names(flags):
    mask = flags["GEN_ALLWPC"]["value"]
    names = []
    for name, info in flags.items():
        if name == "GEN_ALLWPC" or info["alias_of"]:
            continue
        value = info["value"]
        if value and (value & ~mask) == 0:
            names.append(name)
    return sorted(names, key=lambda n: (flags[n]["value"], n))


def parse_def_signatures(loader):
    """Parameter roles of the game-definition macros, read from core.h."""
    if not loader.exists(CORE_HEADER):
        raise SourceError("missing %s" % CORE_HEADER)
    source = loader.source(CORE_HEADER)
    signatures = {}
    for directive in source.directives:
        if directive.name != "define":
            continue
        macro = cparse.parse_define(directive, source.relpath)
        if macro is None or macro.name not in DEF_MACROS:
            continue
        roles = []
        for param in macro.params or []:
            if param not in DEF_PARAM_ROLES:
                raise SourceError("unexpected parameter %r in %s (%s)" % (param, macro.name, source.ref(directive.offset)))
            roles.append(DEF_PARAM_ROLES[param])
        signatures[macro.name] = {"roles": roles, "ref": source.ref(directive.offset)}
    missing = [name for name in DEF_MACROS if name not in signatures]
    if missing:
        raise SourceError("core.h lacks %s" % ", ".join(missing))
    return signatures


# -- per-file structure -----------------------------------------------------------------------

def structural_tokens(source, environment):
    """Body tokens with file-local structural helper macros expanded.

    A *structural* macro is a macro defined in this file whose body mentions ROM blocks,
    game definitions or game data (for example a helper that declares game data and an init
    function). Other macros are left alone here.
    """
    local = {}
    for directive in source.directives:
        if directive.name == "define" and not source.disabled(directive.line):
            macro = cparse.parse_define(directive, source.relpath)
            if macro is not None and macro.params is not None:
                if any(t.text in STRUCTURAL_WORDS or t.text.startswith("init_") for t in macro.body):
                    local[macro.name] = macro
    tokens = source.tokens()
    if not local:
        return tokens, {}
    return cparse.expand(tokens, local, terminal=TERMINAL), local


def _brace_block(tokens, start):
    """Given ``tokens[start] == '{'``, return the index just after the matching '}'."""
    depth = 0
    position = start
    while position < len(tokens):
        text = tokens[position].text
        if text == "{" and tokens[position].kind == "punct":
            depth += 1
        elif text == "}" and tokens[position].kind == "punct":
            depth -= 1
            if depth == 0:
                return position + 1
        position += 1
    return None


def _split_top(tokens):
    """Split the contents of a brace initialiser at top-level commas."""
    parts = [[]]
    depth = 0
    for token in tokens:
        if token.kind == "punct" and token.text in ("{", "("):
            depth += 1
        elif token.kind == "punct" and token.text in ("}", ")"):
            depth -= 1
        if token.kind == "punct" and token.text == "," and depth == 0:
            parts.append([])
            continue
        parts[-1].append(token)
    return parts


def find_game_data(source, tokens):
    """``core_tGameData NAME = { GEN, LAYOUT, ... }`` definitions in a file."""
    found = {}
    for index, token in enumerate(tokens):
        if token.kind != "ident" or token.text != "core_tGameData":
            continue
        if index + 3 >= len(tokens):
            continue
        name, equals, brace = tokens[index + 1], tokens[index + 2], tokens[index + 3]
        if name.kind != "ident" or equals.text != "=" or brace.text != "{":
            continue
        end = _brace_block(tokens, index + 3)
        if end is None:
            continue
        parts = _split_top(tokens[index + 4:end - 1])
        gen_tokens = parts[0] if parts else []
        layout_tokens = parts[1] if len(parts) > 1 else []
        gens = [t for t in _idents(gen_tokens)]
        layout = _idents(layout_tokens)
        found[name.text] = {
            "identifier": name.text,
            "generation_flags": sorted(set(g for g in gens if g.startswith("GEN_"))),
            "generation_other": sorted(set(g for g in gens if not g.startswith("GEN_"))),
            "layout": layout[0] if len(layout) == 1 else None,
            "layout_raw": _compact(layout_tokens),
            "ref": source.ref(name.pos),
        }
    return found


def find_layouts(source, tokens):
    """``core_tLCDLayout NAME[] = {{top,left,start,length,type,...},...}`` arrays."""
    found = {}
    for index, token in enumerate(tokens):
        is_typedef = token.kind == "ident" and token.text == "core_tLCDLayout"
        is_struct = (token.kind == "ident" and token.text == "core_dispLayout"
                     and index > 0 and tokens[index - 1].text == "struct")
        if not (is_typedef or is_struct):
            continue
        if index + 5 >= len(tokens):
            continue
        name = tokens[index + 1]
        if name.kind != "ident":
            continue
        if not (tokens[index + 2].text == "[" and tokens[index + 3].text == "]"
                and tokens[index + 4].text == "=" and tokens[index + 5].text == "{"):
            continue
        end = _brace_block(tokens, index + 5)
        if end is None:
            continue
        entries = []
        for part in _split_top(tokens[index + 6:end - 1]):
            if not part or part[0].text != "{":
                continue
            fields = _split_top(part[1:-1])
            numbers = [cparse.evaluate_int(f) for f in fields[:4]]
            types = _idents(fields[4]) if len(fields) > 4 else []
            if all(n == 0 for n in numbers if n is not None) and not types:
                continue
            entries.append({"numbers": numbers, "types": types})
        dmd = []
        segments = 0
        other = []
        for entry in entries:
            if "CORE_DMD" in entry["types"]:
                top, left, start, length = (entry["numbers"] + [None] * 4)[:4]
                dmd.append({"height": start, "width": length})
            elif any(t.startswith("CORE_SEG") for t in entry["types"]):
                segments += 1
            else:
                other.append("|".join(entry["types"]) or "unknown")
        kind = "dmd" if dmd else ("segment" if segments else "unknown")
        found[name.text] = {
            "identifier": name.text,
            "kind": kind,
            "dmd": dmd,
            "segment_entries": segments,
            "other_entries": sorted(other),
            "ref": source.ref(name.pos),
        }
    return found


_SEL_DIRECT = re.compile(r"core_gameData = & (\w+) ;")
_SEL_NAME_TERNARY = re.compile(
    r"core_gameData = strncasecmp \( Machine -> gamedrv -> name , (\"[^\"]*\") , (\d+) \) \? & (\w+) : & (\w+) ;")
_SEL_NAME_IF = re.compile(
    r"if \( strncasecmp \( Machine -> gamedrv -> name , (\"[^\"]*\") , (\d+) \) \) \{ core_gameData = & (\w+) ; \} "
    r"else \{ core_gameData = & (\w+) ; \}")
_SEL_YEAR_TERNARY = re.compile(
    r"core_gameData = Machine -> gamedrv -> year \[ 0 \] == '(.)' \? & (\w+) : & (\w+) ;")
_SEL_ANY = re.compile(r"& (\w+)")


def find_init_functions(source, tokens):
    """``init_X(void) { ... core_gameData = ... }`` definitions and how they select data."""
    found = {}
    for index, token in enumerate(tokens):
        if token.kind != "ident" or not token.text.startswith("init_"):
            continue
        if index + 1 >= len(tokens) or tokens[index + 1].text != "(":
            continue
        args, after = cparse.collect_call(tokens, index + 1)
        if args is None or after >= len(tokens) or tokens[after].text != "{":
            continue
        end = _brace_block(tokens, after)
        if end is None:
            continue
        body = tokens[after + 1:end - 1]
        text = " ".join(t.text for t in body)
        if "core_gameData" not in text:
            continue
        selection = None
        match = _SEL_NAME_TERNARY.search(text)
        if match:
            selection = {"kind": "name-prefix", "prefix": cparse.decode_string(match.group(1)),
                         "length": int(match.group(2)), "if_different": match.group(3),
                         "if_same": match.group(4)}
        if selection is None:
            match = _SEL_NAME_IF.search(text)
            if match:
                selection = {"kind": "name-prefix", "prefix": cparse.decode_string(match.group(1)),
                             "length": int(match.group(2)), "if_different": match.group(3),
                             "if_same": match.group(4)}
        if selection is None:
            match = _SEL_YEAR_TERNARY.search(text)
            if match:
                selection = {"kind": "year-first-char", "char": match.group(1),
                             "if_same": match.group(2), "if_different": match.group(3)}
        if selection is None:
            direct = _SEL_DIRECT.findall(text)
            if len(direct) == 1 and text.count("core_gameData =") == 1:
                selection = {"kind": "direct", "data": direct[0]}
        if selection is None:
            refs = []
            for part in text.split("core_gameData =")[1:]:
                refs.extend(_SEL_ANY.findall(part.split(";")[0]))
            selection = {"kind": "unresolved", "candidates": sorted(set(refs))}
        found[token.text] = {"function": token.text, "selection": selection, "ref": source.ref(token.pos)}
    return found


def find_init_aliases(source):
    aliases = {}
    for directive in source.directives:
        if directive.name != "define" or source.disabled(directive.line):
            continue
        macro = cparse.parse_define(directive, source.relpath)
        if macro is None or macro.params is not None or not macro.name.startswith("init_"):
            continue
        if len(macro.body) == 1 and macro.body[0].text.startswith("init_"):
            aliases[macro.name] = {"target": macro.body[0].text, "ref": source.ref(directive.offset)}
    return aliases


def find_game_defs(source, tokens, signatures, issues):
    """CORE_GAMEDEF / CORE_CLONEDEF / ...NV invocations."""
    found = []
    for index, token in enumerate(tokens):
        if token.kind != "ident":
            continue
        is_def = token.text in DEF_MACROS
        looks_like_def = re.match(r"^CORE_\w*DEF\w*$", token.text) is not None
        if not (is_def or looks_like_def):
            continue
        if index + 1 >= len(tokens) or tokens[index + 1].text != "(":
            continue
        ref = source.ref(token.pos)
        if not is_def:
            issues.add(ref, "unknown-definition-macro",
                       "game definition macro not handled by the inventory", macro=token.text)
            continue
        if source.disabled(source.line_of(token.pos)):
            issues.add(ref, "disabled-game-definition", "game definition inside a disabled preprocessor branch",
                       macro=token.text)
            continue
        args, after = cparse.collect_call(tokens, index + 1)
        roles = signatures[token.text]["roles"]
        if args is None or len(args) != len(roles):
            issues.add(ref, "unparsed-game-definition", "argument count does not match core.h", macro=token.text)
            continue
        values = {}
        for role, arg in zip(roles, args):
            values[role] = arg
        name = _compact(values["name"])
        if "ver" in values:
            set_name = name + "_" + _compact(values["ver"])
        else:
            set_name = name
        parent = None
        if "parent_ver" in values:
            parent = name + "_" + _compact(values["parent_ver"])
        elif "parent_set" in values:
            parent_text = _compact(values["parent_set"])
            parent = None if parent_text in ("0", "") else parent_text
        long_name = cparse.string_value(values["long_name"])
        manufacturer = cparse.string_value(values["manufacturer"])
        if long_name is None or manufacturer is None:
            issues.add(ref, "unparsed-game-definition", "long name or manufacturer is not a string literal",
                       set=set_name)
            continue
        year_raw = _compact(values["year"])
        found.append({
            "set": set_name,
            "prefix": name,
            "macro": token.text,
            "parent": parent,
            "long_name": long_name,
            "year_raw": year_raw,
            "year": int(year_raw) if re.match(r"^\d{4}$", year_raw) else None,
            "manufacturer": manufacturer,
            "machine": _compact(values["machine"]),
            "flags": _compact(values["flags"]),
            "init": "init_" + name,
            "file": source.relpath,
            "ref": ref,
            "offset": token.pos,
            "via": list(token.chain),
        })
    return found


def _region_text(tokens):
    return _compact(tokens)


def _parse_rom_block(source, start_token, call_args, body_tokens, table, program_region_text, issues):
    """Turn a WPC ROM block into program and supporting chip lists."""
    ref = source.ref(start_token.pos)
    if start_token.text == "WPC_ROMSTART":
        if len(call_args) != 5:
            return None, "WPC_ROMSTART does not have 5 arguments"
        name_arg, ver_arg, file_arg, size_arg, hash_arg = call_args
        set_name = _compact(name_arg) + "_" + _compact(ver_arg)
        prefix = _compact(name_arg)
    else:
        if len(call_args) != 4:
            return None, "WPC_ROMSTARTNV does not have 4 arguments"
        name_arg, file_arg, size_arg, hash_arg = call_args
        set_name = _compact(name_arg)
        prefix = set_name
    if not re.match(r"^[A-Za-z0-9_]+$", set_name):
        return None, "set name is not a plain identifier"
    file_name = cparse.string_value(file_arg)
    size = cparse.evaluate_int(size_arg)
    digest = parse_hash(hash_arg)
    if file_name is None or size is None:
        return None, "program chip name or size could not be read"
    program = [{
        "index": 0,
        "name": file_name,
        "size": size,
        "offset": 0,
        "crc32": digest["crc32"],
        "sha1": digest["sha1"],
        "status": chip_status(digest),
        "op": start_token.text,
        "region": program_region_text,
        "via": list(start_token.chain),
        "line": source.line_of(start_token.pos),
    }]
    supporting = []
    notes = []
    try:
        expanded = cparse.expand(body_tokens, table, terminal=TERMINAL)
    except cparse.ExpansionLimit as exc:
        return None, str(exc)
    region = {"op": start_token.text, "region": program_region_text, "role": "program"}
    last = program[0]
    position = 0
    while position < len(expanded):
        token = expanded[position]
        if token.kind == "ident" and position + 1 < len(expanded) and expanded[position + 1].text == "(":
            args, after = cparse.collect_call(expanded, position + 1)
            if args is None:
                issues.add(source.ref(token.pos), "unparsed-rom-construct", "unbalanced parentheses in ROM block",
                           set=set_name, op=token.text)
                break
            op = token.text
            line = source.line_of(token.pos)
            if op in REGION_OPS:
                region_tokens = args[1] if len(args) > 1 else []
                text = _region_text(region_tokens)
                flags = _idents(args[2]) if op == "ROM_REGION" and len(args) > 2 else []
                if op.startswith("SOUNDREGION") or "ROMREGION_SOUNDONLY" in flags:
                    role = "sound"
                elif text == program_region_text:
                    role = "program"
                else:
                    role = "other"
                region = {"op": op, "region": text, "role": role}
            elif op in LOAD_OPS:
                if len(args) < 4:
                    issues.add(source.ref(token.pos), "unparsed-rom-construct", "ROM load with too few arguments",
                               set=set_name, op=op)
                else:
                    chip_digest = parse_hash(args[3])
                    chip = {
                        "name": cparse.string_value(args[0]),
                        "offset": cparse.evaluate_int(args[1]),
                        "size": cparse.evaluate_int(args[2]),
                        "crc32": chip_digest["crc32"],
                        "sha1": chip_digest["sha1"],
                        "status": chip_status(chip_digest),
                        "op": op,
                        "region": region["region"],
                        "via": list(token.chain),
                        "line": line,
                    }
                    if chip["name"] is None or chip["size"] is None:
                        issues.add(source.ref(token.pos), "unparsed-rom-construct",
                                   "ROM load name or size could not be read", set=set_name, op=op)
                    if region["role"] == "program":
                        chip["index"] = len(program)
                        program.append(chip)
                    else:
                        chip["role"] = region["role"]
                        supporting.append(chip)
                        if region["role"] == "other":
                            issues.add(source.ref(token.pos), "unclassified-chip-region",
                                       "chip loaded into a region that is neither program nor sound",
                                       set=set_name, region=region["region"])
                    last = chip
            elif op in TAIL_OPS:
                values = [cparse.evaluate_int(a) for a in args]
                key = "reloads" if op == "ROM_RELOAD" else "continues"
                last.setdefault(key, []).append(values)
            elif op in NOTE_OPS:
                notes.append({"op": op, "line": line})
            else:
                issues.add(source.ref(token.pos), "unparsed-rom-construct",
                           "unrecognised operation inside a ROM block", set=set_name, op=op)
            position = after
            continue
        issues.add(source.ref(token.pos), "unparsed-rom-construct", "unexpected token inside a ROM block",
                   set=set_name, token=token.text if token.kind == "ident" else token.kind)
        position += 1
    macro_refs = {}
    for chip in program + supporting:
        for name in chip.get("via", []):
            macro = table.get(name)
            if macro is not None:
                macro_refs[name] = "%s:%d" % (macro.relpath, macro.line)
    return {
        "set": set_name,
        "prefix": prefix,
        "macro": start_token.text,
        "macro_refs": macro_refs,
        "file": source.relpath,
        "offset": start_token.pos,
        "ref": ref,
        "line": source.line_of(start_token.pos),
        "via": list(start_token.chain),
        "program_chips": program,
        "supporting_chips": supporting,
        "notes": notes,
    }, None


def find_rom_blocks(source, tokens, environment, issues):
    """All WPC ROM blocks in a file's (structurally expanded) body tokens."""
    events = environment.events(source)
    blocks = []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        if not (token.kind == "ident" and token.text in ROMSTART_NAMES):
            position += 1
            continue
        line = source.line_of(token.pos)
        ref = source.ref(token.pos)
        args, after = cparse.collect_call(tokens, position + 1)
        if args is None:
            blocks.append({"ref": ref, "file": source.relpath, "offset": token.pos, "line": line, "error": "no argument list", "via": list(token.chain)})
            position += 1
            continue
        end = after
        terminated = False
        while end < len(tokens):
            text = tokens[end].text
            if tokens[end].kind == "ident" and text in ROMEND_NAMES:
                terminated = True
                break
            if tokens[end].kind == "ident" and text in ROMSTART_NAMES:
                break
            end += 1
        if not args:
            blocks.append({"ref": ref, "file": source.relpath, "offset": token.pos, "line": line, "error": "template placeholder without arguments",
                           "via": list(token.chain)})
            position = end + 1 if terminated else end
            continue
        if source.disabled(line):
            blocks.append({"ref": ref, "file": source.relpath, "offset": token.pos, "line": line, "error": "inside a disabled preprocessor branch",
                           "via": list(token.chain)})
            position = end + 1 if terminated else end
            continue
        if not terminated:
            blocks.append({"ref": ref, "file": source.relpath, "offset": token.pos, "line": line, "error": "ROM block has no end marker",
                           "via": list(token.chain)})
            position = end
            continue
        table = environment.table_at(source, token.pos, events)
        region_tokens = cparse.expand([cparse.Token("ident", "WPC_ROMREGION", token.pos)], table,
                                      terminal=TERMINAL)
        program_region = _region_text(region_tokens)
        block, error = _parse_rom_block(source, token, args, tokens[after:end], table, program_region, issues)
        if error:
            blocks.append({"ref": ref, "file": source.relpath, "offset": token.pos, "line": line, "error": error, "via": list(token.chain)})
        else:
            conditions = [c for c in source.conditions(line)]
            if conditions:
                block["conditions"] = conditions
            blocks.append(block)
        position = end + 1
    return blocks


def parse_commented_romstart(source, offset):
    """Read the facts of a ROM definition that only exists inside a comment."""
    span = source.comment_containing(offset)
    end = span[1] if span else len(source.text)
    tokens = cparse.tokenize(source.text[offset:end], offset)
    if len(tokens) < 2 or tokens[1].text != "(":
        return None
    args, _ = cparse.collect_call(tokens, 1)
    if not args:
        return None
    if tokens[0].text == "WPC_ROMSTART" and len(args) == 5:
        set_name = _compact(args[0]) + "_" + _compact(args[1])
        file_arg, size_arg, hash_arg = args[2], args[3], args[4]
    elif tokens[0].text == "WPC_ROMSTARTNV" and len(args) == 4:
        set_name = _compact(args[0])
        file_arg, size_arg, hash_arg = args[1], args[2], args[3]
    else:
        return None
    digest = parse_hash(hash_arg)
    return {
        "set": set_name,
        "program_chip": {
            "name": cparse.string_value(file_arg),
            "size": cparse.evaluate_int(size_arg),
            "crc32": digest["crc32"],
            "sha1": digest["sha1"],
            "status": chip_status(digest),
        },
    }


# -- driver.c ---------------------------------------------------------------------------------

_DRIVER_RE = re.compile(r"^(\s*)(//\s*)?(DRIVERNV|DRIVER)\s*\(([^)]*)\)(.*)$")
_COMMENT_FIELDS_RE = re.compile(
    r"^\s*(?:(?P<model>[A-Za-z0-9]+-[A-Za-z0-9?]+)\s*:)?\s*(?P<rest>.*)$")
_DATE_RE = re.compile(r"^(?P<date>\??[0-9?]{1,2}/[0-9?]{2,4})(?:\s+(?P<letter>[A-Z])(?=\s))?\s*(?P<rest>.*)$")
_MODEL_LINE_RE = re.compile(r"^\s*//\s*(?P<model>WPC-[A-Za-z0-9?]+)\s*:\s*(?P<rest>.*)$")


def parse_driver_comment(comment):
    """Split a driver.c trailing comment into model number, date, manufacturer letter, text."""
    fields = {"model_number": None, "date": None, "manufacturer_letter": None, "text": ""}
    if comment is None:
        return fields
    match = _COMMENT_FIELDS_RE.match(comment)
    rest = comment
    if match:
        fields["model_number"] = match.group("model")
        rest = match.group("rest")
    date = _DATE_RE.match(rest.strip())
    if date:
        fields["date"] = date.group("date")
        fields["manufacturer_letter"] = date.group("letter")
        rest = date.group("rest")
    fields["text"] = rest.strip()
    return fields


def parse_driver_list(loader):
    """Registrations in driver.c, active and commented out, plus model-number-only lines."""
    if not loader.exists(DRIVER_LIST):
        raise SourceError("missing %s" % DRIVER_LIST)
    source = loader.source(DRIVER_LIST)
    entries = []
    model_lines = []
    for number in range(1, len(source.line_starts) + 1):
        text = source.line_text(number)
        match = _DRIVER_RE.match(text)
        if match:
            commented = match.group(2) is not None
            macro = match.group(3)
            args = [a.strip() for a in match.group(4).split(",")]
            if macro == "DRIVER" and len(args) == 2:
                set_name = args[0] + "_" + args[1]
                prefix = args[0]
            elif macro == "DRIVERNV" and len(args) == 1:
                set_name = args[0]
                prefix = None
            else:
                continue
            tail = match.group(5)
            comment = None
            comment_index = tail.find("//")
            if comment_index >= 0:
                comment = tail[comment_index + 2:]
            elif commented:
                comment = tail
            entry = {
                "set": set_name,
                "prefix": prefix,
                "macro": macro,
                "active": (not commented) and not source.disabled(number),
                "commented_out": commented,
                "conditions": source.conditions(number),
                "line": number,
                "ref": "%s:%d" % (DRIVER_LIST, number),
            }
            entry.update(parse_driver_comment(comment))
            entries.append(entry)
            continue
        model = _MODEL_LINE_RE.match(text)
        if model and "DRIVER" not in text:
            fields = parse_driver_comment(model.group("model") + ": " + model.group("rest"))
            fields["line"] = number
            fields["ref"] = "%s:%d" % (DRIVER_LIST, number)
            model_lines.append(fields)
    return entries, model_lines


# -- whole-snapshot scan ----------------------------------------------------------------------

def scan_occurrences(loader):
    """Every textual WPC_ROMSTART / WPC_ROMSTARTNV occurrence under src/wpc."""
    occurrences = []
    for relpath in loader.list_files(WPC_DIR):
        data = loader.raw(relpath, "scanned")
        if b"WPC_ROMSTART" not in data:
            continue
        source = loader.source(relpath)
        for match in OCCURRENCE_RE.finditer(source.text):
            line = source.line_of(match.start())
            column = match.start() - source.line_starts[line - 1] + 1
            occurrences.append({
                "file": relpath,
                "line": line,
                "column": column,
                "offset": match.start(),
                "macro": match.group(0),
                "in_comment": source.in_comment(match.start()),
            })
    return occurrences


def candidate_files(loader, occurrences):
    """Files that hold WPC ROM blocks or WPC game data."""
    files = set(o["file"] for o in occurrences)
    for relpath in loader.list_files(WPC_DIR):
        if not relpath.endswith((".c", ".h", ".cpp")):
            continue
        data = loader.raw(relpath, "scanned")
        if b"core_tGameData" in data and b"GEN_WPC" in data:
            files.add(relpath)
    return sorted(files)


_DEF_SET_RE = re.compile(r"\bCORE_(GAME|CLONE)DEF(NV)?\s*\(\s*(\w+)\s*(?:,\s*(\w+))?")


def all_definition_sets(loader):
    """Set names of every CORE_*DEF game definition under src/wpc (any platform), comments excluded."""
    names = set()
    for relpath in loader.list_files(WPC_DIR):
        if not relpath.endswith((".c", ".cpp", ".h")):
            continue
        data = loader.raw(relpath, "scanned")
        if b"CORE_GAMEDEF" not in data and b"CORE_CLONEDEF" not in data:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        code = cparse.SourceFile(relpath, text).code
        for match in _DEF_SET_RE.finditer(code):
            if match.group(2):
                names.add(match.group(3))
            elif match.group(4):
                names.add(match.group(3) + "_" + match.group(4))
    return names


def platform_files(loader):
    """Source files under src/wpc that define games, with whether they hold WPC ROM blocks."""
    result = []
    for relpath in loader.list_files(WPC_DIR):
        if not relpath.endswith(".c"):
            continue
        data = loader.raw(relpath, "scanned")
        defines_games = (b"CORE_GAMEDEF" in data or b"CORE_CLONEDEF" in data or b"GAMEX(" in data)
        if not defines_games:
            continue
        result.append({"file": relpath, "has_wpc_rom_blocks": b"WPC_ROMSTART" in data})
    return result


def extract(root):
    """Read a snapshot and return every fact the catalogue builder needs."""
    loader = Loader(root)
    issues = Issues()
    if not os.path.isdir(loader.path(WPC_DIR)):
        raise SourceError("%s not found under the source root" % WPC_DIR)
    flags = parse_generations(loader)
    signatures = parse_def_signatures(loader)
    environment = cparse.MacroEnvironment(loader, [WPC_DIR])
    occurrences = scan_occurrences(loader)
    files = candidate_files(loader, occurrences)

    global_layouts = {}
    if loader.exists(WPC_SOURCE):
        wpc_source = loader.source(WPC_SOURCE)
        global_layouts = find_layouts(wpc_source, wpc_source.tokens())
    else:
        raise SourceError("missing %s" % WPC_SOURCE)

    per_file = {}
    for relpath in files:
        source = loader.source(relpath)
        tokens, structural = structural_tokens(source, environment)
        record = {
            "rom_blocks": [],
            "game_defs": [],
            "game_data": find_game_data(source, tokens),
            "init_functions": find_init_functions(source, tokens),
            "init_aliases": find_init_aliases(source),
            "layouts": find_layouts(source, tokens),
            "structural_macros": sorted(structural),
        }
        if relpath.endswith(".c") or relpath.endswith(".cpp"):
            record["rom_blocks"] = find_rom_blocks(source, tokens, environment, issues)
            record["game_defs"] = find_game_defs(source, tokens, signatures, issues)
        per_file[relpath] = record

    # Directive occurrences: definitions of ROMSTART-using macros in any scanned file.
    directive_lines = {}
    for relpath in sorted(set(o["file"] for o in occurrences)):
        source = loader.source(relpath)
        for directive in source.directives:
            for line in range(directive.line, directive.end_line + 1):
                directive_lines[(relpath, line)] = directive

    commented = {}
    for occurrence in occurrences:
        if occurrence["in_comment"]:
            source = loader.source(occurrence["file"])
            commented[(occurrence["file"], occurrence["line"], occurrence["column"])] = \
                parse_commented_romstart(source, occurrence["offset"])

    driver_entries, model_lines = parse_driver_list(loader)
    return {
        "loader": loader,
        "issues": issues,
        "generations": flags,
        "wpc_generations": wpc_generation_names(flags),
        "def_signatures": signatures,
        "occurrences": occurrences,
        "directive_lines": directive_lines,
        "commented_romstarts": commented,
        "files": per_file,
        "global_layouts": global_layouts,
        "driver_entries": driver_entries,
        "driver_model_lines": model_lines,
        "platform_files": platform_files(loader),
        "all_definition_sets": sorted(all_definition_sets(loader)),
        "unresolved_includes": sorted(environment.unresolved_includes),
    }
