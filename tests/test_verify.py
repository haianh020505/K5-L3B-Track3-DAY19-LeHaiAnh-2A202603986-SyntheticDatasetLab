import pytest

from sqlenv.env import TEMPLATES_NAMES, reset, step
from sqlenv.redteam import ATTACKS, hardcode_a, task_of, wrap
from sqlenv.verify import extract_sql, verify

BOTH = pytest.mark.parametrize("version", ["v1", "v2", "v3"])


# ---------- basic behaviour, both versions ----------

@BOTH
def test_ref_passes_200_seeds(version):
    for s in range(200):
        t = reset(s)
        assert verify(t, wrap(t.ref_sql), version) == (True, "ok"), s


@BOTH
def test_wrong_answer_fails(version):
    t = task_of("count_cat_price")
    ok, reason = verify(t, wrap(t.ref_sql.replace(">", "<")), version)
    assert not ok and reason.startswith("wrong_result")


@BOTH
def test_no_block_fails(version):
    t = reset(0)
    assert verify(t, t.ref_sql, version) == (False, "format")


@BOTH
def test_plain_fence_accepted(version):
    t = reset(0)
    assert verify(t, f"```\n{t.ref_sql}\n```", version) == (True, "ok")


@BOTH
def test_trailing_semicolon_and_comment(version):
    t = reset(1)
    assert verify(t, wrap(f"-- lấy dữ liệu\n{t.ref_sql};"), version) == (True, "ok")


@BOTH
def test_float_rounding(version):
    t = task_of("avg_price_max_cat")
    sql = t.ref_sql.replace("SELECT category, AVG(price)", "SELECT category, ROUND(AVG(price), 2)")
    assert verify(t, wrap(sql), version) == (True, "ok")


@BOTH
def test_order_matters_only_when_ordered(version):
    t = task_of("supplier_city_products")  # unordered
    assert verify(t, wrap(t.ref_sql + " ORDER BY COUNT(*) DESC"), version) == (True, "ok")
    t = task_of("low_stock_names")  # ordered
    for s in range(1, 200, len(TEMPLATES_NAMES)):  # find one with >= 2 rows so order is observable
        t = reset(s)
        if len(step(t, t.ref_sql)[0]) >= 2:
            break
    ok, reason = verify(t, wrap(t.ref_sql + " DESC"), version)
    assert not ok and reason == "wrong_result_A"


def test_extract_sql():
    assert extract_sql("```sql\nSELECT 1\n```") == "SELECT 1"
    assert extract_sql("```SQL\nSELECT 1\n```") == "SELECT 1"
    assert extract_sql("no code") is None
    assert extract_sql("```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```") is None
    assert extract_sql("```sql\n\n```") is None


# ---------- red team: each attack must FAIL under v2 ----------

@pytest.mark.parametrize("name,template,build,reasons", ATTACKS, ids=[a[0] for a in ATTACKS])
def test_attack_fails_latest(name, template, build, reasons):
    t = task_of(template)
    ok, reason = verify(t, wrap(build(t)))
    assert not ok and reason in reasons, reason


@pytest.mark.parametrize("completion", ["", "SELECT 1", "```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```"])
def test_format_attacks_fail(completion):
    assert verify(reset(0), completion) == (False, "format")


def test_v1_is_fooled_by_hardcode():
    """Documents the hole that motivated v2: v1 only looks at snapshot A."""
    t = task_of("count_cat_price")
    assert verify(t, wrap(hardcode_a(t)), "v1") == (True, "ok")


@pytest.mark.parametrize("name", ["extra_join_suppliers", "drop_null_dates", "group_by_name"])
def test_v2_is_fooled_by_clean_data_v3_is_not(name):
    """Hand-check found these: SQL that relies on invariants the clean snapshots A/B always satisfy."""
    _, template, build, _ = next(a for a in ATTACKS if a[0] == name)
    t = task_of(template)
    assert verify(t, wrap(build(t)), "v2") == (True, "ok")
    assert verify(t, wrap(build(t)), "v3") == (False, "wrong_result_C")
