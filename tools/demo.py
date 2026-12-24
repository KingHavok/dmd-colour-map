"""The invented game "Night Ferry": the screens drawn for the web page and the README, and the codes they really give.

Nothing here comes from a game. A picture is 32 rows of 128 letters. The letter says how bright a dot is and, for the
coloured version, its colour (``INK``). ``tools/build_site.py`` puts the pictures into the pages and draws ``site/demo.svg``.
"""
import os
import re
import sys
from html import escape

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from wpcmask import find, keys  # noqa: E402

WIDTH, HEIGHT = 128, 32
# letter: (brightness 0 to 3, colour)
INK = {".": (0, "#000000"), "w": (3, "#f4f7ff"), "W": (2, "#aebbd6"), "g": (1, "#5b6b88"), "r": (3, "#ff4b3e"), "R": (2, "#c02a2a"), "y": (3, "#ffd84a"), "Y": (2, "#e09a1f"),
       "b": (2, "#2f8fff"), "n": (1, "#1c4fa8"), "c": (3, "#5fe0ff"), "C": (2, "#25a9c9"), "o": (3, "#ff9d2e"), "p": (3, "#ff6bd6"), "P": (2, "#a64bd8"), "l": (3, "#8dff6a"), "L": (2, "#37b24d")}

FERRY = """
.............rrrr.................
.............rwwr..YY.............
.............rrrr.................
.............RRRR.................
.........wwwwwwwwwwww.............
.........wyywyywyywyw..g..........
.........wyywyywyywyw..g..........
......wwwwwwwwwwwwwwwwww..........
......wbbwbbwbbwbbwbbwbw..........
......wbbwbbwbbwbbwbbwbw....g.....
..WWWWWWWWWWWWWWWWWWWWWWWWWWWW....
..rrrrrrrrrrrrrrrrrrrrrrrrrrrrrr..
...RRRRRRRRRRRRRRRRRRRRRRRRRRRR...
....nnnnnnnnnnnnnnnnnnnnnnnnnn....
"""
LIGHT = """
..............yyyy................
...ggYYYYYyyy.yyyy.yyyYYYYYgg.....
.....gggYYYyy.yyyy.yyYYYggg.......
.............wwwwww...............
..............rrrr................
..............rrrr................
..............wwww................
.............wwwwww...............
.............rrrrrr...............
.............rrrrrr...............
.............wwwwww...............
............wwwwwwww..............
............rrrrrrrr..............
..........gWWWWWWWWWWg............
........ggWWWgWWWWgWWWgg..........
"""
MOON = """
...yyy..
..yyY...
.yyY....
.yyY....
.yyY....
.yyyY...
..yyyyy.
...yyy..
"""
STARS = ((8, 3, "W"), (20, 6, "g"), (29, 2, "g"), (37, 8, "W"), (57, 15, "g"), (64, 3, "g"), (70, 19, "W"), (47, 21, "g"), (13, 8, "g"))
SMALL = {"A": "0e11111f111111", "B": "1e11111e11111e", "C": "0e11101010110e", "D": "1e11111111111e", "E": "1f10101e10101f", "F": "1f10101e101010", "G": "0e11101713110f", "H": "1111111f111111", "I": "0e04040404040e",
         "K": "11121418141211", "L": "1010101010101f", "M": "111b1515111111", "N": "11191513111111", "O": "0e11111111110e", "P": "1e11111e101010", "R": "1e11111e141211", "S": "0f10100e01011e", "T": "1f040404040404",
         "U": "1111111111110e", "V": "11111111110a04", "W": "1111111515150a", "Y": "11110a04040404", " ": "00000000000000", ",": "00000000040408", "!": "04040404040004",
         "0": "0e11131519110e", "1": "040c040404040e", "2": "0e11010204081f", "3": "1f02040201110e", "4": "02060a121f0202", "5": "1f101e0101110e", "6": "0608101e11110e", "7": "1f010204080808", "8": "0e11110e11110e", "9": "0e11110f01020c"}
BARS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def put(rows, x, y, art):
    for j, line in enumerate(art.strip("\n").split("\n")):
        for i, ink in enumerate(line):
            if ink != "." and 0 <= x + i < WIDTH and 0 <= y + j < HEIGHT:
                rows[y + j][x + i] = ink


