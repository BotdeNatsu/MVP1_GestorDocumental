import os, uuid, datetime, logging, re
from typing import Tuple, List

from flask import Flask, request, jsonify, send_from_directory, session
from datetime import timedelta
from dotenv import load_dotenv

from urllib.parse import quote

# Azure AI Agents
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ThreadMessage

# Azure Cosmos DB
#from azure.cosmos import PartitionKey, exceptions as cosmos_ex
#from azure.cosmos.aio import CosmosClient

from azure.cosmos import CosmosClient, PartitionKey, exceptions as cosmos_ex

from search import retrieve_context

load_dotenv()

app = Flask(__name__, static_folder="../static", static_url_path="")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret")
app.permanent_session_lifetime = timedelta(hours=6)

# Cliente de Agentes apuntando al Proyecto de Azure AI
AGENTS = AgentsClient(
    endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    credential=DefaultAzureCredential()
)

AGENT_ID = os.environ["AGENT_ID"]  # agente ya creado en el portal con Knowledge a AI Search

# ===== Cosmos (config) =====
#COSMOS_CONNSTR = os.getenv("COSMOS_CONNSTR")
COSMOS_ENDPOINT = os.getenv("COSMOS_ENDPOINT")
#COSMOS_KEY = os.getenv("COSMOS_KEY")  # opcional si usas AAD
COSMOS_DB = os.getenv("COSMOS_DB", "fdn_chat")
COSMOS_CONTAINER = os.getenv("COSMOS_CONTAINER", "conversations")
COSMOS_PARTITION_KEY = os.getenv("COSMOS_PARTITION_KEY", "/thread_id")

_cosmos_container = None  # se inicializa en _init_cosmos()

def _init_cosmos():
    """Inicializa Cosmos y crea DB/Container si no existen."""
    global _cosmos_container
    try:
        if COSMOS_ENDPOINT:
            # AAD con Managed Identity / Entra ID
            client = CosmosClient(COSMOS_ENDPOINT, credential=DefaultAzureCredential())
        else:
            app.logger.warning("Cosmos no configurado. No se guardarán conversaciones.")
            return

        db = client.create_database_if_not_exists(id=COSMOS_DB)
        _cosmos_container = db.create_container_if_not_exists(
            id=COSMOS_CONTAINER,
            partition_key=PartitionKey(path=COSMOS_PARTITION_KEY),
            offer_throughput=400
        )
        app.logger.info("Cosmos listo: %s/%s", COSMOS_DB, COSMOS_CONTAINER)
    except Exception as e:
        _cosmos_container = None
        app.logger.warning("Cosmos deshabilitado (%s)", e)


_init_cosmos()

_STOPWORDS = {
    # ES
    "a","ante","bajo","cabe","con","contra","de","desde","durante","en","entre",
    "hacia","hasta","mediante","para","por","según","sin","so","sobre","tras",
    "el","la","los","las","un","una","unos","unas","y","o","u","que","se","su",
    "sus","del","al","lo","como","más","menos","ya","no","sí","si","es","son",
    "ser","estar","fue","fueron","era","eran","ha","han","he","hemos","hay",
    "esto","esta","estas","estos","ese","esa","eso","esas","esos","aquí","allí",
    # EN (por si cuelas términos)
    "the","a","an","and","or","of","to","in","on","for","with","by","from","as",
    "is","are","was","were","be","been","being","this","that","these","those",
}

def _keywords(text: str, max_k: int = 6):
    if not text:
        return []
    toks = [t for t in re.findall(r"[a-záéíóúñü0-9]{3,}", text.lower()) if t not in _STOPWORDS]
    # quita duplicados preservando orden
    seen = set()
    out = []
    for t in toks:
        if t not in seen:
            out.append(t); seen.add(t)
        if len(out) >= max_k:
            break
    return out

def _ensure_thread():
    tid = session.get("thread_id")
    if not tid:
        thread = AGENTS.threads.create()
        session["thread_id"] = thread.id
        return thread.id
    return tid

def _ensure_session_id() -> str:
    sid = session.get("sid")
    if not sid:
        sid = str(uuid.uuid4())
        session["sid"] = sid
    return sid

def _now_iso():
    return datetime.datetime.now(datetime.UTC).isoformat()

def _ensure_conversation_doc(thread_id: str, user_id: str, session_id: str):
    """Crea doc base si no existe: id=thread_id, PK=userId."""
    if not _cosmos_container:
        return
    try:
        # 🔑 leer con PK = userId
        _cosmos_container.read_item(item=thread_id, partition_key=user_id)
        return
    except cosmos_ex.CosmosResourceNotFoundError:
        base = {
            "id": thread_id,
            "thread_id": thread_id,     # útil para consultas
            "userId": user_id,          # 🔑 debe existir (PK = /userId)
            "session_id": session_id,   # lo conservamos si quieres filtrar por sesión
            "started_at": _now_iso(),
            "updated_at": _now_iso(),
            "turns": [],
            "app_version": os.getenv("APP_VERSION", "dev"),
        }
        try:
            # No pases partition_key si tu SDK no lo soporta; Cosmos lo infiere del body (/userId)
            _cosmos_container.create_item(body=base)
        except cosmos_ex.CosmosResourceExistsError:
            pass
    except cosmos_ex.CosmosHttpResponseError as e:
        app.logger.warning("read_item error (continuo): %s", e)

