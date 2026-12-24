"""Shared helpers for inventory tests."""
import os
import shutil
import tempfile

from wpcmask.inventory import build, jsonutil

from tests.inventory import synthetic_source

DATE = "2026-01-02"
LABEL = "synthetic-tree-1"


class TempDirMixin(object):
    def make_temp(self):
        path = tempfile.mkdtemp(prefix="wpcinv-")
        self.addCleanup(shutil.rmtree, path, True)
        return path


def build_synthetic(base, overrides=None, out_name="catalogue", evidence=None, manual=None):
    """Write the synthetic tree under ``base/src-tree`` and build a catalogue into ``base/out_name``."""
    root = os.path.join(base, "src-tree-" + out_name)
    synthetic_source.write_tree(root, overrides)
    out = os.path.join(base, out_name)
    os.makedirs(out)
    if evidence is not None:
        jsonutil.write_json(os.path.join(out, "evidence-status.json"), evidence)
    if manual is not None:
        jsonutil.write_json(os.path.join(out, "manual-revisions.json"), manual)
    summary = build.build_catalogue(root, out, DATE, LABEL, source_repo="https://example.invalid/synthetic",
                                    source_commit=synthetic_source.SYN_COMMIT)
    return root, out, summary


def load(out, name):
    return jsonutil.read_json(os.path.join(out, name))


def items_by(out, name, key):
    return dict((item[key], item) for item in load(out, name)["items"])
