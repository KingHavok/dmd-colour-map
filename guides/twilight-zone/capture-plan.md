# Twilight Zone capture plan

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **draft 3, 2026-12-22. The first batch is recorded: the 83 planned runs and 1 supplementary exploratory run (Capture report).** This plan covers 9.2 and 9.4H (Brief §3). Source keys are explained in the [guides index](../README.md#source-keys).

Related: [scene definitions](scene-definitions.md) · [labelling checklist](labelling-checklist.md) · [split plan](split-plan.md) · [missing inputs](missing-inputs.md)

## 1. Principles

| Principle | Source |
|---|---|
| Freeze each run with a complete record; keep originals immutable in private storage | Brief §3.1 |
| Collect the input the detector can see; preserve order, native bytes, timestamps and repeated fields | Brief §3.2 |
| Vary one factor at a time, then combine factors; mark unreachable states and unsuccessful attempts | Brief §3.3 |
| Use the same control schedule across configurations where practical, plus independent unscripted play | Brief §3, last paragraph |
| Align by visible events, because identical switch inputs can lead to different game states | Brief §3, last paragraph |
| Reject corrupted evidence; preserve gaps and reset history at each gap | Brief §3.6 |
| Keep emulated and physical evidence separate | Brief §3.1; DL D-005 |
| Do not change a physical machine's settings without its holder's explicit approval | Brief, kickoff instruction |

## 2. Configurations

| ID | Revision | Configuration | Factor varied from baseline | Status |
|---|---|---|---|---|
| K1 | `twilight-zone@9.2` (`pinmame:tz_92`) | Coin play: adjustments as created by a fresh nonvolatile memory, read back and recorded | Baseline | Captured 2026-12-22: 27 runs |
| K2 | `twilight-zone@9.2` | Free play on; every other adjustment as K1 | Free play only | Captured 2026-12-22: 27 runs. Free play is set inside each run; the service visit is a second difference (DL D-021) |
| K3 | `twilight-zone@9.4h` (`pinmame:tz_94h`) | 9.4H "in its observed home configuration" (Brief §3). The brief reports that a home setup displayed `FREE ONLY` without naming its revision (Brief §2); that it was 9.4H is an inference. How that configuration was reached is unknown. First attempt: fresh nonvolatile memory, as K1. | Revision | Captured 2026-12-22: 27 runs. `FREE ONLY` appears with fresh memory (DL D-022). Whether this is the home configuration is an owner question (DL Q-012) |
| K3x | `twilight-zone@9.4h` | Pricing, free play or the 9.4H-only adjustment that selects `FREE ONLY` changed from K3, one at a time | One adjustment | Exploratory, development only. Captured 2026-12-22: pricing keeps `FREE ONLY` (X01); free play replaces it (X02); turning that adjustment off replaces it with a credit count, and a game still starts without credit (X03, supplementary). `FREE ONLY` is adjustable (DL D-022) |
| — | `twilight-zone@9.4ch` (`pinmame:tz_94ch`) | Not planned | — | Out of scope unless the owner decides otherwise (DL Q-002) |

Each configuration is **established from the recorded adjustments and nonvolatile memory identity**, never from a folder name, file name or display appearance (Brief §1, §3.1).

Further factors from Brief §3.3, read on the display on 2026-12-22 (factory settings, the same on both revisions):
- **Languages:** English, German and French. Runs to capture (S15).
- **Balls per game:** three. **Match:** on. **Extra-ball limits:** factory.
- **Punctuation:** 9.2 ends its credit and free-play text with a full stop; 9.4H does not.
- **Regional pricing:** only the pricing change of X01 was tried.

## 3. Freeze-run record

One record per run, written when the run ends and never edited afterwards. Corrections create a new record that names the old one. The format is a Proposal for the pipeline owner, who decides whether it is carried in the `wpc-capture/0.1` header (for example its provenance section) or kept beside it.

| Field | Content | Required for |
|---|---|---|
| `run_id` | Stable private ID | All |
| `date` | Capture date, passed explicitly | All |
| `operator` | Pseudonym | All |
| `evidence_class` | `emulated` or `physical` | All |
| `revision_id`, `romset_id` | Catalogue IDs | All |
| `program_identity` | Per program chip, in chip order: position, size, digest, whether it matched the catalogue manifest, and any documented transformation | All |
| `emulator` | Name, commit, patch list with digests, build options | Emulated |
| `physical_setup` | Machine pseudonym, capture hardware and firmware, tap point | Physical |
| `clock_source` | Fixed real-time-clock value, host clock or machine clock | All |
| `initial_nvram` | `none` (fresh) or digest and the run it came from | All |
| `adjustments` | Every adjustment that differs from the fresh default, and how it was read (service menu or memory). `unknown` if not read. | All |
| `input_script` | Schedule ID, digest and author | Scripted runs |
| `seed` | Value or digest | Scripted runs |
| `capture_software` | Name, version and digest | All |
| `start_state` | `cold`, `warm` (with source run) or saved state digest | All |
| `outputs` | Per file: representation, byte size, SHA-256 | All |
| `duration` | Fields per representation; emulated microseconds where available | All |
| `exit_reason` | Script end, capacity reached, crash, manual stop | All |
| `loss_counters` | For example `lost_shots`, `lost_events` | Where the representation has them |
| `attempts` | Each attempted state: reached or not, and why | Runs with attempts |
| `integrity` | Pass or fail, with each failed check | All |
| `family_id`, `split` | Assigned by the split manifest, not by the operator | All |

Originals are written once into `WPC_PRIVATE_ROOT/runs/` and made read-only. All analysis uses derived copies.

## 4. Representations to collect

| Representation | What it is | Repeated fields | Time | Planes | Pilot use |
|---|---|---|---|---|---|
| `wpc-lab-probe/v1`, page | Display page snapshot taken when row 0 is scanned | Kept, one per scan | `emulated_us` per shot: microseconds of emulated time, one shot per 8.192 ms row-0 scan (MI-09; verified 2026-12-22 for this project's capture build) | 1 bit per pixel; packing `lsb0`, the reference layout, confirmed on 50 run pairs of both revisions, `lit` plane of the text dump (MI-10, 2026-12-22). One field is one scan: partially shaded dots are lit in only some fields of each display group ([methodology §2.2](../methodology.md#22-what-a-field-is-per-representation)). | Primary input for keys and timing, once display group length and phase per layout (MI-15) are established. Packing (MI-10) and timebase (MI-09) are. |
| `wpc-lab-probe/v1`, shadow | Row-timed reconstruction: row y copied when row y is scanned | Kept | As above | 1 bit per pixel; `rows` gives rows filled | Compared with the page plane; incomplete rows make the field incomplete for this plane |
| `pinmame-dmd-txt/v1` | Brightness-composited levels (observed 0–3), written only when the display changes | **Not kept** | Tick counter: milliseconds of emulated time, written at 60 Hz video frames, trailing the probe page by 0 to 2 frames (MI-09; verified 2026-12-22 for this project's capture build) | Lab-defined derived planes: lit = level > 0, bit0 = level & 1, bit1 = (level >> 1) & 1. Not claimed equal to any device plane. | Layout discovery and scene inventory; not for latency, durations or repeat counts |
| `wpc-capture/0.1` | This project's container format, not a representation: its header keeps the source representation, which labels and records name | As converted | As converted | As converted, with source plane ID | Common input to labelling and evaluation |
| Ribbon capture | Physical display signal | — | — | — | None available |
| Editor recording | For example a PIN2DMD recording | — | — | — | Interoperability tests only ([experiment](../interoperability-experiment.md)) |

Sources: representation definitions as fixed for this project (DL D-006); the [PinMAME display notes](https://github.com/vpinball/pinmame/blob/3c645a73e4747703af85516939927577fa52d113/docs/dmd.md) are background (Brief §3.2). Do not assume one fixed multi-field merge, phase order or timebase works for every game (Brief §3.2).

**Conversions to record.** Every conversion into `wpc-capture/0.1` records the source file digest, source representation, source plane ID (`probe:page`, `probe:shadow`, `dmdtxt:lit`, `dmdtxt:bit0`, `dmdtxt:bit1`), the rule applied, the converter version, and any field dropped, duplicated or merged. A detector, key or metric measured on one plane or representation is not assumed to hold on another (DL D-006).

## 5. Alignment by visible events

Runs with the same schedule are compared segment by segment between visible anchors, never by field index or input time.

| Anchor | Visible event |
|---|---|
| V01 | First attract field after start-up |
| V02 | Credit count or pricing footer changes |
| V03 | First complete live-score field of a game |
| V04 | Player added (layout changes with player count) |
| V05 | Ball number changes |
| V06 | First bonus-count field |
| V07 | First match field |
| V08 | First game-over field |
| V09 | First initials-entry field |
| V10 | Service mode entered or left |

Procedure (Proposal):

1. Mark anchors in each capture and representation independently, as part of labelling.
2. Pair runs of the same schedule across K1, K2 and K3 by their anchor sequences.
3. Where anchor sequences diverge (for example an award on one revision only), stop the comparison at the divergence, resume at the next common anchor, and count the divergence in the report.
4. Two representations of one run are aligned by emulated time only where both timebases are verified; otherwise by anchors.

## 6. Corruption rejection

| Check | `wpc-lab-probe/v1` | `pinmame-dmd-txt/v1` |
|---|---|---|
| Length | File length is exactly 16 + 1432 × `n_shots` + 24 × `n_events` | Each frame is one tick line, 32 lines of exactly 128 characters, one empty line |
| Loss | `lost_shots` = 0 and `lost_events` = 0 | Not recorded by the format: unknown |
| Capacity | `n_shots` above the capture build's capacity rejects the file (12000 for the previous lab's build, 262144 for this project's; the run record states it, DL D-016). `n_shots` equal to the capacity means the run may be truncated: treat the end as a gap (Proposal; the pipeline warns `at-capacity` but does not yet make a gap, [methodology §7](../methodology.md#7-known-differences-from-the-reference-pipeline) KD-8) | — |
| Sequence | `emulated_us` never decreases; a decrease rejects the file. `host_ns` is a host clock and advisory: a decrease is reported as a warning, not a rejection. A decrease in event times is reported as a warning. | Tick values never decrease; a decrease rejects the file (wrap-around behaviour unknown) |
| Values | Shadow `rows` = 32 for a complete reconstructed field; otherwise the shadow plane is unavailable for that field (an incomplete window, counted) | Every character is a decimal digit; a level outside the observed 0–3 is reported |
| End | No trailing bytes | A truncated final frame is excluded and counted |
| Integrity | SHA-256 matches the run record | SHA-256 matches the run record |

Rules (Brief §3.6): a failed file is excluded, not repaired. The reference pipeline's capture adapters ([`src/wpcmask/capture/`](../../src/wpcmask/capture/)) implement checks of this kind. Every known difference from this table is listed in [methodology §7](../methodology.md#7-known-differences-from-the-reference-pipeline) (KD-8 partly aligned; KD-9 aligned 2026-12-21) and reported to the pipeline owner, not ignored. Gaps are preserved, and any detector history is reset at each gap. Episodes touching a gap are ineligible and counted as incomplete windows. Reports state the number of rejected files and excluded windows.

## 7. Run matrix

Codes: **R** required; **A** attempt (record the outcome even if unsuccessful); **O** observe the same inputs, the state may not exist; **—** not planned. "Same schedule" means one input schedule file reused across K1–K3.

| ID | Scenario | Factors exercised | K1 | K2 | K3 | Same schedule |
|---|---|---|---|---|---|---|
| S01 | Cold start, two complete attract cycles, no input | Cold start, attract | R | R | R | Yes |
| S02 | Warm start from S01's final memory, one attract cycle | Warm start | R | R | R | Yes |
| S03 | Credits added one at a time across a width change (one to two digits), then start | Credit changes, credit width | R | O | O | Yes |
| S04 | One player, all balls drained on schedule, to game over and attract | Start, new and later balls, bonus, match, game over | R | R | R | Yes |
| S05 | Two players | Multiplayer layout | R | R | R | Yes |
| S06 | Three players | Multiplayer layout | R | R | R | Yes |
| S07 | Four players | Multiplayer layout | R | R | R | Yes |
| S08 | One player, long game with scoring inputs to cross score digit-count boundaries | Score width | A | A | A | Yes |
| S09 | Earn and play an extra ball | Extra ball | A | A | A | Yes |
| S10 | Beat the lowest high score, enter initials, then attract | Initials, high scores | A | A | A | Yes |
| S11 | Tilt warning and tilt | Tilt | A | A | A | Yes |
| S12 | Enter service mode, view each test, audit and adjustment page without changing values, leave | Tests and operator screens | R | R | R | Yes |
| S13 | Title-specific modes, interruptions and returns to the score | Modes | A | A | A | Yes; schedule to be written by someone with rule knowledge |
| S14 | Coin inserted during a game | Credit change in play | R | O | O | Yes |
| S15 | One run per available language (English, German, French on both revisions) | Language | To capture | To capture | To capture | Yes |
| S16 | Independent unscripted play, multiplayer, at least 20 emulated minutes (Proposal) | Stress | R | R | R | No |
| C01 | Combined: four players, later balls, credit change, two attract cycles | Combination | R | R | R | Yes |

## 8. How the imported runs map onto the matrix

The previous lab's emulated Twilight Zone runs have been copied read-only into the private evidence root. They are **development data only** (DL D-005, DL Q-007; [split plan](split-plan.md#6-why-imported-runs-are-development-only)). The facts below come from the corpus inventory of 2026-12-21 (Corpus report); everything else is **to establish** by labelling. Identity was decided from content, never from folder, file or archive names (Brief §1).

| Fact (Corpus report) | Value |
|---|---|
| Import directories and run folders | 53 import directories holding 120 run folders; emulated, patched headless PinMAME, one fixed real-time-clock value in every run, scripted keyboard inputs (§1, §3) |
| Emulated frames requested | 5,000 in 67 capture records, 2,800 in 2 (§3). The 51 start-up runs have no capture record. |
| Capture records | 69, with program SHA-1; 67 also carry emulator, script and seed digests, 2 carry none (§3) |
| `pinmame-dmd-txt/v1` files | 120, one per run folder; 47 unique contents (§1) |
| `wpc-lab-probe/v1` files | 69, one per run with a capture record; 45 unique display sequences (§1, §6) |
| Program identity | 69 runs identified, basis both (capture record digest and the archive at the recorded ROM path agree): 51 on `twilight-zone@9.2` (`pinmame:tz_92`), 18 on `twilight-zone@9.4h` (`pinmame:tz_94h`). 51 start-up runs are provisional, associated with an archive by location only: 41 on 9.2, 10 on 9.4H. All 41 unique archive contents are `full-match` (§2). |
| Per revision | 9.2: 92 runs, 92 dump files, 36 unique. 9.4H: 28 runs, 28 dump files, 11 unique. The import manifest's per-set attribution agrees with the identity above (§2, §4). |
| Scenario classes | From the capture records: challenge 38, idle 11, scripted 11, alternate 7, other 2. The 51 runs without a record are classed `start-up` from their content. 9.2: start-up 41, challenge 34, idle 6, scripted 6, alternate 4, other 1. 9.4H: start-up 10, idle 5, scripted 5, challenge 4, alternate 3, other 1 (§3, §4). |
| Session families | One family under the [split plan §1](split-plan.md#1-session-families) relations: 5 input scripts are used on both revisions, by 82 runs (§7) |
| Physical captures | None |
| 9.4CH runs | None |
| Configuration | Pricing, free play, credits and players are **unknown – to establish** for every run: no plain-text file states them, the emulator configuration files are binary and NVRAM content was not interpreted (§8) |

| Matrix item | Imported evidence | Status |
|---|---|---|
| Revision per run | Program identity from content (above); a revision is never inferred from folder or file names (Brief §1) | 69 runs identified; the 51 provisional start-up runs do not count towards revisions captured |
| K1 / K2 / K3 per run | Folder names hint at configuration; names are not evidence | Unknown |
| S01, S02 start and attract | Scenario classes `start-up`, `idle`. Each revision's start-up runs end in the NVRAM state that most other runs start from (Corpus report §7). | To establish by labelling |
| S03, S14 credit changes | None stated | To establish |
| S04–S07 player counts | Folder names hint at player counts; names are not evidence | To establish |
| Later balls | Folder names hint at later balls; names are not evidence | To establish |
| S08–S11, S13 | Scenario classes `challenge`, `scripted`, `alternate`, `other` | To establish |
| S12 service | Folder names hint at service screens; names are not evidence | To establish |
| Paired runs and families | All 120 runs form one session family (Corpus report §7) | Development only; no independent family exists |
| Repeats | 73 of the 120 dump files duplicate another file's content: 56 of 92 on 9.2, 17 of 28 on 9.4H. No dump content occurs on both revisions (Corpus report §6). | Identical content counts once and stays in one family |
| Capture validity | Corruption checks (§6) run 2026-12-21: 120 of 120 text dumps and 69 of 69 probes accepted. Each probe has one incomplete window (the final shot's shadow plane); 4 probes carry a warning that event time decreased once (Corpus report §5). | Done |
| S15, S16, C01 | None known | Not covered |

## 9. New runs required

All new runs use schedules and seeds written for this project, not the previous lab's scripts. Each run writes both probe and text-dump representations if the capture build supports it; both files belong to one session family. Counts are Proposals to be reviewed against development yields.

| Set | Runs | Per configuration | Total | Purpose |
|---|---|---|---|---|
| Development | S01–S14 and S16 (S15 to capture: languages are established) | 15 | 45 for K1–K3 | Discovery, layout inventory, label rehearsal, measuring display groups (MI-15) and timebases (MI-09) |
| Exploratory | K3x: pricing changed; free play toggled | — | 2 | Whether `FREE ONLY` is adjustable on 9.4H |
| Validation | C01 with a new seed; one unscripted session | 2 | 6 | Candidate selection |
| Transfer | 3 independent families, each in one configuration only: one C01-style schedule with its own seed, written by a different person or generator seed, and two unscripted sessions | 3 or more | 9 or more | One evaluation of unchanged detectors from the other revision (T1) or from K1 (configuration stability on K2) ([split plan §4](split-plan.md#4-transfer-tests)) |
| Held-out test | As transfer, with different schedules and seeds | 3 or more | 9 or more | One evaluation of the frozen candidates for the G2 claim ([split plan §2](split-plan.md#2-splits)) |
| Reserve held-out | As held-out, with different schedules and seeds; captured and labelled with the held-out set | 3 or more | 9 or more | Opened only after the held-out set of the same configuration is burned |

**Recorded 2026-12-22** (Capture report): 84 runs, all accepted by the §6 checks.
- Development: 48. One C01 run with a fixed development seed adds one per configuration.
- Exploratory: 3. X03 is supplementary (DL D-022).
- Validation 6, transfer 9, held-out 9, reserve 9.

**Held-out yield.** The provisional gate needs 30 eligible positive episodes and 100 deliberately confusable negative episodes per revision and configuration (Brief §7). Each ball normally starts a live-score episode. In the development runs each ball drained in normal play ended with a bonus count on both revisions; a tilted ball (S11) drained with none (2026-12-22). The ball count is three, so a four-player game gives at least 12 positive episodes and one bonus-count negative episode for each ball drained in normal play: at least 12 if no ball is tilted. Attract cycles supply further negatives; their page count is to establish. In validation and sealed runs, only episodes that begin after the first body input count (DL D-026). From the schedules alone, every validation and sealed cell plans at least 33 balls (Capture report §5). Negatives are counted at labelling. If the planned transfer, held-out or reserve sessions do not reach the yield, add sessions **before** looking at any detector result on them.

**Physical captures.** None are available. If a hardware holder can help, the priority is S01, S03, S04–S07 and S16 on each revision available, recorded with a named capture device. Physical evidence is reported separately from emulated evidence.

## 10. Recording unreachable states and failed attempts

For every **A** or **O** cell, the run record's `attempts` list states what was tried, whether the state was reached, and why not if it was not. An unreached state is reported as unreached, not as absent from the game (Brief §3.3).
