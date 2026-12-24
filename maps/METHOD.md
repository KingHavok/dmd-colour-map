# How the masks were found and tested

## How they are made

1. Each version of a game is recorded in emulation: played with random but repeatable button and switch presses, left in attract mode, and made to show every screen number in turn. A recording holds each picture and the game's own screen number. Where a screen was called up on purpose and the game kept another number in memory, the recorder marks the number as unknown, and that stretch counts for no screen. Some games are played on machines that have been in use: with free play, with many credits or a half one, and with other high scores, so that no mask takes those for fixed. Every game starts alike, so what a recording shares with another one of its version from the start counts once.
2. [`find.py`](../src/wpcmask/find.py) finds, for each screen, the areas that stay the same from game to game and from version to version, and tries the rectangles that fit in them. Where one rectangle is not enough to tell the screen from others, it puts up to four together. Every version that shows the screen counts the same, unless it shows it for less than a tenth as long as the others. Such a version, like one that is much worse covered than the others, is then searched by itself. A screen that is reached by playing, for 5 seconds or more in all, goes by that: what it showed only when called up on purpose counts a quarter, and nothing that other screens show in play. An old picture that stays up under a new number belongs to the screen before it. For an area that is lit evenly, such as a solid block, only pictures count that also show everything else that stays the same in that look of the screen.
3. Each candidate is compared with every recorded picture of every version. It is dropped if another screen looks the same through it for more than 0.1 s, or 0.2% of the time the look itself was up, in any version.
   - Two things are not counted: a screen drawn over this one, under which it is still partly up in that version, and a picture of another screen that shows the whole look, because no mask could tell those apart.
   - But whatever the picture, a trigger (a mask with one look) is dropped if it matches for more than a fifth of the time of any screen it is not listed for, in any version. The score is up for hours, so a small part of its time can be all of a rare screen's. The same goes for all the triggers of a screen taken together. If they are over the limit, some are left out: they are added one by one in two orders, the best first or those that take least first, and what catches more is kept. This limit holds for each other screen by itself, not for all of them in sum, and the sum is not checked for `serum_shape`.
   - The one exception is a screen drawn over this one: there the trigger may fire for longer, which `also_shows` tells. Moments in which the picture before may still be up are left out here, unless the other screen lasts hardly longer than that.
   - Nor may a mask rest on a detail that unlike screens share, such as a border or a solid block.
   - For PIN2DMD the same is checked for each bit plane, and a larger mask is tried where a plane does not tell the screens apart.
   - Where a screen would get no mask for most of its time, one that matches others for up to 2%, then up to 10% of the look's time is kept. If the screen would still have next to nothing, a mask may even take over short screens, as long as all the time it takes in this way is less than 10% of the look's time, for each kind of code, and one that is often wrong is kept if there is nothing better. Its `right` figure shows how often, and `fills` names the screens that lose more than half of their time to it.
4. It picks one short list of masks, the first 25 of them for PIN2DMD and then up to 64 for Serum, that covers the most screens in the most versions, then the fewest triggers for each screen.
   - A trigger that fires on no other screen, except one drawn over this one, counts half as much again as one that does, if its look is up for a fifth of the screen or more. A shorter one is often just a score that by chance did not come up elsewhere.
   - A screen or a version that would be left out gets its best mask while the list has room, even if that catches little. For PIN2DMD a screen left with nothing even takes the place of a mask that only tells others apart. If a trigger also matches a second screen, `also_on` names that screen, and the trigger is listed there too if the screen has a use for it.
   - The score stands for many moments of a game, so it gets a trigger for each line that is up for 0.3% of its time, as long as a mask in the list shows it: that costs no place. For any other screen, every mask in the list is tried on the pictures that no trigger catches yet, if they make up 5% of its time in some version.
   - Once the masks are chosen, they are tried once more on all that is not caught yet. One more trigger for a mask in the list costs no place, so there it is enough if it adds 1% to a screen, time and appearances on average, or less on the score and on the numbers in `sequences`, which stand for many pages. The masks stay the same and so do the rules, but the triggers are chosen anew: one may be replaced by others, and a mask that is then of no use is left out.
   - What a screen drawn over the score has in common with it, such as the last zero, is the score's alone if the screen has anything of its own to show: a trigger for it would fire all through play.
   - A trigger right for less than 95% is dropped if, in every version, the others alone lose no more than 1% of the screen's appearances and, with surer ones added in its place, less than 5% of its time. The 5% is for all that are dropped from a screen together. Dropped too is one that rests on a few chance pictures: seen in four recordings at most, in fewer than half of the screen's, and within two dots of another screen.
   - It then searches again, without the parts that led nowhere, for pictures that no mask catches yet or only one that fires on other screens too.
