APP_NAME = "agente_demo"
USER_ID = "usuario"
SESSION_ID = "sesion_demo"
MODEL = "openai/deepseek-v4.1-flash:free"  # texto, memoria y audio
# Responde los mensajes con imagen: tiene que aceptar imágenes y tools.
# Clave y URL propias en .env (IMAGE_API_KEY, IMAGE_BASE_URL).
IMAGE_MODEL = "openai/mimo-v2.6-flash:free"
# Imágenes que se pueden enviar por el chat (escritorio y Telegram).
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
MAX_IMAGE_BYTES = 5 * 1024 * 1024
# Notas de voz de Telegram. WHISPER_MODEL solo se usa si MODEL no es gemini/...
WHISPER_MODEL = "small"
MAX_AUDIO_BYTES = 20 * 1024 * 1024  # tope de descarga de la Bot API
MAX_AUDIO_SECONDS = 600
# Embeddings de la memoria (768 dimensiones, ver db/memory.py). Cambiarlo obliga a re-vectorizar.
EMBED_MODEL = "ollama/embeddinggemma"
