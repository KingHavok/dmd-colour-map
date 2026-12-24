"""An original synthetic source tree that mimics the macro syntax of emulator game definitions.

Every name, title, chip and digest here is invented for tests. Chip contents are generated
bytes; their CRC32 and SHA-1 are computed here, so identification tests can rebuild the
exact files. The names of the emulator's own macros and of the parameters of four of them are
used as they are, because the extractor looks for them. Nothing else is copied from any
emulator source, ROM or capture.
"""
import binascii
import hashlib
import os

SIZE = 0x400  # 1 KiB synthetic chips keep tests fast


def chip_bytes(label, size=SIZE):
    """Deterministic, original filler bytes for a synthetic chip."""
    seed = hashlib.sha256(label.encode("ascii")).digest()
    out = bytearray()
    counter = 0
    while len(out) < size:
        out.extend(hashlib.sha256(seed + counter.to_bytes(4, "big")).digest())
        counter += 1
    return bytes(out[:size])


def digest_args(label, size=SIZE):
    data = chip_bytes(label, size)
    crc = "%08x" % (binascii.crc32(data) & 0xFFFFFFFF)
    sha1 = hashlib.sha1(data).hexdigest()
    return "CRC(%s) SHA1(%s)" % (crc, sha1), crc, sha1


def _h(label):
    return digest_args(label)[0]


GEN_H = """/* synthetic generation flags */
#ifndef SYN_GEN_H
#define SYN_GEN_H
#define GEN_WPCALPHA_1  U64(0x00000001) /* synthetic segments, first seen 5/89 */
#define GEN_WPCALPHA_2  U64(0x00000002)
#define GEN_WPCDMD      U64(0x00000004) /* synthetic dots: Orchard Run 4/91 - Lantern Bay 9/91 */
#define GEN_WPCFLIPTRON U64(0x00000008) /* synthetic flippers: Comet Quest 1/92 - Kite Run 6/93 */
#define GEN_WPCDCS      U64(0x00000010)
#define GEN_WPCSECURITY U64(0x00000020) // synthetic security chip, 3/94 to 10/95
#define GEN_WPC95DCS    U64(0x00000040)
#define GEN_WPC95       U64(0x00000080)
#define GEN_ALLWPC      U64(0x000000ff)
#define GEN_LATERBOARD  U64(0x00000100)
#define GEN_ODDBOARD    U64(0x00000200)
#define GEN_FLIPPY      GEN_WPCFLIPTRON
#endif
"""

CORE_H = """/* synthetic core definitions */
#define CORE_GAMEDEF(name, ver, longname, year, manuf, machine, flag) \\
  SYN_GAME(name##_##ver, 0, longname, year, manuf, machine, flag)
#define CORE_CLONEDEF(name, ver, clonever, longname, year, manuf, machine, flag) \\
  SYN_GAME(name##_##ver, name##_##clonever, longname, year, manuf, machine, flag)
#define CORE_GAMEDEFNV(name, longname, year, manuf, machine, flag) \\
  SYN_GAME(name, 0, longname, year, manuf, machine, flag)
#define CORE_CLONEDEFNV(name, cl, longname, year, manuf, machine, flag) \\
  SYN_GAME(name, cl, longname, year, manuf, machine, flag)
"""

WPC_H = """/* synthetic board header */
#include "core.h"
#define WPC_ROMREGION REGION_USER2
#define WPC_ROMSTART(game, rev, file, bytes, digests) \\
  ROM_START(game##_##rev) ROM_REGION(bytes, WPC_ROMREGION, 0) ROM_LOAD(file, 0, bytes, digests)
#define WPC_ROMSTARTNV(game, file, bytes, digests) \\
  ROM_START(game) ROM_REGION(bytes, WPC_ROMREGION, 0) ROM_LOAD(file, 0, bytes, digests)
#define WPC_ROMEND ROM_END
"""

WPC_C = """/* synthetic display layouts */
#include "wpc.h"
const struct core_dispLayout syn_dispAlpha[] = {
  {0, 0, 0, 16, CORE_SEG16}, {2, 0, 20, 16, CORE_SEG16}, {0}
};
const struct core_dispLayout wpc_dispDMD[] = {
  {0, 0, 32, 128, CORE_DMD}, {0}
};
const struct core_dispLayout syn_dispTall[] = {
  {0, 0, 64, 128, CORE_DMD}, {0}
};
"""

SND_H = """/* synthetic sound board macros */
#define SYN_LOAD(n, chk, start) \\
  ROM_LOAD(n, start, 0x400, chk) \\
  ROM_RELOAD(start + 0x400, 0x400)
#define SYN_SOUNDROM2(u1, chk1, u2, chk2) \\
  SOUNDREGION(0x10000, REGION_CPU2) \\
  SOUNDREGION(0x4000, REGION_SOUND1) \\
  SYN_LOAD(u1, chk1, 0x0000) \\
  SYN_LOAD(u2, chk2, 0x0800)
"""


