"""Canonical detection-mask geometry, packing and stable mask IDs.

Coordinate convention ("wpc-spans/v1", the only one accepted): top-left origin, zero-based,
x increases to the right, y increases downwards. A mask is a list of spans
``[y, x_start, x_end_exclusive]``. A selected pixel contributes its observed value; omitted
pixels are ignored.

Canonical form (the only form stored in records):

* every span is a list of exactly three ``int`` values (``bool`` is refused);
* ``0 <= y < height`` and ``0 <= x_start < x_end_exclusive <= width``;
* spans are sorted by ``(y, x_start)``, with no duplicates and no overlaps;
* **adjacent spans on one row are not canonical.** ``[0, 0, 2]`` followed by ``[0, 2, 4]``
  selects the same pixels as ``[0, 0, 4]``, so the validator refuses the pair and names
  the merged span. :func:`merge_adjacent` (CLI ``mask validate --merge-adjacent``) performs
  that merge explicitly. Each set of pixels therefore has exactly one canonical encoding:
  its maximal horizontal runs in row-major order;
* at least one span (an empty mask is refused).

Geometry objects are ``{"width": int, "height": int, "keep_spans": [...]}`` plus an
optional ``"convention": "wpc-spans/v1"``. Any other key, or any other convention value,
is refused.

Mask ID. The canonical string is ASCII text::

    wpc-mask/v1\\n
    width=<width>\\n
    height=<height>\\n
    <y> <x_start> <x_end_exclusive>\\n     (one line per canonical span, in order)

The digest is SHA-256 of that string; the mask ID is ``"mask-v1-"`` plus the first 16
lowercase hex digits of the digest. Because the canonical spans are unique for a pixel set,
the ID depends only on the selected pixels and the dimensions.

Packing. :func:`pack` writes a 1-bit-per-pixel plane with ``ceil(width / 8)`` bytes per row.
With ``bit_order="lsb0"`` pixel ``(x, y)`` is bit ``x % 8`` of byte ``stride * y + x // 8``
(the reference layout); with ``"msb0"`` it is bit ``7 - x % 8``.
"""
import hashlib

REFERENCE_WIDTH = 128
REFERENCE_HEIGHT = 32
CONVENTION = "wpc-spans/v1"
MAX_DIMENSION = 4096
REQUIRED_KEYS = ("height", "keep_spans", "width")
OPTIONAL_KEYS = ("convention",)
BIT_ORDERS = ("lsb0", "msb0")
MASK_ID_PREFIX = "mask-v1-"

# REVERSE[b] is b with its eight bits mirrored: converts between lsb0 and msb0 layouts.
REVERSE = bytes(int("{:08b}".format(i)[::-1], 2) for i in range(256))


class GeometryError(ValueError):
    """Invalid or non-canonical geometry. ``code`` is a stable machine-readable reason."""

    def __init__(self, code, message, index=None):
        ValueError.__init__(self, "%s: %s" % (code, message))
        self.code = code
        self.message = message
        self.index = index


def _is_int(value):
    return type(value) is int


def _check_dimension(name, value):
    if not _is_int(value) or not 1 <= value <= MAX_DIMENSION:
        return [GeometryError("bad-dimension", "%s must be an integer in 1..%d, got %r"
                              % (name, MAX_DIMENSION, value))]
    return []


def span_errors(spans, width, height, allow_adjacent=False):
    """Return every problem found in ``spans`` as a list of :class:`GeometryError`."""
    errors = []
    if not isinstance(spans, list):
        return [GeometryError("not-list", "keep_spans must be a list")]
    if not spans:
        return [GeometryError("empty-mask", "a mask needs at least one span")]
    seen = set()
    previous = None
    for index, span in enumerate(spans):
        if not isinstance(span, list) or len(span) != 3:
            errors.append(GeometryError("bad-span", "span %d must be [y, x_start, x_end]" % index, index))
            previous = None
            continue
        if not all(_is_int(v) for v in span):
            errors.append(GeometryError("non-integer", "span %d has a non-integer value %r" % (index, span), index))
            previous = None
            continue
        y, start, end = span
        if not (0 <= y < height and 0 <= start <= width and 0 <= end <= width):
            errors.append(GeometryError("out-of-bounds", "span %d %r outside %dx%d" % (index, span, width, height), index))
            previous = None
            continue
        if start > end:
            errors.append(GeometryError("reversed-span", "span %d %r has x_start > x_end" % (index, span), index))
            previous = None
            continue
        if start == end:
            errors.append(GeometryError("empty-span", "span %d %r selects no pixels" % (index, span), index))
            previous = None
            continue
        key = (y, start, end)
        if key in seen:
            errors.append(GeometryError("duplicate", "span %d %r repeats an earlier span" % (index, span), index))
            continue
        seen.add(key)
        if previous is not None:
            py, pstart, pend = previous
            if (y, start) < (py, pstart):
                errors.append(GeometryError("unsorted", "span %d %r comes before %r" % (index, span, list(previous)), index))
            elif y == py and start < pend:
                errors.append(GeometryError("overlap", "span %d %r overlaps %r" % (index, span, list(previous)), index))
            elif y == py and start == pend and not allow_adjacent:
                errors.append(GeometryError(
                    "adjacent", "span %d %r touches %r; canonical form is [%d, %d, %d]"
                    % (index, span, list(previous), y, pstart, end), index))
        previous = key
    return errors


