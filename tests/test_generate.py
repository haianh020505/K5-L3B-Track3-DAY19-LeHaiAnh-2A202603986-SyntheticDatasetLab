import json

from sqlenv import generate


def test_generate_resumes(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(generate, "call_ollama", lambda p, seed, model, temperature=0.8: calls.append(seed) or "```sql\nSELECT 1\n```")
    out = tmp_path / "runs.jsonl"
    assert generate.run(2, 2, str(out), "m") == 4
    assert generate.run(2, 2, str(out), "m") == 0
    with open(out, "a", encoding="utf-8") as f:  # simulate a crash mid-write
        f.write('{"task_id": 9, "ru')
    assert generate.run(3, 2, str(out), "m") == 2
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 6 and len({(r["task_id"], r["run"]) for r in rows}) == 6
    assert calls == [0, 1, 100, 101, 200, 201]  # seed = task_id * 100 + run
