# Author sheet template

> **Not about the mask lists.** This belongs to a separate, unfinished line of work: detection records checked by hand. For the masks, go to [`maps/`](../maps/README.md).

Status: **template, draft 1, 2026-12-21.** One sheet per recommendation (one detection record version). The sections follow the author sheet in Brief §6. Source keys are explained in the [guides index](README.md#source-keys).

Copy this file, replace every `<...>`, and keep every "pending evidence" or "untested" marker until a linked report removes it. An empty cell means **unknown**, never "works". The sheet gives manual instructions first; native files and automatic integration come only after editor and device behaviour are proven (Brief, "Decisions to carry forward").

Example in progress: [Twilight Zone live score, draft](twilight-zone/author-sheet-score-live-DRAFT.md).

---

## `<Title>` · `<revision>` · `<scene>` · `<configuration>`

| Item | Value |
|---|---|
| Record | `<record id>` version `<n>`; supersedes `<id or none>` |
| Lifecycle state | draft / candidate / provisional / verified per target ([recipe lifecycle](../recipes/README.md)) |
| Library release | `<release id or unreleased>` |
| Sheet date | `<yyyy-mm-dd>` |

### 1. What it is for

| Item | Value |
|---|---|
| Game | `<title_id>` (catalogue name) |
| ROM | `<revision_id>`, `<romset_id>`; program chips checked by size and digest against the catalogue manifest |
| Conditions supported | `<pricing, free play, players, language, adjustments>` |
| Conditions excluded or untested | `<list>` |
| Scene | `<scene_id>`, layout `<layout_id>` |
| Intended trigger moment | `<plain description of the first safe field>` |
| Safe uses | `<for example: tint while the scene is shown>` |
| Unsafe uses | `<for example: starting a one-shot replacement animation>` |
| Known confusers | `<scene IDs>` |

### 2. Finding the moment in your own recording

1. `<how to reach the scene on the machine or emulator>`
2. `<the visible event just before the trigger moment>`
3. `<how to recognise the first safe field>`
4. `<how to recognise the exit>`

### 3. Mask

**Polarity: `#` marks dots that are included (kept). `.` marks dots that are ignored.** Whether a given editor paints included or excluded dots is stated separately in §4, from a tested build only.

Mask diagram (convention in [Appendix A](#appendix-a-blank-grid-mask-diagram-convention)):

```text
<128 × 32 grid, or "pending evidence">
```

| Notation | Value |
|---|---|
| Spans `[y, x_start, x_end_exclusive]` | `<canonical spans, or pending evidence>` |
| Rectangles `rect(x, y, w, h)` | `<list, or pending evidence>` |
| Inclusive corners | `<(x0, y0)–(x1, y1) per rectangle>` |
| Mask ID | `<stable ID derived from geometry and dimensions>` |

Drawing steps:

1. `<rectangle 1, in the author's coordinates as tested for the named editor build>`
2. `<rectangle 2 ...>`
3. Check: the preview shows exactly the `#` dots of the diagram.

These steps are the manual route and stay in the sheet even when an editor can import the mask (§4).

### 4. Tool, recording and keys

| Item | Reference replay | Editor | Original device |
|---|---|---|---|
| Tested build or firmware | `<version>` | untested | untested |
| Recording format and input path | `<representation>` | untested | untested |
| Plane selection | `<plane>` | untested | untested |
| Expected keys | `<target>`: `<keys>`, only if verified | omitted (unverified) | omitted (unverified) |
| Mask reuse | `<other records sharing this mask>` | untested | untested |

Alternatives: `<other records for the same scene, with trade-offs>`.

If a checksum for a target cannot be reproduced, this sheet gives geometry only, and the author obtains the key in their own editor (Brief §6).

If the editor cannot import a mask, the sheet keeps the drawing guide in §3 (diagram, coordinates and drawing steps), and the author draws the mask by hand (Brief §6). A drawing guide is never removed because an import route exists.

### 5. Examples to step through

| Example | What to look for | Expected result |
|---|---|---|
| Positive 1 | `<variation, for example one player, first ball>` | Trigger fires within the window |
| Positive 2 | `<a different variation>` | Trigger fires within the window |
| Most dangerous negative | `<scene and why it is similar>` | Trigger does **not** fire |

Steps:

1. Step through each example field by field in your own recording.
2. Check the preview: only the mask's dots take part.
3. Confirm that each positive gives one of the record's listed keys, and that the negative gives none of them. A record may list several keys for one layout (Brief, "Decisions to carry forward"), so the two positives need not give the same key.
4. Associate your own action. This library never supplies artwork or chooses the effect.
5. Step past the exit and confirm the effect ends or hands over as you intend.

### 6. Limitations and evidence

| Item | Value |
|---|---|
| Limitations | `<list>` |
| Sample size | `<sessions, families, positive and negative episodes, per configuration>` |
| Known failures | `<list, or none observed with sample size>` |
| Evidence | `<links to reports>` |
| Report a counterexample | [Counterexample template](contributor-workflow.md#4-counterexample-report-template) |

---

## Appendix A: blank-grid mask diagram convention

| Rule | Detail |
|---|---|
| Size | 128 columns (x 0–127) by 32 rows (y 0–31). Top-left origin, zero-based, x right, y down (Brief §5). |
| Header lines | `x hundreds`, `x tens`, `x units` give the column; `byte edges` marks `\|` at every x divisible by 8, the start of a reference-target byte |
| Row lines | `y nn` then 128 characters |
| Symbols | `#` included (kept); `.` ignored. No other symbols. |
| No content | The diagram never shows which dots are expected to be lit. It shows only which dots take part, so it cannot reproduce display content or artwork (Brief §8). |
| Point | `(x, y)` |
| Span | `[y, x_start, x_end_exclusive]` |
| Rectangle | `rect(x, y, w, h)`: inclusive corners `(x, y)`–`(x+w-1, y+h-1)`; spans `[y+i, x, x+w]` for `i` in `0 … h-1` |
| Reference target bit | Dot `(x, y)` is bit `x % 8` of byte `16*y + x//8` (`reference-binary-lsb0-crc32-v1` only; other targets untested) |
| Editor coordinates | Whether an editor shows zero-based coordinates and inclusive corners is **untested** ([interoperability experiment](interoperability-experiment.md), test E01) |

### Synthetic illustration

Invented geometry, not taken from any game: the handover's two-dot fixture (`[0, 0, 1]`, `[0, 7, 8]`), plus `rect(10, 2, 4, 2)` (spans `[2, 10, 14]`, `[3, 10, 14]`) and the dot `(127, 4)` (span `[4, 127, 128]`). Only rows 0–4 are shown.

```text
x hundreds                                                                                                     1
x tens     0         1         2         3         4         5         6         7         8         9         0         1         2
x units    01234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567
byte edges |-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------
y 00       #......#........................................................................................................................
y 01       ................................................................................................................................
y 02       ..........####..................................................................................................................
y 03       ..........####..................................................................................................................
y 04       ...............................................................................................................................#
```

### Blank grid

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
