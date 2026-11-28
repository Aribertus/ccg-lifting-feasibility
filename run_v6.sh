#!/usr/bin/env bash
# Rotation experiment (amendment A4): H1 and incremental H2 on rotated
# depccg derivations. Needs data/onebest/ (bash run_v5.sh). ~25 min.
# Results already computed are in data/results/17_rotation_summary.json;
# this script reproduces them.  Run from the repo root:  bash run_v6.sh
set -euo pipefail
run() { docker run --rm -v "$PWD":/work -w /work ccg-lift "$@"; }
EVENT=/opt/ccg2lambda/en/semantic_templates_en_event.yaml
run python scripts/experiment_rotation.py data/onebest $EVENT data/rotation_event.jsonl
run python scripts/analyze_rot.py data/rotation_event.jsonl > data/results/17_rotation_summary.json
echo "===== V6 DONE ====="
