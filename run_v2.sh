#!/usr/bin/env bash
# Re-scoring after the 2026-11-23 audit (no re-parsing). Run from the repo root:
#   bash run_v2.sh
set -euo pipefail
run() { docker run --rm -v "$PWD":/work -w /work ccg-lift "$@"; }
mkdir -p data/results
echo "== diagnostics: lift failures and H1 pair audit =="
run python scripts/diag_lift_h1.py | tee data/results/10_diag_summary.json
echo "== H2 (amendment A2): saturated availability, full corpus, primary templates =="
run python scripts/metrics_h2_v2.py data/parsed.jsonl --corpus data/corpus.jsonl \
    --out data/h2v2_leads.jsonl | tee data/results/11_h2v2.json
echo "== H2 (A2): event templates, subsample =="
run python scripts/metrics_h2_v2.py data/parsed_sub_event.jsonl --corpus data/corpus.jsonl \
    --out data/h2v2_leads_event.jsonl | tee data/results/12_h2v2_event.json
cp data/h2v2_leads.jsonl data/results/
echo "===== V2 DONE ====="
