# Reports

Status: **draft 2, 2026-12-21; §3 test coverage updated 2026-12-22 (after the first capture batch, after the multi-title batch, and after the review of its write-up).** Report types kept in this folder and the redaction rules every public report follows. The owner approved publishing this repository on 2026-12-24 (DL D-037). Source keys are explained in the [guides index](../guides/README.md#source-keys).

Unredacted working reports stay in the private evidence root (`WPC_PRIVATE_ROOT/reports/`). This folder holds only redacted reports.

## 1. Report types

| Type | Contents | Source |
|---|---|---|
| Progress report | Date, commands, files, counts, tests, unresolved identities, first counterexample, next decision needing hardware or data | Brief §9, first work session, step 5 |
| Inventory and coverage report | Titles, known program revisions, emulator sets, identified local sets, revisions captured, scenes labelled, recipes verified by target; each with its denominator and the catalogue date | Brief §1 |
| Evaluation report | Per candidate: measures and counting rules from the [methodology](../guides/methodology.md#2-measures-and-counting-rules), scored over the full session and over the labelled episodes, per condition and worst case, baseline, sample sizes, representation, window rule, `merge_gap`, split manifest digest, commands and software versions. Never a window starting at a fixed field such as 2,820, which is a historical comparison boundary only. | Brief §3, §3.6, §7 |
| Failed-case analysis | A failed or ambiguous case, with the failure class and what evidence would resolve it | Brief §9, milestone 2 |
| Transfer report | Steps T1–T3 per direction, failure classes, controls rerun | Brief §4; [split plan §4](../guides/twilight-zone/split-plan.md#4-transfer-tests) |
| Compatibility table | Independent columns for replay, editor and original device; untested unless linked to evidence | Brief §6; [interoperability experiment](../guides/interoperability-experiment.md#4-compatibility-table) |
| Counterexample summary | Redacted counterexample reports and their outcome | Brief §7, §8; [template](../guides/contributor-workflow.md#4-counterexample-report-template) |
| Withdrawal notice | Record ID and version withdrawn, date, reason with the counterexample or report reference, affected conditions and targets, any replacement, approver | Brief §7, §8; [recipe lifecycle §4](../recipes/README.md#4-withdrawals-proposal) |

## 2. Naming and format (Proposal)

- File stem `<yyyy-mm-dd>-<slug>`, for example `2026-12-22-multititle-timebase`. The stem is the report ID.
- Markdown for people; optional JSON with the same stem for machines. Evaluation reports in JSON use `wpc-evidence-report/0.1` ([schema](../schemas/evidence-report.schema.json)) with `inputs.identities: "pseudonymous"`, the default of `python3 -m wpcmask metrics --report-id`: captures are named `capture-1`, `capture-2`, ... within the report and no source digest is included. `--private-identities` keeps content-bound capture IDs and source digests, for private working reports under `WPC_PRIVATE_ROOT/reports/` only.
- JSON is deterministic: `sort_keys=True`, `indent=2`, trailing newline, UTF-8, LF. Dates are passed explicitly, never read from the clock (DL D-008).
- A report is never edited once staged for review. Corrections are a new report that names the old one.
- Only the latest progress report is kept here (DL D-034).

## 3. Redaction rules

A public report may contain:

- Catalogue IDs, conditions, representation names, target and build identifiers
- Aggregate counts with numerators and denominators
- Record IDs and versions, mask geometry that has passed release review, and keys only where verified for the named target
- Commands that run without private inputs, or that name private inputs only relative to `WPC_PRIVATE_ROOT`

A public report must not contain (Brief §8; DL D-002):

- ROM or chip content, nonvolatile memory, emulator state, RAM or debug logs
- Display fields in any form: rows, images, screenshots, video, dumps or excerpts of real captures
- Service data, high-score initials or any other identifiable player information
- Third-party artwork, project files, palettes, colour masks, exports, masks extracted from existing colourisations, or private mappings
- Digests of private files in any form, including content-bound capture IDs (`sha256:` plus a file digest), source file digests and label capture IDs. A private working report keeps them, so the public report can be traced to private evidence through that report, never through the public text.
- Private folder or file names, including the previous lab's run-folder names, and scenario classes derived from them; use classes defined from content, such as `start-up`
- Absolute paths, account names, device serial numbers, secrets or keys for protected content
- PinMAME source text (extracted facts and file and line references are allowed)
- Unverified compatibility claims: an untested cell says "untested"

`tests/repo/test_privacy.py` catches some leaks, in listed forms only: home-folder, users-folder and other common local paths (also URL-encoded, in any case), display-dump rows in any setting, forbidden file types, files that are not strict UTF-8 (which would hide text from every other check), and symbolic links to files or folders. When `WPC_PRIVATE_ROOT` is set, even to an empty value, it also catches the account name, the private root's folder name and the names of imported private folders (plain words only in code or path form), and it fails rather than skips if any kind of private input it needs is missing (it cannot tell that one batch's records are missing while others remain). It also catches private digests, whole, as fragments of 12 or more hex characters, as 8-character prefixes (a shortened digest) or short suffixes, also when written in colon-separated pairs, and public files byte-identical to a file with such a digest. It checks each public file's path as well as its text. Private digests are those of imported files, of every private tool file, and of this project's own records (plans, indexes, run records, corrections, observation records, split manifests and their sidecars, program-image manifests, and private reports in Markdown or JSON at most one folder below the private reports folder), together with every digest written in those records. Not covered: runs without a plan, the private scratch, capture-build, upstream and redaction folders, and deeper reports. The empty file's digest is never counted, nor are those of the two files in `tests/handover/`, which are published on purpose. Records pin the current digests of some public files by design (the pipeline's source under `src/wpcmask` and `catalogue/romsets.json`). Such a digest is exempt only while the file at a pinned path has exactly that digest, and every public file carrying it must itself be pinned to it. With a private phrase list present, the test also catches display text the redaction rules forbid, as written and as a reader would see it after decoding and markup removal, without repeating it here. The private list may except a file for one pattern at an exact number of matches; more fails, and fewer fails as stale. With `WPC_RELEASE_CHECK=1`, as the release step uses, every exception is ignored. The private root's layout names (such as its runs, program-image, reports, tools and redaction folders) are public: commands and the test name private inputs relative to `WPC_PRIVATE_ROOT`. Failures name public files as they are, counts, and private files only by their top folder and a short hash of their path. Never run the test with `--locals`, `-l` or `--showlocals` while `WPC_PRIVATE_ROOT` is set: those options print the private values held in failing frames. Synthetic tests check the collection, the exemption, the normalisation and the failure messages without private inputs, and leaks planted in scratch copies of the repository were caught ([multi-title report §9](2026-12-22-multititle-timebase.md#9-files)). The private checks cannot run in continuous integration, so the owner runs this test with `WPC_PRIVATE_ROOT` set on a staged copy before approving a release. `wpcmask.evidence.check` refuses a pseudonymous report that contains a SHA-256 digest. They do not replace the owner's review of staged files, generated pages, archives, commit history and build logs (Brief §8).
