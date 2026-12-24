"""Documented rules: identifiers, names, release classes and scope.

Every rule here works on text extracted from the source snapshot (long names from the game
definitions, trailing comments in the driver list) or on structural facts (generation flags,
display layouts). Each decision records its basis so a reviewer can check it. When no rule
applies the answer is ``unknown``; nothing is inferred from ZIP names, cabinet names,
artwork or display similarity.
"""
import hashlib
import re
import unicodedata

# -- identifiers ------------------------------------------------------------------------------

_ARTICLE_SUFFIX = re.compile(r"^(?P<body>.*\S),\s*(?P<article>The|A|An)$")


def slug(text):
    """Title slug: lowercase ASCII words joined by '-'. '&' becomes 'and'; apostrophes vanish."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("&", " and ")
    text = re.sub(r"['\u2019`]", "", text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def label_slug(text):
    """Release-label slug: like :func:`slug` but dots between characters are kept (9.4H -> 9.4h)."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("&", " and ")
    text = re.sub(r"['\u2019`]", "", text)
    text = re.sub(r"[^a-z0-9.]+", "-", text)
    # Keep a dot only between two letters or digits (9.4h); any other dot becomes a separator.
    text = re.sub(r"(?<![a-z0-9])\.|\.(?![a-z0-9])", "-", text)
    text = re.sub(r"-{2,}", "-", text)
    return text.strip("-")


def romset_id(set_name):
    return "pinmame:" + set_name


def revision_id(title_id, label):
    return "%s@%s" % (title_id, label_slug(label))


def split_long_name(long_name):
    """Split 'Title (label)' into ('Title', 'label'). The label is the final parenthetical."""
    text = " ".join(long_name.split())
    if not text.endswith(")"):
        return text, None
    depth = 0
    for index in range(len(text) - 1, -1, -1):
        char = text[index]
        if char == ")":
            depth += 1
        elif char == "(":
            depth -= 1
            if depth == 0:
                stem = text[:index].rstrip()
                label = text[index + 1:-1].strip()
                if not stem:
                    return text, None
                return stem, label or None
    return text, None


def canonical_title(stem):
    """Move a trailing ', The' (or A/An) to the front: 'Addams Family, The' -> 'The Addams Family'."""
    match = _ARTICLE_SUFFIX.match(stem)
    if match:
        return "%s %s" % (match.group("article"), match.group("body"))
    return stem


def without_article(name):
    match = re.match(r"^(The|A|An)\s+(.*)$", name)
    return match.group(2) if match else None


def split_label(label):
    """'9.4CH Coin Play' -> ('9.4CH', 'Coin Play'). The version token is the first word."""
    if not label:
        return None, None
    parts = re.split(r"[\s,]+", label.strip(), maxsplit=1)
    token = parts[0].strip("/") or None
    rest = parts[1].strip() if len(parts) > 1 else None
    return token, rest or None


def program_image_id(chips):
    """Stable identity of an ordered list of program chips; ``None`` if any digest is missing."""
    lines = []
    for chip in chips:
        if not chip.get("crc32") or not chip.get("sha1") or chip.get("size") is None:
            return None
        lines.append("%d %s %s" % (chip["size"], chip["crc32"], chip["sha1"]))
    if not lines:
        return None
    return "pimg-" + hashlib.sha256("\n".join(lines).encode("ascii")).hexdigest()[:16]


def chip_set_id(chips):
    """Stable identity of an ordered list of supporting chip records (all fields count)."""
    import json
    text = json.dumps(chips, sort_keys=True, separators=(",", ":"))
    return "chips-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# -- release classes --------------------------------------------------------------------------

RELEASE_CLASSES = ("production", "home", "prototype", "regional", "competition",
                   "community-modification", "unknown")

# (rule id, class, regular expression, flags). Applied to the long name label and to the
# driver-list comment text of the same ROM set. "production" has no rule: the snapshot has no
# text that states it, so it is only assigned from manual sources.
RELEASE_RULES = (
    ("led-ghost-fix", "community-modification", r"\bLED Ghost Fix\b", re.I),
    ("mod-marker", "community-modification", r"\bMOD\b", 0),
    ("freewpc", "community-modification", r"\bFreeWPC\b", re.I),
    ("unofficial", "community-modification", r"\bunofficial\b", re.I),
    ("patch", "community-modification", r"\bpatch\b", re.I),
    ("bugfix", "community-modification", r"\bbugfix(?:es)?\b", re.I),
    ("hacked", "community-modification", r"\bhacked\b", re.I),
    ("fix-word", "community-modification", r"\bfix\b", re.I),
    ("prototype", "prototype", r"\bprototype\b", re.I),
    ("competition", "competition", r"\bcompetition\b", re.I),
    ("tournament", "competition", r"\btournament\b", re.I),
    ("ifpa", "competition", r"\bIFPA\b", 0),
    ("papa", "competition", r"\bPAPA\b", 0),
    ("home", "home", r"\bhome\b", re.I),
    ("language", "regional", r"\b(?:German|French|Belgian|Canadian|Spanish|Italian|Dutch|Swedish|Japanese)\b", 0),
    ("market", "regional", r"\b(?:Europe|European|Export)\b", 0),
)
# Generic words that also appear in official release notes. They still assign the class, but
# alone they only support low confidence and so always reach the review queue.
WEAK_RULES = frozenset(["fix-word", "patch", "bugfix", "hacked"])
_COMPILED_RULES = tuple((rid, cls, re.compile(pattern, flags)) for rid, cls, pattern, flags in RELEASE_RULES)
# When several classes match, the primary class follows this order. A modified image is a
# community modification whatever it was based on; the other classes are kept as tags.
CLASS_PRECEDENCE = ("community-modification", "prototype", "competition", "home", "regional")

