# Use the masks with PIN2DMD

**Not tried by a person or on a display board yet.** These steps follow the source code and handbook of the editor. [A program compared the codes](../maps/RESULTS.md#checked-against-the-real-programs) with the editor's own code, and none was different. An AI assistant also made six keyframes in the window, on a Mac, and they came up on the right screens of another recording, with one miss. It drew only one of the masks, the rest came from a test file of ours, and it did not colour, export or use the menus for loading. Nobody has gone through the steps by hand. If you are the first, [tell us how it went](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml). If a step is wrong or a mask fails, tell us, not the makers of the editor.

The editor and its handbook are at https://pin2dmd.com/editor/ (it needs 64-bit Java), and the firmware for the board is at https://github.com/lucky01/PIN2DMD. The editor calls a trigger a **keyframe** and a mask a **D-Mask**.

**For a display board: how many masks does yours take?** The editor offers 25, and playing the colours in software sets no lower limit. For a 128 × 32 board only 10 are documented. In 2018 a user reported that masks after the tenth did not work for keyframes, and we found no answer to whether that was changed. So before you draw them all, test one keyframe with a mask after the tenth on your board. If it takes only 10, use the first 10 of our list, and also the keyframes that need no mask. In the emulated tests these together caught 82.7% to 99.5% of the screen appearances, depending on the game: the web page gives the figure for each.

## Try one mask first

This tells you, and us, whether the lists fit. [One good mask for each game](try-one-mask.md) is on a page of its own.

1. **Make a dump of your game,** a text recording of the display. [How to make one](read-your-dump.md#make-a-dump). The editor loads it only as `.txt.gz`: [how to pack it](read-your-dump.md#pack-it-for-pin2dmd).
2. **Load it into the editor:** `Scene / Recording > Load Recording(s)/Scene(s)` (the menu `Animations` in older versions).
3. **Draw the first mask.** Set its number at `Mask:` and tick `D-Mask`. On the [web page](https://kinghavok.github.io/dmd-colour-map/masks.html), choose your game, `PIN2DMD` and your version. M01 is mask 0 in the editor, because it counts from 0. The D-Mask marks the dots to **compare**, and a new one covers the whole display: press `Inv` to clear it, then draw our rectangles with the filled rectangle and the second colour of the palette, from corner to corner. The second colour puts dots into the mask, the first takes them out.
4. **Find a frame.** [Our program reads your dump](read-your-dump.md) with `--tool pin2dmd` and gives the number of the frame for each code. For a single screen you can also find one by eye: take one that is fully up, not one of the first few. Look at the frame before you use it: it may show another screen that looks the same under the mask.
5. **Compare the codes.** With `D-Mask` still ticked, the `KeyFrame` tab shows a code beside each bit plane, the low one first. Is it the one in our list? The box can cut off the last digit, also on later frames: then seven that agree are enough. That alone is worth [a report](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml), whichever way it turns out.

A bit plane is one of the two on/off pictures that make up the four brightness levels.

## A whole project

1. **Draw the masks in the order listed.** The editor holds 25, a board may take only 10 (see above): `first_ten` in the `summary` of a list says how many screens have a trigger with those. Finish a mask before its first keyframe, which locks it (it turns from green to red). Load a recording before you save: the editor of June 2023 cannot open a project again that has none. If you also want frame masks, read [Mind the limit](choose-triggers.md#mind-the-limit) first: in most games our list fills all 25 places, so you have to leave some of these masks out.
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
