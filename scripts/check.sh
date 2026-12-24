#!/bin/sh
# Runs every public check. Needs only Python 3.8+ and no private inputs.
set -eu
cd "$(dirname "$0")/.."
PYTHONPATH=src python3 -m unittest discover -s tests -t . -v
