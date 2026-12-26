# Decision log

Each entry records a decision, who made it, and why. Superseded entries stay in place with a link to their replacement. Release approval is separate from development: an entry authorises publication only where it says so, as D-037 does.

## D-001 · Scope · 2026-12-21 · owner brief

Bally/Williams WPC pinball with a 128 × 32 dot matrix display. Inventory the whole WPC family from day one. Qualify the original WPC dot matrix (`GEN_WPCDMD`) and Fliptronics (`GEN_WPCFLIPTRON`) groups first. Track DCS, Security, the WPC-95/DCS hybrid and WPC-95 separately until their display paths have been checked. Keep a reasoned exclusions list (alphanumeric, other display sizes, other platforms, non-pinball devices) and a review queue for uncertain entries.

## D-002 · Two storage areas · 2026-12-21 · owner

This repository is the public project, subject to review. It is a local git repository with no remote. A separate private evidence root sits outside this repository and its history, referenced by the `WPC_PRIVATE_ROOT` environment variable. Public builds and tests must pass without it. Public staging copies only files matched by `publish-allowlist.txt` (`tools/stage_public.py`). Nothing is committed, pushed or published without the owner's explicit approval.

*Note 2026-12-24 (D-037):* the owner has since had it published. It is now a public repository at https://github.com/KingHavok/dmd-colour-map. The private evidence root stays separate.

## D-003 · Upstream source snapshots · 2026-12-21 · owner approved download

- Pinned: PinMAME `3c645a73e4747703af85516939927577fa52d113` (committed 2026-11-06), the snapshot named in the brief.
- Current release for comparison: `v3.7.0-1262-22e78fd` (commit `22e78fd5d1a800ca4e12eb5caccbc47fc257d6b3`, published 2026-12-07). It is the newest dated release and post-dates the pin, but GitHub marks it as a prerelease. The last stable release, 3.6.0 (2025-01-29), has not been compared.
- Only `src/wpc/` and `docs/dmd.md` were fetched (sparse, shallow). Both snapshots live in the private evidence root. Public files carry extracted facts and source references, never PinMAME source text.
- Not fetched: the PinMAME licence file and `release/VPMAlias.txt`. Licence review and upstream alias import remain open (Q-001, Q-004).

## D-004 · Identifiers · 2026-12-21

Title, revision and ROM-set identifiers are separate. The scheme is defined and tested in `catalogue/README.md`. A revision is not inferred from ZIP names, cabinet names, artwork names or display similarity. Program chips are verified individually by size and digest against the catalogue manifest.

## D-005 · Evidence policy · 2026-12-21 · owner brief and owner instruction

- Detectors are discovered from original uncoloured display evidence only.
- "The previous lab" is an earlier project of the owner's own. The previous lab's artwork, masks, keys, recipes and documents are not used as seed data, target labels or required results. Any comparison with an existing colourisation is a separate private evaluation.
- Useful files from the owner's other projects are copied into the private evidence root. Copies are read-only, hash-verified and listed in a manifest. The source projects are never modified.
- Imported previous-lab captures are treated as development data for this project, because the previous lab already used them to develop and tune its own detectors. Frozen held-out tests need fresh, independently scheduled sessions.
- Emulated and physical evidence are kept separate. Every capture records its representation and any conversion.
- Adapter captures (text dumps, probe files) can be declared emulated or physical, never synthetic. Synthetic records are never matched against non-synthetic captures.

## D-006 · Capture representations are not interchangeable · 2026-12-21

PinMAME text dumps written by the lab's patched emulator are brightness-composited (observed levels 0–3) and written only when the display changes. The lab's probe files hold per-scan page snapshots and row-timed reconstructions with loss counters. These are different representations. A detector, key or metric measured on one is not assumed to hold on the other, or on any device input. `wpc-capture/0.1` is this project's container format, not a representation. Integrity reports name the format they were read from as `reader_format`. Records declared for one representation are not evaluated on another unless explicitly requested, and such runs are flagged.

## D-007 · Compatibility claims · 2026-12-21

No compatibility is claimed for PIN2DMD, ColorPrism or any other target. The compatibility table keeps independent columns for replay, editor and original device. Each cell remains "untested" until a named build or firmware is tested and the evidence is linked.

## D-008 · Tooling · 2026-12-21

The public toolkit uses Python 3.8 or newer with the standard library only. Data is version-controlled JSON with deterministic serialisation. The catalogue date is passed explicitly, never read from the clock.

## D-009 · Revision records and program images · 2026-12-21

The catalogue keeps one revision record per emulator ROM set. "Known program revisions" counts distinct program images (`program_image_id`). Sets that share a program image but differ elsewhere, such as sound, are linked as alias groups with `display_equivalence: "unreviewed"`. They are never merged until a display-relevant review says they may be. This is the conservative reading of the brief's rule that sound-only variants become display aliases only after checking. The grouping can be tightened later without renaming existing IDs.

## D-010 · Incident: write inside the pinned snapshot's git metadata · 2026-12-21

During the inventory build, a `git status` inside the pinned PinMAME snapshot refreshed its `.git/index`. It also lazily fetched one 423-byte blob of the same commit from the upstream repository. Afterwards all 302 fetched source files still matched their commit blob hashes, and the 304 files of the current-release snapshot matched as well. Both snapshots and all imported copies are now read-only. Tools read the commit with `GIT_NO_LAZY_FETCH=1` and `GIT_OPTIONAL_LOCKS=0`, and a test checks that a build leaves a snapshot untouched.

A second, smaller write came to light in the integration review: a `.git/fsmonitor--daemon` folder in the pinned snapshot, created at 18:59:17 with a cookie written at 20:19:59. It came from the desktop application's own git file-system watcher, which starts when a shell's working directory moves into a repository. The lead's shell had moved into the snapshot while inspecting it. Read-only permissions were applied at 20:20:09, after the last write. No source file was affected. Rule from now on: never change directory into a snapshot; use `git -C` with the variables above. The watcher processes belong to the application and were left running.

## D-011 · Evidence status file · 2026-12-21

`catalogue/evidence-status.json` (`wpc-evidence-status/0.1`) is maintained by the lead from private evidence. It records counts and identifiers only, never paths. The catalogue build reads it for the coverage numerators and denominators.