def _append_turn_to_conversation(thread_id: str, user_id: str, session_id: str, turn: dict) -> bool:
    if not _cosmos_container:
        return False

    ts = _now_iso()
    _ensure_conversation_doc(thread_id, user_id, session_id)

    try:
        _cosmos_container.patch_item(
            item=thread_id,
            partition_key=user_id,  # 🔑 usar userId
            patch_operations=[
                {"op": "add", "path": "/turns/-", "value": turn},
                {"op": "replace", "path": "/updated_at", "value": ts},
            ],
        )
        return True

    except cosmos_ex.CosmosResourceNotFoundError:
        # Si borraron el doc entre ensure y patch: recrea y reintenta 1 vez
        _ensure_conversation_doc(thread_id, user_id, session_id)
        try:
            _cosmos_container.patch_item(
                item=thread_id,
                partition_key=user_id,
                patch_operations=[
                    {"op": "add", "path": "/turns/-", "value": turn},
                    {"op": "add", "path": "/updated_at", "value": ts},
                ],
            )
            return True
        except Exception as e2:
            app.logger.error("patch retry failed: %s", e2)
            return False

    except cosmos_ex.CosmosHttpResponseError as e:
        app.logger.error("patch_item failed: %s", e)
        # Fallback: read + replace
        try:
            doc = _cosmos_container.read_item(item=thread_id, partition_key=user_id)
            doc.setdefault("turns", []).append(turn)
            doc["updated_at"] = ts
            _cosmos_container.replace_item(item=thread_id, body=doc)
            return True
        except Exception as e2:
            app.logger.error("replace_item failed: %s", e2)
            return False

def extract_text_and_sources_from_message(msg):
    """
    Convierte el último mensaje del agente a tipos JSON-serializables.
    Devuelve (answer:str, sources:list[str]).
    """
    answer_parts = []
    sources = []

    # msg.content suele ser una lista de partes (texto, imágenes, etc.)
    for part in getattr(msg, "content", []) or []:
        # Parte de texto
        # En el SDK, las partes de texto son MessageTextContent con .text.value y .text.annotations
        text_obj = getattr(part, "text", None)
        if text_obj:
            # Texto
            val = getattr(text_obj, "value", None)
            if isinstance(val, str) and val.strip():
                answer_parts.append(val)

            # Anotaciones (citas a URLs o archivos)
            for ann in getattr(text_obj, "annotations", []) or []:
                urlc = getattr(ann, "url_citation", None)
                if urlc and getattr(urlc, "url", None):
                    sources.append(urlc.url)
                filec = getattr(ann, "file_citation", None)
                if filec and getattr(filec, "file_id", None):
                    # Si prefieres mostrar id de archivo o algún título, ajusta aquí
                    sources.append(f"file:{filec.file_id}")

    # Quita duplicados manteniendo orden
    sources = list(dict.fromkeys(sources))
    answer = "\n".join(answer_parts).strip() or ""
    return answer, sources

def extract_text_and_sources_from_message(msg: ThreadMessage) -> Tuple[str, List[str]]:
    """
    Devuelve (answer:str, sources:list[str]).
    Lee el texto de los bloques y extrae citas de archivo y URL.
    """
    answer_parts: List[str] = []
    sources: List[str] = []

    # 1) Texto (usa el helper text_messages -> MessageTextContent -> .text.value)
    for t in getattr(msg, "text_messages", []) or []:
        txt = getattr(t, "text", None)
        if not txt:
            continue
        val = getattr(txt, "value", None) or getattr(txt, "text", None)
        if isinstance(val, str) and val.strip():
            answer_parts.append(val)

    # 2) Citas a URL (Bing Grounding / Azure AI Search con URLs)
    for ann in getattr(msg, "url_citation_annotations", []) or []:
        try:
            url = ann.url_citation.url  # clase MessageTextUrlCitationAnnotation
            if url:
                sources.append(url)
        except Exception:
            pass

    # 3) Citas a archivos (File Search / datasets) -> devuelve file_id
    for ann in getattr(msg, "file_citation_annotations", []) or []:
        try:
            fid = ann.file_citation.file_id  # clase MessageTextFileCitationAnnotation
            if fid:
                sources.append(f"file:{fid}")
        except Exception:
            pass

    # Quita duplicados manteniendo orden
    sources = list(dict.fromkeys(sources))
    answer = "\n".join(answer_parts).strip()
    return answer, sources

