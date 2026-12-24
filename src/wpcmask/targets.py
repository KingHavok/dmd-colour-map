"""Registry of trigger targets. A target turns (field plane, mask) into a lookup key.

Both registered targets are **invented reference targets**. They make no claim about the
byte layout, bit order, checksum or behaviour of PIN2DMD, ColorPrism or any device or
editor. See ``targets/<id>.md`` and ``targets/<id>.json``.

Plane interchange layout. Inside this toolkit every binary plane is held as 512 bytes in the
reference layout: 16 bytes per row, pixel ``(x, y)`` is bit ``x % 8`` of byte
``16 * y + x // 8``. A target converts that plane into its own layout before masking.

* ``reference-binary-lsb0-crc32-v1`` (C2): field and mask in the reference layout, bitwise
  AND of all 512 bytes, ``zlib.crc32`` of the 512 selected bytes, 8 lowercase hex digits.
* ``reference-binary-msb0-crc32-v1`` (synthetic only): identical except that pixel ``(x, y)``
  is bit ``7 - x % 8``. It exists only to test bit-order handling: keys computed under one
  target differ from keys computed under the other for content that is asymmetric within a
  byte, and keys are always looked up under the record's own target ID.

  Limitation: nothing in a record binds its keys to the target they were computed under. A
  record whose ``target`` is edited while its keys are left unchanged still validates and
  can match different (bit-mirrored) content. Only re-deriving the keys from the record's
  positive planes catches that (:func:`wpcmask.matcher.verify_keys`).

Priority. Neither reference target defines how a device orders rules. The matcher can emulate
``bank-order-first-match`` (rules checked in bank order, first hit wins) for these targets only
when asked; that is an explicit lab assumption, reported as such.

Keys are namespaced by target: a key string means nothing without its target ID, and the
matcher only compares a key it computes under a record's target with the keys that record
lists. Whether those keys really were computed under that target cannot be checked from the
record alone (see the limitation above).
"""
import re
import zlib

from wpcmask import geometry as geo

KEY_PATTERN = re.compile(r"^[0-9a-f]{8}\Z")  # \Z: no trailing newline


class UnknownTargetError(KeyError):
    pass


class Target(object):
    """One registered target. Instances are immutable by convention."""

    def __init__(self, target_id, bit_order, synthetic_only, summary):
        self.id = target_id
        self.bit_order = bit_order
        self.synthetic_only = synthetic_only
        self.summary = summary
        self.width = geo.REFERENCE_WIDTH
        self.height = geo.REFERENCE_HEIGHT
        self.nbytes = geo.stride(self.width) * self.height
        self.planes = ("binary",)
        self.checksum = "crc32"
        self.key_pattern = KEY_PATTERN
        # Priority models the matcher may emulate for this target. For the invented reference
        # targets this is an assumption made for lab replay, not a description of any device.
        self.priority_models = ("bank-order-first-match",)

    def describe(self):
        return {
            "id": self.id,
            "bit_order": self.bit_order,
            "synthetic_only": self.synthetic_only,
            "width": self.width,
            "height": self.height,
            "bytes_per_row": geo.stride(self.width),
            "planes": list(self.planes),
            "checksum": self.checksum,
            "key_format": "8 lowercase hex digits",
            "priority_models": list(self.priority_models),
            "summary": self.summary,
        }

    def to_layout(self, plane):
        """Convert a plane from the interchange layout into this target's layout."""
        if len(plane) != self.nbytes:
            raise ValueError("expected %d bytes, got %d" % (self.nbytes, len(plane)))
        if self.bit_order == "lsb0":
            return bytes(plane)
        return geo.reverse_bits(plane)

    def mask_bytes(self, geometry):
        """Pack a canonical geometry directly in this target's layout."""
        width, height, spans = geo.validate_geometry(geometry)
        if (width, height) != (self.width, self.height):
            raise geo.GeometryError("dimension-mismatch", "target %s needs %dx%d, geometry is %dx%d"
                                    % (self.id, self.width, self.height, width, height))
        return geo.pack(spans, width, height, self.bit_order)

    def select(self, layout_field, layout_mask):
        """AND a field and a mask, both already in this target's layout."""
        if len(layout_field) != self.nbytes or len(layout_mask) != self.nbytes:
            raise ValueError("expected %d bytes" % self.nbytes)
        value = int.from_bytes(layout_field, "little") & int.from_bytes(layout_mask, "little")
        return value.to_bytes(self.nbytes, "little")

    def key_of_selected(self, selected):
        return "%08x" % (zlib.crc32(selected) & 0xFFFFFFFF)

    def lab(self, plane, mask_layout):
        """Lab mode: key plus the selected bytes, so equal content and collisions differ.

        ``plane`` is in the interchange layout; ``mask_layout`` comes from :meth:`mask_bytes`.
        """
        selected = self.select(self.to_layout(plane), mask_layout)
        return {"key": self.key_of_selected(selected), "selected": selected}

    def key(self, plane, mask_layout):
        return self.lab(plane, mask_layout)["key"]

    def key_for_geometry(self, plane, geometry):
        return self.key(plane, self.mask_bytes(geometry))

    def valid_key(self, text):
        return isinstance(text, str) and bool(self.key_pattern.match(text))


REGISTRY = {}


def register(target):
    if target.id in REGISTRY:
        raise ValueError("target %s already registered" % target.id)
    REGISTRY[target.id] = target
    return target


register(Target("reference-binary-lsb0-crc32-v1", "lsb0", False,
                "Invented reference target from the project brief (section 5). Not a device format."))
register(Target("reference-binary-msb0-crc32-v1", "msb0", True,
                "Synthetic bit-order variant for tests. Keys are namespaced by target ID; a record "
                "retargeted without re-deriving its keys is not detected by validation."))


def is_known(target_id):
    return isinstance(target_id, str) and target_id in REGISTRY


def get(target_id):
    try:
        return REGISTRY[target_id]
    except (KeyError, TypeError):
        raise UnknownTargetError(target_id)


def ids():
    return sorted(REGISTRY)
