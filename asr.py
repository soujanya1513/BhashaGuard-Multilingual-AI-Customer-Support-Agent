"""Speech input with Whisper (through faster-whisper).

Optional: install with `pip install -r requirements-asr.txt`. The first call downloads
the model. Not exercised by the unit tests, which have no audio and no network.
"""
from __future__ import annotations

_MODELS: dict[str, object] = {}


def transcribe(path: str, model_size: str = "small", language: str | None = None) -> tuple[str, str, float]:
    """Return (text, detected language code, language probability).

    Pass language="hi" or "te" to skip detection when you already know it.
    """
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Speech input needs faster-whisper: pip install -r requirements-asr.txt") from exc

    model = _MODELS.get(model_size)
    if model is None:
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        _MODELS[model_size] = model
    segments, info = model.transcribe(path, language=language, vad_filter=True)  # type: ignore[attr-defined]
    text = " ".join(seg.text.strip() for seg in segments).strip()
    return text, info.language, float(info.language_probability)
