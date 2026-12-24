# WPC catalogue (milestone 0)

This folder is the reproducible inventory of Williams/Bally WPC games, built from a pinned
PinMAME source snapshot by `python3 -m wpcmask inventory build`. It lists what the emulator
source defines. It does not say that any ROM set, revision, scene or recipe has been seen,
captured or tested. Those counts come only from `evidence-status.json`; see that file and the
evidence columns of `coverage.md` for the current numbers.

Everything here except this README, `evidence-status.json` and `manual-revisions.json` is
generated. Do not edit generated files by hand; change the rules in `src/wpcmask/inventory/`
and rebuild.

## Files

| File | Contents |
|---|---|
| `titles.json` | One record per title: durable ID, name, aliases, manufacturer, model number (if driver.c states one), display geometry, hardware generation, origin, scope decision with reasons, ROM sets and revisions. |
| `revisions.json` | One record per revision: title ID, release label, version token, release class with rule basis and confidence, markets and languages stated, edition terms, origin, program image ID, source references. |
| `romsets.json` | One record per emulator ROM set: PinMAME set name, parent, long name, year, manufacturer, machine driver, program chips in chip order (name, size, CRC32, SHA-1, status), supporting chip set, linked game data (generation flags, display layout and how it was linked), registration in driver.c, scope. Also `alias_groups` (sets sharing identical program chips) and `supporting_chip_sets` (sound and other chips, stored once and shared). |
| `configurations.json`, `scenes.json`, `qualifications.json` | Defined but empty. Later milestones fill them. |
| `exclusions.json` | Excluded titles and ROM sets with reasons, plus platform-level exclusions: every non-WPC generation flag in `gen.h` and every source file under `src/wpc` that defines games without WPC ROM blocks, each with reason "not WPC". |
| `review-queue.json` | Everything a person must decide: unknown or low-confidence release classes, labels that need review or cannot be used, community or homebrew titles, unknown years, generation conflicts (between sets, and between the emulator flag and the dates in `gen.h`), game data or display layouts that could not be linked, display-equivalence candidates, documented sets with no simulator entry, and commented-out definitions that give a different program chip for a catalogued set name. |
| `exceptions.json` | Every `WPC_ROMSTART`/`WPC_ROMSTARTNV` occurrence that is not a catalogued ROM set (commented out, macro definition, template placeholder, ...), with file:line and reason, plus parser problems. `romstart_occurrences` holds the accounting: catalogued + exceptions = total. |
| `summary.json` | Counts by scope, group, origin, release class and confidence; coverage rows (each evidence count with its denominator); evidence status. |
| `coverage.md` | The BRIEF section 1 counts with denominators and the catalogue date, per scope group, official and community separately. |
| `build-manifest.json` | Source repository, commit, snapshot label, the extraction command (no local paths; optional inputs appear as `<EVIDENCE_STATUS_JSON>` and `<MANUAL_REVISIONS_JSON>` placeholders), tool version, SHA-256 of every source file read (relative path and role), of the optional inputs that were read (`inputs`) and of every output file. |
| `evidence-status.json` | Maintained by hand (lead). Lists identified local sets, captured revisions, labelled scenes and verified recipes (with target) by catalogue ID. Optional `scenes_defined` and `recipes_defined` list scenes and recipes that exist but are not yet labelled or verified; they only widen the denominators. Its `note` says what the current entries rest on; `coverage.md` repeats it. After any edit, rebuild (below): `inventory validate` reports the catalogue as stale until the build has read the edited file. |
| `manual-revisions.json` | Maintained by hand. Revisions documented by manufacturer records, manuals or operator reports that have no simulator entry. Empty; validated against the schema at every build. |
| `compare/` | The current-release comparison: `compare/<label>/summary.json` and `compare/<old>..<new>.json` / `.md`. The full current-release catalogue stays in the private evidence root. |

The schema for every file is `schemas/catalogue.schema.json` (definition `<kind>_file`).
`python3 -m wpcmask inventory validate --catalogue catalogue` checks the schema, canonical
JSON form, the output digests in `build-manifest.json`, cross references (including every
revision named in `evidence-status.json`, for scenes and recipes too) and the `WPC_ROMSTART`
accounting. It also compares `evidence-status.json` and `manual-revisions.json` with the input
digests in `build-manifest.json` and reports `stale: ... rebuild needed` when either changed
since the build, or exists although the build did not read it. The public tests validate the
committed catalogue (`tests/inventory/test_view_integration.py`).

