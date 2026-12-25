# Help out

You do not need to know GitHub or programming. If you came here from a forum, a sentence in that thread is enough, in any language: we ask you first, then put it in for you.

## Small things

- **You tried a mask?** Tell us what happened: [short form](https://github.com/KingHavok/dmd-colour-map/issues/new?template=tried.yml). "M02 shows another code" is just what we need. It goes on the [web page](https://kinghavok.github.io/dmd-colour-map/#games) with your nickname, if you like.
- **A screen has a wrong name?** [Give us the number and the better name](https://github.com/KingHavok/dmd-colour-map/issues/new?template=name.yml).
- **A game is missing?** [Ask for it](https://github.com/KingHavok/dmd-colour-map/issues/new?template=wanted.yml).

The forms need a GitHub account, which is free. What you write there is public.

## Send in masks

Masks for **any pinball game with a dot matrix display** are welcome: Williams and Bally, Data East, Sega, Stern, Gottlieb, Capcom and others. Send only masks you made yourself, or have the author's OK to share. The first 13 lists are for WPC games only because the project began there. Five masks are welcome too, it need not be a whole game.

- **With the form:** [Send in masks](https://github.com/KingHavok/dmd-colour-map/issues/new?template=masks.yml).
- **With a pull request:** add a file to [`contributed/`](contributed/README.md#the-files). Name your tool in `how`, and set `agreed` to `true` once the author of the masks has agreed to the terms below.
- **Without an account:** someone who has one can send them for you, once you agree to [the terms below](#what-you-agree-to).

We need to know:

1. The game, its maker and the ROM version you worked with.
2. For each mask: the dots it compares, as rectangles (left, top, width and height in dots), and which screen it recognises. A mask in a Serum editor marks the dots to ignore: if you give those, say so.
3. The tool you used, and the codes it showed, if you have them.
4. How you found the mask, and what you tried it on.
5. The name or nickname you want to be thanked by.
6. That you agree to [the terms below](#what-you-agree-to). The form has ticks for this. In a pull request, `"agreed": true` in your file says it.

**What happens then?** Your masks go into [`contributed/`](contributed/README.md), with your name or nickname, marked as not tested yet. They are kept apart from the tested lists in [`maps/`](maps/README.md), so that everyone knows which is which. For a WPC game we can try them with the same tests as our own. Those that make its list better move into it. The tests cannot read games on other systems yet, so masks for those stay in `contributed/` until they can.

## What you agree to

By sending masks, text, drawings or code in any way, you confirm that

- you made them yourself and are free to share them on these terms, or their author agreed to these terms. Masks from your own colourisations are welcome;
- masks, text and drawings go out under [CC BY 4.0 with the extra permission for colourisation packs](LICENSING.md), and code under [MIT](LICENSE-CODE);
- naming the project, with its link, is enough credit for you.

You keep your rights in what you send, but you cannot take these licences back later: others may already rely on them.

If you add files yourself, your commit shows a name and an e-mail address to everyone. You may use a nickname, and GitHub can hide your address.

## Please do not send

- masks or codes taken from someone else's colourisation, unless its author agreed to the terms above;
- ROMs, dumps, recordings, screenshots, videos or artwork from a game, or project and pack files;
- code copied from other programs.

## Code

Python 3.8 or newer, standard library only. You need no ROMs: the tests bring an invented game. This runs the mask finder on it:

```sh
PYTHONPATH=src python3 -m unittest -v tests.unit.test_mapping.ToyGame
```

All checks: `sh scripts/check.sh`. That is many more tests than the one above, and slower without a C compiler. "Skipped" is normal for some of them. This repository is where the work happens, and pull requests are merged here. Only the recordings of the games are kept apart, because they cannot be shared.

Jobs that would help, from small to large:

| Job | Where | Done when |
|---|---|---|
| A command `demo` that shows the finder at work on the invented game: one command in, masks out | `src/wpcmask/cli.py`, `tests/synthetic/toygame.py` | it runs from a fresh download, with a test |
| A `pyproject.toml`, so that people can install the program and type `wpcmask` | top folder, and a line in `publish-allowlist.txt` | `pip install .` works, still without dependencies |
| A search field for the ROM set, such as `ww_l5` | `site/template.html` | the set name finds game and version |
| A starter file for the Serum editor with all masks of a game in it, as [there is for PIN2DMD](docs/use-with-pin2dmd.md#load-the-ready-made-project), so that nobody has to draw them | new, from `maps/*.json` | **already begun:** we have test files for all 13 games that open right in PPUC Colorizing DMD 4.0.0. We have asked its makers and want to hear from them before we share these. So please ask here before you begin one of your own |
| Read dumps of other sizes (128 × 16, 192 × 64), the first step towards other makers' games | `src/wpcmask/find.py` (`read_text`, and the size at the top) and `src/wpcmask/mapuse.py` | a dump of an invented game of that size can be read |

**A pull request, step by step.** Fork the project on GitHub, download your fork with `git clone` or GitHub Desktop, and make a branch for one subject. Make your change as below and run the commands in the top folder of the project. Then commit all changed files, also those that the program wrote, push them, and open the pull request on GitHub. What to change:

- **Masks:** add your file to [`contributed/`](contributed/README.md#the-files), check it with the command given there. In its README, add a line under "Masks sent in, not tested yet" with the file, the game, its maker and the versions, and your name or nickname under "Thanks". If yours is the first file, take out the sentence "No masks have been sent in yet."
- **A screen name:** change it in `maps/names/`, then run `python3 tools/build_site.py`. That also puts it into the map and the pages, so your request shows changes there too. If the entry has `"unsure": true` and you know the screen, take that out as well.
- **A page:** the front page is `site/home.template.html`, the mask list is `site/template.html`, the names are `site/names.template.html`, and "New to this?" is `site/start.html`. Change the text there, not in `site/index.html`, `site/masks.html` or `site/names.html`, then run `python3 tools/build_site.py`.
- **Code:** add a test. A new file must match a line in `publish-allowlist.txt`, so add a line if none fits.

Run `python3 tools/build_site.py --check`. For masks, names and pages these tests are enough: `PYTHONPATH=src python3 -m unittest tests.repo.test_project tests.unit.test_mapping.PublishedMaps`. On Windows write `python` instead of `python3`, and set `PYTHONPATH` on a line of its own first, as [shown here](contributed/README.md#the-files). Say in the request what you changed, what you checked and what you did not test.

For anything large, [open an issue](https://github.com/KingHavok/dmd-colour-map/issues) first, so that nobody works for nothing.

## With an AI assistant

Fine, under the same terms. You are the one who contributes, so:

- read and understand what you send, and say that an AI helped;
- say what was not tested. Never let it report a test that nobody made;
- masks that an AI worked out are welcome if you tried them on a recording of the game and say how;
- one subject at a time, no floods.

Point your assistant to [`llms.txt`](https://kinghavok.github.io/dmd-colour-map/llms.txt) to use the masks, or to [`AGENTS.md`](AGENTS.md) to change the project.
