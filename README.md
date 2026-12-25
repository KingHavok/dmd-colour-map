# DMD Colour Map

**Colouring the dot matrix display of a pinball machine? Here are masks for 13 Williams and Bally games.** For Serum and PIN2DMD, one list per game for all the ROM versions it names. Free, also in colourisations you sell.

![Four pictures of a pinball display, numbered 1 to 4 and explained below](site/demo.svg)

1. The game only sends orange dots, and the score keeps changing. So the same screen never looks quite the same.
2. So compare only a part that stays the same. That box is a mask.
3. Now the software knows the screen, and your colours come up: with any score, and in any ROM version that draws this part the same way.
4. This box is too small. Two screens look the same in it, so one of them comes up in the colours of the other.

*"Night Ferry" is an invented game, drawn by program. No part of the drawing comes from a real one.*

Before your colours can come up, the software has to know which screen the game is showing. So everyone hunts for the small part that stays the same, by hand, game after game, often for one ROM version only. Here a program has done that search. You make the triggers and bring the colours.

**Tested on emulated games only.** The codes also agree with [the Serum player and both editors](maps/RESULTS.md#checked-against-the-real-programs), which we checked by program. All 13 lists were also loaded into both editors, and every mask came through exactly as listed. Nobody has coloured a screen with them by hand yet, or tried them on a PIN2DMD board or a real machine. You could be the first: [try one mask](docs/try-one-mask.md).

## Start here

| You | Go to |
|---|---|
| make colourisations | **[The masks, game by game](https://kinghavok.github.io/dmd-colour-map/masks.html)**, then the steps for [Serum](docs/use-with-serum.md) or [PIN2DMD](docs/use-with-pin2dmd.md) |
| use the PIN2DMD editor | [A project for each game, with the masks already in it](docs/use-with-pin2dmd.md#load-the-ready-made-project) |
| have never done this | [New to this?](https://kinghavok.github.io/dmd-colour-map/start.html) |
| only play, but know a game by heart | [Check our names for its screens](https://kinghavok.github.io/dmd-colour-map/names.html) |
| want to draw something new, not colour the old | [Draw something entirely new](https://kinghavok.github.io/dmd-colour-map/start.html#new-art) |
| own a machine or a cabinet | Nothing to install here, but [you can help](CONTRIBUTING.md) |
| write an editor, a player or firmware | [Format, and an example to check your codes](maps/FORMAT.md) |
| want to know how it was done | [How the masks were found and tested](maps/METHOD.md), [results and what goes wrong](maps/RESULTS.md) |
| have an AI assistant | Give it [`llms.txt`](https://kinghavok.github.io/dmd-colour-map/llms.txt). To change this project: [`AGENTS.md`](AGENTS.md) |

## The games

The Addams Family (11 versions), Black Rose (3), Bram Stoker's Dracula (1), Creature from the Black Lagoon (3), Doctor Who (2), Fish Tales (3), The Getaway: High Speed II (4), Hurricane (1), League Champ (1), The Party Zone (4), Strike Master Shuffle Alley (1), Twilight Zone (9) and White Water (6): 49 versions, [named here](maps/README.md#the-games).

**Data East, Sega, Stern, Gottlieb, Capcom?** No lists yet: the program that finds masks reads only WPC games by Williams and Bally so far. Masks you made yourself are welcome for any maker's game. [Ask for a game](https://github.com/KingHavok/dmd-colour-map/issues/new?template=wanted.yml).

## What you get, and what is left to do

**You get** the masks in the order to draw them, the screens each one recognises, the codes to expect, and a name for every screen.

**For PIN2DMD** the masks also come as [a project for each game](docs/use-with-pin2dmd.md#load-the-ready-made-project), so you need not draw them. For Serum there is no such file yet: there you draw the masks yourself.

**You still** make the triggers from a recording of your own game, and choose all the colours.

**Not in here:** ROMs, recordings, pictures from the games, coloured frames, or anything from someone else's colourisation. A program worked the masks out from the original orange pictures of the emulated games. If you think something here is yours, [say so](https://github.com/KingHavok/dmd-colour-map/issues), and it comes down while we look.

**Coming: DMD_FirstLight,** firmware for PIN2DMD EVO boards with a 128 × 32 display, by the maker of this project. The makers of PIN2DMD have no part in it. With it you will paint pictures and draw no masks: a program puts them in. It is not out yet, so there is nothing to download, and there is no date.

## Help out

This is meant to become a community project. So far it is one person, so you would be the second. The best help is small: [try one mask and say what happened](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml), or [correct the name of a screen](https://github.com/KingHavok/dmd-colour-map/issues/new?template=name.yml). [All the ways to help](CONTRIBUTING.md), with jobs for programmers. If you came here from a forum, a reply in that thread is just as good.

An AI coding assistant wrote most of the programs, named the screens and helped with the texts. The masks come from calculation and tests.

## Use it freely, give credit

Use the masks in any colourisation, free or paid. Yours stays yours. Put this line in its build notes, so that others find the project:

> Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

The masks and texts are under [CC BY 4.0](LICENSE), with an extra permission: colourisation packs that name the project may be locked and have terms of their own. The programs are under [MIT](LICENSE-CODE). [`LICENSING.md`](LICENSING.md) says it all in one page.

**Independent project.** The makers of the games, the owners of their names and the makers of Serum, PIN2DMD and PinMAME do not endorse it. The names only say what the masks are for.

## Get it

To look things up you need only the [web page](https://kinghavok.github.io/dmd-colour-map/). To read a recording of your own game, or to have the page offline, download all of it: press the green button `Code` at the top of the [project](https://github.com/KingHavok/dmd-colour-map), then `Download ZIP`, and unpack the file. The page is `index.html` in the folder `site`. The programs need Python 3.8 or newer and nothing else.

```text
maps/             the mask lists, one per game, with screen names, results and format
docs/             step by step: Serum, PIN2DMD, recordings, choosing triggers. Also the decision log
site/             the web pages made from the maps
contributed/      what people report and send in
src/wpcmask/      the programs: mask finder, map tools
tools/            makes the pages and the tables, prepares a release
tests/            tests on invented games. Run them all with: sh scripts/check.sh
catalogue/        games, ROM versions and their names
guides/, recipes/, reports/, schemas/, targets/
                  a separate, unfinished line of work: detection records checked by hand. Not needed for the maps
```

How a release is checked for things that must not be in it is in the [reports index §3](reports/README.md#3-redaction-rules).
