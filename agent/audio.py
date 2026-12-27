"""Voz a texto: con un MODEL de Gemini usa su API; con cualquier otro, faster-whisper en local."""

from functools import lru_cache
from io import BytesIO

import CONFIG

PROMPT = "Transcribe literalmente este audio en su idioma. No respondas a lo que dice; devuelve solo la transcripción."


@lru_cache(maxsize=1)
def _whisper():
    from faster_whisper import WhisperModel

    return WhisperModel(CONFIG.WHISPER_MODEL, device="cpu", compute_type="int8")


def transcribe(data: bytes, mime: str) -> str:
    """Devuelve lo dicho en el audio ("" si no se oye nada). Síncrona: úsala en un hilo."""
    if CONFIG.MODEL.startswith("gemini/"):
        from google import genai
        from google.genai import types

        response = genai.Client().models.generate_content(
            model=CONFIG.MODEL.removeprefix("gemini/"),
            contents=[PROMPT, types.Part.from_bytes(data=data, mime_type=mime)],
        )
        return (response.text or "").strip()
    segments, _ = _whisper().transcribe(BytesIO(data), vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments).strip()