Basis of the 2026-12-21 entries:
- **Identified local sets:** `tz_92` and `tz_94h`, by the size and checksums of their program chips.
- **Revisions captured:** 9.2 and 9.4H. Each revision counts only through runs whose recorded program SHA-1 and the archive at the recorded ROM path both match. 51 start-up runs whose archive is associated only by location are excluded (Q-010).
- **Scenes defined:** 15 draft scene IDs from the pilot scene definitions. None is labelled, and no recipe exists.

"Revisions captured" here means at least one accepted capture. It does not mean the "Captured" evidence level of the methodology, which also needs a frozen run record with a known configuration. Every current capture is development data with an unknown configuration.

*Note 2026-12-22:* the basis of the 2026-12-22 entries is D-020 (84 frozen runs of known configuration) for Twilight Zone, and D-028 to D-030 (18 frozen development runs) for nine revisions of eight other titles. The last sentence above describes the 2026-12-21 entries.

*Note 2026-12-23 (D-033):* the identified local sets are now the 49 ROM sets that the mask maps cover, each checked by its program chips with `inventory identify`. 47 of them are among the 172 qualify-first sets. The other two are League Champ and Strike Master, which the catalogue excludes as shuffle alleys. The recordings behind the maps do not count as captured revisions, because they are no frozen runs with a run record.

## D-012 · Release-class and label rules · 2026-12-21

Release classes come only from explicit rules over upstream text, documented in `catalogue/README.md`. Weak words such as "patch", "fix" or "hacked" can give at most low confidence. Twilight Zone 9.4H is `home` with low confidence, based on a single upstream comment, and it stays in the review queue. When two sets of one title share a label, both revision IDs take a `~<set>` suffix.

## D-013 · Identities in public reports · 2026-12-21

Public files carry no digest of a private file, including content-bound `sha256:` capture IDs and source digests, and no folder name of an imported tree. Public evaluation reports use report-local pseudonyms (`capture-1`, `capture-2`, ...), which is the default of `metrics --report-id`. `--private-identities` is for private working reports only. When `WPC_PRIVATE_ROOT` is set, `tests/repo/test_privacy.py` checks public files against the import manifests. This replaces the earlier allowance in `reports/README.md`.

## D-014 · Nothing tested means nothing passed · 2026-12-21

When no record was evaluated, the matcher returns `no-records-evaluated`, and `match` and `metrics` exit non-zero. A negative episode counts as tested only if an evaluated record of another scene can read its plane in every field. Evidence reports are refused for runs where nothing was tested.

## D-015 · Imported corpus structure · 2026-12-21

Under the split-plan rules, the 120 imported Twilight Zone runs form one session family. Scripts shared across revisions join the 9.2 and 9.4H runs. By content and starting state alone there are two families, one per revision. The imported corpus therefore cannot supply independent held-out, transfer or reserve sets, whatever the answer to Q-007.

## D-016 · Fresh capture runs approved; capture build · 2026-12-21 · owner approved

The owner approved recording fresh emulated Twilight Zone 9.2 and 9.4H runs (at least 80) from the verified `tz_92` and `tz_94h` program images with a pinned capture build. This answers Q-008 and covers MI-01, MI-02 and MI-17. It does not answer Q-005 (second reviewer) or name an independent schedule writer (MI-07); see D-018.

The capture build is PinMAME at the pinned commit `3c645a7` with four documented patches, built privately:
- the previous lab's host-path patch (emulator state stays inside each run folder);
- its probe header and hook patch, which write `wpc-lab-probe/v1`;
- one new patch that enlarges only the probe's buffers, from 12000 to 262144 shots and from 120000 to 1048576 events (about 35 emulated minutes).

The build reproduced an imported previous-lab run exactly:
- identical text dump;
- identical final nonvolatile memory;
- identical probe display sequence and events.

Probe capacity is a property of the build, not of the format. Run records state it, and the reader takes it as a parameter (`capture check --probe-capacity`, default 12000). A file exactly at capacity carries an `at-capacity` warning.

Program archives hold the program chip only, so the supporting chips are absent and recorded as absent. Every new run uses one fixed real-time-clock value.

*Corrected 2026-12-22 (D-029):* this paragraph first gave a wrong reason for the chips' absence.

## D-017 · Configurations are established inside each run · 2026-12-21

Each run starts from power-on with no nonvolatile memory. The S02 warm starts are the only exception: they load their own configuration's S01 final memory.

The run's own preamble establishes the configuration through the service menu:
- free play for K2;
- one pricing or free-play change for the exploratory K3x runs.

A shared starting memory would join every run that uses it into one session family (split plan §1). That would make independent transfer, held-out and reserve families impossible.

Adjustments are read back on the display in each configuration's S12 service-mode run.

*Note 2026-12-22:*
- X03 changes a 9.4H-only feature adjustment instead of pricing or free play. It was added by D-022.
- S12 was recorded only for K1, K2 and K3. Each K3x run shows its one change on the display in its own preamble, and its other adjustments are taken to be K3's. The K3x run records are amended to say so (D-023).

## D-018 · Seeds, generated schedules and sealed sets · 2026-12-21 · accepted by the owner 2026-12-22 for the first batch's validation and sealed runs (D-026)

No independent person was named to write transfer, held-out and reserve schedules (MI-07). The brief allows "a different person or generator seed". Until the owner names a person, these sets use seeded generators:
- **C01-style combined sessions:** a seeded generator.
- **Unscripted sessions:** a random-policy generator.

The generator seed changes a schedule's structure, not just its timing: the order and number of events, player counts, credit changes, shot sequences and ball durations.

Seeds for validation, transfer, held-out and reserve runs come from the operating system's entropy source when the run plan is written. Nobody chooses them. They are recorded in the plan before capture and never reused.

The recording tool prints no display content. It reports run IDs, integrity results and counts only, so recording a sealed set does not look at it.

The split plan's relation "schedules that differ only in timing offsets, seed or one parameter" is read as follows. Two outputs of a structure-randomising generator under independent seeds are different schedules, not near-identical ones.

If the owner rejects this reading, or names a person, the generated transfer, held-out and reserve sets become development data. Replacements are then written by that person.

*Note 2026-12-22:* the validation runs come from the same generators, so they depend on this reading too. Under a rejection, all 33 generated validation and sealed runs become development data. The generated runs also share preambles and generator code with development (D-025).

*Note 2026-12-22:* the owner accepted this reading for the 33 validation and sealed runs of D-020 (D-026). Later batches use it under the interim rule above, until the owner names a person.

## D-019 · "Unscripted" means generator-driven, not human play · 2026-12-21

