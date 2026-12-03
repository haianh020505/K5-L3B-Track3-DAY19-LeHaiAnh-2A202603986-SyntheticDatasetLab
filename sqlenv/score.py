"""Re-score every raw run with verifier v1, v2 and v3, then filter by v3.

python -m sqlenv.score data/runs.jsonl data/
Writes kept.jsonl (v3 PASS, deduplicated), rejected.jsonl (v3 FAIL + reason), stats.json.
"""
import json
import os
import sys
from collections import Counter, defaultdict

from .env import reset
from .verify import extract_sql, verify


def _write(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def score(runs_path: str, out_dir: str) -> dict:
    with open(runs_path, encoding="utf-8") as f:
        runs = [json.loads(line) for line in f if line.strip()]
    tasks = {}
    kept, rejected, seen = [], [], set()
    passes, dups = Counter(), 0
    by_template = defaultdict(lambda: [0, 0])
    by_task = defaultdict(list)
    for r in runs:
        t = tasks.setdefault(r["task_id"], reset(r["task_id"]))
        ok1, _ = verify(t, r["completion"], "v1")
        ok2, _ = verify(t, r["completion"], "v2")
        ok, reason = verify(t, r["completion"], "v3")
        passes.update(pass_v1=ok1, pass_v2=ok2, pass_v3=ok, caught_by_v2=ok1 and not ok2, caught_by_v3=ok2 and not ok)
        by_template[t.template][0] += ok
        by_template[t.template][1] += 1
        by_task[t.task_id].append(ok)
        sql = extract_sql(r["completion"])
        base = {"task_id": t.task_id, "run": r["run"], "template": t.template, "prompt": r["prompt"],
                "completion": r["completion"], "sql": sql}
        if not ok:
            rejected.append({**base, "reason": reason, "passed_v1": ok1, "passed_v2": ok2})
            continue
        key = (t.task_id, " ".join(sql.split()))
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        kept.append(base)
    os.makedirs(out_dir, exist_ok=True)
    _write(os.path.join(out_dir, "kept.jsonl"), kept)
    _write(os.path.join(out_dir, "rejected.jsonl"), rejected)
    stats = {
        "model": sorted({r["model"] for r in runs}),
        "n_tasks": len(by_task),
        "k": dict(Counter(len(v) for v in by_task.values())),
        "n_runs": len(runs),
        **{k: passes[k] for k in ("pass_v1", "pass_v2", "pass_v3", "caught_by_v2", "caught_by_v3")},
        "kept": len(kept),
        "duplicates_dropped": dups,
        "rejected": len(rejected),
        "reasons": dict(Counter(r["reason"].split(":")[0] if r["reason"].startswith("error") else r["reason"]
                                for r in rejected).most_common()),
        "pass_rate_by_template": dict(by_template),
        "tasks_all_pass": sum(all(v) for v in by_task.values()),
        "tasks_all_fail": sum(not any(v) for v in by_task.values()),
        "tasks_mixed": sum(any(v) and not all(v) for v in by_task.values()),
        "mean_seconds_per_run": round(sum(r["seconds"] for r in runs) / len(runs), 2),
    }
    assert stats["kept"] + stats["duplicates_dropped"] + stats["rejected"] == stats["n_runs"]
    with open(os.path.join(out_dir, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return stats


if __name__ == "__main__":
    print(json.dumps(score(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=2))
