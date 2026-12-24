"""``inventory resolve``: map a name to catalogue IDs without any ROM file.

Accepted text: emulator set names (``tz_94h``, ``tz 94h``, ``pinmame:tz_94h``), PinMAME long
names (``Twilight Zone (9.4H)``), title names and aliases (``Twilight Zone``, ``TZ``),
revision IDs (``twilight-zone@9.4h``), title plus release label (``TZ 9.4H``) and bare
release labels. Matching is exact after normalisation (case, punctuation, '&' and
apostrophes). There is no fuzzy or prefix matching: nothing is guessed.

Every way a text can match has a precedence tier, strongest first:

1. ``exact-id``: the text is exactly a ROM set ID, set name, revision ID or title ID
   (case-insensitive, surrounding spaces ignored).
2. ``identifier``: after normalisation, a ROM set ID, set name, revision ID, PinMAME long
   name or title ID.
3. ``name-or-label``: a title name or alias, a full release label, or a title name or
   alias followed by a full release label.
4. ``version-token``: only the first word of a release label (``LH-6`` of ``LH-6 Coin
   Play``), alone or after a title name or alias.

Only the strongest tier with any match decides. If its matches agree on one entity (or on
one lineage, such as a ROM set and its own revision) the text resolves, and matches in
weaker tiers that point elsewhere are listed as ``lower_precedence_candidates``. If the
deciding tier points at different entities the result is ``ambiguous`` with those
candidates; a weaker tier is never used to break the tie. No match is ``unresolved``.
"""
import os
import re
import unicodedata

from . import jsonutil

STATUS_EXIT = {"resolved": 0, "ambiguous": 3, "unresolved": 4}
TIERS = ("exact-id", "identifier", "name-or-label", "version-token")
_IDENTIFIER_HOWS = frozenset(["romset-id", "set-name", "revision-id", "long-name", "title-id"])
_TOKEN_HOWS = frozenset(["version-token", "title-and-version-token"])


def tier_of(how):
    """Precedence tier (index into :data:`TIERS`) of one way of matching."""
    if how.startswith("exact-"):
        return 0
    if how in _IDENTIFIER_HOWS:
        return 1
    if how in _TOKEN_HOWS:
        return 3
    return 2