def geometry_errors(geometry, allow_adjacent=False):
    """Return every problem found in a geometry object (empty list when canonical)."""
    if not isinstance(geometry, dict):
        return [GeometryError("not-object", "geometry must be a JSON object")]
    errors = []
    for key in sorted(geometry):
        if key not in REQUIRED_KEYS and key not in OPTIONAL_KEYS:
            errors.append(GeometryError("unknown-key", "unknown geometry key %r" % (key,)))
    for key in REQUIRED_KEYS:
        if key not in geometry:
            errors.append(GeometryError("missing-key", "geometry needs %r" % key))
    if "convention" in geometry and geometry["convention"] != CONVENTION:
        errors.append(GeometryError("unknown-convention", "unsupported convention %r (only %r)"
                                    % (geometry["convention"], CONVENTION)))
    if errors:
        return errors
    errors.extend(_check_dimension("width", geometry["width"]))
    errors.extend(_check_dimension("height", geometry["height"]))
    if errors:
        return errors
    return span_errors(geometry["keep_spans"], geometry["width"], geometry["height"], allow_adjacent)


def validate_geometry(geometry):
    """Raise :class:`GeometryError` (the first problem) unless ``geometry`` is canonical.

    Returns ``(width, height, spans)`` with spans as a tuple of ``(y, x_start, x_end)``.
    """
    errors = geometry_errors(geometry)
    if errors:
        raise errors[0]
    spans = tuple(tuple(span) for span in geometry["keep_spans"])
    return geometry["width"], geometry["height"], spans


def merge_adjacent(geometry):
    """Return the canonical geometry, merging touching spans on one row.

    Every other problem (unsorted, overlapping, duplicate, out of bounds, ...) is still an
    error. The optional convention key is dropped from the result because it is the default.
    """
    errors = geometry_errors(geometry, allow_adjacent=True)
    if errors:
        raise errors[0]
    merged = []
    for y, start, end in geometry["keep_spans"]:
        if merged and merged[-1][0] == y and merged[-1][2] == start:
            merged[-1][2] = end
        else:
            merged.append([y, start, end])
    return {"width": geometry["width"], "height": geometry["height"], "keep_spans": merged}


def canonical_string(width, height, spans):
    lines = ["wpc-mask/v1", "width=%d" % width, "height=%d" % height]
    lines.extend("%d %d %d" % tuple(span) for span in spans)
    return "\n".join(lines) + "\n"


def mask_digest(geometry):
    """Full SHA-256 hex digest of the canonical string of a canonical geometry."""
    width, height, spans = validate_geometry(geometry)
    return hashlib.sha256(canonical_string(width, height, spans).encode("ascii")).hexdigest()


def mask_id(geometry):
    """Stable mask ID: ``mask-v1-`` plus the first 16 hex digits of :func:`mask_digest`."""
    return MASK_ID_PREFIX + mask_digest(geometry)[:16]


def stride(width):
    return (width + 7) // 8


def _bit(x, bit_order):
    if bit_order == "lsb0":
        return 1 << (x % 8)
    if bit_order == "msb0":
        return 0x80 >> (x % 8)
    raise ValueError("unknown bit order %r" % (bit_order,))


def pack(spans, width=REFERENCE_WIDTH, height=REFERENCE_HEIGHT, bit_order="lsb0"):
    """Pack canonical spans into a 1-bit plane. Spans are validated first."""
    errors = span_errors([list(s) for s in spans], width, height)
    if errors:
        raise errors[0]
    return pack_pixels(((x, y) for y, start, end in spans for x in range(start, end)),
                       width, height, bit_order)


def pack_geometry(geometry, bit_order="lsb0"):
    width, height, spans = validate_geometry(geometry)
    return pack(spans, width, height, bit_order)


def pack_pixels(pixels, width=REFERENCE_WIDTH, height=REFERENCE_HEIGHT, bit_order="lsb0"):
    """Pack an iterable of ``(x, y)`` pixels (duplicates allowed) into a 1-bit plane."""
    row = stride(width)
    data = bytearray(row * height)
    for x, y in pixels:
        if not (_is_int(x) and _is_int(y) and 0 <= x < width and 0 <= y < height):
            raise GeometryError("out-of-bounds", "pixel %r outside %dx%d" % ((x, y), width, height))
        data[row * y + x // 8] |= _bit(x, bit_order)
    return bytes(data)


def unpack_pixels(data, width=REFERENCE_WIDTH, height=REFERENCE_HEIGHT, bit_order="lsb0"):
    """Return the set of lit ``(x, y)`` pixels in a packed plane."""
    row = stride(width)
    if len(data) != row * height:
        raise ValueError("expected %d bytes, got %d" % (row * height, len(data)))
    lit = set()
    for y in range(height):
        for x in range(width):
            if data[row * y + x // 8] & _bit(x, bit_order):
                lit.add((x, y))
    return lit


def pixels_to_spans(pixels):
    """Canonical spans (maximal runs, row-major) for a set of ``(x, y)`` pixels."""
    spans = []
    for x, y in sorted(set(pixels), key=lambda p: (p[1], p[0])):
        if spans and spans[-1][0] == y and spans[-1][2] == x:
            spans[-1][2] = x + 1
        else:
            spans.append([y, x, x + 1])
    return spans


def unpack(data, width=REFERENCE_WIDTH, height=REFERENCE_HEIGHT, bit_order="lsb0"):
    """Canonical spans for the lit pixels of a packed plane (empty list when blank)."""
    return pixels_to_spans(unpack_pixels(data, width, height, bit_order))


def geometry_from_pixels(pixels, width=REFERENCE_WIDTH, height=REFERENCE_HEIGHT):
    return {"width": width, "height": height, "keep_spans": pixels_to_spans(pixels)}


def reverse_bits(data):
    """Mirror the bits of every byte (lsb0 <-> msb0 for whole-byte-aligned rows)."""
    return bytes(REVERSE[b] for b in data)
