from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from atlas import api
from atlas.voice import MAX_AUDIO_BYTES, Transcriber


class FakeTranscriber:
    def __init__(self, text="when is my next interview", fail=False):
        self.text, self.fail, self.received = text, fail, None

    def transcribe(self, audio: bytes) -> str:
        self.received = audio
        if self.fail:
            raise RuntimeError("bad audio")
        return self.text


@pytest.fixture
def client():
    fake = FakeTranscriber()
    api.app.dependency_overrides[api.get_transcriber] = lambda: fake
    c = TestClient(api.app)
    c.fake = fake
    yield c
    api.app.dependency_overrides.clear()


def test_voice_recording_becomes_text(client):
    r = client.post("/voice/transcribe", content=b"fake-webm-audio", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 200
    assert r.json() == {"text": "when is my next interview"}
    assert client.fake.received == b"fake-webm-audio"


def test_empty_and_oversized_recordings_are_refused(client):
    assert client.post("/voice/transcribe", content=b"").status_code == 400
    assert client.post("/voice/transcribe", content=b"x" * (MAX_AUDIO_BYTES + 1)).status_code == 413


def test_unreadable_audio_gives_a_clear_error(client):
    client.fake.fail = True
    r = client.post("/voice/transcribe", content=b"garbage")
    assert r.status_code == 422
    assert r.json()["detail"] == "Could not understand the audio."


def test_transcriber_joins_the_spoken_segments():
    t = Transcriber("base.en")
    segments = [SimpleNamespace(text=" When is my "), SimpleNamespace(text="next interview? ")]
    t._model = SimpleNamespace(transcribe=lambda audio, **kw: (iter(segments), None))
    assert t.transcribe(b"audio") == "When is my next interview?"
