# Methodology

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../maps/README.md).

Status: **draft 3, 2026-12-22 (Latency row, evidence status, KD-3 and new KD-12 updated after the first capture batch; KD-12 then partly resolved by a least-squares fit that rejects chance matches, with over-rejection still open; KD-12 evidence from eight more titles added the same day).** Measures, counting rules, proposed pilot gates, the discovery workflow, the transfer rule, evidence levels and known differences from the reference pipeline. Gates are **working criteria to review before the final test set is collected** (Brief §7). Source keys are explained in the [guides index](README.md#source-keys).

Related: [split plan](twilight-zone/split-plan.md) · [labelling checklist](twilight-zone/labelling-checklist.md) · [recipe lifecycle](../recipes/README.md) · [reports](../reports/README.md)

## 1. Terms

| Term | Meaning | Source |
|---|---|---|
| Field | One element of a capture's field sequence, for one representation and plane. What one field is differs by representation (§2.2). | Label format `wpc-labels/0.1` |
| Display group | The run of consecutive fields over which the game shows one shaded image: G fields on per-scan planes, one field on change-only text dumps (§2.2) | Proposal; PinMAME `dmd.md:57–60` |
| Episode | One independently labelled occurrence of a scene with an acceptable trigger window | Brief §7 |
| Eligible episode | An episode labelled `eligible: true`. The labelling rules allow that only when it is complete (not truncated by the capture start or end, not crossing a gap) and its confidence is `high` or `medium`. The pipeline does not check the confidence rule (§7, KD-2). | [Labelling checklist](twilight-zone/labelling-checklist.md#5-confidence-scale-proposal) |
| Trigger window | `[first_safe_field, last_acceptable_start_field]`, inclusive | Label format `wpc-labels/0.1` |
| Intended effect | Declared before testing; for the pilot, a live-score tint where repeats are allowed | Brief §7; [scene definitions §5.3](twilight-zone/scene-definitions.md#53-trigger-window-by-intended-effect-proposal-owner-decision-needed) |
| Hit | A field in which a detector record's key matches | Proposal |
| Activation | Hits grouped according to documented target behaviour | Brief §7 |
| Raw hits | Count of hits before grouping, always reported | Brief §7 |

**Activation grouping for the reference replay (Proposal).** An activation is a maximal run of hits of one record inside one capture segment, in which at most `merge_gap` consecutive non-matching fields may sit between two hits. A gap always ends it, so history resets at each gap (Brief §3.6). `merge_gap` is declared in every report. It is 0 on change-only text dumps, and at least G − 1 on per-scan planes, where G is the display group length of the layout (§2.2); a detector that matches only some fields of each group otherwise breaks into many activations. The pipeline supports this as `--merge-gap` (default 0). For any other target, grouping follows that target's documented behaviour, which is **untested** for PIN2DMD and ColorPrism.

**Retrigger policy.** Each record declares whether retriggering within an episode is allowed (pilot tint) or forbidden (one-shot effect). The policy belongs to the intended effect, not to the scene.

The reference pipeline's metrics ([`src/wpcmask/metrics.py`](../src/wpcmask/metrics.py)) are meant to follow these rules. A difference between this page and the implementation is a defect in one of them. Every known difference is listed in §7 and reported to the pipeline owner, not silently resolved.

## 2. Measures and counting rules

### 2.1 Classifying each activation (Proposal)

Each activation is classified by the field where it starts. "The record's scene" is the scene the record claims to detect. This table matches the pipeline except where §7 says otherwise.

| Activation starts in | Class | Counts as |
|---|---|---|
| The trigger window of an eligible, complete episode of the record's scene; the episode is not yet recalled; and, if the record forbids retriggering, no earlier activation started in this episode | Correct (timely) | Correct |
| An episode of the record's scene after an earlier activation in it, when the record forbids retriggering | Forbidden retrigger | False (Brief §7) |
| An episode of the record's scene already recalled, inside or after the window, when the record allows retriggering (pilot tint) | Repeat | Correct, reported as a repeat |
| `[entry_field, first_safe_field)` of an eligible, complete episode of the record's scene | Early | False (Proposal: an action before the safe point; the brief does not list this class; owner decision MI-12) |
| After `last_acceptable_start_field` of an eligible, complete episode of the record's scene not yet recalled | Late | False (late action, Brief §7) |
| An episode of another scene, or a negative whose actual scene is another scene | Wrong scene | False |
| A negative whose actual scene is the record's own scene | Label conflict | Unknown; the labels must be corrected |
| An ineligible episode of the record's scene, including one the labeller marked truncated by the capture start or end | Ineligible | Unknown, reported separately. Truncated episodes are also counted as incomplete windows, using the `truncated` variation key ([labelling checklist §7](twilight-zone/labelling-checklist.md#7-variation-keys-proposal)); the pipeline cannot tell truncation by itself (KD-1). |
| An episode that crosses a gap or contains an incomplete window reported by the capture reader | Excluded | Counted as an incomplete window (Brief §3.6) |
| An unknown span | Unknown | Reported separately (Brief §7) |
| Unlabelled fields | Unlabelled | Unknown; must be reviewed before any gate |

**Stale action after exit** (a conflict, Brief §7), counted in addition to the class above:

- an activation of the record's scene that starts outside every episode of that scene, in the same capture segment as, and after the exit of, the most recently exited labelled episode, when that episode is of the record's scene. Negatives and unknown spans are not considered when finding that episode. Such an activation can also be a wrong-scene activation, for example when it starts inside the next scene's episode; both counts include it. This is the pipeline's rule.
- Proposal, not counted by the pipeline (KD-4): an activation that starts inside an episode and still has hits at or after its `exit_field`.

### 2.2 What a field is, per representation

Boundaries, windows and grouping depend on what one field is. Do not assume one fixed multi-field merge, phase order or timebase works for every game (Brief §3.2).

| Representation and plane | One field is | Shading | Episode boundaries | Fallback window (no verified timebase) | `merge_gap` | Use |
|---|---|---|---|---|---|---|
| `wpc-lab-probe/v1` page | One page snapshot per display scan, taken when row 0 is scanned (DL D-006) | WPC renders frames continuously at 122.1 Hz and builds shades from sequences of 1, 2 or 3 frames (PinMAME `dmd.md:57–60`). The imported Twilight Zone text dumps show levels 0–3 (DL D-006; Lead context), so Twilight Zone uses such sequences (inference). A dot drawn at a partial shade is lit in only some fields of each group. G and the phase order per layout: **to measure** (MI-15). | Placed at display group starts: `entry_field` is the first field of the first complete group in which every static element of the layout is drawn; `first_safe_field` is a group start; `exit_field` is the first field of the first group in which the layout is no longer complete | `last_acceptable_start_field = first_safe_field + G − 1`, capped at `exit_field − 1` | At least G − 1 | **Unavailable for gates** until G and the phase order are measured for the layout on this representation. Before that, development diagnostics only, with a declared tolerance G = 3 (the longest sequence `dmd.md` names). |
| `wpc-lab-probe/v1` shadow | Row-timed reconstruction per scan; row y copied when row y is scanned (DL D-006) | As page, until measured | As page | As page | As page | As page. A field with fewer than 32 rows is an incomplete window. |
| `pinmame-dmd-txt/v1` lit, bit0, bit1 | One brightness-composited image, written only when it changes; repeated fields are absent (DL D-006) | Already merged into levels 0–3 by the patched emulator; how is not documented here | Positions in the change-only sequence; one field can stand for any duration; G = 1 | `last_acceptable_start_field = first_safe_field` | 0 | Layout discovery, scene inventory and replay results on this representation only. Not for latency, durations or repeat counts. |
| `wpc-capture/0.1` (container format, not a representation) | As the source representation, which the container header keeps in `representation`; plane IDs follow the conversion record | As source | As source | As source | As source | As source |

When a representation's timebase is verified (MI-09), the window follows the effect's budget in [scene definitions §5.3](twilight-zone/scene-definitions.md#53-trigger-window-by-intended-effect-proposal-owner-decision-needed), and on per-scan planes it still covers at least one whole display group. The window rule and `merge_gap` used are named in the label set's companion note and in every report.

### 2.3 Measures

| Measure | Counting rule | Source |
|---|---|---|
| Timely recall | For each scene a record claims: eligible, complete episodes of that scene with a correct activation inside the window ÷ all eligible, complete episodes of that scene. The pipeline currently pools every scene in the label file (KD-6). | Brief §7 |
| Precision | Correct activations ÷ all adjudicated activations (correct + false). Unknown and excluded activations reported separately, not in the denominator. | Brief §7 |
| False activations | Counts by class (wrong scene, forbidden retrigger, late, early), number of distinct causes, negative episodes tested and observed negative hours. A negative counts as tested only when at least one evaluated record of another scene can read its plane in every field of it; a run in which no record was evaluated reports no result at all (`no-records-evaluated`), so zero false activations always rests on a test. | Brief §7; "early" is a Proposal; pipeline rule as in [`metrics.py`](../src/wpcmask/metrics.py) |
| Latency | First correct activation minus `first_safe_field`, per recalled episode, in fields and in milliseconds. Median, 95th percentile (nearest rank) and maximum, reported with the miss count. Milliseconds are **unavailable** where the representation's timebase is not verified (MI-09). MI-09 is closed for Twilight Zone 9.2 and 9.4H captures from this project's capture build (2026-12-22): probe `emulated_us` is microseconds of emulated time and the text-dump tick is milliseconds of emulated time. Reports call these values "emulated time"; they are not real-machine time. The pipeline reports milliseconds for any capture whose timebase unit is `us`, `ms` or `ns`, whatever build made it (KD-3). For other titles or builds, reports mark such values "emulated time, unit unverified" until they are measured, and no gate uses them. | Brief §7 |
| Conflicts | Fields where several records match with different scenes or actions; stale actions after exit; priority losses (a correct record hidden by an earlier rule); wrong-plane matches | Brief §7 |
| Coverage | Counts by title, revision, language, pricing, mode and scenario. Separate direct hits, retained colour, uncoloured fields and unknown labels. Retained colour depends on target behaviour: **untested** for every external target. | Brief §7 |
| Cost | Distinct masks and keys, worst-case evaluations per field, memory, timing and target-specific storage, where measurable | Brief §7 |

### 2.4 Reporting rules

- **Score the full session and the independently labelled episodes** (Brief §3, last paragraph). Every evaluation runs from the first to the last field of each capture: raw hits, activations, false activations, conflicts and coverage are counted over every field, and timely recall and latency over the labelled episodes. Both are reported.
- **Field 2,820 is a historical comparison boundary only** (Brief §3). It is never a split point, an evaluation window, a labelling boundary or a gate input. No measure is computed over a window that starts at a fixed field index. If the owner asks for a comparison with the historical figures (Brief §2), it is reported separately, labelled as historical, beside the full-session results.
- Publish numerators and denominators for every rate (Brief §7).
- Report undefined values, such as recall with no eligible episodes, as **unavailable**, never as 0 or 100 % (Brief §7).
- Show per-condition results and the worst case alongside any aggregate (Brief §7).
- Keep within-game negatives separate from cross-title stress tests; shared layouts can legitimately appear across games (Brief §7).
- Group uncertainty estimates by independent session families. Thousands of repeated snapshots of one screen are little evidence (Brief §7).
- Report emulated and physical results separately (Brief §3.1).
- Report sample sizes even when there are no mistakes (Brief §7). For scale: zero failures in 100 independent trials is still compatible with a true failure rate of about 3 % at 95 % confidence ("rule of three"); episodes from one session are not independent, so the real uncertainty is larger.
- Keep a simple baseline in every report (Brief §4.3). Proposal: B0, the unmasked full-field exact match, and B1, the single rectangle an author would most likely draw.
- Name the representation, plane, window rule, `merge_gap` and display group length G (measured, or the declared diagnostic tolerance) used.

## 3. Proposed pilot gates

All gates are Proposals from Brief §7, to review before the final test set is collected.

**G1 · Candidate**

- [ ] Labels independently made and second-reviewed for every capture used
- [ ] Intended effect and trigger window declared
- [ ] Baseline evaluated on the same data
- [ ] Reproducible test manifest: split manifest digest, commands, software versions
- [ ] Every failure recorded, including new matches that cannot be explained

**G2 · Provisional replay recommendation, per claimed revision, configuration and representation**

- [ ] Evaluated once on a held-out set whose results have not influenced any change to this candidate, its labels or thresholds ([split plan §2](twilight-zone/split-plan.md#2-splits))
- [ ] At least 3 independent held-out session families
- [ ] At least 30 eligible positive episodes
- [ ] At least 100 deliberately confusable negative episodes
- [ ] Timely recall at least 95 %
- [ ] Zero observed wrong activations (wrong scene, forbidden retrigger, late; early, if adopted)
- [ ] No unresolved conflicts and no unadjudicated or unreviewed activations
- [ ] No regression in previously accepted controls
- [ ] On per-scan planes: display group length and phase measured for every layout involved (§2.2)
- [ ] Sample sizes reported. Sparse cases stay experimental.

**G3 · Editor-verified, per named editor build**

- [ ] Another person reproduced the trigger on the specified build using only the author sheet

**G4 · Device-verified, per named firmware and hardware**

- [ ] The intended output was observed on that firmware and hardware
- [ ] Emulator-fed and real-machine tests recorded separately
- [ ] If no device is available, the column stays **untested**

**Reopening**

- [ ] A new confirmed counterexample reopens the affected recommendation: narrow its scope, fix it with fresh held-out tests, or withdraw it. The old record stays for users pinned to it ([recipe lifecycle](../recipes/README.md)).

## 4. Discovery workflow

The procedure follows Brief §4. It uses development and validation data only ([split plan](twilight-zone/split-plan.md)). Detectors are discovered from original uncoloured display evidence; no existing colourisation is used as seed data, labels or a required result (DL D-005).

| Step | Do | Keep (privately) |
|---|---|---|
| D1 Group layouts | Group repeated layouts by stable regions and temporal context. Propose cross-revision correspondences from approximate similarity and nearby events. Review examples that look alike but serve different purposes. Allow one-to-many and missing correspondences. | Layout inventory; correspondence table with confidence |
| D2 Measure variation | For each layout and observable plane, compare positives with independent variations. Measure which dots change with values, blinking, transitions, language and alignment, and, on per-scan planes, which dots change between the fields of one display group. Test stable unlit areas as well as lit dots. Widen exclusions around moving glyphs only if layouts not used for fitting justify it. | Per-dot stability maps (private, never published as images) |
| D3 Generate candidates | Start with an unmasked exact match for static content. Then simple rectangles an author can draw, then combinations of rectangles, then sparse masks where a target permits them. Reject empty, effectively blank and ubiquitous signatures (Proposal: a key equal to the all-unlit key under the same mask, or one matching fields of several scenes without a recorded reason). | Every candidate, including rejected ones |
| D4 Mine negatives | Find the closest negatives: other score-like screens, entries and exits, service tests, similar modes. For each unwanted match, find stable separating coordinates. Add the smallest useful region, split the layout or decline the match. If the input is identical for two incompatible actions, document why a single-field detector cannot resolve it. | Negative list; separating regions; unresolved findings |
| D5 Derive keys | Derive keys in the exact target representation. Compare the selected bytes as well as the checksum, to separate identical masked content from distinct content with the same lookup value. Test every plane, key, action and priority in the combined bank: an earlier rule can hide a good detector. | Key table with selected-byte digests |
| D6 Rank | Rank by wrong actions and conflicts first, then timely recall, stability on new configurations, author effort, shared-mask reuse and target resource cost. Fit the bank jointly under measured mask, key, memory and timing limits. Never delete a rule for an unseen rare scene only because short scripts missed it. | Ranking with trade-offs |
| D7 Freeze and test | Freeze the candidate; run the untouched held-out set once. If a timing guard, previous scene or multi-field condition is essential, mark the recommendation unavailable to targets that cannot express it. | Rejected candidates and counterexamples |

## 5. Transfer rule

Procedure (Brief §4), applied per revision pair and in both directions. Which data each step may use is fixed in [split plan §4](twilight-zone/split-plan.md#4-transfer-tests): the unchanged detector is first tested on a dedicated transfer set, never on the held-out set that will support a later claim.

1. Test the original detector **unchanged** on the new revision.
2. If it fails, classify the difference: changed values, moved text, different plane representation, different sequence, changed scene meaning, or insufficient evidence.
3. Try the **same mask with new keys** before adding masks.
4. Only then fit **new masks**.
5. Require fresh validation even when no data changed.
6. Never extrapolate a successful repair of one region, such as a footer, to the rest of the ROM.

## 6. Evidence levels

Levels are recorded per title, revision, configuration, scene, representation and target, and per target version. A level in one target column never fills another column (Brief §6). Records for *catalogued*, *captured*, *labelled* and *candidate* are kept even if nothing qualifies (Brief §9).

| Level | Applies to | Reached when | Does not imply |
|---|---|---|---|
| Catalogued | Title, revision, ROM set | The identity is in the catalogue build with sources | That it was ever run or captured |
| Captured | Revision × configuration × representation | At least one frozen run passes the corruption checks; count sessions and families | That any scene is labelled |
| Labelled | Scene × revision × configuration | Episodes labelled in at least one capture; "reviewed" only when `reviewed_by` is set | That a detector exists |
| Candidate | Detection record | Gate G1 passed | Any success claim |
| Provisional | Record × revision × configuration × representation, reference replay | Gate G2 passed | Editor or device behaviour |
| Editor-verified | Record × named editor build | Gate G3 passed | Device behaviour, or other builds |
| Device-verified | Record × named firmware × hardware, emulator-fed or real machine | Gate G4 passed | Other firmware or hardware |

An absent test result means **unknown** (Brief §5). A verified score detector says nothing about the rest of that game (Brief §1).

The catalogue's coverage column "Revisions captured" counts the revisions listed in `catalogue/evidence-status.json` (DL D-011), not this table's Captured level. On 2026-12-22 it lists eleven revisions: Twilight Zone 9.2 and 9.4H, and nine revisions of eight other Fliptronics titles (DL D-028 to D-030; 18 frozen development runs with fresh memory and factory settings). By the table above, these nine revisions reach the Captured level for that configuration, emulated, in both representations; no scene is defined or labelled for them. Through 84 frozen runs of known configuration that pass the corruption checks (DL D-020), 9.2 has reached the Captured level for K1 and K2, and 9.4H for K3 and the three K3x configurations, emulated, in both representations. The imported runs remain development data of unknown configuration. Whether the coverage count should follow this table is an open decision for the lead.

## 7. Known differences from the reference pipeline

Checked 2026-12-21 against [`labels.py`](../src/wpcmask/labels.py), [`metrics.py`](../src/wpcmask/metrics.py), [`matcher.py`](../src/wpcmask/matcher.py), [`records.py`](../src/wpcmask/records.py) and [`capture/probe.py`](../src/wpcmask/capture/probe.py), with small synthetic cases. KD-12 checked 2026-12-22 against [`capture/compare.py`](../src/wpcmask/capture/compare.py) on 50 development and exploratory runs, and its new fit the same day on the 48 development runs. Each open item is a request to the pipeline owner; until it is closed, reports apply the guide's rule by hand and say so.

| ID | These guides | Pipeline | Status |
|---|---|---|---|
| KD-1 | An episode touching the capture start or end is truncated: the labeller sets `eligible: false` and `variation.truncated`; it counts as an incomplete window | An episode `[0, N)` in an N-field capture is complete. If left `eligible: true` it counts in recall; if `eligible: false`, its activations are unknown (`ineligible-episode`), not incomplete windows | Open. Request: treat `entry_field = 0` or `exit_field` = field count as incomplete, or read `variation.truncated` |
| KD-2 | `low` confidence means `eligible: false` | `labels.py` and `metrics.py` accept `eligible: true` with `low` confidence | Open. Request: reject that combination in the label validator |
| KD-3 | Milliseconds only where the representation's timebase is verified (MI-09) | The probe adapter declares unit `us`; `metrics.py` reports milliseconds with no verification status | Partly resolved: units verified for Twilight Zone 9.2 and 9.4H captures from this project's capture build (MI-09, 2026-12-22). Open. Request: carry a verification status per timebase and mark unverified millisecond values |
| KD-4 | Proposal: an activation that continues past `exit_field` is a stale action | Not counted | Open; Proposal only |
| KD-5 | Stale action after exit as in §2.1 | Same rule (an activation inside the next scene's episode is both stale and wrong scene) | Aligned 2026-12-21 (this guide changed) |
| KD-6 | Timely recall per claimed scene | Denominator counts eligible, complete episodes of every scene in the label file, including scenes no evaluated record claims | Open. Workaround: label confusers as negatives, as the [labelling checklist](twilight-zone/labelling-checklist.md) does, and evaluate one scene's bank at a time. Request: per-scene recall |
| KD-7 | `merge_gap` at least G − 1 on per-scan planes (§2.2) | Supported (`--merge-gap`); default 0 | Usage rule, not a defect. Reports must declare the value. |
| KD-8 | A probe file whose `n_shots` reaches its build's capacity may be truncated: its end is treated as a gap ([capture plan §6](twilight-zone/capture-plan.md#6-corruption-rejection)). Capacity is a build property: 12000 for the previous lab's build, 262144 for this project's capture build (DL D-016) | Rejects `n_shots` above the capacity passed by the caller (default 12000); a file exactly at capacity is accepted with an `at-capacity` warning (2026-12-21). The end is not yet treated as a gap | Partly aligned. Open: treat the end of an at-capacity file as a gap |
| KD-9 | `host_ns` is a host clock; a decrease is a warning | Warning (`host-clock-backwards`) | Aligned 2026-12-21 (capture plan changed) |
| KD-10 | Layout IDs use `<scene_id>.l<nn>` ([scene definitions §3](twilight-zone/scene-definitions.md#3-scene-and-layout-id-rules-proposal)) | `records.py` applies its ID pattern to `layout_id`; `labels.py` accepts any non-empty string | Aligned for records. Question: should `labels.py` apply the same pattern, so label and record layout IDs cannot diverge? |
| KD-11 | A consumer must not act on a record whose `evidence.status` is `withdrawn` or `unresolved` ([recipe lifecycle §2.1](../recipes/README.md#21-how-each-state-is-written-in-a-record-proposal)) | `records.py` accepts such records as valid, and `matcher.py` matches them like any other | Open. Question: should the matcher refuse them, or report their hits separately? |
| KD-12 | A timebase estimate rejects chance matches and reports a fit over all reliable pairs (Capture report §8) | Since 2026-12-22, `capture compare-packing` rejects as a chance match every pair whose probe page was shown for a single shot, then fits a least-squares line over all remaining pairs. It reports the slope, intercept, median, p95, maximum and RMS residuals, the pairs used and rejected, and the rejected pairs' residual range; with fewer than two usable pairs it reports `too-few-pairs` and no fit. Existing fields keep their names. On the 48 development runs the maximum residual is now 9.3–23.7 ms, against up to 449 ms for the old line through the first and last pairs; all 28 pairs more than 34 ms from the line, in 18 runs, are rejected. | Request met 2026-12-22 (synthetic tests: [`test_timebase.py`](../tests/unit/test_timebase.py)). Partly aligned. Open: the rule also rejects genuine pages shown for one scan, so `pairs_rejected` overstates chance matches (1,531 of the 1,559 rejected pairs lie within 34 ms of the line). Telling them apart needs a residual tolerance per representation. For emulated captures, a window worked out from each video frame's exact time was chosen on 2026-12-22, but it is not built yet (DL D-032, Q-017). A chance match on a page held for two or more shots would still be kept: none was seen in these runs, but one was seen in a dry run of eight more titles, where it pulled the slope to 916.7 µs per tick. The pipeline also reports a fit as `ok` from three pairs spanning 0.14 s. Evidence from eight more titles (nine revisions), with options for the owner: [multi-title report §6–§7](../reports/2026-12-22-multititle-timebase.md#6-timebase). Checked on this capture build's development runs only |
