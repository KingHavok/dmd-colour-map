"""A small, purpose-built reader for the C macro syntax used by emulator game definitions.

This is not a C compiler or a full preprocessor. It provides what the inventory needs and
nothing more:

* comment and string aware scanning, so text inside comments is never mistaken for code;
* preprocessor directive handling: ``#define`` (object-like and function-like, with
  ``#`` and ``##``), ``#undef``, ``#include "..."`` and a record of the ``#if`` family that
  marks ``#if 0`` regions as disabled;
* token-level macro expansion with hide sets, so nested ROM-loading macros can be expanded
  into the primitive ROM operations they stand for;
* helpers to split call arguments and evaluate simple integer expressions.

Every token keeps the offset of the source text it came from. Tokens produced by macro
expansion carry the offset of the outermost invocation and the chain of macro names used,
so every extracted fact can be traced to ``file:line``.
"""
import bisect
import os
import re

TOKEN_RE = re.compile(
    r"""
     (?P<ws>(?:[ \t\r\n\f\v]|\\\r?\n)+)
    |(?P<ident>[A-Za-z_][A-Za-z0-9_]*)
    |(?P<number>\.?[0-9](?:[eEpP][+-]|[A-Za-z0-9_.])*)
    |(?P<string>"(?:\\.|[^"\\\n])*")
    |(?P<char>'(?:\\.|[^'\\\n])*')
    |(?P<punct>\#\#|->|<<|>>|<=|>=|==|!=|&&|\|\||[^\sA-Za-z0-9_])
    """,
    re.X,
)

# Comments and literals in one pass: literals are matched so that comment markers inside
# them are ignored; only comment matches are blanked.
_SCAN_RE = re.compile(
    r'//(?:[^\n\\]|\\.|\\\n)*'
    r'|/\*.*?(?:\*/|\Z)'
    r'|"(?:\\.|[^"\\\n])*"'
    r"|'(?:\\.|[^'\\\n])*'",
    re.S,
)

DIRECTIVE_RE = re.compile(r"^[ \t]*#[ \t]*([A-Za-z_]+)[ \t]*(.*)$", re.S)
DEFINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)(\(([^)]*)\))?(.*)$", re.S)


class Token(object):
    """One preprocessing token."""

    __slots__ = ("kind", "text", "pos", "hide", "chain")

    def __init__(self, kind, text, pos, hide=frozenset(), chain=()):
        self.kind = kind
        self.text = text
        self.pos = pos
        self.hide = hide
        self.chain = chain

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Token(%s, %r, %r)" % (self.kind, self.text, self.pos)


def tokenize(text, base=0):
    """Split ``text`` into tokens; ``pos`` is ``base`` plus the offset within ``text``."""
    tokens = []
    for match in TOKEN_RE.finditer(text):
        kind = match.lastgroup
        if kind == "ws":
            continue
        tokens.append(Token(kind, match.group(kind), base + match.start()))
    return tokens


def blank(text, start, end):
    """Return ``text[start:end]`` with every character except newlines replaced by a space."""
    return re.sub(r"[^\n]", " ", text[start:end])


class Macro(object):
    """A ``#define``. ``params`` is ``None`` for object-like macros."""

    __slots__ = ("name", "params", "variadic", "body", "relpath", "line")

    def __init__(self, name, params, variadic, body, relpath, line):
        self.name = name
        self.params = params
        self.variadic = variadic
        self.body = body
        self.relpath = relpath
        self.line = line


class Directive(object):
    __slots__ = ("name", "arg", "offset", "line", "end_line")

    def __init__(self, name, arg, offset, line, end_line):
        self.name = name
        self.arg = arg
        self.offset = offset
        self.line = line
        self.end_line = end_line


