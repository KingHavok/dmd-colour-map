# What is in a map

For developers of colourising tools, and for anyone who reads the files with a program.

- **Where:** one JSON file per game. The index lists them all: https://kinghavok.github.io/dmd-colour-map/games.json. The files are at `https://kinghavok.github.io/dmd-colour-map/maps/GAME.json`, and here in [`maps/`](README.md). They can be fetched from a web page of another site too.
- **Version:** `format` is `wpc-mask-map/2`. The number goes up when a field changes its meaning or goes away. New fields can come without that, so skip those you do not know. Changes to the masks themselves are in [`CHANGES.md`](CHANGES.md).
- **Licence:** `license` in each file. Keep that text if you pass a list on. [`LICENSING.md`](../LICENSING.md) says what it means for a program that ships them. The example program below is under [MIT](../LICENSE-CODE), so you may copy it.
- **Tested** on emulated games only. What people report from real use is in [`contributed/tried.json`](../contributed/README.md#what-people-report).

## In short

```json
{"format": "wpc-mask-map/2", "game": "...", "versions": [{"set": "tz_l5", "revision": "L-5"}],
 "masks": [{"id": "M01", "for": ["serum", "pin2dmd"], "keep": [[53, 0, 75, 9]]}],
 "screens": [{"number": 101, "name": "...", "triggers": [
   {"mask": "M01", "for": ["serum"], "codes": {"serum": "1BDD1DE3", "serum_shape": "0C92C9DE"}, "right": 100.0}]}]}
```

A trigger means: when the dots in `keep` of its mask give this code, this screen is up. `"mask": null` compares the whole picture. Several triggers can stand for one screen, and `only_in` names the versions of a trigger that does not work in all of them.

`PYTHONPATH=src python3 -m wpcmask map list maps/GAME.json --version L-5 --tool pin2dmd --json` turns a map into a plain work list for one version: masks in order, then the codes and screens of each.

## Check your code against ours

An invented picture, one mask, all four kinds of code. This program needs nothing from the project:

```python
import zlib
WIDTH, HEIGHT = 128, 32
level = lambda x, y: (x // 4 + y) % 4                            # the test picture: brightness 0 to 3
box = (3, 12, 27, 23)                                            # the mask: left, top, right, bottom
inside = lambda x, y: box[0] <= x < box[2] and box[1] <= y < box[3]
dots = [(x, y) for y in range(HEIGHT) for x in range(WIDTH)]     # row by row from the top left

def serum(shape=False):
    kept = [level(x, y) for x, y in dots if inside(x, y)]        # one byte per compared dot, the others left out
    return zlib.crc32(bytes(min(v, 1) if shape else v for v in kept))

def pin2dmd(plane):
    packed = bytearray(WIDTH * HEIGHT // 8)                      # the whole plane, hidden dots 0, leftmost dot in the lowest bit
    for x, y in dots:
        if inside(x, y) and level(x, y) >> plane & 1:
            packed[(y * WIDTH + x) // 8] |= 1 << x % 8
    return zlib.crc32(bytes(packed))

print("serum %08X  serum_shape %08X  plane0 %08X  plane1 %08X" % (serum(), serum(True), pin2dmd(0), pin2dmd(1)))
```

It prints:

```text
serum ECE79CFC  serum_shape F40EE6FB  plane0 668D6406  plane1 8A7C96EC
```

CRC-32 is the usual one, as in zip files. `serum` follows libserum at commit `37e43f13`, and `plane0` and `plane1` follow dmd-extensions at `ee10a3e5`, both read on 2026-12-22. That is what their source code says, and the programs do it: [we compared the codes](RESULTS.md#checked-against-the-real-programs) with the released libserum 3.0.0 and the PIN2DMD editor of June 2023, and none was different. There is one more sign for PIN2DMD: a picture in the editor's handbook (chapter 4) shows a frame with the codes `7770C6C6` and `D0B5832F`, and worked out this way from the dots in it, `plane0` and `plane1` are just those. That was a whole picture without a mask. No code from our lists was compared with a display board yet. If yours gives something else for this picture, [tell us](https://github.com/KingHavok/dmd-colour-map/issues): that would be the most useful report of all.

A plane that is empty inside the mask always gives `B2AA7578` for PIN2DMD. It matches almost everything, so no map lists it.

## Every field

Positions are `[left, top, right, bottom]` in dots from the top left corner. Right and bottom are not included, so `[0, 0, 128, 32]` is the whole display.

| Field | Meaning |
|---|---|
| `license` | The licence, and the line to put in the build notes of a colourisation that uses the masks. |
| `basis` | How the map was made, and on how many recordings and different pictures it rests. |
| `versions` | The versions covered. `set` is the ROM set, used to name a version in the rest of the map. |
| `masks[].keep` | The dots to compare. The PIN2DMD editor's `D-Mask` marks these. A Serum comparison mask marks all the others. The PIN2DMD editor shows the code beside each bit plane, so you can check it against the one listed. |
| `masks[].dots` | How many dots that is. |
| `masks[].for` | The lists the mask is in: `serum`, `pin2dmd` or both. |
| `masks[].screens` | The screens it recognises, with all its triggers made. |
| `masks[].only_in` | Only on a mask that does not serve every version that has its screens: for each tool, the versions it does serve. |
| `masks[].covered_so_far` | During the search, for each tool: the share of each screen's pictures that the triggers listed for this mask, the masks before it and whole pictures catch together, averaged over all screens and versions. Some screens count more than once: see `weights` in `settings.json`; the numbers in `sequences` count three times. It is not a test result. |
| `screens[].number` | The game's own number for the screen effect, the same in every version. Four exceptions: Dracula's numbers from 100 up are this project's, because the game puts those scenes under one number. So are Hurricane's 100, a page that several of its screens show in turn, and The Party Zone's 100 to 102, pages that no trigger of the screens they appear under would cover (`pages` in `settings.json`). And Twilight Zone 9.4H's own numbers were changed to those of the other versions (`numbers` in `settings.json`). |
| `screens[].kind`, `note` | The group the page sorts by, and a remark. |
| `screens[].seen` | `played`: reached by playing. `forced`: seen for 0.4 s or more only when called up on purpose, so it may be rare, unused or look different in play. |
| `screens[].recorded` | Only if fewer than three recordings of the search showed the screen for 0.4 s or more: how many. A look has to be seen in two, so a screen seen in one has none of its own, unless it is part of the start-up, which every recording shows. |
| `screens[].shown_in` | Only if the screen was not seen in every version: where it was. It may be missing in the others, or just rare. |
| `triggers[].for` | The tools the row is for. Where a mask and picture do differently in the two, each has a row of its own, so every figure in a row holds for the tools it names. |
| `triggers[].codes` | `serum` and `serum_shape`: CRC-32 over the kept dots, as libserum does. `plane0` (the low bit of the level) and `plane1` (the high bit): CRC-32 over one masked bit plane, as dmd-extensions does for `.pal` and `.vni` files. PIN2DMD compares a code with every mask of the project, so a plane code is given only if hardly any picture of another screen has it through any mask of the list. |
| `triggers[].time`, `appearances` | During the search: the share of the screen's time in which this trigger matched, and the share of its appearances in which, within the first 1.6 seconds, a matching picture was up for 0.1 s or two shorter ones were seen. A trigger that only flashes by has a low `appearances`, even if it fires every time. In both, what a screen showed only when called up on purpose counts a quarter if it is also reached by playing. |
| `triggers[].nearest` | The fewest dots by which another screen differs through this mask, compared in four levels. Screens that match exactly are not counted here: they are in `also_on` and `elsewhere`, so look at `right` first. Then higher is safer. A single bit plane sees less, so for PIN2DMD it can be fewer. |
| `triggers[].also_on` | Other screens that look the same through this mask, such as variants of the score, or the attract sequence for a title page. This trigger cannot tell them apart. The rest of the picture may differ. A screen that showed this look for less than 0.4 s in all is not named, but the test still counts it as one of the trigger's own. That can only matter in the first 1.5 seconds after such a screen and the last 0.2 before it. |
| `triggers[].also_in` | Only if another screen shows the same picture in some versions but not in all that have it: the versions in which it was seen to during the search. In the others it counts as a wrong screen, though they may only not have shown it. |
| `triggers[].only_in` | Only on a trigger that does not work in every version that shows the screen: the versions it works in. It works in a version if it catches at least a tenth as much of the screen there as in the version where it does best. |
| `triggers[].why` | Why it does not work in the other versions that show the screen. `apart`: it cannot, because no mask as safe that catches 5% or more of the screen in another version does more than 5% of this trigger's job. As safe means that it matches no further screen. `partly`: such a mask would catch less than three quarters of what this one does, whatever its shape. `not found`: a shared mask is not ruled out, but the search found none. `codes`: the shared masks catch the screen in the other versions too, with other codes, because something else was seen there. `extra`: the other versions do not need it, because shared triggers catch at least 95% of the screen there. With several versions missing, it gives the first of these that holds for any of them. |
| `triggers[].could_share` | The proof behind `apart` and `partly`: a safe mask that also catches at least 5% of the screen in the missing version can catch no more than this share of what this trigger catches, whatever its shape. With several versions missing it is that of the hardest one. Counted as safe is a mask that matches other screens for no more than 0.1 s, or 0.2% of this screen's time (more if the list allows more there), and no single one, unless it is drawn over this one, for more than a fifth of its time, and that leaves 20 lit dots or more to compare. For PIN2DMD it is worked out for a single bit plane, with 10. Where the screen has many pictures, they are compared at 400 moments spread over its time, so take it as give or take a few points. |
| `triggers[].uncaught` | The share of the screen in a missing version that no trigger shared with it catches, for the version where that is highest. |
| `triggers[].fired` | Test result, all versions together: in how many appearances of this screen, or of those in `also_on`, it fired. If the trigger also belongs to a number that has no entry in the map (`summary.missing`), the appearances of that number count as well. |
| `triggers[].right`, `elsewhere` | Test result: share of its firing time on this screen or those in `also_on`, and the seconds on any others, from 0.1 s. The share is that of all versions together, or of the worst single version in which it fired for a second or more, whichever is lower. `null` if it fired for less than 0.1 s in all at times that count. The test compares the dots themselves. An editor or a board compares checksums, and two different pictures can have the same one by chance, for a frame here and there. |
| `triggers[].right_shape`, `elsewhere_shape` | The same for the `serum_shape` code, if its share differs. Triggers of one mask with the same `serum_shape` code are one trigger in shape mode, so there the `also_on` lists of all of them count together. |
| `triggers[].same_on` | Seconds in the test in which another number showed a whole picture that belongs to this trigger's own screen: it was up there for at least a twentieth of its time during the search, all versions together, not counting time in which it was only left over from the screen before. Your colours come up there too. It counts neither for nor against `right`. |
| `triggers[].search_same_on` | The same for the recordings of the search, for screens that neither `same_on` nor `also_on` names. |
| `triggers[].search_right`, `search_elsewhere` | The same as `right` and `elsewhere` for the recordings of the search, if the share was below 98 there or the trigger matched for more than 5% of the time of a screen it is not listed for. Every picture is known in those, so more is left out as the same whole picture than in the test. Look at these above all where the test hardly met the trigger. The web page calls a trigger often wrong if `right` or `search_right` is below 90, unless every other screen it fired on for a second or more has this one in `also_shows`. |
| `triggers[].fills` | Screens the trigger is not listed for, although it matched for more than half of all their time in the recordings of the search. A screen in `also_on` is never named here, even if the trigger takes it over in a version that `also_in` does not name. It goes by the four-level and bit plane codes, not by `serum_shape`. Unlike `elsewhere`, this counts the first moments of a screen, in which the picture before may still be up. Most are up for a second or so. Give them a trigger of their own, or they keep the colours of this one. |
| `also_shows` | Screens whose picture is often up under this number, because this one is drawn over them. Use their masks for that part. |
| `also_shows_in` | Only if that is not so in every version that shows the screen: the versions in which it is. |
| `not_unique` | For a screen without a trigger: the best area, and the screens it is shared with. |
| `frame_mask.hide` | The dots to ignore when comparing whole frames. |
| `frame_mask.repeats`, `repeats_without` | During the search: the share of the screen's time whose frames occur in more than one recording, with and without the mask. |
| `frame_mask.test`, `test_without` | Frames known in the test recordings, with and without the mask. |
| `frame_mask.right`, `also_on` | How much of the time that such a frame matched in the test recordings this screen or a variant of it was up, and the other screens that match for 2% of that time or more, six at most, not counting variants. Runs that call up screens count in full here. |
| `frame_mask.right_pin2dmd`, `also_on_pin2dmd` | The same for PIN2DMD, only where it differs or the bit plane matters. It is worked out with the better bit plane of each frame, chosen in the test itself, and counts matches through every PIN2DMD mask of the map. It uses the bit planes of the picture. A machine that sends three different pages for a picture may show others, so it can be some points lower on a board. |
| `frame_mask.plane`, `right_wrong_plane` | Only if it matters which bit plane a PIN2DMD trigger for a frame is made from: `low` or `high` if that one is as good for every frame, `each` if it depends on the frame. Then the share that is left with the worse plane of each frame. |
| `test` | `appearances` in the test recordings. For `serum`, `pin2dmd` and `shape`: how many were caught, and how many while nothing else fired. `time`: for each tool, the share of the screen's time in which one of its triggers matched. If it is much lower than the share of appearances, the screen runs through pages that have no trigger. `delay_ms`: how long until the first Serum trigger matched, in the middle case. `versions`: per version the appearances, then those caught with the Serum and the PIN2DMD list. |
| `summary` | The figures of the tables in [`RESULTS.md`](RESULTS.md), for the whole map, each list and each version. `shape` is the same for the `serum_shape` codes. `alone` is the column "Nothing else fired". `triggers` counts rows: one listed for two screens counts twice, and a PIN2DMD one with two different codes once, though it takes two keyframes. `sharing` and `sharing_variants`: screens whose every trigger also matches a different screen, or a variant of the same one. `reliable`: screens with a trigger that was right at least 95% of the time. `untested`: screens whose triggers never fired in the test at times that count. `whole`: triggers without a mask. `shared_masks`: masks that serve every version that has their screens. `first_ten`, `first_ten_caught`: screens with a PIN2DMD trigger if only the first ten masks are used, and the share of the test appearances those catch. `in_every_version`: triggers without `only_in`. `in_some_versions`: the others, by `why`. `missing`: numbers seen for 0.4 s or more only in the test recordings. |

A percentage is `null` where nothing was tested.

Screen names were given by looking at the pictures. `unsure` marks a guess. Corrections are welcome in [`names/`](names/): change the name there, then run `python3 tools/build_site.py`.