## Identifiers

Three identifiers are kept separate (decision log D-004, contract C6):

| Kind | Form | Example |
|---|---|---|
| Title | lowercase slug of the canonical title | `twilight-zone` |
| Revision | `<title_id>@<release-label slug>`, plus `~<set name>` when two sets of one title share a label | `twilight-zone@9.2`, `twilight-zone@9.4h` |
| ROM set | `pinmame:<set name>` | `pinmame:tz_92`, `pinmame:tz_94h` |

Derived identifiers:

- `program_image_id` = `pimg-` + first 16 hex digits of SHA-256 over one line per program
  chip, in chip order: `<size> <crc32> <sha1>`. Two sets with the same program chips in the
  same order have the same program image. A missing digest gives `null`.
- `supporting_chip_set` = `chips-` + 16 hex digits of SHA-256 over the canonical JSON of the
  ordered supporting chip records.
- `alias_group_id` = `alias-` + the 16 hex digits of the shared program image.

Slug rules: Unicode is decomposed and accents dropped; text is lowercased; `&` becomes `and`;
apostrophes are removed; every other run of non-alphanumeric characters becomes `-`. Release
labels keep a dot only between two letters or digits (`9.4H` becomes `9.4h`). A trailing
article in a PinMAME name moves to the front (`Addams Family, The` becomes title
`The Addams Family`, ID `the-addams-family`).

How records are formed:

- **Title**: all game definitions that share a PinMAME game prefix (`CORE_GAMEDEF`/`CORE_CLONEDEF`
  name), plus `NV` sets through their parent chain. The title name comes from the long name of
  the root set (the set with no parent), without its final parenthetical. If two groups would
  get the same ID, the prefix is appended and an exception is recorded.
- **Revision**: one per ROM set. The release label is the final parenthetical of the long name.
  If a set has none, or the label has no letters or digits, the label is `set-<set name>` and the
  set goes to the review queue (`label-missing` or `label-unusable`). If two sets of one title have
  the same label slug, `~<set name>` is appended to both IDs and both go to the review queue.
  "Known program revisions" in the coverage counts are distinct program images. Open contract
  question for the lead: the task text says a revision is a distinct program image identity,
  while this catalogue keeps one revision record per ROM set, so sets that differ only in sound
  chips (for example a German-speech set) have separate revision IDs with the same
  `program_image_id`, linked through `shares_program_image_with` and an alias group. Until that
  is decided, count program revisions with `program_image_id`, not with revision IDs.
- **ROM set**: one per `WPC_ROMSTART`/`WPC_ROMSTARTNV` block that has exactly one game definition.
  Program chips are those in the program region of the block; sound and other chips are
  supporting chips. Sound macros (for example `WPCS_SOUNDROM*`, `DCS_SOUNDROM*`, title-specific
  sound macros) are expanded; the macro chain is recorded.

Revisions are never inferred from ZIP names, cabinet names, artwork names or display
similarity.

### Aliases

- Title aliases: the PinMAME game prefix (`tz`, `taf`), the PinMAME form of the name
  (`Addams Family, The`), the name without a leading article (`Addams Family`), and name variants
  used by other sets of the same title (which also go to the review queue).
- Sets with identical program chips form an alias group. Their `display_equivalence` is
  `unreviewed`: they are candidates for display equivalence, never merged, and each group is in
  the review queue.