class SourceFile(object):
    """A source file split into comments, directives and body code.

    ``code`` is the text with comments blanked; ``body`` additionally blanks preprocessor
    directive lines (their content is available in ``directives``). Offsets are identical
    across ``text``, ``code`` and ``body``.
    """

    def __init__(self, relpath, text):
        self.relpath = relpath
        self.text = text
        self.line_starts = [0]
        for index, char in enumerate(text):
            if char == "\n":
                self.line_starts.append(index + 1)
        self.comment_spans = []
        pieces = []
        last = 0
        for match in _SCAN_RE.finditer(text):
            if match.group(0)[:1] == "/":
                pieces.append(text[last:match.start()])
                pieces.append(blank(text, match.start(), match.end()))
                self.comment_spans.append((match.start(), match.end()))
                last = match.end()
        pieces.append(text[last:])
        self.code = "".join(pieces)
        self._comment_starts = [span[0] for span in self.comment_spans]
        self.directives = []
        self.line_conditions = {}
        self.body = self._split_directives()
        self._tokens = None

    # -- positions -------------------------------------------------------------------------
    def line_of(self, offset):
        return bisect.bisect_right(self.line_starts, offset)

    def ref(self, offset):
        return "%s:%d" % (self.relpath, self.line_of(offset))

    def in_comment(self, offset):
        index = bisect.bisect_right(self._comment_starts, offset) - 1
        if index < 0:
            return False
        start, end = self.comment_spans[index]
        return start <= offset < end

    def comment_containing(self, offset):
        index = bisect.bisect_right(self._comment_starts, offset) - 1
        if index >= 0:
            start, end = self.comment_spans[index]
            if start <= offset < end:
                return start, end
        return None

    def line_text(self, line):
        start = self.line_starts[line - 1]
        end = self.line_starts[line] - 1 if line < len(self.line_starts) else len(self.text)
        return self.text[start:end]

    # -- directives ------------------------------------------------------------------------
    def _split_directives(self):
        code = self.code
        lines = code.split("\n")
        body_lines = list(lines)
        stack = []
        index = 0
        offset = 0
        offsets = []
        running = 0
        for line in lines:
            offsets.append(running)
            running += len(line) + 1
        while index < len(lines):
            line = lines[index]
            first = index
            self.line_conditions[index + 1] = tuple(stack)
            if DIRECTIVE_RE.match(line):
                logical = line
                while logical.endswith("\\") and index + 1 < len(lines):
                    index += 1
                    logical = logical[:-1] + " " + lines[index]
                    self.line_conditions[index + 1] = tuple(stack)
                match = DIRECTIVE_RE.match(logical)
                name = match.group(1)
                arg = match.group(2).strip()
                offset = offsets[first]
                self.directives.append(Directive(name, arg, offset, first + 1, index + 1))
                for blanked in range(first, index + 1):
                    body_lines[blanked] = " " * len(lines[blanked])
                if name in ("if", "ifdef", "ifndef"):
                    stack.append((name, arg, False))
                elif name == "elif" and stack:
                    top = stack.pop()
                    stack.append(("elif", arg, False))
                elif name == "else" and stack:
                    top = stack.pop()
                    stack.append((top[0], top[1], True))
                elif name == "endif" and stack:
                    stack.pop()
            index += 1
        return "\n".join(body_lines)

    def disabled(self, line):
        """True when ``line`` sits inside an ``#if 0`` branch (or the ``#else`` of ``#if 1``)."""
        for kind, arg, in_else in self.line_conditions.get(line, ()):
            if kind == "if" and arg.strip() == "0" and not in_else:
                return True
            if kind == "if" and arg.strip() == "1" and in_else:
                return True
        return False

    def conditions(self, line):
        """Human-readable list of the conditional directives enclosing ``line``."""
        out = []
        for kind, arg, in_else in self.line_conditions.get(line, ()):
            out.append("%s %s%s" % (kind, arg, " (else branch)" if in_else else ""))
        return out

    def tokens(self):
        if self._tokens is None:
            self._tokens = tokenize(self.body)
        return self._tokens


def parse_define(directive, relpath):
    """Turn a ``#define`` directive into a :class:`Macro` (or ``None`` if malformed)."""
    match = DEFINE_RE.match(directive.arg)
    if not match:
        return None
    name = match.group(1)
    params = None
    variadic = False
    if match.group(2) is not None:
        raw = [p.strip() for p in match.group(3).split(",")] if match.group(3).strip() else []
        params = []
        for item in raw:
            if item == "...":
                variadic = True
                params.append("__VA_ARGS__")
            else:
                params.append(item)
    body = tokenize(match.group(4))
    for index, token in enumerate(body):
        if token.text == "##":
            body[index] = Token("paste", "##", None)
    return Macro(name, params, variadic, body, relpath, directive.line)


