# Eight more WPC titles: emulated runs for the timebase tolerance

Report ID `2026-12-22-multititle-timebase`. Progress report for 16 emulated development runs of eight WPC Fliptronics titles, and 2 more of a second revision of The Getaway, recorded to inform the timebase residual tolerance (KD-12, Q-017; DL D-027 to D-030). Nothing here is published until the owner approves a release (Brief §8). It follows the [redaction rules](README.md#3-redaction-rules): counts and catalogue IDs only.

## 1. Summary

- **Recorded:** 16 runs, an attract run and a short game on each of eight titles. A second batch adds the same two runs on The Getaway L-2 (DL D-030). All 18 pass both integrity checks, with no lost shots or events. They are development data only: no scene is defined for these titles, and no detector claim rests on them (DL D-028).
- **Titles:** one revision each of The Addams Family, Black Rose, Creature from the Black Lagoon, Doctor Who, Bram Stoker's Dracula, Fish Tales and White Water, and two of The Getaway: High Speed II. All are Fliptronics machines, so the runs test the tolerance across titles, not across hardware generations.
- **Main finding for Q-017:** in emulated captures from this build, the text dump and the probe share one emulated clock. A genuine pair's probe time therefore lies in a fixed window: from 33.05 ms before its text tick to 1 ms after it (§6). On the batch's 3,262 pairs, that window agrees exactly with a direct content test. It also agrees on the 1,573 further distinct pairs of a dry run, which used the same generators with other game seeds, and on the 660 pairs of The Getaway L-2. The pipeline's present rule (reject every page shown for one probe shot) wrongly rejects 950 of the batch's 3,256 genuine pairs. In the dry run it also kept a chance match that pulled the fitted slope from about 1000 to 916.7 µs per tick.
- **A limit of that window:** the window and the content test share a 1 ms allowance for the truncated tick. Neither could catch a composite frame whose page appears in that last millisecond, and one of the three composite frames seen missed it by 0.1 ms. Measuring from each video frame's exact time, recovered from its tick, removes the allowance and separates every pair seen here (§6).
- **Not settled here:** the tolerance for captures without a shared clock, such as real machines. That needs such captures (§7).
- **Checks:** workflows of separate agents (not separate people) reviewed the first batch's tools before recording, audited both batches after recording, and reviewed this write-up in several rounds. Each had an adversarial verifier (§8).

## 2. What was recorded

| Title | Revision | ROM set | Runs | Integrity | Game ended and returned to attract |
|---|---|---|---|---|---|
| The Addams Family | `the-addams-family@l-5` | `pinmame:taf_l5` | 2 | pass, pass | yes |
| Black Rose | `black-rose@l-4` | `pinmame:br_l4` | 2 | pass, pass | yes |
| Creature from the Black Lagoon | `creature-from-the-black-lagoon@l-4` | `pinmame:cftbl_l4` | 2 | pass, pass | yes |
| Doctor Who | `doctor-who@l-2` | `pinmame:dw_l2` | 2 | pass, pass | yes |
| Bram Stoker's Dracula | `bram-stokers-dracula@l-1` | `pinmame:drac_l1` | 2 | pass, pass | yes |
| Fish Tales | `fish-tales@l-5` | `pinmame:ft_l5` | 2 | pass, pass | yes |
| The Getaway: High Speed II | `the-getaway-high-speed-ii@l-5` | `pinmame:gw_l5` | 2 | pass, pass | yes |
| The Getaway: High Speed II (second batch, D-030) | `the-getaway-high-speed-ii@l-2` | `pinmame:gw_l2` | 2 | pass, pass | yes |
| White Water | `white-water@lh-6` | `pinmame:ww_lh6` | 2 | pass, pass | yes |

- **Length:** attract runs are 441 emulated seconds (53,835 probe shots). Game runs are 8.8 to 9.6 minutes (64,542 to 70,674 shots), well under the build's probe capacity of 262,144 shots.
- **Program images:** the first eight were copied from local archives of the previous lab, and the L-2 image from a folder of official images in another local project. Each was identified by its content alone (D-005). The copy holds one member, the catalogue's program chip, checked by size, CRC32 and SHA-1, and `inventory identify` reports a full match. No capture, label, mask or result of the previous lab was used.
- **Other production revisions:** at the owner's request, an agent searched the local development folders by content for the other production revisions of these eight titles. It skipped prototypes, competition and community builds, homebrew, and for The Getaway everything but L-2 and L-5. It also left out the White Water LH-6 coin-play revision (`white-water@lh-6-coin-play`), whose label is in the catalogue's review queue. It found one more set, `pinmame:gw_l2`, which was copied, identified and then recorded in a second batch at the owner's request. Eighteen production sets are not available locally: `taf_l1` to `taf_l4`, `taf_l6`, `taf_h4`, `br_l1`, `br_l3`, `cftbl_l2`, `cftbl_l3`, `dw_l1`, `ft_l3`, `ft_l4`, and `ww_l2` to `ww_l5` and `ww_lh5`. None was found for any other hardware generation.

## 3. How the runs were made

- **Build:** the Twilight Zone capture build (D-016): same binary, flags and fixed real-time clock, fresh memory, factory settings.
- **Start-up, all runs:** power-on with no memory file. Escape at 15 s clears the start-up message, the coin door closes at 130 s, and the body starts at 140 s. This is the Twilight Zone cold start without a service visit.
- **Attract run:** five minutes of attract with no input.
- **Game run:** after a seeded wait come coins and one-player Start. Then seven plunge-and-drain cycles with seeded random flipper taps, and 90 s of attract. Seeds came from operating-system entropy and were frozen in the run plan before recording.
- **Generic keys only:** the schedules use only the cabinet keys and the generic ball simulator's plunge, drain and next-ball keys, so one schedule serves all eight titles. Every plunge press is held 22 frames. On the four titles with a manual shooter, the simulator sets launch strength from the hold. The Addams Family launches only at holds of 24 frames or less, and White Water only at 20 to 39. Black Rose and Creature launch at 22. Each drain is sent to every simulated ball, because the drain key acts only on the selected ball while it is free on the playfield. Seven cycles cover White Water, which saves the ball after alternate drains and needs six, plus one spare.
- **The Getaway L-2:** the same schedule generators, run as a batch of its own. The attract schedule is unchanged; the game has a new seed, frozen in its plan. Its record format, 0.2, adds the fields listed in §8. A dry run with a scratch seed came first, and its game ended after the third drain.
- **Review before recording:** the first schedules were dry-run on all eight titles, and none of the eight games reached game over (§8). The fixes above were re-checked on all eight titles with fresh seeds before the plan was frozen.

## 4. Integrity

- **Checks:** all 32 captures were accepted by `capture check`, with 0 warnings. Each probe has the one incomplete final shadow seen in every run of this build.
- **Audit re-checks:**
  - every output file was re-hashed;
  - every check was re-run, with identical results;
  - every input script was rebuilt from the archived tools, byte for byte;
  - every pin in the plan was confirmed: tools, public pipeline, binary, ROM manifest and archives.
- **Repeatability:** each attract run's text dump is byte-identical to the dry run of the same schedule.
- **The Getaway L-2:** both captures of both runs were accepted with 0 warnings, with the same one incomplete final shadow, no losses and a catalogue match computed from the archive.
- **Read-only:** both batches are sealed. Every version of the recording tools used is archived as a read-only file.

## 5. What the schedules did

- **All eight games:** each reached game over and returned to attract. Seven reached game over after the third drain, between about 276 and 300 s (the first frame of the game-over screen). White Water did so after the sixth and was back in attract at about 450 s. No game restarted. Plunge and drain presses after game over started no game.
- **Start-up, The Getaway:** all four runs, on L-5 and L-2, show a test-report prompt between about 20 and 24 s, which clears by itself. Its cause is not established. D-024 records a similar start-up prompt on Twilight Zone 9.2 from the same build.
- **The Getaway L-2 game:** in-play screens stop after the third drain (about 304 s); the last, an end-of-ball screen, clears at about 307 s. The same match and game-over screens as on L-5 follow: match from about 311 s and game over at about 318 s, then attract from about 324 s. No game restarted. These observations are in the game run's frozen observation record; the start-up prompt is recorded for both runs (§8).
- **Start-up, Doctor Who:** with the coin door open at power-on, Doctor Who shows a coin-door warning from about 21 s until the door closes. Its start-up therefore holds no attract cycle.
- **Late attract pages:** after a game, Doctor Who and Dracula reach a staff-credits section of attract that the five-minute attract runs never show.

## 6. Timebase

Measured with private analysis tooling on all 16 runs of the first batch; The Getaway L-2 follows below. After the write-up review the tool gained the frame-time window described below. Rerun on the batch, it gives every earlier number unchanged. Each title's two runs are pooled, and a pair found in both (same tick, time, run length and page) is counted once. Pairs come from the pipeline's own rule: a non-blank page that occurs in exactly one text frame and in exactly one run of probe shots.

**Physical model.** The audit checked the clock, the shot period, the three-shot union and the 60 Hz frames against the capture build's source. The other premises are stated as such: text frames written only on change are as seen in the text dumps (D-006), the pair time is the pipeline's rule, and the grid fact comes from the data. The window and the content test follow from these.
- **Shared clock:** the text dump's tick is the emulated time in whole milliseconds (truncated), and the probe's time is the same emulated clock in microseconds. The true slope is therefore exactly 1000 µs per tick.
- **Shot period:** the probe takes a shot every 8.192 ms.
- **Text frames:** the text dump writes a frame on a 60 Hz video frame, only when the composited display changes, and its lit plane is the union of the last three shots. In every pair the tick lies on the 60 Hz grid, so the frame's exact time can be recovered from its tick.
- **Pair time:** a pair's probe time is the first shot of the page's run of probe shots. The page's one text frame therefore comes at most two shots plus one video frame after that first shot.
- **Window:** a genuine pair's nominal delay, probe time minus 1000 × tick, therefore lies between −(2 × 8.192 + 16.67) = −33.05 ms and +1 ms. The +1 ms allows for the truncated tick.
- **Content test:** it asks whether a shot of the matched page lies within the three shots before the text tick, with the same 1 ms allowance. It is the reference that "genuine" means below. Like the window, it relies on the shared clock.

| Title | Pairs | Used pairs (2+ shots), all genuine | Their delay (ms) | Single-shot pairs genuine / all | Their delay (ms) | Used pairs from a fitted line, p95 / max (ms) | Genuine single-shot, max from the line (ms) | Runs with a line |
|---|---|---|---|---|---|---|---|---|
| `taf_l5` | 101 | 81 | −32.9 to −15.9 | 20 / 20 | −23.6 to −0.4 | 8.1 / 8.8 | 29.1 | 1 of 2 |
| `br_l4` | 172 | 94 | −32.8 to −1.2 | 77 / 78 | −23.9 to +1.0 | 9.1 / 22.3 | 28.1 | 2 of 2 |
| `cftbl_l4` | 127 | 75 | −32.9 to −16.3 | 52 / 52 | −23.9 to +0.7 | 9.0 / 9.1 | 25.0 | 2 of 2 |
| `dw_l2` | 994 | 936 | −33.0 to −2.3 | 57 / 58 | −23.3 to +0.4 | 8.5 / 22.4 | 24.1 | 2 of 2 |
| `drac_l1` | 4 | 4 | −31.1 to −19.8 | 0 / 0 | — | — | — | 0 of 2 |
| `ft_l5` | 899 | 429 | −33.0 to −15.5 | 467 / 470 | −24.1 to +0.9 | 8.0 / 9.3 | 28.7 | 1 of 2 |
| `gw_l5` | 674 | 537 | −32.8 to +0.8 | 136 / 137 | −24.4 to +0.5 | 9.1 / 26.4 | 41.4 | 1 of 2 |
| `ww_lh6` | 291 | 150 | −32.2 to −15.5 | 141 / 141 | −22.5 to +0.7 | 8.1 / 9.5 | 24.7 | 1 of 2 |
| **All** | **3,262** | **2,306** | **−33.0 to +0.8** | **950 / 956** | **−24.4 to +1.0** | **8.5 / 26.4** | **41.4** | **10 of 16** |

The fitted line is a robust (Theil–Sen) line over a run's used pairs, made only for runs with at least five used pairs spanning at least 30 s. The line columns count only runs that have one.

**The six single-shot pairs that fail the content test.**
- Three are chance matches, between 29 s and 372 s from their text frames.
- Three are composite frames in one Fish Tales run. The text frame is the union of three other pages and happens to equal a page first shown 1.1 to 3.4 ms after the tick, which is 0.10 to 2.73 ms after the frame itself. They fall just outside the window.

**The shared 1 ms allowance.** The window and the content test both accept a page first shown up to 1 ms after the truncated tick. A composite frame whose page appears in that last millisecond would pass both, and neither could catch it. The first of the three composites missed by 0.1 ms. Measured from the frame time recovered from the tick instead, every genuine pair's first shot lies 0.01 to 33.05 ms before its frame, in the batch, in the dry run and in The Getaway L-2. The three composites' pages appear 0.10 to 2.73 ms after theirs. A window from 33.05 ms before the frame time to the frame time itself therefore separates every pair seen here, though by only 0.1 ms at the composite end.

**Rules scored against the content test** (false accepts / false rejects):

| Rule | Batch: 3,262 pairs (3,256 genuine) | Dry run: 2,711 pairs (2,707 genuine) |
|---|---|---|
| Present pipeline rule: reject single-shot pages | 0 / 950 | 1 / 948 |
| Physical window from the tick, fixed slope 1000, no fit | **0 / 0** | **0 / 0** |
| Physical window from the recovered frame time (−33.05 to 0 ms) | **0 / 0** | **0 / 0** |
| Within 25 ms of the run's fitted line | 0 / 93 | 0 / 32 |
| Within 35 ms of the line | 3 / 13 | 0 / 9 |
| Within 40 ms of the line | 3 / 4 | 0 / 1 |
| Within 45 ms of the line | 3 / 0 | 0 / 0 |
| Within 100 ms of the line | 3 / 0 | 0 / 0 |

The dry run is not independent of the batch. It used the same generators with other game seeds, its attract runs repeat the batch's exactly, and 1,138 of its pairs are also batch pairs. The line rules cover only pairs in runs with a line: 2,960 in the batch and 1,752 in the dry run.

No line tolerance that keeps every genuine pair rejects the three composite frames. They lie 29.5 to 31.6 ms from their run's line, inside the spread of genuine single-shot pairs (up to 41.4 ms). A 25 ms tolerance rejects them, but it also rejects 93 genuine pairs.

**The Getaway L-2** (second batch, DL D-030; analysed by the same tool, which reproduced every number above):

| Revision | Pairs | Used pairs, all genuine | Their delay (ms) | Single-shot genuine / all | Their delay (ms) | Used from the line, p95 / max (ms) | Genuine single-shot, max from the line (ms) | Runs with a line |
|---|---|---|---|---|---|---|---|---|
| `gw_l2` | 660 | 447 | −32.5 to +0.7 | 211 / 213 | −24.5 to +0.9 | 9.7 / 24.5 | 37.0 | 2 of 2 |

- **Failures:** the two single-shot pairs that fail the content test are chance matches, 30 s and 171 s from their text frames.
- **Rules:** both windows give 0 / 0. The present rule gives 0 / 211, a 25 ms line 0 / 24, a 35 ms line 0 / 2, and 40 ms or more 0 / 0.
- **Packing:** `lsb0` is the unique best for page and shadow in both runs.

**Pipeline issues found:**
- **Two-shot chance match:** in the dry run, a chance match on a page held for two shots survived the single-shot rule. It was 354 s off and pulled the pipeline's least-squares slope for that run to 916.7 µs per tick. Methodology KD-12 had noted this risk as not yet seen.
- **Degenerate fit:** the pipeline reports a fit as `ok` from three pairs spanning 0.14 s (The Getaway L-5 attract run, slope 930.5). It has no minimum span or minimum number of pairs beyond two.
- **Slopes are not clock rates:** robust (Theil–Sen) slopes differ between runs: in the first batch, The Getaway L-5 game 999.92 and the others about 999.96 to 1000.01; The Getaway L-2 runs 999.93 and 999.94. This is not a clock difference, since the true slope is exactly 1000. The mix of short and long display delays changes over a run and tilts the line: the L-5 game's start-up has mostly short delays, and its body-only slope is 999.995. The L-2 game is likewise (body-only 999.99); the L-2 attract line rests on 7 pairs.

**Limits.**
- **One build only:** emulated captures from this build alone. The window's constants come from this build: shot period, the three-shot union and the 60 Hz text frames.
- **Coverage:** one revision of each of eight Fliptronics titles and a second of The Getaway, with one attract run and one game run each. That is development data only.
- **Uneven yield:** pair yield varies greatly by title. Dracula gives four pairs in the batch (six in the dry run), and six runs have too few pairs or too short a span for a line.
- **Planes compared:** only the derived `lit` plane of the text dump was compared, as in the Twilight Zone report (§8 there).

## 7. Options for Q-017 (owner decision)

1. **Emulated captures from this build:** replace the single-shot rule with a physical window at fixed slope 1000, which needs no fit. It comes in two forms:
   - a. **From the tick:** delay from −33.05 to +1 ms. It was exact against the content test on the batch's 3,262 pairs, the dry run's 1,573 further pairs and the 660 pairs of The Getaway L-2, but it shares the content test's 1 ms allowance.
   - b. **From the recovered frame time:** delay from −33.05 to 0 ms. It was also exact on every pair, and it would reject a composite frame shown in that last millisecond. It relies on ticks lying on the 60 Hz grid, which held for every pair.
2. **Captures without a shared clock (real machines, other builds):** a fitted line plus a residual tolerance. Over the batch and the dry run, 45 ms was the smallest tested tolerance with no false rejects (The Getaway L-2 alone: 40 ms), but it kept 3 false accepts in the batch (the composite frames). That figure comes from emulated delays and fitted lines, so it is only a starting point until such captures exist.
3. **Keep the present rule.** It rejects about three in ten genuine pairs here and can keep a chance match held for two shots.

The lead recommends option 1b for emulated captures from this build, with the second tolerance left open until real-machine captures exist. The lead also asks the pipeline owner that, wherever a fit is still reported, the pipeline refuse a fit from too few pairs or too short a span. The owner decides (Q-017).

## 8. Audits, defects and corrections

**Pre-recording review** (reviewer and adversarial verifier). It found two blockers, both fixed before the plan was frozen:
- **Drain:** the drain key moved only one simulated ball, which sat in the trough after the first drain. No game got past its second ball.
- **Plunger:** a 40-frame plunge never launched on The Addams Family or White Water.

The review also found the following, all fixed:
- White Water needs six drains.
- The schedule's notes were wrong in places.
- The run date was not enforced, and the public pipeline was not pinned.
- A timeout left a partial run folder.
- The run records could not reproduce the schedule call.
- The analysis was too thin.

**Batch audit** (three auditors, each with an adversarial verifier). It found no defect in any digest, pin, seed, script, check result, loss count, date or permission. It found the following:
- **Supporting-chip wording:** every record of this batch and of the two Twilight Zone batches (100 records in all) gives a wrong reason why the archives lack the chips other than the program chip. The archives simply hold the program chip alone. The decision log's D-016 had the same wrong reason and is corrected.
- **Catalogue match not pinned:** records state the catalogue match as a constant and pin no catalogue. The match was re-checked after recording.
- **Record gaps against [capture plan §3](../guides/twilight-zone/capture-plan.md#3-freeze-run-record):** in this batch and in both Twilight Zone batches, the `duration` block holds the requested frame count and the probe's shots and times only. The text dump's first and last ticks are recorded, but only among the integrity facts. The capture software is given by file digests, with no name and version. No correction record fills these gaps. The Getaway L-2 records, in format 0.2, give the text dump's duration and name the capture software. Their version field gives the record format, and the tool files are still identified by digest.
- **First analysis defects:** duplicate removal kept the wrong copy and ignored page content, a fallback offset was circular, and a "batch slope" was presented as if it were a clock rate. All are fixed in the final analysis, which reproduces the auditor's own recount.
- **Wrong explanation:** the lead first misread the late attract pages in Doctor Who and Dracula as score screens (§5).

**Corrections:**
- **Frozen records:** separate correction and observation records, never edits:
  - one per run in this batch, giving the corrected supporting-chip wording, the catalogue the match was checked against, the start-up observations and each game's end state;
  - one per Twilight Zone batch, giving the supporting-chip wording;
  - one observation record per run of The Getaway L-2 batch, giving the start-up observations and the game's end state. Its run records needed no correction.
- **Later batches:** the recorder now writes record format 0.2. It computes the catalogue match from the archive and pins the catalogue. It records the batch, the plan digest and the command line, names the capture software and its record format, and gives the text dump's duration. It fails integrity on a missing output and builds the index from the plan. Mock runs on a scratch folder, with the real tools, program images and build, confirmed these: a run with one output removed failed integrity although both captures were accepted, a stray folder was refused, and a plan in the old format was refused. The Getaway L-2 batch then used format 0.2.

**Review of this write-up** (first round: two reviewers, each with an adversarial verifier). Its findings, all fixed above:
- **Counts and independence:** the first draft gave genuine-pair counts as all pairs. It also added the dry run's pairs to the batch's as if they were independent.
- **Allowance and composite frames:** it missed the shared 1 ms allowance, and it misstated why a line tolerance cannot reject the composite frames.
- **Unstated premises:** it left two premises of the window unstated.
- **Wrong citation:** it named tools in §10 that the plan does not pin.
- **Smaller wording errors:** the plunge window, the game-over times, the search scope and how the lead's recommendation was labelled.
- **Privacy test:** its coverage was narrower than the reports index said. It did not hash the private records themselves or read private JSON reports, a gap older than this batch. Its new exemption was keyed by content rather than by pinned path. Both are fixed (§9).

**Later rounds** (each with an adversarial verifier), all fixed above:
- **Second round:** four table cells were mis-rounded; the mock-test claim overstated what was tested; the record-gap wording was imprecise; §6 and §10 had gaps. The privacy test was widened (§9).
- **Third round, with the audit of The Getaway L-2 batch:** the batch's records, pins, captures and numbers were re-derived and confirmed. The L-2 game-end and image-provenance wording, the game length, the scope of the slope figures, the physical model's sources and a missing 40 ms row were corrected. The L-2 game-play observations now have frozen records. The privacy test was hardened further (§9).
- **Fourth round:** the L-2 end-of-play time now matches its observation record, the slope bullet names its runs, the plant coverage is stated exactly, and the privacy test was hardened again (§9). The earliest game-over time, the scope of the pre-recording review, the L-2 end-screen and observation-record wording (here and in D-030), the round summaries and the methodology's Captured-level statement were also corrected.
- **Fifth round:** the latest game-over time now uses the first frame of the game-over screen, like the earliest; the privacy test's path checks ignore case, more kinds of private input are required, a folder that can be listed but not searched fails, and a release check ignores the phrase-list exceptions; D-030's observation-record sentence was corrected.

## 9. Files

- [`docs/decision-log.md`](../docs/decision-log.md): D-016 corrected (supporting-chip wording); D-029 (batch recorded; corrections); D-030 (The Getaway L-2; display scope); Q-017 evidence note; Q-018 added (replacement of the staged Twilight Zone report); D-011 note extended; D-024 shortened; D-030 notes the observation records.
- [`guides/methodology.md`](../guides/methodology.md): KD-12 evidence from eight titles; the evidence-status paragraph updated.
- [`guides/twilight-zone/missing-inputs.md`](../guides/twilight-zone/missing-inputs.md): MI-28 recorded; Q-017 and Q-018 added to the owner's decisions.
- [`tests/repo/test_privacy.py`](../tests/repo/test_privacy.py) and the [reports index](README.md#3-redaction-rules): the privacy test is widened:
  - **Records:** it also counts each private record's own digest, and it reads private JSON reports, observation records and program-image manifests.
  - **Tools:** it counts the digest of every private tool file, and fails on anything under the tools folder it cannot read.
  - **Exemption:** the new records pin digests of public files (the pipeline's source and the catalogue). Such a digest is exempt only while the file at a pinned path has exactly that digest, and every public file carrying it must itself be pinned to it.
  - **Phrases:** when a private phrase list is present, it catches display text the redaction rules forbid, without repeating that text in public. The list may except individual files; a stale exception fails.
  - **Wider matching:** each public file's path is checked as well as its text; digests are also caught as a prefix at the start of any hex run, as a short suffix and in colon-separated pairs; files must be strict UTF-8, and no file or folder may be a symbolic link; display-dump rows are caught in any setting, test files included; home-folder and other local paths (also URL-encoded), the account name, the private root's folder name and import folder names are caught in more forms and in any case; phrases are matched as written and as a reader would see them after decoding and markup removal.
  - **No silent skips:** with `WPC_PRIVATE_ROOT` set, even to an empty value, a missing kind of private input (import manifests and sidecars, plans, indexes, run, correction and observation records, split manifests and their sidecars, private reports, program-image manifests, tools, the phrase list) or a record folder that cannot be listed or searched fails the test instead of skipping its checks. It cannot tell that one batch's records are missing while others remain.
  - **Failures** name public files as they are, counts, and private files only by their top folder and a short hash of their path, never an absolute private path, a run ID or a pattern from the private list. The reports index warns against options that print failing frames' local variables.
  - **Release step:** the repository README now asks the owner to run this test with the private root on a staged copy before approving a release, with `WPC_RELEASE_CHECK=1`. That setting ignores the phrase list's exceptions, so the check fails while the staged Twilight Zone report keeps its excepted wording (Q-018).

  Synthetic tests check this without private inputs. Forty-five leaks planted in scratch copies of the repository were all caught, and an unplanted copy passes. They cover copies (a pinned input script, a pinned module's content under another package path, a private tool, a correction record, an observation record, a private report and a program-image manifest), private digests in several forms (whole, prefix, prefix followed by more hex, colon-separated, in a file name), a file in UTF-16, an archived tool's file name, import folder names in three forms, display-dump rows in four settings, symbolic links to a file and to a folder, local paths and names in five forms, and thirteen phrases covering seven entries of the private phrase list in different layouts, one of them an extra match in a file the list excepts.
- [`README.md`](../README.md): the release step for the private privacy check.
- [`catalogue/`](../catalogue/): evidence status (11 identified sets, 11 captured revisions); coverage and summary rebuilt; the current-release comparison summary refreshed. It had not been refreshed after the first capture batch.
- This report.

## 10. Commands

Recording and analysis use private tooling kept with the evidence. Each plan and every run record pin the recorder and scheduler versions used. Those versions are archived read-only and ran the recording commands below. The first batch used record format 0.1, so reproducing it needs its archived versions. The analysis commands use the analysis tool, whose digest is in each private analysis output.

```sh
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" plan --batch mt-2026-12 --date 2026-12-22
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" run --batch mt-2026-12 --date 2026-12-22
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" index --batch mt-2026-12
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" seal --batch mt-2026-12
python3 "$WPC_PRIVATE_ROOT/tools/capture/mttimebase.py" --batch mt-2026-12 --out <analysis output>
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" plan --batch mt-2026-12-gw2 --date 2026-12-22 --rom-manifest <ROM manifest> --purpose "<purpose>"
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" run --batch mt-2026-12-gw2 --date 2026-12-22
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" index --batch mt-2026-12-gw2
python3 "$WPC_PRIVATE_ROOT/tools/capture/mtrecord.py" seal --batch mt-2026-12-gw2
python3 "$WPC_PRIVATE_ROOT/tools/capture/mttimebase.py" --batch mt-2026-12-gw2 --out <analysis output>
```

Public checks of one run, from the repository root:

```sh
R="$WPC_PRIVATE_ROOT/runs/mt-2026-12/open/mtc-ft_l5-game"
PYTHONPATH=src python3 -m wpcmask capture check --summary "$R/ft_l5.txt" --format pinmame-dmd-txt --title-id fish-tales --revision-id fish-tales@l-5 --romset-id pinmame:ft_l5 --capture-kind emulated
PYTHONPATH=src python3 -m wpcmask capture check --summary "$R/probe.bin" --format wpc-lab-probe --probe-capacity 262144 --title-id fish-tales --revision-id fish-tales@l-5 --romset-id pinmame:ft_l5 --capture-kind emulated
PYTHONPATH=src python3 -m wpcmask capture compare-packing "$R/ft_l5.txt" "$R/probe.bin" --probe-capacity 262144
```

## 11. Tests

Run on 2026-12-22 after the last change to the code, the tests and the private phrase list, with no bytecode written.

| Check | Private inputs | Result |
|---|---|---|
| Full suite (`scripts/check.sh`), Python 3.9 | none | 436 tests, OK, 23 skipped (they need private inputs) |
| Full suite, Python 3.9 | private root and pinned PinMAME snapshot | 436 tests, OK, none skipped |
| Full suite, Python 3.12 | none / both | OK, 23 skipped / OK, none skipped |
| Privacy test alone | private root empty, or a missing folder | fails, as intended: the private inputs are missing |
| Privacy test, generic container accounts and a file-system-root home | none | OK |
| Privacy test with `WPC_RELEASE_CHECK=1` | private root | fails, as intended: the staged Twilight Zone report keeps its excepted wording (Q-018) |
| Leaks planted in scratch copies of the repository (§9) | private root | 45 of 45 caught; the unplanted copy passes |
| `inventory validate` on the rebuilt catalogue | none | valid |
| Links and anchors in all Markdown files | none | 27 files, 0 bad links |
| `stage_public.py` into a scratch folder | none | 129 files staged, 0 refused |
| Full suite in the staged tree | none | OK, 23 skipped |
| Privacy test in the staged tree | private root | OK, none skipped |
| Release check in the staged tree (`WPC_RELEASE_CHECK=1`) | private root | fails on the Twilight Zone report only, as intended |

## 12. Next decisions needing the owner, hardware or data

1. **Q-017, timebase tolerance:** choose among the options in §7.
2. **Other revisions and generations:** program images for the 18 missing production revisions (§2), and for pre-Fliptronics, DCS, Security and WPC-95 titles, would test the tolerance across revisions and hardware.
3. **Real-machine captures:** needed for option 2's tolerance.
4. **Q-018:** whether the staged Twilight Zone capture report may be replaced by a corrected report before any release. Until it is decided, the release check fails (§9).
