from types import SimpleNamespace as NS

from telecomsql import assistant
from telecomsql.assistant import SQLDraft


class FakeClient:
    """Returns a broken query first, then a fixed one, then a summary."""

    def __init__(self, drafts):
        self.drafts = list(drafts)
        self.prompts = []
        self.messages = NS(parse=self._parse, create=self._create)

    def _parse(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        return NS(stop_reason="end_turn", parsed_output=self.drafts.pop(0))

    def _create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        return NS(stop_reason="end_turn", content=[NS(type="text", text="Summary.")])


def test_retry_after_sql_error(db_path, monkeypatch):
    monkeypatch.setattr(assistant, "DB_PATH", db_path)
    client = FakeClient([
        SQLDraft(sql="SELECT nope FROM cdrs", explanation="typo"),
        SQLDraft(sql="SELECT count(*) AS n FROM cdrs", explanation="fixed"),
    ])
    report = assistant.answer("How many CDRs?", client=client)
    assert len(report.attempts) == 2 and report.attempts[0]["error"]
    assert "failed with" in client.prompts[1]
    assert report.result.rows[0][0] > 0
    assert report.summary == "Summary."


def test_unanswerable_question(db_path, monkeypatch):
    monkeypatch.setattr(assistant, "DB_PATH", db_path)
    client = FakeClient([SQLDraft(sql="", explanation="No billing address column.")])
    report = assistant.answer("What is each customer's address?", client=client)
    assert report.result is None and "No billing address" in report.summary
