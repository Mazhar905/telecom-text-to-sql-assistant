"""Question -> SQL (Claude) -> run read-only -> summary (Claude)."""
import os
from dataclasses import dataclass, field

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

from .db import QueryResult, connect, run_query, schema_text

load_dotenv()

MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
DB_PATH = os.getenv("TELECOM_DB", "data/telecom.db")

SQL_PROMPT = """You write SQLite queries for a telecom operator's analytics database.

<schema>
{schema}
</schema>

Rules:
- Write exactly one read-only SELECT query (WITH is fine). SQLite syntax.
- Dates are TEXT: use date(start_time), strftime('%H', start_time) and so on.
- Voice drop rate = dropped calls / all voice calls. Exclude sms and data rows from call metrics.
- Prefer readable column aliases and round percentages to 2 decimals.
- If the question cannot be answered from this schema, set sql to an empty string and explain why.

Question: {question}"""

SUMMARY_PROMPT = """You are writing a short report for a telecom operations manager.

Question: {question}

SQL that was run:
{sql}

Result{truncated}:
{table}

Write 2 to 5 sentences. Lead with the direct answer, using numbers from the result.
Point out anything that stands out (outliers, big gaps). Do not invent numbers that are not in the result.
The data is synthetic test data, so do not speculate about real-world causes."""


class SQLDraft(BaseModel):
    sql: str
    explanation: str


@dataclass
class Report:
    question: str
    sql: str
    result: QueryResult | None
    summary: str
    attempts: list[dict] = field(default_factory=list)


def _parse(client, prompt: str) -> SQLDraft | None:
    response = client.messages.parse(
        model=MODEL,
        max_tokens=4096,
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": prompt}],
        output_format=SQLDraft,
    )
    return None if response.stop_reason == "refusal" else response.parsed_output


def write_sql(question: str, schema: str, client, max_attempts: int = 2) -> tuple[SQLDraft | None, QueryResult | None, list[dict]]:
    """Ask for SQL, run it, and if it fails give Claude the error once to fix it."""
    attempts: list[dict] = []
    prompt = SQL_PROMPT.format(schema=schema, question=question)
    conn = connect(DB_PATH)
    try:
        for _ in range(max_attempts):
            draft = _parse(client, prompt)
            if draft is None or not draft.sql.strip():
                attempts.append({"sql": "", "error": draft.explanation if draft else "model declined"})
                return draft, None, attempts
            try:
                result = run_query(conn, draft.sql)
                attempts.append({"sql": draft.sql, "error": None})
                return draft, result, attempts
            except Exception as e:  # sqlite3 errors and UnsafeSQL
                attempts.append({"sql": draft.sql, "error": str(e)})
                prompt += f"\n\nYour previous query:\n{draft.sql}\nfailed with: {e}\nWrite a corrected query."
    finally:
        conn.close()
    return draft, None, attempts


def summarize(question: str, sql: str, result: QueryResult, client) -> str:
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": SUMMARY_PROMPT.format(
            question=question, sql=sql, table=result.as_markdown(),
            truncated=" (first 200 rows only)" if result.truncated else "")}],
    )
    if response.stop_reason == "refusal":
        return "The model declined to summarize this result."
    return "".join(b.text for b in response.content if b.type == "text").strip()


def answer(question: str, client: anthropic.Anthropic | None = None) -> Report:
    client = client or anthropic.Anthropic()
    draft, result, attempts = write_sql(question, schema_text(DB_PATH), client)
    if result is None:
        reason = attempts[-1]["error"] if attempts else "no query"
        return Report(question, draft.sql if draft else "", None, f"Could not answer: {reason}", attempts)
    return Report(question, draft.sql, result, summarize(question, draft.sql, result, client), attempts)
