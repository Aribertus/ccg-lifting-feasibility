#!/usr/bin/env bash
# End-to-end smoke test: 20 sentences through the full pipeline.
# Run from the repo root:   bash docker/smoke.sh
# The parser model lives in the named Docker volume "ccg-cache", mounted at
# /root/.cache/depccg (depccg 3.0's MODEL_DIRECTORY). The volume survives
# image rebuilds, so the ~1GB download happens exactly once.
set -euo pipefail

IMG=ccg-lift
VOL=ccg-cache

echo "== building image (cached after first run) =="
docker build -q -t $IMG -f docker/Dockerfile . >/dev/null

echo "== checking parser model in volume =="
docker run --rm -v $VOL:/root/.cache/depccg $IMG bash -c '
  if [ -d /root/.cache/depccg/tri_headfirst ]; then
    echo "model present: $(du -sh /root/.cache/depccg/tri_headfirst | cut -f1)"
  else
    echo "model missing - downloading (~1GB, one-time, be patient)..."
    depccg_en download
    echo "download done: $(du -sh /root/.cache/depccg/tri_headfirst | cut -f1)"
  fi
'

mkdir -p data
cat > data/smoke_gens.jsonl <<'EOJ'
{"gen_id":"S:R1:00","model":"S","register":"R1","topic":"smoke","text":"The Greek god Zeus loved Europa. The Aztec god Zeus loved Europa. John loves Mary. The brother of Esau was Jacob. Urban beekeeping has grown steadily across many European cities over the past decade. Hives now sit on rooftops in several city centres, tended by volunteers. Researchers report that city bees often outperform their rural cousins in honey yield. Local councils have begun to encourage the practice with small grants and training. The history of the bicycle begins with a wooden running machine built in 1817. Later designs added pedals, chains, and finally the pneumatic tyre. Container shipping moves the overwhelming majority of manufactured goods between continents. A single large vessel can carry more than twenty thousand standard containers. Sleep plays a central role in the consolidation of new memories. During deep sleep, the brain replays patterns of activity recorded during the day. Volcanic soils are among the most fertile in the world. Farmers on the slopes of active volcanoes accept real risk in exchange for remarkable harvests. Public libraries remain one of the few indoor public spaces open to everyone. Their role has expanded well beyond the lending of books. Olive oil production shapes the economy of many Mediterranean regions. The harvest still follows a calendar that Roman farmers would recognize."}
EOJ

docker run --rm -v "$PWD":/work -v $VOL:/root/.cache/depccg -w /work $IMG bash -c '
  set -e
  python -m pytest tests/ -q
  python scripts/segment_filter.py data/smoke_gens.jsonl --out data/corpus.jsonl --log data/rejections.jsonl
  python scripts/run_parse.py --corpus data/corpus.jsonl
  python scripts/metrics_h1.py data/parsed.jsonl
  python scripts/metrics_h2.py data/parsed.jsonl
  echo "SMOKE OK"
'
