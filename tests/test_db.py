import json
import sqlite3
from pathlib import Path

import pytest

from telecomsql.db import UnsafeSQL, connect, run_query, schema_text


@pytest.mark.parametrize("sql", [
    "DROP TABLE cdrs",
    "DELETE FROM cdrs",
    "SELECT 1; DROP TABLE cdrs",
    "UPDATE plans SET monthly_fee = 0",
    "",
])
def test_guard_blocks_non_select(db_path, sql):
    with pytest.raises(UnsafeSQL):
        run_query(connect(db_path), sql)


@pytest.mark.parametrize("sql", ["CREATE TABLE x (a)", "ATTACH DATABASE ':memory:' AS other", "PRAGMA writable_schema = 1"])
def test_connection_itself_is_read_only(db_path, sql):
    # Even if the text check were bypassed, the authorizer and mode=ro still refuse
    with pytest.raises(sqlite3.DatabaseError):
        connect(db_path).execute(sql)


def test_row_limit(db_path):
    res = run_query(connect(db_path), "SELECT * FROM cdrs", max_rows=10)
    assert len(res.rows) == 10 and res.truncated


def test_every_golden_query_runs(db_path):
    conn = connect(db_path)
    for line in Path("eval/golden.jsonl").read_text().splitlines():
        case = json.loads(line)
        assert run_query(conn, case["sql"]).columns, case["id"]


def test_schema_has_comments_and_examples(db_path):
    s = schema_text(db_path)
    assert "CREATE TABLE cdrs" in s and "out-of-bundle" in s and "Karachi" in s


def test_generator_is_deterministic(tmp_path):
    from telecomsql.generate import generate
    a = generate(str(tmp_path / "a.db"), seed=1, subscribers=50, days=3)
    b = generate(str(tmp_path / "b.db"), seed=1, subscribers=50, days=3)
    assert a == b