- `python3 -m wpcmask inventory resolve TEXT --catalogue catalogue` resolves set names
  (`tz_94h`, `tz 94h`), ROM set IDs, long names (`Twilight Zone (9.4H)`), title names and aliases
  (`TZ`, `Twilight Zone`), revision IDs, title plus label (`TZ 9.4H`) and bare labels (`9.4H`).
  Matching is exact after normalisation (case, punctuation, `&`, apostrophes); there is no fuzzy
  or prefix matching. Matches are ranked in four tiers, strongest first: `exact-id` (the text is
  exactly a ROM set ID, set name, revision ID or title ID), `identifier` (the same plus PinMAME
  long names, after normalisation), `name-or-label` (title names and aliases, full release labels,
  title plus full label) and `version-token` (only the first word of a label, such as `LH-6` of
  `LH-6 Coin Play`, alone or after a title name). The strongest tier with any match decides. If
  its matches agree on one entity or one lineage (a ROM set and its own revision) the text
  resolves (exit 0) and weaker matches that point elsewhere are listed in
  `lower_precedence_candidates`. If the deciding tier points at different entities the result is
  `ambiguous` with those candidates (exit 3); a weaker tier never breaks the tie. No match returns
  `unresolved` (exit 4). Every ROM set ID, set name, revision ID, title ID and unshared long name
  in the committed catalogue resolves to itself (tested).
- The upstream alias list (`release/VPMAlias.txt`) has not been imported (open question Q-004).

## Rules

### Scope (decision log D-001)

Each ROM set's game data (`core_tGameData`) is linked through its init function. Conditional
init functions are followed only when the condition is a documented pattern: set-name prefix
comparisons, the first character of the year field, or branches that all agree on generation
and layout. Anything else (another selection pattern, game data or a display layout that cannot
be found) is a `game-data-link` exception and a `game-data-link` review item; the set's display
kind is `unresolved`, its scope is `review` (unless it is excluded for another documented reason)
and its title goes to review. The build does not stop.

The scope group is named after the PinMAME generation flag linked to the set's game data, as
decision log D-001 defines the groups. It is the emulator's flag, not a verified hardware
generation. The comments on the `GEN_` lines of `gen.h` give a first and last date for most WPC
generations. When the earliest driver.c date of a title's sets with flag F is before the first
date stated for F and inside the range stated for another WPC flag, the title is queued as
`generation-date-conflict` (in the pinned snapshot: Hurricane and The Party Zone, flagged
Fliptronics with 1991 dates inside the dot-matrix range; World Cup Soccer, flagged Security with
an LA-2 date inside the DCS range). The group is not changed; a person decides. Hurricane and
The Party Zone therefore count in `wpc-fliptronics`, which leaves `wpc-dmd` with Terminator 2 and
Gilligan's Island. Dates after the last stated date are not checked, because later revisions of
older titles are common.

| Generation flag | Scope | Group |
|---|---|---|
| `GEN_WPCDMD` | qualify-first | `wpc-dmd` |
| `GEN_WPCFLIPTRON` | qualify-first | `wpc-fliptronics` |
| `GEN_WPCDCS` | tracked-separately | `wpc-dcs` |
| `GEN_WPCSECURITY` | tracked-separately | `wpc-security` |
| `GEN_WPC95DCS` | tracked-separately | `wpc95-dcs` |
| `GEN_WPC95` | tracked-separately | `wpc95` |
| `GEN_WPCALPHA_1`, `GEN_WPCALPHA_2` | excluded | `wpc-alphanumeric` |

A ROM set is excluded, with every reason that applies, when:

- its generation is alphanumeric;
- its display layout has no dot matrix, several dot matrices, or a dot matrix other than 128 x 32
  (for example `wpc_dispDMD64`);
- its long name or driver comment says "Test Fixture";
- it is defined in a file whose header states it collects non-pinball games (`bowlgames.c`);
- its long name or driver comment says "Redemption", "Shuffle Alley" or "Coin Dropper".

A title is excluded only when all of its sets are excluded. Otherwise it goes to **review**
when any of these hold: its manufacturer is not Bally, Williams or Midway (community or homebrew
title); the root set's year is not a four-digit year; no manufacturer is stated; the title name
contains "Ticket", "Bowler" or "Shuffle" with no source text that states the machine type; the
root set is a clone of a set outside the WPC catalogue; a set's game data or display layout could
not be linked; a set has no resolvable generation; or its sets fall into different scopes. Otherwise the title takes the scope and group of its root
set. Sets of a title under review are marked `review` unless excluded themselves.

### Release class

