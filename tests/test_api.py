from fastapi.testclient import TestClient

from atlas import api
from atlas.db import create_session_factory
from atlas.repository import save_email
from atlas.samples import load_samples


def test_health_and_emails_list_without_bodies(tmp_path):
    # A file database, because the test client runs requests in another thread.
    factory = create_session_factory(f"sqlite:///{tmp_path / 'test.db'}")
    with factory() as s:
        for e in load_samples():
            save_email(s, e, source="sample")
        s.commit()

    def override():
        with factory() as s:
            yield s

    api.app.dependency_overrides[api.get_session] = override
    client = TestClient(api.app)
    assert client.get("/health").json() == {"status": "ok"}
    emails = client.get("/emails?limit=5").json()
    assert len(emails) == 5
    assert "body" not in emails[0]
    api.app.dependency_overrides.clear()