def comet_c():
    return """/* Comet Quest: an invented title for parser tests */
#include "wpc.h"
#include "snd.h"

#define CQ_SOUND SYN_SOUNDROM2("cq_s1.rom", %(s1)s, "cq_s2.rom", %(s2)s)

WPC_ROMSTART(cq, 20, "cq_main_20.rom", 0x400, %(p20)s)
CQ_SOUND
WPC_ROMEND

WPC_ROMSTART(cq, 21h, "cq_main_21h.rom", 0x400, %(p21h)s)
CQ_SOUND
WPC_ROMEND

WPC_ROMSTART(cq, 19p, "cq_main_19p.rom", 0x400, %(p19p)s)
CQ_SOUND
WPC_ROMEND

WPC_ROMSTART(cq, 22lg, "cq_main_22lg.rom", 0x400, %(p22lg)s)
CQ_SOUND
WPC_ROMEND

/* same program image as cq_20, other speech chips */
WPC_ROMSTART(cq, 20g, "cq_main_20.rom", 0x400, %(p20)s)
SYN_SOUNDROM2("cq_s1g.rom", %(s1g)s,
              "cq_s2g.rom", %(s2g)s)
WPC_ROMEND

/* two program chips */
WPC_ROMSTART(cq, 23x, "cq_main_23a.rom", 0x400, %(p23a)s)
ROM_LOAD("cq_main_23b.rom", 0x400, 0x400, %(p23b)s)
CQ_SOUND
WPC_ROMEND

// WPC_ROMSTART(cq, 18, "cq_main_18.rom", 0x400, %(p18)s)

#if 0
WPC_ROMSTART(cq, 17, "cq_main_17.rom", 0x400, %(p17)s)
WPC_ROMEND
CORE_CLONEDEF(cq, 17, 20, "Comet Quest (1.7)", 1993, "Williams", syn_mFlip, 0)
#endif

CORE_GAMEDEF(cq, 20, "Comet Quest (2.0)", 1993, "Williams", syn_mFlip, 0)
CORE_CLONEDEF(cq, 21h, 20, "Comet Quest (2.1H)", 1994, "Williams", syn_mFlip, 0)
CORE_CLONEDEF(cq, 19p, 20, "Comet Quest (1.9 Prototype)", 1993, "Williams", syn_mFlip, 0)
CORE_CLONEDEF(cq, 22lg, 20, "Comet Quest (2.2 LED Ghost Fix)", 2019, "Williams", syn_mFlip, 0)
CORE_CLONEDEF(cq, 20g, 20, "Comet Quest (2.0 German)", 1993, "Williams", syn_mFlip, 0)
CORE_CLONEDEF(cq, 23x, 20, "Comet Quest (2.3X)", 1994, "Williams", syn_mFlip, 0)

static core_tGameData cqGameData = {
  GEN_WPCFLIPTRON, wpc_dispDMD,
  { FLIP_SW(FLIP_L) }
};
static void init_cq(void) {
  core_gameData = &cqGameData;
}
""" % {
        "s1": _h("cq_s1"), "s2": _h("cq_s2"), "s1g": _h("cq_s1g"), "s2g": _h("cq_s2g"),
        "p20": _h("cq_p20"), "p21h": _h("cq_p21h"), "p19p": _h("cq_p19p"), "p22lg": _h("cq_p22lg"),
        "p23a": _h("cq_p23a"), "p23b": _h("cq_p23b"), "p18": _h("cq_p18"), "p17": _h("cq_p17"),
    }