Release class is one of `production`, `home`, `prototype`, `regional`, `competition`,
`community-modification`, `unknown`. Rules are regular expressions applied to two texts of the
same ROM set: the long-name label and the driver.c comment. Each match is recorded in
`release_class_basis` with its rule, source text kind and source reference.

| Rule | Class | Matches |
|---|---|---|
| `led-ghost-fix` | community-modification | "LED Ghost Fix" |
| `mod-marker` | community-modification | "MOD" (upper case only) |
| `freewpc` | community-modification | "FreeWPC" |
| `unofficial` | community-modification | "unofficial" |
| `patch`, `bugfix`, `hacked`, `fix-word` | community-modification (weak) | "patch", "bugfix", "hacked", "fix" |
| `prototype` | prototype | "prototype" |
| `competition`, `tournament`, `ifpa`, `papa` | competition | "competition", "tournament", "IFPA", "PAPA" |
| `home` | home | "home" |
| `language` | regional | German, French, Belgian, Canadian, Spanish, Italian, Dutch, Swedish, Japanese |
| `market` | regional | Europe, European, Export |

When several classes match, the primary class follows this order: community-modification,
prototype, competition, home, regional. The others are kept in `release_tags`. Confidence is
`medium` when a non-weak rule for the primary class matches in both texts, `low` otherwise, and
`none` when nothing matches. `high` is reserved for manufacturer records. `production` has no
rule, because no text in the snapshot states it; it can only come from a manual source.

Every revision with class `unknown` or confidence `low` is in the review queue. A bare letter
suffix in a label (`9.4H`, `L-5H`, `H-6`) is not a rule. `twilight-zone@9.4h` is `home` with
`low` confidence only because the driver.c comment says "Home version"; the long name does not.
Labels mentioning Pinball FX, Ultrapin, The Pinball Factory or Coin Play always go to review.

### Origin

`official` when the manufacturer field is Bally, Williams or Midway and the release class is not
community-modification; `community` when the release class is community-modification or the
manufacturer is anything else; `unknown` when no manufacturer is stated. Coverage counts show
official and community separately.

### Accounting

Every textual `WPC_ROMSTART`/`WPC_ROMSTARTNV` occurrence under `src/wpc` (comments included) is
either a catalogued ROM set or an entry in `exceptions.json` with file:line and reason. Nothing
is dropped silently. Commented-out definitions keep their parsed chip facts. A commented-out
definition whose set name is not catalogued appears in the review queue as
`documented-without-simulator-entry`. One whose set name is catalogued but whose first program
chip (size, CRC32, SHA-1) differs from the catalogued set appears as
`commented-program-image-differs`, with both chips; that program image is not catalogued and the
source does not say how it relates to the catalogued set. A commented-out copy with the same chip
is only an exception.

## Rebuild

From the repository root, with the pinned snapshot at `$WPC_PINMAME_ROOT` (the private evidence
root holds it under `upstream/pinmame-3c645a7`):

```sh
PYTHONPATH=src python3 -m wpcmask inventory build \
  --source-root "$WPC_PINMAME_ROOT" --out catalogue \
  --catalogue-date 2026-12-21 --snapshot-label pinmame-3c645a7 \
  --source-repo https://github.com/vpinball/pinmame \
  --source-commit 3c645a73e4747703af85516939927577fa52d113 \
  --evidence-status catalogue/evidence-status.json --manual-revisions catalogue/manual-revisions.json
PYTHONPATH=src python3 -m wpcmask inventory validate --catalogue catalogue
```

The build reads the commit with `git rev-parse HEAD` when the source root is a checkout (lazy
fetching disabled, no optional locks) and refuses a `--source-commit` that disagrees. Without a
`.git` folder `--source-commit` is required. The catalogue date is an argument; the build never
reads the clock. Rebuilding from the same snapshot and the same two hand-maintained inputs gives
byte-identical files. The catalogue date stays 2026-12-21 while the source snapshot is unchanged;
`evidence-status.json` carries its own `as_of` date.

Current-release comparison (full output stays private):

