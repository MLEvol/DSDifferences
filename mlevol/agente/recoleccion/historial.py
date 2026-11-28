"""Historial de commits de cada versión (cache/<par>/<lado>/historial.json)."""

import json
import logging
import os
import time

from agente.hf.cache import dir_version
from agente.hf.cliente import _hf

log = logging.getLogger("agente_c100")


# Commits y contribuidores hasta cada versión (Other › Relevant for analysis)
def historial_version(par, lado, h):
    """Historial de commits hasta la versión: cuántos commits, quién los hizo y cuándo. Se guarda en
    cache/<par>/<lado>/historial.json. Descargas y likes solo existen como valor ACTUAL del repositorio."""
    ruta = dir_version(par, lado) / "historial.json"
    if ruta.exists():
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            pass
    repo, sha = h["inv"]["repo"], h["inv"]["sha"]
    try:
        from huggingface_hub import HfApi
        api = HfApi(token=os.environ.get("HF_TOKEN") or None)
        commits = _hf(lambda: list(api.list_repo_commits(repo, repo_type="dataset", revision=sha)))
    except Exception as e:
        log.info(f"  [{par} {lado}] no se pudo leer el historial de commits: {type(e).__name__}")
        return None
    actual = {}
    try:
        info = _hf(api.dataset_info, repo)
        creado = getattr(info, "created_at", None)
        actual = {"descargas": getattr(info, "downloads", None), "likes": getattr(info, "likes", None),
                  "fecha_creacion": str(creado)[:10] if creado else None, "consultado": time.strftime("%Y-%m-%d")}
    except Exception:
        pass
    propio = next((c for c in commits if getattr(c, "commit_id", None) == sha), commits[0] if commits else None)
    fechas = sorted(str(c.created_at)[:19] for c in commits if getattr(c, "created_at", None))
    datos = {"commits": len(commits),
             "autores": sorted({a for c in commits for a in (getattr(c, "authors", None) or [])}),
             "fecha_version": str(propio.created_at)[:19] if propio and getattr(propio, "created_at", None) else None,
             "primer_commit": fechas[0] if fechas else None,
             "actual": actual}
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return datos
