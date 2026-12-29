# ULU: capacidades, arquitectura y estructura

ULU es un asistente personal que vive en tu PC y en Telegram. Habla español, gestiona
recordatorios, recuerda lo que le cuentas, trabaja con los archivos de tu equipo y delega
tareas de código en OpenCode, Codex y Claude Code. Su mascota es un fantasmita azul.

Este documento describe lo que hace el código. Para instalar y arrancar, ver el
[README](../README.md).

## Índice

1. [Resumen](#1-resumen)
2. [Qué puede hacer](#2-qué-puede-hacer)
3. [Referencia de tools](#3-referencia-de-tools)
4. [Arquitectura](#4-arquitectura)
5. [Flujos principales](#5-flujos-principales)
6. [Memoria por dentro](#6-memoria-por-dentro)
7. [Datos y almacenamiento](#7-datos-y-almacenamiento)
8. [API HTTP](#8-api-http)
9. [Estructura del repositorio](#9-estructura-del-repositorio)
10. [Configuración](#10-configuración)
11. [Seguridad y privacidad](#11-seguridad-y-privacidad)
12. [Límites](#12-límites)
13. [Pruebas y cómo extender ULU](#13-pruebas-y-cómo-extender-ulu)

---

## 1. Resumen

| Capacidad | Qué hace |
|---|---|
| Chat | Conversación en la ventana de escritorio o por Telegram |
| Imágenes y voz | Entiende fotos; en Telegram, también notas de voz |
| Recordatorios | Crea, consulta, edita y borra; pueden ejecutar comandos o instrucciones |
| Memoria | Guarda hechos entre conversaciones, cita lo dicho y olvida a petición |
| Archivos | Lista, lee, edita, crea, copia, mueve, borra, comprime y envía |
| Web | Busca información actual con SearXNG |
| Delegación | Encarga tareas a OpenCode, Codex o Claude Code y envía un PDF |
| ulu tools | Ejecuta tus scripts `.sh` registrados como herramientas |
| Segundo plano | Las tareas largas siguen solas y avisan al terminar |

| Pieza | Tecnología |
|---|---|
| Agente | Google ADK (`LlmAgent`), con LiteLLM o Gemini |
| API | FastAPI + uvicorn |
| Base de datos | Postgres 17 + pgvector |
| Cola de tareas | Celery + Redis |
| Embeddings | Ollama con `embeddinggemma` |
| Búsqueda | SearXNG |
| Escritorio | Python, GTK 3, WebKitGTK 4.1, GTK Layer Shell |
| Despliegue | Docker Compose |

---

## 2. Qué puede hacer

### 2.1 Canales

**Ventana de escritorio** (`ui/recordatorios.py`, interfaz en `assets/recordatorios/`):

- Recordatorios pendientes agrupados por día, con secciones plegables de *Hechos* y *Anunciados*.
- Crear y editar con repeticiones guiadas (una vez, cada día, días de la semana, cada X
  días, horas o minutos) o con cron avanzado.
- Marcar como hecho y eliminar, con **Deshacer**.
- **Hablar con ULU**: chat con Markdown, imágenes adjuntas (📎 o Ctrl+V) y **Nueva sesión**.
- **🔑 Clave de Telegram** y **🧰 Tools**.
- Cerrar la ventana abre una sesión de chat nueva. La × del chat solo lo oculta.

**Telegram** (`telegram_bot.py`):

- Usa long polling, así que no hay que abrir puertos.
- Acepta texto, fotos, notas de voz y archivos de audio.
- Responde solo al usuario configurado y pide contraseña tras cada arranque.
- Recibe los avisos de recordatorios y los archivos que ULU envía.

| Comando | Efecto |
|---|---|
| `/clave <contraseña>` | Desbloquea el chat; ULU borra ese mensaje |
| `/start` | Muestra la ayuda |
| `/new_session` | Abre otra conversación y borra los mensajes visibles que Telegram permita |
| `/salir` | Vuelve a bloquear el chat sin perder la conversación |

**Mascota** (`ui/mascota.py`): el fantasmita aparece sobre las demás ventanas, abajo a la
derecha, con un globo de diálogo. No roba el foco y deja pasar los clics, salvo en el
botón ×.

| Entrada o salida | Escritorio | Telegram |
|---|---|---|
| Texto | Sí | Sí |
| Imagen (JPEG, PNG, WebP, GIF, hasta 5 MB) | Sí | Sí |
| Audio (hasta 10 min y 20 MB) | No | Sí |
| Recibir archivos | Enlace que abre el archivo | Documento (hasta 50 MB) |

Los mensajes con imagen los responde `IMAGE_MODEL`; el modelo de texto nunca recibe la
imagen. No se guarda: en la transcripción queda como `[imagen]`. El audio tampoco: ULU
muestra con 🎤 lo que entendió y actúa sobre ese texto.

### 2.2 Recordatorios

Cada recordatorio tiene título, descripción, una expresión **cron de 5 campos**
(`min hora díaMes mes díaSemana`) y una zona horaria (`America/Guayaquil` por defecto).
Puedes pedirlos en lenguaje natural: ULU convierte la fecha a cron.

| Estado | Significado |
|---|---|
| `pending` | Por anunciar |
| `announced` | De una sola vez y ya anunciado; no se puede editar |
| `done` | Marcado como hecho |

| Acción | Al dispararse |
|---|---|
| Ninguna | La mascota muestra título y descripción |
| `command` | Ejecuta el comando en el shell (30 s máximo) y muestra la salida |
| `agent` | ULU cumple la instrucción con sus tools y muestra la respuesta (120 s máximo) |

Comportamiento a tener en cuenta:

- `recordar.py` corre cada minuto desde el `crontab` del PC.
- Con el PC apagado no se pierden: al volver se anuncian como «Pendiente de las HH:MM».
  Un recurrente perdido varias veces se anuncia una sola vez.
- Sin sesión gráfica no se marca nada.
- Si vencen varios, las mascotas salen una tras otra.
- El mismo aviso se envía a Telegram, aunque el chat esté bloqueado.
- Reprogramar o reactivar un recordatorio no dispara las fechas ya pasadas.
- Los `announced` con más de 5 días se borran al crear el siguiente recordatorio.

Ejemplos de cron:

| Pedido | Cron |
|---|---|
| El 10 de noviembre a las 17:00 | `0 17 10 11 *` |
| Cada día a las 09:00 | `0 9 * * *` |
| Lunes a viernes a las 08:30 | `30 8 * * 1-5` |
| Cada 2 horas | `0 */2 * * *` |

Una expresión con día y mes fijos y `*` en el día de la semana se trata como de **una sola
vez**.

### 2.3 Memoria

- **Recuerda** hechos sobre ti, tu entorno y tus proyectos, y los trae cuando vienen al caso.
- **Cita** literalmente conversaciones pasadas cuando pides lo que se dijo exactamente.
- **Olvida** cuando se lo pides: primero muestra las notas y borra solo tras tu confirmación.

El funcionamiento está en la [sección 6](#6-memoria-por-dentro).

### 2.4 Archivos del PC

ULU trabaja con los permisos de tu usuario, no usa `sudo` y no sobrescribe destinos
existentes. Las rutas relativas parten de la carpeta del proyecto, pero puede usar
cualquier ruta que tu usuario alcance.

- Leer y listar: hasta 100 000 caracteres por archivo y 200 entradas por carpeta.
- `edit_file` reemplaza un fragmento exacto (la primera aparición, o todas).
- `delete_path` exige confirmación y se niega a borrar el proyecto o una carpeta que lo contenga.
- Comprime en `.zip` o `.tar.gz`.
- Los archivos que genera para ti van a `/tmp`.

### 2.5 Búsqueda web

`web_search` consulta SearXNG y devuelve hasta 5 resultados con título, URL y fragmento.
No abre las páginas.

### 2.6 Delegación en OpenCode, Codex y Claude Code

Si no indicas cuál, usa OpenCode. ULU le pasa la tarea completa, espera hasta 30 minutos,
te envía la respuesta entera en un **PDF** y resume en el chat.

| | OpenCode | Codex | Claude Code |
|---|---|---|---|
| Comando | `opencode run` | `codex exec` | `claude -p` |
| Modo ejecución | `--auto` | `--dangerously-bypass-approvals-and-sandbox` | `--dangerously-skip-permissions` |
| Modo plan | `--agent plan` | sandbox de solo lectura | `--permission-mode plan` |
| Modelo por defecto | Primer `opencode/*free*` disponible | El configurado en Codex | El configurado en Claude Code |
| Ruta del binario | `OPENCODE_BIN` | `CODEX_BIN` | `CLAUDE_BIN` |

- **Proyecto:** este repositorio, o el directorio que indiques.
- **Sesiones:** continúa la anterior; puedes listarlas, elegir una o empezar de cero.
- **Modelo:** puedes pedir otro; ULU lo recuerda para ese canal y proyecto.
- **Modo plan:** se mantiene hasta que digas que ejecute, apruebe o proceda.
- **Aislamiento:** escritorio y Telegram llevan sesiones separadas.

Sesión, modelo y modo plan viven en la memoria del worker: se pierden al reiniciarlo.

### 2.7 ulu tools

Son scripts `.sh` tuyos, en `ulu_tools/`, que ULU puede ejecutar. Hay dos partes:

1. **El script.** Lo escribes tú, o se lo encargas a OpenCode, Codex o Claude.
2. **El registro** (tabla `tools`): nombre, descripción y archivo. Se hace por chat o en
   **🧰 Tools**.

ULU decide cuándo usar cada tool por su **descripción** y no revisa el código. El contrato
del script está en [`ulu_tools/README.md`](../ulu_tools/README.md). Los scripts no se
versionan en git.

### 2.8 Tareas en segundo plano

Si una tool del PC tarda más de 10 segundos (`TOOL_BACKGROUND_AFTER`), ULU te avisa y sigue
disponible. Al terminar, responde en el mismo canal que la pidió. En el escritorio, la
respuesta aparece al abrir el chat o mientras está abierto (consulta cada 4 s).

### 2.9 Ejemplos de peticiones

- «Recuérdame pagar el internet el 5 de cada mes a las 10».
- «Cada lunes a las 8, revisa las noticias de Python y resúmemelas» (acción `agent`).
- «Cada hora muéstrame el espacio libre en disco» (acción `command`).
- «Pídele a Claude un plan para añadir exportación a CSV en este proyecto».
- «Comprime mi carpeta de informes y envíamela».
- «¿Qué te dije exactamente sobre el servidor?».
- «Olvida lo que sabes de mi horario antiguo».

---

## 3. Referencia de tools

**Dónde corre:** *Agente* = en el proceso del agente (contenedor `api` o `telegram`).
*PC* = en el worker de Celery de tu equipo.

| Grupo | Tool | Qué hace | Dónde |
|---|---|---|---|
| Recordatorios | `list_reminders` | Lista, con filtro por estado | Agente |
| | `get_reminder` | Consulta uno por id | Agente |
| | `create_reminder` | Crea, con o sin acción | Agente |
| | `update_reminder` | Edita campos o marca como hecho | Agente |
| | `delete_reminder` | Elimina | Agente |
| Web | `web_search` | Busca en SearXNG | Agente |
| Archivos | `list_dir` | Lista una carpeta | PC |
| | `read_file` | Lee texto | PC |
| | `edit_file` | Reemplaza un fragmento | PC |
| | `create_file` | Crea un archivo nuevo | PC |
| | `copy_path` | Copia | PC |
| | `move_path` | Mueve o renombra | PC |
| | `delete_path` | Borra con confirmación | PC |
| | `compress_path` | Comprime | PC |
| | `send_file` | Envía al chat y a Telegram | PC |
| Delegación | `ask_opencode` | Encarga a OpenCode | PC |
| | `ask_codex` | Encarga a Codex | PC |
| | `ask_claude` | Encarga a Claude Code | PC |
| | `list_sessions` | Lista sesiones de un proveedor | PC |
| | `list_models` | Lista modelos | PC |
| | `reset_agent_session` | Empieza sesión nueva | PC |
| ulu tools | `list_custom_tools` | Lista las registradas | Agente |
| | `create_custom_tool` | Registra un script existente | Agente |
| | `update_custom_tool` | Edita el registro | Agente |
| | `delete_custom_tool` | Borra el registro, no el script | Agente |
| | `run_custom_tool` | Ejecuta el script | PC |
| Memoria | `find_memories` | Busca notas para olvidar | Agente |
| | `forget_memories` | Borra notas confirmadas | Agente |
| | `get_conversation` | Cita la conversación original | Agente |

Las tools están en [`agent/tools.py`](../agent/tools.py) y, las de memoria, en
[`agent/memory.py`](../agent/memory.py).

---

## 4. Arquitectura

### 4.1 Componentes

```mermaid
flowchart LR
    U((Tú))

    subgraph PC["Tu PC (fuera de contenedores)"]
        WIN["Ventana GTK"]
        PET["Mascota"]
        CRON["recordar.py (cron)"]
        WORK["Worker Celery"]
        CLI["OpenCode, Codex, Claude"]
        FS["Archivos y ulu_tools"]
    end

    subgraph SRV["Docker Compose (este PC o un servidor)"]
        API["api: FastAPI + agente"]
        BOT["telegram: bot + agente"]
        DB[("db: Postgres + pgvector")]
        RED[("redis")]
        OLL["ollama"]
        SEA["searxng"]
    end

    LLM["Proveedor del modelo"]
    TG["Telegram"]

    U --> WIN
    U --> TG
    TG <--> BOT
    WIN --> API
    API --> DB
    BOT --> DB
    BOT --> API
    API <--> RED
    BOT <--> RED
    API --> OLL
    BOT --> OLL
    API --> SEA
    BOT --> SEA
    API --> LLM
    BOT --> LLM
    RED <--> WORK
    WORK --> CLI
    WORK --> FS
    WORK --> TG
    CRON --> DB
    CRON --> PET
    CRON --> TG
```

La idea central: **el agente puede estar en cualquier parte, pero las tools que tocan tu PC
se ejecutan en tu PC**. Las de `SERVER_TOOLS` (recordatorios, búsqueda y registro de tools)
solo hablan HTTP y corren junto al agente; el resto viaja por Redis hasta el worker. Si el
worker no responde, ULU dice que el PC no está conectado y nunca ejecuta esas tools dentro
del contenedor.

### 4.2 Servicios de Docker Compose

| Servicio | Función | Puerto en el anfitrión |
|---|---|---|
| `api` | API REST, chat de escritorio y agente | `127.0.0.1:8001` |
| `telegram` | Bot y agente; inactivo sin token | Ninguno |
| `db` | Postgres 17 con pgvector | `127.0.0.1:5434` |
| `redis` | Cola de Celery y respuestas pendientes | `127.0.0.1:6380` |
| `searxng` | Metabuscador | `127.0.0.1:8888` |
| `ollama` | Embeddings | Ninguno |

`api` y `telegram` comparten la imagen (`Dockerfile`, Python 3.12) y corren como usuario sin
privilegios.

### 4.3 Modo local y modo servidor

`ULU_SERVER`, en el `.env` del PC, decide dónde están los contenedores.

```mermaid
flowchart LR
    subgraph L["ULU_SERVER=localhost"]
        L1["PC: ventana, mascota, cron, worker y contenedores"]
    end
    subgraph R["ULU_SERVER=usuario@ip"]
        R1["PC: ventana, mascota, cron y worker"] -- "túnel SSH 8001, 5434, 6380, 8888" --> R2["Servidor: contenedores"]
    end
```

Como el túnel reenvía los puertos, el PC sigue usando `localhost`. El túnel es la unidad
`ulu-tunnel` de systemd y se reinicia solo. Cada equipo tiene su propia base de datos:
cambiar de modo no copia datos.

En modo servidor, con el PC apagado siguen funcionando Telegram, la memoria, la consulta y
edición de recordatorios y la búsqueda web. Los avisos de recordatorios salen del PC, así
que llegan al encenderlo.

### 4.4 Capas del código

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Interfaces | `ui/`, `assets/`, `telegram_bot.py` | Entrada y salida |
| Conversación | `agent/conversation.py` | Sesión, memoria y transcripción |
| Agente | `agent/agent.py`, `agent/ulu.py` | Modelo, instrucción y tools |
| Tools | `agent/tools.py`, `agent/tasks.py` | Qué hace ULU y dónde se ejecuta |
| Datos | `db/` | API REST y SQL |

`agent/ulu.py` construye la instrucción del sistema en cada turno, con la fecha y hora de
Ecuador. El modelo se define en `CONFIG.MODEL`: `gemini/...` usa la API de Gemini y
cualquier otro pasa por LiteLLM. Un turno con imagen usa `CONFIG.IMAGE_MODEL`, con las
mismas tools y el mismo historial de sesión.

---

## 5. Flujos principales

### 5.1 Un mensaje de chat

```mermaid
sequenceDiagram
    participant C as Canal
    participant V as Conversation
    participant M as Memoria
    participant A as Agente
    participant D as Postgres

    C->>V: texto (e imagen)
    V->>M: recall(texto), máximo 10 s
    M-->>V: recuerdos no vistos
    V->>A: recuerdos + mensaje
    A-->>V: respuesta (puede usar tools)
    V->>D: guarda el intercambio
    V-->>C: respuesta
    V->>M: remember() en segundo plano
```

El historial de la sesión abierta vive en memoria (`InMemorySessionService`): se pierde al
reiniciar el servicio. La transcripción y los recuerdos quedan en Postgres. Cada canal tiene
su propia sesión. Si Postgres falla, el intercambio va a `pendientes.jsonl` y ULU responde
igual.

### 5.2 Una tool larga

```mermaid
sequenceDiagram
    participant A as Agente
    participant R as Redis
    participant W as Worker del PC
    participant C as Canal

    A->>W: ¿estás disponible?
    A->>R: encola la tool
    R->>W: entrega la tarea
    Note over A: espera 10 s
    A->>R: anota la tarea como pendiente
    A-->>C: «quedó en segundo plano»
    W->>R: guarda el resultado
    A->>R: el poller lo revisa cada 3 s
    A->>A: redacta la respuesta con el resultado
    A-->>C: resultado
```

El resultado vuelve al modelo marcado como datos, no como instrucciones; si hace falta otra
tool para completar el pedido, la ejecuta. Si la redacción falla, se entrega el resultado
en bruto.

### 5.3 Un recordatorio que se dispara

```mermaid
sequenceDiagram
    participant K as cron
    participant P as recordar.py
    participant D as Postgres
    participant T as Telegram
    participant F as Mascota

    K->>P: cada minuto
    P->>D: recordatorios pendientes
    P->>D: claim (evita anunciar dos veces)
    opt acción command o agent
        P->>P: ejecuta el comando o el agente
    end
    P->>T: envía el aviso
    P->>F: muestra el aviso y espera el cierre
```

El agente de una acción `agent` es nuevo en cada disparo: no recupera recuerdos ni guarda
transcripción.

---

## 6. Memoria por dentro

La memoria sigue el modelo de notas enlazadas de A-MEM (arXiv 2502.12110) con las
operaciones de Mem0 (arXiv 2504.19413). Detalle completo en [`memoria.md`](memoria.md).

**Recuperar (`recall`), antes de responder:**

1. Vectoriza tu mensaje con `embeddinggemma`.
2. Busca las 10 notas más parecidas por distancia coseno y añade hasta 10 enlazadas.
3. Antepone al mensaje las que la sesión aún no ha visto, marcadas como datos.

**Guardar (`remember`), después de responder:**

1. El modelo extrae hechos del intercambio, usando los 5 anteriores como contexto.
2. Por cada hecho, compara con sus 10 vecinas y decide:

| Operación | Efecto |
|---|---|
| `ADD` | Se inserta |
| `UPDATE` | Se inserta combinado y retira las anteriores |
| `DELETE` | Se inserta y retira las contradichas |
| `NOOP` | No se guarda nada |

3. Enlaza la nota con las relacionadas y actualiza sus descripciones.

Una nota retirada no se recupera, pero sigue en la tabla y se puede restaurar.

**Citar (`get_conversation`):** parte los mensajes originales en frases numeradas, el modelo
elige números y el código copia el texto exacto en las marcas `[[citaN]]`.

**Olvidar:** borra la nota y sus versiones anteriores. No borra las transcripciones ni las
copias de seguridad.

---

## 7. Datos y almacenamiento

| Tabla | Contenido |
|---|---|
| `reminders` | Recordatorios |
| `comandos` | Comando de cada recordatorio `command` (se borra con él) |
| `messages` | Transcripción: un intercambio por fila, con canal y sesión |
| `facts` | Notas de memoria, con vector de 768 dimensiones y enlaces |
| `tools` | Registro de ulu tools |
| `ulu` | Hash y sal de la clave de Telegram |

La API crea las tablas al arrancar y aplica las migraciones pendientes.

| Otro almacén | Contenido |
|---|---|
| Redis `ulu:pending:<canal>` | Tareas en segundo plano sin entregar (24 h) |
| Redis `ulu:updates:<canal>` | Mensajes pendientes para el chat de escritorio (24 h) |
| `~/.local/state/ulu/` | `api.log`, `worker.log`, `recordar.log` y `pendientes.jsonl` |
| `/tmp/ulu-reports/` | PDF de las delegaciones |
| Volúmenes `pg_data`, `redis_data`, `app_state`, `ollama_data` | Datos de los contenedores |

`docker compose down -v` borra los volúmenes.

---

## 8. API HTTP

Base: `http://localhost:8001`. Documentación interactiva en `/docs`.

| Método y ruta | Uso |
|---|---|
| `GET /health` | Estado del servicio |
| `GET /reminders` | Lista (`user_id`, `status`, `limit`, `offset`) |
| `POST /reminders` | Crea |
| `GET /reminders/{id}` | Consulta |
| `PATCH /reminders/{id}` | Edita |
| `DELETE /reminders/{id}` | Borra |
| `GET /tools` | Lista las ulu tools |
| `POST /tools` | Registra |
| `GET /tools/{id}` | Consulta |
| `PATCH /tools/{id}` | Edita |
| `DELETE /tools/{id}` | Borra el registro |
| `PUT /ulu/telegram-password` | Cambia la clave de Telegram |
| `POST /chat` | Envía `message` y, opcional, `image` como data URL |
| `GET /chat/updates` | Recoge respuestas en segundo plano |
| `POST /chat/new` | Abre una sesión nueva |

---

## 9. Estructura del repositorio

```text
.
├── CONFIG.py               Modelo, límites y constantes
├── main.py                 API y chat de escritorio
├── telegram_bot.py         Bot de Telegram y envío de avisos
├── recordar.py             Disparo de recordatorios (cron)
├── acciones.py             Acciones command y agent
├── agent/
│   ├── agent.py            Envoltorio de Google ADK
│   ├── ulu.py              Instrucción y tools de ULU
│   ├── conversation.py     Sesión, memoria y transcripción
│   ├── memory.py           Lógica de memoria y citas
│   ├── tools.py            Tools de recordatorios, archivos, web y delegación
│   ├── tasks.py            Celery, segundo plano y entregas
│   └── audio.py            Voz a texto
├── db/
│   ├── api.py              Aplicación FastAPI y migraciones
│   ├── routes.py           Rutas de recordatorios
│   ├── tools.py            Rutas y tabla de ulu tools
│   ├── ulu.py              Clave de Telegram
│   ├── memory.py           SQL de mensajes y notas
│   ├── models.py           Tablas de recordatorios
│   ├── schemas.py          Validación
│   ├── crontab.py          Cuándo toca un recordatorio
│   ├── database.py         Motor de SQLAlchemy
│   └── config.py           Conexión a Postgres
├── ui/                     Ventana y mascota (GTK)
├── assets/                 Fantasmita, HTML de la mascota e interfaz web
├── scripts/                Instalación, arranque y reinicio
├── ulu_tools/              Tus scripts (solo se versiona el README)
├── searxng/settings.yml    Configuración del buscador
├── tests/                  Pruebas
├── docs/                   Documentación
├── Dockerfile
└── docker-compose.yml
```

---

## 10. Configuración

### 10.1 `CONFIG.py`

| Constante | Uso |
|---|---|
| `MODEL` | Modelo de texto del agente y de la memoria |
| `IMAGE_MODEL` | Responde los mensajes con imagen; debe aceptar imágenes y tools |
| `EMBED_MODEL` | Embeddings; cambiarlo obliga a re-vectorizar |
| `WHISPER_MODEL` | Transcripción local, cuando `MODEL` no es de Gemini |
| `USER_ID` | Usuario único de ULU |
| `IMAGE_TYPES`, `MAX_IMAGE_BYTES` | Límites de imágenes |
| `MAX_AUDIO_BYTES`, `MAX_AUDIO_SECONDS` | Límites de audio |

### 10.2 Variables de `.env`

Plantilla en [`.env.example`](../.env.example).

| Variable | Para qué |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_BASE_URL` | Modelos con API compatible con OpenAI |
| `GEMINI_API_KEY` o `GOOGLE_API_KEY` | Modelos Gemini |
| `IMAGE_API_KEY`, `IMAGE_BASE_URL` | Clave y URL de `IMAGE_MODEL`; vacías, las de arriba |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Base de datos (la contraseña es obligatoria) |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Conexión; por defecto `localhost:5434` |
| `REMINDERS_API_URL`, `API_HOST` | Dirección de la API |
| `REDIS_URL` | Cola de tareas |
| `TOOL_BACKGROUND_AFTER` | Segundos antes de pasar a segundo plano |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_ID` | Bot y usuario permitido |
| `SEARXNG_SECRET`, `SEARXNG_API_BASE` | Buscador |
| `OLLAMA_API_BASE` | Embeddings |
| `ULU_SERVER` | Dónde corren los contenedores |
| `OPENCODE_BIN`, `CODEX_BIN`, `CLAUDE_BIN` | Rutas de los CLIs |

### 10.3 Scripts

| Script | Qué hace |
|---|---|
| `scripts/instalar-ulu.sh` | Crea el lanzador, el autoarranque y la línea de cron |
| `scripts/ulu-api.sh` | Levanta contenedores o túnel, y el worker |
| `scripts/reiniciar-ulu.sh` | Reinicia sin borrar datos |
| `scripts/ulu-worker.sh` | Worker de Celery (4 hilos, sin duplicados) |
| `scripts/mostrar-recordatorios.sh` | Abre la ventana |
| `scripts/mostrar-mascota.sh` | Muestra la mascota; admite `--mensaje` |

---

## 11. Seguridad y privacidad

ULU puede ejecutar código en tu PC. Trata el acceso a ULU como el acceso a tu sesión.

- **API y Redis no tienen autenticación.** Solo escuchan en `127.0.0.1`; no los publiques.
  Quien llegue a la API puede crear recordatorios con comandos o cambiar la clave de Telegram.
- **La clave de Telegram es `ulu` por defecto.** Cámbiala antes de usar el bot.
- **No hay confirmación** en los comandos de recordatorios ni en OpenCode, Codex y Claude en
  modo ejecución.
- **Inyección de instrucciones:** los resultados web y el contenido de los archivos llegan al
  modelo. Marcar datos como datos ayuda, pero no lo impide.
- **Secretos:** no pidas a ULU que abra `.env`; lo que lee acaba en el prompt.

Qué sale de tu equipo (o de tu servidor):

| Destino | Qué recibe |
|---|---|
| Proveedor de `MODEL` | Mensajes, recuerdos, archivos leídos y extracción de memoria |
| Proveedor de `IMAGE_MODEL` | Imágenes, historial de la sesión, recuerdos y archivos leídos |
| Telegram | Lo que chateas por el bot, avisos y archivos enviados |
| Google | El audio, solo si `MODEL` es de Gemini |
| Proveedores de OpenCode, Codex y Claude | Las tareas delegadas y lo que lean del proyecto |
| Buscadores que usa SearXNG | Las consultas web |
| Google Fonts | La ventana de escritorio descarga sus fuentes |

Los embeddings se calculan localmente con Ollama, igual que la transcripción con
`faster-whisper`.

---

## 12. Límites

| Límite | Valor |
|---|---|
| Ejecución de una tool | 30 min |
| Paso a segundo plano | 10 s |
| Comando de recordatorio | 30 s, salida de 4000 caracteres |
| Acción `agent` | 120 s |
| Respuesta de un agente delegado en el chat | 8000 caracteres (completa en el PDF) |
| Lectura de archivo | 100 000 caracteres |
| Listado de carpeta | 200 entradas |
| Resultados web | 5 |
| Imagen | 5 MB |
| Audio | 10 min y 20 MB |
| Archivo por Telegram | 50 MB |
| Mensaje de Telegram | Se trocea cada 4000 caracteres |

Limitaciones conocidas:

- Un solo usuario (`CONFIG.USER_ID`).
- El chat de escritorio procesa un mensaje a la vez.
- La mascota necesita Wayland con `wlr-layer-shell`; está diseñada para COSMIC.
- La zona horaria de la instrucción y las transcripciones está fijada a `America/Guayaquil`.
- Cerrar un proceso puede perder el recuerdo que se estaba guardando (el mensaje queda en `messages`).

---

## 13. Pruebas y cómo extender ULU

Las pruebas son scripts con `assert`; las APIs externas y el modelo van simulados.

```sh
for t in tests/*_test.py; do .venv/bin/python "$t"; done
node tests/cron_test.js && node tests/md_test.js
.venv/bin/python -m compileall -q agent db ui *.py
```

**Añadir una capacidad sin tocar el código:** crea un script en `ulu_tools/` y regístralo.

**Añadir una tool nativa:**

1. Escribe la función en `agent/tools.py`; su docstring es lo que lee el modelo.
2. Añádela a `REMINDER_TOOLS`.
3. Si solo habla HTTP, añádela también a `SERVER_TOOLS`; si toca el PC, no.
4. Si el modelo necesita una regla de uso, ponla en `agent/ulu.py`.
5. Añade su prueba en `tests/` y ejecuta `./scripts/reiniciar-ulu.sh`.