def small(rows, x, y, text, ink):
    for ch in text:
        for j in range(7):
            bits = int(SMALL[ch][2 * j:2 * j + 2], 16)
            for i in range(5):
                if bits >> 4 - i & 1:
                    rows[y + j][x + i] = ink
        x += 6


def big(rows, right, y, text, ink, shade):
    """Digits of 7 x 11 dots with strokes two dots wide, up to the column ``right``."""
    x = right - sum(8 if ch != "," else 3 for ch in text) + 1
    for ch in text:
        if ch == ",":
            for i, j in ((0, 10), (0, 11), (0, 12)):
                rows[y + j][x + i] = shade
            x += 3
            continue
        for part in BARS[ch]:
            x0, y0, x1, y1 = dict(a=(0, 0, 7, 2), b=(5, 0, 7, 6), c=(5, 5, 7, 11), d=(0, 9, 7, 11), e=(0, 5, 2, 11), f=(0, 0, 2, 6), g=(0, 4, 7, 6))[part]
            for j in range(y0, y1):
                for i in range(x0, x1):
                    if ch in "14" or (i, j) not in ((0, 0), (6, 0), (0, 10), (6, 10)) or ch == "7" and j == 10:
                        rows[y + j][x + i] = shade if j > 7 else ink
        x += 8


def sea(rows, step, inks="bnC"):
    for x in range(WIDTH):
        k = (x + step) % 12
        rows[28 + (k in (0, 1, 2, 3) and -1 or 0) + (k in (6, 7, 8, 9) and 1 or 0)][x] = inks[0]
        if (x + 2 * step) % 7 < 3:
            rows[31][x] = inks[1]


def score(points, step, last="BALL 2"):
    rows = [["."] * WIDTH for _ in range(HEIGHT)]
    for x, y, ink in STARS:
        rows[y][x] = ink
    put(rows, 43, 3, MOON)
    sea(rows, step)
    for y in range(24, 28):                 # the hull hides the waves behind it
        for x in range(6, 36):
            rows[y][x] = "."
    put(rows, 3, 12, FERRY)
    big(rows, 124, 3, "{:,}".format(points), "y", "Y")
    small(rows, 124 - 6 * len(last) + 1, 18, last, "c")
    return ["".join(r) for r in rows]


def storm(seconds, step):
    rows = [["."] * WIDTH for _ in range(HEIGHT)]
    for n in range(26):                     # rain
        x, y = (n * 37 + 46 + step * 2) % 84 + 42, (n * 11 + step * 5) % 27
        for k in range(2):
            rows[y + k][x - k] = "n"
    sea(rows, 3 * step, "bnC")
    put(rows, 3, 12, LIGHT)
    for y in range(1, 10):
        for x in range(45, 97):
            rows[y][x] = "."
    small(rows, 46, 2, "STORM", "p")
    small(rows, 46, 12, "GET HOME", "w")
    for y in range(2, 17):
        for x in range(104, 126):
            rows[y][x] = "."
    big(rows, 124, 4, "%02d" % seconds, "l", "L")
    return ["".join(r) for r in rows]


BOX = (3, 12, 27, 23)       # the mask: left, top, right, bottom. Over the cabin, clear of the waves
AMBER = ("#2a1d14", "#7a4312", "#cf7a1f", "#ffa032")        # the four brightness levels, as an orange display shows them
WRONG = {"y": "l", "Y": "L", "c": "p", "r": "Y", "R": "g", "w": "P", "W": "p", "b": "R", "n": "r", "o": "c"}        # the colours of some other screen


def dots(rows):
    """A picture as the programs hold it: two bits per dot."""
    pic = 0
    for y, row in enumerate(rows):
        for x, ink in enumerate(row):
            pic |= INK[ink][0] << 2 * (y * WIDTH + x)
    return pic


def codes(rows, box=BOX):
    """The Serum code of the whole picture and of the part in the box, worked out as for the real lists."""
    pic = dots(rows)
    return ["%08X" % keys.serum(pic, area) for area in (find.ALL, find.rect(*box))]


def pack(rows):
    """A picture in few letters: how often, then which."""
    return re.sub(r"(.)\1*", lambda m: (str(len(m.group())) if len(m.group()) > 1 else "") + m.group(1), "".join(rows))


