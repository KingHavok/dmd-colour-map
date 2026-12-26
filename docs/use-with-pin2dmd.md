# Use the masks with PIN2DMD

**Not tried by a person or on a display board yet.** These steps follow the source code and handbook of the editor. [A program compared the codes](../maps/RESULTS.md#checked-against-the-real-programs) with the editor's own code, and none was different. An AI assistant also made six keyframes in the window, on a Mac, and they came up on the right screens of another recording, with one miss. It drew only one of the masks, the rest came from our ready-made project, and it did not colour, export or use the menus for loading. Nobody has gone through the steps by hand. If you are the first, [tell us how it went](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml). If a step is wrong or a mask fails, tell us, not the makers of the editor.

The editor and its handbook are at https://pin2dmd.com/editor/ (it needs 64-bit Java), and the firmware for the board is at https://github.com/lucky01/PIN2DMD. The editor calls a trigger a **keyframe** and a mask a **D-Mask**.

**Two ways to start.** [Load our project](#load-the-ready-made-project), which has the masks already in it, or draw them yourself. The rest is the same.

## Load the ready-made project

There is one for each game. They hold the masks of our PIN2DMD list and nothing else: no keyframes, no colours and no pictures from the game.

<!-- tables: written by tools/build_site.py -->
| Game | Project | Masks |
|---|---|---|
| The Addams Family | [`the-addams-family-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/the-addams-family-pin2dmd.zip) | 25 |
| Black Rose | [`black-rose-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/black-rose-pin2dmd.zip) | 25 |
| Bram Stoker's Dracula | [`bram-stokers-dracula-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/bram-stokers-dracula-pin2dmd.zip) | 25 |
| Creature from the Black Lagoon | [`creature-from-the-black-lagoon-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/creature-from-the-black-lagoon-pin2dmd.zip) | 25 |
| Doctor Who | [`doctor-who-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/doctor-who-pin2dmd.zip) | 24 |
| Fish Tales | [`fish-tales-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/fish-tales-pin2dmd.zip) | 25 |
| The Getaway: High Speed II | [`the-getaway-high-speed-ii-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/the-getaway-high-speed-ii-pin2dmd.zip) | 25 |
| Hurricane | [`hurricane-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/hurricane-pin2dmd.zip) | 25 |
| League Champ | [`league-champ-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/league-champ-pin2dmd.zip) | 21 |
| The Party Zone | [`the-party-zone-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/the-party-zone-pin2dmd.zip) | 25 |
| Strike Master Shuffle Alley | [`strike-master-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/strike-master-pin2dmd.zip) | 17 |
| Twilight Zone | [`twilight-zone-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/twilight-zone-pin2dmd.zip) | 25 |
| White Water | [`white-water-pin2dmd.zip`](https://kinghavok.github.io/dmd-colour-map/pin2dmd/white-water-pin2dmd.zip) | 25 |
<!-- end of tables -->

1. **Unpack the zip file** and leave the files in one folder. `stand-in.txt.gz` holds two invented pictures. It has to stay there, because the editor of June 2023 cannot open a project without a recording.
2. **Open the project:** `File > Load Project`, and choose the file that ends in `-pin2dmd.xml`.
3. **Look at the masks:** tick `D-Mask` and go through the numbers at `Mask:`. They count from 0, so M01 of our list is mask 0. Untick `D-Mask` before you draw anything: with the tick, you change the mask.
4. **Put your own recording into the same folder,** then load it with `Scene / Recording > Load Recording(s)/Scene(s)`. It has to be a dump [packed as `.txt.gz`](read-your-dump.md#pack-it-for-pin2dmd). When the editor opens a project, it looks for the recordings beside it. One from another folder is missing the next time (`Project file not found`).
5. **Save it under a name of your own,** in the same folder: `File > Save Project as`. Then go on with [a whole project](#a-whole-project). How to find the frame for a code, and compare the codes, is in steps 4 and 5 of [Try one mask first](#try-one-mask-first).

These projects were opened in the editor of June 2023 on a Mac, and every mask was right: [what we checked](../maps/RESULTS.md#checked-against-the-real-programs). Not tested: loading by the menus (they were opened with the start option `-load`), Windows and Linux, a finished colourisation, a display board.

## How many masks does your board take?

This matters only for a display board. Playing the colours in software sets no limit below 25.

- **The editor:** in its window you can pick 25 masks, 0 to 24. Its files can hold more: a project with 64 opened, and was saved with all of them. Our lists keep to 25 at most, so that you can reach every mask.
- **A board:** 24 masks are the limit of the hardware, and that was enough for every project published, [the maker of PIN2DMD wrote on 25 December 2026](https://github.com/lucky01/PIN2DMD/issues/32#issuecomment-8067719722). We do not know if that means 24 masks or the numbers 0 to 24, and we have not tested where a board stops. The 25th mask of our lists, M25, is number 24 in the editor. Every screen that has a trigger still has one without it, so make its keyframes last, and leave them out if they do not come up. In Twilight Zone the main multiball (68) was caught in all 166 test appearances with M25, and can be in 130 at most without it.
- **Old firmware may stop at 10.** Version 2.20 of 2016 [raised the number to 10](https://github.com/lucky01/PIN2DMD/commit/76d600312a34c5d7db0f392a9237e133fa9d7be3), and in 2018 a user still reported that later masks did not work for keyframes. We do not know which version took more. If yours stops there, use the first 10 of our list, and also the keyframes that need no mask. In the emulated tests these together caught 82.7% to 99.5% of the screen appearances, depending on the game: the web page gives the figure for each.

## Try one mask first

This tells you, and us, whether the lists fit. [One good mask for each game](try-one-mask.md) is on a page of its own.

1. **Make a dump of your game,** a text recording of the display. [How to make one](read-your-dump.md#make-a-dump). The editor loads it only as `.txt.gz`: [how to pack it](read-your-dump.md#pack-it-for-pin2dmd).
2. **Load it into the editor:** `Scene / Recording > Load Recording(s)/Scene(s)` (the menu `Animations` in older versions).
3. **Draw the first mask.** Set its number at `Mask:` and tick `D-Mask`. If you loaded our project, the mask is already there: do not draw or press `Inv`, but go on with step 4. If not: on the [web page](https://kinghavok.github.io/dmd-colour-map/masks.html), choose your game, `PIN2DMD` and your version. M01 is mask 0 in the editor, because it counts from 0. The D-Mask marks the dots to **compare**, and a new one covers the whole display: press `Inv` to clear it, then draw our rectangles with the filled rectangle and the second colour of the palette, from corner to corner. The second colour puts dots into the mask, the first takes them out.
4. **Find a frame.** [Our program reads your dump](read-your-dump.md) with `--tool pin2dmd` and gives the number of the frame for each code. For a single screen you can also find one by eye: take one that is fully up, not one of the first few. Look at the frame before you use it: it may show another screen that looks the same under the mask.
5. **Compare the codes.** With `D-Mask` still ticked, the `KeyFrame` tab shows a code beside each bit plane, the low one first. Is it the one in our list? The box can cut off the last digit, also on later frames: then seven that agree are enough. That alone is worth [a report](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml), whichever way it turns out.

A bit plane is one of the two on/off pictures that make up the four brightness levels.

## A whole project

1. **Load [our project](#load-the-ready-made-project), or draw the masks in the order listed.** You can pick 25 in the editor, and [a board takes 24, says its maker](#how-many-masks-does-your-board-take). Finish a mask before its first keyframe, which locks it (it turns from green to red). Load a recording before you save: the editor of June 2023 cannot open a project again that has none. If you also want frame masks, read [Mind the limit](choose-triggers.md#mind-the-limit) first: in most games our list fills all 25 places, so you have to leave some of these masks out, or draw over them.
2. **Make the keyframes,** those that came up most often in the tests first. [Which ones to make, and which to leave out](choose-triggers.md).
   - First cut a scene from the frame: `Mark Start`, `Mark End`, `Cut`, and give it a name. Then choose the recording and the frame again, and set the mask number and `D-Mask` again, because the editor resets them. Look at the number of the frame: it can be one too high.
   - Keep `D-Mask` ticked with the right mask number, tick the box of the bit plane, choose the scene at `Scene:` and press `Color Scene`. To switch only the palette, press `Palette`. Both ask for a name: the screen and the mask, such as `Score M02`, make it easy to find again. After `Palette` the tick at the bit plane stays, so check it before the next keyframe.
   - Tick the bit plane that shows the listed code, even if our list gives that code for the other plane: a picture that fades in or flashes can show the same dots there first.
   - If two different codes are listed, make a keyframe for each, because they may show in different frames. `time` and `appearances` in our list count both codes together, `fired` and `right` are those of the worse one. If both are the same, one is enough.
   - **Never use a plane that is empty inside the mask** (code `B2AA7578`): it matches almost everything. The editor leaves the box of such a plane blank.
   - The editor takes a code only once, whatever the mask. The second time it says `duplicate hash`.
3. **Colour them.** Use ColorMask for screens that change: it keeps the live picture. A scene of one frame keeps its colours until the next trigger or until its Delay runs out, so enter a Delay longer than the screen is up. A keyframe that only switches the palette keeps its colours until the next one, unless you give it a duration.
4. **Check** with a dump of another game: your keyframes should come up on the screens they are meant for and nowhere else. Save the project, load the dump as another recording and press `Check Keyframe`: it names the keyframes that match the frame shown. If it names a mask, it counts from 0 there too: M3 is our `M04`. Look at several frames, because it checks one at a time. Close without saving, because newer versions also tie the keyframe to that frame. Older versions test each keyframe only with its own mask, so they can miss a match that the display would show.
5. **Get the colours out.** For software: `File > Export Project (virt pin)`, and put the files into `altcolor/<rom>`. A Serum file for the same ROM there is used first. For a board: `File > Export Project (real pin)`, and put `pin2dmd.pal` and `pin2dmd.fsq` on its SD card. The export for a board needs a key for the device, which the makers of PIN2DMD give for a donation (`Help > Register`).
6. **Give credit.** Put this line in the build notes: the release post or download page, or the message you send your colourisation with. As far as our masks go, you may sell and lock your pack: [the licence in plain words](../LICENSING.md). The makers of PIN2DMD have terms of their own for what their editor exports. We found no clear statement from them on selling, so ask them first if you want to.

   > Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

## Frame by frame

Where a screen has moving pictures, colour its frames one by one, with the screen's `frame mask` from our list. Its `hide` rectangles are the dots to ignore, so here you take out **only these**, with the first colour of the palette. The general advice on this is in [Which triggers to make](choose-triggers.md#frame-by-frame).

- PIN2DMD compares one bit plane of the frame, so `right_pin2dmd` counts, where given. A screen that only `also_on_pin2dmd` names shows a different picture that has one bit plane in common with yours, so your colours would be wrong there: leave those frames out.
- If there is a `plane`, make the keyframe from that bit plane, `low` or `high`. `each` means that it depends on the frame: take the one whose code does not come up on another screen, and check it in a second dump.
- Whatever it says, never use a plane that is empty in that frame (code `B2AA7578`): it would match almost any screen.
- **Masks that take no place:** frame masks share the 25 places with the trigger masks. A scene in `Layered ColorMask` mode (`ColorMask Layered` in the handbook and in older versions) has masks of its own, 10 by the handbook, which take no place in that list. Tick `D-Mask` in the scene, tick the code and press `Set Hash`. They work only while that scene is running, so it still needs a keyframe from the list to start it. A board needs firmware 3.00 or later for this mode.

The codes are worked out as dmd-extensions does it for `.pal` and `.vni` files: [format and worked example](../maps/FORMAT.md). A picture in the editor's handbook (chapter 4) shows a frame with its two codes, and worked out our way they come out the same. The code of the firmware is not public for this part: that a board agrees too is a conclusion from it playing the same files.

**On a real machine nothing was tested.** It can send three different pages for one picture, while our codes come from the two bit planes of the emulated picture. So a board may see other codes there.

The facts about the editor are from its handbook and its public source code, read on 2026-12-24, and from its window, seen on 2026-12-25.
