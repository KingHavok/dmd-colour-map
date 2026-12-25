# For AI coding agents

You are changing this project. If you only want to **use** the masks for someone, read [`site/llms.txt`](site/llms.txt) instead.

## Ask your human first

- Before anything becomes public: a push, a pull request, an issue, a comment. They read it before it goes out.
- Before you change a mask, a trigger or a figure in `maps/*.json`. Those files come from recordings that are not in this repository, so you cannot make them again.
- Before you set `agreed` to `true` in a file for `contributed/`. Only the person who made the masks can agree to the terms.

## Commands

```sh
python3 tools/build_site.py            # after changing maps/, contributed/tried.json, site/*template.* or tools/demo.py
python3 tools/build_site.py --check    # is everything made from them up to date?
sh scripts/check.sh                    # all tests, several minutes. No ROMs needed
PYTHONPATH=src python3 -m unittest tests.repo.test_project tests.unit.test_mapping.PublishedMaps   # enough for masks sent in, screen names and pages
PYTHONPATH=src python3 -m unittest tests.unit.test_mapping.ToyGame      # the mask finder on an invented game: 22 tests, a minute or two
```

Python 3.8 or newer, standard library only. Do not add dependencies.

## Files that are made, so do not edit them by hand

| File | Made from |
|---|---|
| `site/index.html` | `site/home.template.html`, `maps/`, `contributed/tried.json`, `tools/demo.py` |
| `site/masks.html` | `site/template.html` and `maps/` |
| `site/names.html` | `site/names.template.html` and `maps/names/` |
| `site/llms.txt`, `site/games.json`, `site/demo.svg` | `site/llms.template.txt`, `maps/`, `contributed/tried.json`, `tools/demo.py` |
| the PIN2DMD projects to download (`pin2dmd/*.zip`), made when the pages go online and not kept here | `maps/`, `tools/pin2dmd_files.py` |
| the tables in `maps/README.md`, `maps/RESULTS.md`, `docs/try-one-mask.md` and `docs/use-with-pin2dmd.md` | `maps/` |
| the screen names in `maps/*.json` | `maps/names/` |

Screen names are changed in `maps/names/`. The project's name and address are changed with `tools/set_project.py`.

## Rules that are easy to break

- No ROMs, dumps, recordings, NVRAM, game pictures or pack files, in any form, in no commit. Tests use the invented game in `tests/synthetic/`.
- Nothing taken from anyone's colourisation, unless its author agreed to the terms.
- Do not claim more than was tested. Everything so far is "tested on emulated games". Real results go into `contributed/tried.json`, and only if a person made them.
- A published list keeps its mask numbers. A change goes into `maps/CHANGES.md`.
- A new public file must match a line in `publish-allowlist.txt`.
- Plain words on the pages: readers are artists and machine owners, many of them not native speakers.
- Leave `guides/`, `recipes/`, `reports/`, `schemas/` and `targets/` alone unless asked. They are a separate, unfinished line of work and do not describe the maps.

## In a pull request

Say what changed and why, which checks you ran with their result, what you did not test, and that an AI agent wrote it. One subject per request. [`CONTRIBUTING.md`](CONTRIBUTING.md) has the steps for each kind of change, and the terms, which are the same for everyone.