LANGUAGE_WORDS = ("German", "French", "Belgian", "Canadian", "Spanish", "Italian", "Dutch", "Swedish", "Japanese")
MARKET_WORDS = ("Europe", "European", "Export", "Belgian/Canadian")
EDITION_TERMS = (
    ("coin-play", r"\bCoin Play\b"),
    ("home-version", r"\bHome version\b"),
    ("profanity-speech", r"\b(?:Profanity|rude speech|Vulgar)\b"),
    ("mild", r"\bMild\b"),
    ("family", r"\bFamily\b"),
    ("special-sound", r"\bSpecial Sound\b"),
    ("no-percentaging", r"\bNo Percentaging\b"),
    ("ultrapin", r"\bUltrapin\b"),
    ("pinball-fx", r"\bPinball FX\b"),
    ("sound-variant", r"\b(?:Sound|S)\s?[0-9][0-9.]*\b"),
)
# Words that send a revision to the review queue because the snapshot alone cannot place it.
REVIEW_TRIGGERS = (
    ("pinball-fx", r"\bPinball FX\b", "image packaged with a digital port; relationship to an operator release not stated"),
    ("ultrapin", r"\bUltrapin\b", "image packaged for a multi-game cabinet; relationship to an operator release not stated"),
    ("third-party-version", r"\bThe Pinball Factory\b", "third-party distributor version"),
    ("coin-play-variant", r"\bCoin Play\b", "coin-play variant; base release not stated"),
)


def classify_release(label, comment_text):
    """Return the release class decision for one ROM set.

    ``label`` is the final parenthetical of the long name; ``comment_text`` is the free text
    of the driver-list comment. Confidence is ``medium`` when a non-weak rule for the primary
    class matches in both texts, ``low`` otherwise (one text only, or weak rules only), and
    ``none`` when no rule applies. ``high`` is reserved for manufacturer records, which this
    snapshot does not contain.
    """
    sources = (("long-name", label or ""), ("driver-comment", comment_text or ""))
    hits = []
    for rule_id, cls, regex in _COMPILED_RULES:
        for source_name, text in sources:
            match = regex.search(text)
            if match:
                hits.append({"rule": rule_id, "class": cls, "source": source_name, "matched": match.group(0)})
    classes = []
    for cls in CLASS_PRECEDENCE:
        if any(h["class"] == cls for h in hits):
            classes.append(cls)
    if not classes:
        return {"release_class": "unknown", "release_tags": [], "confidence": "none", "basis": []}
    primary = classes[0]
    primary_sources = set(h["source"] for h in hits if h["class"] == primary and h["rule"] not in WEAK_RULES)
    confidence = "medium" if len(primary_sources) == 2 else "low"
    basis = sorted(hits, key=lambda h: (h["class"], h["rule"], h["source"]))
    return {"release_class": primary, "release_tags": classes[1:], "confidence": confidence, "basis": basis}


def stated_words(texts, words):
    found = []
    for word in words:
        pattern = re.compile(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])")
        if any(pattern.search(t or "") for t in texts):
            found.append(word)
    return found


def edition_terms(texts):
    found = []
    for term, pattern in EDITION_TERMS:
        regex = re.compile(pattern, re.I)
        if any(regex.search(t or "") for t in texts):
            found.append(term)
    return found


def review_triggers(texts):
    found = []
    for trigger, pattern, reason in REVIEW_TRIGGERS:
        regex = re.compile(pattern, re.I)
        if any(regex.search(t or "") for t in texts):
            found.append((trigger, reason))
    return found


# -- origin -----------------------------------------------------------------------------------

OFFICIAL_MANUFACTURERS = ("Bally", "Williams", "Midway")


def origin_of(manufacturer, release_class):
    """official / community / unknown, with the basis."""
    if release_class == "community-modification":
        return "community", "release class community-modification"
    if manufacturer in OFFICIAL_MANUFACTURERS:
        return "official", "manufacturer field '%s' is an official WPC manufacturer name" % manufacturer
    if manufacturer:
        return "community", "manufacturer field '%s' is not an official WPC manufacturer name" % manufacturer
    return "unknown", "no manufacturer stated"


# -- scope ------------------------------------------------------------------------------------

