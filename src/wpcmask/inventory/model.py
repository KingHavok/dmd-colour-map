"""Turn extracted source facts into catalogue records.

Input is the dictionary returned by :func:`wpcmask.inventory.extract.extract`. Output is a
dictionary of JSON-ready documents (titles, revisions, romsets, exclusions, review queue,
exceptions, ...). The function is pure: the same facts always give the same documents.
"""
import re
from collections import OrderedDict

from . import rules

SCHEMA = "wpc-catalogue/0.1"


def _sorted_unique(items):
    return sorted(set(items))


def _chip_record(chip, file_name, block_line, role=None):
    """Public chip record. Supporting chips omit fields that repeat the set-level record."""
    record = OrderedDict()
    for key in ("index", "name", "size", "offset", "crc32", "sha1", "status"):
        if key in chip:
            record[key] = chip[key]
    if role:
        record["role"] = role
    record["load"] = chip["op"]
    if role is None:
        record["region"] = chip["region"]
        if chip.get("via"):
            record["via_macros"] = list(chip["via"])
    if chip.get("reloads"):
        record["reloads"] = len(chip["reloads"])
    if chip.get("continues"):
        record["continues"] = len(chip["continues"])
    if role is None:
        record["ref"] = "%s:%d" % (file_name, chip["line"])
    else:
        record["via_macros"] = list(chip.get("via", []))
    return dict(record)