```sh
CUR="$WPC_PRIVATE_ROOT/reports/inventory/pinmame-v3.7.0-1262-22e78fd"
PYTHONPATH=src python3 -m wpcmask inventory build \
  --source-root "$WPC_PRIVATE_ROOT/upstream/pinmame-v3.7.0-1262-22e78fd" --out "$CUR" \
  --catalogue-date 2026-12-21 --snapshot-label pinmame-v3.7.0-1262-22e78fd \
  --source-repo https://github.com/vpinball/pinmame \
  --source-commit 22e78fd5d1a800ca4e12eb5caccbc47fc257d6b3 \
  --evidence-status catalogue/evidence-status.json --manual-revisions catalogue/manual-revisions.json
mkdir -p catalogue/compare/pinmame-v3.7.0-1262-22e78fd
cp "$CUR/summary.json" catalogue/compare/pinmame-v3.7.0-1262-22e78fd/summary.json
PYTHONPATH=src python3 -m wpcmask inventory diff catalogue "$CUR" \
  --out catalogue/compare/3c645a7..v3.7.0-1262-22e78fd.json
```

`build-manifest.json` records the command with placeholders for the two optional inputs and the
SHA-256 of each input file, so a rebuild can check it used the same evidence status and manual
revisions.

Other commands:

- `inventory identify PATH --catalogue catalogue` hashes every file in a ZIP or directory
  (size, CRC32, SHA-1) and matches program chips position by position in catalogue chip order.
  File and archive names are never used. Results: `full-match` (exit 0) only when exactly one
  program image is complete, no program chip of another image is present, and one ROM set with
  that image remains (supporting chips choose only between sets that share the image);
  `conflicting` (3) when several program images are complete, one is complete next to program
  chips of another, or supporting chips do not decide (`complete_images` lists them); `partial`
  (4); `unknown` (5); with size-mismatch and digest-conflict diagnostics. An input with any
  member that cannot be read in full (corrupt, encrypted, unsupported compression, unreadable
  file) is refused with exit 2 and nothing is identified. Run it only on private files; it writes
  nothing unless `--out` is given.
- `inventory view --catalogue catalogue [--scope qualify-first] [--full]` prints the catalogue
  view that `wpcmask record validate`, `match`, `metrics` and `capture check` read with
  `--revisions`: `{"revision_ids": [...]}`, or with `--full`
  `{"revisions": [{"revision_id", "title_id", "romset_ids"}]}`, which also lets those commands
  check titles and ROM sets against the revisions (for example, `capture check --revisions`
  refuses to seal a ROM set the catalogue links to another revision). Tested end to end in
  `tests/inventory/test_view_integration.py`.

## Manual sources

`manual-revisions.json` is the mechanism for revisions known from manufacturer records,
manuals, service bulletins or operator reports that PinMAME does not define. Each item needs a
`manual_revision_id` (`manual-...`), an existing `title_id`, a release label, a release class
with its basis and confidence, and at least one citation (`kind`, `citation`, `date`). Optional:
program chip digests, year, markets, languages, notes. At build time an item whose revision ID
already exists is attached to that revision as a manual source (a disagreeing release class goes
to the review queue); otherwise it becomes a revision with `source_kind` `manual`, which also
goes to the review queue. The file is empty and validated at every build.

## Known gaps

- `release/VPMAlias.txt` was not fetched (decision log D-003; open question Q-004). Upstream
  aliases are not in the catalogue.
- Manufacturer records, game manuals, service bulletins and operator reports have not been
  consulted. No release class is `production` and none has `high` confidence.
- Release classes come from words in emulator source text; they are not verified facts.
- Display equivalence of alias groups has not been reviewed.
- Only `src/wpc/` and `docs/dmd.md` of PinMAME were fetched; nothing outside `src/wpc/` is parsed.
- The comparison release `v3.7.0-1262-22e78fd` is marked as a prerelease upstream; the last
  stable release (3.6.0) has not been compared.
- Evidence counts (identified local sets, revisions captured, scenes labelled, recipes verified)
  are maintained by hand in `evidence-status.json`; its note states what they rest on. Nothing is
  claimed for PIN2DMD, ColorPrism or any device.
- Coverage denominators for scenes and recipes come only from `evidence-status.json`; the build
  does not read `recipes/` or `targets/`. A scene or recipe that nobody has recorded there is not
  in any denominator.
- The generation-date check uses only dates written in `gen.h` comments and driver.c comments.
