# DMD Colour Map

**Colouring the dot matrix display of a pinball machine with Serum or PIN2DMD? Start here.** For each game below, this project lists the masks to draw in your editor. In tests on emulated games they told nearly all of its screens apart, whatever the score said. One list serves all production versions of a game, and it says where a version differs. The colours are yours to choose.

**Games, with the number of versions:** The Addams Family (11), Black Rose (3), Bram Stoker's Dracula (1), Creature from the Black Lagoon (3), Doctor Who (2), Fish Tales (3), The Getaway: High Speed II (4), Hurricane (1), League Champ (1), The Party Zone (4), Strike Master Shuffle Alley (1), Twilight Zone (9) and White Water (6). That makes 49 versions of 13 games, all of them WPC games by Williams and Bally. **Masks for other games are welcome, whoever made them:** see [`CONTRIBUTING.md`](CONTRIBUTING.md).

1. **[Browse the maps](https://kinghavok.github.io/dmd-colour-map/)** online. Choose your game, your tool and your version. The page shows the masks in the order to draw them, and for every screen which mask catches it, how often it worked in the tests, and what to hide when you colour it frame by frame.
2. **Get the project,** to read a dump of your own game or to have the page offline. Download all of it, not single files: press the green button `Code` at the top of the [project](https://github.com/KingHavok/dmd-colour-map), then `Download ZIP`, and unpack the file. The page is `index.html` in the folder `site`.
3. **Follow the steps.** [`maps/README.md`](maps/README.md#use-a-map) goes through making the triggers, step by step, and [reads a dump of your own game](maps/README.md#read-your-own-dump) to tell you which frames to use. It also has the test results of every game and the file format.

You draw the masks and make the triggers in your own editor, from your own frames. The project has no coloured frames, no ready-made project files, no ROMs and no pictures from the games.

**Status: in development.** The masks were found and tested automatically on emulated games. None has been tried in an editor, on a PIN2DMD board or on a real machine. If you try one, please say what happened: under [Issues](https://github.com/KingHavok/dmd-colour-map/issues), press `New issue` and choose `Blank issue`.

**Independent project.** The makers of the games, the owners of their names and the makers of Serum, PIN2DMD and PinMAME do not endorse it. The names only say what the masks are for.

## Use it freely, give credit

Use the masks in any colourisation, free or paid. Yours stays yours. Put this line in its build notes, so that others find the project:

> Uses detection masks from DMD Colour Map (https://github.com/KingHavok/dmd-colour-map). The masks are under CC BY 4.0.

The masks and texts are under [CC BY 4.0](LICENSE), with an extra permission: colourisation packs that name the project may be locked and have terms of their own. The programs are under [MIT](LICENSE-CODE). [`LICENSING.md`](LICENSING.md) says it all in one page.

## Layout

```text
maps/             the mask maps, one per game, with screen names and settings
contributed/      masks that people sent in, for any game, not tested yet
site/             the browsable page made from the maps
docs/             decision log: what was decided and why
src/wpcmask/      mask finder and map tools, inventory, capture adapters, labelling, matching and metrics
tools/            makes the page and the tables, prepares a release
tests/            synthetic tests and repository hygiene checks
catalogue/        games, revisions, ROM sets, aliases, sources and exceptions
guides/, recipes/, reports/, schemas/, targets/
                  a separate line of work: hand-checked detection records, begun with Twilight Zone. None is finished
```

## Checks

The checks need Python 3.8 or newer, nothing else and no private inputs. They take several minutes, longer without a C compiler.

```sh
sh scripts/check.sh
```

## What is not here

ROMs, NVRAM, captures, emulator state, third-party artwork and colourisation projects never enter this repository. How a release is checked for them is in the [reports index §3](reports/README.md#3-redaction-rules).