class MacroEnvironment(object):
    """Macro definitions visible at a position of a file, following ``#include "..."``.

    Headers are resolved relative to the including file and then relative to the search
    roots. Unresolved includes (for example headers outside the snapshot) are recorded and
    otherwise ignored.
    """

    def __init__(self, loader, search_dirs):
        self.loader = loader
        self.search_dirs = list(search_dirs)
        self._header_cache = {}
        self.unresolved_includes = set()

    def _resolve_include(self, including_relpath, name):
        candidates = [os.path.normpath(os.path.join(os.path.dirname(including_relpath), name))]
        for directory in self.search_dirs:
            candidates.append(os.path.normpath(os.path.join(directory, name)))
        for candidate in candidates:
            candidate = candidate.replace(os.sep, "/")
            if self.loader.exists(candidate):
                return candidate
        return None

    def events(self, source):
        """Ordered (offset, action, payload) events for ``source``."""
        events = []
        for directive in source.directives:
            if source.disabled(directive.line):
                continue
            if directive.name == "define":
                macro = parse_define(directive, source.relpath)
                if macro is not None:
                    events.append((directive.offset, "define", macro))
            elif directive.name == "undef":
                events.append((directive.offset, "undef", directive.arg.split()[0] if directive.arg else ""))
            elif directive.name == "include":
                match = re.match(r'"([^"]+)"', directive.arg)
                if match:
                    target = self._resolve_include(source.relpath, match.group(1))
                    if target is None:
                        self.unresolved_includes.add(match.group(1))
                    else:
                        events.append((directive.offset, "include", target))
        return events

    def header_macros(self, relpath, active=None):
        """All macros a header defines (including nested includes), as an ordered dict list."""
        if relpath in self._header_cache:
            return self._header_cache[relpath]
        active = set() if active is None else active
        if relpath in active:
            return []
        active.add(relpath)
        source = self.loader.source(relpath)
        result = []
        for _, action, payload in self.events(source):
            if action == "define":
                result.append(("define", payload))
            elif action == "undef":
                result.append(("undef", payload))
            elif action == "include":
                result.extend(self.header_macros(payload, active))
        active.discard(relpath)
        self._header_cache[relpath] = result
        return result

    def table_at(self, source, offset, events=None):
        """Dictionary of macros visible at ``offset`` in ``source``."""
        if events is None:
            events = self.events(source)
        table = {}
        for position, action, payload in events:
            if position > offset:
                break
            if action == "define":
                table[payload.name] = payload
            elif action == "undef":
                table.pop(payload, None)
            elif action == "include":
                for kind, item in self.header_macros(payload):
                    if kind == "define":
                        table[item.name] = item
                    else:
                        table.pop(item, None)
        return table


def collect_call(tokens, index):
    """Collect a parenthesised argument list starting at ``tokens[index] == '('``.

    Returns ``(args, next_index)`` where ``args`` is a list of token lists, or
    ``(None, index)`` if the parentheses are unbalanced.
    """
    if index >= len(tokens) or tokens[index].text != "(":
        return None, index
    depth = 0
    args = [[]]
    position = index
    while position < len(tokens):
        token = tokens[position]
        if token.text == "(" and token.kind == "punct":
            depth += 1
            if depth > 1:
                args[-1].append(token)
        elif token.text == ")" and token.kind == "punct":
            depth -= 1
            if depth == 0:
                if len(args) == 1 and not args[0]:
                    args = []
                return args, position + 1
            args[-1].append(token)
        elif token.text == "," and token.kind == "punct" and depth == 1:
            args.append([])
        else:
            args[-1].append(token)
        position += 1
    return None, index


def _copy(token, pos, hide, chain):
    return Token(token.kind if token.kind != "paste" else "punct", token.text, pos, hide, chain)


def _stringize(tokens):
    text = " ".join(t.text for t in tokens)
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


class ExpansionLimit(Exception):
    pass


def expand(tokens, table, terminal=(), limit=200000):
    """Macro-expand ``tokens`` using ``table`` (name -> Macro).

    Names in ``terminal`` are never expanded (they are the primitive operations the caller
    wants to see). Raises :class:`ExpansionLimit` on runaway expansion.
    """
    terminal = frozenset(terminal)
    out = []
    stack = list(reversed(tokens))
    steps = 0
    while stack:
        steps += 1
        if steps > limit:
            raise ExpansionLimit("macro expansion exceeded %d steps" % limit)
        token = stack.pop()
        if token.kind == "ident" and token.text not in token.hide and token.text not in terminal:
            macro = table.get(token.text)
            if macro is not None:
                if macro.params is None:
                    body = _substitute(macro, None, token, table, terminal)
                    stack.extend(reversed(body))
                    continue
                if stack and stack[-1].text == "(" and stack[-1].kind == "punct":
                    remaining = list(reversed(stack))
                    args, after = collect_call(remaining, 0)
                    if args is not None:
                        stack = list(reversed(remaining[after:]))
                        body = _substitute(macro, args, token, table, terminal)
                        stack.extend(reversed(body))
                        continue
        out.append(token)
    return out


