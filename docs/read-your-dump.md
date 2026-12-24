# Read your own dump

A dump is a text recording of the display. Our program reads one and tells which screen was up when, and which frame of the dump you need for each trigger. **Only trying one mask?** Then make the dump and find a frame of the screen by eye in the editor. You do not need the program or Python for that.

## Make a dump

You need the ROM of your game, which this project does not have and cannot help you find. Any of these writes a dump while you play:

- **PinMAME on its own:** start it with `-dmd_dump_dir FOLDER` (the folder must exist), or make a folder called `DmdDump` where you start it and press F6 in the game. Both need the test version 3.7.0-1262 of December 2026 or a later one: the stable 3.6 has neither.
- **VPinMAME, which Visual Pinball normally uses:** make a folder called `DmdDump` in the VPinMAME folder, beside its DLL. A text file named after your ROM set appears there while both its own display window and an external display (`dmddevice.dll`) are switched on.
- **dmd-extensions:** make a folder called `dmddump` beside VPinMAME and set `enabled = true` under `[rawoutput]` in `DmdDevice.ini`.
- **Visual Pinball X 10.9,** test builds: the DMDUtil plugin has a setting `Dump DMD as Text`. The file is called `<rom>-<id>.txt`, so correct the name of the ROM when you create a project from it.

The file is named after the ROM set. With `-dmd_dump_dir` the next run of that version replaces it. With F6, VPinMAME and dmd-extensions the next run is added to its end. So move or rename it after each run.

This is from the source code of these programs, not tried with every build. The PPUC editor for Serum takes `.txt`, `.gz` and `.zip`, the older ColorizingDMD only `.txt`. Our program takes `.txt` and `.gz`.

## Pack it for PIN2DMD

The PIN2DMD editor loads a dump only as `.txt.gz`. To make that file:

- **On a Mac or Linux,** type `gzip -k my_dump.txt` in a terminal.
- **On Windows,** use the free program 7-Zip: `Add to archive`, format `gzip`.
- **Anywhere with Python:** `python -m gzip my_dump.txt`.

## Run the program

You need Python 3.8 or newer and the whole project ([download it](../README.md#get-it) and unpack it). Nothing else has to be installed. Open a terminal in the top folder of this project. On a Mac or Linux:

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

## What it prints

Add `--tool pin2dmd` for the PIN2DMD list. With `--triggers` there is a line per code that matched: when it first did and for how long in all, in seconds, how many different frames it matched, the first of them and the one shown longest, then the mask, the code, and the screen's number and name. A code listed for two screens has a line for each. The first frame may show another screen, mostly one that the line names after `also matches`, so look at it before you use it.

**Frame numbers** start at 0, as in the editors. We compared them with the code of both editors, on two dumps of each game, and they fit. Go by the numbers and not by the seconds: if you began the dump with F6 during a game, the seconds are higher than in the editor.

In Serum the editor leaves out repeated pictures, and so do our numbers. They fit if you follow these rules:

1. Switch off every filter box when you load a dump, also the one for WPC games, which often drops half of the frames.
2. When you add another dump to a project, the PPUC editor has one filter box switched on: switch it off. That brings back uncoloured copies, so clear them away again afterwards.
3. If you added dumps, join the text files in the same order and read the joined file.
4. The numbers hold until you delete, duplicate or move a frame. So find all your frames first, and clear away the copies after that.

The PIN2DMD editor counts every frame. Read each dump by itself: its frames and times start at 0.

**Without `--triggers`,** each line is a stretch of the dump: when it starts, how long it lasts, and the screen that was up. Screens that share a picture cannot be told apart, so the line names the likeliest and then the others.