def film():
    """What the page plays: the score screen in two versions of the game, then the other screen. Each frame: screen, version, picture, and the
    codes of the whole picture, of the mask and of the bad mask."""
    points, out = 1250000, []
    for step in range(22):
        out.append(("ferry", "A" if step < 11 else "B", score(points, step, "BALL 2" if step < 11 else "PLAYER 1")))
        points += (0, 10, 10, 340, 10, 0, 5000, 10, 110, 10)[step % 10] if step else 0
    out += [("storm", "B", storm(20 - step // 2, step)) for step in range(14)]
    return dict(box=BOX, bad=BAD, inks={k: list(v) for k, v in INK.items()}, wrong={k: INK[v][1] for k, v in WRONG.items()}, amber=AMBER,
                frames=[[name, version, pack(rows)] + codes(rows) + codes(rows, BAD)[1:] for name, version, rows in out])


def paths(rows, how, box=BOX):
    """The lit dots of a picture as SVG paths, one per colour, in runs. ``how``: orange, mask (all but the box dimmed), colour or wrong."""
    by = {}
    for y, row in enumerate(rows):
        x = 0
        while x < WIDTH:
            def fill(at):
                level, colour = INK[row[at]]
                inside = box[0] <= at < box[2] and box[1] <= y < box[3]
                return None if not level else AMBER[level] if how == "orange" or (how == "mask" and inside) else "#4a3626" if how == "mask" else INK[WRONG.get(row[at], row[at])][1] if how == "wrong" else colour
            now, start = fill(x), x
            while x < WIDTH and fill(x) == now:
                x += 1
            if now:
                by.setdefault(now, []).append("M%d %dh%dv1h-%dz" % (start, y, x - start, x - start))
    return "".join('<path fill="%s" d="%s"/>' % (colour, "".join(d)) for colour, d in sorted(by.items()))


def display(n):
    """Picture ``n`` of ``STILLS`` in dots, one unit each. The dark lines between the dots lie over it."""
    how, rows, box, _ = STILLS[n]
    out = '<defs><pattern id="gap%d" width="1" height="1" patternUnits="userSpaceOnUse"><path d="M0 .92H1M.92 0V1" stroke="#120d0b" stroke-width=".16"/></pattern></defs>%s<rect width="128" height="32" fill="url(#gap%d)"/>' % (n, paths(rows, how, box or BOX), n)
    if box:
        out += '<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="#5fe0ff" stroke-width=".7"/>' % (box[0] - .6, box[1] - .6, box[2] - box[0] + 1, box[3] - box[1] + 1)
    return out


BAD = (17, 16, 21, 19)      # a bad mask: so small that the ferry and the lighthouse look the same in it
STILLS = (("orange", score(1250000, 0), None, "The game only sends orange dots, and the score keeps changing. So the same screen never looks quite the same."),
          ("mask", score(1251340, 3), BOX, "So compare only a part that stays the same. That box is a mask."),
          ("colour", score(7890120, 6, "PLAYER 1"), BOX, "Now the software knows the screen, and your colours come up: with any score, and in any ROM version that draws this part the same way."),
          ("wrong", storm(17, 5), BAD, "This box is too small. Two screens look the same in it, so one of them comes up in the colours of the other."))


def still(n):
    """One of the four pictures that explain a mask, as SVG for the page."""
    return '<svg viewBox="-2 -2 132 36" role="img" aria-label="%s"><rect x="-2" y="-2" width="132" height="36" fill="#120d0b"/>%s</svg>' % (escape(STILLS[n][3], True), display(n))


def picture():
    """The four together, as one SVG file for the README, which has the words below it: in the picture they would be too small on a phone."""
    w, h, out = 430, 119, []
    for n in range(len(STILLS)):
        x, y = 10 + n % 2 * (w + 20), 10 + n // 2 * (h + 46)
        out.append('<g transform="translate(%d %d)"><rect width="%d" height="%d" rx="6" fill="#120d0b"/><g transform="translate(7 7) scale(3.25)">%s</g><text x="2" y="%d">%d</text></g>' % (x, y, w, h - 1, display(n), h + 27, n + 1))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 332" font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="28" font-weight="700" fill="#1d1b2e" role="img" aria-label="%s">\n'
            '<rect width="900" height="332" rx="10" fill="#f4f3f8"/>\n%s\n</svg>\n' % (escape(" ".join("%d. %s" % (n + 1, s[3]) for n, s in enumerate(STILLS)), True), "\n".join(out)))
