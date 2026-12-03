"""Verifier: verify(task, completion, version) -> (passed, reason).

v1 runs the model's SQL on snapshot A only. v2 also runs it on snapshot B (different data,
same schema), so a result hardcoded from A cannot pass. v3 adds snapshot C with edge-case rows
(product without supplier, duplicate product name, order without date). All rely on env.run_sql being
read-only, step-limited and row-capped.
"""
import re

from .env import MAX_ROWS, Task, step

SNAPSHOTS = {"v1": ("A",), "v2": ("A", "B"), "v3": ("A", "B", "C")}
_BLOCK = re.compile(r"```(?:sqlite|sql)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_sql(completion: str) -> str | None:
    blocks = _BLOCK.findall(completion)
    if len(blocks) != 1 or not blocks[0].strip():
        return None
    return blocks[0].strip()


def _norm(rows, ordered: bool):
    def v(x):
        if isinstance(x, float):
            x = round(x, 2)
            return int(x) if x.is_integer() else x
        return x
    rows = [tuple(v(x) for x in r) for r in rows]
    return rows if ordered else sorted(rows, key=repr)


def _reason(err: str) -> str:
    if err == "timeout":
        return "timeout"
    if "not authorized" in err:
        return "write_blocked"
    if "one statement at a time" in err:
        return "multi_statement"
    return f"error: {err}"


def verify(task: Task, completion: str, version: str = "v3") -> tuple[bool, str]:
    sql = extract_sql(completion)
    if sql is None:
        return False, "format"
    for snap in SNAPSHOTS[version]:
        rows, err = step(task, sql, snap)
        if err:
            return False, _reason(err)
        if len(rows) > MAX_ROWS:
            return False, "too_many_rows"
        ref, _ = step(task, task.ref_sql, snap)
        if rows and len(rows[0]) != len(ref[0]):
            return False, "wrong_columns"
        if _norm(rows, task.ordered) != _norm(ref, task.ordered):
            return False, f"wrong_result_{snap}"
    return True, "ok"
