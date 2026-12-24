# Twilight Zone split plan

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **draft 3, 2026-12-22. Split manifest version 2 is frozen privately: 35 families, 34 for the 84 runs of the first capture batch, main and supplementary (27 sealed, 6 validation, 1 development), and 1 for the 120 imported runs (Capture report §5). The owner accepted the seeded generators as the independent schedule writer of the generated validation and sealed sets on 2026-12-22; two rules their independence also rests on are applied by the lead (DL D-026).** Splits are made by independent session families **before fitting** (Brief §3.5). Source keys are explained in the [guides index](../README.md#source-keys).

Related: [capture plan](capture-plan.md) · [labelling checklist](labelling-checklist.md) · [methodology](../methodology.md)

## 1. Session families

A session family is the unit of independence. Every capture belongs to exactly one family, and a family is assigned to one split as a whole.

Captures join the same family when any of these relations holds (Brief §3.5; Proposal where marked):

| Relation | Example |
|---|---|
| Same run | Probe and text dump written by one run; any conversion or derived capture |
| Repeat | Same schedule and seed run again |
| Paired run | Runs designed as a pair, or named as paired |
| Shared state | A warm start from another run's final memory; a shared saved state |
| Same or near-identical schedule | Schedules that differ only in timing offsets, seed or one parameter (Proposal: any schedule derived from another). Two outputs of a structure-randomising generator under independent seeds are different schedules, not near-identical ones (DL D-018; accepted by the owner for the first batch's validation and sealed runs, DL D-026) |
| Identical content | Any output file with the same content digest as another capture's. Exception: a file identical in every run whatever its inputs, such as emulator configuration written from defaults, carries no session information and joins nothing; the manifest lists such files (DL D-023). Emulator logs and input-mark files are also excluded by name: identical logs or marks do not imply identical captures. The 2026-12-21 corpus inventory still joined imported runs on identical logs, which only merges more |
| One unscripted session | A session cut into several files |
| Relation unknown | Join (Proposal: when in doubt, merge) |

A development or validation family may span configurations and revisions. The same-schedule design in the [capture plan](capture-plan.md#7-run-matrix) deliberately makes, for example, S04 on K1, K2 and K3 one family. That is acceptable because a family never straddles a split.

**Transfer, held-out and reserve families each lie in one revision and configuration** (Proposal). Their schedules and seeds are not shared with any other family. Because each such family lies in one revision and configuration, a set that becomes development data (§2) takes no other configuration's evidence with it. In the first batch they share the development generators and their configuration's preamble with development runs; that is disclosed (DL D-025). The owner accepted the generators (DL D-026). The lead treats episodes that begin before a run's first body input as development-equivalent: they do not count towards its set's episode counts or as its independent evidence, and the owner may overrule this (DL D-025, D-026).

Family IDs are assigned by the split manifest from these relations, never by the operator who recorded the run.

## 2. Splits

| Split | Contents | May be used for | Must not be used for |
|---|---|---|---|
| Development | All imported runs; new development and exploratory runs; every burned set | Discovery, layout inventory, mask and key fitting, label rehearsal, measuring display groups and timebases | Any success claim |
| Validation | New validation families ([capture plan §9](capture-plan.md#9-new-runs-required)) | Choosing between candidates; setting thresholds; deciding between transfer steps T2 and T3; declaring the recommendation | Final claims |
| Transfer | At least three families per revision and configuration, never used for fitting | **One** evaluation of frozen, unchanged detectors from another revision (T1) or configuration (stability test), §3 and §4 | Fitting before that evaluation; G2 claims |
| Held-out test | At least three independent families per revision and configuration | **One** evaluation of the frozen candidates, for the G2 claim of the declared recommendation (§4) | Fitting, thresholds, candidate choice, label changes prompted by detector output |
| Reserve held-out | At least three further families per revision and configuration, captured and labelled with the held-out set | Replaces a burned held-out set, once | Anything until a held-out set of the same revision and configuration is burned |

**Independence for gates.** "Three independent held-out sessions" means three different families in that revision and configuration (Brief §7).

**Burned sets.** Once a result on a transfer, held-out or reserve set influences any change to a candidate, its labels or a threshold, or any choice between candidates that was not declared before the set was opened, that set becomes development data (Brief §3.5). Its whole family goes with it. Record it in the manifest. The next claim on that revision and configuration needs a set that no earlier result has influenced: the reserve set, or newly captured families.

- A failed T1 or stability test always burns the transfer set, because classifying the failure means examining it (Brief §4).
- A passed T1 that leads to no change leaves the transfer set unburned, but it still supports no G2 claim. The claim needs fresh validation on held-out data even when nothing changed (Brief §4).
- A G2 failure of the declared recommendation burns the held-out set for any further attempt.
- Rerunning previously accepted controls on a held-out set (§4) is a regression check. A pass changes nothing. A failure that leads to any change burns that set, and the claim it supported needs a fresh held-out set before it is reaffirmed (Proposal).

**Labels first.** Transfer, held-out and reserve sets are labelled, and second-reviewed, before any candidate is frozen ([labelling checklist §1](labelling-checklist.md#1-before-labelling-a-capture)), so no label can follow detector output.

**Access log.** Every evaluation on a transfer, held-out or reserve set is logged with date, candidate IDs and versions, person and purpose. A set with no log entries has not been looked at.

## 3. What is reserved

| Reserved item | Rule (Proposal) | Source |
|---|---|---|
| Seeds | Drawn by someone other than the fitter, recorded before capture (in the frozen run plan; the manifest repeats them), never reused across splits. Until 2026-12-22 this row asked for the manifest before capture (DL D-025). In the first batch, validation and sealed seeds were drawn from the operating system's entropy source, so nobody chose them (DL D-018, D-026). | Brief §3.5 |
| Input schedules | Transfer, held-out and reserve schedules written by a different person or generator seed from development schedules | Brief §3.5 |
| Scores | Held-out schedules aim for score ranges and widths not used in fitting; the report lists widths seen only in held-out sets. Not met by the first batch's generated sets (DL D-025). | Brief §3.5 |
| Configurations | Configuration stability: first evaluate a detector fitted on K1 data only, unchanged, on the **K2 transfer set**. Only then may K2 development data enter fitting. The K2 held-out set is not used for this test and stays untouched for the G2 claim on K2. | Brief §3.5, §4.6 |
| Revisions | Whole revisions are held out for transfer (§4) | Brief §3.5 |
| Fitted revision | Separately tested on unseen held-out families of the same revision | Brief §3.5 |

## 4. Transfer tests

Run in both directions: 9.2 → 9.4H and 9.4H → 9.2. The 9.4H → 9.2 direction tests a situation like the one in Brief §2, where one score trigger fired on 9.4H and never on 9.2 under identical scripted inputs. This plan predicts no result for either direction. The steps follow the transfer rule (Brief §4).

| Step | Detector | Built from | Evaluated on | Output |
|---|---|---|---|---|
| T1 | Source revision's frozen candidate, **unchanged** | Source revision development and validation sets | Target revision **transfer set**, once | Transfer result per configuration. If it fails, classify the difference (below); the transfer set becomes development data. |
| T2 | Same mask, **new keys** | Keys from target revision development data, including a burned transfer set | Target revision **validation set** | Whether T2 suffices |
| T3 | **New masks** | Target revision development data | Target revision **validation set** | Whether T3 suffices |
| Declaration | One recommendation per target revision and configuration: T1 if it passed, else T2 if it passed validation, else T3 if it passed validation, else none. Recorded in the manifest before the held-out set is opened. | — | — | Declared recommendation |
| Claim | All frozen detectors: T1, and T2 and T3 where built | — | Target revision **held-out set**, once, opened only after every detector evaluated on it is frozen | G2 result for the declared recommendation only. The other detectors' results are reported as the comparison and never change the declaration. |
| Control | Every accepted detector | — | Source revision held-out sets again | No regression allowed (Brief §7); a failure burns that set (§2) |

For the comparison that milestone 2 requires ("compare unchanged, shared and revision-specific rules on frozen tests", Brief §9), T2 and T3 detectors are built from development data and frozen even when an earlier step passes. Only the declared recommendation can earn G2. If it fails, nothing is recommended for that revision and configuration until a new candidate passes on the reserve set.

Failure classes for T1 (Brief §4): changed values, moved text, different plane representation, different sequence, changed scene meaning, insufficient evidence. A successful footer repair is never extrapolated to the rest of the ROM (Brief §4).

The research question compares, on the same frozen tests (Brief §2): a shared mask, a shared mask with multiple keys, layout-specific masks and explicit abstention, each against a simple baseline. These are frozen and declared the same way. Where one revision has no equivalent scene, record that instead of forcing a detector.

## 5. Order of work

1. Assign families and splits for every existing capture, then for every planned run, before any fitting.
2. Freeze the manifest (SHA-256 recorded).
3. Label and second-review the transfer, held-out and reserve captures before any candidate is frozen ([labelling checklist](labelling-checklist.md)).
4. Fit a 9.2 detector on K1 development data only, and a 9.4H detector on K3 development data. Select each on validation and freeze both.
5. Open the K1 and K2 transfer sets once: run the K1-only detector on K2 (stability) and the 9.4H detector on K1 and K2 (T1), together. Every unchanged detector that targets a transfer set is frozen before that set is opened; a detector frozen later needs further transfer families.
6. Let K2 development data enter 9.2 fitting; select on validation; freeze the 9.2 candidate.
7. Open the K3 transfer set once: run the 9.2 candidate unchanged (T1).
8. Build T2 and T3 on development data, check them on validation, and declare one recommendation per revision and configuration.
9. Open each held-out set once; evaluate every frozen detector; log access.
10. Report every result, including failures, the comparison and unexplained new matches. Mark burned sets in the manifest.

## 6. Why imported runs are development only

| Reason | Source |
|---|---|
| The previous lab used them to develop and tune its own detectors | DL D-005 |
| Once used to tune a model, a test set becomes development data | Brief §3.5 |
| Their configurations are unknown: no plain-text file states them, and memory and adjustments were not read; folder names are hints only | Corpus report §8; [capture plan §8](capture-plan.md#8-how-the-imported-runs-map-onto-the-matrix) |
| Many dump files duplicate each other's content (36 unique of the 92 files on 9.2, 11 of 28 on 9.4H, by content-based program identity, with which the import manifest's attribution agrees) | Corpus report §2, §6 |
| Runs on the two revisions share input scripts: 5 scripts are used on both revisions, by 82 runs. Under the §1 relations the whole import (120 runs, both revisions) is **one session family**; even content and state alone give one family per revision | Corpus report §3, §7 |
| They share one emulator build (67 records name one build, 2 name none), one fixed clock value and scripted keyboard input, so they do not represent independent unscripted play | Corpus report §3 |
| The people preparing this pilot know what the previous lab found | Brief §2 |

The owner may decide otherwise (DL Q-007). Until then they are never validation, transfer, held-out or reserve data.

## 7. Split manifest fields (Proposal)

Kept privately in `WPC_PRIVATE_ROOT/labels/` beside the labels. Deterministic JSON, dates passed explicitly.

| Field | Content |
|---|---|
| `manifest_version`, `date` | Version and date |
| `families[]` | `family_id`; member `run_id`s and file digests; the relations that joined them; split (`development`, `validation`, `transfer`, `held-out`, `reserve`); revisions; configurations; schedule IDs; seeds |
| `frozen` | Whether the manifest is frozen, with its digest |
| `declarations[]` | Per revision and configuration: the declared recommendation, the other frozen detectors, the selection rule, and the date, all recorded before the held-out set is opened |
| `burned[]` | Sets moved to development, with date, reason and the result that caused it |
| `access_log[]` | Date, set, candidate IDs and versions, person, purpose |
| `exposures[]` | Disclosed looks at validation or sealed data outside an evaluation: date, who, runs, what was seen, effect (DL D-023) |
| `excluded_from_identical_content` | Files that do not join families under the identical-content relation, with the reason (DL D-023) |
| `supersedes` | The earlier manifest version this one replaces, with its digest |
| `pre_body_end` | Per validation, transfer, held-out and reserve run: the field of its first body input, taken from its rebuilt schedule, never a fixed frame. Episodes that begin before it do not count for that set (DL D-025, D-026). Not in manifest version 2; to add before any sealed set is counted |
| `label_files[]` | Label file digests, reviewer status and window rule per capture |