def _substitute(macro, args, invocation, table, terminal):
    hide = invocation.hide | frozenset([macro.name])
    chain = invocation.chain + (macro.name,)
    pos = invocation.pos
    params = macro.params or []
    if args is None:
        args = []
    if macro.params is not None:
        if macro.variadic and len(args) > len(params):
            fixed = len(params) - 1
            merged = []
            for position, arg in enumerate(args[fixed:]):
                if position:
                    merged.append(Token("punct", ",", pos))
                merged.extend(arg)
            args = args[:fixed] + [merged]
        while len(args) < len(params):
            args.append([])
    index_of = dict((name, position) for position, name in enumerate(params))
    body = macro.body
    result = []
    position = 0
    while position < len(body):
        token = body[position]
        if (token.text == "#" and token.kind == "punct" and macro.params is not None
                and position + 1 < len(body) and body[position + 1].text in index_of):
            arg = args[index_of[body[position + 1].text]]
            result.append(Token("string", _stringize(arg), pos, hide, chain))
            position += 2
            continue
        if token.kind == "ident" and token.text in index_of:
            arg = args[index_of[token.text]]
            pasted = ((position + 1 < len(body) and body[position + 1].kind == "paste")
                      or (position > 0 and body[position - 1].kind == "paste"))
            replacement = arg if pasted else expand(arg, table, terminal)
            for item in replacement:
                result.append(Token(item.kind, item.text, pos, item.hide | hide, chain))
            if not replacement and pasted:
                result.append(Token("placemarker", "", pos, hide, chain))
        else:
            result.append(_copy(token, pos, hide, chain) if token.kind != "paste"
                          else Token("paste", "##", pos, hide, chain))
        position += 1
    return _paste(result)


def _paste(tokens):
    if not any(t.kind == "paste" for t in tokens):
        return [t for t in tokens if t.kind != "placemarker"]
    out = []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        if token.kind == "paste" and out and position + 1 < len(tokens):
            left = out.pop()
            right = tokens[position + 1]
            joined = (left.text if left.kind != "placemarker" else "") + (
                right.text if right.kind != "placemarker" else "")
            relexed = tokenize(joined)
            for item in relexed:
                out.append(Token(item.kind, item.text, left.pos, left.hide, left.chain))
            position += 2
            continue
        out.append(token)
        position += 1
    return [t for t in out if t.kind != "placemarker"]


def raw_text(tokens, source_text=None):
    """Reconstruct argument text. Uses the original slice when positions allow it."""
    if not tokens:
        return ""
    if source_text is not None and all(t.pos is not None for t in tokens) and not any(t.chain for t in tokens):
        start = tokens[0].pos
        end = tokens[-1].pos + len(tokens[-1].text)
        if start <= end:
            return " ".join(source_text[start:end].split())
    pieces = []
    for token in tokens:
        pieces.append(token.text)
    return " ".join(pieces)


_INT_RE = re.compile(r"^(0[xX][0-9a-fA-F]+|[0-9]+)[uUlL]*$")


def evaluate_int(tokens):
    """Evaluate an integer expression of literals, + - * << >> | and parentheses.

    Returns ``None`` if the expression uses anything else.
    """
    items = []
    for token in tokens:
        if token.kind == "number":
            match = _INT_RE.match(token.text)
            if not match:
                return None
            items.append(int(match.group(1), 0))
        elif token.kind == "punct" and token.text in ("+", "-", "*", "(", ")", "<<", ">>", "|"):
            items.append(token.text)
        else:
            return None
    if not items:
        return None
    position = [0]

    def peek():
        return items[position[0]] if position[0] < len(items) else None

    def take():
        value = items[position[0]]
        position[0] += 1
        return value

    def primary():
        item = peek()
        if item == "(":
            take()
            value = expr_or()
            if peek() != ")":
                raise ValueError("unbalanced")
            take()
            return value
        if item == "-":
            take()
            return -primary()
        if isinstance(item, int):
            return take()
        raise ValueError("unexpected")

    def term():
        value = primary()
        while peek() == "*":
            take()
            value *= primary()
        return value

    def additive():
        value = term()
        while peek() in ("+", "-"):
            operator = take()
            right = term()
            value = value + right if operator == "+" else value - right
        return value

    def shift():
        value = additive()
        while peek() in ("<<", ">>"):
            operator = take()
            right = additive()
            value = value << right if operator == "<<" else value >> right
        return value

    def expr_or():
        value = shift()
        while peek() == "|":
            take()
            value |= shift()
        return value

    try:
        value = expr_or()
    except (ValueError, IndexError):
        return None
    if position[0] != len(items):
        return None
    return value


def decode_string(text):
    """Decode a C string literal token (only the escapes such names use)."""
    if len(text) < 2 or text[0] != '"' or text[-1] != '"':
        return None
    body = text[1:-1]
    out = []
    position = 0
    while position < len(body):
        char = body[position]
        if char == "\\" and position + 1 < len(body):
            nxt = body[position + 1]
            out.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}.get(nxt, nxt))
            position += 2
            continue
        out.append(char)
        position += 1
    return "".join(out)


def string_value(tokens):
    """Value of an argument made of one or more adjacent string literals, else ``None``."""
    if not tokens or any(t.kind != "string" for t in tokens):
        return None
    parts = [decode_string(t.text) for t in tokens]
    if any(p is None for p in parts):
        return None
    return "".join(parts)
