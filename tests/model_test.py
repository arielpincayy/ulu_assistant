"""Ejecutar: .venv/bin/python tests/model_test.py"""

import asyncio
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import CONFIG
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from agent.agent import Agent

# Gemini usa el proveedor nativo de ADK, sin el extra_body de OpenAI.
with patch.object(CONFIG, "MODEL", "gemini/gemini-2.5-flash"):
    agent = Agent("test", "instrucción")
    assert agent.model == "gemini/gemini-2.5-flash"
    built = agent.create_agent()
    assert isinstance(built.model, Gemini)
    assert built.model.model == "gemini-2.5-flash"

# OpenAI (o endpoint compatible) conserva LiteLLM.
with patch.object(CONFIG, "MODEL", "openai/modelo"):
    agent = Agent("test", "instrucción")
    built = agent.create_agent()
    assert isinstance(built.model, LiteLlm)
    assert built.model.model == "openai/modelo"

# El modelo de imágenes usa su propio modelo, clave y URL; el de texto no cambia.
env = {"IMAGE_API_KEY": "clave-img", "IMAGE_BASE_URL": "https://img.example/v1"}
with patch.object(CONFIG, "MODEL", "openai/texto"), patch.object(CONFIG, "IMAGE_MODEL", "openai/vision"), patch.dict(
    os.environ, env
):
    built = Agent("test", "instrucción").create_agent(vision=True).model
    assert built.model == "openai/vision"
    assert built._additional_args["api_key"] == "clave-img"
    assert built._additional_args["api_base"] == "https://img.example/v1"
    text = Agent("test", "instrucción").create_agent().model
    assert text.model == "openai/texto" and "api_key" not in text._additional_args
with patch.object(CONFIG, "IMAGE_MODEL", "gemini/vision"), patch.dict(os.environ, env):
    built = Agent("test", "instrucción").create_agent(vision=True).model
    assert built.model == "vision" and built.client_kwargs == {"api_key": "clave-img"}

# La imagen viaja como inline_data; si el turno falla, no se queda en la sesión.
class FakeLlm(BaseLlm):
    async def generate_content_async(self, llm_request, stream=False):
        parts = [p for c in llm_request.contents for p in c.parts]
        seen.append((self.model, [p.inline_data.data for p in parts if p.inline_data], [p.text for p in parts]))
        if parts[-1].text == "falla" or (len(parts) > 1 and parts[-2].text == "falla"):
            raise RuntimeError("rechazada")
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="ok")]))


def fake_agent(self, vision=False):
    real = create_agent(self, vision)
    return real.model_copy(update={"model": FakeLlm(model="vision" if vision else "texto")})


async def imagenes():
    agent = Agent("test", "instrucción")
    with patch.object(Agent, "create_agent", fake_agent):
        texto = await agent.initialize("s")
        vision = await agent.initialize("s", vision=True)

    def png(data):
        return types.Blob(data=data, mime_type="image/png")

    await Agent.ask("mira", vision, "s", image=png(b"buena"))
    assert seen[-1][:2] == ("vision", [b"buena"])
    try:
        await Agent.ask("falla", vision, "s", image=png(b"mala"))
    except RuntimeError:
        pass
    else:
        raise AssertionError("el error del modelo tiene que propagarse")
    assert seen[-1][1] == [b"buena", b"mala"]
    # El de texto ve la marca y la respuesta previa, nunca los bytes.
    assert await Agent.ask("sigue", texto, "s") == "ok"
    model, images, texts = seen[-1]
    assert model == "texto" and images == [] and texts == ["mira", "[imagen]", "ok", "sigue"]
    # Ocultarla no la borra de la sesión.
    await Agent.ask("otra", vision, "s", image=png(b"nueva"))
    assert seen[-1][1] == [b"buena", b"nueva"]


create_agent = Agent.create_agent
seen = []
asyncio.run(imagenes())

print("ok")
