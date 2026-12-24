# Contributor workflow

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../maps/README.md).

Status: **draft 1, 2026-12-21.** **To send in masks, see [`CONTRIBUTING.md`](../CONTRIBUTING.md) instead.** This guide is about detection records checked by hand, and no channel for contributing to those is open yet. The owner decides what the project itself publishes (Brief §8). What is already published may be shared under its [licence](../LICENSING.md). Source keys are explained in the [guides index](README.md#source-keys).

Related: [methodology](methodology.md) · [reports](../reports/README.md) · [recipe lifecycle](../recipes/README.md)

## 1. Principles

| Principle | Source |
|---|---|
| Raw material stays on the contributor's machine. Only a redacted report leaves it. | Brief §8 |
| Never upload ROMs, chip dumps, nonvolatile memory, emulator state, recordings, screenshots, videos, RAM, service data, third-party artwork, project files or exports | Brief §8 |
| Public issues never ask for copyrighted uploads | Brief §8 |
| Discovery never requires access to a protected colourisation package | Brief §8 |
| Emulated and real-machine results are reported separately | Brief §3.1, §7 |
| Ownership and permission are recorded for every contribution | Brief §8 |

## 2. Local capture and evaluation

The toolkit is a Python 3.8+ command-line program using the standard library only (DL D-008). Keep private material under your own private evidence root and set `WPC_PRIVATE_ROOT` to it. Run the commands in the top folder of this project, with `PYTHONPATH=src` in front of each `python3`.

| Step | What to do | Command |
|---|---|---|
| 1. Check the toolkit | Run the public checks; they need no private inputs | `sh scripts/check.sh` |
| 2. Identify the program | Verify each program chip by size and digest against the catalogue manifest. File and archive names are never used, and a revision is never inferred from a file, cabinet or artwork name (Brief §1). | `python3 -m wpcmask inventory identify PATH --catalogue catalogue`; only `full-match` (exit 0) identifies a ROM set ([catalogue README](../catalogue/README.md#rebuild), "Other commands"). Tested in `tests/inventory/test_identify.py`. |
| 3. Capture | Record with your emulator or capture device. Write a freeze-run record ([capture plan §3](twilight-zone/capture-plan.md#3-freeze-run-record)). | Pending: no capture build is documented or tested for contributors (MI-02). The toolkit reads existing files only. |
| 4. Check integrity and identity | Apply the corruption checks for your representation ([capture plan §6](twilight-zone/capture-plan.md#6-corruption-rejection)). Declare the title, revision and ROM set found in step 2 and check them against the catalogue; optionally seal them into a `wpc-capture/0.1` container. | `python3 -m wpcmask capture check FILE --summary --title-id T --revision-id R --romset-id S --revisions VIEW [--convert OUT]`, with `VIEW` written by `python3 -m wpcmask inventory view --catalogue catalogue --full`. Readers: `pinmame-dmd-txt/v1`, `wpc-lab-probe/v1` and the container. Tested in `tests/unit/test_pinmame_txt.py`, `tests/unit/test_probe.py`, `tests/unit/test_capture_container.py` and `tests/inventory/test_view_integration.py`. |
| 5. Evaluate | Replay the recommendation's record against your capture on the reference target; with your own labels, measure it | `python3 -m wpcmask match --bank RECORD --capture FILE [--plane-map RECORD_PLANE=CAPTURE_PLANE] [identity options]`; with labels, `python3 -m wpcmask metrics` with the same options and `--labels LABELS`. Both exit 1 when no record was evaluated. Tested in `tests/unit/test_matcher.py`, `tests/unit/test_metrics.py` and `tests/synthetic/test_milestone1_exit.py`. No recommendation exists yet to replay. |
| 6. Report | Generate a redacted report (§3) and review it yourself before sending | Partly: `python3 -m wpcmask metrics ... --report-id ID --date YYYY-MM-DD` writes a `wpc-evidence-report/0.1` with report-local capture pseudonyms and no file digests (tested in `tests/unit/test_cli.py`). The counterexample report (§4) is written by hand: no command redacts conditions, steps or other free text. |

"Pending" means the command is not yet implemented or not yet tested for this workflow. This table names a command only after it exists and is tested.

## 3. Redacted report contents

A report contains only the items below (Brief §8). Everything else stays local.

| Item | Example form |
|---|---|
| Catalogue IDs | `twilight-zone`, `twilight-zone@9.2`, `pinmame:tz_92` |
| Program identity check | Matched catalogue manifest: yes / no / not checked |
| Conditions | Pricing, free play, players, language, changed adjustments; "unknown" where not read |
| Evidence class | Emulated (emulator and version) or physical (capture device and version) |
| Representation and plane | The capture's source representation, for example `pinmame-dmd-txt/v1`, plane `lit`, or `wpc-lab-probe/v1`, plane `page`. A file converted to the `wpc-capture/0.1` container keeps its source representation; name the container only as the file format. |
| Target build | Reference replay version, or editor build, or firmware and hardware |
| Recipe version | Record ID and version, library release or commit |
| Expected event | Scene and trigger window as defined in the sheet |
| Actual event | Missed, late, early, wrong scene, forbidden retrigger, conflict, stale after exit |
| Aggregate counts | Fields, activations by class, episodes; never field contents |
| Minimal reproducing steps | In words: what to do on the machine to reach the state |

Never include: display rows or images, screenshots, video, dumps, RAM, nonvolatile memory, player initials or other identifiable player information, device serial numbers, absolute paths, account names, private folder or file names, digests of private files (including `sha256:` capture IDs), secrets, or any file from a colourisation project.

## 4. Counterexample report template

```text
Counterexample report
report id:          <contributor-chosen short id>
date:               <yyyy-mm-dd>
contributor:        <pseudonym>; permission to use this report: <yes / ask first>
record:             <record id> version <n>; library <release id or commit>
title / revision:   <title_id> / <revision_id> / <romset_id>
program check:      matched catalogue manifest: <yes / no / not checked>
conditions:         pricing <...>; free play <...>; players <...>; language <...>; changed adjustments <...>
evidence class:     <emulated: emulator and version | physical: capture device and version>
representation:     <representation>, plane <plane>
target:             <reference replay version | editor build | firmware + hardware>
expected:           <scene, trigger moment>
actual:             <missed | late | early | wrong scene: <scene> | retrigger | conflict | stale after exit>
counts:             <n> activations, <n> episodes affected, in <n> sessions
steps to reproduce: 1. ...
                    2. ...
not attached:       no recordings, screenshots, ROMs, memory, project files or artwork
```

## 5. Correction and withdrawal

Follows Brief §7 (reopening) and §8 (correction and withdrawal process). Proposal for the details:

| Stage | Action | Record |
|---|---|---|
| 1. Receive | Acknowledge; check that the report contains no disallowed material; if it does, delete that material and tell the contributor | Private intake log |
| 2. Reproduce | Reproduce privately on the stated revision, conditions and target | Private evaluation report |
| 3. Confirm or reject | Confirmed: the record is reopened. Not reproduced: record why and ask for more steps. | Intake log |
| 4. Decide | Narrow the record's scope, fix it with fresh held-out tests, or withdraw it | New record version or withdrawal notice ([recipe lifecycle](../recipes/README.md)) |
| 5. Publish the change | Only with owner approval: release note, coverage delta, withdrawn records listed | Release notes |
| 6. Preserve | The old record stays available for users pinned to it, with a link to its successor or withdrawal | Supersession links |

Corrections to catalogue facts follow the same stages, with the source that corrects the fact.

## 6. Contribution records

For each accepted contribution, keep a provenance record separate from the detection record (Brief §5): method, sources, contributor, ownership, permission review and release eligibility. A contribution without a permission record is not released.