Emulated "independent unscripted play" (run matrix S16; validation, transfer and held-out sessions) is driven by the seeded random policy of D-018: no designed scenario, random inputs and timings. No human played. Reports say "generator-driven" wherever these sessions are counted. Human-played sessions, emulated or physical, remain welcome as a separate evidence class.

## D-020 · First capture batch recorded · 2026-12-22

The 83 runs of the frozen run plan were recorded as one batch. They are the 80 of capture plan §9 plus one C01 development run per configuration. One supplementary exploratory run (D-022) went into a second batch. All capture files passed the corruption checks. The counts were in the capture report of that day, which is no longer kept here (D-034).

How the batch was protected:
- The run plan was written once, before capture. It fixes each run's set, configuration, schedule, seed, frame count and input-script digest. The recorder refuses a run whose rebuilt input differs.
- Validation and sealed seeds exclude every seed the schedule authors had used, ran or built.
- Attempt outcomes from verified scratch runs are copied into a record only when the frozen text dump is byte-identical to the verified run. This held for all development and exploratory runs. Validation and sealed records say "not assessed".
- An outcome the schedule author called "partial" is recorded as not reached, with the partial result stated (capture plan §10 allows reached or not, and why).
- Run folders and batch folders are read-only. The capture build's binary and notes are read-only.

A separate audit with adversarial verifiers checked the main batch and split manifest version 1. The supplementary run and manifest version 2 were made later and were rechecked separately (capture report §4, §5).

## D-021 · Configurations differ by their service visit · 2026-12-22 · known limitation

K2 and the K3x runs set their adjustment through the service menu inside each run; K1 and K3 make no service visit. Configurations therefore differ by more than the one adjustment:
- the service screens seen in the preamble;
- audit counters that count the visit;
- on 9.2, the test report having been viewed.

The input body after the preamble is identical across K1, K2 and K3 for every same-schedule row, and every body starts after the preamble. Accepted by the lead for this batch. Whether a later batch gives K1 and K3 the same service walk without a change, so that configurations differ by one factor only (Brief §3.3), is for the owner (Q-014).

## D-022 · `FREE ONLY` on 9.4H; supplementary run X03 · 2026-12-22

On this emulated build, 9.4H with fresh memory shows `FREE ONLY` although its free-play adjustment reads off and its pricing reads as on 9.2. Coins never produce a credit count. Changing pricing (X01) keeps `FREE ONLY`; free play on (X02) replaces it with the free-play text.

A scratch run found that a 9.4H-only feature adjustment removes `FREE ONLY`. Its on-screen name is kept in the private working report, because it was read from captures. That bears directly on MI-04, so one more exploratory run (X03) was frozen in a supplementary batch. It is development data, and it is within the approved budget of at least 80 runs. With the adjustment off:
- attract shows a credit count of zero;
- a complete game is played with no coin;
- one coin then adds half a credit.

`FREE ONLY` is therefore selected by an adjustment. With it on, the frozen runs insert coins before Start, and a scratch run, not frozen, began a game with no coin. In this emulation 9.4H therefore appears to start games without credit whichever footer it shows. K3 stays the fresh-memory 9.4H (capture plan §2); whether that is the brief's "observed home configuration" is Q-012.

## D-023 · Correction and amendment records; constant emulator files · 2026-12-22

The first run records kept the integrity checker's status but dropped its counts and issue codes. They also did not list two emulator configuration files that every run writes. Records are never edited (capture plan §3), so:
- **Correction records:** one per main-batch run (83), kept beside the batch and never in the run folder. Each names the SHA-256 of the record it corrects and carries the full checker summary from a re-check of the frozen files. All 83 re-checks agree with the original status. The 4 probe warnings and all 84 excluded windows are now recorded. The recorder now keeps the full summary and lists other files. X03 was recorded with the fixed recorder and needs no correction record of this kind.
- **Amendment records:** a later correction of one field of one record. It names the record and every earlier correction of it. Three amend the K3x records' statement of how adjustments were read back, because no K3x S12 run exists (D-017 note). A fourth, from the recheck, corrects X03's attempt evidence: how long the factory `FREE ONLY` message shows at boot, before the preamble. The outcome is unchanged.
- **Constant files:** a file whose content is identical in every new run, whatever the run's inputs, carries no session information. It does not join families under the identical-content relation (split plan §1). Split manifest version 2 lists the two such files and supersedes version 1, which did not state the rule. Without this rule every new run would join one family, so the sealed sets depend on it. The lead adopted it after capture and applies it under D-026; the owner may overrule it.
- **Logs and marks:** emulator logs and input-mark files are excluded from the identical-content relation by name, as in version 1. Identical logs or marks do not imply identical captures. The 2026-12-21 corpus inventory did use identical emulator logs to join imported runs. That merged more, never less, so it is the cautious side for development data.
- **Exposure log:** manifest version 2 adds an `exposures` list for disclosed looks at reserved data, beside the access log. Validation runs are stored beside development runs, so scripts select runs by their planned set, never by folder.

## D-024 · Emulation without sound · 2026-12-22 · known limitation

Runs are made with sound disabled, and the archives hold only the program chip (D-016). On 9.2 every power-on shows a test-report prompt. Every service entry shows a test report of a sound-board fault. 9.4H shows neither. The likely cause, not verified, is the missing sound hardware. Boot and service scenes from this build on 9.2 are labelled as they appear and marked as a possible emulation artefact (Q-013).

## D-025 · Deviations from the brief and plans in the first batch · 2026-12-22 · disclosed for owner review

- **Gates not reviewed before the final test set (Brief §7).** The brief asks for the proposed pilot gates to be reviewed before the final test set is collected. The held-out and reserve sets were recorded first. They are unopened and unlabelled, so the review can still come before any result (Q-015).
- **Shared preambles and generators.** Every validation and sealed run has a preamble identical to the development preamble of its configuration. It comes from the development generators and carries the same schedule labels as the development C01 and S16 runs. By deterministic emulation, its display at least up to the body start, about 140 emulated seconds, is expected to repeat development content. This is not checked, because sealed captures are not viewed. The shared-helper reason that joins the development runs into one family is not applied to these runs; that rests on D-018. *Adopted by the lead 2026-12-22 (D-026):* episodes of a validation or sealed run that begin before its first body input (boot, preamble and first attract) count as development-equivalent. They do not count towards that set's episode counts or as its independent evidence. The full session is still scored from the first to the last field (methodology §2.4). The owner may overrule it.
- **Score ranges (split plan §3).** Held-out schedules were to aim for score ranges and widths not used in fitting. The generators do not aim for any score. Score widths seen only in sealed sets will be listed after labelling.
- **One factor at a time (Brief §3.3).** See D-021; the owner decides with Q-014.
- **Where seeds were recorded (split plan §3).** The plan asked for seeds "recorded in the manifest before capture". They were recorded in the frozen run plan before capture, and the manifest, written after capture, repeats them. The split plan's wording now says so. The owner may restore the original rule for later batches.

