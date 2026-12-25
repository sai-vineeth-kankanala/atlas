import pytest

from atlas.db import create_session_factory


@pytest.fixture
def session():
    """A fresh in-memory database for each test (no Docker or Gmail needed)."""
    factory = create_session_factory("sqlite:///:memory:")
    with factory() as s:
        yield s