def normalise(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("&", " and ")
    text = re.sub(r"['\u2019`]", "", text)
    text = re.sub(r"[^a-z0-9.]+", " ", text)
    text = re.sub(r"(?<![a-z0-9])\.|\.(?![a-z0-9])", " ", text)
    return " ".join(text.split())


class Index(object):
    """Lookup tables from text to catalogue entities, with the way each text matches."""

    def __init__(self, titles, revisions, romsets):
        self.titles = dict((t["title_id"], t) for t in titles)
        self.revisions = dict((r["revision_id"], r) for r in revisions)
        self.romsets = dict((r["romset_id"], r) for r in romsets)
        self.keys = {}
        self.exact = {}
        for title in titles:
            entity = ("title", title["title_id"])
            self._add_exact(title["title_id"], "exact-title-id", entity)
            self._add(title["title_id"], "title-id", entity)
            self._add(title["name"], "title-name", entity)
            self._add(title.get("pinmame_name") or "", "title-name", entity)
            for alias in title.get("aliases", []):
                self._add(alias["alias"], "title-alias:" + alias["kind"], entity)
        names_by_title = {}
        for title in titles:
            names = set([title["name"], title.get("pinmame_name") or title["name"], title["title_id"]])
            names.update(a["alias"] for a in title.get("aliases", []))
            names_by_title[title["title_id"]] = sorted(n for n in names if n)
        for revision in revisions:
            entity = ("revision", revision["revision_id"])
            self._add_exact(revision["revision_id"], "exact-revision-id", entity)
            self._add(revision["revision_id"], "revision-id", entity)
            names = names_by_title.get(revision["title_id"], [])
            label = revision["release_label"]
            self._add(label, "release-label", entity)
            for name in names:
                self._add("%s %s" % (name, label), "title-and-label", entity)
            token = revision.get("version_token")
            if token and normalise(token) != normalise(label):
                self._add(token, "version-token", entity)
                for name in names:
                    self._add("%s %s" % (name, token), "title-and-version-token", entity)
        for romset in romsets:
            entity = ("romset", romset["romset_id"])
            self._add_exact(romset["romset_id"], "exact-romset-id", entity)
            self._add_exact(romset["set_name"], "exact-set-name", entity)
            self._add(romset["romset_id"], "romset-id", entity)
            self._add(romset["set_name"], "set-name", entity)
            self._add(romset["long_name"], "long-name", entity)

    @staticmethod
    def _bucket_add(table, key, how, entity):
        bucket = table.setdefault(key, {})
        bucket.setdefault(entity, set()).add(how)

    def _add(self, text, how, entity):
        key = normalise(text)
        if key:
            self._bucket_add(self.keys, key, how, entity)

    def _add_exact(self, text, how, entity):
        key = text.strip().lower()
        if key:
            self._bucket_add(self.exact, key, how, entity)

    def lookup(self, text):
        """Return {tier index: {entity: set of hows}} for every match of ``text``."""
        tiers = {}
        for table, key in ((self.exact, text.strip().lower()), (self.keys, normalise(text))):
            for entity, hows in table.get(key, {}).items():
                for how in hows:
                    tiers.setdefault(tier_of(how), {}).setdefault(entity, set()).add(how)
        return tiers

    def lineage(self, entity):
        """(title_id, revision_id, romset_id) for an entity; unknown parts are None."""
        kind, ident = entity
        if kind == "title":
            return (ident, None, None)
        if kind == "revision":
            revision = self.revisions[ident]
            return (revision["title_id"], ident, revision.get("romset_id"))
        romset = self.romsets[ident]
        return (romset.get("title_id"), romset.get("revision_id"), ident)

    def describe(self, entity, how=()):
        title_id, revision_id, romset_id = self.lineage(entity)
        record = {"kind": entity[0], "id": entity[1], "title_id": title_id, "revision_id": revision_id,
                  "romset_id": romset_id}
        if title_id in self.titles:
            record["title_name"] = self.titles[title_id]["name"]
        if romset_id in self.romsets:
            record["set_name"] = self.romsets[romset_id]["set_name"]
            record["long_name"] = self.romsets[romset_id]["long_name"]
        if revision_id in self.revisions:
            record["release_label"] = self.revisions[revision_id]["release_label"]
        if how:
            record["matched_on"] = sorted(how)
        return record


def load_index(catalogue_dir):
    def items(name):
        path = os.path.join(catalogue_dir, name)
        if not os.path.isfile(path):
            raise ValueError("catalogue file %s not found in the catalogue directory" % name)
        return jsonutil.read_json(path)["items"]
    return Index(items("titles.json"), items("revisions.json"), items("romsets.json"))


def _consistent(lineages):
    """Return the most specific lineage if every lineage agrees with it, else None."""
    def specificity(item):
        return sum(1 for part in item if part is not None)
    ordered = sorted(lineages, key=lambda l: (-specificity(l), tuple(p or "" for p in l)))
    best = ordered[0]
    for other in ordered[1:]:
        for mine, theirs in zip(best, other):
            if theirs is not None and theirs != mine:
                return None
    if sum(1 for l in ordered if specificity(l) == specificity(best) and l != best):
        return None
    return best


def _agrees(lineage, best):
    return all(theirs is None or theirs == mine for mine, theirs in zip(best, lineage))


def resolve(index, text):
    key = normalise(text)
    result = {"query": text, "normalised": key, "status": "unresolved", "match": None, "match_tier": None,
              "candidates": [], "lower_precedence_candidates": []}
    tiers = index.lookup(text)
    if not tiers:
        return result
    deciding = min(tiers)
    bucket = tiers[deciding]
    result["match_tier"] = TIERS[deciding]
    entities = sorted(bucket)
    lineages = [index.lineage(e) for e in entities]
    best = _consistent(lineages)
    if best is None:
        result["status"] = "ambiguous"
        seen = set()
        for entity, lineage in sorted(zip(entities, lineages), key=lambda pair: (pair[1][0] or "", pair[0])):
            if lineage in seen:
                continue
            seen.add(lineage)
            result["candidates"].append(index.describe(entity, bucket[entity]))
        return result
    chosen = None
    for entity, lineage in zip(entities, lineages):
        if lineage == best:
            chosen = entity
    how = set()
    for entity in entities:
        how.update(bucket[entity])
    result["status"] = "resolved"
    result["match"] = index.describe(chosen, how)
    seen = set([best])
    for tier in sorted(tiers):
        if tier == deciding:
            continue
        for entity in sorted(tiers[tier]):
            lineage = index.lineage(entity)
            if _agrees(lineage, best) or lineage in seen:
                continue
            seen.add(lineage)
            record = index.describe(entity, tiers[tier][entity])
            record["tier"] = TIERS[tier]
            result["lower_precedence_candidates"].append(record)
    return result