# --- NUEVO: helper para formatear fuentes como markdown al final ---
def _format_sources_markdown(sources):
    if not sources:
        return ""
    lines = []
    for i, s in enumerate(sources, 1):
        if isinstance(s, str) and s.startswith(("http://", "https://")):
            lines.append(f"{i}. [{s}]({s})")
        else:
            # Ej: file:<id> u otros identificadores
            lines.append(f"{i}. `{s}`")
    return "\n\n---\n**Fuentes**\n" + "\n".join(lines)

def _save_turn_to_cosmos(payload: dict) -> bool:
    """Guarda un ítem en Cosmos. No rompe el flujo si falla."""
    if not _cosmos_container:
        return False
    try:
        _cosmos_container.upsert_item(payload)
        return True
    except cosmos_ex.CosmosHttpResponseError as e:
        app.logger.error("Cosmos error: %s", e)
        return False


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

@app.post("/chat")
def chat():
    data = request.get_json(force=True)
    user_q = (data.get("message") or "").strip()
    if not user_q:
        return jsonify({"answer": "Escribe una pregunta.", "sources": []}), 200

    thread_id = _ensure_thread()
    session_id = _ensure_session_id()
    user_id = session_id           # 🔑 usamos sid como userId (PK)

    ctx_docs = retrieve_context(user_q, top=4)

    ctx_urls = list(dict.fromkeys([a.get("sourceurl") for a in ctx_docs if a.get("sourceurl")]))

    prefijo = "https://stdoindex55q7.blob.core.windows.net/data/GestorConocimiento/"
    sufijo  = "?sp=r&st=2025-09-24T19:00:58Z&se=2026-12-13T03:15:58Z&spr=https&sv=2024-11-04&sr=c&sig=1ORrRgg%2FEqDBtM756bYIFbX5Fm2Wj8YDxf6Hj01Ivx0%3D"

    # Si algún elemento ya viene como URL, lo dejamos tal cual.
    search_urls = [
        url if isinstance(url, str) and url.startswith(("http://","https://"))
        else f"{prefijo}{quote(os.path.basename(str(url)))}{sufijo}"
        for url in ctx_urls
    ]

    search_urls = list(dict.fromkeys(search_urls))

    ctx_text = "\n\n".join(f"- {d['content'][:600]}" for d in ctx_docs if d.get("content"))
    enriched_q = f"{user_q}\n\nContexto sugerido (BM25):\n{ctx_text}" if ctx_text else user_q

    # 1) Añade el mensaje al hilo
    # AGENTS.messages.create(thread_id=thread_id, role="user", content=user_q)
    AGENTS.messages.create(thread_id=thread_id, role="user", content=enriched_q)

    # 2) Ejecuta el run del agente (usa su Knowledge ya configurado)
    run = AGENTS.runs.create_and_process(thread_id=thread_id, agent_id=AGENT_ID)

    # 3) Obtén el último mensaje del asistente
    last_text = AGENTS.messages.get_last_message_text_by_role(thread_id=thread_id, role="assistant") or ""

    # 4) (Opcional) Extrae fuentes si el agente devolvió anotaciones/citas
    #    Muchos conectores de Knowledge agregan url/file citations:
    sources = []
    last_msg = AGENTS.messages.get_last_message_by_role(thread_id=thread_id, role="assistant")
    logging.info(last_msg)

    answer, ai_sources = extract_text_and_sources_from_message(last_msg)

    
    turn = {
        "ts": _now_iso(),
        "user_message": user_q,
        "assistant_answer": answer or "No pude generar respuesta.",
        "ai_sources": ai_sources,
        "search_urls": search_urls,
    }
    _append_turn_to_conversation(thread_id, user_id, session_id, turn)


    return jsonify({
        "answer": answer or "No pude generar respuesta.",
        "sources": search_urls
    })

@app.get("/session")
def session_info():
    return jsonify({
        "thread_id": session.get("thread_id"),
        "sid": session.get("sid"),
    }), 200


@app.post("/reset")
def reset():
    """
    Crea un nuevo hilo en Azure AI Agents y actualiza la sesión.
    """
    thread = AGENTS.threads.create()
    session["thread_id"] = thread.id
    return jsonify({"ok": True, "thread_id": thread.id}), 200

