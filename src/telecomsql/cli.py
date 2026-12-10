"""python -m telecomsql.cli "Which 5 cell sites had the highest voice drop rate?" """
import argparse

from .assistant import answer


def main() -> None:
    p = argparse.ArgumentParser(description="Ask the telecom database a question.")
    p.add_argument("question", help="a question in plain English, or SQL with --sql")
    p.add_argument("--sql", action="store_true", help="run the text as read-only SQL, without Claude")
    args = p.parse_args()
    if args.sql:
        from .assistant import DB_PATH
        from .db import connect, run_query
        print(run_query(connect(DB_PATH), args.question).as_markdown(limit=20))
        return
    report = answer(args.question)
    print("SQL:\n" + report.sql + "\n")
    if report.result:
        print(report.result.as_markdown(limit=20) + "\n")
    print(report.summary)


if __name__ == "__main__":
    main()