5. Where a trigger misses a version that shows its screen, it works out whether any shared mask is possible at all: the dots that both versions have in common are compared with every other screen. If those dots are not enough, no mask made of them is. If they are, it looks for a mask among them, of as many rectangles as it takes. What the versions have in common is tried even if another screen shows it too. Such a mask can be listed, but it is no proof against one that tells the two screens apart. For PIN2DMD the proof is repeated with single bit planes. A mask that serves some versions only, although a shared one is not ruled out, is then left out of the list, unless the other versions do not need it, and so is one that adds less than a tenth of the screen. The screen is searched again for something that its versions share. If that costs a version a quarter of the screen or more, or leaves it with nothing, the masks that did it come back, marked `not found`. The same goes for a version in which they told most of the screen from every other one and now a quarter less.
6. [`mapping.py`](../src/wpcmask/mapping.py) scores the result on other recordings. A screen that came up three times or more in play, in one version, is scored there by play alone.

```sh
PYTHONPATH=src python3 -m wpcmask map make the-addams-family --build RECORDINGS --test OTHER_RECORDINGS --out maps/the-addams-family.json
python3 tools/build_site.py
```

With our recordings this took from two minutes to several hours a game. With one job at a time, memory peaked between about 1 GB (Strike Master) and 21 GB (Twilight Zone). Each further job of `--jobs`, which is 4 unless you say otherwise, adds to that, so begin with `--jobs 1`.

The search tries thousands of masks, but not every possible one, so another run can come up with others. With `--earlier OLD_MAP.json` it tries the masks of a finished map too, and those that people use already can stay in the list if they do as well as new ones.

The recordings and the ROMs are not in this repository. The emulator changes that make the recordings are not here either: they change files under the emulator's own, older licence, so this project's licences cannot cover them.

## Add a version

1. **Settings.** Add the version to its game in [`settings.json`](settings.json). `games` has one entry per game, named after its title in the [catalogue](../catalogue/):

   | Field | Meaning |
   |---|---|
   | `versions[].set`, `revision`, `revision_id` | The ROM set, its version name, and the catalogue entry it belongs to. |
   | `versions[].screen_number_at` | The memory address where the program keeps its screen number. |
   | `versions[].numbers` | Only if this version numbers its screens differently: `[first, last, new first]` for each run of numbers. |
   | `alike` | Groups of numbers that are variants of one screen, such as the score with one or two players. |
   | `apart` | Dracula and The Party Zone only: pairs of number lists that never share a look, although one number briefly shows the other's picture. |
   | `sequences` | Numbers that run through pages, some of them those of other screens, such as the attract sequence. |
   | `weights` | Numbers that count more than once when masks are ranked. |
   | `split` | Dracula only: one number that covers many scenes, and what tells them apart. |
   | `pages` | Hurricane and The Party Zone only: a page that several screens show in turn, or that no trigger of its screen would cover, which gets a `number` of its own. `keep` is the rectangle that tells it, `lit` the CRC-32 of the display's 1024 bytes with 1 for each lit dot in the rectangle and 0 for the rest. |
   | `leftovers` | White Water only: screens that take turns with the picture before when they are called up on purpose. In those recordings a picture does not count for them if one of its bit planes came up first under another number, or in only one of the times the screen was up: the screen's own picture before it stands for it, or no screen if that is not back within 0.2 s. What is first drawn while the number is unknown, or in the last 0.2 s before it changes, may still be the screen's own. |
   | `play_only` | Screens that show something else when they are called up on purpose than in play, often because they are drawn over whatever was up before. Those recordings do not count for them, only play does. |
   | `not_screens`, `nobody`, `late` | Only if the game differs from `common`. |

   `common` holds what applies to every game that does not set its own list, which then takes the place of the common one. `nobody` are numbers that mean no screen effect is running, or one that draws nothing itself, such as 105 of Twilight Zone: what is up then counts neither for nor against a trigger. `not_screens` are the numbers that get no entry in a map: those in `nobody`, which must be named here too, and also 31 of Dracula, which `split` divides, and 60 of Hurricane, which was never up for longer than 0.3 seconds. `late` are numbers that are set long before their screen is drawn, such as the operator menu's: they count only from the first new picture on, not counting what the old screen still draws in the first 0.2 seconds.