## D-026 · Seeded generators accepted as the independent schedule source · 2026-12-22 · owner

Asked about the 33 validation and sealed runs of D-020, the owner accepted generator-seeded schedules (D-018) as their independent schedule writer. Two outputs of a structure-randomising generator under independent seeds count as different schedules (D-018). The validation and sealed seeds came from the operating system's entropy source and exclude every seed the schedule authors had used, ran or built (D-020). This answers Q-011, and MI-07 for the first batch. The 27 sealed and 6 validation runs keep their roles. Later batches use the generators under D-018 until the owner names a person.

The owner's answer named the generators only. Two rules that the independence of those 33 runs rests on are applied by the lead, and the owner may overrule either:
- **Pre-body episodes (D-025):** episodes of a validation or sealed run that begin before its first body input (boot, preamble and first attract) count as development-equivalent. They do not count towards that set's episode counts or as its independent evidence. The full session is still scored from the first to the last field (methodology §2.4). The preambles contain no game play, so no live-score episode is lost; boot, service (K2) and attract negatives before the first body input are. The boundary is each run's own first body input, taken from its rebuilt schedule, never a fixed frame (split plan §7).
- **Constant files (D-023):** files identical in every new run, whatever its inputs, do not join families. Without this rule every new run would join one family.

This answer does not settle the gates review before labelling (Q-015) or the second reviewer (Q-005).

## D-027 · Timebase residual tolerance deferred until more titles are captured · 2026-12-22 · owner

Since KD-12 was partly resolved, `capture compare-packing` treats every text-to-probe pair whose probe page was shown for a single shot as a chance match. It then fits a least-squares line over the rest. The rule also rejects genuine pages shown for one scan, so `pairs_rejected` overstates chance matches. A residual tolerance per representation would tell the two apart.

The owner chose not to set that tolerance from one game. It is decided after emulated captures of more WPC titles (Q-017). Until then:
- the single-shot rule stays;
- `pairs_rejected` is an upper bound on chance matches, not a count of them;
- the MI-09 answer and the fit results stay limited to Twilight Zone captures from this project's capture build.

## D-028 · Emulated runs of eight more Fliptronics titles · 2026-12-22 · owner

The owner approved 16 emulated runs, an attract run and a short game on each of eight Fliptronics titles whose program images are available locally:
- The Addams Family (L-5);
- Black Rose (L-4);
- Creature from the Black Lagoon (L-4);
- Doctor Who (L-2);
- Bram Stoker's Dracula (L-1);
- Fish Tales (L-5);
- The Getaway: High Speed II (L-5);
- White Water (LH-6).

They use the Twilight Zone capture build (D-016) and serve the timebase tolerance (D-027, Q-017, MI-28). They are development data only: no scene is defined for these titles, and no detector claim rests on them. Each program image is copied from a local archive and identified by its content against the catalogue; no capture, label, mask or result of the previous lab is used (D-005). All eight are Fliptronics machines, so the runs test the tolerance across titles, not across hardware generations.

## D-029 · Multi-title batch recorded; record corrections · 2026-12-22 · lead

The 16 runs approved in D-028 were recorded and sealed. All pass both integrity checks with no lost shots or events ([multi-title report](../reports/2026-12-22-multititle-timebase.md)). A review before recording found that the first schedules never ended a game. The plunge hold, the drain and the number of cycles were fixed and re-checked on all eight titles before the plan was frozen. An audit after recording found no defect in the run data. It found two record-level faults, which correction records now fix (D-023: separate records, never edits):
- **Supporting-chip wording:** the records of this batch and of both Twilight Zone batches gave a wrong reason why the archives lack the chips other than the program chip. The archives simply hold the program chip alone. D-016 is corrected the same way.
- **Catalogue match not pinned:** the records state the catalogue match as a constant and pin no catalogue. The correction records name the catalogue the match was checked against after recording.

