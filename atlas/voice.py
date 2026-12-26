"""Speech to text with faster-whisper: free, and it runs on your own computer.

Your recorded voice is turned into text in memory and never stored, logged or sent anywhere.
The first use downloads the speech model once (base.en is about 150 MB).
"""
import io
import logging
from threading import Lock

from atlas.config import settings

log = logging.getLogger("atlas.voice")

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # about 10 minutes of compressed speech; questions are a few seconds


class Transcriber:
    def __init__(self, model_name: str, device: str = "cpu", compute_type: str = "int8"):
        self._settings = (model_name, device, compute_type)
        self._model = None
        self._lock = Lock()

    def _load(self):
        with self._lock:  # load once, even if two requests arrive together
            if self._model is None:
                from faster_whisper import WhisperModel

                name, device, compute_type = self._settings
                log.info("Loading speech model %s on %s (the first time downloads it)", name, device)
                self._model = WhisperModel(name, device=device, compute_type=compute_type)
        return self._model

    def transcribe(self, audio: bytes) -> str:
        """Audio file bytes (webm, ogg, wav, mp3...) -> text."""
        segments, _info = self._load().transcribe(io.BytesIO(audio), language="en", beam_size=1,
                                                  vad_filter=True)  # vad_filter skips silence
        return " ".join(segment.text.strip() for segment in segments).strip()


_transcriber: Transcriber | None = None


def get_transcriber() -> Transcriber:
    global _transcriber
    if _transcriber is None:
        _transcriber = Transcriber(settings.whisper_model, settings.whisper_device, settings.whisper_compute)
    return _transcriber