def others_c():
    return """/* more invented titles */
#include "wpc.h"

/* Rocket Alley: segment display */
WPC_ROMSTART(ra, l1, "ra_l1.rom", 0x400, %(ra)s)
WPC_ROMEND
CORE_GAMEDEF(ra, l1, "Rocket Alley (L-1)", 1990, "Bally", syn_mAlpha, 0)
static core_tGameData raGameData = { GEN_WPCALPHA_2, syn_dispAlpha };
static void init_ra(void) { core_gameData = &raGameData; }

/* Harbor Blast: init selects game data by set name */
WPC_ROMSTART(hb, 10, "hb_10.rom", 0x400, %(hb10)s)
WPC_ROMEND
WPC_ROMSTART(hb, x1, "hb_x1.rom", 0x400, %(hbx1)s)
WPC_ROMEND
CORE_GAMEDEF(hb, 10, "Harbor Blast, The (1.0)", 1995, "Midway", syn_mSec, 0)
CORE_CLONEDEF(hb, x1, 10, "Harbor Blast, The (X-1)", 1995, "Midway", syn_mSec, 0)
static core_tGameData hbGameData = { GEN_WPCSECURITY, wpc_dispDMD };
static core_tGameData hbxGameData = { GEN_WPCSECURITY, syn_dispTall };
static void init_hb(void) {
  core_gameData = strncasecmp(Machine->gamedrv->name, "hb_x1", 5) ? &hbGameData : &hbxGameData;
}

/* Night Train: init selects game data by the year field */
WPC_ROMSTART(nt, 10, "nt_10.rom", 0x400, %(nt10)s)
WPC_ROMEND
WPC_ROMSTART(nt, 20, "nt_20.rom", 0x400, %(nt20)s)
WPC_ROMEND
CORE_GAMEDEF(nt, 10, "Night Train (1.0)", 1996, "Bally", syn_mDMD, 0)
CORE_CLONEDEF(nt, 20, 10, "Night Train (2.0)", 2006, "Bally", syn_mDMD, 0)
static core_tGameData ntGameData = { GEN_WPCDMD, wpc_dispDMD };
static core_tGameData ntLateGameData = { GEN_WPCDMD, wpc_dispDMD };
static void init_nt(void) {
  core_gameData = Machine->gamedrv->year[0] == '2' ? &ntLateGameData : &ntGameData;
}

/* Garage Spin: a hobby title */
WPC_ROMSTART(gs, 01, "gs_01.rom", 0x400, %(gs)s)
WPC_ROMEND
CORE_GAMEDEF(gs, 01, "Garage Spin (0.1)", 20??, "Hobby Works", syn_mDMD, 0)
#define init_gs init_nt

/* fixture with no version */
WPC_ROMSTARTNV(tfx_1, "tfx_1.rom", 0x400, %(tfx)s)
WPC_ROMEND
CORE_GAMEDEFNV(tfx_1, "Synthetic Test Fixture: Board", 1992, "Williams", syn_mDMD, 0)
static core_tGameData tfx_1GameData = { GEN_WPCDMD, wpc_dispDMD };
static void init_tfx_1(void) { core_gameData = &tfx_1GameData; }

/* a ROM block nobody defines a game for */
WPC_ROMSTART(zz, 1, "zz_1.rom", 0x400, %(zz)s)
WPC_ROMEND
""" % {"ra": _h("ra_l1"), "hb10": _h("hb_10"), "hbx1": _h("hb_x1"), "nt10": _h("nt_10"), "nt20": _h("nt_20"),
       "gs": _h("gs_01"), "tfx": _h("tfx_1"), "zz": _h("zz_1")}


TEMPLATE_C = """/* synthetic template */
#include "../../wpc.h"
WPC_ROMSTART()
WPC_ROMEND
"""

OTHER_BOARD_C = """/* a different board family */
CORE_GAMEDEF(ob, 1, "Other Board Game (1)", 1989, "Someone Else", syn_mOther, 0)
static core_tGameData obGameData = { GEN_LATERBOARD, syn_dispOther };
"""

DRIVER_C = """/* synthetic driver list */
//SYN-901:  05/93 W Comet Quest
DRIVER(cq,20)       //SYN-901: 05/93 W Comet Quest (2.0)
DRIVER(cq,21h)      // 2.1H - Home version
DRIVER(cq,19p)      // 1.9 prototype
DRIVER(cq,22lg)     // 2.2 LED Ghost Fix
DRIVER(cq,20g)      // 2.0 German
DRIVER(cq,23x)      // 2.3X
//DRIVER(cq,18)     // 1.8
DRIVER(ra,l1)       //SYN-902: 03/90 B Rocket Alley (L-1)
DRIVER(hb,10)       //SYN-903: 07/95 M Harbor Blast (1.0)
DRIVER(hb,x1)       // X-1
DRIVER(nt,10)       //SYN-904: 01/96 B Night Train (1.0)
DRIVER(nt,20)       // 2.0
DRIVER(gs,01)       // Garage Spin
DRIVERNV(tfx_1)     // board test fixture
DRIVER(ob,1)        // other board
//WPC-999: 01/97 W Never Built
"""


def write_tree(root, overrides=None):
    """Write the synthetic tree under ``root``; ``overrides`` maps relpath -> text."""
    files = {
        "src/wpc/gen.h": GEN_H,
        "src/wpc/core.h": CORE_H,
        "src/wpc/wpc.h": WPC_H,
        "src/wpc/wpc.c": WPC_C,
        "src/wpc/snd.h": SND_H,
        "src/wpc/driver.c": DRIVER_C,
        "src/wpc/otherbrd.c": OTHER_BOARD_C,
        "src/wpc/sims/wpc/full/comet.c": comet_c(),
        "src/wpc/sims/wpc/full/others.c": others_c(),
        "src/wpc/sims/template/tmpl.c": TEMPLATE_C,
    }
    files.update(overrides or {})
    for relpath, text in files.items():
        if text is None:
            continue
        path = os.path.join(root, *relpath.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return files


SYN_COMMIT = "0123456789abcdef0123456789abcdef01234567"
