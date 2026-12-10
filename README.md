# Telecom report assistant (text-to-SQL)

Ask a telecom question in plain English, for example *"Which 5 cell sites had the highest voice drop rate?"*. Claude writes the SQL, the query runs **read-only** on a synthetic CDR (call detail record) database, and Claude writes a short summary for an operations manager.

![Demo](assets/demo.png)

## Why I built this

I've worked around telecom data, and operations and business teams ask the same kinds of questions every week: drop rates per site, data usage per region, revenue per plan. Each one usually waits for an analyst to write SQL. I wanted an assistant that answers them directly, shows the SQL so an analyst can check it, and can't change the data.

## How it works

```mermaid
flowchart LR
    Q[Question] --> S[Claude: write SQL<br/>structured output: sql + explanation]
    SC[Schema with column comments<br/>+ example values] --> S
    S --> G{Guard:<br/>one SELECT only}
    G -->|ok| DB[(SQLite, opened read-only<br/>+ authorizer)]
    DB -->|error| S
    DB -->|rows, max 200| W[Claude: write summary]
    W --> R[Summary + SQL + table]
```

1. **Schema in the prompt**: the `CREATE TABLE` statements (with comments on units such as PKR and MB) plus a few example values, so the model uses real plan ids and city names.
2. **SQL as structured output**: Claude returns a Pydantic `SQLDraft` (`sql`, `explanation`). It returns an empty `sql` when the question cannot be answered from the schema, instead of guessing.
3. **Three layers of safety**: a text check (exactly one `SELECT`/`WITH` statement), a SQLite connection opened with `mode=ro`, and an authorizer callback that only allows reads. A row limit of 200 keeps huge results out of the prompt.
4. **One self-correction**: if the query fails (for example, a wrong column name), the error goes back to Claude once and it writes a fixed query.
5. **Summary**: Claude gets the question, the SQL and the result table, and writes 2 to 5 sentences that use only numbers from the result.

## The data (synthetic)

`python -m telecomsql.generate` builds a seeded, fully synthetic database. No real subscribers, numbers or locations.

| Table | Rows | What it holds |
|---|---|---|
| `plans` | 4 | prepaid and postpaid plans, fees in PKR |
| `cell_sites` | 50 | sites in 8 Pakistani cities, 3G/4G/5G |
| `subscribers` | 2,000 | plan, home city, status (active / suspended / churned) |
| `cdrs` | ~120,000 | 30 days of voice, SMS and data events with duration, MB, call result, charges |

I built some patterns in on purpose so questions have real answers: three sites (`PEW-002`, `LHE-004`, `KHI-007`) drop calls far more often, there is an evening traffic peak, and usage grows with plan size.

## Setup

```bash
git clone https://github.com/Mazhar905/telecom-text-to-sql-assistant.git
cd telecom-text-to-sql-assistant

python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env              # add your ANTHROPIC_API_KEY

python -m telecomsql.generate     # creates data/telecom.db (~15 MB)
```

## Usage

```bash
python -m telecomsql.cli "Which 5 cell sites had the highest voice drop rate?"
python -m telecomsql.cli --sql "SELECT plan_id, count(*) FROM subscribers GROUP BY 1"   # raw SQL, no Claude
streamlit run app.py                                                                       # web UI
```

## Evaluation

`eval/golden.jsonl` has 12 questions with reference SQL I wrote by hand. `python -m telecomsql.evaluate` runs Claude's SQL and the reference SQL and compares the results (values only, ignoring column names and row order). This is **execution accuracy**, the usual text-to-SQL metric. It needs an API key; I haven't published results yet.

## Tests

```bash
pytest -q
```

14 tests, no API key needed: the guard blocks `DROP`/`DELETE`/`UPDATE`/multiple statements, the connection itself refuses `CREATE`, `ATTACH` and `PRAGMA` writes, every reference query runs, the generator is deterministic, and the retry and "cannot answer" paths work (with a fake client).

## Limits

- SQLite and one small schema. A real operator warehouse has hundreds of tables, so it would need schema retrieval before the SQL step.
- Execution accuracy checks the numbers, not whether the summary is well written.
- The data is synthetic, so the summaries say nothing about real networks.

## License

MIT
