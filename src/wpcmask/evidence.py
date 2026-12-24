"""``wpc-evidence-report/0.1``: a versioned, redacted evidence report.

A report bundles what a claim rests on: tool version, explicit date, evidence kind
(synthetic, emulated or physical, never mixed), capture identities and integrity status,
label provenance, the evaluated bank, matcher options, per-capture metrics (without
per-activation detail or any display content), an aggregate and stated limitations.
Dates are passed in explicitly; nothing reads the clock.

The report's ``kind`` must equal the evidence kind of every capture it covers (read from the
capture header, see :mod:`wpcmask.capture.identity`); a capture of unknown or different kind
makes :func:`build` refuse, so emulated evidence is never labelled synthetic or vice versa.
A capture on which no record was evaluated, or whose metrics status is not ``ok``, is refused:
a report never states a result for a run in which nothing was tested.

Identities (``inputs.identities``). ``pseudonymous`` (the default, and the only form a public
report may use) replaces every capture ID, in inputs, labels and results, with a report-local
pseudonym (``capture-1``, ``capture-2``, ...) and omits source file digests, because a
content-bound capture ID is the SHA-256 of a private file. :func:`check` refuses a
pseudonymous report that still contains a 64-digit hexadecimal string. ``content-bound`` keeps
the capture IDs and ``source_sha256`` for private working reports, which stay under the private
evidence root.
"""
import json
import re

from wpcmask import __version__
from wpcmask import metrics as met
from wpcmask.capture import identity

SCHEMA = "wpc-evidence-report/0.1"
REQUIRED = ("aggregate", "date", "inputs", "kind", "limitations", "options", "report_id",
            "report_version", "results", "schema", "tool")
KINDS = ("emulated", "physical", "synthetic")
IDENTITIES = ("pseudonymous", "content-bound")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
SHA256_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{64}(?![0-9a-fA-F])")
PSEUDONYM_NOTE = ("Capture identities are report-local pseudonyms; capture IDs and digests of the source files "
                  "are withheld.")
STANDARD_LIMITATIONS = (
    "Reference replay with invented targets only; no PIN2DMD, ColorPrism or device behaviour is claimed.",
    "Undefined ratios are reported as unavailable, never as zero.",
)


def build(report_id, report_version, date, kind, pairs, options, limitations=(), identities="pseudonymous"):
    """``pairs``: list of ``(capture, match_result, labels_doc, metrics_result)``.

    ``identities``: ``pseudonymous`` (default; required for anything public) or
    ``content-bound`` (private working reports only). See the module documentation.
    """
    if kind not in KINDS:
        raise ValueError("kind must be one of %s" % ", ".join(KINDS))
    if identities not in IDENTITIES:
        raise ValueError("identities must be one of %s" % ", ".join(IDENTITIES))
    if not pairs:
        raise ValueError("a report needs at least one evaluated capture")
    for cap, match, _labels, result in pairs:
        if match.get("status") != "evaluated" or not match.get("counts", {}).get("records_evaluated"):
            raise ValueError("capture %s: no record was evaluated (match status %s); nothing to report"
                             % (cap.header.get("capture_id"), match.get("status")))
        if result.get("status") != "ok":
            raise ValueError("capture %s: metrics status %s; nothing to report"
                             % (cap.header.get("capture_id"), result.get("status")))
        found = identity.evidence_kind(cap.header)
        if found != kind:
            raise ValueError("report kind %s contradicts capture %s of evidence kind %s"
                             % (kind, cap.header.get("capture_id"), found))
    pseudonyms = {}

    def shown(capture_id):
        if identities == "content-bound":
            return capture_id
        return pseudonyms.setdefault(capture_id, "capture-%d" % (len(pseudonyms) + 1))

    results = []
    captures = []
    label_info = []
    bank = {}
    for cap, match, labels_doc, result in pairs:
        entry = {"capture_id": shown(cap.header.get("capture_id")),
                 "representation": cap.header.get("representation"),
                 "title_id": cap.header.get("title_id"),
                 "revision_id": cap.header.get("revision_id"),
                 "romset_id": cap.header.get("romset_id"),
                 "evidence_kind": identity.evidence_kind(cap.header),
                 "declared_outside_capture": identity.describe(cap.header)["declared_outside_capture"],
                 "integrity_status": cap.integrity["status"], "frames": len(cap.frames)}
        if identities == "content-bound":
            entry["source_sha256"] = (cap.header.get("source") or {}).get("sha256")
        captures.append(entry)
        label_info.append({"capture_id": shown(labels_doc.get("capture_id")), "labeller": labels_doc.get("labeller"),
                           "reviewed_by": labels_doc.get("reviewed_by")})
        for row in match["bank"]:
            bank.setdefault(row["record_id"], {"record_id": row["record_id"], "mask_id": row.get("mask_id"),
                                               "target": row.get("target"), "statuses": []})
            if row["status"] not in bank[row["record_id"]]["statuses"]:
                bank[row["record_id"]]["statuses"].append(row["status"])
        shown_result = {k: v for k, v in result.items() if k != "adjudication"}
        shown_result["capture_id"] = shown(result.get("capture_id"))
        results.append(shown_result)
    notes = [PSEUDONYM_NOTE] if identities == "pseudonymous" else []
    report = {
        "schema": SCHEMA, "report_id": report_id, "report_version": report_version, "date": date,
        "tool": {"name": "wpcmask", "version": __version__}, "kind": kind,
        "inputs": {"captures": captures, "labels": label_info, "identities": identities,
                   "bank": [bank[k] for k in sorted(bank, key=lambda x: str(x))]},
        "options": options, "results": results, "aggregate": met.aggregate(results),
        "limitations": list(STANDARD_LIMITATIONS) + notes + list(limitations),
    }
    errors = check(report)
    if errors:
        raise ValueError("; ".join(errors))
    return report


def check(report):
    """Return a list of problems (empty when the report is acceptable)."""
    if not isinstance(report, dict):
        return ["report must be an object"]
    if report.get("schema") != SCHEMA:
        return ["unknown schema %r" % (report.get("schema"),)]
    errors = ["missing %s" % key for key in REQUIRED if key not in report]
    errors.extend("unknown key %s" % key for key in sorted(report) if key not in REQUIRED)
    if errors:
        return errors
    for key in ("report_id", "report_version"):
        if not isinstance(report[key], str) or not report[key]:
            errors.append("%s must be a non-empty string" % key)
    if not isinstance(report["date"], str) or not DATE_RE.match(report["date"]):
        errors.append("date must be YYYY-MM-DD")
    if report["kind"] not in KINDS:
        errors.append("kind must be one of %s" % ", ".join(KINDS))
    if not isinstance(report["limitations"], list) or not report["limitations"]:
        errors.append("limitations must be a non-empty list")
    if not isinstance(report["results"], list):
        errors.append("results must be a list")
    inputs = report["inputs"] if isinstance(report["inputs"], dict) else {}
    if inputs.get("identities", "pseudonymous") not in IDENTITIES:
        errors.append("inputs.identities must be one of %s" % ", ".join(IDENTITIES))
    elif inputs.get("identities", "pseudonymous") == "pseudonymous":
        text = json.dumps(report, sort_keys=True)
        if SHA256_RE.search(text) or "sha256:" in text:
            errors.append("a pseudonymous report must not contain digests or content-bound capture IDs")
    return errors
