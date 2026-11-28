#!/usr/bin/env bash
# Extract the 1-best trees for the rotation experiment. Run from the repo root.
set -euo pipefail
docker run --rm -v "$PWD":/work -w /work ccg-lift python scripts/extract_1best.py
