"""Capture readers. Every reader returns a :class:`~wpcmask.capture.model.Capture` whose
``integrity`` dict is a structured report (frames, segments, gaps, rejected and incomplete
windows, reasons). See :mod:`.container`, :mod:`.pinmame_txt` and :mod:`.probe`.
"""
from wpcmask.capture import container, pinmame_txt, probe
from wpcmask.capture.model import Capture, Frame, IntegrityReport, summary

FORMATS = {
    "wpc-capture": container.read,
    "pinmame-dmd-txt": pinmame_txt.read,
    "wpc-lab-probe": probe.read,
}


def detect_format(path):
    """Guess a format from the first bytes: ``{`` container, ``0x`` text dump, else probe."""
    with open(path, "rb") as handle:
        head = handle.read(2)
    if head[:1] == b"{":
        return "wpc-capture"
    if head == b"0x":
        return "pinmame-dmd-txt"
    return "wpc-lab-probe"


def load(path, fmt="auto", probe_capacity=None):
    """Read ``path``. ``probe_capacity`` (``wpc-lab-probe`` only) is the capture build's shot
    capacity from the run record; ``None`` means the previous lab's 12000."""
    if fmt == "auto":
        fmt = detect_format(path)
    if fmt not in FORMATS:
        raise ValueError("unknown capture format %r (use %s)" % (fmt, ", ".join(sorted(FORMATS))))
    if probe_capacity is not None:
        if fmt != "wpc-lab-probe":
            raise ValueError("--probe-capacity applies to wpc-lab-probe files only, not %s" % fmt)
        return probe.read(path, capacity=probe_capacity)
    return FORMATS[fmt](path)


__all__ = ["Capture", "Frame", "IntegrityReport", "FORMATS", "detect_format", "load", "summary"]
