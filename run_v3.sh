#!/usr/bin/env bash
# Diagnose ccg2lambda failures. Run from the repo root:  bash run_v3.sh
set -euo pipefail
docker run --rm -v "$PWD":/work -v ccg-cache:/root/.cache/depccg -w /work ccg-lift \
    python scripts/diag_semfail.py
