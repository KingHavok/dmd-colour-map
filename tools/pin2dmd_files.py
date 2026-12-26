"""Make a project file for the PIN2DMD editor from a mask list, so that nobody has to draw the masks.

    python3 tools/pin2dmd_files.py maps/fish-tales.json [OUT.zip]

The download holds one folder with three files:

- ``GAME-pin2dmd.xml``, a project with the PIN2DMD masks of the list in the first places and nothing else: no keyframe, no scene, no picture;
- ``stand-in.txt.gz``, an invented recording of two frames, because the editor of June 2023 cannot open a project that has none;
- ``README.txt``, how to load it.

``tools/build_site.py --publish`` makes one for every game when the pages go online, so these files are always made from the lists of that day.
They are not kept in the repository. The palette is the usual one of 64 colours, worked out here. No recording of a game is needed.
"""
import base64
import gzip
import io
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from wpcmask import project  # noqa: E402

WIDTH, HEIGHT = 128, 32
PLACES = 25                       # what the counter in the window of the editor can reach
RECORDING = "stand-in.txt.gz"
WHOLE = [[0, 0, WIDTH, HEIGHT]]   # a mask nobody has drawn yet: the editor compares every dot


def name(game):
    return game + "-pin2dmd"


def address(game):
    """Where the download is online."""
    return project.PAGE + "pin2dmd/" + name(game) + ".zip"


