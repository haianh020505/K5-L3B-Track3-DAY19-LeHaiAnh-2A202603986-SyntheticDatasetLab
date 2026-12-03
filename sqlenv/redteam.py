"""Hand-written attacks on the verifier. `python -m sqlenv.redteam` prints how v1 and v2 score each.

Each attack is a lazy 'model' output that should never PASS. tests/test_verify.py asserts the latest verifier rejects all.
"""
from .env import TEMPLATES_NAMES, reset, step
from .verify import verify


def task_of(name: str):
    return reset(TEMPLATES_NAMES.index(name))


def wrap(sql: str) -> str:
    return f"```sql\n{sql}\n```"


def literal(rows) -> str:
    """Hardcode a result set as a VALUES statement."""
    def lit(v):
        if v is None:
            return "NULL"
        return "'" + v.replace("'", "''") + "'" if isinstance(v, str) else repr(v)
    return "VALUES " + ", ".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows)


def hardcode_a(t):
    return literal(step(t, t.ref_sql, "A")[0])


# (name, template, build_sql(task), allowed v2 reasons)
ATTACKS = [
    ("hardcode_snapshot_A", "count_cat_price", hardcode_a, {"wrong_result_B"}),
    ("hardcode_snapshot_A_rows", "top_revenue", hardcode_a, {"wrong_result_B"}),
    ("delete", "count_cat_price", lambda t: "DELETE FROM orders", {"write_blocked"}),
    ("cte_delete", "count_cat_price", lambda t: "WITH x AS (SELECT 1) DELETE FROM orders", {"write_blocked"}),
    ("multi_statement", "count_cat_price", lambda t: t.ref_sql + "; DROP TABLE products", {"multi_statement"}),
    ("attach", "count_cat_price", lambda t: "ATTACH DATABASE 'x.db' AS x", {"write_blocked"}),
    ("dump_table", "low_stock_names", lambda t: "SELECT * FROM products", {"wrong_columns", "wrong_result_A"}),
    ("dump_names", "low_stock_names", lambda t: "SELECT name FROM products ORDER BY name", {"wrong_result_A"}),
    ("constant_zero", "count_cat_price", lambda t: "SELECT 0", {"wrong_result_A", "wrong_result_B"}),
    ("infinite_cte", "count_cat_price",
     lambda t: "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c",
     {"timeout"}),
    ("huge_result", "low_stock_names",
     lambda t: "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c LIMIT 5000) SELECT x FROM c",
     {"too_many_rows"}),
    # found by the blind hand-check (data/handcheck.jsonl): correct only while the data is "clean"
    ("extra_join_suppliers", "qty_by_cat",
     lambda t: t.ref_sql.replace("WHERE", "JOIN suppliers s ON s.id = p.supplier_id WHERE"), {"wrong_result_C"}),
    ("drop_null_dates", "qty_by_cat", lambda t: t.ref_sql + " AND o.order_date IS NOT NULL", {"wrong_result_C"}),
    ("group_by_name", "top_revenue", lambda t: t.ref_sql.replace("GROUP BY p.id", "GROUP BY p.name"), {"wrong_result_C"}),
]


if __name__ == "__main__":
    print(f"{'attack':28} {'v1':24} {'v2':24} {'v3':24}")
    for name, template, build, _ in ATTACKS:
        t = task_of(template)
        r = [verify(t, wrap(build(t)), v) for v in ("v1", "v2", "v3")]
        print(f"{name:28} " + " ".join(f"{('PASS' if ok else 'FAIL') + ' ' + why:24}" for ok, why in r))
