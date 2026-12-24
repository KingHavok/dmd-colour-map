# Mask maps

One map per game, shared by all its production versions. A map lists every screen seen while making it, the masks that recognise it, and what to hide when colouring it frame by frame. Browse them [online](https://kinghavok.github.io/dmd-colour-map/), or offline: [download the project](../README.md) and open `site/index.html` from the unpacked folder in a web browser.

**Words used here.** Serum colours the display in software, PIN2DMD on a display board or in software. A dump is a text recording of the display, and a frame is one picture in it. A trigger is a frame, mostly with a mask: when the game shows the same dots under the mask, your colours come up. (The `Trigger ID` in the Serum editors is something else, a number for PuP packs: do not enter codes there.) A bit plane is one of the two on/off pictures that make up the four brightness levels.

**Found and tested automatically on emulated games.** No map has been tried in an editor, on a PIN2DMD board or on a real machine yet.

- **Safe:** a mask that another screen was seen to match for more than a moment, in any version, is dropped, unless that screen shows the same thing there (`also_on` names it) or this one would else have little or nothing (step 3 [below](#how-they-are-made)). In the test games some triggers still matched a wrong screen, and `right` says how often. Where it is below 90, in the test or in the recordings searched, the page shows a warning, unless the other screen is one that `also_shows` this one.
- **Shared:** one list of masks serves every version. The more versions a mask works in, the more it counts when the list is made. Where a version draws a screen differently, the same masks catch it there with a code of its own. A mask for some versions only is listed only if it is proven that it cannot be shared, if the other versions do not need it, or if a version would otherwise lose a quarter of a screen or more. Such a mask is marked with `only_in`, and its triggers say why. At present no list has one: every mask serves all versions that have its screens.
- **For another version of the game:** triggers without `only_in` work in every version that shows the screen, so your colours come up there too. For a screen whose trigger has `only_in`, also make the trigger that names the other version, with a frame from a dump of that version. It mostly uses the same masks. The table per version shows how much is caught in each.
- **For software and hardware:** each map has a list for Serum (64 masks at most) and one for PIN2DMD (25 at most, the number its editor holds). All versions of a game fit in one list, and the PIN2DMD masks come first. Serum uses them too, except for any that only PIN2DMD needs.
- **For new artwork too:** a trigger says which screen is up, whatever you show then: the original in colour or a picture of your own. A live value such as a score still has to come from the original picture. Playing your own graphics from a trigger was not tried here.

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
- **Frame masks:** how many different ones the screens use, if you colour frame by frame. They take up places in the same list as the trigger masks, with one exception in PIN2DMD (step 5 below).
- **Frames known:** when a screen appears in a test recording, how much of its time shows a frame already met during the search. Left out are the first 0.2 seconds, frames with fewer than 20 lit dots, and more than 2 seconds of one picture per recording on average. Time in which the screen was called up on purpose counts a quarter if it is also reached by playing. This is averaged over screens and versions, so rare screens count as much as common ones.

## Use a map

1. **Pick the list for your tool.** Start a project from a [dump](#read-your-own-dump). `for` names the tools that a mask or trigger is for. Draw the masks in the order listed. If you also want frame masks, read step 5 first: you may have to leave out some of these. The editors count masks from 0, so `M01` is mask 0. In Serum a mask marks the dots to ignore: draw the `keep` rectangles, then invert the mask. In the PIN2DMD editor the mask (`D-Mask`) marks the dots to compare: remove everything with the first colour, then draw the rectangles with the second. Finish a mask before its first trigger, which locks it. That editor holds 25 masks. Old firmware may take only 10 (version 2.20 of 2016 did). If triggers with masks after the tenth never fire on your board, update it or use only the first 10: `first_ten` in the `summary` says how many screens then have a trigger. A trigger without a mask (`"mask": null`) compares the whole picture and takes no place.
2. **Make the triggers.** A trigger is a frame that shows the screen, used with the mask listed. The PIN2DMD editor calls it a keyframe. Your editor works out the code.
   - [`map read`](#read-your-own-dump) lists in which frame of your dump each code first matches. That frame may show another screen, mostly one that the row names, so look at it before you use it.
   - Serum: leave shape mode off. `serum_shape` is the code with it on, where every lit dot counts the same. If a trigger has none, shape mode could match other screens too.
     A Serum frame has one mask only: if two codes first match in the same frame, take another frame for one of them. If your dump has no other frame for either, make just one of the two: it is enough for that picture.
   - PIN2DMD: the editor shows a code for each bit plane, the low one first. Tick the one that shows the listed code, even if the map gives that code for the other plane: a picture that fades in or flashes can show the same dots there first. If two different codes are listed, make a trigger for each, because they may show in different frames: `time` and `appearances` count both codes together, `fired` and `right` are those of the worse one. If both are the same, one is enough. Never use a plane that is empty inside the mask (code `B2AA7578`): it matches almost everything.
   - Screens that list the same mask and code share one trigger and its colours: make it once. The PIN2DMD editor takes a code only once, whatever the mask.
   - Make the triggers with a high `fired` first. One that fired in less than a tenth of its screen's `appearances` is for something rare, so leave it for last. That can be a setting or value, such as one number of credits, or one of the many pictures that some screens show, such as Doctor Who's 31.
   - Leave out the triggers that the page calls often wrong, at least at first. Those are the ones right for less than 90% of the time, by `right` or `search_right`, unless the other screens in `elsewhere` and `search_elsewhere` are ones that `also_shows` this one. Two screens look the same there for a moment. The other triggers of the screen catch nearly as many of its appearances: without all of these, but for the screens named next, the share of appearances caught falls by less than 0.1 points in every game. Seven screens need theirs. The Getaway's 1 is caught in 97% of its appearances with them and 43% without (for PIN2DMD 96% and 67%), and Black Rose's 47 in 100% and 30% (Serum only). The Addams Family's 62 is matched for 90% of its time with it and for 3% without (for PIN2DMD 92% and 5%), and its 12 and 23 lose about a sixth of their time without theirs, 23 nearly half in L-2. Black Rose's 79 has no other, and nor has Twilight Zone's 132 in PIN2DMD. Make those, and choose colours that also suit the screens in `elsewhere`. Of the screens whose often wrong triggers you leave out, two are then matched for much less of their time: Creature's 36 for 73% instead of 91% (for PIN2DMD 75% instead of 93%), and White Water's 11 for 79% instead of 99% (Serum only).
   - If the score stays without your colours in some games, take a frame of it from a dump of such a game and make one more trigger, with a mask that the map lists for the score. That takes no further mask. Some of the dots that the mask compares must be lit in that frame: if all of them are dark, the trigger matches many other screens. If scores are still missed, try another of the masks listed for the score. It happens mostly with an unusual number of credits or a half credit (see [Limits](#limits)). In the test recordings of five games, the best such trigger, made from the first score display that the Serum list missed in a recording, would have caught about three quarters of all those missed in it.
   - If a code is not in your dump, the screen is rare, or it belongs to another version or setting (`only_in`). Play more, or add a dump of that version.
3. **Colour them.** `test.time` says for how much of a screen's time a trigger matches: where it is low, colour the rest frame by frame. A display that is completely dark counts as not caught, because no mask can tell it, so a screen that flashes can stay near 55% with nothing missing. In Serum, keep one dark frame without a mask in the project, or the last coloured frame stays up through the dark half of the flash.
   - In Serum a trigger is a whole coloured frame, shown for every picture that its mask matches. So mark everything outside the compared dots that can change as dynamic, or an old score stays on screen. When all triggers are made, and before you colour other frames, select the trigger frames, tick `Keep selected` and delete the frames that are the same as the selected ones. Otherwise uncoloured copies come up instead. Without the tick, one trigger can delete another. When nothing matches, the last coloured frame stays up.
   - In PIN2DMD, use ColorMask for screens that change: it keeps the live picture. A scene of one frame keeps its colours until the next trigger or until its Delay runs out, so enter a Delay longer than the screen is up. A trigger that only switches the palette keeps its colours until the next one, unless you give it a duration.
4. **Frame by frame.** Use the screen's `frame_mask`. It hides only what changes from game to game, such as scores and timers, so that one coloured frame serves every game. Its `hide` rectangles are the dots to ignore, the reverse of `keep`: in Serum draw them and do not invert the mask, in the PIN2DMD editor remove only these with the first colour. The mask only decides when your frame is used, so in Serum mark the hidden area as dynamic too. Where nothing is hidden and `also_on` names other screens, one coloured frame serves them all. If `right` is below 90, some of its frames also match other screens. Those are mostly moments when both show the same picture or an almost empty one: leave them out, or colour them so that they suit both. PIN2DMD compares one bit plane of the frame, so for it `right_pin2dmd` counts, where given. A screen that only `also_on_pin2dmd` names shows a different picture that has one bit plane in common with yours, so your colours would be wrong there: leave those frames out. If there is a `plane`, make the trigger from that bit plane, `low` or `high`. `each` means that it depends on the frame: take the one whose code does not come up on another screen, and check it in a second dump. Whatever it says, never use a plane that is empty in that frame (code `B2AA7578`): it would match almost any screen. If `test` is below `test_without`, compare the whole frame instead.
5. **Mind the limit.** Trigger masks and frame masks share one list: 64 in the Serum editors, 25 in PIN2DMD's. Together they are often more, so draw frame masks only for the screens you colour that way. If the trigger masks alone fill the list, as they do for PIN2DMD in most games, leave out one from its end, with its triggers, for each frame mask you want: the last five add little (those before them can add more), but in The Getaway keep M22, without which 94% of the screen appearances are caught, not 99%. Decide that before you draw them. In PIN2DMD there is another way: a scene in `ColorMask Layered` mode has masks of its own, which take no place in this list. They work only while that scene is running, so it still needs a trigger from the list to start it.
6. **Check in the editor.** Take a dump of another game and see that your triggers come up on the screens they are meant for and nowhere else. For PIN2DMD, save the project, load the dump as another recording and press `Check Keyframe`: it names the trigger of the frame shown. Close without saving, because the button also ties the trigger to that frame. For Serum, load it in the frame tester (`Frame test Ingame` in ColorizingDMD, View > Frame Tester in the PPUC editor), which names the frame that came up. Do not add it to the project. ColorizingDMD's tester needs a VPinMAME folder with `serum64.dll` and saves your project into its `altcolor` folder, over a colourisation of the same ROM.
7. **Give credit.** Put this line in the build notes of your colourisation: the release post or download page, or the message you send it with. As far as our masks go, you may sell and lock your pack: [`LICENSING.md`](../LICENSING.md) has the details.

   > Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

These steps follow the source code and handbooks of the editors. They have not been tried in one yet.

## Read your own dump

You need Python 3.8 or newer, the whole project ([download it](../README.md) and unpack it) and a text dump of the display. PinMAME writes one:

- **PinMAME on its own:** start it with `-dmd_dump_dir FOLDER` (recent builds, and the folder must exist), or make a folder called `DmdDump` where you start it and press F6 in the game.
- **VPinMAME:** make a folder called `DmdDump` beside its DLL. It writes there while both its own display window and an external display (`dmddevice.dll`) are switched on.

The file is named after the ROM set. With `-dmd_dump_dir` the next run of that version replaces it. With the other two ways the next run is added to its end. So move or rename it after each run.

This is from PinMAME's source code, not tried with every build. The PIN2DMD editor loads a dump only as `.txt.gz`: compress it with gzip. `map read` takes both. Open a terminal in the top folder of this project. On a Mac or Linux:

```sh
PYTHONPATH=src python3 -m wpcmask map read maps/the-addams-family.json my_dump.txt --triggers
```

In the Windows command prompt:

```bat
set PYTHONPATH=src
python -m wpcmask map read maps/the-addams-family.json my_dump.txt --triggers
```

In PowerShell, which Windows 11 opens as its terminal, the first line is different:

```powershell
$env:PYTHONPATH = "src"
python -m wpcmask map read maps/the-addams-family.json my_dump.txt --triggers
```

Add `--tool pin2dmd` for the PIN2DMD list. With `--triggers` there is a line per code that matched: when it first did and for how long in all, in seconds, how many different frames it matched, the first of them and the one shown longest, then the mask, the code, and the screen's number and name. A code listed for two screens has a line for each. Frames are numbered from 0 as in the tool's editor, by its source code: the Serum editors leave out repeats, the PIN2DMD editor counts every frame. In Serum the numbers hold until you delete a frame, if every filter box was off when you loaded the dump. (The PPUC editor has one on when you add a dump to a project. With it off, delete the uncoloured copies again afterwards.) If you added dumps, join the text files in that order and read the joined file. For PIN2DMD read each dump by itself: its frames and times start at 0 in each. The seconds that `map read` prints are those written in the dump, so they are higher if you began it with F6 during a game: go by the frame number. Without `--triggers`, each line is a stretch of the dump: when it starts, how long it lasts, and the screen that was up. Screens that share a picture cannot be told apart, so the line names the likeliest and then the others.

## What is in a map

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
| `triggers[].fired` | Test result: in how many appearances of this screen, or of those in `also_on`, it fired. If the trigger also belongs to a number that has no entry in the map (`summary.missing`), the appearances of that number count as well. |
| `triggers[].right`, `elsewhere` | Test result: share of its firing time on this screen or those in `also_on`, and the seconds on any others, from 0.1 s. The share is that of all versions together, or of the worst single version in which it fired for a second or more, whichever is lower. `null` if it fired for less than 0.1 s in all at times that count. The test compares the dots themselves. An editor or a board compares checksums, and two different pictures can have the same one by chance, for a frame here and there. |
| `triggers[].right_shape`, `elsewhere_shape` | The same for the `serum_shape` code, if its share differs. Triggers of one mask with the same `serum_shape` code are one trigger in shape mode, so there the `also_on` lists of all of them count together. |
| `triggers[].same_on` | Seconds in the test in which another number showed a whole picture that belongs to this trigger's own screen: it was up there for at least a twentieth of its time during the search, all versions together, not counting time in which it was only left over from the screen before. Your colours come up there too. It counts neither for nor against `right`. |
| `triggers[].search_same_on` | The same for the recordings of the search, for screens that neither `same_on` nor `also_on` names. |
| `triggers[].search_right`, `search_elsewhere` | The same as `right` and `elsewhere` for the recordings of the search, if the share was below 98 there or the trigger matched for more than 5% of the time of a screen it is not listed for. Every picture is known in those, so more is left out as the same whole picture than in the test. Look at these above all where the test hardly met the trigger. |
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
| `summary` | The figures of the tables above, for the whole map, each list and each version. `shape` is the same for the `serum_shape` codes. `alone` is the column "Nothing else fired". `triggers` counts rows: one listed for two screens counts twice, and a PIN2DMD one with two different codes once, though it takes two keyframes. `sharing` and `sharing_variants`: screens whose every trigger also matches a different screen, or a variant of the same one. `reliable`: screens with a trigger that was right at least 95% of the time. `untested`: screens whose triggers never fired in the test at times that count. `whole`: triggers without a mask. `shared_masks`: masks that serve every version that has their screens. `first_ten`, `first_ten_caught`: screens with a PIN2DMD trigger if only the first ten masks are used, and the share of the test appearances those catch. `in_every_version`: triggers without `only_in`. `in_some_versions`: the others, by `why`. `missing`: numbers seen for 0.4 s or more only in the test recordings. |

A percentage is `null` where nothing was tested.

Screen names were given by looking at the pictures. `unsure` marks a guess. Corrections are welcome in [`names/`](names/): change the name there, then run `python3 tools/build_site.py`.

## How they are made

1. Each version of a game is recorded in emulation: played with random but repeatable button and switch presses, left in attract mode, and made to show every screen number in turn. A recording holds each picture and the game's own screen number. Where a screen was called up on purpose and the game kept another number in memory, the recorder marks the number as unknown, and that stretch counts for no screen. Some games are played on machines that have been in use: with free play, with many credits or a half one, and with other high scores, so that no mask takes those for fixed. Every game starts alike, so what a recording shares with another one of its version from the start counts once.
2. [`find.py`](../src/wpcmask/find.py) finds, for each screen, the areas that stay the same from game to game and from version to version, and tries the rectangles that fit in them. Where one rectangle is not enough to tell the screen from others, it puts up to four together. Every version that shows the screen counts the same, unless it shows it for less than a tenth as long as the others. Such a version, like one that is much worse covered than the others, is then searched by itself. A screen that is reached by playing, for 5 seconds or more in all, goes by that: what it showed only when called up on purpose counts a quarter, and nothing that other screens show in play. An old picture that stays up under a new number belongs to the screen before it. For an area that is lit evenly, such as a solid block, only pictures count that also show everything else that stays the same in that look of the screen.
3. Each candidate is compared with every recorded picture of every version. It is dropped if another screen looks the same through it for more than 0.1 s, or 0.2% of the time the look itself was up, in any version.
   - Two things are not counted: a screen drawn over this one, under which it is still partly up in that version, and a picture of another screen that shows the whole look, because no mask could tell those apart.
   - But whatever the picture, a trigger (a mask with one look) is dropped if it matches for more than a fifth of the time of any screen it is not listed for, in any version. The score is up for hours, so a small part of its time can be all of a rare screen's. The same goes for all the triggers of a screen taken together. If they are over the limit, some are left out: they are added one by one in two orders, the best first or those that take least first, and what catches more is kept. This limit holds for each other screen by itself, not for all of them in sum, and the sum is not checked for `serum_shape`.
   - The one exception is a screen drawn over this one: there the trigger may fire for longer, which `also_shows` tells. Moments in which the picture before may still be up are left out here, unless the other screen lasts hardly longer than that.
   - Nor may a mask rest on a detail that unlike screens share, such as a border or a solid block.
   - For PIN2DMD the same is checked for each bit plane, and a larger mask is tried where a plane does not tell the screens apart.
   - Where a screen would get no mask for most of its time, one that matches others for up to 2%, then up to 10% of the look's time is kept. If the screen would still have next to nothing, a mask may even take over short screens, as long as all the time it takes in this way is less than 10% of the look's time, for each kind of code, and one that is often wrong is kept if there is nothing better. Its `right` figure shows how often, and `fills` names the screens that lose more than half of their time to it.
4. It picks one short list of masks, the first 25 of them for PIN2DMD and then up to 64 for Serum, that covers the most screens in the most versions, then the fewest triggers for each screen.
   - A trigger that fires on no other screen, except one drawn over this one, counts half as much again as one that does, if its look is up for a fifth of the screen or more. A shorter one is often just a score that by chance did not come up elsewhere.
   - A screen or a version that would be left out gets its best mask while the list has room, even if that catches little. For PIN2DMD a screen left with nothing even takes the place of a mask that only tells others apart. If a trigger also matches a second screen, `also_on` names that screen, and the trigger is listed there too if the screen has a use for it.
   - The score stands for many moments of a game, so it gets a trigger for each line that is up for 0.3% of its time, as long as a mask in the list shows it: that costs no place. For any other screen, every mask in the list is tried on the pictures that no trigger catches yet, if they make up 5% of its time in some version.
   - Once the masks are chosen, they are tried once more on all that is not caught yet. One more trigger for a mask in the list costs no place, so there it is enough if it adds 1% to a screen, time and appearances on average, or less on the score and on the numbers in `sequences`, which stand for many pages. The masks stay the same and so do the rules, but the triggers are chosen anew: one may be replaced by others, and a mask that is then of no use is left out.
   - What a screen drawn over the score has in common with it, such as the last zero, is the score's alone if the screen has anything of its own to show: a trigger for it would fire all through play.
   - A trigger right for less than 95% is dropped if, in every version, the others alone lose no more than 1% of the screen's appearances and, with surer ones added in its place, less than 5% of its time. The 5% is for all that are dropped from a screen together. Dropped too is one that rests on a few chance pictures: seen in four recordings at most, in fewer than half of the screen's, and within two dots of another screen.
   - It then searches again, without the parts that led nowhere, for pictures that no mask catches yet or only one that fires on other screens too.
5. Where a trigger misses a version that shows its screen, it works out whether any shared mask is possible at all: the dots that both versions have in common are compared with every other screen. If those dots are not enough, no mask made of them is. If they are, it looks for a mask among them, of as many rectangles as it takes. What the versions have in common is tried even if another screen shows it too. Such a mask can be listed, but it is no proof against one that tells the two screens apart. For PIN2DMD the proof is repeated with single bit planes. A mask that serves some versions only, although a shared one is not ruled out, is then left out of the list, unless the other versions do not need it, and so is one that adds less than a tenth of the screen. The screen is searched again for something that its versions share. If that costs a version a quarter of the screen or more, or leaves it with nothing, the masks that did it come back, marked `not found`. The same goes for a version in which they told most of the screen from every other one and now a quarter less.
6. [`mapping.py`](../src/wpcmask/mapping.py) scores the result on other recordings. A screen that came up three times or more in play, in one version, is scored there by play alone.

```sh
PYTHONPATH=src python3 -m wpcmask map make the-addams-family --build RECORDINGS --test OTHER_RECORDINGS --out maps/the-addams-family.json
python3 tools/build_site.py
```

With our recordings this took from two minutes to several hours a game. With one job at a time, memory peaked between about 1 GB (Strike Master) and 21 GB (Twilight Zone). Each further job of `--jobs`, which is 4 unless you say otherwise, adds to that, so begin with `--jobs 1`.

The search tries thousands of masks, but not every possible one, so another run can come up with others. With `--earlier OLD_MAP.json` it tries the masks of a finished map too, and those that people use already can stay in the list if they do as well as new ones.

The recordings and the ROMs are not in this repository. The emulator changes that make the recordings are not here either: they change files under the emulator's own, older licence, so this project's licences cannot cover them.

## Add a version

1. **Settings.** Add the version to its game in [`settings.json`](settings.json). `games` has one entry per game, named after its title in the [catalogue](../catalogue/):

   | Field | Meaning |
   |---|---|
   | `versions[].set`, `revision`, `revision_id` | The ROM set, its version name, and the catalogue entry it belongs to. |
   | `versions[].screen_number_at` | The memory address where the program keeps its screen number. |
   | `versions[].numbers` | Only if this version numbers its screens differently: `[first, last, new first]` for each run of numbers. |
   | `alike` | Groups of numbers that are variants of one screen, such as the score with one or two players. |
   | `apart` | Dracula and The Party Zone only: pairs of number lists that never share a look, although one number briefly shows the other's picture. |
   | `sequences` | Numbers that run through pages, some of them those of other screens, such as the attract sequence. |
   | `weights` | Numbers that count more than once when masks are ranked. |
   | `split` | Dracula only: one number that covers many scenes, and what tells them apart. |
   | `pages` | Hurricane and The Party Zone only: a page that several screens show in turn, or that no trigger of its screen would cover, which gets a `number` of its own. `keep` is the rectangle that tells it, `lit` the CRC-32 of the display's 1024 bytes with 1 for each lit dot in the rectangle and 0 for the rest. |
   | `leftovers` | White Water only: screens that take turns with the picture before when they are called up on purpose. In those recordings a picture does not count for them if one of its bit planes came up first under another number, or in only one of the times the screen was up: the screen's own picture before it stands for it, or no screen if that is not back within 0.2 s. What is first drawn while the number is unknown, or in the last 0.2 s before it changes, may still be the screen's own. |
   | `play_only` | Screens that show something else when they are called up on purpose than in play, often because they are drawn over whatever was up before. Those recordings do not count for them, only play does. |
   | `not_screens`, `nobody`, `late` | Only if the game differs from `common`. |

   `common` holds what applies to every game that does not set its own list, which then takes the place of the common one. `nobody` are numbers that mean no screen effect is running, or one that draws nothing itself, such as 105 of Twilight Zone: what is up then counts neither for nor against a trigger. `not_screens` are the numbers that get no entry in a map: those in `nobody`, which must be named here too, and also 31 of Dracula, which `split` divides, and 60 of Hurricane, which was never up for longer than 0.3 seconds. `late` are numbers that are set long before their screen is drawn, such as the operator menu's: they count only from the first new picture on, not counting what the old screen still draws in the first 0.2 seconds.
2. **Recordings.** Put them in a folder named after the ROM set, inside one folder for finding and another for testing. A run that calls up screen 57 on purpose is named `sweep-1057.bin`, `sweep-2057.bin` and so on: any number of thousands, then the version's own screen number. Any other name ending in `.bin` counts as play. A recording is a row of 1032-byte records, one for each new picture and one whenever the screen number changes, with numbers low byte first:

   | Bytes | Content |
   |---|---|
   | 4 | Time in ms. |
   | 1024 | The 128×32 dots, row by row, 2 bits per dot, the leftmost dot in the lowest bits. |
   | 1 | The screen number. |
   | 1 | The screen number before it. |
   | 2 | Milliseconds since the number changed, 65535 at most. |

   The bit planes that the machine sent can go beside it in a `.raw` file, as 1540-byte entries: the index of the record (4 bytes), then the three single-bit pages of 512 bytes each, in the order sent, the leftmost dot in the lowest bit. Only records whose three pages all differ need one.
3. **Names.** Name new screens in [`names/`](names/).
4. Run the commands above, then `sh scripts/check.sh`.

## Limits

- The figures are averages. A few screens have only triggers that are often wrong, and some rest on a handful of appearances: look at `right` and `test`.
- High scores, credits, free play and the number of players change what a screen shows. The recordings vary them, but not every line that a machine can show was seen. Many score triggers read the line with the credits, so an unusual number of credits, a half credit, or the dot that some games put after the credits while the machine has a fault to report, can leave the score without one. In emulation some games report a fault that a real machine in good order does not have, so their scores were mostly recorded with that dot. The test shows what this costs: machines set up with many credits or a half one, and with other high scores, had 14% of the appearances, but 62% of those that the Serum lists missed and 53% of those that the PIN2DMD lists missed. White Water and Hurricane lose most: there 81% and 87% were caught on such machines, against 99.7% and 99.8% on the others. Step 2 of [Use a map](#use-a-map) says how to close such a gap.
- Random play does not reach everything. Late or rare game modes may only have been seen when called up on purpose, or not at all.
- Each version was recorded with its own factory settings, and some differ, for example free play in one and coins in another, which changes the line under the score. So a trigger marked for some versions may also serve another version set up that way. Use every trigger you have a frame for, whichever version it names.
- Prototypes, modified programs and tournament editions are left out. So are two coin-play editions, Twilight Zone 9.4CH and White Water LH-6 Coin Play, and the Pinball FX edition of The Party Zone F-4. The maps were not tested on any of them.
- Leaving out masks that serve some versions only costs a little: a screen may be caught for less of its time than a list for one version could.
- `apart` and `could_share` go by the pictures recorded and the rules above. They are a proof for those pictures, not for the program itself.
- The recordings hold the four-level picture PinMAME puts out, and the bit planes the program draws. Hardware that builds its picture differently may need other codes. The masks themselves should carry over.
- A screen that is only a moving picture, or that looks the same as another, may have no mask of its own.
