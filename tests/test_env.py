from sqlenv.env import TEMPLATES_NAMES, prompt, reset, step


def test_reset_deterministic():
    assert reset(7) == reset(7)


def test_task_valid_on_both_snapshots():
    for s in range(200):
        t = reset(s)
        a, ea = step(t, t.ref_sql, "A")
        b, eb = step(t, t.ref_sql, "B")
        assert ea is None and eb is None, (s, ea, eb)
        assert a and a != b, s


def test_all_templates_used():
    assert {reset(s).template for s in range(len(TEMPLATES_NAMES))} == set(TEMPLATES_NAMES)


def test_step_returns_error_on_bad_sql():
    rows, err = step(reset(0), "SELEC nope")
    assert rows is None and err


def test_prompt_has_schema_question_and_format():
    t = reset(3)
    p = prompt(t)
    assert "CREATE TABLE products" in p and t.question in p and "```sql" in p
