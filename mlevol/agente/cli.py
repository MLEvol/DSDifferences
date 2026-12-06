"""Línea de comandos: listar, recolectar, analizar, evaluar y verificar."""

import argparse
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

from agente import config
from agente.config import MODELOS_POR_DEFECTO, ajustar_limites_a_ollama
from agente.evaluacion.evaluar import evaluar
from agente.hf.cache import dir_version
from agente.hf.cliente import _hf
from agente.llm.backends import comprobar_ollama
from agente.pipeline import analizar
from agente.recoleccion.inventario import recolectar
from agente.util import aviso_final, cargar_env, leer_pares

log = logging.getLogger("agente_c100")


def verificar(lista, pares):
    """Para cada versión de cada par: ¿la revisión de pares.csv sigue existiendo?
    ¿apunta al mismo commit que se descargó en cache/? ¿es un tag (que se puede mover)?"""
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    filas, problemas = [], 0
    for p in lista:
        f = pares[p]
        for lado, rev in (("A", f["version_a"]), ("B", f["version_b"])):
            inv = dir_version(p, lado) / "inventario.json"
            sha_cache = json.loads(inv.read_text(encoding="utf-8")).get("sha") if inv.exists() else None
            es_sha = bool(re.fullmatch(r"[0-9a-f]{40}", rev))
            try:
                ahora = _hf(api.dataset_info, f["repo"], revision=rev).sha
            except Exception as e:
                ahora = None
                error = type(e).__name__
            if ahora is None and error not in ("RevisionNotFoundError", "RepositoryNotFoundError"):
                estado = f"NO SE PUDO COMPROBAR ({error}): revisa la conexión o el HF_TOKEN y repite"
                problemas += 1
            elif ahora is None:
                estado = f"ERROR: la revisión ya no existe en Hugging Face ({error})"
                if sha_cache:
                    try:
                        api.dataset_info(f["repo"], revision=sha_cache)
                        estado += f"; el commit descargado {sha_cache[:7]} sí existe: ponlo en pares.csv"
                    except Exception:
                        estado += f"; el commit descargado {sha_cache[:7]} tampoco (historial reescrito)"
                problemas += 1
            elif sha_cache and sha_cache != ahora:
                estado = (f"AVISO: ahora apunta a {ahora[:7]}, pero en cache/ está {sha_cache[:7]}. "
                          f"El tag se movió: usa {sha_cache} si quieres la versión revisada")
                problemas += 1
            elif not es_sha:
                estado = "AVISO: es un tag, se puede mover. Fíjalo en pares.csv con el commit"
                problemas += 1
            elif ahora != rev:
                estado = "OK (es un tag anotado: el commit real es otro; mejor usar el commit)"
            else:
                estado = "OK"
            filas.append((p, lado, f["repo"], rev, ahora or "—", sha_cache or "(no descargado)", estado))
            log.info(f"  {p} {lado}  {rev[:40]:<40}  commit {(ahora or '—')[:7]}  {estado}")
    out = ["# Verificación de versiones", "", time.strftime("%Y-%m-%d %H:%M"), "",
           "| Par | Lado | Repositorio | Revisión en pares.csv | Commit ahora | Commit en cache/ | Estado |",
           "|---|---|---|---|---|---|---|"]
    out += [f"| {' | '.join(x)} |" for x in filas]
    config.RESULTADOS.mkdir(parents=True, exist_ok=True)
    (config.RESULTADOS / "verificacion_versiones.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    aviso_final(f"== Verificación terminada: {len(filas)} versiones revisadas, {problemas} con aviso o error. "
                f"Detalle en resultados/verificacion_versiones.md")
    return problemas


def configurar_logging():
    """Los mensajes del agente (logger "agente_c100") salen por la salida estándar con el mismo texto que
    los antiguos print, sin prefijos. Se llama después de reconfigurar sys.stdout a UTF-8."""
    log.handlers.clear()
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    log.propagate = False


def main():
    """Punto de entrada de `python agente_c100.py` (comandos del README)."""
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")   # sin barras de descarga en la salida
    # En Windows la consola (o un archivo con "> salida.txt") puede no aceptar acentos ni flechas.
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    configurar_logging()
    cargar_env()
    ap = argparse.ArgumentParser(description="Agente de cambios de metadatos (C000, antes C100)")
    ap.add_argument("--pares-csv", default=None,
                    help="otro archivo de pares (por ejemplo pares_nuevos.csv); por defecto pares.csv")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("listar")
    s = sub.add_parser("recolectar"); s.add_argument("pares", nargs="+"); s.add_argument("--forzar", action="store_true")
    s = sub.add_parser("analizar"); s.add_argument("pares", nargs="+")
    s.add_argument("--backend", default="hf", choices=["hf", "anthropic", "ollama", "ninguno", "mixto"],
                   help="mixto: reglas en todos los pares y Ollama solo si cambia el texto de los metadatos")
    s.add_argument("--modelo", default=None)
    s.add_argument("--rehacer", action="store_true")
    sub.add_parser("evaluar")
    s = sub.add_parser("verificar"); s.add_argument("pares", nargs="+")
    args = ap.parse_args()
    if args.pares_csv:
        config.PARES_CSV = Path(args.pares_csv).resolve()
        log.info(f"Pares de {config.PARES_CSV.name}")       # solo el nombre: sin rutas de la máquina

    pares = leer_pares()
    if args.cmd == "listar":
        for p, f in pares.items():
            log.info(f"{p}  {f['repo']}  {f['version_a']} -> {f['version_b']}")
        return
    if args.cmd == "evaluar":
        evaluar()
        return
    lista = list(pares) if args.pares == ["todos"] else [p.upper() for p in args.pares]
    for p in lista:
        if p not in pares:
            sys.exit(f"No conozco el par {p}. Usa 'listar'.")
    if args.cmd == "verificar":
        sys.exit(1 if verificar(lista, pares) else 0)
    if args.cmd == "analizar":
        modelo = args.modelo or os.environ.get("MODELO_LLM") or MODELOS_POR_DEFECTO.get(
            "ollama" if args.backend == "mixto" else args.backend)
        if args.backend in ("ollama", "mixto"):
            comprobar_ollama(modelo)
            ajustar_limites_a_ollama()
    inicio, errores = time.time(), []
    for p in lista:
        log.info(f"== {p}: {pares[p]['repo']}")
        t_par = time.time()
        try:
            if args.cmd == "recolectar":
                recolectar(p, pares[p], forzar=args.forzar)
            else:
                analizar(p, pares[p], args.backend, modelo, rehacer=args.rehacer)
            log.info(f"  [{p}] {(time.time() - t_par) / 60:.1f} min")
        except (Exception, SystemExit) as e:   # cualquier error: se anota y se sigue con el siguiente par
            import traceback
            errores.append(p)
            log.info(f"  [{p}] ERROR: {type(e).__name__}: {e}")
            if not isinstance(e, SystemExit):
                traceback.print_exc(limit=3)
    minutos = (time.time() - inicio) / 60
    if errores:
        aviso_final(f"== {args.cmd.upper()} TERMINÓ CON ERRORES en {minutos:.1f} min: "
                    f"{len(lista) - len(errores)} de {len(lista)} pares bien; con error: {', '.join(errores)}.\n"
                    f"  Busca 'ERROR' en la salida para ver el motivo.")
        sys.exit(1)
    aviso_final(f"== {args.cmd.upper()} TERMINADO en {minutos:.1f} min: {len(lista)} de {len(lista)} pares sin errores.")
