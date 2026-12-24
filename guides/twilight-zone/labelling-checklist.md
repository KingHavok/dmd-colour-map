# Twilight Zone labelling checklist

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../../maps/README.md).

Status: **draft 2, 2026-12-21; §1 split item updated 2026-12-22 (DL D-026).** Applies to the label format `wpc-labels/0.1`. Scene meanings and boundaries are in [scene-definitions.md](scene-definitions.md). Source keys are explained in the [guides index](../README.md#source-keys).

Labels are defined before masks are found and are made independently of any detector (Brief §3.4). They live in the private evidence root (`WPC_PRIVATE_ROOT/labels/`), never in this repository.

## 1. Before labelling a capture

- [ ] The capture is frozen and has a run record ([capture plan §3](capture-plan.md#3-freeze-run-record)).
- [ ] It passed the corruption checks for its representation ([capture plan §6](capture-plan.md#6-corruption-rejection)). Gaps are listed.
- [ ] The representation is recorded in the label file (`representation`), exactly as the capture header gives it: the source representation (`pinmame-dmd-txt/v1` or `wpc-lab-probe/v1`), never the container format `wpc-capture/0.1`, which keeps the source's representation when a file is converted. `capture_id` is the header's capture ID (`sha256:` plus the source file digest for adapter captures). Labels on one representation are never copied to another by field index.
- [ ] The scene-definitions version you are labelling against is recorded in the companion note.
- [ ] You have **not** seen detector output, candidate masks or keys for this capture.
- [ ] You are not using the previous lab's artwork, masks, keys, recipes or documents as labels or hints (DL D-005).
- [ ] If you use emulator events or RAM to help place a boundary, note it in the companion note. Such data may help label private runs; production recognition must not use it (Brief §3.4).
- [ ] The capture's split assignment is known. Transfer, held-out and reserve captures are labelled before any candidate is frozen and are not used for tuning ([split plan](split-plan.md)). Episodes of a validation or sealed capture that begin before its first body input (the manifest's `pre_body_end`) are labelled as usual; they do not count for that set (DL D-026).
- [ ] For a per-scan capture (`wpc-lab-probe/v1`), the display group length G and phase order of each layout you will label are measured and recorded (MI-15). Until then, per-scan labels are for development only ([methodology §2.2](../methodology.md#22-what-a-field-is-per-representation)).

## 2. Positive checklist: `twilight-zone.score.live`

For each episode:

- [ ] The display is the live score of a game in progress, not attract, bonus, match, high scores or initials ([definition](scene-definitions.md#51-meaning-proposal)).
- [ ] `entry_field` is the first field of the first display group with every static element of the layout drawn ([scene definitions §5.2](scene-definitions.md#52-episode-boundaries)). On change-only text dumps a display group is one field.
- [ ] `first_safe_field` is the first display-group start with no transition still drawing.
- [ ] `last_acceptable_start_field` follows the declared window rule for the pilot effect ([scene definitions §5.3](scene-definitions.md#53-trigger-window-by-intended-effect-proposal-owner-decision-needed)), and the rule is named in the companion note.
- [ ] `exit_field` is the first field of the first display group showing anything else (exclusive).
- [ ] On per-scan planes the window covers at least one whole display group, and fields that differ only by shading phase are not treated as transitions.
- [ ] `entry_field ≤ first_safe_field ≤ last_acceptable_start_field < exit_field`.
- [ ] `layout_id` is set if the layout has a provisional ID of the form `<scene_id>.l<nn>` ([scene definitions §3](scene-definitions.md#3-scene-and-layout-id-rules-proposal)), otherwise `null`.
- [ ] `variation` records players, active player, ball, score width, footer and anything unusual (§7). Unknown values are `null`, not guessed.
- [ ] The episode does not touch the capture start, the capture end or a gap. If it does, set `eligible: false` and `variation.truncated` (§7). The pipeline cannot detect truncation at the capture start or end by itself ([methodology §7](../methodology.md#7-known-differences-from-the-reference-pipeline), KD-1).
- [ ] Confidence is set by the scale in §5. `eligible: true` is never combined with `low`; the pipeline does not yet refuse that combination (KD-2).
- [ ] Anything confusing goes on the adjudication list (§6).

## 3. Negative checklist

Label every confusable scene you can see, not only the ones you expect to be dangerous. Negatives are the main defence against wrong activations (Brief §4.4).

- [ ] Attract last-game scores (`attract.last-scores`)
- [ ] High-score and champion pages (`attract.high-scores`)
- [ ] Other attract pages (`attract.other`)
- [ ] Credit and pricing displays, including any shown after a coin or start press (`credits.display`)
- [ ] Game start while players are added (`transition.game-start`)
- [ ] Ball-start interstitials, if any exist (`transition.ball-start`)
- [ ] Bonus count (`bonus.count`)
- [ ] Extra ball and shoot again (`award.extra-ball`)
- [ ] Match (`match`)
- [ ] Game over (`game-over`)
- [ ] Initials entry (`initials.entry`)
- [ ] Tilt and slam tilt (`tilt`)
- [ ] Service, test, audit and adjustment screens, including display tests (`service.menu`)
- [ ] Boot and power-on messages (`boot`)
- [ ] Mode, award and transition screens (`mode.<name>`, `transition.<name>`), named once enumerated

For each negative episode:

- [ ] `actual_scene_id` is the full scene ID (with the `twilight-zone.` prefix).
- [ ] `start_field` inclusive, `end_field` exclusive.
- [ ] `confusable_with` lists every scene it could be mistaken for, normally `twilight-zone.score.live`.
- [ ] It does not overlap a positive episode or an unknown span.

## 4. Unknown spans

Use an unknown span whenever you cannot decide the scene or the boundary. Prefer unknown to a guess (Brief, "Decisions to carry forward").

| Use an unknown span when | Note to write |
|---|---|
| The scene cannot be decided | Which scenes it might be |
| A boundary is uncertain by more than the confidence scale allows | The range of plausible boundaries |
| A transition mixes two layouts | Which layouts |
| The display shows something not in the scene register | A short neutral description, no screen text beyond what identifies the scene |
| Adjudication is still pending | The adjudication item ID |

Rules (Proposal):

- Unknown spans use `start_field` inclusive and `end_field` exclusive, and do not overlap episodes or negatives.
- Activations inside unknown spans are reported separately as unknown activations (Brief §7).
- Fields covered by no episode, negative or unknown span are **unlabelled**. Any activation there is unadjudicated and blocks a gate until reviewed ([methodology](../methodology.md#3-proposed-pilot-gates)).

## 5. Confidence scale (Proposal)

| Value | Meaning | Use in evaluation |
|---|---|---|
| `high` | Scene certain; boundaries certain to the field; agreed by the second reviewer where reviewed | Counts in gates |
| `medium` | Scene certain; one boundary uncertain by at most two fields, or not yet second-reviewed | Counts in gates; boundary uncertainty reported |
| `low` | Scene probable but not certain | Set `eligible: false`; reported separately; never counts towards a gate. The label validator does not yet enforce this (KD-2). |

If the scene itself is uncertain beyond `low`, use an unknown span instead of an episode.

## 6. Second-reviewer adjudication

The second reviewer is not yet named (DL Q-005).

**What goes to adjudication**

- [ ] Every episode or negative with `low` confidence
- [ ] Every boundary placed with help from emulator events or RAM
- [ ] Every display that looks like the live score but might not be (overlays, mode displays with scores, game start)
- [ ] Every pair of fields from different scenes that look identical
- [ ] Every unknown span with a candidate scene
- [ ] A random sample of the remaining episodes. Proposal: 10 % of positives and 10 % of negatives per capture, at least 5 of each, drawn by a recorded seed.

**Procedure (Proposal)**

1. The reviewer labels the listed items **blind** to the first labeller's decision, using the same scene definitions.
2. Compare scene IDs and boundaries. Record each disagreement as one of: different scene, boundary difference (with size in fields), eligibility difference, confidence difference.
3. Discuss and decide. Record the decision, its reason and any scene-definition change in an adjudication log kept privately with the labels.
4. Items still unresolved become unknown spans.
5. Set `reviewed_by` on the label file only when every listed item is adjudicated.
6. Report agreement counts (items reviewed, agreements, disagreements by type) in the evaluation report. Neither labeller sees detector output before labels are frozen.

**Adjudication log entry**

```text
item:          ADJ-<capture short id>-<nnn>
fields:        <start>..<end exclusive>
labeller 1:    <scene id or unknown>, boundaries, confidence
labeller 2:    <scene id or unknown>, boundaries, confidence
disagreement:  scene | boundary (n fields) | eligibility | confidence | none
decision:      <final labels>
reason:        <one or two sentences; no screen text beyond what identifies the scene>
definition change: none | <change log entry>
```

## 7. Variation keys (Proposal)

The label format leaves `variation` open. For `score.live` episodes, use these keys; use `null` for unknown.

| Key | Type | Meaning |
|---|---|---|
| `players` | integer 1–4 or null | Players in the game |
| `active_player` | integer 1–4 or null | Player whose ball is in play |
| `ball` | integer or null | Ball number shown or known |
| `score_digits` | integer or null | Digits in the active player's score |
| `footer` | `"credits"`, `"free-play"`, `"free-only"`, `"none"`, `"other"` or null | Footer class seen |
| `credit_digits` | integer or null | Digits in a credit count, if shown |
| `blinking` | boolean or null | Any part blinks during the episode |
| `overlay` | boolean or null | Any overlay was adjudicated into this episode |
| `truncated` | `"capture-start"`, `"capture-end"`, `"gap"` or null | Why the episode is incomplete; null when it is complete. Reports count these episodes as incomplete windows (Brief §3.6). |
| `notes` | string | Anything else, neutral wording |

For negatives, the label format has no `variation`; put details in the adjudication log or companion note.

## 8. Label file skeleton

Illustrative values only. The IDs and numbers below are invented and describe no real capture.

```json
{
  "schema": "wpc-labels/0.1",
  "capture_id": "example-capture-0001",
  "representation": "pinmame-dmd-txt/v1",
  "labeller": "labeller-a",
  "reviewed_by": null,
  "episodes": [
    {
      "episode_id": "ep-0001",
      "scene_id": "twilight-zone.score.live",
      "layout_id": "twilight-zone.score.live.l01",
      "entry_field": 120,
      "first_safe_field": 120,
      "last_acceptable_start_field": 120,
      "exit_field": 400,
      "confidence": "medium",
      "eligible": true,
      "variation": {"players": 1, "active_player": 1, "ball": 1, "score_digits": null, "footer": null, "credit_digits": null, "blinking": null, "overlay": false, "truncated": null, "notes": ""}
    }
  ],
  "negatives": [
    {"episode_id": "neg-0001", "actual_scene_id": "twilight-zone.bonus.count", "start_field": 400, "end_field": 520, "confusable_with": ["twilight-zone.score.live"]}
  ],
  "unknown": [
    {"start_field": 0, "end_field": 120, "note": "boot and attract not yet labelled"}
  ]
}
```

## 9. Before freezing a label file

- [ ] Every boundary satisfies the inequalities in §2.
- [ ] No two items (episodes, negatives, unknown spans) overlap.
- [ ] Every index is within the capture's field count.
- [ ] Episode IDs are unique within the file.
- [ ] Every `layout_id` is `null` or has the form `<scene_id>.l<nn>`.
- [ ] No episode has `eligible: true` with `low` confidence or a non-null `truncated`.
- [ ] `reviewed_by` is set, or the file is marked unreviewed in the split manifest.
- [ ] The companion note names the scene-definitions version, window rule, any use of emulator events or RAM, and the adjudication log.
- [ ] The file's SHA-256 is recorded in the split manifest. After that, corrections create a new version; the old one is kept.
