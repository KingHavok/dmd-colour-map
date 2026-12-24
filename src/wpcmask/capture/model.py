"""In-memory capture model and the structured integrity report shared by every reader.

A :class:`Capture` is an ordered list of fields (frames). Field indices used by labels and
metrics are 0-based *positions* in that list. Each frame carries its source sequence number,
an optional timestamp and a dict of plane ID to 512-byte binary planes in the interchange
layout (see :mod:`wpcmask.targets`), or ``None`` when that plane is unavailable for the field.

Integrity severities:

* ``fatal``: corrupted evidence; the location is listed under ``rejected_windows`` and the
  whole capture is ``rejected``: it must not support any claim.
* ``excluded``: an incomplete window (truncated final frame, partial plane); the affected
  field or plane is left out and counted, the rest of the capture stays usable.
* ``warning``: recorded for review, no effect on status.

Gaps (missing sequence numbers or declared discontinuities) are not corruption. They become
segment boundaries: matching history and activations reset at every boundary, and a label
window that crosses one is incomplete.
"""

MAX_LISTED_ISSUES = 200


class Frame(object):
    __slots__ = ("seq", "t", "planes")

    def __init__(self, seq, t, planes):
        self.seq = seq
        self.t = t
        self.planes = planes


class Capture(object):
    def __init__(self, header, frames, integrity):
        self.header = header
        self.frames = frames
        self.integrity = integrity

    @property
    def segments(self):
        return self.integrity["segments"]

    @property
    def accepted(self):
        return self.integrity["status"] == "accepted"

    def plane_ids(self):
        return [p["id"] for p in self.header.get("planes", [])]

    def timestamps(self):
        return [f.t for f in self.frames]


class IntegrityReport(object):
    """Collects issues, gaps and incomplete windows, then renders a deterministic dict."""

    def __init__(self, representation, source_name=None):
        self.representation = representation
        self.source_name = source_name
        self.issues = []
        self.counts = {"fatal": 0, "excluded": 0, "warning": 0}
        self.by_code = {}
        self.gaps = []
        self.incomplete = []
        self.rejected = []
        self.checks = {}
        self.facts = {}

    def issue(self, code, severity, where, message):
        if severity not in self.counts:
            raise ValueError(severity)
        self.counts[severity] += 1
        self.by_code[code] = self.by_code.get(code, 0) + 1
        if severity == "fatal" and len(self.rejected) < MAX_LISTED_ISSUES:
            self.rejected.append({"code": code, "where": where})
        if len(self.issues) < MAX_LISTED_ISSUES:
            self.issues.append({"code": code, "severity": severity, "where": where, "message": message})

    def gap(self, before_position, kind, missing=None, reason=None):
        self.gaps.append({"before_position": before_position, "kind": kind, "missing": missing,
                          "reason": reason})

    def incomplete_window(self, kind, position, plane=None, note=None):
        self.incomplete.append({"kind": kind, "position": position, "plane": plane, "note": note})
        self.issue(kind, "excluded", "position %s" % (position,), note or kind)

    def check(self, name, result):
        """Record a named check as ``passed``, ``failed`` or ``not-applicable``."""
        self.checks[name] = result

    @property
    def fatal(self):
        return self.counts["fatal"] > 0

    def render(self, frame_count):
        boundaries = sorted({g["before_position"] for g in self.gaps
                             if 0 < g["before_position"] < frame_count})
        edges = [0] + boundaries + [frame_count]
        segments = [[edges[i], edges[i + 1]] for i in range(len(edges) - 1) if edges[i] < edges[i + 1]]
        return {
            # The reader that produced this report (a file format such as "wpc-capture/0.1"), not
            # the capture representation, which is the header's "representation".
            "reader_format": self.representation,
            "source": self.source_name,
            "status": "rejected" if self.fatal else "accepted",
            "frames": frame_count,
            "segments": segments,
            "gaps": self.gaps,
            "incomplete_windows": self.incomplete,
            "rejected_windows": self.rejected,
            "counts": {
                "fatal": self.counts["fatal"],
                "excluded": self.counts["excluded"],
                "warning": self.counts["warning"],
                "gaps": len(self.gaps),
                "segments": len(segments),
                "incomplete_windows": len(self.incomplete),
                "rejected_windows": self.counts["fatal"],
                "issues_by_code": dict(sorted(self.by_code.items())),
            },
            "checks": dict(sorted(self.checks.items())),
            "facts": dict(sorted(self.facts.items())),
            "issues": self.issues,
            "issues_truncated": sum(self.counts.values()) > len(self.issues),
        }


def summary(integrity):
    """Counts-only view of an integrity report (safe to quote: no content, no paths)."""
    return {
        "reader_format": integrity["reader_format"],
        "status": integrity["status"],
        "frames": integrity["frames"],
        "segments": integrity["counts"]["segments"],
        "gaps": integrity["counts"]["gaps"],
        "fatal": integrity["counts"]["fatal"],
        "excluded": integrity["counts"]["excluded"],
        "warning": integrity["counts"]["warning"],
        "incomplete_windows": integrity["counts"]["incomplete_windows"],
        "rejected_windows": integrity["counts"]["rejected_windows"],
        "issues_by_code": integrity["counts"]["issues_by_code"],
        "checks": integrity["checks"],
        "facts": integrity["facts"],
    }
