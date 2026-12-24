# Target `reference-binary-msb0-crc32-v1` (synthetic only)

**An invented, synthetic-only target.** It is identical to
[`reference-binary-lsb0-crc32-v1`](reference-binary-lsb0-crc32-v1.md) except for bit order:
pixel `(x, y)` is bit `7 - x % 8` of byte `16 * y + x // 8`. It makes **no claim** about
PIN2DMD, ColorPrism or any other editor or device, and must never be used for a real
recommendation.

## Why it exists

The brief requires that a change of bit order cannot silently reuse the wrong keys. This
target makes bit-order handling testable, and it also shows the limit of what the toolkit
can check:

- For content that is asymmetric within a byte the keys differ between the two targets
  (`tests/unit/test_targets.py`, `tests/synthetic/test_interop.py`).
- For the handover two-dot mask (byte `0x81`, symmetric within its byte) the key strings can
  coincide while describing different pixels: a field with only pixel `(0, 0)` lit gives
  `a2d8ae50` under lsb0 but `e6facc35` here, and pixel `(7, 0)` gives `a2d8ae50` here.
- Keys are namespaced by target ID: the matcher only compares a key it computes under a
  record's own target with that record's keys.

## Limitation: keys are not bound to their derivation

Nothing in a `wpc-detection/0.1` record says which target its keys were computed under,
other than the `target` field itself. A record whose `target` is changed from lsb0 to this
target while its lsb0 keys are left unchanged **still validates**. For asymmetric content it
simply stops matching; for a mask that is symmetric within its bytes it can **match
different, bit-mirrored content** (with the two-dot mask, the lsb0 "left dot only" key
`a2d8ae50` matches a field with only the right dot lit). Both cases are pinned by
`tests/synthetic/test_first_session.py` (`BothBitOrders`).

The only check is re-deriving the keys from the record's positive planes under the record's
target: `wpcmask.matcher.verify_keys` reports every listed key that the positives do not
reproduce. Run it whenever a record's target, plane or geometry is edited.

## Definition

Convert the field from the interchange layout into this layout (mirror the bits of every
byte), pack the mask in this layout, AND all 512 bytes, `zlib.crc32` of the 512 selected
bytes, 8 lowercase hex digits.
