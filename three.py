"""Run on the local DocLens service. DeepSeek requests incur usage charges."""

import json
import sys
import requests
from pathlib import Path


def run():
    out = Path("runs/three")
    out.mkdir(exist_ok=True, parents=True)
    questions = [
        json.loads(s) for s in Path("fresh.jsonl").read_text("utf8").splitlines()
    ]
    for provider in ("deepseek", "local", "extract"):
        for q in questions:
            p = out / f"{provider}-{q['qid']}.json"
            if p.exists():
                continue
            response = requests.post(
                "http://127.0.0.1:8765/ask",
                json={"query": q["query"], "provider": provider, "mode": "D"},
                timeout=150,
            )
            response.raise_for_status()
            r = response.json()
            print(
                p.name, r["status"], r["usage"].get("model"), r["total_ms"], flush=True
            )
            if r["status"] in ("error", "timeout"):
                sys.exit(str(r["missing"]))
            p.write_text(json.dumps(r, ensure_ascii=False), "utf8")


if __name__ == "__main__":
    run()