def bits(boxes):
    """A mask as the editor keeps it: a bit for each dot to compare, row by row, the first dot of eight in the highest bit."""
    out = bytearray(WIDTH * HEIGHT // 8)
    for left, top, right, bottom in boxes:
        for y in range(top, bottom):
            for x in range(left, right):
                out[(y * WIDTH + x) // 8] |= 128 >> x % 8
    return base64.b64encode(bytes(out)).decode("ascii")


def palette():
    """64 colours in the order of the old EGA cards: a strong and a weak bit for each of red, green and blue."""
    return [tuple(170 * (n >> k & 1) + 85 * (n >> k + 3 & 1) for k in (2, 1, 0)) for n in range(64)]


def masks(data):
    return [m for m in data["masks"] if "pin2dmd" in m["for"]]


def xml(data):
    """The project, laid out as the editor itself writes it."""
    rows = ["<project>", "  <version>2</version>", "  <inputFiles>", "    <string>%s</string>" % RECORDING, "  </inputFiles>", "  <palettes/>", "  <paletteMap>", "    <entry>", "      <int>0</int>",
            "      <palette>", "        <name>pal0</name>", "        <numberOfColors>64</numberOfColors>", "        <index>0</index>", "        <colors>"]
    for colour in palette():
        rows += ["          <rgb>"] + ["            <%s>%d</%s>" % (part, value, part) for part, value in zip(("red", "green", "blue"), colour)] + ["          </rgb>"]
    rows += ["        </colors>", "        <type>DEFAULT</type>", "      </palette>", "    </entry>", "  </paletteMap>", "  <recordingNameMap/>", "  <palMappings/>", "  <scenes/>", "  <bookmarksMap/>",
             "  <name>%s</name>" % name(data["game"]), "  <mask>%s</mask>" % bits(WHOLE), "  <dirty>false</dirty>", "  <masks>"]
    boxes = [m["keep"] for m in masks(data)]
    if len(boxes) > PLACES:
        raise ValueError("%s has %d masks for PIN2DMD, and the editor offers %d" % (data["game"], len(boxes), PLACES))
    for keep in boxes + [WHOLE] * (PLACES - len(boxes)):
        rows += ["    <com.rinke.solutions.pinball.model.Mask>", "      <data>%s</data>" % bits(keep), "      <locked>false</locked>", "    </com.rinke.solutions.pinball.model.Mask>"]
    rows += ["  </masks>", "  <width>%d</width>" % WIDTH, "  <height>%d</height>" % HEIGHT, "  <srcWidth>%d</srcWidth>" % WIDTH, "  <srcHeight>%d</srcHeight>" % HEIGHT,
             "  <noOfPlanesWhenCutting>6</noOfPlanesWhenCutting>", "</project>"]
    return "\n".join(rows)


def recording():
    """Two invented pictures, a second apart: a border around the display, then the same with slanted lines in it."""
    out = []
    for k in range(2):
        out.append("0x%08x\r\n" % (1000 + 1000 * k))
        for y in range(HEIGHT):
            out.append("".join("3" if x in (0, WIDTH - 1) or y in (0, HEIGHT - 1) else "1" if k and (x + y) % 8 == 0 else "0" for x in range(WIDTH)) + "\r\n")
        out.append("\r\n")
    return "".join(out)


README = """{title}: the masks for PIN2DMD, ready to load
from {project}, {page}

A project for the PIN2DMD editor with {count} masks already in it. No colours, no keyframes and no
pictures from the game: those are yours to make.
For {versions}.


LOAD IT

1. Unpack the zip file. Keep {name}.xml and {recording} together in one folder.
2. In the editor: File > Load Project, and choose {name}.xml.
3. Tick D-Mask to see the masks. The box "Mask:" counts from 0: M01 of our list is mask 0,
   {last}.{blank}
   The maker of PIN2DMD says a display board takes 24 masks, so mask 24, the last place, may not
   work on a board.
4. Load your own recording of the game: Scene / Recording > Load Recording(s)/Scene(s).
   It has to be a dump packed as .txt.gz.
5. Save it with File > Save Project as, in the same folder, and keep your recording there too.
   The editor looks for the recordings beside the project.

{recording} holds two invented pictures. It is only there because the editor of June 2023
cannot open a project without a recording.

Do not draw while D-Mask is ticked: that changes the mask. A mask is locked once a keyframe uses it.

Then make the keyframes. Which ones, with their codes:
{page}masks.html#{game}/pin2dmd
All the steps: {link}/blob/HEAD/docs/use-with-pin2dmd.md


WHAT WAS TESTED, AND WHAT WAS NOT

The masks were found and tested on emulated games. The project was opened in the editor of June 2023
on a Mac, and every mask was right. It was opened with a start option: loading through the menu, as
in steps 2 and 4, was not tried, nor were Windows and Linux.
Nobody has made a colourisation from it yet or tried it on a display board or a real machine.
Tell us how it went, also if it failed: {link}/issues
Please ask here and not the makers of PIN2DMD. They have nothing to do with these files.


CREDIT

Use the masks freely, also in colourisations that you sell. Put this line in the build notes:

{credit}

The licence in plain words: {link}/blob/HEAD/LICENSING.md
"""


def readme(data):
    count = len(masks(data))
    blank = "" if count == PLACES else " Mask %d is free for one of your own." % count if count == PLACES - 1 else " Masks %d to %d are free for your own." % (count, PLACES - 1)
    return README.format(title=data["title"], project=project.NAME, page=project.PAGE, link=project.LINK, credit=project.CREDIT, game=data["game"], name=name(data["game"]), recording=RECORDING, count=count, blank=blank,
                         last="M%02d is mask %d" % (count, count - 1), versions="the ROM version%s %s" % ("s" * (len(data["versions"]) > 1), ", ".join(v["revision"] for v in data["versions"])))


def files(data):
    """Name and content of what is in the download."""
    folder, packed = name(data["game"]) + "/", io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=packed, mtime=0) as f:
        f.write(recording().encode("ascii"))
    return [(folder + name(data["game"]) + ".xml", xml(data).encode("ascii")), (folder + RECORDING, packed.getvalue()),
            (folder + "README.txt", readme(data).replace("\n", "\r\n").encode("utf-8"))]


def pack(data):
    """The zip file. The same list always gives the same names, dates and contents."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, content in files(data):
            entry = zipfile.ZipInfo(path, (2026, 12, 25, 0, 0, 0))
            entry.compress_type, entry.external_attr, entry.create_system = zipfile.ZIP_DEFLATED, 0o644 << 16, 3
            z.writestr(entry, content)
    return out.getvalue()


def main(argv):
    if len(argv) not in (1, 2):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as f:
        data = json.load(f)
    out = argv[1] if len(argv) == 2 else name(data["game"]) + ".zip"
    with open(out, "xb") as f:
        f.write(pack(data))
    print("%s: %d masks" % (out, len(masks(data))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