@app.get("/history")
def history():
    """
    Devuelve historial desde Cosmos.
    Query params:
      - thread_id: si viene, devuelve SOLO los turnos de esa conversación.
      - scope: "all" para todas las conversaciones de la sesión actual (flatten turns).
      - limit: tope de items devueltos (por defecto 50).
    """
    if not _cosmos_container:
        return jsonify({"items": []}), 200

    limit = int(request.args.get("limit", "50"))
    thread_id = request.args.get("thread_id")
    scope = (request.args.get("scope") or "").lower().strip()
    q = (request.args.get("q") or "").strip()
    exclude_thread_id = request.args.get("exclude_thread_id")
    sid = session.get("sid") or ""   # userId (PK)

    items = []

    try:
        if scope == "related":
            kws = _keywords(q, max_k=6)
            params = [{"name": "@uid", "value": sid}]
            results = []

            if not kws:
                # 🔁 SIN ORDER BY t.ts (no permitido con JOIN)
                ex = "AND c.thread_id != @ex" if exclude_thread_id else ""
                if exclude_thread_id:
                    params.append({"name": "@ex", "value": exclude_thread_id})
                sql = f"""
                SELECT c.id, c.thread_id, c.updated_at, t.ts, t.user_message, t.assistant_answer
                FROM c JOIN t IN c.turns
                WHERE c.userId = @uid {ex}
                """
                results = list(_cosmos_container.query_items(
                    query=sql, parameters=params, partition_key=sid
                ))
            else:
                conds = []
                for i, k in enumerate(kws, start=1):
                    params.append({"name": f"@k{i}", "value": k})
                    conds.append(f"CONTAINS(LOWER(t.user_message), @k{i})")
                    conds.append(f"CONTAINS(LOWER(t.assistant_answer), @k{i})")
                where_kw = " OR ".join(conds) or "true"

                ex = "AND c.thread_id != @ex" if exclude_thread_id else ""
                if exclude_thread_id:
                    params.append({"name":"@ex","value":exclude_thread_id})

                # 🔁 SIN ORDER BY t.ts (no permitido con JOIN)
                sql = f"""
                SELECT c.id, c.thread_id, c.updated_at, t.ts, t.user_message, t.assistant_answer
                FROM c JOIN t IN c.turns
                WHERE c.userId = @uid {ex}
                AND ({where_kw})
                """
                results = list(_cosmos_container.query_items(
                    query=sql, parameters=params, partition_key=sid
                ))

            # 🧠 Ordena en cliente por turn.ts (fallback a c.updated_at)
            def _k(r):
                return (r.get("ts") or r.get("updated_at") or "")
            results.sort(key=_k, reverse=True)

            # 🚿 normaliza, quita duplicados y limita
            items = []
            seen = set()
            for r in results:
                it = {
                    "ts": r.get("ts") or r.get("updated_at"),
                    "user_message": r.get("user_message") or "",
                    "assistant_answer": r.get("assistant_answer") or "",
                    "ai_sources": [],
                    "search_urls": [],
                    "thread_id": r.get("thread_id") or r.get("id"),
                }
                key = (it["thread_id"], (it["user_message"] or "")[:80])
                if key in seen:
                    continue
                seen.add(key)
                items.append(it)
                if len(items) >= limit:
                    break

        elif thread_id:
            doc = _cosmos_container.read_item(item=thread_id, partition_key=sid)
            for t in doc.get("turns", []):
                items.append({
                    "ts": t.get("ts"),
                    "user_message": t.get("user_message", ""),
                    "assistant_answer": t.get("assistant_answer", ""),
                    "ai_sources": t.get("ai_sources", []),
                    "search_urls": t.get("search_urls", []),
                    "thread_id": thread_id,
                })

        elif scope == "all":
            sql = "SELECT c.id, c.thread_id, c.turns FROM c WHERE c.userId = @uid"
            params = [{"name":"@uid","value":sid}]
            convs = list(_cosmos_container.query_items(query=sql, parameters=params, partition_key=sid))
            for doc in convs:
                th = doc.get("thread_id") or doc.get("id")
                for t in doc.get("turns", []):
                    items.append({
                        "ts": t.get("ts"),
                        "user_message": t.get("user_message", ""),
                        "assistant_answer": t.get("assistant_answer", ""),
                        "ai_sources": t.get("ai_sources", []),
                        "search_urls": t.get("search_urls", []),
                        "thread_id": th,
                    })
            items.sort(key=lambda x: x.get("ts") or "", reverse=True)
            items = items[:limit]

        else:
            th = session.get("thread_id")
            if th:
                doc = _cosmos_container.read_item(item=th, partition_key=sid)
                for t in doc.get("turns", []):
                    items.append({
                        "ts": t.get("ts"),
                        "user_message": t.get("user_message", ""),
                        "assistant_answer": t.get("assistant_answer", ""),
                        "ai_sources": t.get("ai_sources", []),
                        "search_urls": t.get("search_urls", []),
                        "thread_id": th,
                    })
                items.sort(key=lambda x: x.get("ts") or "", reverse=True)
                items = items[:limit]

    except Exception as e:
        app.logger.warning("/history failed: %s", e)
        items = []

    return jsonify({"items": items}), 200

@app.get("/health")
def health():
    return "ok", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