# Decision log D-001: generation flag -> (scope, group).
GENERATION_POLICY = {
    "GEN_WPCALPHA_1": ("excluded", "wpc-alphanumeric"),
    "GEN_WPCALPHA_2": ("excluded", "wpc-alphanumeric"),
    "GEN_WPCDMD": ("qualify-first", "wpc-dmd"),
    "GEN_WPCFLIPTRON": ("qualify-first", "wpc-fliptronics"),
    "GEN_WPCDCS": ("tracked-separately", "wpc-dcs"),
    "GEN_WPCSECURITY": ("tracked-separately", "wpc-security"),
    "GEN_WPC95DCS": ("tracked-separately", "wpc95-dcs"),
    "GEN_WPC95": ("tracked-separately", "wpc95"),
}
SCOPES = ("qualify-first", "tracked-separately", "review", "excluded")
TARGET_GEOMETRY = (128, 32)

# Files whose header comment states that they collect non-pinball games.
NON_PINBALL_FILES = {
    "src/wpc/bowlgames.c": "file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games",
}
TEST_FIXTURE_PATTERNS = (r"\bTest Fixture\b",)
NON_PINBALL_PATTERNS = (r"\bRedemption\b", r"\bShuffle Alley\b", r"\bCoin Dropper\b")
POSSIBLE_NON_PINBALL_PATTERNS = (r"\bTicket\b", r"\bBowler\b", r"\bShuffle\b")


# Display kind recorded when a set's game data or display layout could not be linked.
DISPLAY_UNRESOLVED = "unresolved"

_MONTH_YEAR_RE = re.compile(r"^(\d{1,2})/(\d{2}|\d{4})$")
MONTH_YEAR_IN_TEXT_RE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{2}|\d{4})(?![\d/])")


def _month_year(month, year):
    month = int(month)
    if not 1 <= month <= 12:
        return None
    if len(year) == 2:
        year = int(year)
        year += 1900 if year >= 70 else 2000
    else:
        year = int(year)
    return "%04d-%02d" % (year, month)


def month_year(text):
    """'08/91' -> '1991-08'; ``None`` for anything that is not a plain month/year (e.g. '??/??')."""
    match = _MONTH_YEAR_RE.match((text or "").strip())
    if not match:
        return None
    return _month_year(match.group(1), match.group(2))


def month_years_in(text):
    """Every month/year date written in free text, in order, as 'YYYY-MM'."""
    found = []
    for match in MONTH_YEAR_IN_TEXT_RE.finditer(text or ""):
        value = _month_year(match.group(1), match.group(2))
        if value:
            found.append(value)
    return found


def display_summary(layout):
    """Return (kind, width, height) for a parsed layout record."""
    if layout is None:
        return None, None, None
    if layout["kind"] == "dmd" and len(layout["dmd"]) == 1:
        entry = layout["dmd"][0]
        return "dmd", entry["width"], entry["height"]
    if layout["kind"] == "dmd":
        return "dmd-multiple", None, None
    return layout["kind"], None, None


def exclusion_reasons(generation_flags, layout, long_name, comment_text, source_file):
    """All exclusion reasons that apply to one ROM set (empty list if none)."""
    reasons = []
    for flag in generation_flags:
        scope, group = GENERATION_POLICY.get(flag, (None, None))
        if scope == "excluded":
            reasons.append({"rule": "alphanumeric-generation", "reason": "alphanumeric display generation (%s)" % flag})
    kind, width, height = display_summary(layout)
    if layout is not None:
        if kind != "dmd" and kind != "dmd-multiple":
            reasons.append({"rule": "no-dot-matrix", "reason": "display layout %s has no dot matrix" % layout["identifier"]})
        elif kind == "dmd-multiple":
            reasons.append({"rule": "other-display-size", "reason": "display layout %s has several dot matrices" % layout["identifier"]})
        elif (width, height) != TARGET_GEOMETRY:
            reasons.append({"rule": "other-display-size",
                            "reason": "display layout %s is %sx%s, not 128x32" % (layout["identifier"], width, height)})
    texts = (long_name or "", comment_text or "")
    for pattern in TEST_FIXTURE_PATTERNS:
        if any(re.search(pattern, t, re.I) for t in texts):
            reasons.append({"rule": "test-fixture", "reason": "name or driver comment states a test fixture"})
            break
    if source_file in NON_PINBALL_FILES:
        reasons.append({"rule": "non-pinball-file", "reason": NON_PINBALL_FILES[source_file]})
    for pattern in NON_PINBALL_PATTERNS:
        match = None
        for text in texts:
            match = re.search(pattern, text)
            if match:
                break
        if match:
            reasons.append({"rule": "non-pinball-word", "reason": "name or driver comment says '%s'" % match.group(0)})
    unique = []
    seen = set()
    for item in reasons:
        key = (item["rule"], item["reason"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def generation_scope(generation_flags):
    """(scope, group) from generation flags, or (None, None) if absent/conflicting/unknown."""
    decisions = set()
    for flag in generation_flags:
        if flag in GENERATION_POLICY:
            decisions.add(GENERATION_POLICY[flag])
    if len(decisions) != 1:
        return None, None
    return decisions.pop()


def possible_non_pinball(texts):
    for pattern in POSSIBLE_NON_PINBALL_PATTERNS:
        for text in texts:
            match = re.search(pattern, text or "")
            if match:
                return match.group(0)
    return None
