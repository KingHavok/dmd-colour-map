# Twilight Zone pilot: missing inputs

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **2026-12-22, revised after the first capture batch (Capture report); MI-07 answered and MI-28 added the same day (DL D-026, D-027); MI-28 recorded later that day (DL D-029, D-030).** Earlier revision: 2026-12-21, after milestone 1 and the corpus inventory (Corpus report). What milestones 2 (Twilight Zone) and 3 (author use) still need, why, and who can supply it (Brief §9, first work session, step 4). Source keys are explained in the [guides index](../README.md#source-keys).

Related: [capture plan](capture-plan.md) · [split plan](split-plan.md) · [interoperability experiment](../interoperability-experiment.md) · [decision log](../../docs/decision-log.md)

## 1. What exists now

| Item | State |
|---|---|
| Catalogue entries for `tz_92` and `tz_94h` | First [catalogue](../../catalogue/README.md) build generated 2026-12-21: 32 Twilight Zone sets, matching PinMAME `tz.c:513–544`. Release classes are rule-based and in its review queue where low-confidence. Program images: chip sizes and digests as PinMAME declares them. The 41 unique archive contents that came with the imported runs were checked with `inventory identify`: all `full-match`, 30 for `pinmame:tz_92` and 11 for `pinmame:tz_94h` (Corpus report §2). |
| Synthetic reference pipeline | Built (milestone 1): capture readers, record validator, baseline matcher and metrics; the milestone 1 exit tests pass (`tests/synthetic/test_milestone1_exit.py`). Invented reference targets only; no compatibility is claimed (DL D-007). |
| Scene definitions, labelling checklist, capture and split plans, draft author sheet | Drafts in this folder; each page's status line gives its draft and date |
| Imported emulated runs from the previous lab | Copied privately; **development data only** (DL D-005). Inventoried: 120 runs, 69 identified from content and 51 provisional, all captures accepted by the corruption checks, one session family (Corpus report) |
| New runs for this project | 84 emulated runs recorded 2026-12-22: the 83 of the frozen run plan ([capture plan §9](capture-plan.md#9-new-runs-required) plus one C01 development run per configuration) and 1 supplementary exploratory run. All accepted. Known configuration. 35 session families, including the imported family; 27 are sealed and 6 validation; the owner accepted the seeded generators as their independent schedule writer (DL D-026) (Capture report) |
| Labels | None |
| Physical captures | None |
| Second reviewer | Not named (DL Q-005) |
| Editor and device builds for testing | Not named (DL Q-006) |

## 2. Missing for milestone 2 (Twilight Zone)

| ID | Missing input | Why it matters | Who can supply it |
|---|---|---|---|
| MI-01 | **Resolved 2026-12-21 (DL D-016); used by all 84 new runs 2026-12-22.** Program images for `tz_92` and `tz_94h`, each chip verified by size and digest against the catalogue manifest. The owner approved their use (DL D-016). | Every new run needs a verified program identity (Brief §1, §3.1). The program chips of both sets are verified in the imported archives (Corpus report §2); 39 of the 41 archive contents hold the program chip only, and the 2 that also hold all 3 supporting chips are not referred to by any run. The owner approved the program images on 2026-12-21 (DL D-016). | Owner |
| MI-02 | **Resolved 2026-12-21 (DL D-016); used by all 84 new runs 2026-12-22.** A capture build: PinMAME at a recorded commit with documented patches, able to write a per-scan representation with loss counters, control the real-time clock and replay scripted inputs. Built privately and checked against an imported run (DL D-016). | Without it no new run can be recorded; representation must match across runs (DL D-006) | Owner, with the pipeline builder |
| MI-03 | **Resolved for new runs 2026-12-22.** A way to read adjustments and identify nonvolatile memory for each run. Each new run starts with no memory (or a recorded one) and sets its own adjustments. The S12 runs of K1, K2 and K3 read them back on the display; each K3x run shows its one change in its own preamble (DL D-017, D-023). Imported runs stay unknown. | Configurations are not established for any existing run | Owner, with the pipeline builder |
| MI-04 | **Partly answered 2026-12-22.** In emulation, 9.4H with fresh memory shows `FREE ONLY`, selected by a 9.4H-only feature adjustment (DL D-022). With that adjustment off, a frozen run (X03) played a game with no coin. With it on, the frozen K3 runs insert coins first; only a scratch run, not frozen, began a game with no coin. Still open: which revision the home setup that displayed `FREE ONLY` ran (Brief §2 does not say; this plan infers 9.4H from Brief §3); how that setup's pricing, free-play and other adjustments were set, and whether it matches the fresh-memory K3 (DL Q-012); whether a real 9.4H behaves as the emulation does, including whether coin play exists; the release class of 9.4H (one unverified source: a comment at PinMAME `driver.c:3106`) | Defines configuration K3 and whether 9.4H coin play exists | Owner; manufacturer revision records or operator reports |
| MI-05 | **Partly answered 2026-12-22.** Ball count, extra-ball, match and language settings available on each revision. Factory settings on both: three balls, match on, three languages. S15 runs not yet captured. | Episode yield, run matrix rows S09 and S15 | Owner; manuals |
| MI-06 | A second reviewer | Labels need independent adjudication before any candidate (Brief §3.4, §7) | Owner (DL Q-005) |
| MI-07 | **Answered 2026-12-22 for the first batch:** the owner accepted seeded generators with operating-system seeds as the schedule source for its 33 validation and sealed runs (DL D-018, D-026). Later batches use them under DL D-018 until the owner names a person. | These sets must have unseen seeds and schedules (Brief §3.5; [split plan §3](split-plan.md#3-what-is-reserved)) | Owner or second reviewer |
| MI-08 | A schedule for title-specific modes and returns to the score (S13). The recorded S13 tours the simulator's shot keys without rule knowledge; Greed mode was not reached. | Mode screens are likely confusers; none is enumerated yet | Owner or a Twilight Zone player |
| MI-09 | **Resolved for this project's capture build 2026-12-22:** text-dump ticks are emulated milliseconds; probe `emulated_us` values are emulated microseconds (Capture report §8). Not real-machine time. A verified timebase for each representation: the `pinmame-dmd-txt/v1` tick unit, and whether the probe's `emulated_us` is microseconds of emulated time | Latency in milliseconds and the trigger window budget depend on it | Pipeline builder, with the capture build |
| MI-10 | **Resolved for this project's capture build 2026-12-22:** `lsb0` is the unique best layout on 50 of 50 development run pairs, both revisions, page and shadow planes. Only the text dump's `lit` plane was compared (Capture report §8). A test result confirming that `wpc-lab-probe/v1` bit packing matches the reference target, for example by comparing a probe file with a text dump of the same run | Keys derived from probe captures are meaningless until confirmed. First result, 2026-12-21: on **one** imported probe and text-dump pair, `capture compare-packing` found `lsb0` (the reference layout) the unique best layout for both the page and shadow planes (`tests/unit/test_private_packing.py`, run with private inputs). Repeated 2026-12-22 on 50 development run pairs of both revisions (Capture report §8). | Pipeline builder |
| MI-11 | A private field-by-field viewer for labelling | Labellers must place boundaries to the field | Pipeline builder |
| MI-12 | Decisions: trigger window budget for the pilot tint (proposed 250 ms) and whether early activations count as false | Gates cannot be evaluated without them ([scene definitions §5.3](scene-definitions.md#53-trigger-window-by-intended-effect-proposal-owner-decision-needed), [methodology §2.1](../methodology.md#21-classifying-each-activation-proposal)) | Owner |
| MI-13 | Decisions on 9.4CH (DL Q-002) and on imported runs (DL Q-007) | Scope and split assignment | Owner |
| MI-14 | Physical captures on a real Twilight Zone, with a named capture device | Optional for milestone 2; needed before any claim about real machines | Hardware holder |
| MI-15 | The display group length G and phase order of each Twilight Zone layout on the per-scan probe planes (WPC shades with sequences of 1, 2 or 3 frames, PinMAME `dmd.md:57–60`) | Episode boundaries, the fallback window and `merge_gap` depend on it; per-scan results are unavailable for gates until it is measured ([methodology §2.2](../methodology.md#22-what-a-field-is-per-representation)) | Pipeline builder, from development captures (the imported probe files may be used: they are development data) |
| MI-16 | Pipeline changes or answers for the open items KD-1, KD-2, KD-3, KD-6, KD-8 and KD-12 (robust timebase fit), the layout ID question KD-10 and the matcher question KD-11 ([methodology §7](../methodology.md#7-known-differences-from-the-reference-pipeline); [recipe lifecycle §2.1](../../recipes/README.md#21-how-each-state-is-written-in-a-record-proposal)) | Until then reports must correct these by hand | Pipeline builder |
| MI-17 | **Resolved 2026-12-21** (DL D-016). Approval of the larger capture budget: transfer and reserve held-out sets add at least 18 sessions, at least 80 in all ([capture plan §9](capture-plan.md#9-new-runs-required)) | Without them a failed transfer test or a failed G2 attempt leaves no clean set for the next claim ([split plan §2](split-plan.md#2-splits)) | Owner |
| MI-28 | Emulated captures of more WPC titles, to set the timebase residual tolerance (KD-12) from more than one game. **Recorded 2026-12-22 (DL D-028 to D-030): 16 development runs of eight Fliptronics titles, one revision each, and 2 more of The Getaway L-2 ([multi-title report](../../reports/2026-12-22-multititle-timebase.md)).** 18 other production revisions of these titles were not available locally then. They have since been obtained for the mask maps (DL D-033), with more revisions of The Getaway, Twilight Zone and The Addams Family Gold, and with Hurricane, The Party Zone, League Champ and Strike Master. No such capture has been made from them. None is available for pre-Fliptronics dot matrix, DCS, Security or WPC-95 titles | The tolerance decides which text-to-probe pairs count as chance matches; set from one game, it may not hold for others (DL D-027, Q-017) | Pipeline builder: the rule chosen for emulated captures, not built yet (DL D-032). Owner: program images for other revisions and generations; real-machine captures for a tolerance without a shared clock |

## 3. Missing for milestone 3 (author use)

| ID | Missing input | Why it matters | Who can supply it |
|---|---|---|---|
| MI-21 | A named PIN2DMD editor build (version, build date, build number) with the tester's own licence | Editor columns stay untested without it (Brief §6) | Hardware holder or author (DL Q-006) |
| MI-22 | A named original device: board model and revision, firmware version; and a named ColorPrism build if it is to be covered | Device column stays untested (Brief §6, §7) | Hardware holder (DL Q-006) |
| MI-23 | An input path for the device test: a real Twilight Zone machine or an emulator-fed path | Emulator-fed and real-machine results are recorded separately (Brief §7) | Hardware holder |
| MI-24 | A second author with their own recording and artwork | Milestone 3 exit test: a second author repeats the workflow (Brief §9) | Owner |
| MI-25 | A witness for the device test | Milestone 3 asks for a separately witnessed device test where available (Brief §9) | Owner or hardware holder |
| MI-26 | *Dropped 2026-12-24: not needed for this project* | — | — |
| MI-27 | Owner approval before any material is sent to a second author or tester | Nothing leaves the project without approval (Brief §8) | Owner |

## 4. Next decision that needs hardware or data

**Milestone 2:** the runs are recorded. The owner now needs to decide:
1. Whether to review the proposed gates and the window budget before any sealed set is labelled (DL Q-015; MI-12). The brief asked for this review before the final test set was collected (DL D-025).
2. Who reviews labels (DL Q-005; MI-06).
3. Whether the fresh-memory 9.4H is the home configuration (DL Q-012). Reading that setup's adjustments would answer it.
4. Whether to capture with sound enabled, to remove the 9.2 sound-board fault report (DL Q-013; DL D-024).
5. Whether later configurations should differ by one factor only (DL Q-014; DL D-021).

Until then, development work continues on the new development runs: the labelling viewer (MI-11), display group length (MI-15) and label rehearsal. No transfer or held-out evaluation is possible before the sealed sets are labelled and second-reviewed.

Answered 2026-12-22: seeded generators are the independent schedule source for the first batch's validation and sealed sets (DL Q-011, D-026; MI-07). The lead applies the pre-body exclusion (DL D-025) and the constant-file rule (DL D-023) under that answer; the owner may overrule either.

**Milestone 3:** name the PIN2DMD editor build and the device (board, firmware, input path) available for the [interoperability experiment](../interoperability-experiment.md) (MI-21 to MI-23).
