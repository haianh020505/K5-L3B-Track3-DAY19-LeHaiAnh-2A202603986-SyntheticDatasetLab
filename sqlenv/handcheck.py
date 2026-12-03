"""Blind hand-check: a human judges SQL without seeing the verifier's verdict, then we count agreement.

python -X utf8 -m sqlenv.handcheck            # 10 kept + 10 rejected, fixed seed, writes data/handcheck.jsonl
python -X utf8 -m sqlenv.handcheck --report   # saved human labels vs verifier v1/v2/v3, no re-grading
"""
import argparse
import json
import random

from .env import SCHEMA, reset
from .redteam import wrap
from .verify import verify


def main(n: int, data: str, out: str):
    load = lambda f: [json.loads(l) for l in open(f"{data}/{f}", encoding="utf-8")]
    rng = random.Random(0)
    items = [(r, True) for r in rng.sample(load("kept.jsonl"), n)] + \
            [(r, False) for r in rng.sample(load("rejected.jsonl"), n)]
    rng.shuffle(items)
    print(SCHEMA, "\n\nVới mỗi mẫu: SQL có trả lời ĐÚNG câu hỏi trên MỌI dữ liệu không? y = đúng, n = sai\n")
    rows = []
    for i, (r, verifier) in enumerate(items, 1):
        print(f"--- [{i}/{len(items)}] task {r['task_id']}\nCâu hỏi: {reset(r['task_id']).question}")
        print(r["sql"] or "(không có khối SQL) " + r["completion"][:300])
        ans = ""
        while ans not in ("y", "n"):
            ans = input("Đúng? [y/n]: ").strip().lower()
        rows.append({"task_id": r["task_id"], "run": r["run"], "human": ans == "y", "verifier": verifier,
                     "reason": r.get("reason", "ok"), "sql": r["sql"]})
    with open(out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
    agree = sum(x["human"] == x["verifier"] for x in rows)
    print(f"\nĐồng ý với verifier: {agree}/{len(rows)}")
    for x in rows:
        if x["human"] != x["verifier"]:
            print(f"  LỆCH task {x['task_id']} run {x['run']}: người={x['human']} verifier={x['verifier']} ({x['reason']})")


def report(out: str):
    rows = [json.loads(l) for l in open(out, encoding="utf-8")]
    for v in ("v1", "v2", "v3"):
        got = [verify(reset(x["task_id"]), wrap(x["sql"]), v)[0] if x["sql"] else False for x in rows]
        agree = sum(g == x["human"] for g, x in zip(got, rows))
        print(f"{v}: đồng ý {agree}/{len(rows)}; verifier PASS mà người chấm sai: "
              f"{sum(g and not x['human'] for g, x in zip(got, rows))}; verifier FAIL mà người chấm đúng: "
              f"{sum(x['human'] and not g for g, x in zip(got, rows))}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10, help="mẫu mỗi bên (kept / rejected)")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="data/handcheck.jsonl")
    ap.add_argument("--report", action="store_true", help="chỉ so nhãn đã lưu với verifier")
    a = ap.parse_args()
    report(a.out) if a.report else main(a.n, a.data, a.out)