2. **Recordings.** Put them in a folder named after the ROM set, inside one folder for finding and another for testing. A run that calls up screen 57 on purpose is named `sweep-1057.bin`, `sweep-2057.bin` and so on: any number of thousands, then the version's own screen number. Any other name ending in `.bin` counts as play. A recording is a row of 1032-byte records, one for each new picture and one whenever the screen number changes, with numbers low byte first:

   | Bytes | Content |
   |---|---|
   | 4 | Time in ms. |
   | 1024 | The 128×32 dots, row by row, 2 bits per dot, the leftmost dot in the lowest bits. |
   | 1 | The screen number. |
   | 1 | The screen number before it. |
   | 2 | Milliseconds since the number changed, 65535 at most. |

   The bit planes that the machine sent can go beside it in a `.raw` file, as 1540-byte entries: the index of the record (4 bytes), then the three single-bit pages of 512 bytes each, the newest first, the leftmost dot in the lowest bit. Only records whose three pages all differ need one.
3. **Names.** Name new screens in [`names/`](names/).
4. Run the commands above, then `sh scripts/check.sh`.

## Limits

- The figures are averages. A few screens have only triggers that are often wrong, and some rest on a handful of appearances: look at `right` and `test`.
- High scores, credits, free play and the number of players change what a screen shows. The recordings vary them, but not every line that a machine can show was seen. Many score triggers read the line with the credits, so an unusual number of credits, a half credit, or the dot that some games put after the credits while the machine has a fault to report, can leave the score without one. In emulation some games report a fault that a real machine in good order does not have, so their scores were mostly recorded with that dot. The test shows what this costs: machines set up with many credits or a half one, and with other high scores, had 14% of the appearances, but 62% of those that the Serum lists missed and 53% of those that the PIN2DMD lists missed. White Water and Hurricane lose most: there 81% and 87% were caught on such machines, against 99.7% and 99.8% on the others. [If the score stays without your colours](../docs/choose-triggers.md#if-the-score-stays-without-your-colours) says how to close such a gap.
- Random play does not reach everything. Late or rare game modes may only have been seen when called up on purpose, or not at all.
- Each version was recorded with its own factory settings, and some differ, for example free play in one and coins in another, which changes the line under the score. So a trigger marked for some versions may also serve another version set up that way. Use every trigger you have a frame for, whichever version it names.
- Prototypes, modified programs and tournament editions are left out. So are two coin-play editions, Twilight Zone 9.4CH and White Water LH-6 Coin Play, and the Pinball FX edition of The Party Zone F-4. The maps were not tested on any of them.
- Leaving out masks that serve some versions only costs a little: a screen may be caught for less of its time than a list for one version could.
- `apart` and `could_share` go by the pictures recorded and the rules above. They are a proof for those pictures, not for the program itself.
- The recordings hold the four-level picture PinMAME puts out, and the bit planes the program draws. Hardware that builds its picture differently may need other codes. The masks themselves should carry over.
- A screen that is only a moving picture, or that looks the same as another, may have no mask of its own.
