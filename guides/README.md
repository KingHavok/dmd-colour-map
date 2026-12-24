# Guides

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../maps/README.md).

Status: **draft, 2026-12-21; source keys updated 2026-12-22 (Capture report).** Nothing here is finished. No compatibility with any editor or device is claimed ([decision log](../docs/decision-log.md) D-007).

**To colour a game you need none of these guides: use the [mask maps](../maps/README.md).** The maps were found and tested by program (DL D-031, D-033). These guides are about separate work, detection records checked by hand.

These guides prepare the Twilight Zone 9.2 versus 9.4H pilot and describe how evidence is collected, labelled, split, evaluated and reported. They were written before any detector was fitted, as the brief requires (Brief §9, first work session, step 4).

## Contents

| Guide | Purpose |
|---|---|
| [methodology.md](methodology.md) | Measures and counting rules, proposed pilot gates, discovery workflow, transfer rule, evidence levels, known differences from the reference pipeline |
| [contributor-workflow.md](contributor-workflow.md) | Local capture and evaluation, redacted reports, counterexamples, correction and withdrawal |
| [author-sheet-template.md](author-sheet-template.md) | Template for one recommendation, with the blank-grid mask diagram convention |
| [interoperability-experiment.md](interoperability-experiment.md) | Synthetic test of editor and device behaviour, and the compatibility table |
| [twilight-zone/scene-definitions.md](twilight-zone/scene-definitions.md) | Scope, scene IDs, `twilight-zone.score.live` boundaries and variations, confusers |
| [twilight-zone/labelling-checklist.md](twilight-zone/labelling-checklist.md) | Positive and negative checklists, confidence, unknown spans, adjudication |
| [twilight-zone/capture-plan.md](twilight-zone/capture-plan.md) | Run matrix, freeze-run record, representations, alignment, corruption checks, new runs |
| [twilight-zone/split-plan.md](twilight-zone/split-plan.md) | Session families, held-out and transfer sets, transfer tests |
| [twilight-zone/author-sheet-score-live-DRAFT.md](twilight-zone/author-sheet-score-live-DRAFT.md) | Draft author sheet for the live score; all evidence pending |
| [twilight-zone/missing-inputs.md](twilight-zone/missing-inputs.md) | What milestones 2 and 3 still need, and from whom |

Related: [recipes/README.md](../recipes/README.md) (record lifecycle), [reports/README.md](../reports/README.md) (report types and redaction), [decision log](../docs/decision-log.md).

## Source keys

Every claim in these guides is sourced, marked **Proposal**, or marked **unknown** / **to establish**. Tool and device behaviour is **untested** unless a linked report says otherwise. An **inference** is a conclusion drawn from a source that the source does not state; it is always labelled as one.