The audit also noted gaps against [capture plan §3](../guides/twilight-zone/capture-plan.md#3-freeze-run-record) that no correction record fills, in this batch's records and in both Twilight Zone batches' records. The `duration` block holds the requested frame count and the probe's shots and times only: the text dump's first and last ticks are recorded, but only among the integrity facts. The capture software is given by file digests, with no name and version.

Later batches of the multi-title recorder write record format 0.2. It computes the match and pins the catalogue. It records the batch, the plan digest and the command line, names the capture software and its record format, and gives the text dump's duration. It also fails integrity on a missing output. The tool files are still identified by digest. The batch's timebase evidence for Q-017 is in the report (§6, §7). The tolerance remains the owner's decision.

The privacy test now also hashes the private records themselves and reads private JSON reports. It ties its exemption for public pipeline digests to the records that pin them (report §9).

## D-030 · The Getaway L-2 runs; display scope · 2026-12-22 · owner

The owner approved an attract run and a short game on The Getaway L-2 (`pinmame:gw_l2`), the one further production revision of these titles found locally within the owner's scope (for The Getaway, L-2 and L-5 only, a limit lifted by D-033). They were recorded as a separate batch with the same schedule generators and record format 0.2: the attract schedule unchanged, the game with a new seed. Both pass integrity. As on L-5, play stopped with the third drain and the game reached game over and returned to attract. These game-play observations, made after recording, are in the game run's frozen observation record. Each L-2 run has one beside the run folders, which also records the start-up prompt; it names the run record's SHA-256, adds observations and corrects nothing. They are development data only, like D-028. Results: [multi-title report §6](../reports/2026-12-22-multititle-timebase.md#6-timebase).

The owner also directed that the project maps the video display. Sound is mentioned only where it changes what the display shows, as in D-024.

## D-031 · The mask map is the product · 2026-12-22 · owner

*Replaced in part 2026-12-23 (D-033):* there is now one map per game, shared by all its production versions. The rules and figures below are those of the first maps, one per version.

The owner restated the goal: a mask map per game and version, for people who colourise these displays, with the best masks found by program, packaged as a community project. Work goes ahead for every version whose ROM is held, without a go-ahead at each step. Technical questions are settled by the lead and logged here.

- The maps are in [`maps/`](../maps/README.md), made by `python3 -m wpcmask map make`. They cover eleven versions of nine games.
- They are a different thing from the recipes of the brief. A map is found and scored by program, on emulated games, and says so. It has no labelled evidence, does not use the sealed Twilight Zone runs, and claims nothing about editors or devices.
- Masks are found on one set of recordings and scored on another. The game's own screen number, read from the running program, says which screen is up.
- The rules were adjusted while looking at one test set. The published figures come from other games with new random seeds, scored once after the rules were frozen. Twice, reviewers' findings then changed the rules, so those games were given up and new ones recorded. The published figures come from the third set. A separate recount from the published masks and codes gives the same figures.
- A mask counts as catching a screen only if it is listed under that screen.
- The game's number can be wrong when a screen is called up on purpose: some of the game's routines store the number they asked for while the forced screen is drawn. This was common on Black Rose and White Water. On Doctor Who the numbers were mostly right, because it draws the screen it asked for when the forced one does not exist. The recorder now marks the number as unknown whenever the two can differ, until the game next sets one, and those stretches count for no screen.
- A few rare screens, such as initials entry on Twilight Zone, are reached too seldom by random play. Extra games were recorded and only those that reached them were kept, with separate seeds for finding and for testing.
- Rules that came out of testing:
  - A look counts for a screen only if it mainly belongs to it, so the score line showing under an award is the score's.
  - A part that unlike screens share, such as a border, is never a trigger on its own.
  - A mask that is wrong now and then is kept only for a screen that would otherwise have none for most of its time, and its error rate is shown.
  - A code is given for a bit plane only if neither plane of another screen matches it. Masks are chosen with this in mind, and a few extra triggers are listed only for tools that compare bit planes.
  - The old picture may stay up for a moment after the number changes, and that is not a wrong match. The search allows it as long as the old picture is plainly still there. The test allows 1.5 seconds and counts the rest.
  - A mask that sees nothing but one solid block says little about the picture. It counts only for its own screen, and few are tried.
  - A trigger that is right less than 80% of the time during the search is dropped if better ones cover at least half of the screen.
  - A mask is listed if it adds at least 4% of one screen, or is the best that a screen left without any can get. A list holds 64 masks at most, because that is what the ColorizingDMD editor can hold.
  - The search looks a second time at pictures that no mask catches, with the parts that led nowhere blanked out. This finds captions that flash inside a shared border.
  - A look seen only while another screen was called up on purpose does not count if the screen has other looks.
- The emulator changes that make the recordings stay private until their licence has been checked (Q-001).

## D-032 · Timebase tolerance (Q-017) · 2026-12-22 · lead, under D-031

Option 1b of the [multi-title report](../reports/2026-12-22-multititle-timebase.md) is chosen: a window worked out from each video frame's exact time. It is not built yet. The mask maps do not use probe files, so nothing in them depends on it.

## D-033 · One shared mask list per game · 2026-12-23 · owner

This replaces the per-version maps of D-031. The owner asked for one mask list per game that serves all its production versions, with the differences between versions called out, but only where a shared mask cannot do the job. The masks must be safe, must serve hardware (PIN2DMD) as well as software (Serum), and must fit in one colourisation pack. All production versions count, for The Getaway too. Prototypes, modified programs and tournament editions do not.

**What there is now.** One map per game in [`maps/`](../maps/README.md), 49 versions of 13 games in all: The Addams Family (11), Black Rose (3), Bram Stoker's Dracula (1), Creature from the Black Lagoon (3), Doctor Who (2), Fish Tales (3), The Getaway: High Speed II (4), Hurricane (1), League Champ (1), The Party Zone (4), Strike Master Shuffle Alley (1), Twilight Zone (9) and White Water (6). Two of them, League Champ and Strike Master, are shuffle alleys. The catalogue leaves those out as no pinball machines (D-001), but the emulator gives them the same display and the same board generation as the others, so they have maps too. Three more sets are left out: the coin-play editions of Twilight Zone 9.4 (Q-002) and White Water LH-6, and the Pinball FX edition of The Party Zone F-4.

**How they were tested.** Masks are found on one set of emulated games and scored on another. The rules were adjusted while looking at one set of test games. The published figures come from other games, with new random seeds, scored once on 2026-12-24 after the rules were frozen. Six of the games, Black Rose, Creature from the Black Lagoon, Doctor Who, Hurricane, League Champ and Strike Master, had been tested once before with a shared list, which had other masks and fewer triggers. The search was changed after that, so those test games were given up, and all 13 games were tested on others that nobody had looked at. The test set has 9,411 recordings: random play, partly on machines with free play, many credits or other high scores and partly with initials typed at the end, games left alone, runs through the operator menus and the status pages, and runs in which screens are called up on purpose. A screen that came up three times or more in play, in one version, is scored there by play alone. A separate recount from the published masks and codes gives the same figures but for 10 of more than 55,000, none of them in the tables. Five come from two different pictures with the same checksum: the test compares the dots themselves, the recount the checksums. The other five are off by 0.1 points or 0.3 seconds: the test also counts a trigger as right on a screen that showed its look for less than 0.4 s in all, the recount does not. The figures are in the [tables](../maps/RESULTS.md). In short, for Serum / PIN2DMD:

- **Screens with a trigger:** 979 / 979 of 980.
- **Caught:** a trigger fired in 99.4% / 99.2% of all appearances of 0.4 s or more. The lowest figure of a game is 98.2% / 98.2%, the highest 100.0% / 100.0%.
- **Right:** while a trigger fired, a screen it belongs to was up at least 98.2% / 98.2% of the time in every game.
- **Masks:** 521 / 312 in all, 64 / 25 in the longest list. 521 / 312 of them serve every version that has their screens.

Nothing was tried in an editor, on a PIN2DMD board or on a real machine. *Note 2026-12-25:* the lists have since been checked in both editors, not on a board or a real machine: [results](../maps/RESULTS.md#checked-against-the-real-programs).

How the lead carried this out:

- The search gives every version that shows a screen the same weight, up to a scaling of ten times. A mask is judged in each version on its own: it is safe only if it is safe in all of them. So is the question whose picture it is: one version may show a picture on two screens and another on one. In the second it then counts as a clash, whatever the first does.
- What a trigger adds is also looked at per version: it is taken if it adds enough in any one of them. Masks are ranked by what they add on all screens, with every version weighing the same, and a screen or version left with next to nothing gets the best mask for it while there is room. A version that is still badly covered is searched by itself.
- Screen numbers are the same in every version of a game, except Twilight Zone 9.4H, whose numbers are changed to those of the others.
- The number of the operator menu (5 in every game) is set seconds before the menu is drawn. Until then the old picture stays up, or one last frame of it, so that time counts for neither screen. In Dracula and Doctor Who, number 1 means that no screen is set, so it has no mask. Number 105 of Twilight Zone has none either: it draws nothing and only keeps the last picture up for another 1.6 to 1.9 seconds, nearly always the big points or Extra Ball Lit of 41, 42 or 111.
- When another number shows a whole picture that the search saw on the trigger's own screen for a twentieth of its time or more, the trigger is not wrong: no mask can tell the two apart, and the colours fit both. The test keeps that time apart and the map lists it. Before, it had made good triggers look bad.
- The triggers are also scored on the recordings of the search. Where one was right for less than 98% of its time there, or matched for more than 5% of the time of a screen it is not listed for, the map says so, because a clash seen then may not turn up in the test.
- **Limits.** Serum: 64 masks, what the ColorizingDMD editor holds. PIN2DMD: 25, what its editor holds (*Note 2026-12-25:* what its window lets you pick, see D-040). The first 25 are chosen for PIN2DMD and the list is then extended for Serum. Codes of the whole picture need no mask in either. They are used where they add at least 1% of a screen, time and appearances on average (less for a screen that stands for several scenes), six per screen and tool at most.
- **Lines of the score.** The score stands for many moments of a game. So it gets a trigger for each line that is up for 0.3% of its time, as long as a mask in the list shows it: that takes no place.
- **More triggers for the masks chosen.** While the masks are chosen, a trigger has to add 4% of a screen, or a few rare looks would take the places. That left a fifth of an average screen's time without a trigger. Once the masks are fixed, one more trigger costs no place, so they are tried again on what is left, and there 1% is enough, time and appearances on average. The masks stay as they are, unless one proves needless, and the safety rules are the same. In this step up to 240 appearances of a screen are looked at, not 60, and those of a screen are drawn without regard to the other screens, so that a change to one does not change what is found for the next.
- **Pages that take turns.** The attract sequence runs through many pages, each a small part of it and yet up for longer than most screens. Where one number stands for such a sequence, a look counts three times as much in that step.
- **Masks of earlier lists.** The search tries thousands of masks, not every possible one, and two searches with nearly the same settings came up with different ones: on one screen of Hurricane the time recognised on PIN2DMD differed by 33 points. So each search is also given the masks of the trial searches before it, and chooses among all of them on the search recordings alone. The same option keeps masks that people use already when a version is added later.
- **Triggers that are often wrong.** Triggers that are right for less than 95% of their time are left out of a screen's list where the others do as well without them: in every version, the time lost is less than a twentieth of the screen's time, all that are left out together, and no more than one in a hundred of the appearances. One that catches more stays. It is mostly an animation that several screens share, and its colours fit there too.
- **Digits of the score.** A screen drawn over the score shares parts of it, such as the last zero. Those are the score's, and a trigger on them would fire all through play, so they are left out for any screen that has a look of its own besides.
- **PIN2DMD compares each code with every mask of a project.** So a bit-plane code is given only if hardly any picture of another screen has it through any mask of the list, or through none. "Hardly any" is the same small allowance that `serum` codes get. Where a plane does not tell the screens apart, a larger mask is tried for it. The test counts such false matches too. What a trigger catches, where it works and whether it could be shared is worked out for each tool with that tool's codes.
- **What is shared is the mask.** Versions often draw a screen differently, for example with other words in the same place. Then one mask catches it in all of them, with a code for each. Such codes take no place in the list, so they are not exceptions.
- **When a mask may be for some versions only.** Only if it is proven that no shared mask could do its job, if the other versions do not need it, or if a version would otherwise lose a quarter of the screen or more, or all of it. Any other mask of that kind is left out, and so is one that adds less than a tenth of the screen. The screen is then searched again for something the versions share. If that costs a version a quarter of the screen or more, by time or by appearances, or leaves it with nothing, the masks that did it come back, and the map says that no proof was found for them. The same goes for a version in which they told most of the screen from every other one and now a quarter less. A trigger or mask works in a version if it catches at least a tenth as much of the screen there as where it does best. For each version it misses, the program asks how much of what it catches a mask could catch that also catches at least a twentieth of the screen in that version. Say a mask catches one of the trigger's pictures, and with it a share x of the trigger's pictures and a twentieth of the other version's. Then each of its dots looks as in that picture for at least that much of the time on either side. So the mask lies within the set of all such dots. If that whole set is not enough to tell the screen from others, no mask within it is. Trying every picture and smaller and smaller shares gives an upper limit for any mask of any shape. The map shows this limit. Where a set of dots passes, masks are built from it and tried, of as many rectangles as it takes.
- Whose picture something is can depend on a look that the search has not tried yet, such as a title that two screens share. So before a mask counts as impossible to share, what the versions have in common is offered to the search, whoever shows it, and the proof is made again.
- **Telling screens apart counts, not only catching them.** Two screens often share a title. A mask on it catches both and tells nobody which one is up. So a trigger that fires on no other screen counts half as much again as one that does. A screen drawn over this one is no other screen here, because it does show this one. The look has to be up for a fifth of the screen in some version. A shorter one is often just a score value that by chance did not come up elsewhere. What a screen shows is searched again, twice at most, for something of its own. And a shared mask only takes the place of one for some versions if it is as safe: it must not match a further screen.
- **No trigger may take another screen over.** What a mask may stray was a share of its own screen's time. The score is up for hours, so a small share of it could be all of a rare screen: one Dracula score mask matched most of the wolf screen. And a look with few fixed dots could pass for the look itself on another screen, which did not count as a clash at all. Now no mask may match for more than a fifth of the time of a screen it is not listed for, in any version, whatever the picture. Nor may all the triggers of a screen together, where for PIN2DMD each code counts through every mask of the pack that holds its dots: they are added one by one in two orders, the best first or those that take least first, and what catches more is kept. Not counted are screens drawn over its own and the first moments after its own screen, while the old picture may still be up. A screen that lasts hardly longer than those moments is judged by all of its time instead, leaving out only pictures that were up on the trigger's own screen as well. Without that, a screen that always follows the trigger's own could be taken over unseen, and a tenth of a second at the end of another could rule out a good mask. The proof that a mask cannot be shared uses the same rule, with a limit that also holds for a mask of fewer screens. There is one exception: a screen that would otherwise have next to nothing may keep a mask that takes over a short screen, if that adds up to less than 10% of the look's own time, for each kind of code. The map names a screen that loses more than half of its time that way.
- A trigger that only flashes by does not count as catching a screen: one matching picture has to be up for 0.1 s, or two shorter ones have to match.
- Figures that depend on the tool are worked out for each: what the first ten masks catch, for old PIN2DMD firmware, and how safe a frame mask is when only one bit plane of the frame is compared.
- **Chance.** A look seen in four recordings at most, in fewer than half of the screen's, that another screen misses by two dots or less, is likely a value or typed letters. It is no trigger.
- **Called up on purpose or played.** Called up on purpose, a screen can show what it never shows in play. So if a screen was up for 5 seconds or more in play, what it showed only when called up counts a quarter. If the game kept another number in memory while the forced screen was drawn, the number is marked as unknown and that stretch counts for no screen.
- **Pages and pictures left over.** Hurricane shows one page, the jackpot value, under eight of its numbers in turn. No mask can tell those apart, so the page has a number of its own here, 100. Three pages of The Party Zone, two of high scores and the score alone at the end of a ball, have numbers of their own as well (101, 100 and 102), because no trigger of the screens they appear under would cover them. Two screens of White Water do not clear the display when they are called up on purpose. Number 69 takes turns with the old picture, so what came up first under another number, or in only one of the times the screen was up, does not count for it. Number 80 is drawn over the old picture and goes by play alone. So do number 41 of Doctor Who, number 87 of Black Rose and numbers 1, 28 and 58 of Fish Tales, which show something else when called up and are often seen in play.
- **The same start.** Every game starts alike, so what a recording shares with another one of its version from the start counts once.
- **Machines that have been in use.** Some games are played with free play, with many credits or a half one, with other high scores and another year on the clock, and some end with typed initials, so that no mask takes those for fixed.
- PIN2DMD holds few masks, so one that only tells caught screens apart gives way to a screen that would have nothing.
- The proof leaves out pictures with fewer than 20 lit dots, because no mask may rest on so little. Where a screen has many pictures, 400 moments spread over its time stand for them, which makes the limit good to a few points. For PIN2DMD it is worked out for single bit planes. It holds for the pictures recorded and the safety rules in use. It says nothing about pictures that no recording holds.

## D-034 · Only the latest report is kept · 2026-12-24 · owner

The owner does not need the older reports. The progress report of 2026-12-21, the corpus report of 2026-12-21 and the Twilight Zone capture report of 2026-12-22 are taken out of this repository; the owner keeps a private copy. The [multi-title report](../reports/2026-12-22-multititle-timebase.md) is the latest and stays. When a new progress report is added, the one before it is taken out.

The guides still give the counts they took from those reports, under the source keys Corpus report and Capture report. This settles Q-018. What the multi-title report says about Q-018 and about the release check was true on its day.

## D-035 · Licences, credit and contributions · 2026-12-24 · owner

The owner wants people to add masks, to use them freely, also in colourisations they sell, and to mention the project in their build notes. So:

- **Masks and texts: CC BY 4.0. Programs: MIT.** CC0 asks for no credit, share-alike licences could force paid packs open, and non-commercial ones shut out those who charge.
- **An extra permission for packs.** CC BY 4.0 forbids locks and extra terms on the material (section 2(a)(5)(B)), and some colourisations are encrypted, tied to one display, or published under a "no changes" licence. The extra permission allows that, on condition that the project is named in the build notes. Creative Commons lets a licensor give permission beyond the licence, but not add conditions to it.
- **Credit** is one ready-made line. It is kept in `src/wpcmask/project.py` and written into every map, the page, the guide and the output of `map read`. CC BY itself cannot fix its place or wording, and where masks count as plain facts it may not bind at all.
- **Contributions** come in under the same terms, by a tick on a form. Contributors accept that naming the project is enough credit. Masks sent in are kept apart in `contributed/`, marked as not tested.
- **Any game with a dot matrix display** is welcome, not only WPC. The public name must therefore not mention WPC (Q-019).

PinMAME's licence was read for this. It leaves the information in its source free for any use, so the catalogue can be shared. The two lines of a test helper that matched a file under its older terms are gone. The emulator changes that make the recordings alter such files, so they stay out of this repository.

No lawyer has looked at the wording of the extra permission.

## D-036 · The name is DMD Colour Map · 2026-12-24 · owner

The owner chose **DMD Colour Map** as the public name. It is not tied to WPC, so masks for other makers' games fit under it (D-035). Two web searches that day, for both spellings of "colour", showed nobody else using it; trademark registers were not searched. The project gives masks, not colours, so the README and the page say at the top that the colours are the artist's own.

## D-037 · A public GitHub repository · 2026-12-24 · owner

The owner asked for a public GitHub repository. Its address is https://github.com/KingHavok/dmd-colour-map, and it is part of the credit line in every map. Masks and problem reports come in through its issues. If the project moves to an organisation later, GitHub forwards the old address as long as no new repository takes its place.

## D-038 · The page is online · 2026-12-24 · owner

The owner had the browsable page put online with GitHub Pages, at https://kinghavok.github.io/dmd-colour-map/, so that nobody has to download the project to look at the masks. `.github/workflows/page.yml` publishes `site/index.html` alone, whenever it changes on the main branch. If the project moves, this address changes and is not forwarded, so the credit line gives the address of the project instead.

*Note 2026-12-24 (D-039):* it now publishes all the web pages with their data, whenever the pages, the maps or the programs that build them change.

## D-039 · Pages for people · 2026-12-24 · owner

The page was a table for people who already knew what it was for. The owner asked for one that says why the project exists, who it is for, how to use it and how to take part, also for AI assistants working for someone.

- Sixteen AI agents read the page and a forum post in given roles, such as an author of many colourisations, a beginner, a machine owner and a maker of a player: first without any explanation, then with it. No real person was asked. What they missed decided what the new pages say and in which order.
- `site/index.html` is now a front page, `site/start.html` is for beginners and `site/masks.html` has the lists. Old addresses of the kind `index.html#fish-tales` lead to the lists. The address also takes tool and version: `masks.html#fish-tales/pin2dmd/L-5`.
- The pictures and the moving display show an invented game drawn by `tools/demo.py`. No picture comes from a real game.
- The long text in `maps/README.md` was divided by reader, and nothing was dropped: `docs/` has the steps, `maps/FORMAT.md` the file format, `maps/METHOD.md` how the masks were found, `maps/RESULTS.md` the figures with what goes wrong, `maps/CHANGES.md` the changes.
- "Tested on emulated games only" stands beside the figures on every page. What people report from editors, boards and machines goes into `contributed/tried.json` and from there onto the front page, failures too.
- `site/llms.txt` is for assistants that use the masks for someone, `AGENTS.md` for those that change the project.

## D-040 · PIN2DMD projects to download · 2026-12-25 · owner

What people miss most is a file with the masks already in it. We had made such files for both editors to test the lists. The owner had the makers of both editors asked in public before anything was shared. The owner of the PIN2DMD project answered that people are welcome to share their project files, so the owner had those for PIN2DMD published. Those for Serum wait for an answer from the makers of its editor.

- `tools/pin2dmd_files.py` makes the projects from the lists, and `tools/build_site.py --publish` puts one zip file per game online with the pages. They are not kept in the repository, so they cannot fall behind the lists.
- A project holds the masks of the list for PIN2DMD, the usual palette of 64 colours and a recording of two invented pictures. There is no keyframe in it and nothing from a game.
- The project files (`.xml`) are the same, byte for byte, as those opened in the window of the editor on 2026-12-24.
- "The editor holds 25 masks" was wrong. In its window 25 can be picked, but its files hold more: a project with 64 opened, and was saved with all of them. The lists stay at 25, so that people can reach every mask. The longer Serum lists catch at most 0.4 points more.
- "A board may take only 10" rested on a report of 2018. In one test on the owner's own board, with ColorPrism 5.09, a video mode came up in colour with keyframes on the first 19 masks of its project. The guide now says both.

## D-041 · PIN2DMD boards take 24 masks, says their maker · 2026-12-26 · owner

Asked if the editor could offer more masks, the owner of the PIN2DMD project [answered](https://github.com/lucky01/PIN2DMD/issues/32#issuecomment-8067719722) that 24 are the limit of the hardware, that this was enough for all the projects published, and that masks should be reused.

- The guide and the pages now give that figure. The warning that a board may stop at 10 stays for old firmware only: version 2.20 of 2016 raised the number to 10, and the report of 2018 says the same.
- The lists stay at 25 at most. The editor offers the numbers 0 to 24, and the answer may mean just these. If it means one less, M25 is lost, which comes last. In every game and version each screen that has a trigger still has one without it, and a test makes sure of that. In Twilight Zone the main multiball (68) is then caught in 130 of 166 test appearances at most, not in all.
- Reuse is what the search aims for already. In Twilight Zone, 25 masks serve all 128 screens, and one mask is listed for 14 of them on average.
- D-040 cites a test on the owner's board, with keyframes on the first 19 masks. The guide no longer needs it.

## Open questions

- **Q-001** *Answered 2026-12-24 (D-035).* Licences: choose code and data licences after provenance review. PinMAME's licence has not been reviewed for metadata reuse, nor for the few macro lines in `tests/inventory/synthetic_source.py`.
- **Q-002** Twilight Zone 9.4CH (coin play) appears in the catalogue as a separate set. Should the pilot cover it, or stay with 9.2 versus 9.4H?
- **Q-003** Should the inventory also be compared with stable PinMAME 3.6.0?
- **Q-004** Should `release/VPMAlias.txt` be fetched to import upstream ROM aliases?
- **Q-005** Who is the second reviewer for label adjudication?
- **Q-006** Which named PIN2DMD editor build, ColorPrism build, device firmware and hardware are available for testing?
- **Q-007** May imported previous-lab captures ever count towards held-out evaluation, or only development?
- **Q-008** *Answered 2026-12-21 (D-016):* the owner approved at least 80 fresh emulated runs. Real-machine sessions remain unplanned.
- **Q-009** WPC builds shades from 2- or 3-field sequences. Field-group size and phase order must be measured before per-scan gates can be scored (guides MI-15).
- **Q-010** 51 imported start-up runs have no capture record. Their program identity rests only on the archive stored beside them. Is identity by location acceptable for development use, or should those runs stay unidentified?
- **Q-011** *Answered 2026-12-22 (D-026):* for the 27 sealed and 6 validation runs of the first batch, the owner accepted generator-seeded schedules as their independent schedule writer. Those runs keep their roles. The lead applies the pre-body exclusion (D-025) and the constant-file rule (D-023) under that answer; the owner may overrule either.
- **Q-012** Is the fresh-memory 9.4H the "observed home configuration" of Brief §3, or was the home setup configured differently? In emulation, fresh-memory 9.4H shows `FREE ONLY`, and a scratch run started a game without credit (D-022). Reading that setup's adjustments would answer it. If the answer is no, runs in the home configuration are needed. The 27 K3 runs remain fresh-memory 9.4H evidence either way.
- **Q-013** Should runs be captured with sound enabled, which needs the sound chips, to remove the 9.2 sound-board fault report (D-024)? Two imported archives hold the sound chips (Corpus report §2), but they are not verified for this use.
- **Q-014** Should a later batch give K1 and K3 the same service walk as K2, so that configurations differ by one factor only (D-021; Brief §3.3)?
- **Q-015** Will the owner review the proposed pilot gates and the trigger-window budget (MI-12) before any sealed set is labelled (D-025; Brief §7)?
- **Q-016** *Withdrawn.* It did not concern this project.
- **Q-017** *Answered 2026-12-22 (D-032).* Which residual tolerance per representation separates chance matches from genuine one-scan pages in the timebase fit (KD-12)? To be decided from emulated captures of more WPC titles, not from Twilight Zone alone (D-027). *Evidence 2026-12-22 (D-029, D-030):* eight more titles, nine revisions, with candidate rules scored against a content test and options for the owner ([multi-title report §6–§7](../reports/2026-12-22-multititle-timebase.md#6-timebase)).
- **Q-018** *Answered 2026-12-24 (D-034): it is taken out.* May the staged Twilight Zone capture report be replaced by a corrected report, with the original kept out of any release, as an exception to the rule that a staged report is never edited ([reports index §2](../reports/README.md#2-naming-and-format-proposal))?
- **Q-019** *Answered 2026-12-24 (D-036, D-037).* The public name of the project and its address.
