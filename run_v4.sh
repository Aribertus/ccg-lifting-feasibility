#!/usr/bin/env bash
# Amendment A3: switch to event templates by re-semantizing the cached parse
# trees (no re-parsing), then recompute H3 and H2 (A2 metric). Run from the
# repo root:   bash run_v4.sh
set -euo pipefail
run() { docker run --rm -v "$PWD":/work -w /work ccg-lift "$@"; }
PRIMARY=/opt/ccg2lambda/en/semantic_templates_en_emnlp2015.yaml
EVENT=/opt/ccg2lambda/en/semantic_templates_en_event.yaml
mkdir -p data/results
exec > >(tee -a data/results/run_v4_log.txt) 2>&1
echo "===== v4 started $(date) ====="

echo "== check: re-semantizing with the ORIGINAL templates must reproduce lift 0.403 =="
run python scripts/resemantize.py --templates $PRIMARY --out data/parsed_resem_primary.jsonl

echo "== re-semantize the full corpus with the event templates =="
run python scripts/resemantize.py --templates $EVENT --out data/parsed_event_full.jsonl

echo "== H3 with event templates =="
run python scripts/metrics_h3.py --corpus data/corpus.jsonl --parsed data/parsed_event_full.jsonl \
    --out data/h3_frame_event.csv | tee data/results/14_h3_event.txt

echo "== H2 (A2 metric) with event templates, full corpus =="
run python scripts/metrics_h2_v2.py data/parsed_event_full.jsonl --corpus data/corpus.jsonl \
    --out data/h2v2_leads_event_full.jsonl | tee data/results/15_h2v2_event_full.json

echo "== H2 (A2 metric) with original templates, for comparison =="
run python scripts/metrics_h2_v2.py data/parsed.jsonl --corpus data/corpus.jsonl \
    --out data/h2v2_leads.jsonl | tee data/results/16_h2v2_primary.json

cp data/h3_frame_event.csv data/h2v2_leads_event_full.jsonl data/results/
echo "===== V4 DONE $(date) ====="
