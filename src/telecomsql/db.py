"""Read-only access to the telecom database, with a guard so generated SQL can only read."""
import sqlite3
from dataclasses import dataclass

MAX_ROWS = 200

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}


class UnsafeSQL(ValueError):
    pass


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    truncated: bool

    def as_markdown(self, limit: int = 50) -> str:
        if not self.rows:
            return "(no rows)"
        head = "| " + " | ".join(self.columns) + " |\n|" + "---|" * len(self.columns)
        body = "\n".join("| " + " | ".join(str(v) for v in r) + " |" for r in self.rows[:limit])
        more = f"\n... {len(self.rows) - limit} more rows" if len(self.rows) > limit else ""
        return f"{head}\n{body}{more}"


def _authorizer(action, *_):
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.set_authorizer(_authorizer)
    return conn


def check_sql(sql: str) -> str:
    """Allow exactly one SELECT (or WITH ... SELECT) statement."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise UnsafeSQL("empty query")
    if ";" in s:
        raise UnsafeSQL("only one statement is allowed")
    if not s.split(None, 1)[0].upper() in ("SELECT", "WITH"):
        raise UnsafeSQL("only SELECT queries are allowed")
    return s


def run_query(conn: sqlite3.Connection, sql: str, max_rows: int = MAX_ROWS) -> QueryResult:
    cur = conn.execute(check_sql(sql))
    rows = cur.fetchmany(max_rows + 1)
    return QueryResult([d[0] for d in cur.description], rows[:max_rows], len(rows) > max_rows)


def schema_text(path: str) -> str:
    """The CREATE statements, which carry the column comments the model needs."""
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
        sample = {
            "plans.plan_id": [r[0] for r in conn.execute("SELECT plan_id FROM plans")],
            "cell_sites.city": [r[0] for r in conn.execute("SELECT DISTINCT city FROM cell_sites ORDER BY 1")],
            "cdrs.start_time range": list(conn.execute("SELECT min(start_time), max(start_time) FROM cdrs").fetchone()),
        }
    finally:
        conn.close()
    lines = [r[0] + ";" for r in rows]
    lines.append("-- Example values: " + "; ".join(f"{k}: {v}" for k, v in sample.items()))
    return "\n\n".join(lines)
