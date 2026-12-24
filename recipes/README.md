# Recipes

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../maps/README.md).

Status: **draft 2, 2026-12-21. No recipe exists.** This page describes how detection records will be kept once any reach the candidate stage. The record format is `wpc-detection/0.1` (Brief §5), validated by [`records.py`](../src/wpcmask/records.py) and documented in [`schemas/detection-record.schema.json`](../schemas/detection-record.schema.json). Details marked Proposal need agreement with the schema owner. Source keys are explained in the [guides index](../guides/README.md#source-keys).

The [mask maps](../maps/README.md) are no recipes: they were found and tested by program and are there to use now (DL D-031, D-033).

Titles: [Twilight Zone](twilight-zone/README.md)

## 1. What a recipe is

A recipe is a reviewed, versioned **detection record** for one scene and layout, on named revisions and conditions, for one target, with an author sheet and an evidence report. It says which dots to keep and what the target-specific keys are. It never contains the author's artwork or action: palette, colour mask, replacement, duration and priority belong to the author's project (Brief §4).

Real (non-synthetic) records also carry: catalogue IDs, explicit supported and excluded conditions, capture representation, trigger role, target build and adapter version, plane numbering, timing or priority dependencies, alternatives, confusers, review status, `record_version`, `supersedes` and a versioned evidence report (Brief §5; required by the validator). Validators reject unknown schemas and missing mandatory evidence; an absent test result means unknown (Brief §5).

## 2. Lifecycle

```text
draft ──> candidate ──> provisional ──> verified (per target column)
              │              │                │
              └──────────────┴────────────────┴──> reopened ──> new version | narrowed | withdrawn
```

| State | Meaning | Entry criterion | Released? |
|---|---|---|---|
| Draft | Written, not evaluated | None | Never |
| Candidate | Evaluated on development and validation data | Gate G1 ([methodology §3](../guides/methodology.md#3-proposed-pilot-gates)) | Only as an experimental record, with owner approval |
| Unresolved finding | The evidence cannot distinguish two scenes, so no detector is recommended (Brief, "Decisions to carry forward") | Documented in a report | With owner approval, as a finding, never as a trigger |
| Provisional | Passed held-out replay tests for named revisions and configurations | Gate G2, on the reference replay, per revision × configuration × representation | With owner approval |
| Verified, per target column | Reproduced on a named editor build (editor-verified), or observed on named firmware and hardware (device-verified) | Gate G3 or G4, per build | With owner approval |
| Reopened | A confirmed counterexample affects it | [Correction process](../guides/contributor-workflow.md#5-correction-and-withdrawal) | Stays available with a warning |
| Superseded | A newer version replaces it | Successor exists | Stays available for pinned users |
| Withdrawn | Must not be used | Withdrawal version and notice (§4) | Stays available, marked withdrawn |

**Per target.** "Verified" never applies to a record as a whole. Each target column (replay, editor, original device) has its own result and build, and a result in one column never fills another (Brief §6; DL D-007).

### 2.1 How each state is written in a record (Proposal)

The lifecycle uses only fields the record format already has. Values are those the validator accepts.

| State | `kind` | `evidence.status` | `review_status` | `evidence.tests` (columns `replay`, `editor`, `device`) |
|---|---|---|---|---|
| Draft | No record. Drafts are private work notes and are never validated as `wpc-detection/0.1`. | — | — | — |
| Candidate | `candidate` | `experimental` | `unreviewed`, then `reviewed` or `disputed` | Columns absent (unknown) or `untested`. Development and validation results live in the evidence report, not here. |
| Unresolved finding | `candidate` | `unresolved` | Any | As candidate. `confusers` lists the indistinguishable scene with result `indistinguishable-under-mask` or `checksum-collision`. |
| Provisional | `recommendation` | `provisional` | `reviewed` (the validator refuses an unreviewed recommendation) | `replay`: `passed` |
| Editor-verified | `recommendation` | `provisional` | `reviewed` | `editor`: `passed`; the editor build is named in the evidence report |
| Device-verified | `recommendation` | `provisional` | `reviewed` | `device`: `passed`; firmware, hardware and input path named in the evidence report |
| Reopened | The affected version is unchanged (it is immutable). The per-title index marks it reopened and links the counterexample report. | — | — | — |
| Superseded | The old version is unchanged. The new version has `record_version` one higher and `supersedes` set to the old version's `id`. | As the new version's state | As the new version's state | As the new version's state |
| Withdrawn | A new version (§4) with the withdrawn version's `kind`, geometry and keys | `withdrawn` | `reviewed` (the withdrawal was reviewed) | Unchanged, except a column whose test failed, which becomes `failed` |

A failed test in any column is written `failed`. A column never tested is left out or written `untested`; both mean unknown.

**Matching.** A consumer must not act on a record whose `evidence.status` is `withdrawn` or `unresolved`. The reference matcher does not yet refuse such records: the validator accepts them as valid, so they are matched like any other (checked 2026-12-21; [methodology §7](../guides/methodology.md#7-known-differences-from-the-reference-pipeline), KD-11). This is a question for the pipeline owner.

## 3. Immutable versions and supersession

- A version is never edited once staged for review. Any change, including a narrower scope, makes a new version.
- Every version has its own `id`, because `supersedes` names a record `id`. Proposal: real record IDs follow the fixture form `<scene_id>.<detector-slug>.v<n>` (compare `fixture.two-dots.v1`, Brief §5), and `n` equals `record_version`. The validator does not check that the two agree (question for the pipeline owner).
- The new version names the old one in `supersedes`, a field every real record already carries (`null` for a first version). Because the old version is immutable, the reverse link is kept in the per-title index (Proposal).
- Users pinned to an old version keep it. Release notes list every supersession.

## 4. Withdrawals (Proposal)

A withdrawal is never a deletion. It has two parts:

1. **A withdrawal version** of the record: same lineage, `record_version` one higher, `supersedes` naming the withdrawn version, `evidence.status: withdrawn`, the same geometry and keys (so a consumer pinned to the old version can recognise what is withdrawn), and `evidence.report_id` and `report_version` naming the notice.
2. **A withdrawal notice**, a report in [`reports/`](../reports/README.md): record ID and version withdrawn, date, reason with the counterexample or report reference, affected conditions and targets, any replacement, and who approved it.

The withdrawn version and the withdrawal version both stay in the repository, and the per-title index shows the lineage as withdrawn.

## 5. Revision overrides (Proposal)

A record limited to one revision may take precedence over a shared record for that revision. Precedence is stated explicitly in the per-title index; nothing is inherited implicitly from another revision (Brief §4, transfer rule).

## 6. Layout (Proposal)

```text
recipes/<title_id>/README.md                         status of the title
recipes/<title_id>/index.json                        records, precedence, supersession, reopened and withdrawn lineages, links to author sheets
recipes/<title_id>/<scene_id>/<record id>.json       detection record, one file per version
guides/<title_id>/author-sheet-<scene>-<slug>.md     author sheet (Brief §9 puts author sheets under guides/)
reports/<yyyy-mm-dd>-withdrawal-<slug>.md            withdrawal notice
```

## 7. Release eligibility

- Geometry must be independently derived from permitted uncoloured display evidence (DL D-005).
- Review any mask whose pattern might reproduce recognisable artwork or display content; prefer simple geometric regions where equally effective; withhold doubtful outputs pending review (Brief §8).
- Never store artwork, palettes, colour masks, project files, exports, masks extracted from existing colourisations, or keys for protected content here (Brief §8).
- A separate provenance record, named by the record's `provenance_id`, covers method, sources, contributor, permission review and release eligibility (Brief §5).
