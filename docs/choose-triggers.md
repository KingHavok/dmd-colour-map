# Which triggers to make, and which to leave out

This goes for both tools. The steps for each are in [Use the masks with Serum](use-with-serum.md) and [Use the masks with PIN2DMD](use-with-pin2dmd.md). The [web page](https://kinghavok.github.io/dmd-colour-map/masks.html) shows the warnings and shares for each screen. The words in `this type` are names in the data files, [explained here](../maps/FORMAT.md).

**How many are there?** Without the often wrong ones, and counting those that several screens share only once, a full list for one version has from about 145 triggers (Strike Master) to 670 (Twilight Zone) in Serum, and from about 115 to 630 in PIN2DMD, where many need two keyframes. In The Addams Family up to a fifth of them are for some versions only, in Twilight Zone about a tenth. The figures in the test results are for full lists, so fewer triggers catch less.

## Which first

- Make first the triggers that came up most often in the tests. The web page says it for each trigger when you open its screen (“Fired 976 times in the test”), and our program below puts them first under each mask. If one fired in fewer than one in ten of the times its screen came up, leave it for last. It is for something rare: a setting or value, such as one number of credits, or one of the many pictures that some screens show, such as Doctor Who's 31. How often the screen came up is the second number beside its name on the web page, as in “144 of 144”, with `All versions` chosen.
- Screens that list the same mask and code share one trigger and its colours: make it once.
- A trigger without a mask (`"mask": null`) compares the whole picture and takes no place in the list of masks.
- If a code is not in your dump, the screen is rare, or it belongs to another version or setting (`only_in`). Play more, or add a dump of that version.

To get one list for your version, use the program: [read your own dump](read-your-dump.md) tells how to run it. Under each mask, the triggers that fired most come first. At the end it names the triggers listed for other versions only. If your dump shows one of those, make it too: a setting such as coins or free play can bring it up on your version.

```sh
PYTHONPATH=src python3 -m wpcmask map list maps/white-water.json --version L-5 --tool pin2dmd
```

## Often wrong: leave them out at first

Some triggers came up on a wrong screen for more than 10% of the time they fired, because two screens look the same there for a moment. The web page marks them "Often wrong". Leave them out at first. The other triggers of the same screen do nearly all the work: in every game you lose fewer than 1 in 1,000 screen appearances.

**Seven screens are different and need theirs.** Make those, and choose colours that also suit the screens they are mistaken for, which the web page names:

- The Getaway's 1 is caught in 97% of its appearances with them and 43% without (for PIN2DMD 96% and 67%), and Black Rose's 47 in 100% and 30% (Serum only).
- The Addams Family's 62 is matched for 90% of its time with it and for 3% without (for PIN2DMD 92% and 5%), and its 12 and 23 lose about a sixth of their time without theirs, 23 nearly half in L-2.
- Black Rose's 79 has no other, and nor has Twilight Zone's 132 in PIN2DMD.

Of the screens whose often wrong triggers you leave out, two are then matched for much less of their time: Creature's 36 for 73% instead of 91% (for PIN2DMD 75% instead of 93%), and White Water's 11 for 79% instead of 99% (Serum only).

## If the score stays without your colours

In some games it may. Take a frame of it from a dump of such a game and make one more trigger, with a mask that the map lists for the score. That takes no further mask. Some of the dots that the mask compares must be lit in that frame: if all of them are dark, the trigger matches many other screens. If scores are still missed, try another of the masks listed for the score.

It happens mostly with an unusual number of credits or a half credit (see [Limits](../maps/METHOD.md#limits)). In the test recordings of five games, the best such trigger, made from the first score display that the Serum list missed in a recording, would have caught about three quarters of all those missed in it.

## Frame by frame

`test.time` says for how much of a screen's time a trigger matches: where it is low, colour the rest frame by frame. A display that is completely dark counts as not caught, because no mask can tell it, so a screen that flashes can stay near 55% with nothing missing.

For those frames, use the screen's `frame_mask`. It hides only what changes from game to game, such as scores and timers, so that one coloured frame serves every game. Its `hide` rectangles are the dots to ignore, the reverse of `keep`.

- Where nothing is hidden and `also_on` names other screens, one coloured frame serves them all.
- If `right` is below 90, some of its frames also match other screens. Those are mostly moments when both show the same picture or an almost empty one: leave them out, or colour them so that they suit both.
- If `test` is below `test_without`, compare the whole frame instead.
- PIN2DMD compares one bit plane of the frame, so for it `right_pin2dmd` counts, where given. More on that in [its steps](use-with-pin2dmd.md#frame-by-frame).

## Mind the limit

Trigger masks and frame masks share one list: 64 in the Serum editors, and 25 that you can pick in PIN2DMD's. Together they are often more, so draw frame masks only for the screens you colour that way.

If the trigger masks alone fill the list, as they do for PIN2DMD in most games, leave out one from its end, with its triggers, for each frame mask you want: the last five add little (those before them can add more), but in The Getaway keep M22, without which 94% of the screen appearances are caught, not 99%. Decide that before you draw them. On a PIN2DMD board, put no frame mask in the last place, number 24 in the editor: [it may not work there](use-with-pin2dmd.md#how-many-masks-does-your-board-take). PIN2DMD has [another way](use-with-pin2dmd.md#frame-by-frame) too.
