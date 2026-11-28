"""Preguntar al modelo (con caché) y normalizar sus respuestas."""

import json
import logging
import re
import time

from agente import config
from agente.config import ELEMENTOS, NO_C100, OTROS
from agente.llm.backends import llamar_modelo, semilla_ollama
from agente.llm.prompts import contexto_version, prompt_extraccion
from agente.recoleccion.metadatos import nombre_sep

log = logging.getLogger("agente_c100")


def extraer_json(texto):
    """Saca el objeto JSON de la respuesta del modelo (con o sin bloque ```json)."""
    t = texto.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        return json.loads(t[i:j + 1])
    raise ValueError("la respuesta no contiene JSON")


def preguntar(backend, modelo, prompt, ruta_guardado, rehacer=False):
    """Llama al modelo (con 2 reintentos si el JSON sale mal) y guarda prompt y respuesta."""
    ruta_guardado.parent.mkdir(parents=True, exist_ok=True)
    if ruta_guardado.exists() and not rehacer:
        guardado = json.loads(ruta_guardado.read_text(encoding="utf-8"))
        # se reutiliza solo si el modelo y la pregunta son exactamente los mismos
        if guardado.get("modelo") == modelo and guardado.get("prompt") == prompt:
            return guardado["respuesta"]
    ultimo_error = None
    for intento in range(3):
        try:
            t0 = time.time()
            # 1er intento sin azar; si falla (bucle, JSON roto), se reintenta con un poco de
            # temperatura para que el modelo no repita exactamente el mismo camino
            texto, uso = llamar_modelo(backend, modelo, prompt, temperatura=0 if intento == 0 else 0.3)
            respuesta = extraer_json(texto)
            # (23-nov) trazabilidad de la respuesta nueva: versión de Ollama, digest del modelo y semilla
            # (consultados en comprobar_ollama). null con otros backends. No cuentan para reutilizar la
            # respuesta guardada, que sigue dependiendo solo del modelo y del prompt.
            es_ollama = backend == "ollama"
            ruta_guardado.write_text(json.dumps({
                "backend": backend, "modelo": modelo,
                "ollama_version": config.OLLAMA_VERSION if es_ollama else None,
                "modelo_digest": config.OLLAMA_DIGEST if es_ollama else None,
                "seed": semilla_ollama() if es_ollama else None,
                "segundos": round(time.time() - t0, 1),
                "uso": uso, "prompt": prompt, "respuesta_texto": texto, "respuesta": respuesta,
            }, ensure_ascii=False, indent=1), encoding="utf-8")
            return respuesta
        except (ValueError, json.JSONDecodeError, KeyError, RuntimeError, TimeoutError, OSError) as e:
            ultimo_error = e
            log.info(f"    respuesta no válida (intento {intento + 1}/3): {e}")
    raise RuntimeError(f"el modelo no devolvió JSON válido: {ultimo_error}")


def _lista_de_dicts(x):
    """El modelo a veces devuelve un objeto suelto, textos o null en lugar de una lista de objetos."""
    if isinstance(x, dict):
        x = [x]
    if not isinstance(x, list):
        return []
    return [c if isinstance(c, dict) else {"descripcion": str(c)} for c in x]


def normalizar_cambios(resp):
    """Separa la respuesta de la comparación en (cambios de metadatos, cambios fuera de C100)."""
    if not isinstance(resp, dict):
        resp = {}
    cambios = []
    for c in _lista_de_dicts(resp.get("cambios")):
        e = str(c.get("elemento", "")).strip().lower()
        if e not in ELEMENTOS + [OTROS]:
            e = OTROS
        c["elemento"] = e
        cambios.append(c)
    otros = []
    for c in _lista_de_dicts(resp.get("otros_cambios_no_c100")):
        t = str(c.get("tipo", "")).strip().lower()
        c["tipo"] = t if t in NO_C100 else "otro"
        otros.append(c)
    return cambios, otros


def licencia_normalizada(h, resp):
    """Licencia de una versión normalizada: cabecera YAML o, si falta, respuesta del modelo."""
    valor = h["yaml"].get("license")
    if isinstance(valor, list):
        valor = ",".join(map(str, valor))
    if not valor and isinstance(resp, dict):
        valor = (resp.get("licencia") or {}).get("valor") if isinstance(resp.get("licencia"), dict) else None
    if not valor:
        return None
    t = re.sub(r"\b(license|licence|licencia)\b", "", str(valor).lower())
    return re.sub(r"[^a-z0-9]", "", t) or None


def extraer_version(par, lado, h, backend, modelo, ruta, rehacer):
    """Las 6 preguntas para una versión. Si la versión no tiene NINGÚN archivo de metadatos,
    no se pregunta al modelo (se inventaría la respuesta a partir del nombre del repo): se responde con el inventario."""
    if not h["meta"]:
        log.info(f"  [{par}] la versión {lado} no tiene archivos de metadatos: se responde solo con el inventario")
        vacio = {"valor": None, "evidencia": None, "archivo": None}
        r = {e: dict(vacio) for e in ELEMENTOS}
        r["formato"] = {"valor": ", ".join(h["formatos"]) or None, "evidencia": "lista de archivos",
                        "archivo": "(inventario)"}
        seps = sorted({s for s in h["separadores"].values() if s})
        r["separador"] = {"valor": ", ".join(nombre_sep(x) for x in seps) or None,
                          "evidencia": "primeras líneas de los archivos" if seps else None,
                          "archivo": "(inventario)" if seps else None}
        r["_sin_metadatos"] = True
        return r
    log.info(f"  [{par}] preguntando por la versión {lado} ...")
    return preguntar(backend, modelo, prompt_extraccion(contexto_version(par, lado, h)), ruta, rehacer)
