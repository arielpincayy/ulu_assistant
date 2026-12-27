"""Ejecutar: .venv/bin/python tests/audio_test.py"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from google import genai

import CONFIG
from agent import audio

whisper = MagicMock()
whisper.transcribe.return_value = ([SimpleNamespace(text=" hola "), SimpleNamespace(text="ULU")], None)

# Gemini: solo su API, con el modelo sin prefijo.
client = MagicMock()
client.return_value.models.generate_content.return_value.text = " hola \n"
with patch.object(CONFIG, "MODEL", "gemini/x"), patch.object(genai, "Client", client), patch.object(
    audio, "_whisper", lambda: whisper
):
    assert audio.transcribe(b"a", "audio/ogg") == "hola"
assert client.return_value.models.generate_content.call_args.kwargs["model"] == "x"
whisper.transcribe.assert_not_called()

# Cualquier otro: solo Whisper, uniendo los segmentos.
client.reset_mock()
with patch.object(CONFIG, "MODEL", "openai/x"), patch.object(genai, "Client", client), patch.object(
    audio, "_whisper", lambda: whisper
):
    assert audio.transcribe(b"a", "audio/ogg") == "hola ULU"
client.assert_not_called()

print("ok")
