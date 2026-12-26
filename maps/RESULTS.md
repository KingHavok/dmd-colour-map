# Test results

How the masks did in games that were not used to find them. **Tested on emulated games only.** The codes also agree with [the real programs](#checked-against-the-real-programs). All 13 lists were also loaded into both editors, and every mask came through exactly as listed. Nobody has coloured a screen with them by hand yet, or tried them on a PIN2DMD board or a real machine. What people report from editors, boards and real machines is in [`contributed/tried.json`](../contributed/README.md#what-people-report), and on the [web page](https://kinghavok.github.io/dmd-colour-map/#games).

## What goes wrong

The averages below look good. These are the main things they hide:

- **47 of the 980 screens** have only triggers that match another screen too, so your colours cannot tell the two apart. One screen, the test report prompt of Strike Master, has no trigger at all.
- **The final scores after a game** are the usual weak spot. They were caught in 82 of 133 appearances in Fish Tales, 173 of 246 in White Water, 49 of 66 in Hurricane, and in 78% to 90% in The Addams Family, Twilight Zone, Black Rose and The Party Zone (for PIN2DMD 67% in The Addams Family).
- **Two other screens are missed most.** The Getaway's millions award on a chequered background (44) was caught in 175 of 266 appearances with PIN2DMD (263 with Serum), and Twilight Zone's final countdown (132) in 23 of 37. A few others were caught in 82% to 90%: `test` in the maps has the figures for each screen.
- **The figures are for full lists.** With only the first 10 PIN2DMD masks, for a board with old firmware, and the triggers that need no mask, between 82.7% (The Getaway) and 99.5% (Strike Master) of the appearances were caught.
- **Many score triggers read the line with the credits.** On machines set up with many credits or a half one, and with other high scores, White Water drops to 81% and Hurricane to 87%.
- **The worst single version** is White Water L-2.
- **Some triggers are often wrong.** They are marked on the web page: [leave them out at first](../docs/choose-triggers.md#often-wrong-leave-them-out-at-first), except the few that their screen needs.
- **In emulation some games show a dot after the credits** that a real machine in good order does not show, and their scores were mostly recorded with it. So on a real machine some score triggers may not match, and the score may stay without your colours. Nobody has checked this yet.
- **On a real machine nothing was tested.** The masks should carry over, because the pictures come from the same program. Whether the codes do depends on how a display board reads them.

What to do about a score that stays without colours: [make one more trigger](../docs/choose-triggers.md#if-the-score-stays-without-your-colours) from a frame of your own. Why these gaps are there: [Limits](METHOD.md#limits).

## Checked against the real programs

On 2026-12-24 we put the lists into the programs themselves. The checks in this table were done by program, on the pictures of the test recordings, without the windows of the editors. No code was different.

| Program | What was compared | Result |
|---|---|---|
| **Serum player:** libserum 3.0.0 as released, on a Mac | each game's whole Serum list, picture by picture, on the test recordings of all 49 versions | 49.9 million pictures. The player always came up with a trigger that we also find for that picture, or with none where we find none |
| **Serum editor:** the code of PPUC Colorizing DMD 4.0.0 | the steps of [Try one mask](../docs/try-one-mask.md) for the volume screen of each game, up to the finished file (`.cROMc`), which the player then loaded | 13 of 13 codes the same. The coloured frame came up on the screen every time, at the start up to a tenth of a second late (in Hurricane a quarter) |
| **PIN2DMD editor** of June 2023 (3.0.0.0): its own code | every PIN2DMD mask on both bit planes of 92,913 pictures | 4.7 million codes, all the same. That includes 729 triggers whose two bit planes have different codes |
| **[Our dump reader](../docs/read-your-dump.md):** its frame numbers | two dumps of each game, in both editors | all of them fit |

**All the masks, in the windows of the editors.** Later that day the whole list of each game was opened in both editors on a Mac, saved from there and compared with ours dot by dot: 521 masks for Serum and 312 for PIN2DMD, none wrong and none missing. The masks came from test files of our own. Those for PIN2DMD are now [there to download](../docs/use-with-pin2dmd.md#load-the-ready-made-project), those for Serum are not public yet. An AI assistant did the clicking, apart from one import done by a person. The PIN2DMD projects were opened with the editor's start option `-load`, not through its menu.

**The downloads for PIN2DMD.** On 2026-12-25 each of the 13 was unpacked and opened by the editor's own code, run by program and not in the window. Another recording was added, and the project was saved and opened again. All 25 places were the same as before every time.

**Do the triggers find their screens in another game?** On 2026-12-24 and 25 we made triggers from one test recording and tried them on another one with other scores (for Twilight Zone, two runs in which a screen was also called up on purpose). We used only triggers whose code comes up in both, so one that fails completely in the other game does not show here. Of the 141 Serum triggers that could have been made for screens in both recordings of the four games below, 9 were of that kind.

- **PIN2DMD editor, in its window (Fish Tales L-5).** An AI assistant made six keyframes, and all six codes were the ones in our list. Then it pressed `Check Keyframe` on 12 chosen frames of the other recording. The right keyframe came up for 7, and none for 4 where none belonged. One was missed, a picture of the final scores for which our list has a trigger of its own.
- **Serum editor, four games.** The Fish Tales project was made and saved in the window, by the assistant, the other three by program. The editor's own code then went through the whole second recording, run by program and not in the window. Counted for each trigger is how often its screens came up. Right means that the trigger came up at least once while the screen was there. For Fish Tales a person also played the second recording once in the editor's frame tester, and the assistant read the window at 41 places: 7 of the 10 triggers were seen, each on its right screen. The other three are up for less than a second at a time and were not seen.

| Game | Triggers | Right | Wrong | Missed |
|---|---|---|---|---|
| Fish Tales L-5 | 10 | 33 | 0 | 5 |
| The Getaway L-5 | 12 | 51 | 4 | 0 |
| The Addams Family Gold LX-3 | 12 | 40 | 3 | 15 |
| Twilight Zone 9.4H | 12 | 23 | 8 | 3 |

The 15 wrong ones lasted 12 seconds together, the right ones more than 9 minutes. In 11 of them another screen was just coming in over the old one, in 4 the game showed the same kind of picture under another name. Of the 23 missed, 17 looked different and have another trigger in our list. In 5 of these cases we had made that one too, and it came up. In the remaining 6 of the 23, another frame of the project came up. Not counted are 52 changes of screen of up to a quarter of a second (3 seconds together), and 11 times when the game reported no screen (8 seconds).

**What all this does not show:** whether the steps are easy for a person to follow, how a coloured screen looks, and what a display board or a real machine does. Not tried in the windows: drawing a mask in the Serum editor, loading by menu in the PIN2DMD editor, colouring, and both exports. One of the 521 Serum masks and some of the triggers never came up in the test recordings, so their codes were not compared.

## The figures

<!-- tables: written by tools/build_site.py -->
Two figures in a column are for Serum / PIN2DMD. They are rounded, so 100.0% can still leave a rare miss.

| Game | Versions | Screens | With a trigger | Masks | For every version | Caught | Nothing else fired | Right screen |
|---|---|---|---|---|---|---|---|---|
| [The Addams Family](the-addams-family.json) | L-1, L-2, L-3, L-4, L-5, L-6, H-4, Gold H-3, Gold LA-2, Gold LA-3, Gold LX-3 | 96 | 96 / 96 | 55 / 25 | 55 / 25 | 99.6% / 99.2% | 99.5% / 99.1% | 99.7% / 99.7% |
| [Black Rose](black-rose.json) | L-1, L-3, L-4 | 85 | 85 / 85 | 33 / 25 | 33 / 25 | 99.4% / 99.4% | 99.3% / 99.3% | 98.2% / 98.2% |
| [Bram Stoker's Dracula](bram-stokers-dracula.json) | L-1 | 73 | 73 / 73 | 40 / 25 | 40 / 25 | 100.0% / 100.0% | 99.6% / 100.0% | 99.7% / 99.6% |
| [Creature from the Black Lagoon](creature-from-the-black-lagoon.json) | L-2, L-3, L-4 | 105 | 105 / 105 | 43 / 25 | 43 / 25 | 99.5% / 99.4% | 99.2% / 99.1% | 100.0% / 100.0% |
| [Doctor Who](doctor-who.json) | L-1, L-2 | 34 | 34 / 34 | 26 / 24 | 26 / 24 | 99.6% / 99.5% | 99.5% / 99.4% | 99.9% / 99.9% |
| [Fish Tales](fish-tales.json) | L-3, L-4, L-5 | 67 | 67 / 67 | 42 / 25 | 42 / 25 | 99.4% / 99.4% | 99.4% / 99.4% | 100.0% / 99.7% |
| [The Getaway: High Speed II](the-getaway-high-speed-ii.json) | L-1, L-2, L-3, L-5 | 92 | 92 / 92 | 46 / 25 | 46 / 25 | 99.3% / 98.9% | 99.2% / 98.5% | 99.6% / 99.7% |
| [Hurricane](hurricane.json) | L-2 | 65 | 65 / 65 | 47 / 25 | 47 / 25 | 98.6% / 98.5% | 98.3% / 98.3% | 100.0% / 100.0% |
| [League Champ](league-champ.json) | 1.1 | 42 | 42 / 42 | 25 / 21 | 25 / 21 | 99.8% / 99.8% | 99.8% / 99.8% | 99.8% / 99.8% |
| [The Party Zone](the-party-zone.json) | F-4, L-1, L-2, L-3 | 74 | 74 / 74 | 32 / 25 | 32 / 25 | 99.8% / 99.8% | 99.6% / 99.7% | 100.0% / 100.0% |
| [Strike Master Shuffle Alley](strike-master.json) | L-4 | 39 | 38 / 38 | 20 / 17 | 20 / 17 | 99.6% / 99.6% | 99.6% / 99.6% | 100.0% / 100.0% |
| [Twilight Zone](twilight-zone.json) | L-1, L-2, L-3, L-4, L-5, H-7, H-8, 9.2, 9.4H | 128 | 128 / 128 | 64 / 25 | 64 / 25 | 99.7% / 99.5% | 99.5% / 99.3% | 99.1% / 99.3% |
| [White Water](white-water.json) | L-2, L-3, L-4, L-5, LH-5, LH-6 | 80 | 80 / 80 | 48 / 25 | 48 / 25 | 98.2% / 98.2% | 97.7% / 97.8% | 99.9% / 99.9% |

Of the 979 / 979 screens with a trigger, 47 / 47 have only triggers that also match a different screen, and 79 / 81 more only triggers that also match a variant of the same screen: see `also_on`.

| Game | Triggers | The same in every version | Codes for some versions | Not needed elsewhere | Cannot be shared | No shared one found |
|---|---|---|---|---|---|---|
| The Addams Family | 547 / 495 | 430 / 349 | 103 / 142 | 14 / 4 | 0 / 0 | 0 / 0 |
| Black Rose | 350 / 255 | 346 / 251 | 3 / 3 | 1 / 1 | 0 / 0 | 0 / 0 |
| Creature from the Black Lagoon | 442 / 377 | 438 / 373 | 3 / 3 | 1 / 1 | 0 / 0 | 0 / 0 |
| Doctor Who | 204 / 181 | 203 / 180 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| Fish Tales | 373 / 317 | 360 / 305 | 6 / 7 | 7 / 5 | 0 / 0 | 0 / 0 |
| The Getaway: High Speed II | 491 / 377 | 478 / 366 | 11 / 10 | 2 / 1 | 0 / 0 | 0 / 0 |
| The Party Zone | 347 / 304 | 327 / 287 | 15 / 15 | 5 / 2 | 0 / 0 | 0 / 0 |
| Twilight Zone | 754 / 723 | 637 / 595 | 105 / 121 | 12 / 7 | 0 / 0 | 0 / 0 |
| White Water | 404 / 399 | 360 / 364 | 38 / 31 | 6 / 3 | 0 / 0 | 0 / 1 |

| Game | Version | Screens | With a trigger | Caught | Right screen |
|---|---|---|---|---|---|
| The Addams Family | L-1 (`taf_l1`) | 88 | 88 / 88 | 99.7% / 99.4% | 99.8% / 99.7% |
| The Addams Family | L-2 (`taf_l2`) | 88 | 88 / 88 | 99.6% / 99.4% | 99.8% / 99.8% |
| The Addams Family | L-3 (`taf_l3`) | 88 | 88 / 88 | 99.6% / 99.1% | 99.7% / 99.7% |
| The Addams Family | L-4 (`taf_l4`) | 88 | 88 / 88 | 99.6% / 99.3% | 99.7% / 99.7% |
| The Addams Family | L-5 (`taf_l5`) | 89 | 89 / 89 | 99.6% / 99.1% | 99.8% / 99.8% |
| The Addams Family | L-6 (`taf_l6`) | 89 | 89 / 89 | 99.6% / 99.4% | 99.7% / 99.7% |
| The Addams Family | H-4 (`taf_h4`) | 89 | 89 / 89 | 99.6% / 99.1% | 99.7% / 99.6% |
| The Addams Family | Gold H-3 (`tafg_h3`) | 95 | 95 / 95 | 99.3% / 99.0% | 99.8% / 99.8% |
| The Addams Family | Gold LA-2 (`tafg_la2`) | 95 | 95 / 95 | 99.6% / 99.2% | 99.7% / 99.6% |
| The Addams Family | Gold LA-3 (`tafg_la3`) | 95 | 95 / 95 | 99.6% / 99.0% | 99.6% / 99.5% |
| The Addams Family | Gold LX-3 (`tafg_lx3`) | 95 | 95 / 95 | 99.7% / 99.2% | 99.7% / 99.6% |
| Black Rose | L-1 (`br_l1`) | 85 | 85 / 85 | 99.4% / 99.4% | 98.3% / 98.3% |
| Black Rose | L-3 (`br_l3`) | 85 | 85 / 85 | 99.7% / 99.7% | 98.3% / 98.2% |
| Black Rose | L-4 (`br_l4`) | 85 | 85 / 85 | 99.1% / 99.1% | 98.2% / 98.1% |
| Bram Stoker's Dracula | L-1 (`drac_l1`) | 73 | 73 / 73 | 100.0% / 100.0% | 99.7% / 99.6% |
| Creature from the Black Lagoon | L-2 (`cftbl_l2`) | 105 | 105 / 105 | 99.7% / 99.6% | 99.9% / 99.9% |
| Creature from the Black Lagoon | L-3 (`cftbl_l3`) | 105 | 105 / 105 | 99.3% / 99.2% | 100.0% / 100.0% |
| Creature from the Black Lagoon | L-4 (`cftbl_l4`) | 105 | 105 / 105 | 99.5% / 99.3% | 100.0% / 100.0% |
| Doctor Who | L-1 (`dw_l1`) | 34 | 34 / 34 | 99.6% / 99.4% | 100.0% / 100.0% |
| Doctor Who | L-2 (`dw_l2`) | 34 | 34 / 34 | 99.7% / 99.6% | 99.9% / 99.9% |
| Fish Tales | L-3 (`ft_l3`) | 67 | 67 / 67 | 99.4% / 99.5% | 100.0% / 99.7% |
| Fish Tales | L-4 (`ft_l4`) | 67 | 67 / 67 | 99.4% / 99.3% | 100.0% / 99.7% |
| Fish Tales | L-5 (`ft_l5`) | 67 | 67 / 67 | 99.5% / 99.5% | 100.0% / 99.6% |
| The Getaway: High Speed II | L-1 (`gw_l1`) | 91 | 91 / 91 | 99.3% / 98.7% | 99.7% / 99.7% |
| The Getaway: High Speed II | L-2 (`gw_l2`) | 92 | 92 / 92 | 99.4% / 98.9% | 99.6% / 99.6% |
| The Getaway: High Speed II | L-3 (`gw_l3`) | 92 | 92 / 92 | 99.3% / 99.0% | 99.7% / 99.7% |
| The Getaway: High Speed II | L-5 (`gw_l5`) | 92 | 92 / 92 | 99.3% / 99.0% | 99.6% / 99.6% |
| Hurricane | L-2 (`hurr_l2`) | 65 | 65 / 65 | 98.6% / 98.5% | 100.0% / 100.0% |
| League Champ | 1.1 (`lc_11`) | 42 | 42 / 42 | 99.8% / 99.8% | 99.8% / 99.8% |
| The Party Zone | F-4 (`pz_f4`) | 74 | 74 / 74 | 99.8% / 99.8% | 100.0% / 100.0% |
| The Party Zone | L-1 (`pz_l1`) | 72 | 72 / 72 | 99.8% / 99.8% | 100.0% / 100.0% |
| The Party Zone | L-2 (`pz_l2`) | 73 | 73 / 73 | 99.8% / 99.8% | 100.0% / 100.0% |
| The Party Zone | L-3 (`pz_l3`) | 74 | 74 / 74 | 99.8% / 99.8% | 100.0% / 100.0% |
| Strike Master Shuffle Alley | L-4 (`strik_l4`) | 39 | 38 / 38 | 99.6% / 99.6% | 100.0% / 100.0% |
| Twilight Zone | L-1 (`tz_l1`) | 127 | 127 / 127 | 99.8% / 99.8% | 99.1% / 99.3% |
| Twilight Zone | L-2 (`tz_l2`) | 127 | 127 / 127 | 99.6% / 99.6% | 99.2% / 99.4% |
| Twilight Zone | L-3 (`tz_l3`) | 127 | 127 / 127 | 99.7% / 99.7% | 99.0% / 99.2% |
| Twilight Zone | L-4 (`tz_l4`) | 127 | 127 / 127 | 99.8% / 99.8% | 99.0% / 99.3% |
| Twilight Zone | L-5 (`tz_l5`) | 128 | 128 / 128 | 99.8% / 99.5% | 99.2% / 99.3% |
| Twilight Zone | H-7 (`tz_h7`) | 127 | 127 / 127 | 99.2% / 98.6% | 99.2% / 99.2% |
| Twilight Zone | H-8 (`tz_h8`) | 128 | 128 / 128 | 99.6% / 99.2% | 99.2% / 99.3% |
| Twilight Zone | 9.2 (`tz_92`) | 127 | 127 / 127 | 99.7% / 99.4% | 99.2% / 99.3% |
| Twilight Zone | 9.4H (`tz_94h`) | 125 | 125 / 125 | 100.0% / 99.9% | 98.8% / 99.1% |
| White Water | L-2 (`ww_l2`) | 79 | 79 / 79 | 97.3% / 97.3% | 99.9% / 99.9% |
| White Water | L-3 (`ww_l3`) | 78 | 78 / 78 | 97.5% / 97.5% | 99.8% / 99.9% |
| White Water | L-4 (`ww_l4`) | 78 | 78 / 78 | 97.7% / 97.8% | 99.8% / 99.9% |
| White Water | L-5 (`ww_l5`) | 78 | 78 / 78 | 97.5% / 97.5% | 99.8% / 99.9% |
| White Water | LH-5 (`ww_lh5`) | 79 | 79 / 79 | 99.9% / 99.8% | 100.0% / 100.0% |
| White Water | LH-6 (`ww_lh6`) | 79 | 79 / 79 | 99.9% / 99.9% | 100.0% / 99.9% |

| Game | Frame masks | Frames known, whole frames | Frames known, with the mask |
|---|---|---|---|
| The Addams Family | 39 | 80% | 96% |
| Black Rose | 19 | 81% | 95% |
| Bram Stoker's Dracula | 27 | 70% | 96% |
| Creature from the Black Lagoon | 27 | 87% | 98% |
| Doctor Who | 14 | 69% | 95% |
| Fish Tales | 17 | 80% | 98% |
| The Getaway: High Speed II | 24 | 87% | 98% |
| Hurricane | 17 | 78% | 94% |
| League Champ | 7 | 88% | 97% |
| The Party Zone | 21 | 83% | 96% |
| Strike Master Shuffle Alley | 6 | 89% | 97% |
| Twilight Zone | 37 | 78% | 90% |
| White Water | 19 | 86% | 97% |

Seen for 0.4 s or more only in the test recordings, so not in the map: The Addams Family number 229; Black Rose number 89, 90; Doctor Who number 58, 132; Fish Tales number 76; League Champ number 11; The Party Zone number 20; Strike Master Shuffle Alley number 10, 11; White Water number 19.
<!-- end of tables -->

The test recordings are other games, not used to find the masks and scored after the rules were frozen. Six of the games had been tested once before with a shared list, which had fewer triggers. The search was changed after that, so they were tested again on new recordings (see D-033 in the [decision log](../docs/decision-log.md)). They are games played with random button and switch presses, some on machines with free play, many credits or other high scores and some ending with typed initials, games left alone, runs through the status pages (not for League Champ and Strike Master) and the operator menus, and runs in which screens are called up on purpose, one after another. Most appearances of rare screens come from the last kind, so they may look different in play. All recordings of a version begin with the same start-up, which counts once. A screen that came up three times or more in play, in one version, is scored there by play alone, so its appearances in runs that call it up are not counted. An appearance that begins in the shared start-up counts if the recording goes its own way within 1.6 seconds.

- **Caught:** share of screen appearances lasting 0.4 s or more in which a trigger listed for that screen fired at least once.
- **Nothing else fired:** the same, but only where no trigger of another screen fired for 0.1 s or more. Not counted against it: triggers of screens that share the picture, triggers of screens this one is drawn over, the old screen's triggers in the first 1.5 seconds, and a match that ends within 0.2 seconds of the change of screen.
- **Right screen:** when a trigger fired, how much of that time a screen it belongs to was up. The same moments around a change of screen are left out, and so is time when the game has no screen number set. Common screens weigh the most.
- **Left out of both:** time when another number shows a whole picture that belongs to the trigger's own screen, because no mask can tell those apart. The map lists it in `same_on`. Only pictures that came up in the search can be recognised this way, so the same score display with new digits still counts as wrong. The operator menu's number is set before the menu is drawn: until the old picture goes, that time counts for no screen.
- **For every version:** how many of the masks serve every version that has their screens.
- **Codes for some versions:** triggers for some versions only, because the others showed something else there. They use the shared masks, which catch the screen in the other versions with other codes, so they take no extra place. The difference can also be a setting, such as free play, so make those you have a frame for, whatever version they name.
- **Not needed elsewhere:** triggers for some versions only, because shared ones already catch at least 95% of the screen in the others.
- **Cannot be shared:** triggers for some versions only, where it is proven that no mask could do the whole job for all of them. **No shared one found:** the same without a proof.
- **Frame masks:** how many different ones the screens use, if you colour frame by frame. They take up places in the same list as the trigger masks, with [one exception in PIN2DMD](../docs/use-with-pin2dmd.md#frame-by-frame).
- **Frames known:** when a screen appears in a test recording, how much of its time shows a frame already met during the search. Left out are the first 0.2 seconds, frames with fewer than 20 lit dots, and more than 2 seconds of one picture per recording on average. Time in which the screen was called up on purpose counts a quarter if it is also reached by playing. This is averaged over screens and versions, so rare screens count as much as common ones.
