# Catalogue coverage

Catalogue date: **2026-12-21**. Source: PinMAME snapshot `pinmame-3c645a7` (commit `3c645a73e4747703af85516939927577fa52d113`). Built by `wpcmask.inventory` 0.2.0.

These are catalogue counts taken from emulator source definitions. The evidence columns (identified local sets, revisions captured, scenes labelled, recipes verified) come only from `evidence-status.json`, which the lead maintains by hand; nothing else here is validated. A revision counts as captured when that file lists it, whatever the kind of capture; the evidence status note below says what the current entries rest on. A catalogue entry can have zero recordings.

Generated file. Rebuild with the command in `build-manifest.json`; do not edit by hand.

## Release counts (BRIEF section 1)

Every cell is *count of denominator*. Catalogue columns use the whole catalogue as denominator. Identified sets and captured revisions use the row's own catalogue entries. Scenes labelled use the scenes recorded in `evidence-status.json` (defined or labelled) that name a revision of the row; recipes verified use the recipes recorded there (defined or verified) for the row's revisions, counted per target. Scopes follow decision log D-001; origin separates official releases from community modifications and community titles.

| Scope | Origin | Titles | Known program revisions | Revision records | Emulator sets | Identified local sets | Revisions captured | Scenes labelled | Recipes verified by target |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| qualify-first | official | 14 of 61 | 78 of 483 | 79 of 495 | 79 of 495 | 47 of 79 | 11 of 79 | 0 of 15 | 0 of 0 (no target verified) |
| qualify-first | community | 0 of 61 | 93 of 483 | 93 of 495 | 93 of 495 | 0 of 93 | 0 of 93 | 0 of 0 | 0 of 0 (no target verified) |
| qualify-first | all | 14 of 61 | 171 of 483 | 172 of 495 | 172 of 495 | 47 of 172 | 11 of 172 | 0 of 15 | 0 of 0 (no target verified) |
| tracked-separately | official | 30 of 61 | 168 of 483 | 176 of 495 | 176 of 495 | 0 of 176 | 0 of 176 | 0 of 0 | 0 of 0 (no target verified) |
| tracked-separately | community | 0 of 61 | 89 of 483 | 91 of 495 | 91 of 495 | 0 of 91 | 0 of 91 | 0 of 0 | 0 of 0 (no target verified) |
| tracked-separately | all | 30 of 61 | 257 of 483 | 267 of 495 | 267 of 495 | 0 of 267 | 0 of 267 | 0 of 0 | 0 of 0 (no target verified) |
| review | official | 1 of 61 | 1 of 483 | 1 of 495 | 1 of 495 | 0 of 1 | 0 of 1 | 0 of 0 | 0 of 0 (no target verified) |
| review | community | 1 of 61 | 1 of 483 | 1 of 495 | 1 of 495 | 0 of 1 | 0 of 1 | 0 of 0 | 0 of 0 (no target verified) |
| review | all | 2 of 61 | 2 of 483 | 2 of 495 | 2 of 495 | 0 of 2 | 0 of 2 | 0 of 0 | 0 of 0 (no target verified) |
| excluded | official | 14 of 61 | 28 of 483 | 29 of 495 | 29 of 495 | 2 of 29 | 0 of 29 | 0 of 0 | 0 of 0 (no target verified) |
| excluded | community | 1 of 61 | 25 of 483 | 25 of 495 | 25 of 495 | 0 of 25 | 0 of 25 | 0 of 0 | 0 of 0 (no target verified) |
| excluded | all | 15 of 61 | 53 of 483 | 54 of 495 | 54 of 495 | 2 of 54 | 0 of 54 | 0 of 0 | 0 of 0 (no target verified) |
| all | official | 59 of 61 | 275 of 483 | 285 of 495 | 285 of 495 | 49 of 285 | 11 of 285 | 0 of 15 | 0 of 0 (no target verified) |
| all | community | 2 of 61 | 208 of 483 | 210 of 495 | 210 of 495 | 0 of 210 | 0 of 210 | 0 of 0 | 0 of 0 (no target verified) |
| all | unknown | 0 of 61 | 0 of 483 | 0 of 495 | 0 of 495 | 0 of 0 | 0 of 0 | 0 of 0 | 0 of 0 (no target verified) |
| all | all | 61 of 61 | 483 of 483 | 495 of 495 | 495 of 495 | 49 of 495 | 11 of 495 | 0 of 15 | 0 of 0 (no target verified) |

Known program revisions count distinct program images (ordered program chips by size, CRC32 and SHA-1). Revision records count one record per emulator set; sets that share a program image are linked as candidate display-equivalent aliases (11 groups, all unreviewed).

