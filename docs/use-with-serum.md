# Use the masks with Serum

**Not tried by a person yet.** These steps follow the source code and handbooks of the editor. [A program went through them](../maps/RESULTS.md#checked-against-the-real-programs) with the editor's own code, for one mask in each game, and they worked. An AI assistant also made a project with ten triggers in the window, on a Mac. In the frame tester there, 7 of them were seen on the right screens of another recording, and none on a wrong one. Not tried in the window: drawing a mask, colouring and the export. Nobody has gone through the steps by hand. If you are the first, [tell us how it went](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml). If a step is wrong or a mask fails, tell us, not the makers of the editor.

**Which editor?** PPUC Colorizing DMD 4, for Windows, Mac (with Apple silicon) and Linux: https://github.com/PPUC/PPUC-Colorizing-DMD. It came out on 12 December 2026 and takes the place of the older ColorizingDMD, whose projects it opens. The current players load only the file type that it exports (`.cROMc`). The names of buttons below are those of version 4.0.0. Where ColorizingDMD differs, it says so.

## Try one screen first

This shows whether our masks work for you, before you begin a whole game. [One good mask for each game](try-one-mask.md) is on a page of its own.

1. **Make a dump of your game,** a text recording of the display. [How to make one](read-your-dump.md#make-a-dump).
2. **Start a project from it:** `File > New Project From Dump...`. The editor takes the `ROM name` from the file name of the dump: change it to the name of your ROM set, such as `ft_l5`. Leave every filter box off, or the frame numbers in step 4 will not fit. That includes the one for the transitional frames of WPC games.
3. **Draw the first mask.** On the [web page](https://kinghavok.github.io/dmd-colour-map/masks.html), choose your game, `Serum` and your version. M01 is mask 0 in the editor, because it counts from 0.
   - Press `Comparison Masks > New`. Then go to a frame of the screen and press `Assign Mask`: a mask can only be drawn while a frame that has it is open.
   - Press `Mask` and draw our rectangles with `Fill Rect` on the original picture. The status bar shows the place and size while you drag, counted from the top left corner like ours.
   - Choose `Edit > Invert Selection` while `Mask` is still on. In Serum a mask marks the dots to **ignore**, and our rectangles are the dots to **compare**.
4. **Find a frame for a trigger.** A trigger is a frame that shows the screen, together with a mask. [Our program reads your dump](read-your-dump.md) and gives the number of the frame for each code in our list. For a single screen you can also find one by eye: take one shown for 100 ms or more, because in shorter ones the picture before is often still mixed in. The time stands under the frame, but the editor writes 30 ms if a picture stood still for more than 4 seconds. To go to a frame, click the frame strip, press `Home` (on a MacBook `Fn` + left arrow) and type the number without a pause, then check that you are on it. If it is not the frame from step 3, press `Assign Mask` on it too. Look at the frame before you use it: it may show another screen that looks the same under the mask. The editor does not show the codes itself.
5. **Colour that frame.** Press `Mask` again first to switch it off, or you cannot paint. Mark as dynamic everything outside the compared dots that can change, or an old score stays on screen.
6. **Clear away the copies.** Your project also holds the other, uncoloured frames of this screen, and one of them could come up instead of yours. With your coloured frame open, press `Delete Same As Current...` in the `Comparison Mask` section: it deletes the frames that look the same under the mask.
7. **Test it with a dump of another game:** `View > Frame Tester... > Load Dump...`. Look up the number of your own frame first, because step 6 may have changed it. The tester names a frame only at the moment it comes up. While the same one stays, it says `libserum keeps the picture on display` or `not identified`. Then look at the pictures: the middle row is your dump, the top and bottom rows show the frame of your project. Do not press `Add To Project`.

Did your colours come up on the right screen every time? Then this mask works for you, and you know the steps. As the screen appears, your frame can come up to a tenth of a second late, in Hurricane a quarter: the picture before is still mixed in. If it took longer, the mask missed a picture: tell us. Other screens can be harder, above all the scores and screens with moving pictures: [what goes wrong](../maps/RESULTS.md#what-goes-wrong).

## A whole game

Start with a new project from your dump, as in steps 1 and 2 above. In the trial project the frame numbers no longer fit, because you deleted frames there.

1. **Draw the masks in the order listed.** There is room for 64, and in Twilight Zone our list fills them all. To draw them, give each new mask in turn to one and the same frame with `Assign Mask`. At the end set the `Mask ID` of that frame back to `None`. The first ones are shared with PIN2DMD, the rest add what only Serum has room for. If you also want frame masks or masks of your own, read [Mind the limit](choose-triggers.md#mind-the-limit) first.
2. **Finish a mask before you use it for many triggers.** You can change it later, but the change goes for every frame that has it.
3. **Make the triggers,** those that came up most often in the tests first. [Which ones to make, and which to leave out](choose-triggers.md).
   - Instead of `Assign Mask` you can type the number into `Mask ID`, one less than ours: 5 for M06. That is quicker when there are many.
   - Leave shape mode off (`Shape: Full comparison`). `serum_shape` in our lists is the code with it on, where every lit dot counts the same. If a trigger has none, shape mode could match other screens too.
   - A frame has one mask only. If two codes first match in the same frame, copy the frame with `Edit > Duplicate Frame...` and give the copy the other mask. Do that last and begin with the highest frame number, because the frames behind a copy move up by one. In ColorizingDMD, take another frame for one of them. If your dump has no other frame for either, make just one of the two: it is enough for that picture.
4. **Clear away the copies.** When all triggers are made, and before you colour other frames, select the trigger frames, tick `Keep selected frames` and press `Delete Same As Selected...`. It says how many frames will go and asks first, and `Edit > Undo` brings them back. To select them all at once, give each one the same tag when you make it (`Tags` in the `Frame` section, such as `trigger`). Then choose `Tag: trigger` in the filter of the frame strip, click the first frame and Shift+click the last. Otherwise uncoloured copies come up instead of yours. Without the tick, one trigger can delete another. (In ColorizingDMD the tick box is `Keep selected`, and it deletes without asking.)
5. **Colour the trigger frames.** A trigger is a whole coloured frame, shown for every picture that its mask matches. When nothing matches, the last coloured frame stays up. A display that is completely dark has nothing to compare, so keep one dark frame without a mask in the project, or the last coloured frame stays up through the dark half of a flash.
6. **Colour the rest frame by frame** where a screen has moving pictures. Give those frames the screen's `frame mask` from our list. Its `hide` rectangles are the dots to ignore, so here you draw them and do **not** invert the mask. Mark the hidden area as dynamic too. [More on frame masks](choose-triggers.md#frame-by-frame).
7. **Check** with dumps of other games in the frame tester, as above: your triggers should come up on the screens they are meant for and nowhere else. `Next Unidentified` jumps to pictures that match no frame. It passes over those that match an uncoloured frame, so look out for these too.
8. **Publish** with `File > Export .cROMc...`. To play it on a computer, put the file into the folder `altcolor/<rom>` of your VPinMAME folder, where `<rom>` is the name of your ROM set, such as `ft_l5`. The file must have that name too: `ft_l5.cROMc`. The player needs libserum 3.0 or later, for example dmd-extensions 3.0.0: older ones cannot load the file. If you do not sign the file, players wait 30 seconds longer for it to load. `Settings > Signing` in the editor explains how to get a signature.
9. **Give credit.** Put this line in the build notes: the release post or download page, or the message you send your colourisation with. As far as our masks go, you may sell and lock your pack: [the licence in plain words](../LICENSING.md). The editor also has a field `Attribution` (`File > Project Settings...`), which it writes into the file. You can put the line there after your own name.

   > Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

## Good to know

- **When two triggers match one picture,** the one shown last stays up. If neither was shown last, it is not simply the first in the project. So a score trigger can hold on when another screen is drawn over the score and leaves the compared dots visible.
- **The `PUP trigger ID`** in the editor (`Trigger ID` in ColorizingDMD) is something else, a number for PuP packs. Do not enter our codes there.
- **ColorizingDMD's tester** (`Frame test Ingame`) asks for your VPinMAME folder, which must hold `serum64.dll`, and saves your project into its `altcolor` folder, over a colourisation of the same ROM. Keep a copy of that first. It probably does not work with libserum 3, which no longer loads the file type it saves.
- **On a real machine,** Serum colourisations play on the display made by the PPUC project.
- **The codes** are worked out as libserum does it: [format and worked example](../maps/FORMAT.md).

The facts about the editor and the player are from their source code and handbooks, read on 2026-12-24, and from the editor's window, seen on 2026-12-25.
