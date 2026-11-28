"""Corpus step 01: generate raw text per (model x register) cell.

Both providers speak the OpenAI-compatible chat API, so one client
serves all four slots:
  provider "openai"     -> https://api.openai.com/v1      (OPENAI_API_KEY)
  provider "openrouter" -> https://openrouter.ai/api/v1   (OPENROUTER_API_KEY)

Decoding note (documented deviation, logged per record): OpenAI's
reasoning-tier models (the gpt-6 family) reject `temperature` and use
`max_completion_tokens`; they run at their fixed default sampling. The
OpenRouter slots receive temperature and max_tokens from config.yaml.
Every record carries `decoding_effective`, the parameters actually sent.

Every generation is logged verbatim with full request metadata so the
corpus is exactly reproducible from the log. Topics are cycled per cell
in a seeded shuffled order; generation i of a cell uses topic[i % 25],
so the topic random effect (H3) is crossed with model and register by
construction.

Usage:
  python scripts/gen_corpus.py --config config.yaml --out data/generations.jsonl
  # resume-safe: already-present gen_ids are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ENDPOINTS = {
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions",
                   "OPENROUTER_API_KEY"),
}


# models that answered "Reasoning is mandatory": never ask them to disable it
REASONING_MANDATORY: set[str] = set()


def build_body(provider: str, model: str, prompt: str,
               decoding: dict, attempt: int = 0) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
    }
    if provider == "openai":
        # reasoning-tier models: no temperature; token cap must leave room
        # for hidden reasoning tokens on top of the visible completion
        body["max_completion_tokens"] = decoding["max_tokens"] + 2048
    else:
        body["temperature"] = decoding["temperature"]
        if attempt < 2 and model not in REASONING_MANDATORY:
            # thinking models (e.g. Gemini 4) can spend the whole cap on
            # hidden reasoning, returning an empty message: ask OpenRouter
            # to disable reasoning first...
            body["max_tokens"] = decoding["max_tokens"]
            body["reasoning"] = {"enabled": False}
        else:
            # ...and if that is refused or still empty, allow headroom for
            # reasoning plus the visible completion instead
            body["max_tokens"] = decoding["max_tokens"] + 4096
    return body


def chat(provider: str, model: str, prompt: str, decoding: dict,
         retries: int = 8) -> tuple[str, dict]:
    url, key_env = ENDPOINTS[provider]
    key = os.environ.get(key_env)
    if not key:
        raise SystemExit(f"environment variable {key_env} is not set")
    for attempt in range(retries):
        body = build_body(provider, model, prompt, decoding, attempt)
        data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        })
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                payload = json.load(resp)
            text = payload["choices"][0]["message"]["content"]
            if not text or not text.strip():
                raise ValueError("empty completion")
            effective = {k: v for k, v in body.items() if k != "messages"}
            return text, effective
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode()[:400]
            except Exception:
                pass
            if exc.code == 400 and "Reasoning is mandatory" in detail:
                # not a failure of the request content: switch variant now
                REASONING_MANDATORY.add(model)
                print(f"  [{provider}:{model}] reasoning is mandatory; "
                      "using enlarged token cap from now on", flush=True)
                continue
            wait = min(2 ** attempt * 5, 300)
            print(f"  [{provider}:{model}] attempt {attempt+1}: "
                  f"HTTP {exc.code} {detail}; retrying in {wait}s")
            time.sleep(wait)
        except Exception as exc:  # noqa: BLE001 - log and back off
            wait = min(2 ** attempt * 5, 300)
            print(f"  [{provider}:{model}] attempt {attempt+1} failed "
                  f"({exc}); retrying in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"generation failed after {retries} attempts")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--out", type=Path, default=Path("data/generations.jsonl"))
    args = ap.parse_args()

    cfg = yaml.safe_load(args.config.read_text())
    registers = yaml.safe_load(
        (Path("prompts") / "registers.yaml").read_text())
    topics = [t.strip() for t in
              (Path("prompts") / "topics.txt").read_text().splitlines()
              if t.strip()]

    rng = random.Random(cfg["seed"])
    done: set[str] = set()
    if args.out.exists():
        for line in args.out.open():
            done.add(json.loads(line)["gen_id"])

    n_gens = cfg["max_generations_per_cell"]
    skipped: list[str] = []
    with args.out.open("a") as fout:
        for slot, mcfg in cfg["models"].items():
            for reg in cfg["registers"]:
                cell_topics = topics[:]
                rng.shuffle(cell_topics)
                for i in range(n_gens):
                    gen_id = f"{slot}:{reg}:{i:02d}"
                    if gen_id in done:
                        continue
                    topic = cell_topics[i % len(cell_topics)]
                    prompt = registers[reg]["template"].format(topic=topic)
                    print(f"{gen_id}  ({mcfg['model']}, topic: {topic})",
                          flush=True)
                    try:
                        text, effective = chat(mcfg["provider"], mcfg["model"],
                                               prompt, cfg["decoding"])
                    except RuntimeError as exc:
                        skipped.append(gen_id)
                        print(f"  SKIPPED {gen_id}: {exc} "
                              "(rerun the script later to fill it in)",
                              flush=True)
                        continue
                    fout.write(json.dumps({
                        "gen_id": gen_id,
                        "model": slot,
                        "model_id": mcfg["model"],
                        "provider": mcfg["provider"],
                        "register": reg,
                        "topic": topic,
                        "prompt": prompt,
                        "decoding": cfg["decoding"],
                        "decoding_effective": effective,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                   time.gmtime()),
                        "text": text,
                    }) + "\n")
                    fout.flush()

    total = len(cfg["models"]) * len(cfg["registers"]) * n_gens
    print(f"\nDONE. {len(done) + 0} were already present at start; "
          f"{len(skipped)} skipped this run of {total} planned.")
    if skipped:
        print("Skipped (rerun to fill in): " + ", ".join(skipped))


if __name__ == "__main__":
    main()