class _Builder(object):
    def __init__(self, facts, options):
        self.facts = facts
        self.options = options
        self.exceptions = []
        self.review = {}
        self.romsets = {}
        self.titles = {}
        self.revisions = {}
        self.supporting_sets = {}

    # -- helpers ---------------------------------------------------------------------------
    def exception(self, ref, kind, reason, **facts):
        item = {"ref": ref, "kind": kind, "reason": reason}
        if facts:
            item["facts"] = facts
        self.exceptions.append(item)

    def queue(self, category, subject_kind, subject_id, reason, refs=(), **details):
        key = "%s:%s" % (category, subject_id)
        item = self.review.get(key)
        if item is None:
            item = {"id": key, "category": category, "subject": {"kind": subject_kind, "id": subject_id},
                    "reason": reason, "refs": []}
            self.review[key] = item
        item["refs"] = _sorted_unique(item["refs"] + [r for r in refs if r])
        if details:
            item.setdefault("details", {}).update(details)

    # -- step 1: link ROM blocks, game definitions, game data and registrations ------------
    def collect(self):
        facts = self.facts
        blocks_by_set = {}
        block_errors = []
        defs_by_set = {}
        for relpath in sorted(facts["files"]):
            record = facts["files"][relpath]
            for block in record["rom_blocks"]:
                if "error" in block:
                    block_errors.append(block)
                else:
                    blocks_by_set.setdefault(block["set"], []).append(block)
            for definition in record["game_defs"]:
                defs_by_set.setdefault(definition["set"], []).append(definition)
        self.block_errors = block_errors
        self.blocks_by_set = blocks_by_set
        self.defs_by_set = defs_by_set
        drivers = {}
        for entry in facts["driver_entries"]:
            drivers.setdefault(entry["set"], []).append(entry)
        self.drivers = drivers

        accepted = {}
        self.unaccepted_blocks = {}
        for set_name in sorted(blocks_by_set):
            blocks = blocks_by_set[set_name]
            definitions = defs_by_set.get(set_name, [])
            if len(blocks) > 1:
                for block in blocks:
                    self.unaccepted_blocks[block["offset"], block["file"]] = (
                        "duplicate-set-name", "the same set name has more than one WPC ROM block")
                continue
            if not definitions:
                self.unaccepted_blocks[blocks[0]["offset"], blocks[0]["file"]] = (
                    "rom-definition-without-game-definition", "no CORE_*DEF game definition uses this set name")
                continue
            if len(definitions) > 1:
                self.unaccepted_blocks[blocks[0]["offset"], blocks[0]["file"]] = (
                    "duplicate-game-definition", "the set name has more than one game definition")
                continue
            accepted[set_name] = (blocks[0], definitions[0])
        self.accepted = accepted

    def game_data_for(self, set_name, definition):
        """Return (game data record, layout record, basis list, problem or None)."""
        files = self.facts["files"]
        local = files[definition["file"]]
        init = definition["init"]
        basis = []
        seen = set()
        while init in local["init_aliases"] and init not in seen:
            seen.add(init)
            alias = local["init_aliases"][init]
            basis.append("init alias %s -> %s (%s)" % (init, alias["target"], alias["ref"]))
            init = alias["target"]
        function = local["init_functions"].get(init)
        function_file = definition["file"]
        if function is None:
            matches = [(path, rec["init_functions"][init]) for path, rec in sorted(files.items())
                       if init in rec["init_functions"]]
            if len(matches) == 1:
                function_file, function = matches[0]
                basis.append("init function found in another file")
            else:
                return None, None, basis, "no init function %s found" % init
        selection = function["selection"]
        kind = selection["kind"]
        if kind == "direct":
            data_name = selection["data"]
            basis.append("%s selects %s (%s)" % (init, data_name, function["ref"]))
        elif kind == "name-prefix":
            prefix = (selection["prefix"] or "")[:selection["length"]].lower()
            same = set_name[:selection["length"]].lower() == prefix
            data_name = selection["if_same"] if same else selection["if_different"]
            basis.append("%s selects by set-name prefix '%s' (%s): %s" % (
                init, selection["prefix"][:selection["length"]], function["ref"], data_name))
        elif kind == "year-first-char":
            same = definition["year_raw"][:1] == selection["char"]
            data_name = selection["if_same"] if same else selection["if_different"]
            basis.append("%s selects by first year character '%s' (%s): %s" % (
                init, selection["char"], function["ref"], data_name))
        else:
            candidates = selection["candidates"]
            records = [self._find_game_data(name, function_file) for name in candidates]
            keys = set()
            for rec in records:
                if rec is None:
                    keys.add(None)
                else:
                    keys.add((tuple(rec["generation_flags"]), rec["layout"]))
            if len(keys) == 1 and None not in keys and records:
                data_name = candidates[0]
                basis.append("%s selects among %s; all agree on generation and layout (%s)" % (
                    init, ", ".join(candidates), function["ref"]))
            else:
                return None, None, basis, "init function %s selects game data conditionally (%s)" % (
                    init, ", ".join(candidates))
        data = self._find_game_data(data_name, function_file)
        if data is None:
            return None, None, basis, "game data %s not found" % data_name
        layout = None
        if data["layout"]:
            layout = files[function_file]["layouts"].get(data["layout"]) or self.facts["global_layouts"].get(data["layout"])
        if layout is None:
            return data, None, basis, "display layout %s not found" % data["layout_raw"]
        return data, layout, basis, None

    def _find_game_data(self, name, preferred_file):
        files = self.facts["files"]
        if name in files[preferred_file]["game_data"]:
            return files[preferred_file]["game_data"][name]
        matches = [rec["game_data"][name] for _, rec in sorted(files.items()) if name in rec["game_data"]]
        return matches[0] if len(matches) == 1 else None

    # -- step 2: ROM sets --------------------------------------------------------------------
    def build_romsets(self):
        wpc_generations = set(self.facts["wpc_generations"])
        for set_name in sorted(self.accepted):
            block, definition = self.accepted[set_name]
            data, layout, link_basis, problem = self.game_data_for(set_name, definition)
            entries = self.drivers.get(set_name, [])
            active = [e for e in entries if e["active"]]
            comment_entry = active[0] if active else (entries[0] if entries else None)
            gens = data["generation_flags"] if data else []
            program = [_chip_record(c, block["file"], block["line"]) for c in block["program_chips"]]
            supporting = [_chip_record(c, block["file"], block["line"], c.get("role"))
                          for c in block["supporting_chips"]]
            supporting_set = None
            if supporting:
                macro_refs = dict((m, block["macro_refs"][m]) for c in block["supporting_chips"]
                                  for m in c.get("via", []) if m in block["macro_refs"])
                supporting_set = rules.chip_set_id(supporting)
                entry = self.supporting_sets.setdefault(supporting_set, {
                    "supporting_chip_set_id": supporting_set, "chips": supporting, "macro_refs": {}, "used_by": []})
                entry["macro_refs"].update(macro_refs)
                entry["used_by"].append(rules.romset_id(set_name))
            kind, width, height = rules.display_summary(layout)
            if kind is None:
                kind = rules.DISPLAY_UNRESOLVED
            record = {
                "romset_id": rules.romset_id(set_name),
                "set_name": set_name,
                "emulator": "pinmame",
                "long_name": definition["long_name"],
                "parent_set": definition["parent"],
                "year_raw": definition["year_raw"],
                "year": definition["year"],
                "manufacturer": definition["manufacturer"],
                "machine_driver": definition["machine"],
                "game_flags": definition["flags"],
                "definition_macro": definition["macro"],
                "program_chips": program,
                "supporting_chip_set": supporting_set,
                "supporting_chip_count": len(supporting),
                "program_image_id": rules.program_image_id(program),
                "game_data": {
                    "identifier": data["identifier"] if data else None,
                    "generation_flags": gens,
                    "layout": data["layout"] if data else None,
                    "link_basis": link_basis,
                    "ref": data["ref"] if data else None,
                    "problem": problem,
                },
                "display": {
                    "layout": layout["identifier"] if layout else None,
                    "kind": kind,
                    "width": width,
                    "height": height,
                    "ref": layout["ref"] if layout else None,
                },
                "registration": {
                    "registered": bool(active),
                    "refs": [e["ref"] for e in entries],
                    "model_number": comment_entry["model_number"] if comment_entry else None,
                    "date": comment_entry["date"] if comment_entry else None,
                    "manufacturer_letter": comment_entry["manufacturer_letter"] if comment_entry else None,
                },
                "source_refs": {
                    "rom_definition": block["ref"],
                    "game_definition": definition["ref"],
                },
                "_comment_text": comment_entry["text"] if comment_entry else "",
                "_block": block,
                "_definition": definition,
                "_layout": layout,
            }
            if block.get("via"):
                record["source_refs"]["rom_definition_via"] = list(block["via"])
            if block.get("conditions"):
                record["source_refs"]["rom_definition_conditions"] = list(block["conditions"])
            unknown_gens = [g for g in gens if g not in wpc_generations]
            if problem:
                self.exception(definition["ref"], "game-data-link", problem, set=set_name)
                self.queue("game-data-link", "romset", record["romset_id"],
                           "game data or display layout could not be linked: %s" % problem,
                           [definition["ref"], block["ref"]] + ([data["ref"]] if data else []))
            if unknown_gens:
                self.exception(data["ref"], "non-wpc-generation", "WPC ROM block linked to a non-WPC generation",
                               set=set_name, flags=unknown_gens)
            if not active:
                self.queue("not-registered", "romset", record["romset_id"],
                           "ROM set is defined but has no active driver.c registration",
                           [block["ref"], definition["ref"]] + [e["ref"] for e in entries])
            if len(active) > 1:
                self.exception(active[1]["ref"], "duplicate-registration", "set registered more than once in driver.c",
                               set=set_name)
            for chip in program + supporting:
                if chip["status"] != "good":
                    self.queue("chip-digest-incomplete", "romset", record["romset_id"],
                               "a %s chip has no complete CRC32 and SHA-1 (status %s)" % (
                                   chip.get("role", "program"), chip["status"]), [block["ref"]], chip=chip["name"])
            self.romsets[set_name] = record

    # -- step 3: titles -------------------------------------------------------------------
    def group_key(self, set_name, seen=None):
        seen = set() if seen is None else seen
        definition = self.romsets[set_name]["_definition"]
        if definition["macro"] in ("CORE_GAMEDEF", "CORE_CLONEDEF"):
            return definition["prefix"]
        parent = definition["parent"]
        if parent and parent in self.romsets and parent not in seen and parent != set_name:
            seen.add(set_name)
            return self.group_key(parent, seen)
        return set_name

    def build_titles(self):
        groups = {}
        for set_name in sorted(self.romsets):
            groups.setdefault(self.group_key(set_name), []).append(set_name)
        used_ids = {}
        planned = []
        for key in sorted(groups):
            members = groups[key]
            roots = [s for s in members
                     if not self.romsets[s]["parent_set"] or self.romsets[s]["parent_set"] not in members]
            with_no_parent = [s for s in roots if not self.romsets[s]["parent_set"]]
            root = sorted(with_no_parent)[0] if with_no_parent else sorted(roots or members)[0]
            stem, _ = rules.split_long_name(self.romsets[root]["long_name"])
            name = rules.canonical_title(stem)
            title_id = rules.slug(name)
            if not title_id:
                title_id = "title-" + rules.slug(key)
                self.exception(self.romsets[root]["source_refs"]["game_definition"], "title-id-unusable",
                               "the title name has no letters or digits; the game prefix is used", group=key)
            planned.append((key, members, roots, root, stem, name, title_id))
            used_ids.setdefault(title_id, []).append(key)
        for key, members, roots, root, stem, name, title_id in planned:
            if len(used_ids[title_id]) > 1:
                self.exception(self.romsets[root]["source_refs"]["game_definition"], "title-id-collision",
                               "two title groups produce the same title ID; prefix appended",
                               title_id=title_id, groups=sorted(used_ids[title_id]))
                title_id = "%s-%s" % (title_id, rules.slug(key))
            self.make_title(key, members, roots, root, stem, name, title_id)

    def make_title(self, key, members, roots, root, stem, name, title_id):
        root_set = self.romsets[root]
        aliases = []

        def add_alias(value, kind):
            if value and value.lower() != name.lower() and not any(a["alias"].lower() == value.lower() for a in aliases):
                aliases.append({"alias": value, "kind": kind})

        add_alias(key, "pinmame-game-prefix")
        add_alias(stem, "pinmame-name")
        add_alias(rules.without_article(name), "without-article")
        stems = {}
        for member in members:
            member_stem, _ = rules.split_long_name(self.romsets[member]["long_name"])
            stems.setdefault(member_stem, []).append(member)
        for other_stem in sorted(stems):
            if other_stem != stem:
                add_alias(rules.canonical_title(other_stem), "pinmame-name-variant")
                self.queue("title-name-variation", "title", title_id,
                           "sets in one title group use different names before the revision label",
                           [self.romsets[m]["source_refs"]["game_definition"] for m in stems[other_stem]],
                           variants=sorted(stems))
        model_numbers = {}
        for member in members:
            number = self.romsets[member]["registration"]["model_number"]
            if number:
                model_numbers.setdefault(number, []).extend(self.romsets[member]["registration"]["refs"])
        generations = _sorted_unique(g for m in members for g in self.romsets[m]["game_data"]["generation_flags"])
        layouts = _sorted_unique(self.romsets[m]["display"]["layout"] or "unresolved" for m in members)
        origin, origin_basis = rules.origin_of(root_set["manufacturer"], None)
        title = {
            "title_id": title_id,
            "name": name,
            "pinmame_name": stem,
            "aliases": sorted(aliases, key=lambda a: (a["kind"], a["alias"].lower())),
            "game_prefix": key,
            "manufacturer": root_set["manufacturer"],
            "manufacturer_letter": root_set["registration"]["manufacturer_letter"],
            "origin": origin,
            "origin_basis": origin_basis,
            "model_number": sorted(model_numbers)[0] if len(model_numbers) == 1 else None,
            "model_numbers": [{"model_number": k, "refs": _sorted_unique(v)} for k, v in sorted(model_numbers.items())],
            "first_year": root_set["year"],
            "root_romset": root_set["romset_id"],
            "romsets": sorted(self.romsets[m]["romset_id"] for m in members),
            "display": {
                "layout": root_set["display"]["layout"],
                "kind": root_set["display"]["kind"],
                "width": root_set["display"]["width"],
                "height": root_set["display"]["height"],
                "layouts_in_title": layouts,
            },
            "generation": {
                "flags": list(root_set["game_data"]["generation_flags"]),
                "flags_in_title": generations,
            },
            "source_refs": [root_set["source_refs"]["game_definition"], root_set["source_refs"]["rom_definition"]],
            "_members": members,
            "_roots": roots,
        }
        if len(model_numbers) > 1:
            self.queue("model-number-conflict", "title", title_id, "driver.c comments give more than one model number",
                       [r for v in model_numbers.values() for r in v], model_numbers=sorted(model_numbers))
        if len(roots) > 1:
            self.queue("multiple-roots", "title", title_id, "title group has more than one parent-less set",
                       [self.romsets[r]["source_refs"]["game_definition"] for r in roots])
        if root_set["parent_set"] and root_set["parent_set"] not in self.romsets:
            self.queue("parent-outside-catalogue", "title", title_id,
                       "the root set is a clone of %s, which has no WPC ROM block" % root_set["parent_set"],
                       [root_set["source_refs"]["game_definition"]], parent=root_set["parent_set"])
        if len(generations) > 1:
            self.queue("generation-differs-within-title", "title", title_id,
                       "sets of this title link to different generation flags",
                       [self.romsets[m]["game_data"]["ref"] for m in members if self.romsets[m]["game_data"]["ref"]],
                       flags=generations)
        for member in members:
            self.romsets[member]["title_id"] = title_id
        self.titles[title_id] = title

    # -- step 4: revisions ------------------------------------------------------------------
    def build_revisions(self):
        planned = {}
        for set_name in sorted(self.romsets):
            romset = self.romsets[set_name]
            stem, label = rules.split_long_name(romset["long_name"])
            label_source = "long-name"
            if label is not None and not rules.label_slug(label):
                self.queue("label-unusable", "romset", romset["romset_id"],
                           "the long-name label has no letters or digits; set name used as a placeholder",
                           [romset["source_refs"]["game_definition"]], label=label)
                label = "set-" + set_name
                label_source = "set-name"
            elif label is None:
                label = "set-" + set_name
                label_source = "set-name"
                self.queue("label-missing", "romset", romset["romset_id"],
                           "long name has no parenthesised revision label; set name used as a placeholder",
                           [romset["source_refs"]["game_definition"]])
            rid = rules.revision_id(romset["title_id"], label)
            planned.setdefault(rid, []).append((set_name, label, label_source))
        for rid in sorted(planned):
            members = planned[rid]
            for set_name, label, label_source in members:
                final_id = rid
                if len(members) > 1:
                    final_id = "%s~%s" % (rid, set_name)
                    self.queue("revision-label-collision", "romset", self.romsets[set_name]["romset_id"],
                               "two sets of one title share a revision label; set name appended to the revision ID",
                               [self.romsets[s]["source_refs"]["game_definition"] for s, _, _ in members])
                self.make_revision(final_id, set_name, label, label_source)

    def make_revision(self, rid, set_name, label, label_source):
        romset = self.romsets[set_name]
        comment = romset["_comment_text"]
        decision = rules.classify_release(label if label_source == "long-name" else "", comment)
        texts = (label if label_source == "long-name" else "", comment)
        origin, origin_basis = rules.origin_of(romset["manufacturer"], decision["release_class"])
        version_token, qualifiers = rules.split_label(label if label_source == "long-name" else None)
        revision = {
            "revision_id": rid,
            "title_id": romset["title_id"],
            "romset_id": romset["romset_id"],
            "release_label": label,
            "release_label_source": label_source,
            "version_token": version_token,
            "label_qualifiers": qualifiers,
            "release_class": decision["release_class"],
            "release_tags": decision["release_tags"],
            "release_class_confidence": decision["confidence"],
            "release_class_basis": [
                {"rule": h["rule"], "class": h["class"], "source": h["source"], "matched": h["matched"],
                 "ref": romset["source_refs"]["game_definition"] if h["source"] == "long-name"
                 else (romset["registration"]["refs"] or [None])[0]}
                for h in decision["basis"]
            ],
            "markets_stated": rules.stated_words(texts, rules.MARKET_WORDS),
            "languages_stated": rules.stated_words(texts, rules.LANGUAGE_WORDS),
            "edition_terms": rules.edition_terms(texts),
            "origin": origin,
            "origin_basis": origin_basis,
            "year": romset["year"],
            "year_raw": romset["year_raw"],
            "date_stated": romset["registration"]["date"],
            "manufacturer": romset["manufacturer"],
            "program_image_id": romset["program_image_id"],
            "source_kind": "simulator",
            "manual_sources": [],
            "source_refs": _sorted_unique([romset["source_refs"]["game_definition"],
                                           romset["source_refs"]["rom_definition"]] + romset["registration"]["refs"]),
        }
        romset["revision_id"] = rid
        if decision["confidence"] == "none":
            self.queue("release-class-unknown", "revision", rid,
                       "no documented rule assigns a release class from the long name or driver comment",
                       revision["source_refs"])
        elif decision["confidence"] == "low":
            self.queue("release-class-low-confidence", "revision", rid,
                       "release class '%s' is stated in only one source text" % decision["release_class"],
                       revision["source_refs"], matched=sorted(set(h["matched"] for h in decision["basis"])))
        for trigger, reason in rules.review_triggers(texts):
            self.queue("label-needs-review", "revision", rid, reason, revision["source_refs"], trigger=trigger)
        if romset["year"] is None:
            self.queue("year-unknown", "romset", romset["romset_id"],
                       "year field is not a four-digit year ('%s')" % romset["year_raw"],
                       [romset["source_refs"]["game_definition"]])
        self.revisions[rid] = revision

    # -- step 5: alias groups ---------------------------------------------------------------
    def build_alias_groups(self):
        by_image = {}
        for set_name in sorted(self.romsets):
            image = self.romsets[set_name]["program_image_id"]
            if image:
                by_image.setdefault(image, []).append(set_name)
        groups = []
        for image in sorted(by_image):
            members = by_image[image]
            for set_name in members:
                self.romsets[set_name]["alias_group"] = None
                self.romsets[set_name]["display_equivalent_candidates"] = []
                self.romsets[set_name]["display_equivalence"] = "not-applicable"
            if len(members) < 2:
                continue
            group_id = "alias-" + image[len("pimg-"):]
            signatures = {}
            for set_name in members:
                chip_set = self.romsets[set_name]["supporting_chip_set"]
                chips = self.supporting_sets[chip_set]["chips"] if chip_set else []
                signatures[set_name] = tuple((c["size"], c["crc32"], c["sha1"]) for c in chips)
            titles = _sorted_unique(self.romsets[s]["title_id"] for s in members)
            group = {
                "alias_group_id": group_id,
                "program_image_id": image,
                "romsets": [self.romsets[s]["romset_id"] for s in members],
                "revisions": [self.romsets[s]["revision_id"] for s in members],
                "titles": titles,
                "display_equivalence": "unreviewed",
                "supporting_chips": "identical" if len(set(signatures.values())) == 1 else "differ",
                "long_names": sorted(self.romsets[s]["long_name"] for s in members),
            }
            groups.append(group)
            for set_name in members:
                romset = self.romsets[set_name]
                romset["alias_group"] = group_id
                romset["display_equivalence"] = "unreviewed"
                romset["display_equivalent_candidates"] = [self.romsets[s]["romset_id"] for s in members if s != set_name]
                revision = self.revisions[romset["revision_id"]]
                revision["shares_program_image_with"] = [self.romsets[s]["revision_id"] for s in members if s != set_name]
            self.queue("display-equivalence-unreviewed", "alias-group", group_id,
                       "ROM sets share identical program chips; display equivalence has not been reviewed",
                       [self.romsets[s]["source_refs"]["rom_definition"] for s in members],
                       romsets=group["romsets"], supporting_chips=group["supporting_chips"])
            if len(titles) > 1:
                self.queue("program-image-shared-across-titles", "alias-group", group_id,
                           "identical program chips appear under more than one title",
                           [self.romsets[s]["source_refs"]["rom_definition"] for s in members], titles=titles)
        for revision in self.revisions.values():
            revision.setdefault("shares_program_image_with", [])
        self.alias_groups = groups

    # -- step 6: scope ----------------------------------------------------------------------
    def build_scope(self):
        for title_id in sorted(self.titles):
            title = self.titles[title_id]
            members = title["_members"]
            set_scopes = {}
            for set_name in members:
                romset = self.romsets[set_name]
                definition = romset["_definition"]
                reasons = rules.exclusion_reasons(romset["game_data"]["generation_flags"], romset["_layout"],
                                                  romset["long_name"], romset["_comment_text"], definition["file"])
                scope, group = rules.generation_scope(romset["game_data"]["generation_flags"])
                set_scopes[set_name] = (reasons, scope, group, romset["game_data"]["problem"])
            review_reasons = []
            root = self.romsets[title["root_romset"][len("pinmame:"):]]
            if title["origin"] != "official":
                review_reasons.append({"rule": "community-or-homebrew-title",
                                       "reason": "title manufacturer is not an official WPC manufacturer (%s)" % title["manufacturer"]})
            if root["year"] is None:
                review_reasons.append({"rule": "year-unknown", "reason": "root set year is '%s'" % root["year_raw"]})
            if not title["manufacturer"]:
                review_reasons.append({"rule": "manufacturer-unknown", "reason": "no manufacturer stated"})
            word = rules.possible_non_pinball([title["name"]])
            if word:
                review_reasons.append({"rule": "possible-non-pinball",
                                       "reason": "title name contains '%s'; no source text states the machine type" % word})
            if root["parent_set"] and root["parent_set"] not in self.romsets:
                review_reasons.append({"rule": "parent-outside-catalogue",
                                       "reason": "root set is a clone of %s outside the WPC catalogue" % root["parent_set"]})
            non_excluded = [s for s in members if not set_scopes[s][0]]
            linked = [s for s in non_excluded if not set_scopes[s][3]]
            groups = _sorted_unique((set_scopes[s][1], set_scopes[s][2]) for s in linked
                                    if set_scopes[s][1] is not None)
            if len(linked) < len(non_excluded):
                review_reasons.append({"rule": "game-data-link",
                                       "reason": "the game data or display layout of a set could not be linked"})
            if any(set_scopes[s][1] is None for s in linked):
                review_reasons.append({"rule": "generation-unresolved",
                                       "reason": "a set has no resolvable generation or more than one scope group"})
            if len(groups) > 1 and len(set(g[0] for g in groups)) > 1:
                review_reasons.append({"rule": "generation-conflict",
                                       "reason": "sets of this title fall into different scope groups"})
            if not non_excluded:
                reasons = set_scopes[title["root_romset"][len("pinmame:"):]][0] or set_scopes[members[0]][0]
                title_scope = {"decision": "excluded", "group": None, "reasons": reasons}
            elif review_reasons:
                group = None
                root_scope = set_scopes[root["set_name"]]
                if root_scope[1] is not None and not root_scope[0] and not root_scope[3]:
                    group = root_scope[2]
                title_scope = {"decision": "review", "group": group, "reasons": review_reasons}
            else:
                root_scope = set_scopes[root["set_name"]]
                if not root_scope[0] and root_scope[1] is not None:
                    decision, group = root_scope[1], root_scope[2]
                else:
                    decision, group = groups[0]
                title_scope = {"decision": decision, "group": group,
                               "reasons": [{"rule": "generation-policy",
                                            "reason": "generation %s with a 128x32 dot matrix (decision log D-001)" %
                                                      "|".join(self.romsets[root["set_name"]]["game_data"]["generation_flags"])}]}
            title["scope"] = title_scope
            if title_scope["decision"] == "review":
                self.queue("title-scope-review", "title", title_id, "; ".join(r["reason"] for r in review_reasons),
                           title["source_refs"], rules=[r["rule"] for r in review_reasons])
            for set_name in members:
                reasons, scope, group, problem = set_scopes[set_name]
                romset = self.romsets[set_name]
                if reasons:
                    romset["scope"] = {"decision": "excluded", "group": group, "reasons": reasons}
                elif problem:
                    romset["scope"] = {"decision": "review", "group": None,
                                       "reasons": [{"rule": "game-data-link", "reason": problem}]}
                elif scope is None:
                    romset["scope"] = {"decision": "review", "group": None,
                                       "reasons": [{"rule": "generation-unresolved",
                                                    "reason": romset["game_data"]["problem"] or "generation has no policy"}]}
                    self.queue("generation-unresolved", "romset", romset["romset_id"],
                               romset["scope"]["reasons"][0]["reason"], [romset["source_refs"]["game_definition"]])
                elif title_scope["decision"] == "review":
                    romset["scope"] = {"decision": "review", "group": group,
                                       "reasons": [{"rule": "title-under-review", "reason": "title scope is under review"}]}
                else:
                    romset["scope"] = {"decision": scope, "group": group,
                                       "reasons": [{"rule": "generation-policy",
                                                    "reason": "generation %s with a 128x32 dot matrix (decision log D-001)" %
                                                              "|".join(romset["game_data"]["generation_flags"])}]}

    # -- step 6b: generation flag against the dates gen.h states ------------------------------
    def check_generation_dates(self):
        """Queue titles whose earliest driver.c date contradicts the date ranges in gen.h comments.

        A title is queued when the earliest stated date of its sets with flag F is before the
        first date gen.h gives for F and inside the range gen.h gives for another WPC flag G.
        The scope group still follows the emulator flag (decision log D-001); only a person can
        settle which board generation the machine used.
        """
        wpc = set(self.facts["wpc_generations"])
        ranges = {}
        for flag, info in sorted(self.facts["generations"].items()):
            dates = info.get("comment_dates") or []
            if flag in wpc and not info.get("alias_of") and len(dates) >= 2:
                ranges[flag] = (dates[0], dates[-1], "%s:%d" % ("src/wpc/gen.h", info["line"]))
        for title_id in sorted(self.titles):
            title = self.titles[title_id]
            if title["scope"]["decision"] == "excluded":
                continue
            by_flag = {}
            for set_name in title["_members"]:
                romset = self.romsets[set_name]
                date = rules.month_year(romset["registration"]["date"])
                if date is None:
                    continue
                for flag in romset["game_data"]["generation_flags"]:
                    by_flag.setdefault(flag, []).append((date, romset["romset_id"], romset["registration"]["refs"]))
            for flag in sorted(by_flag):
                if flag not in ranges:
                    continue
                earliest, romset_id, refs = min(by_flag[flag], key=lambda item: (item[0], item[1]))
                start, end, flag_ref = ranges[flag]
                if earliest >= start:
                    continue
                inside = [other for other in sorted(ranges)
                          if other != flag and ranges[other][0] <= earliest <= ranges[other][1]]
                if not inside:
                    continue
                self.queue("generation-date-conflict", "title", title_id,
                           "earliest driver.c date %s (%s) of sets flagged %s is before the %s to %s range gen.h "
                           "states for that flag and inside the range it states for %s; the scope group follows "
                           "the emulator flag" % (earliest, romset_id, flag, start, end, ", ".join(inside)),
                           [flag_ref] + [ranges[o][2] for o in inside] + list(refs),
                           flag=flag, earliest_date=earliest, earliest_romset=romset_id, flag_range=[start, end],
                           date_inside=dict((o, [ranges[o][0], ranges[o][1]]) for o in inside))

    # -- step 7: documented entries without a simulator entry -------------------------------
    def build_documented(self):
        facts = self.facts
        prefixes = set(t["game_prefix"] for t in self.titles.values())
        prefix_title = dict((t["game_prefix"], t["title_id"]) for t in self.titles.values())
        known_sets = set(self.romsets)
        documented = {}
        for entry in facts["driver_entries"]:
            if entry["active"] or entry["set"] in known_sets:
                continue
            prefix = entry["prefix"]
            if prefix not in prefixes and not (entry["model_number"] or "").startswith("WPC-"):
                continue
            documented.setdefault(entry["set"], {"refs": [], "title_id": prefix_title.get(prefix), "kinds": set()})
            documented[entry["set"]]["refs"].append(entry["ref"])
            documented[entry["set"]]["kinds"].add("commented-driver-registration" if entry["commented_out"]
                                                  else "inactive-driver-registration")
        differing = {}
        for key, info in sorted(facts["commented_romstarts"].items()):
            relpath, line, column = key
            if info is not None and info["set"] in known_sets:
                chip = info["program_chip"]
                catalogued = self.romsets[info["set"]]["program_chips"]
                first = catalogued[0] if catalogued else {}
                if tuple(chip.get(k) for k in ("size", "crc32", "sha1")) != \
                        tuple(first.get(k) for k in ("size", "crc32", "sha1")):
                    differing.setdefault(info["set"], []).append(("%s:%d" % (relpath, line), chip))
                continue
            if info is None:
                continue
            prefix = info["set"].split("_")[0]
            documented.setdefault(info["set"], {"refs": [], "title_id": prefix_title.get(prefix), "kinds": set()})
            documented[info["set"]]["refs"].append("%s:%d" % (relpath, line))
            documented[info["set"]]["kinds"].add("commented-rom-definition")
            documented[info["set"]].setdefault("program_chips", []).append(info["program_chip"])
        for set_name in sorted(documented):
            info = documented[set_name]
            details = {"kinds": sorted(info["kinds"])}
            if info.get("program_chips"):
                details["program_chips"] = info["program_chips"]
            if info["title_id"]:
                details["title_id"] = info["title_id"]
            self.queue("documented-without-simulator-entry", "documented-set", set_name,
                       "set appears only in comments or inactive registrations", info["refs"], **details)
        for set_name in sorted(differing):
            romset = self.romsets[set_name]
            first = romset["program_chips"][0] if romset["program_chips"] else {}
            self.queue("commented-program-image-differs", "romset", romset["romset_id"],
                       "a commented-out ROM definition with this set name gives a different first program chip; "
                       "that program image is not catalogued and its relation to the catalogued set is not stated",
                       [ref for ref, _ in differing[set_name]] + [romset["source_refs"]["rom_definition"]],
                       commented_program_chips=[dict(chip, ref=ref) for ref, chip in differing[set_name]],
                       catalogued_program_chip=dict((k, first.get(k)) for k in ("name", "size", "crc32", "sha1")))
        for line in facts["driver_model_lines"]:
            self.queue("documented-without-simulator-entry", "documented-model", line["model_number"],
                       "model number listed in driver.c with no registered set", [line["ref"]],
                       date=line["date"], manufacturer_letter=line["manufacturer_letter"])

    # -- step 8: exceptions for occurrences and leftovers ------------------------------------
    def build_occurrence_accounting(self):
        facts = self.facts
        block_by_offset = {}
        for relpath, record in facts["files"].items():
            for block in record["rom_blocks"]:
                if not block.get("via"):
                    block_by_offset[(block["file"], block["offset"])] = block
        accepted_offsets = set()
        for set_name, romset in self.romsets.items():
            block = romset["_block"]
            if not block.get("via"):
                accepted_offsets.add((block["file"], block["offset"]))
        counted = {"total": 0, "catalogued": 0, "exceptions": 0}
        for occurrence in facts["occurrences"]:
            counted["total"] += 1
            ref = "%s:%d" % (occurrence["file"], occurrence["line"])
            position = {"column": occurrence["column"], "macro": occurrence["macro"]}
            key = (occurrence["file"], occurrence["offset"])
            if occurrence["in_comment"]:
                parsed = facts["commented_romstarts"].get((occurrence["file"], occurrence["line"], occurrence["column"]))
                details = dict(position)
                if parsed:
                    details["set"] = parsed["set"]
                    details["program_chip"] = parsed["program_chip"]
                self.exception(ref, "commented-out-rom-definition", "ROM definition exists only inside a comment",
                               **details)
                counted["exceptions"] += 1
                continue
            directive = facts["directive_lines"].get((occurrence["file"], occurrence["line"]))
            if directive is not None:
                name = directive.arg.split("(")[0].split()[0] if directive.arg else directive.name
                self.exception(ref, "macro-definition", "occurrence is inside the #%s of %s" % (directive.name, name),
                               **position)
                counted["exceptions"] += 1
                continue
            if key in accepted_offsets:
                counted["catalogued"] += 1
                continue
            block = block_by_offset.get(key)
            if block is not None and "error" in block:
                self.exception(ref, _error_kind(block["error"]), block["error"], **position)
            elif block is not None and (key[1], key[0]) in self.unaccepted_blocks:
                kind, reason = self.unaccepted_blocks[(key[1], key[0])]
                self.exception(ref, kind, reason, set=block.get("set"), **position)
            else:
                self.exception(ref, "unmatched-occurrence", "occurrence not matched to a parsed ROM block", **position)
            counted["exceptions"] += 1
        self.occurrence_counts = counted
        # Game definitions in WPC files whose set has no WPC ROM block but whose game data is WPC.
        wpc = set(facts["wpc_generations"])
        for set_name in sorted(self.defs_by_set):
            if set_name in self.blocks_by_set:
                continue
            for definition in self.defs_by_set[set_name]:
                data, _, _, _ = self.game_data_for(set_name, definition)
                if data and any(g in wpc for g in data["generation_flags"]):
                    self.exception(definition["ref"], "game-definition-without-rom-definition",
                                   "WPC game definition without a WPC ROM block", set=set_name)
        for item in facts["issues"].items:
            self.exceptions.append(dict(item))
        # driver.c registrations for WPC title prefixes with no game definition at all.
        prefixes = set(t["game_prefix"] for t in self.titles.values())
        defined_anywhere = set(facts["all_definition_sets"])
        for entry in facts["driver_entries"]:
            if entry["active"] and entry["prefix"] in prefixes and entry["set"] not in self.romsets \
                    and entry["set"] not in defined_anywhere:
                self.exception(entry["ref"], "registration-without-definition",
                               "driver.c registers a set of a WPC title that has no WPC definition", set=entry["set"])

    # -- step 9: manual revisions -----------------------------------------------------------
    def merge_manual(self, manual):
        for item in manual.get("items", []):
            title_id = item["title_id"]
            if title_id not in self.titles:
                raise ValueError("manual revision %s names unknown title %s" % (item["manual_revision_id"], title_id))
            rid = rules.revision_id(title_id, item["release_label"])
            source = {"manual_revision_id": item["manual_revision_id"], "sources": item["sources"],
                      "release_class": item["release_class"], "confidence": item["confidence"]}
            if rid in self.revisions:
                existing = self.revisions[rid]
                existing["manual_sources"].append(source)
                if existing["release_class"] != item["release_class"]:
                    self.queue("manual-source-disagrees", "revision", rid,
                               "a manual source gives release class '%s'" % item["release_class"], existing["source_refs"])
                continue
            version_token, qualifiers = rules.split_label(item["release_label"])
            self.revisions[rid] = {
                "revision_id": rid,
                "title_id": title_id,
                "romset_id": None,
                "release_label": item["release_label"],
                "release_label_source": "manual",
                "version_token": version_token,
                "label_qualifiers": qualifiers,
                "release_class": item["release_class"],
                "release_tags": [],
                "release_class_confidence": item["confidence"],
                "release_class_basis": [{"rule": "manual-source", "class": item["release_class"], "source": "manual",
                                         "matched": item.get("release_class_basis", ""), "ref": None}],
                "markets_stated": list(item.get("markets_stated", [])),
                "languages_stated": list(item.get("languages_stated", [])),
                "edition_terms": [],
                "origin": item.get("origin", "unknown"),
                "origin_basis": "manual source",
                "year": item.get("year"),
                "year_raw": str(item.get("year")) if item.get("year") is not None else "",
                "date_stated": item.get("date"),
                "manufacturer": self.titles[title_id]["manufacturer"],
                "program_image_id": rules.program_image_id(item.get("program_image") or []),
                "source_kind": "manual",
                "manual_sources": [source],
                "shares_program_image_with": [],
                "source_refs": [],
            }
            self.queue("documented-without-simulator-entry", "revision", rid,
                       "revision documented by a manual source with no simulator entry", [])

    # -- run ------------------------------------------------------------------------------------
    def run(self):
        self.collect()
        self.build_romsets()
        self.build_titles()
        self.build_revisions()
        self.build_alias_groups()
        self.build_scope()
        self.check_generation_dates()
        self.build_documented()
        self.build_occurrence_accounting()
        if self.options.get("manual"):
            self.merge_manual(self.options["manual"])
        for title in self.titles.values():
            title["revisions"] = sorted(r["revision_id"] for r in self.revisions.values() if r["title_id"] == title["title_id"])
        return self


