# Target `reference-binary-lsb0-crc32-v1`

**An invented reference target.** It comes from the project brief (section 5) so that every
implementation has one shared, executable test case. It makes **no claim** about the byte
layout, bit order, plane numbering, checksum, key display or behaviour of PIN2DMD,
ColorPrism or any other editor or device. Those remain untested (decision log D-007).

## Definition

1. The field is one 128 × 32 binary plane held as 512 bytes, 16 bytes per row.
   Pixel `(x, y)` (top-left origin, zero-based, x right, y down) is bit `x % 8` of byte
   `16 * y + x // 8`.
2. The mask is the record's canonical geometry packed the same way (selected pixels = 1).
3. AND all 512 field bytes with the 512 mask bytes. Omitted pixels become 0.
4. Compute Python `zlib.crc32` over all 512 selected bytes.
5. Print 8 lowercase hexadecimal digits (`"%08x"`).

The key is a lookup value. It does not identify a scene: identical selected content always
gives the same key, and different content can collide. Lab mode (`Target.lab`, CLI
`key --lab`) returns the selected bytes with the key so the two cases can be told apart.

## Examples

Mask `[[0, 0, 1], [0, 7, 8]]` (first byte `0x81`), field = one first byte then 511 zero bytes:

| First byte | Key |
|---|---|
| `0x81` | `f688171d` |
| `0xff` | `f688171d` (ignored dots vary) |
| `0x01` | `a2d8ae50` (right dot missing) |
| `0x80` | `e6facc35` (left dot missing) |
| `0x00` | `b2aa7578` (blank) |

These are checked by `tests/unit/test_targets.py` against `targets/reference-binary-lsb0-crc32-v1.json`.

## Keys and other targets

Keys belong to this target ID. A record's keys are only compared with keys computed under
the record's own target. `reference-binary-msb0-crc32-v1` exists to show why: for a mask that
is symmetric within its bytes the two targets can print the same key string for different
pixels. The record does not prove which target its keys came from: a record retargeted
without re-deriving its keys still validates (see the msb0 page and
`wpcmask.matcher.verify_keys`).

## Priority

This target does not define rule priority. The matcher's `bank-order-first-match` option is an
explicit lab assumption, applied only when requested and reported with every result.
