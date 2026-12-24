# What people sent in

## What people report

[`tried.json`](tried.json) holds what happened when someone used the masks for real. It feeds the last column of the table on the [web page](https://kinghavok.github.io/dmd-colour-map/#games). **It is empty so far: nobody has reported anything yet.** The [short form](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml) is enough, we fill in the file. A report where nothing worked counts as much as any other. If the sender gave no name, write `no name given` in `by`. With the first report, also correct the sentences that say nobody has tried a list: search for `obody has`, `No map has been tried`, `Not tried yet`, `empty so far`, `No code from our lists`, `not tried in an editor`, `nothing was tested`, `not yet on a real machine` and `We know of no` in `README.md`, `contributed/`, `docs/`, `maps/`, `site/` and `src/wpcmask/mapping.py`. Then delete this sentence.

One report, made up:

```json
{"date": "2026-02-28", "game": "white-water", "version": "L-5", "tool": "pin2dmd", "where": "editor", "right": 4, "wrong": 1, "by": "a nickname", "note": "M02 shows another code"}
```

`tool` is `serum` or `pin2dmd`. `where` is `editor`, `board` (a PIN2DMD display board), `machine` (a real pinball machine) or `cabinet` (a virtual one). `right` and `wrong` count the masks tried. `python3 tools/build_site.py` checks the file and puts it on the page.

## Masks sent in, not tested yet

These masks came from other people. **We have not tested them.** They may match other screens too, or miss some versions of the game. The tested lists are in [`maps/`](../maps/README.md). To send some, see [`CONTRIBUTING.md`](../CONTRIBUTING.md). The [licence](../LICENSING.md) is the same for both, and so is the line for the build notes of your colourisation:

> Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

No masks have been sent in yet.

## The files

One file for each game and sender, named `game-sender.json` in small letters, digits and hyphens. This made-up example shows all fields:

```json
{
 "format": "contributed-masks/1",
 "game": "Example Game",
 "maker": "Example Maker",
 "display": [128, 32],
 "by": "a nickname",
 "date": "2026-12-24",
 "agreed": true,
 "how": "drawn by hand in the editor, tried on two recordings of my own machine",
 "masks": [
  {
   "id": "A1",
   "keep": [[4, 2, 44, 10], [100, 24, 128, 32]],
   "screens": [
    {"name": "Score, one player", "versions": ["1.03"], "codes": {"serum": "1A2B3C4D", "plane0": "5E6F7081"}, "note": "not in free play"}
   ]
  }
 ]
}
```

| Field | Meaning |
|---|---|
| `display` | Width and height of the display in dots. Some early Data East games have 128 × 16. |
| `agreed` | `true`: the sender agreed to [the terms](../CONTRIBUTING.md#what-you-agree-to). Nothing goes in without it. |
| `how` | How the masks were found, and what they were tried on. |
| `keep` | The dots to compare, as in the tested lists: rectangles `[left, top, right, bottom]`. **The form asks for width and height instead:** right is left plus width, bottom is top plus height. So "left 4, top 2, 40 wide, 8 high" becomes `[4, 2, 44, 10]`. A Serum mask marks the dots to ignore, so give all the other dots here. Example: on a display of 128 × 32 the mask ignores left 40, top 8, 48 wide, 16 high. Then `keep` is `[[0, 0, 128, 8], [0, 24, 128, 32], [0, 0, 40, 32], [88, 0, 128, 32]]`: the parts above, below, left and right of it. Rectangles may overlap. If this is too much work, use the form and write IGNORED beside your rectangles. |
| `versions` | The ROM versions the sender saw it work on. |
| `codes` | As in the [tested lists](../maps/FORMAT.md), if known: `serum`, `serum_shape`, and for PIN2DMD `plane0` (the low bit plane) and `plane1`. Games with 16 shades also have `plane2` and `plane3`. May be left out. |
| `note` | Anything else. May be left out. |

This checks a file before it goes in. It needs Python 3.8 or newer. Open a terminal in the top folder of the project, not in `contributed/`, and use the name of your own file. On a Mac or Linux:

```sh
PYTHONPATH=src python3 -m wpcmask map check contributed/example-game-nickname.json
```

In the Windows command prompt:

```bat
set PYTHONPATH=src
python -m wpcmask map check contributed/example-game-nickname.json
```

In PowerShell, which Windows 11 opens as its terminal, the first line is different:

```powershell
$env:PYTHONPATH = "src"
python -m wpcmask map check contributed/example-game-nickname.json
```

## Thanks

Everyone who sent something in is named here.
