"""Backends del modelo: Hugging Face router, Ollama y Anthropic (con urllib)."""

import json
import logging
import os
import ssl
import sys
import urllib.error
import urllib.request

from agente import config
from agente.llm.prompts import PROMPT_SISTEMA
from agente.util import aviso_final

log = logging.getLogger("agente_c100")


# --- llamada al modelo ---------------------------------------------------------
def _contexto_ssl():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _post(url, cabeceras, cuerpo, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **cabeceras}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_contexto_ssl()) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"HTTP {e.code} de {url}: {detalle}") from None


def semilla_ollama():
    """Semilla del muestreo de Ollama: OLLAMA_SEED (por defecto 42). Ver el comentario en llamar_modelo."""
    return int(os.environ.get("OLLAMA_SEED", "42"))


def llamar_modelo(backend, modelo, prompt, temperatura=0):
    """Llama al backend (hf, ollama o anthropic) y devuelve (texto de la respuesta, uso de tokens)."""
    if backend == "hf":
        token = os.environ.get("HF_TOKEN")
        if not token:
            sys.exit("Falta HF_TOKEN (en el entorno o en .env).")
        r = _post("https://router.huggingface.co/v1/chat/completions",
                  {"Authorization": f"Bearer {token}"},
                  {"model": modelo, "temperature": temperatura, "max_tokens": 6000,
                   "messages": [{"role": "system", "content": PROMPT_SISTEMA},
                                {"role": "user", "content": prompt}]})
        return r["choices"][0]["message"]["content"], r.get("usage", {})
    if backend == "ollama":
        # API nativa de Ollama: permite fijar el tamaño de contexto (num_ctx).
        # Por defecto Ollama usa un contexto corto y corta el texto sin avisar.
        num_ctx = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))
        estimado = (len(prompt) + len(PROMPT_SISTEMA)) // 3
        if estimado > num_ctx - 2000:
            log.info(f"    AVISO: el texto (~{estimado} tokens) puede no caber en num_ctx={num_ctx}. "
                  f"Sube OLLAMA_NUM_CTX (usa más memoria).")
        url = os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/api/chat"
        r = _post(url, {}, {"model": modelo, "stream": False, "format": "json",
                            # num_predict: tope de longitud de la respuesta. Sin tope, si el modelo
                            # entra en un bucle escribe hasta agotar el tiempo (P08, P09).
                            # repeat_penalty: castiga repetir lo mismo (P05: "token repeat limit").
                            # seed (23-nov): semilla del muestreo, de OLLAMA_SEED (por defecto 42). Con
                            # temperature 0 el modelo elige siempre el token más probable y la semilla no
                            # cambia nada: solo influye en los reintentos con temperatura 0.3 (ver preguntar).
                            # No garantiza respuestas idénticas: cambian con la versión de Ollama, el digest
                            # del modelo, el hardware (CPU/GPU) y num_ctx.
                            "options": {"temperature": temperatura, "num_ctx": num_ctx,
                                        "num_predict": int(os.environ.get("OLLAMA_NUM_PREDICT", "3000")),
                                        "repeat_penalty": 1.15, "repeat_last_n": 256,
                                        "seed": semilla_ollama()},
                            "messages": [{"role": "system", "content": PROMPT_SISTEMA},
                                         {"role": "user", "content": prompt}]}, timeout=1200)
        uso = {"prompt_tokens": r.get("prompt_eval_count"), "completion_tokens": r.get("eval_count")}
        return r["message"]["content"], uso
    if backend == "anthropic":
        clave = os.environ.get("ANTHROPIC_API_KEY")
        if not clave:
            sys.exit("Falta ANTHROPIC_API_KEY (en el entorno o en .env).")
        r = _post("https://api.anthropic.com/v1/messages",
                  {"x-api-key": clave, "anthropic-version": "2023-06-01"},
                  {"model": modelo, "max_tokens": 6000, "temperature": temperatura, "system": PROMPT_SISTEMA,
                   "messages": [{"role": "user", "content": prompt}]})
        texto = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
        return texto, r.get("usage", {})
    raise ValueError(f"backend desconocido: {backend}")


# ================================================================================
# ================================================================================
# comprobaciones antes y después de correr
# ================================================================================
def comprobar_ollama(modelo):
    """Antes de empezar: ¿Ollama está abierto y tiene el modelo? Si no, se dice claro y se sale."""
    base = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=10) as r:
            modelos = json.loads(r.read().decode("utf-8")).get("models", [])
            instalados = [m.get("name", "") for m in modelos]
    except Exception as e:
        aviso_final(f"NO SE PUDO EMPEZAR: no hay conexión con Ollama en {base} ({type(e).__name__}).\n"
                    f"  Abre la app de Ollama (o corre 'ollama serve' en otra terminal) y vuelve a lanzar el comando.")
        sys.exit(2)
    if modelo not in instalados and f"{modelo}:latest" not in instalados:
        aviso_final(f"NO SE PUDO EMPEZAR: el modelo '{modelo}' no está instalado en Ollama.\n"
                    f"  Instálalo con: ollama pull {modelo}\n"
                    f"  Instalados ahora: {', '.join(instalados) or '(ninguno)'}")
        sys.exit(2)
    # (23-nov) trazabilidad: digest del modelo usado y versión de Ollama, una vez por ejecución
    config.OLLAMA_DIGEST = next((m.get("digest") for m in modelos
                                 if m.get("name") in (modelo, f"{modelo}:latest")), None)
    try:
        with urllib.request.urlopen(base + "/api/version", timeout=10) as r:
            config.OLLAMA_VERSION = json.loads(r.read().decode("utf-8")).get("version")
    except Exception:
        config.OLLAMA_VERSION = None
    log.info(f"Ollama: conectado en {base}, modelo {modelo} disponible.")
