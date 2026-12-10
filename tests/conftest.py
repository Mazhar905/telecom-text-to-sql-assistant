import pytest

from telecomsql.generate import generate


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("db") / "telecom.db")
    generate(path, seed=7, subscribers=200, days=7)
    return path
