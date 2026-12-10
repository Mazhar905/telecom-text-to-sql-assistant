"""Execution accuracy: run Claude's SQL and the reference SQL, and compare the results.
Run: python -m telecomsql.evaluate  (needs ANTHROPIC_API_KEY)"""
import json
from pathlib import Path

import anthropic

from .assistant import DB_PATH, write_sql
from .db import connect, run_query, schema_text


def normalize(rows) -> list[tuple]:
    """Compare values, not column names or row order. Round floats so 12.3 == 12.30."""
    out = []
    for r in rows:
        out.append(tuple(round(v, 1) if isinstance(v, float) else v for v in r))
    return sorted(out, key=repr)


def main() -> None:
    cases = [json.loads(l) for l in Path("eval/golden.jsonl").read_text().splitlines() if l.strip()]
    client = anthropic.Anthropic()
    schema = schema_text(DB_PATH)
    conn = connect(DB_PATH)
    correct = 0
    for case in cases:
        expected = normalize(run_query(conn, case["sql"]).rows)
        draft, result, attempts = write_sql(case["question"], schema, client)
        ok = result is not None and normalize(result.rows) == expected
        correct += ok
        print(f"{case['id']} {'PASS' if ok else 'FAIL'} attempts={len(attempts)}  {case['question']}")
    print(f"\nExecution accuracy: {correct}/{len(cases)} = {correct / len(cases):.0%}")


if __name__ == "__main__":
    main()