Evidence status: ROM sets tz_92 and tz_94h were identified by the size and checksums of their program chips. Revisions 9.2 and 9.4H were captured in 84 new emulated runs of known configuration, recorded 2026-12-22 with this project's capture build, all accepted by the integrity checks (decision D-020), and earlier in imported previous-lab emulated runs (development data only, decision D-005). The other 47 ROM sets that the mask maps cover (decision D-033) were identified the same way. One revision each of eight other Fliptronics titles was captured in 16 emulated development runs recorded 2026-12-22 for the timebase tolerance (decisions D-027, D-028, D-029), with a second revision of The Getaway in 2 more (decision D-030), all accepted by the integrity checks; no scene is defined for those titles. The defined scenes are draft pilot definitions; none is labelled and no recipe is verified.

## Scope groups

| Group | Titles | Emulator sets |
|---|---:|---:|
| none | 15 | 0 |
| wpc-alphanumeric | 0 | 41 |
| wpc-dcs | 5 | 75 |
| wpc-dmd | 2 | 32 |
| wpc-fliptronics | 13 | 149 |
| wpc-security | 10 | 100 |
| wpc95 | 14 | 82 |
| wpc95-dcs | 2 | 16 |

Groups `wpc-dmd` and `wpc-fliptronics` are qualify-first. `wpc-dcs`, `wpc-security`, `wpc95-dcs` and `wpc95` are tracked separately until their display paths are checked. Group `none` covers titles or sets whose scope is under review or excluded without a generation group.

## Titles: qualify-first (14)

| Title | Model | Group | Origin | Emulator sets | Program images |
|---|---|---|---|---:|---:|
| Black Rose (`black-rose`) | WPC-213 | wpc-fliptronics | official | 8 | 8 |
| Bram Stoker's Dracula (`bram-stokers-dracula`) | WPC-501 | wpc-fliptronics | official | 5 | 5 |
| Creature from the Black Lagoon (`creature-from-the-black-lagoon`) | WPC-218 | wpc-fliptronics | official | 8 | 8 |
| Doctor Who (`doctor-who`) | WPC-206 | wpc-fliptronics | official | 6 | 6 |
| Fish Tales (`fish-tales`) | WPC-505 | wpc-fliptronics | official | 9 | 9 |
| Gilligan's Island (`gilligans-island`) | WPC-203 | wpc-dmd | official | 9 | 9 |
| Hurricane (`hurricane`) | WPC-512 | wpc-fliptronics | official | 3 | 3 |
| Terminator 2: Judgment Day (`terminator-2-judgment-day`) | WPC-513 | wpc-dmd | official | 20 | 19 |
| The Addams Family (`the-addams-family`) | WPC-217 | wpc-fliptronics | official | 21 | 21 |
| The Addams Family Special Collectors Edition / Gold (`the-addams-family-special-collectors-edition-gold`) | WPC-538 | wpc-fliptronics | official | 9 | 9 |
| The Getaway: High Speed II (`the-getaway-high-speed-ii`) | WPC-504 | wpc-fliptronics | official | 14 | 14 |
| The Party Zone (`the-party-zone`) | WPC-204 | wpc-fliptronics | official | 9 | 9 |
| Twilight Zone (`twilight-zone`) | WPC-520 | wpc-fliptronics | official | 32 | 32 |
| White Water (`white-water`) | WPC-518 | wpc-fliptronics | official | 19 | 19 |

## Titles: tracked-separately (30)

| Title | Model | Group | Origin | Emulator sets | Program images |
|---|---|---|---|---:|---:|
| Attack From Mars (`attack-from-mars`) | WPC-541 | wpc95 | official | 10 | 10 |
| Cactus Canyon (`cactus-canyon`) | WPC-566 | wpc95 | official | 5 | 5 |
| Cirqus Voltaire (`cirqus-voltaire`) | WPC-562 | wpc95 | official | 7 | 7 |
| Congo (`congo`) | WPC-550 | wpc95 | official | 5 | 4 |
| Corvette (`corvette`) | WPC-536 | wpc-security | official | 10 | 10 |
| Demolition Man (`demolition-man`) | WPC-528 | wpc-dcs | official | 20 | 20 |
| Dirty Harry (`dirty-harry`) | WPC-530 | wpc-security | official | 3 | 3 |
| Indiana Jones: The Pinball Adventure (`indiana-jones-the-pinball-adventure`) | WPC-517 | wpc-dcs | official | 15 | 15 |
| Indianapolis 500 (`indianapolis-500`) | WPC-526 | wpc-security | official | 3 | 3 |
| Jack*Bot (`jack-bot`) | WPC-551 | wpc95-dcs | official | 5 | 5 |
| Johnny Mnemonic (`johnny-mnemonic`) | WPC-542 | wpc-security | official | 3 | 3 |
| Judge Dredd (`judge-dredd`) | WPC-220 | wpc-dcs | official | 12 | 12 |
| Junk Yard (`junk-yard`) | WPC-552 | wpc95 | official | 4 | 4 |
| Medieval Madness (`medieval-madness`) | WPC-559 | wpc95 | official | 7 | 7 |
| Monster Bash (`monster-bash`) | WPC-565 | wpc95 | official | 4 | 4 |
| NBA Fastbreak (`nba-fastbreak`) | WPC-553 | wpc95 | official | 8 | 6 |
| No Fear: Dangerous Sports (`no-fear-dangerous-sports`) | WPC-525 | wpc-security | official | 9 | 9 |
| No Good Gofers (`no-good-gofers`) | WPC-561 | wpc95 | official | 4 | 4 |
| Popeye Saves The Earth (`popeye-saves-the-earth`) | WPC-522 | wpc-dcs | official | 6 | 6 |
| Red and Ted's Road Show (`red-and-teds-road-show`) | WPC-524 | wpc-security | official | 15 | 15 |
| Safe Cracker (`safe-cracker`) | WPC-903 | wpc95 | official | 10 | 8 |
| Scared Stiff (`scared-stiff`) | WPC-548 | wpc95 | official | 8 | 7 |
| Star Trek: The Next Generation (`star-trek-the-next-generation`) | WPC-523 | wpc-dcs | official | 20 | 20 |
| Tales of the Arabian Nights (`tales-of-the-arabian-nights`) | WPC-547 | wpc95 | official | 5 | 5 |
| The Champion Pub (`the-champion-pub`) | WPC-563 | wpc95 | official | 3 | 3 |
| The Flintstones (`the-flintstones`) | WPC-529 | wpc-security | official | 10 | 8 |
| The Shadow (`the-shadow`) | WPC-532 | wpc-security | official | 20 | 20 |
| Theatre of Magic (`theatre-of-magic`) | WPC-539 | wpc-security | official | 12 | 12 |
| WHO Dunnit (`who-dunnit`) | WPC-544 | wpc95-dcs | official | 10 | 8 |
| World Cup Soccer (`world-cup-soccer`) | WPC-531 | wpc-security | official | 14 | 14 |

