# Environment for the feasibility study: depccg v3 (PyTorch, no
# AllenNLP/Chainer) + ccg2lambda templates + spacy annotator + analysis.
#
# Build:   docker build -t ccg-lift -f docker/Dockerfile .
# Models:  docker run -v ccg-cache:/root/.cache/depccg ccg-lift depccg_en download
#          (models come from Google Drive; if the download is rate-limited,
#          fetch the "basic" model link from the depccg README in a browser
#          and drop the file into the ccg-cache volume.)
# Smoke:   bash docker/smoke.sh
# Run:     docker run -v $PWD:/work -v ccg-cache:/root/.cache/depccg \
#            -w /work ccg-lift python scripts/run_parse.py

FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential g++ git curl && \
    rm -rf /var/lib/apt/lists/*

# CPU torch keeps the image small; the study does not need a GPU.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir \
        depccg \
        spacy lxml nltk syntok pyyaml pandas statsmodels pytest && \
    python -m spacy download en_core_web_sm

# ccg2lambda semantic templates (depccg embeds the engine; the English
# template files live in the ccg2lambda repo)
RUN git clone --depth 1 https://github.com/mynlp/ccg2lambda.git /opt/ccg2lambda
ENV CCG2LAMBDA_TEMPLATES=/opt/ccg2lambda/en
RUN mkdir -p /work/en && cp /opt/ccg2lambda/en/semantic_templates_en_*.yaml /work/en/

WORKDIR /work
CMD ["bash"]
