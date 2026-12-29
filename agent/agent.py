import os

from google.adk.agents import LlmAgent
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
import CONFIG


def _hide_images(callback_context, llm_request) -> None:
    """El modelo de texto ve una marca en vez de las imágenes del historial."""
    for content in llm_request.contents:
        content.parts = [types.Part(text="[imagen]") if p.inline_data else p for p in content.parts or []]


class Agent:
    def __init__(self, name: str, instruction, tools=(), model: str | None = None):
        self.name = name
        self.model = model or CONFIG.MODEL
        self.instruction = instruction
        self.tools = tools
        self.session_service = InMemorySessionService()

    def create_agent(self, vision: bool = False) -> LlmAgent:
        """Con vision, el modelo de imágenes; si no, el de texto."""
        name = CONFIG.IMAGE_MODEL if vision else self.model
        # Sin IMAGE_API_KEY / IMAGE_BASE_URL, las librerías leen las variables de texto.
        key = os.getenv("IMAGE_API_KEY") if vision else None
        url = os.getenv("IMAGE_BASE_URL") if vision else None
        if name.startswith("gemini/"):
            model = Gemini(model=name.removeprefix("gemini/"), client_kwargs={"api_key": key} if key else None)
        else:
            endpoint = {k: v for k, v in {"api_key": key, "api_base": url}.items() if v}
            model = LiteLlm(model=name, extra_body={"thinking": {"type": "disabled"}}, **endpoint)
        return LlmAgent(
            name=self.name,
            model=model,
            instruction=self.instruction,
            tools=list(self.tools),
            before_model_callback=None if vision else _hide_images,
        )

    async def create_session(
        self,
        session_id: str | None = None,
        user_id: str = CONFIG.USER_ID,
    ) -> None:
        session_id = session_id or CONFIG.SESSION_ID
        session = await self.session_service.get_session(
            app_name=CONFIG.APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )

        if session is None:
            await self.session_service.create_session(
                app_name=CONFIG.APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )

    async def initialize(
        self,
        session_id: str | None = None,
        user_id: str = CONFIG.USER_ID,
        vision: bool = False,
    ) -> Runner:
        await self.create_session(session_id, user_id)
        runner = Runner(
            agent=self.create_agent(vision),
            app_name=CONFIG.APP_NAME,
            session_service=self.session_service,
        )
        return runner

    @staticmethod
    async def ask(
        question: str,
        agent: Runner,
        session_id: str | None = None,
        user_id: str = CONFIG.USER_ID,
        image: types.Blob | None = None,
    ) -> str:
        session_id = session_id or CONFIG.SESSION_ID
        parts = [types.Part(text=question)]
        if image:
            parts.append(types.Part(inline_data=image))
        response = ""
        try:
            async for event in agent.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=types.Content(role="user", parts=parts),
            ):
                if event.is_final_response() and event.content:
                    response = event.content.parts[-1].text
        except Exception:
            if image:
                await Agent._forget_image(agent, user_id, session_id, image)
            raise

        return response

    @staticmethod
    async def _forget_image(runner: Runner, user_id: str, session_id: str, image: types.Blob) -> None:
        """Saca de la sesión el turno fallido: si no, la imagen se reenvía en cada mensaje."""
        session = await runner.session_service.get_session(
            app_name=CONFIG.APP_NAME, user_id=user_id, session_id=session_id
        )
        for event in reversed(session.events):
            parts = (event.content and event.content.parts) or []
            if any(p.inline_data and p.inline_data.data == image.data for p in parts):
                await runner.rewind_async(
                    user_id=user_id,
                    session_id=session_id,
                    rewind_before_invocation_id=event.invocation_id,
                )
                return

    def __str__(self) -> str:
        return f"Agent(name={self.name}, model={self.model}, instruction={self.instruction})"