## Titles: review (2)

| Title | Model | Group | Origin | Emulator sets | Program images |
|---|---|---|---|---:|---:|
| Rush (`rush`) | not stated | wpc-fliptronics | community | 1 | 1 |
| Ticket Tac Toe (`ticket-tac-toe`) | WPC-905 | wpc95 | official | 1 | 1 |

## Excluded titles (15)

- Addams Family Values (Coin Dropper) (`addams-family-values-coin-dropper`): file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games; name or driver comment says 'Coin Dropper'; name or driver comment says 'Redemption'
- Cheech & Chong: Road-Trip'pin (`cheech-and-chong-road-trippin`): alphanumeric display generation (GEN_WPCALPHA_2); display layout disphd has no dot matrix
- Dr. Dude (`dr-dude`): alphanumeric display generation (GEN_WPCALPHA_1); display layout disp16oneline has no dot matrix
- Funhouse (`funhouse`): alphanumeric display generation (GEN_WPCALPHA_2); display layout wpc_dispAlpha has no dot matrix
- Harley-Davidson (`harley-davidson`): alphanumeric display generation (GEN_WPCALPHA_2); display layout disphd has no dot matrix
- Hot Shot Basketball (`hot-shot-basketball`): file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games
- League Champ (`league-champ`): file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games; name or driver comment says 'Shuffle Alley'
- Phantom Haus (`phantom-haus`): display layout wpc_dispDMD64 is 128x64, not 128x32
- Slugfest (`slugfest`): file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games
- Strike Master (`strike-master`): file header states it collects bowlers, shuffle alleys, pitch-and-bat and other non-pinball games
- The Machine: Bride of Pinbot (`the-machine-bride-of-pinbot`): alphanumeric display generation (GEN_WPCALPHA_2); display layout wpc_dispAlpha has no dot matrix
- WPC Test Fixture: Alphanumeric (`wpc-test-fixture-alphanumeric`): alphanumeric display generation (GEN_WPCALPHA_2); display layout wpc_dispAlpha has no dot matrix; name or driver comment states a test fixture
- WPC Test Fixture: DMD (`wpc-test-fixture-dmd`): name or driver comment states a test fixture
- WPC Test Fixture: Security (`wpc-test-fixture-security`): name or driver comment states a test fixture
- WPC Test Fixture: WPC-95 (`wpc-test-fixture-wpc-95`): name or driver comment states a test fixture

Platform-level exclusions (other hardware families present under `src/wpc`): 134 entries in `exclusions.json`, each with reason "not WPC".

## Accounting

- `WPC_ROMSTART`/`WPC_ROMSTARTNV` occurrences in the snapshot: 516; catalogued as ROM sets: 495; listed in `exceptions.json`: 21.
- Exceptions: 21 (commented-out-rom-definition 17, macro-definition 2, template-placeholder 2).
- Review queue: 315 (chip-digest-incomplete 1, commented-program-image-differs 9, display-equivalence-unreviewed 11, documented-without-simulator-entry 12, generation-date-conflict 3, generation-differs-within-title 2, label-needs-review 20, multiple-roots 1, parent-outside-catalogue 1, release-class-low-confidence 46, release-class-unknown 203, title-scope-review 2, year-unknown 4).
- Release classes: community-modification 201, competition 2, home 13, prototype 52, regional 24, unknown 203.

