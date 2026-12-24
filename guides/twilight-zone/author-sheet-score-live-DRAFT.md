# DRAFT author sheet: Twilight Zone live score

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **DRAFT 2, 2026-12-21. Not a recommendation.** No detection record exists for this scene. No geometry, key or tool result has been established. Everything marked "pending evidence" waits for the pilot (milestones 2 and 3); everything marked "untested" waits for a named build or device. Do not use this sheet to colour anything.

Built from the [author sheet template](../author-sheet-template.md). Source keys are explained in the [guides index](../README.md#source-keys).

---

## Twilight Zone · 9.2 and 9.4H · `twilight-zone.score.live` · per configuration

| Item | Value |
|---|---|
| Record | None yet. Expected form: one record per layout and target, under [`recipes/twilight-zone/`](../../recipes/twilight-zone/README.md) |
| Lifecycle state | Draft (no record) |
| Library release | Unreleased |
| Sheet date | 2026-12-21 |

### 1. What it is for

| Item | Value | Source or status |
|---|---|---|
| Game | `twilight-zone`, Twilight Zone (Bally) | Name and manufacturer: PinMAME `tz.c:513`; ID scheme: DL D-004; [catalogue](../../catalogue/README.md) build of 2026-12-21 |
| ROM | `twilight-zone@9.2` (`pinmame:tz_92`) and `twilight-zone@9.4h` (`pinmame:tz_94h`), each checked by program chip size and digest against the catalogue manifest | Set names: PinMAME `tz.c:513`, `tz.c:515`. Chip sizes and digests: as declared in the catalogue's `romsets.json`; no local program image has been checked against them. |
| Conditions to be claimed separately | 9.2 coin play (K1); 9.2 free play (K2); 9.4H in its observed home configuration (K3, Brief §3) | [Capture plan §2](capture-plan.md#2-configurations) |
| Conditions excluded | 9.4CH (DL Q-002), community modifications, prototype-era and competition sets, any configuration not captured, physical machines until physical evidence exists | [Scene definitions §1](scene-definitions.md#1-scope) |
| Scene | `twilight-zone.score.live`; layouts pending evidence | [Scene definitions §5](scene-definitions.md#5-twilight-zonescorelive) |
| Intended trigger moment | The first safe field after the complete live-score layout appears: at game start, at each new ball and on return from an interruption (Proposal) | [Scene definitions §5.2](scene-definitions.md#52-episode-boundaries) |
| Safe uses | Proposal: a tint while the live score is shown, where repeated detection is acceptable | [Scene definitions §5.3](scene-definitions.md#53-trigger-window-by-intended-effect-proposal-owner-decision-needed) |
| Unsafe uses | Starting a one-shot replacement animation, until a separate window and retrigger rule is tested | Brief, "Decisions to carry forward" |
| Known confusers (hypotheses; `twilight-zone.` prefix omitted) | `attract.last-scores`, `attract.high-scores`, `credits.display`, `bonus.count`, then the rest of the [scene register](scene-definitions.md#4-scene-register) | Not yet tested |

**Why the footer matters.** The brief reports a private replay in which one score trigger, whose detector included parts of a message near the bottom of the screen, fired on 9.4H and never on 9.2 under identical scripted inputs. In its words, "a home setup displayed `FREE ONLY`"; coin-operated 9.2 showed changing credit information; 9.2 on free play showed `FREE PLAY.` with different alignment; and changing the pricing setting alone did not restore the trigger (Brief §2). The brief does not say which revision the home setup ran. That it was 9.4H is an inference from Brief §3 ("9.4H in its observed home configuration"). This project has not reproduced or explained that result. It does not reuse that recipe (DL D-005).

### 2. Finding the moment in your own recording

Proposal, to confirm from labelled captures:

1. Start a game and record from the start press until the first ball has been in play for a few seconds.
2. Step forward from the start press. The live score is the display that stays during play, with the score layout complete.
3. The first field with the complete layout and no wipe still drawing is the trigger moment.
4. The episode ends at the first field of anything else, such as an award, bonus count or tilt.
5. Repeat at a later ball and with more than one player: those are different variations.

### 3. Mask

**Polarity: `#` would mark included dots. No dot is marked, because no geometry has been established (pending evidence).**

| Notation | Value |
|---|---|
| Spans | Pending evidence |
| Rectangles | Pending evidence |
| Inclusive corners | Pending evidence |
| Mask ID | Pending evidence |
| Number of masks and keys per revision and configuration | Pending evidence. The research question compares a shared mask, a shared mask with several keys, layout-specific masks and abstention (Brief §2). |

Drawing steps: pending evidence, and pending the editor tests E01–E02 of the [interoperability experiment](../interoperability-experiment.md). If the editor cannot import a mask, the diagram, coordinates and drawing steps here remain the way to reproduce it by hand (Brief §6).

Blank grid (convention in the [template appendix](../author-sheet-template.md#appendix-a-blank-grid-mask-diagram-convention)):

```text
x hundreds                                                                                                     1
x tens     0         1         2         3         4         5         6         7         8         9         0         1         2
x units    01234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567
byte edges |-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------
y 00       ................................................................................................................................
y 01       ................................................................................................................................
y 02       ................................................................................................................................
y 03       ................................................................................................................................
y 04       ................................................................................................................................
y 05       ................................................................................................................................
y 06       ................................................................................................................................
y 07       ................................................................................................................................
y 08       ................................................................................................................................
y 09       ................................................................................................................................
y 10       ................................................................................................................................
y 11       ................................................................................................................................
y 12       ................................................................................................................................
y 13       ................................................................................................................................
y 14       ................................................................................................................................
y 15       ................................................................................................................................
y 16       ................................................................................................................................
y 17       ................................................................................................................................
y 18       ................................................................................................................................
y 19       ................................................................................................................................
y 20       ................................................................................................................................
y 21       ................................................................................................................................
y 22       ................................................................................................................................
y 23       ................................................................................................................................
y 24       ................................................................................................................................
y 25       ................................................................................................................................
y 26       ................................................................................................................................
y 27       ................................................................................................................................
y 28       ................................................................................................................................
y 29       ................................................................................................................................
y 30       ................................................................................................................................
y 31       ................................................................................................................................
```

### 4. Tool, recording and keys

| Item | Reference replay | Editor | Original device |
|---|---|---|---|
| Tested build or firmware | Pending evidence | untested | untested |
| Recording format and input path | Pending evidence | untested | untested |
| Plane selection | Pending evidence | untested | untested |
| Expected keys | Pending evidence | omitted (unverified) | omitted (unverified) |
| Mask reuse | Pending evidence | untested | untested |

If a target's checksum cannot be reproduced, this sheet will give geometry only, and the author obtains the key in their own editor (Brief §6).

### 5. Examples to step through

Proposed choices, to confirm once labelled evidence exists:

| Example | Proposed variation | Expected result |
|---|---|---|
| Positive 1 | One player, first ball, 9.2 coin play | Pending evidence |
| Positive 2 | Four players, later ball, 9.2 free play (different footer, Brief §2) | Pending evidence |
| Most dangerous negative | Proposal: attract-mode last-game scores; to be replaced by the negative that discovery finds closest | Pending evidence |

### 6. Limitations and evidence

| Item | Value |
|---|---|
| Limitations | No labelled evidence; no detector; no editor or device test; emulated evidence only so far; imported runs are development data only |
| Sample size | 0 held-out sessions, 0 labelled episodes |
| Known failures | The historical failure in Brief §2 (private; not reproduced here) |
| Evidence | None yet. Plans: [capture plan](capture-plan.md), [split plan](split-plan.md), [missing inputs](missing-inputs.md) |
| Report a counterexample | [Counterexample template](../contributor-workflow.md#4-counterexample-report-template) |
