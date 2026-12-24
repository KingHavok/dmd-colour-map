# Twilight Zone scene definitions

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **draft 2, 2026-12-21; §1, §5.3, §5.4 and §5.7 updated 2026-12-22 after the first capture batch. Written before any capture was labelled or any mask fitted.** No scene below has labelled evidence in this project yet. Source keys are explained in the [guides index](../README.md#source-keys).

Related: [labelling checklist](labelling-checklist.md) · [capture plan](capture-plan.md) · [split plan](split-plan.md) · [draft author sheet](author-sheet-score-live-DRAFT.md) · [methodology](../methodology.md)

## 1. Scope

The Twilight Zone sets below are listed from PinMAME `tz.c:513–544`: 32 registrations, the parent `tz_92` and 31 clones of it. Names, years and manufacturers are as PinMAME gives them, and the groups follow those names only. They are PinMAME's labels, not this project's classification. **Release classes (production, home, prototype, regional, competition, community modification) are unverified for every set** (Brief §1). The [catalogue](../../catalogue/README.md) build of 2026-12-21 lists the same 32 sets. It assigns rule-based release classes from these names and comments, for example `home` with confidence `low` for `twilight-zone@9.4h` (from the `driver.c:3106` comment) and `unknown` for `twilight-zone@9.2`, and lists low-confidence classes in its review queue. This guide treats every class as unverified until that review is done.

| PinMAME sets | `tz.c` line | As named by PinMAME (year, manufacturer) | In pilot |
|---|---|---|---|
| `tz_92`, parent | 513 | Twilight Zone (9.2), 1995, Bally | **Yes**: `twilight-zone@9.2`, `pinmame:tz_92` |
| `tz_94h`, clone of `tz_92` | 515 | Twilight Zone (9.4H), 1998, Bally. A comment at `driver.c:3106` calls it a home version: one unverified source. | **Yes**: `twilight-zone@9.4h`, `pinmame:tz_94h` |
| `tz_94ch` | 516 | Twilight Zone (9.4CH Coin Play), 1998, Bally. A comment at `driver.c:3107` calls it a home coin version (unverified). | No, by default: open owner question (DL Q-002) |
| Named "LED Ghost Fix": `tz_93`, `tz_pa2`, `tz_p3d`, `tz_p5`, `tz_d1`, `tz_d2`, `tz_ifpa2`, `tz_d3`, `tz_d4`, `tz_i7`, `tz_i8` | 514, 518, 520, 522, 524, 526, 528, 530, 532, 535, 537 | 1993 to 1995, Bally. PinMAME does not say who made these changes. | No |
| Named "Prototype": `tz_pa1`, `tz_p3`, `tz_p4` | 517, 519, 521 | 1993, Bally. The comments at `driver.c:3082–3086` call PA-1 and PA-2 prototypes but not P-3 or P-4, so the two sources differ. | No |
| No qualifier in the name: `tz_l1`, `tz_l2`, `tz_l3`, `tz_l4`, `tz_l5`, `tz_h7`, `tz_h8` | 523, 525, 529, 531, 533, 534, 536 | L-1 to L-5: 1993; H-7 and H-8: 1994; Bally | No |
| Named "IFPA rules": `tz_ifpa` | 527 | 1993, Bally. Its "LED Ghost Fix" counterpart `tz_ifpa2` is in the row above. | No |
| Named "PAPA Tournament Version 9.0": `tz_la9` | 538 | 1995, Bally | No |
| Named "FreeWPC": `tz_f10`, `tz_f19`, `tz_f50`, `tz_f86`, `tz_f97`, `tz_f100` | 539–544 | Manufacturer given as FreeWPC; 2006, three without a year, 2010, 2011 | No |
| A 9.23 tournament modification | No set; mentioned only in a source comment at `tz.c:512` | — | No. Not in the catalogue build of 2026-12-21; referred to the catalogue owner on 2026-12-21 as a possible documented revision without a simulator entry, if corroborated. |

The brief reports that "a home setup displayed `FREE ONLY`" without naming its revision (Brief §2). Brief §3 asks for "9.4H in its observed home configuration"; this guide **infers** from that wording that the home setup was 9.4H. Whether 9.4H is a home release is **unknown**. In emulation, `FREE ONLY` is selected by a 9.4H-only feature adjustment (DL D-022); whether the home setup was in that state is an owner question (DL Q-012).

## 2. Four separate things

The brief requires these to stay separate (Brief, "Decisions to carry forward").

| Concept | Question it answers | Owned by | Recorded in |
|---|---|---|---|
| **Scene meaning** | What is the game telling the player? | This document | `scene_id` in labels and records |
| **Screen layout** | How is that meaning drawn on this revision and configuration? | Labellers, then discovery | `layout_id` in labels; layout notes in records |
| **Detector** | Which dots, plane and target keys recognise a layout? | Discovery and evaluation | `wpc-detection/0.1` records under [`recipes/`](../../recipes/README.md) |
| **Artwork action** | What does the author do when it fires: palette, colour mask, replacement, duration, priority? | The author's own project | Never in this library (Brief §4) |

One scene can have several layouts. One layout can need several keys. A detector safe for tinting live digits may be unsafe for starting a replacement animation (Brief, "Decisions to carry forward").

## 3. Scene and layout ID rules (Proposal)

1. Form: `twilight-zone.<family>` or `twilight-zone.<family>.<name>`. Lowercase ASCII letters, digits and hyphens, separated by dots.
2. An ID names a **meaning**. It never encodes a revision, configuration, layout, plane or target.
3. IDs are never reused for a different meaning. A retired ID stays listed in the change log with its replacement.
4. If one revision has no equivalent of a scene, record "no equivalent observed" for that revision. Do not create a revision-specific scene ID to hide the gap (Brief §2, research question).
5. Fields whose scene cannot be decided are recorded as **unknown spans**, not as a catch-all scene ([labelling checklist](labelling-checklist.md#4-unknown-spans)).
6. Layout IDs are opaque labels assigned during labelling, of the form `<scene_id>.l<nn>` (for example `twilight-zone.score.live.l01`). This form passes the record validator's ID pattern `^[a-z0-9][a-z0-9._-]*$` (Pipeline, `records.py`). A last dot-separated component of `l` followed by digits is reserved for layouts, so no scene name takes that form. The same layout ID is used in labels and in records.
7. Layout IDs never encode revision or configuration, because one layout may occur on both revisions. Descriptive attributes go in the episode's `variation` object.

## 4. Scene register

All entries are **Proposals**. "Danger" is a hypothesis about how likely a live-score detector is to fire on the scene. It is to be tested, not assumed. Evidence status for every row: **not yet labelled**.

| Scene ID | Meaning | Pilot role | Danger to `score.live` (hypothesis) | Why |
|---|---|---|---|---|
| `twilight-zone.score.live` | Live score display during a game | Positive | n/a | Target scene |
| `twilight-zone.attract.last-scores` | Scores of the previous game shown in attract mode after game over | Confuser | High | Score digits in a game-like arrangement, outside a game |
| `twilight-zone.attract.high-scores` | High-score and champion pages in attract mode | Confuser | High | Large score digits |
| `twilight-zone.attract.other` | Any other attract page (titles, rules, notices) | Confuser | Low to medium | Placeholder until pages are enumerated from evidence |
| `twilight-zone.credits.display` | Credit and pricing displays outside the live score (for example after a coin or a start press) | Confuser | High | Shares footer text with the live score. A previous detector included part of a bottom-of-screen message (Brief §2). |
| `twilight-zone.transition.game-start` | Display while a game starts and players are added | Confuser or variation, to adjudicate | Medium | May show a partial or changing score layout |
| `twilight-zone.transition.ball-start` | Any interstitial before a ball, if one exists | Confuser, to establish | Medium | Existence unknown |
| `twilight-zone.bonus.count` | End-of-ball bonus tally | Confuser | High | Score-like numbers; immediately follows the live score |
| `twilight-zone.award.extra-ball` | Extra ball or shoot-again announcement | Confuser | Medium | Interrupts the live score |
| `twilight-zone.match` | End-of-game match sequence | Confuser | Medium | May show player scores' final digits |
| `twilight-zone.game-over` | Game over message | Confuser | Medium | Bridges live score and attract |
| `twilight-zone.initials.entry` | High-score initials entry | Confuser | Medium | May show a score |
| `twilight-zone.tilt` | Tilt warning, tilt and slam tilt | Confuser | Low to medium | Interrupts the live score |
| `twilight-zone.service.menu` | Service, test, audit and adjustment screens, including display tests | Confuser | Medium | A display test that lights many dots can satisfy masks that expect lit dots (hypothesis) |
| `twilight-zone.boot` | Power-on and start-up messages | Confuser | Low | Context; may display a version label, which is **not** evidence of program identity (Brief §1) |
| `twilight-zone.mode.<name>` | Title-specific mode, award and interruption displays | Confuser, or layout of `score.live` if adjudicated | Unknown | Members to enumerate from labelled evidence. No mode names are listed because none has been verified for this project. |
| `twilight-zone.transition.<name>` | Wipes and transitions between scenes | Confuser or unknown | Unknown | Members to enumerate from evidence |

## 5. `twilight-zone.score.live`

### 5.1 Meaning (Proposal)

| Includes | Excludes |
|---|---|
| The display that shows the current game's live score or scores while a game is in progress, from the moment the complete score layout is drawn until another scene replaces it | Scores shown after the game has ended (`attract.last-scores`), high-score pages, bonus count, match, initials entry |
| The status area drawn with it, such as ball number and the credit or pricing footer | Full-screen announcements, awards and mode displays that replace the score layout |
| Waiting for the plunge at the start of a ball, if the same layout is drawn | Service, test, boot and tilt displays |
| Variations in values: scores, ball number, credits, active player | Displays where an overlay hides part of the layout, unless adjudicated as a layout of this scene |

Mode displays that keep a live score on screen are separate scenes by default. The second reviewer may adjudicate one as a layout of `score.live`. Record each such decision in the change log below (Proposal).

### 5.2 Episode boundaries

Field indices follow the label format `wpc-labels/0.1`: entry and start inclusive, exit and end exclusive; the trigger window is `[first_safe_field, last_acceptable_start_field]` inclusive.

Boundaries are placed on **display groups**, not single fields ([methodology §2.2](../methodology.md#22-what-a-field-is-per-representation)). On per-scan planes (`wpc-lab-probe/v1`) WPC builds shades from sequences of 1, 2 or 3 frames (PinMAME `dmd.md:57–60`), so a dot drawn at a partial shade is lit in only some fields of each group of G fields. On change-only text dumps (`pinmame-dmd-txt/v1`) shades are already merged and a group is one field. G and the phase order of each layout are **to measure** (MI-15); per-scan labels for gate use wait for that measurement.

| Boundary | Definition (Proposal) | Notes |
|---|---|---|
| `entry_field` | First field of the first display group in which every static element of a `score.live` layout is drawn, after a group that was not `score.live` | If the capture starts inside the scene, the episode is truncated: label it `eligible: false` and set `variation.truncated` |
| `first_safe_field` | First display-group start at or after entry at which no transition is still drawing, so starting the intended effect would look correct | Equals `entry_field` when the layout appears in one group |
| `last_acceptable_start_field` | Last field at which starting the intended effect is still acceptable to an author. Depends on the intended effect and the representation; see 5.3. | Must satisfy `first_safe_field ≤ last_acceptable_start_field < exit_field` |
| `exit_field` | First field of the first display group in which the layout is no longer complete because another scene or a transition has begun | A capture end or a gap before the real exit makes the episode truncated: `eligible: false`, with `variation.truncated`. The pipeline also excludes an episode that crosses a gap by itself; it cannot detect truncation at the capture start or end ([methodology §7](../methodology.md#7-known-differences-from-the-reference-pipeline), KD-1). |

Changes that do **not** end an episode (Proposal): score values, blinking of a score, credit count changes, footer changes caused by a coin during play, and differences between the fields of one display group (shading). Changes that **do** end an episode: any display group drawn as another scene, including a short award or mode interruption. The return to the score after an interruption starts a new episode.

### 5.3 Trigger window by intended effect (Proposal, owner decision needed)

The brief requires the intended effect to be defined before testing (Brief §7). The pilot declares one effect: **live-score tint**, a palette applied while the live score is shown. Repeated detection within an episode is allowed for this effect.

| Effect | Window rule (Proposal) | Repeats | Status |
|---|---|---|---|
| Live-score tint (pilot) | Last acceptable start = the last field within **250 ms** of display time after `first_safe_field`, never less than one whole display group, capped at `exit_field - 1` | Allowed; reported as raw hits | Proposed budget; needs owner review |
| One-shot animation start | Same start window; exactly one activation per episode | Forbidden retrigger counts as a false activation | Not in pilot |

The 250 ms budget can only be converted to fields where the representation has a verified timebase (MI-09). For captures from this project's capture build, both are verified (2026-12-22, Capture report §8):
- **Text dump:** the tick is milliseconds of emulated time. Its fields are written only when the display changes, and they trail the probe page by 0 to 2 video frames.
- **Probe:** `emulated_us` is microseconds of emulated time, one shot per 8.192 ms scan, so 250 ms is about 30 shots.

This is emulated time, not real-machine time. The imported captures come from the previous lab's build. It has the same source apart from probe capacity, and this project's build reproduced one of its runs exactly (DL D-016), but their timebase was not measured. For them, and for any representation without a verified timebase (Proposal):

| Representation | Fallback window |
|---|---|
| `pinmame-dmd-txt/v1` (change-only) | `last_acceptable_start_field = first_safe_field` |
| `wpc-lab-probe/v1` page or shadow (per scan) | `last_acceptable_start_field = first_safe_field + G − 1`, one whole display group, capped at `exit_field − 1`. Unavailable for gates until G is measured (MI-15); development diagnostics use the declared tolerance G = 3. |

A detector may legitimately match only some fields of each display group, so on per-scan planes the window never covers less than one whole group, and activations are grouped with a declared `merge_gap` of at least G − 1 ([methodology §1](../methodology.md#1-terms)). Reports state that latency in milliseconds is unavailable. The rule used is named in the label set's companion note, because `wpc-labels/0.1` has no field for it.

### 5.4 Visible variations

| Axis | Values | Source | Status per revision |
|---|---|---|---|
| Players in the game | 1, 2, 3, 4 | Brief §3.3 | How each count is drawn: unknown on both |
| Active player | 1–4 | Proposal | How it is indicated: unknown on both |
| Ball number | 1 to the configured ball count | Brief §3.3 ("new balls, later balls") | Whether and where shown: unknown on both |
| Score width | Digit count grows with the score | Brief §3.3 | Positions and alignment: unknown on both |
| Footer, coin play | Changing credit information | Brief §2 (9.2 coin) | 9.2: reported. 9.4H, in emulation: with fresh memory, coins never produce a credit count. With the 9.4H-only adjustment that selects `FREE ONLY` turned off, a coin adds half a credit, but games start without credit (DL D-022). Real machines: unknown. |
| Footer, free play | `FREE PLAY.` with alignment different from other footers | Brief §2 (9.2 free play) | 9.2: reported, and captured 2026-12-22 (K2) with a full stop. 9.4H: the free-play text without a full stop, captured 2026-12-22 (X02). Alignment: to establish by labelling. |
| Footer, home setup | `FREE ONLY` | Brief §2: "a home setup displayed `FREE ONLY`"; the revision is not named | 9.4H: an inference from Brief §3 ("9.4H in its observed home configuration"), not a reported fact; 9.2: not reported |
| Credit count width | One or more digits | Brief §3 ("varying credit widths") | Unknown on both |
| Blinking or flashing of a score | Possible | None; not yet observed in this project | Unknown on both |
| Extra-ball or shoot-again indicator | Possible | Brief §3.3 lists extra ball | Unknown on both |
| Language | Unknown | Brief §3.3 asks for available languages | Offered on both revisions: English, German, French (adjustment read 2026-12-22). How each is drawn: to capture (S15). |

Record each episode's variation in the `variation` object, using the keys in the [labelling checklist](labelling-checklist.md#7-variation-keys-proposal).

### 5.5 Layouts

**No layout has been established.** The brief reports that a home setup displayed `FREE ONLY`, that coin-operated 9.2 showed changing credit information, and that 9.2 on free play showed `FREE PLAY.` with different alignment (Brief §2). That the home setup was 9.4H is an inference (§1). That makes at least the footer region layout-dependent. Whether the score body is the same across revisions, player counts and configurations is **to establish** from independently labelled captures. A private experiment paired "similar display bodies" (Brief §2); this project does not reuse that pairing.

### 5.6 Transition ambiguity

| Situation | Labelling rule (Proposal) |
|---|---|
| Game start: the layout builds up as players are added | Label `transition.game-start` until the layout for the current player count is complete; then `score.live` |
| Layout drawn over several fields by a wipe | Entry at the first complete field; the wipe fields belong to the transition. If unsure, record an unknown span. |
| Short award or mode overlay mid-ball | Ends the episode; the overlay is its own scene or an unknown span |
| End of ball into bonus | Exit at the first field that is not the complete layout |
| Credit inserted during play | Same episode; record the footer change in `variation` |
| Tilt during play | Exit at the first tilt field |
| Change-only dumps (`pinmame-dmd-txt/v1`) | Repeated fields are absent, so an episode may be one field long. Boundaries are positions in that sequence and cannot be compared with probe sequences by index. |
| Per-scan planes (`wpc-lab-probe/v1`) | Partially shaded dots are lit in only some fields of each display group. A change between the fields of one group is shading, not a transition. Boundaries go at group starts (§5.2). |
| Two scenes with identical displayed input | Document it; a single-field detector cannot resolve it (Brief §4.4). Label both scenes; do not merge them. |

### 5.7 What remains unknown per revision

| Question | 9.2 (`tz_92`) | 9.4H (`tz_94h`) |
|---|---|---|
| Release class | Unverified | Unverified. One source calls it a home version (comment at PinMAME `driver.c:3106`); Brief §3 speaks of its "observed home configuration". |
| Footer text in each pricing setting | Coin: changing credit information; free play: `FREE PLAY.` (Brief §2). Captured 2026-12-22 for the factory coin setting and free play: both end with a full stop. Other settings unknown. | With fresh memory: `FREE ONLY` (captured 2026-12-22). A pricing change keeps it; free play replaces it with the free-play text; turning off the 9.4H-only adjustment that selects it replaces it with a credit count (DL D-022). Whether the Brief §2 home setup was in this state: owner question (DL Q-012). |
| Effect of changing pricing alone | The brief says that changing the pricing setting alone did not restore the trigger (Brief §2). It does not say which revision's setting was changed; 9.2, where the trigger did not fire, is likely (inference). | On the display, pricing alone keeps `FREE ONLY` (X01, captured 2026-12-22; DL D-022). Effect on any trigger: unknown. |
| Layout per player count | Unknown | Unknown |
| Ball count, extra ball, match settings | Factory: three balls, match on (read 2026-12-22) | Factory: three balls, match on (read 2026-12-22) |
| Scenes with no equivalent on the other revision | Unknown | Unknown |
| Languages | English, German, French (adjustment read 2026-12-22); not yet captured | English, German, French (adjustment read 2026-12-22); not yet captured |
| Display timebase of each representation | Verified for this project's capture build: text ms, probe µs of emulated time (MI-09) | As 9.2 (MI-09) |
| Display group length and phase per layout on per-scan planes | To measure (MI-15) | To measure (MI-15) |

## 6. Confuser definitions

Scene IDs in this table omit the `twilight-zone.` prefix. Boundaries follow the same rules as 5.2: entry at the first complete field of the scene, exit at the first field of something else. Each negative episode lists `confusable_with` (normally `["twilight-zone.score.live"]`). The "separator" column is a hypothesis for discovery to test, never a mask.

| Scene ID | Entry and exit (Proposal) | Separator to test (hypothesis) |
|---|---|---|
| `attract.last-scores` | Page appears in attract after game over; ends at the next attract page or a start | Absence of game-only status content such as ball number |
| `attract.high-scores` | Each high-score page is one episode | Page title area; score positions |
| `attract.other` | Each page is one episode; split into named scenes once enumerated | Unknown |
| `credits.display` | From the first field of the credit or pricing display to the next scene | Footer alone must not be the distinguishing region (Brief §2) |
| `transition.game-start` | Start press to the first complete live-score field | Player-count layout completeness |
| `transition.ball-start` | To establish whether it exists | Unknown |
| `bonus.count` | First bonus field to first field of the next scene | Status area; bonus text region |
| `award.extra-ball` | Announcement start to return | Unknown |
| `match` | Match sequence start to end | Unknown |
| `game-over` | Message start to first attract page | Unknown |
| `initials.entry` | Entry prompt to completion | Unknown |
| `tilt` | Warning or tilt display start to end | Unknown |
| `service.menu` | Entry to exit of service mode; each test page may be its own episode | Unknown; display tests are a deliberate stress case |
| `boot` | Power-on to first attract page | Unknown |
| `mode.<name>`, `transition.<name>` | Defined when enumerated | Unknown |

## 7. Correspondence across revisions

Correspondences between 9.2 and 9.4H scenes and layouts are proposed from evidence, not assumed (Brief §4.1). Allow one-to-many and missing correspondences. Review pairs that look the same but serve different purposes. When the evidence cannot distinguish two scenes, publish an unresolved finding rather than a detector (Brief, "Decisions to carry forward").

## 8. Change log

| Date | Change | By |
|---|---|---|
| 2026-12-21 | Draft 1, before labelling | Pilot preparation |
| 2026-12-21 | Draft 2, after review: scope listed from PinMAME by file and line with release classes unverified; layout ID form changed to `<scene_id>.l<nn>` so records accept it; boundaries and fallback windows placed on display groups for per-scan planes; `FREE ONLY` attributed as the brief states it, with the 9.4H link marked as an inference | Pilot preparation |
| 2026-12-22 | §1, §5.3, §5.4 and §5.7 updated after the first capture batch: timebases verified for this project's capture build; `FREE ONLY` behaviour; footers, languages, factory ball and match settings. Scene definitions themselves unchanged. | Capture batch |
| 2026-12-22 | Wording in two §5.4 rows and one §5.7 row edited; meaning unchanged | Write-up review |
