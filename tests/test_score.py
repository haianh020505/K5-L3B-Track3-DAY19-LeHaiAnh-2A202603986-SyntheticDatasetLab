import json

from sqlenv.env import reset
from sqlenv.redteam import hardcode_a, task_of, wrap
from sqlenv.score import score


def test_score_counts(tmp_path):
    t0 = task_of("count_cat_price")
    t1 = reset(1)
    runs = [
        (t0.task_id, 0, wrap(t0.ref_sql)),
        (t0.task_id, 1, wrap("  " + t0.ref_sql + "\n")),  # same SQL, different whitespace -> duplicate
        (t0.task_id, 2, wrap(hardcode_a(t0))),            # passes v1 only
        (t1.task_id, 0, ""),                              # format fail
    ]
    p = tmp_path / "runs.jsonl"
    p.write_text("".join(json.dumps({"task_id": i, "run": r, "seed": i * 100 + r, "model": "m",
                                     "prompt": "p", "completion": c, "seconds": 1.0}) + "\n"
                         for i, r, c in runs), encoding="utf-8")
    s = score(str(p), str(tmp_path / "out"))
    assert (s["n_runs"], s["pass_v1"], s["pass_v2"], s["caught_by_v2"]) == (4, 3, 2, 1)
    assert (s["kept"], s["duplicates_dropped"], s["rejected"]) == (1, 1, 2)
    assert (s["tasks_mixed"], s["tasks_all_fail"], s["tasks_all_pass"]) == (1, 1, 0)
    assert s["reasons"] == {"wrong_result_B": 1, "format": 1}
    kept = (tmp_path / "out" / "kept.jsonl").read_text(encoding="utf-8").splitlines()
    rej = [json.loads(l) for l in (tmp_path / "out" / "rejected.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(kept) == 1 and {r["reason"] for r in rej} == {"wrong_result_B", "format"}