| Key | Source |
|---|---|
| Brief §n | The owner's project handover, "WPC detection mask and trigger library", draft 1, section n. Not part of this repository. |
| DL D-nnn, DL Q-nnn | Entries and open questions in the [decision log](../docs/decision-log.md) |
| PinMAME `<file>:<line>` | The pinned PinMAME snapshot `3c645a7` (DL D-003), kept in the private evidence root, not in this repository. Only extracted facts (set names, parent and clone relations, years, manufacturers) and line references are repeated. Short file names: `tz.c` is `src/wpc/sims/wpc/full/tz.c`; `driver.c` is `src/wpc/driver.c`; `dmd.md` is `docs/dmd.md`. Checked 2026-12-21. The current-release snapshot `v3.7.0-1262-22e78fd` has the same Twilight Zone entries: in `tz.c` at the same lines, in `driver.c` at lines 3157–3188 instead of 3082–3113. |
| Catalogue | This project's catalogue build (milestone 0), described in [catalogue/README.md](../catalogue/README.md). It was first generated on 2026-12-21, while these guides were being revised. Twilight Zone facts here are cited to PinMAME by file and line, the same references the catalogue records as its sources, and were checked against the catalogue build of 2026-12-21: 32 Twilight Zone sets with the same names. The catalogue's release classes are rule-based and partly low-confidence; these guides treat every release class as unverified until the catalogue's review queue is resolved. |
| Lead context | Facts given by the project lead on 2026-12-21 and not yet recorded in a public file. Each is marked where used. |
| Import summary | Counts from the private import manifest of the previous lab's emulated runs, 2026-12-21, as given by the lead. The manifest and runs stay in the private evidence root. Only counts and scenario-class names are repeated here, never folder or file names. The manifest's attribution of each file to a PinMAME set agrees with the identity later established from content (Corpus report §2). |
| Corpus report | Counts-only inventory of the imported runs (identity from content, integrity, duplicates, session families), 2026-12-21. Supersedes the Import summary where they differ. It is not kept in this repository (DL D-034); the owner has a copy. |
| Capture report | Counts-only report of the first 84 emulated Twilight Zone runs recorded for this project, 2026-12-22. It is not kept in this repository (DL D-034); the owner has a copy. |
| Pipeline | The reference pipeline in [`src/wpcmask/`](../src/wpcmask/) as of 2026-12-21. Differences from these guides are listed in [methodology §7](methodology.md#7-known-differences-from-the-reference-pipeline). |
| P2D editor | PIN2DMD editor guide, <https://pin2dmd.com/editor/>, read 2026-12-21 for terminology only |
| P2D ch. 6, 8, 9 | PIN2DMD tutorials: [keyframing a dynamic content scene](https://pin2dmd.com/chapter-6-keyframing-a-dynamic-content-scene/), [ColorMask layered mode](https://pin2dmd.com/chapter-8-advanced-coloring-using-colormask-layered-mode/), [ColorMask or Replace sequence mode](https://pin2dmd.com/chapter-9-colormask-or-replace-sequence-mode/), read 2026-12-21 for terminology only |

## Conventions used throughout

| Item | Convention | Source |
|---|---|---|
| Title ID | Lowercase slug of the canonical title: `twilight-zone` | DL D-004 |
| Revision ID | `<title_id>@<release-label-slug>`: `twilight-zone@9.2`, `twilight-zone@9.4h`. When two sets of one title share a label, both IDs take `~<set>`, for example `<title_id>@1.0~<set>` (no Twilight Zone revision has one) | DL D-004, D-012; [catalogue README](../catalogue/README.md#identifiers) |
| ROM set ID | `pinmame:<set>`: `pinmame:tz_92`, `pinmame:tz_94h` | DL D-004; set names from PinMAME `tz.c:513`, `tz.c:515` |
| Scene ID | `<title_id>.<family>` or `<title_id>.<family>.<name>`, meaning only, never revision or layout | [scene-definitions.md §3](twilight-zone/scene-definitions.md#3-scene-and-layout-id-rules-proposal) (Proposal) |
| Layout ID | `<scene_id>.l<nn>`, for example `twilight-zone.score.live.l01`; accepted by the record validator's ID pattern | [scene-definitions.md §3](twilight-zone/scene-definitions.md#3-scene-and-layout-id-rules-proposal) (Proposal) |
| Geometry | Spans `[y, x_start, x_end_exclusive]`, top-left origin, zero-based, x right, y down, 128 × 32 | Brief §5 |
| Reference target | `reference-binary-lsb0-crc32-v1`: pixel `(x,y)` is bit `x % 8` of byte `16*y + x//8`; AND with mask; CRC32 of 512 bytes | Brief §5 |
| Field index | 0-based position in one capture's field sequence, for one representation. Start inclusive, end exclusive. What one field is differs by representation ([methodology §2.2](methodology.md#22-what-a-field-is-per-representation)). | Label format `wpc-labels/0.1` |
| Representations | `pinmame-dmd-txt/v1`, `wpc-lab-probe/v1`; never interchangeable. `wpc-capture/0.1` is this project's container format, not a representation: a converted file keeps its source representation, and labels and records name that | DL D-006; [`capture/container.py`](../src/wpcmask/capture/container.py) |
| Private locations | Named relative to the private evidence root (`WPC_PRIVATE_ROOT`), never by absolute path | DL D-002 |
