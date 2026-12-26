# Mask maps

One map per game, shared by all the versions it names. A map lists every screen seen while making it, the masks that recognise it, and what to hide when colouring it frame by frame. Browse them [online](https://kinghavok.github.io/dmd-colour-map/), or offline: [download the project](../README.md) and open `site/index.html` from the unpacked folder in a web browser.

**Words used here.** Serum colours the display in software, on a computer or inside a display for real machines. PIN2DMD does it on a display board or in software. A dump is a text recording of the display, and a frame is one picture in it. A trigger is a frame, mostly with a mask: when the game shows the same dots under the mask, your colours come up. (The `PUP trigger ID` in the Serum editor is something else, a number for PuP packs: do not enter codes there.) A bit plane is one of the two on/off pictures that make up the four brightness levels.

**Found and tested automatically on emulated games.** The codes also agree with [the Serum player and both editors](RESULTS.md#checked-against-the-real-programs), which we checked by program. All 13 lists were also loaded into both editors, and every mask came through exactly as listed. Nobody has coloured a screen with them by hand yet, or tried them on a PIN2DMD board or a real machine.

- **Checked against the other screens:** if a mask also matched a wrong screen for more than a moment, in any version, it was dropped. There are three exceptions. If the other screen shows the same thing in that place, the mask was kept, and `also_on` names that screen. If the other screen is drawn over this one, the mask was kept too. And a few masks were kept because their screen would have little or nothing without them. In the test some triggers still came up on a wrong screen. `right` says how often they were right, and the web page warns where that is less than 90% of the time, unless the other screen shows the same picture for a while. The exact rules are in [How the masks were found and tested](METHOD.md#how-they-are-made).
- **Shared:** one list of masks serves every version. At present every mask serves all the listed versions that have its screens. Some triggers are for certain versions only, mostly because the picture looks different there. They use the same masks, but have codes of their own, and are marked with `only_in`.
- **For another version of the game:** a trigger without `only_in` is meant for all the listed versions that show the screen. In emulation it caught the screen in each of them, in some less often than in others. So your colours should come up there too, but nobody has tried that with a colourisation yet. For a screen whose trigger has `only_in`, also make the trigger that names the other version, with a frame from a dump of that version. How much is caught in each version is in the [test results](RESULTS.md#the-figures).
- **For software and hardware:** each map has a list for Serum (64 masks at most) and one for PIN2DMD (25 at most, as many as you can pick in the window of its editor; [a board takes 24, says its maker](../docs/use-with-pin2dmd.md#how-many-masks-does-your-board-take)). The PIN2DMD list also comes as [a project to load](../docs/use-with-pin2dmd.md#load-the-ready-made-project). All versions of a game fit in one list, and the PIN2DMD masks come first. Serum uses them too, except for any that only PIN2DMD needs.
- **For new artwork too:** a trigger says which screen is up, whatever you show then: the original in colour or a picture of your own. A live value such as a score still has to come from the original picture. Playing your own graphics from a trigger was not tried here.

## The games

<!-- tables: written by tools/build_site.py -->
| Game | File | Versions | Screens | Masks for Serum / PIN2DMD |
|---|---|---|---|---|
| The Addams Family | [`the-addams-family.json`](the-addams-family.json) | L-1, L-2, L-3, L-4, L-5, L-6, H-4, Gold H-3, Gold LA-2, Gold LA-3, Gold LX-3 | 96 | 55 / 25 |
| Black Rose | [`black-rose.json`](black-rose.json) | L-1, L-3, L-4 | 85 | 33 / 25 |
| Bram Stoker's Dracula | [`bram-stokers-dracula.json`](bram-stokers-dracula.json) | L-1 | 73 | 40 / 25 |
| Creature from the Black Lagoon | [`creature-from-the-black-lagoon.json`](creature-from-the-black-lagoon.json) | L-2, L-3, L-4 | 105 | 43 / 25 |
| Doctor Who | [`doctor-who.json`](doctor-who.json) | L-1, L-2 | 34 | 26 / 24 |
| Fish Tales | [`fish-tales.json`](fish-tales.json) | L-3, L-4, L-5 | 67 | 42 / 25 |
| The Getaway: High Speed II | [`the-getaway-high-speed-ii.json`](the-getaway-high-speed-ii.json) | L-1, L-2, L-3, L-5 | 92 | 46 / 25 |
| Hurricane | [`hurricane.json`](hurricane.json) | L-2 | 65 | 47 / 25 |
| League Champ | [`league-champ.json`](league-champ.json) | 1.1 | 42 | 25 / 21 |
| The Party Zone | [`the-party-zone.json`](the-party-zone.json) | F-4, L-1, L-2, L-3 | 74 | 32 / 25 |
| Strike Master Shuffle Alley | [`strike-master.json`](strike-master.json) | L-4 | 39 | 20 / 17 |
| Twilight Zone | [`twilight-zone.json`](twilight-zone.json) | L-1, L-2, L-3, L-4, L-5, H-7, H-8, 9.2, 9.4H | 128 | 64 / 25 |
| White Water | [`white-water.json`](white-water.json) | L-2, L-3, L-4, L-5, LH-5, LH-6 | 80 | 48 / 25 |
<!-- end of tables -->

## Where to go from here

| You want to | Read |
|---|---|
| try whether it works at all | [Try one mask](../docs/try-one-mask.md) |
| colourise with Serum | [Use the masks with Serum](../docs/use-with-serum.md) |
| colourise with PIN2DMD | [Use the masks with PIN2DMD](../docs/use-with-pin2dmd.md) |
| know which triggers to make | [Which triggers to make, and which to leave out](../docs/choose-triggers.md) |
| find the right frames in a recording of your game | [Read your own dump](../docs/read-your-dump.md) |
| see how well each game did | [Test results](RESULTS.md) |
| read the files with a program | [What is in a map](FORMAT.md) |
| know how the masks were found, or add a version | [How the masks were found and tested](METHOD.md) |
| know whether a list has changed | [Changes](CHANGES.md) |
