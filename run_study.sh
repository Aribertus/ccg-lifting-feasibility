#!/usr/bin/env bash
# Full feasibility-study run (protocol v1 + amendment A1).
# Run from the repo root:   bash run_study.sh
# Every summary lands in data/results/; the whole console log in
# data/results/run_log.txt. Safe to rerun: parsed cells are cached.
set -euo pipefail
IMG=ccg-lift
VOL=ccg-cache
EVENT=/opt/ccg2lambda/en/semantic_templates_en_event.yaml
run() { docker run --rm -v "$PWD":/work -v $VOL:/root/.cache/depccg -w /work $IMG "$@"; }

mkdir -p data/results
exec > >(tee -a data/results/run_log.txt) 2>&1
echo "===== study run started $(date) ====="

echo "== 0. preflight =="
run test -f "$EVENT" || { echo "event templates not found at $EVENT"; exit 1; }
run test -d /root/.cache/depccg/tri_headfirst || { echo "parser model missing: run bash docker/smoke.sh first"; exit 1; }
sha256sum data/generations.jsonl | tee data/results/FROZEN_generations.sha256
echo "corpus frozen: $(wc -l < data/generations.jsonl) generations"

echo "== 1. segment + filter =="
run python scripts/segment_filter.py data/generations.jsonl \
    --out data/corpus.jsonl --log data/rejections.jsonl \
    | tee data/results/01_segment.json

echo "== 2. subsamples (seeded) =="
run python scripts/make_subsamples.py

echo "== 3. parse full corpus, primary templates (the long step) =="
run python scripts/run_parse.py --corpus data/corpus.jsonl \
    --outdir data/parses --out data/parsed.jsonl

echo "== 4. H3: coverage by register and model =="
run python scripts/metrics_h3.py --corpus data/corpus.jsonl \
    --parsed data/parsed.jsonl --out data/h3_frame.csv \
    | tee data/results/04_h3.txt

echo "== 5. H1 + H2 on the subsample =="
run python scripts/filter_parsed.py
run python scripts/metrics_h1.py data/parsed_sub.jsonl \
    --out data/h1_pairs.jsonl | tee data/results/05_h1.json
run python scripts/metrics_h2.py data/parsed_sub.jsonl \
    --out data/h2_leads.jsonl | tee data/results/06_h2.json

echo "== 6. Route A prefix re-parsing (second long step) =="
run python scripts/run_prefix.py --subsample data/subsample.jsonl \
    --out data/prefixes.jsonl
run python scripts/metrics_h2_prefix.py --prefixes data/prefixes.jsonl \
    --parsed data/parsed_sub.jsonl | tee data/results/07_h2_prefix.json

echo "== 7. sensitivity: event templates on the subsample (amendment A1) =="
run python scripts/run_parse.py --corpus data/subsample.jsonl \
    --outdir data/parses_event --out data/parsed_sub_event.jsonl \
    --templates "$EVENT"
run python scripts/metrics_h1.py data/parsed_sub_event.jsonl \
    --out data/h1_pairs_event.jsonl | tee data/results/08_h1_event.json
run python scripts/metrics_h2.py data/parsed_sub_event.jsonl \
    --out data/h2_leads_event.jsonl | tee data/results/09_h2_event.json

echo "===== ALL DONE $(date) ====="
echo "Send back the folder data/results (zip it)."