def _error_kind(error):
    if "template" in error:
        return "template-placeholder"
    if "disabled" in error:
        return "disabled-rom-definition"
    if "end marker" in error:
        return "unterminated-rom-definition"
    return "unparsed-rom-definition"


def _public_romset(romset):
    record = dict((k, v) for k, v in romset.items() if not k.startswith("_"))
    record["parent_romset_id"] = rules.romset_id(romset["parent_set"]) if romset["parent_set"] else None
    record["parent_in_catalogue"] = None if not romset["parent_set"] else False
    return record


def build(facts, options):
    """Return (documents, builder) where documents maps file stem -> JSON document."""
    builder = _Builder(facts, options).run()
    meta = {"schema": SCHEMA, "catalogue_date": options["catalogue_date"], "snapshot_label": options["snapshot_label"]}

    romsets = []
    for set_name in sorted(builder.romsets):
        record = _public_romset(builder.romsets[set_name])
        if record["parent_set"]:
            record["parent_in_catalogue"] = record["parent_set"] in builder.romsets
        romsets.append(record)
    titles = []
    for title_id in sorted(builder.titles):
        title = dict((k, v) for k, v in builder.titles[title_id].items() if not k.startswith("_"))
        titles.append(title)
    revisions = [builder.revisions[r] for r in sorted(builder.revisions)]

    exclusions = []
    for title in titles:
        if title["scope"]["decision"] == "excluded":
            exclusions.append({"kind": "title", "id": title["title_id"], "reasons": title["scope"]["reasons"]})
    for romset in romsets:
        if romset["scope"]["decision"] == "excluded":
            exclusions.append({"kind": "romset", "id": romset["romset_id"], "title_id": romset["title_id"],
                               "reasons": romset["scope"]["reasons"]})
    platforms = []
    wpc = set(facts["wpc_generations"])
    for name in sorted(facts["generations"]):
        info = facts["generations"][name]
        if name in wpc or name == "GEN_ALLWPC":
            continue
        if info["alias_of"] and info["alias_of"] in wpc:
            continue
        platforms.append({"kind": "generation-flag", "id": name, "reason": "not WPC",
                          "ref": "src/wpc/gen.h:%d" % info["line"]})
    for item in facts["platform_files"]:
        if not item["has_wpc_rom_blocks"]:
            platforms.append({"kind": "source-file", "id": item["file"], "reason": "not WPC"})
    platforms.sort(key=lambda p: (p["kind"], p["id"]))

    exceptions = sorted(builder.exceptions, key=_exception_key)
    seen = set()
    unique_exceptions = []
    for item in exceptions:
        marker = repr(sorted(item.items()))
        if marker not in seen:
            seen.add(marker)
            unique_exceptions.append(item)
    review = [builder.review[k] for k in sorted(builder.review)]

    documents = OrderedDict()
    documents["titles"] = dict(meta, kind="titles", items=titles)
    documents["revisions"] = dict(meta, kind="revisions", items=revisions)
    supporting_sets = []
    for key in sorted(builder.supporting_sets):
        entry = builder.supporting_sets[key]
        supporting_sets.append(dict(entry, used_by=sorted(entry["used_by"])))
    public_romsets = []
    for romset in romsets:
        record = dict(romset)
        scope = record["scope"]
        record["scope"] = {"decision": scope["decision"], "group": scope["group"],
                           "rules": _sorted_unique(r["rule"] for r in scope["reasons"])}
        public_romsets.append(record)
    documents["romsets"] = dict(meta, kind="romsets", items=public_romsets, alias_groups=builder.alias_groups,
                                supporting_chip_sets=supporting_sets)
    documents["configurations"] = dict(meta, kind="configurations", items=[],
                                       note="defined but empty: no configuration has been recorded yet")
    documents["scenes"] = dict(meta, kind="scenes", items=[],
                               note="defined but empty: no scene or layout has been defined yet")
    documents["qualifications"] = dict(meta, kind="qualifications", items=[],
                                       note="defined but empty: nothing has been qualified")
    documents["exclusions"] = dict(meta, kind="exclusions", items=exclusions, platforms=platforms)
    documents["review-queue"] = dict(meta, kind="review-queue", items=review)
    documents["exceptions"] = dict(meta, kind="exceptions", items=unique_exceptions,
                                   romstart_occurrences=builder.occurrence_counts)
    return documents, builder


def _exception_key(item):
    ref = item["ref"]
    match = re.match(r"^(.*):(\d+)$", ref)
    if match:
        return (match.group(1), int(match.group(2)), item["kind"], repr(sorted((item.get("facts") or {}).items())))
    return (ref, 0, item["kind"], "")
