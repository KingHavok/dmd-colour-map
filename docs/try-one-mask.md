# Try one mask

The smallest test there is: one box, one screen, one code. The codes below agree with [the Serum player and both editors](../maps/RESULTS.md#checked-against-the-real-programs): a program went through these steps with the editors' own code, without their windows. **Nobody has done this by hand yet,** neither in an editor nor on a real machine. Whatever happens, it tells everyone something new.

Each game has one mask here that was right every time its screen came up in the emulated test. The screen is easy to call up: it is the volume display. It comes up when you press one of the two volume buttons inside the coin door. In an emulator two keys stand for them, 8 (quieter) and 9 (louder), unless you changed the keys. If the game asks you to open the coin door, press the End key first. The volume control of your computer does not bring the screen up.

<!-- tables: written by tools/build_site.py -->
| Game | Screen | Mask | Box to compare, in dots | PIN2DMD code, either plane | Serum code | Right in the emulated test |
|---|---|---|---|---|---|---|
| The Addams Family | Volume control bar (22) | M01 | left 32, top 1, 20 × 12 | `C5F9FAE4` | `C2486780` | 144 of 144 |
| Black Rose | Volume setting bar (22) | M01 | left 43, top 0, 33 × 9 | `D7075928` | `374DAB71` | 53 of 53 |
| Bram Stoker's Dracula | Volume control (22) | M01 | left 10, top 0, 33 × 10 | `731DDE5B` | `2DA97262` | 4 of 4 |
| Creature from the Black Lagoon | Volume control bar (22) | M01 | left 41, top 0, 37 × 8 | `4CF5B838` | `6860CE2C` | 43 of 43 |
| Doctor Who | Volume setting bar (22) | M03 | left 0, top 8, 74 × 11 | `AF78CB78` | `C6127D3D` | 31 of 31 |
| Fish Tales | Volume level bar (22) | M01 | left 44, top 1, 28 × 15 | `548E0549` | `EBD4B1D2` | 32 of 32 |
| The Getaway: High Speed II | Volume setting (22) | M03 | left 32, top 1, 12 × 21 | `B275DD25` | `3EEBB452` | 41 of 41 |
| Hurricane | Volume setting (22) | M01 | left 13, top 0, 41 × 14 | `9CCE5E77` | `A1765AE0` | 14 of 14 |
| League Champ | Volume setting (22) | M01 | left 0, top 0, 80 × 9 | `D5AE43D0` | `A67CF46F` | 9 of 9 |
| The Party Zone | Volume setting (22) | M01 | left 46, top 1, 35 × 7 | `1DBDF28A` | `C1175728` | 58 of 58 |
| Strike Master Shuffle Alley | Volume setting (22) | M01 | left 44, top 1, 31 × 12 | `548E0549` | `BCEF843F` | 7 of 7 |
| Twilight Zone | Volume control (22) | M01 | left 53, top 0, 22 × 9 | `1E4CD01F` | `D553796B` | 124 of 124 |
| White Water | Volume setting (22) | M01 | left 33, top 1, 14 × 9 | `A52E7E12` | `05FFA38A` | 81 of 81 |
<!-- end of tables -->

## In the PIN2DMD editor

1. [Make a dump](read-your-dump.md#make-a-dump) in which the screen comes up, and load it.
2. Draw the box as a D-Mask: [how to](use-with-pin2dmd.md#try-one-mask-first). The D-Mask marks the dots to compare. M01 is mask 0 in the editor. If you loaded [our project](use-with-pin2dmd.md#load-the-ready-made-project), the mask is already there: only choose its number, and do not draw.
3. Go to a frame of that screen that is fully up, not one of its first few, with `D-Mask` ticked. In the first ones the picture before is often still mixed in. Does the editor show the code in the table? The box can cut off the last digit: then seven that agree are enough.

## In a Serum editor

The editor shows no codes, so the test goes another way:

1. [Make two dumps](read-your-dump.md#make-a-dump), both with the screen in them. Start a project from the first.
2. Make a comparison mask, give it to a frame of that screen that is shown for 100 ms or more (the time stands under the frame, but the editor writes 30 ms if a picture stood still for more than 4 seconds), draw the box and invert it: [how to](use-with-serum.md#try-one-screen-first). In shorter frames the picture before is often still mixed in. A Serum mask marks the dots to ignore. Its number does not matter for this test, so M03 can be mask 0 too.
3. Press `Mask` again to switch it off, and put any colour on that frame.
4. Clear away the copies: with that frame open, press `Delete Same As Current...`. Otherwise an uncoloured frame of the same screen can come up instead of yours.
5. Load the second dump in the frame tester. Look up the number of your frame first, because step 4 may have changed it. The tester names a frame only at the moment it comes up. After that, look at the picture in the top row. Does your frame come up on that screen, and on no other? As the screen appears, your frame can come up to a tenth of a second late, in Hurricane a quarter: the picture before is still mixed in. Until then you see another frame or none. If it takes longer, the mask missed a picture: tell us.

## Tell us, either way

With the [short form](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml), or in the forum thread if you came from one. A failure is worth as much as a success. If you noted how long it took, tell us that too.
