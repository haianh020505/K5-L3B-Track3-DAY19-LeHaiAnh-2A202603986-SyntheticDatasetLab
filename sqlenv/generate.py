"""Sample k completions per task from a local Ollama model; append raw outputs to a JSONL file.

python -m sqlenv.generate --n 60 --k 4 --out data/runs.jsonl --model qwen2.5:1.5b
Re-running resumes: (task_id, run) pairs already in --out are skipped.
"""
import argparse
import json
import os
import time
import urllib.request

from .env import prompt, reset

OLLAMA = "http://localhost:11434/api/generate"


def call_ollama(p: str, seed: int, model: str, temperature: float = 0.8) -> str:
    body = {"model": model, "prompt": p, "stream": False,
            "options": {"temperature": temperature, "seed": seed, "num_predict": 256, "num_ctx": 2048}}
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["response"]


def _load_done(out: str) -> set:
    """Read finished runs; drop a half-written trailing line left by a crash."""
    if not os.path.exists(out):
        return set()
    with open(out, encoding="utf-8") as f:
        lines = f.read().splitlines()
    good = []
    for line in lines:
        try:
            good.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    if len(good) != len(lines):
        with open(out + ".tmp", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in good)
        os.replace(out + ".tmp", out)
    return {(r["task_id"], r["run"]) for r in good}


def run(n: int, k: int, out: str, model: str, start: int = 0) -> int:
    done = _load_done(out)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    new = 0
    with open(out, "a", encoding="utf-8") as f:
        for task_id in range(start, start + n):
            task = reset(task_id)
            p = prompt(task)
            for r in range(k):
                if (task_id, r) in done:
                    continue
                seed, t0 = task_id * 100 + r, time.time()
                completion = call_ollama(p, seed, model)
                rec = {"task_id": task_id, "run": r, "seed": seed, "model": model, "prompt": p,
                       "completion": completion, "seconds": round(time.time() - t0, 2)}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                new += 1
                print(f"task {task_id} run {r}: {rec['seconds']}s", flush=True)
    return new


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--out", default="data/runs.jsonl")
    ap.add_argument("--model", default="qwen2.5:1.5b")
    a = ap.parse_args()
    print(f"new runs: {run(a.n, a.k, a.out, a.model, a.start)}")
