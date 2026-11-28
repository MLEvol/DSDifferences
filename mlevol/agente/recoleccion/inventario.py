"""Recolección: lista de archivos, clasificación de metadatos y descarga de los metadatos."""

import json
import logging
import os
import shutil
import sys
import time
from collections import Counter

from agente.config import BYTES_CABECERA, EXT_META, EXT_TEXTO_TABULAR, MAX_ARCHIVOS_META, MAX_CABECERAS, MAX_JSON_META, MAX_META_BYTES, MAX_POR_CARPETA, NOMBRES_META, NOMBRES_META_JSON
from agente.hf.cache import dir_version
from agente.hf.cliente import _hf
from agente.util import carpeta, es_ajeno, es_codigo, es_oculto, extension

log = logging.getLogger("agente_c100")


def clasificar_metadatos(archivos, archivos_otra_version=None):
    """Devuelve las rutas que se tratan como metadatos, ordenadas por prioridad.

    - Siempre metadatos: README, LICENSE, CHANGELOG, CITATION, MANIFEST, croissant.json,
      dataset_info(s).json, info.json...
    - .md / .yaml / .json pequeños: metadatos SOLO si en su carpeta hay pocos archivos
      de esa extensión. Si hay muchos (escenarios, definiciones, tareas...), son datos.
    """
    visibles = [a for a in archivos if not es_oculto(a["ruta"]) and not es_ajeno(a["ruta"])
                and not es_codigo(a["ruta"])]
    por_carpeta = Counter((carpeta(a["ruta"]), extension(a["ruta"])) for a in visibles)
    # el mismo nombre en muchas carpetas (tasks/*/manifest.yaml, examples/*/record.json) es un
    # archivo por elemento de datos, no información del dataset en su conjunto
    por_nombre = Counter(a["ruta"].rsplit("/", 1)[-1].lower() for a in visibles)
    if archivos_otra_version:   # misma decisión en A y en B: cuenta la versión con más repeticiones
        otra = Counter(a["ruta"].rsplit("/", 1)[-1].lower() for a in archivos_otra_version
                       if not es_oculto(a["ruta"]))
        for k, v in otra.items():
            por_nombre[k] = max(por_nombre[k], v)
    elegidos = []
    for a in visibles:
        r, tam = a["ruta"], a["tam"] or 0
        if tam > MAX_META_BYTES:
            continue
        nombre = r.rsplit("/", 1)[-1].lower()
        stem, ext = nombre.split(".")[0], extension(r)
        if por_nombre[nombre] > MAX_POR_CARPETA and r.count("/") > 0:
            continue              # repetido en muchas carpetas -> datos (salvo el de la raíz)
        if stem in NOMBRES_META or nombre in NOMBRES_META_JSON:
            prioridad = 0 if r.count("/") == 0 else 1
        elif ext in EXT_META or (ext == ".json" and tam <= MAX_JSON_META):
            if por_carpeta[(carpeta(r), ext)] > MAX_POR_CARPETA:
                continue          # muchos archivos iguales en la misma carpeta -> son datos
            prioridad = 2
        else:
            continue
        elegidos.append((prioridad, r.count("/"), r))
    elegidos.sort()
    return [r for _, _, r in elegidos]


def recolectar(par, fila, forzar=False):
    """Descarga las dos versiones de un par a cache/ (con forzar, borra antes la caché de esa versión)."""
    for lado, rev in (("A", fila["version_a"]), ("B", fila["version_b"])):
        destino = dir_version(par, lado)
        inv_viejo = destino / "inventario.json"
        if inv_viejo.exists() and not forzar:
            log.info(f"  [{par} {lado}] ya estaba en cache/ (usa --forzar para volver a descargar)")
            continue
        sha_viejo = None
        if inv_viejo.exists():
            try:
                sha_viejo = json.loads(inv_viejo.read_text(encoding="utf-8")).get("sha")
            except Exception:
                pass
        if destino.exists():
            # Se borra TODO lo de esa versión: si no, los archivos de la versión anterior
            # se quedan en meta/ y no se vuelven a bajar (pasó con P17).
            shutil.rmtree(destino)
        sha_nuevo = recolectar_version(fila["repo"], rev, destino, f"{par} {lado}")
        if sha_viejo and sha_nuevo and sha_viejo != sha_nuevo:
            log.info(f"  [{par} {lado}] AVISO: '{rev}' apuntaba al commit {sha_viejo[:7]} y ahora apunta a "
                  f"{sha_nuevo[:7]}. Si quieres la versión de antes, pon {sha_viejo} en pares.csv.")


def recolectar_version(repo, rev, destino, etiqueta):
    """Inventario, metadatos y primeras líneas de los CSV/TSV de una revisión; devuelve el commit."""
    from huggingface_hub import HfApi, HfFileSystem, hf_hub_download

    token = os.environ.get("HF_TOKEN") or None
    api = HfApi(token=token)
    try:
        info = _hf(api.dataset_info, repo, revision=rev)
    except Exception as e:
        sys.exit(f"  [{etiqueta}] No se pudo abrir {repo}@{rev}: {type(e).__name__}: {e}\n"
                 f"  Si es 'gated' o privado, NO aceptes términos: salta ese par.")
    sha = info.sha
    log.info(f"  [{etiqueta}] {repo}@{rev} -> commit {sha[:7]}")

    archivos = []
    for it in _hf(lambda: list(api.list_repo_tree(repo, repo_type="dataset", revision=sha, recursive=True))):
        if type(it).__name__ != "RepoFile":
            continue
        lfs = getattr(it, "lfs", None)
        sha256 = (lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)) if lfs else None
        archivos.append({"ruta": it.path, "tam": getattr(it, "size", None),
                         "id": sha256 or getattr(it, "blob_id", None)})
    archivos.sort(key=lambda a: a["ruta"])

    todos_meta = clasificar_metadatos(archivos)
    meta, omitidos = todos_meta[:MAX_ARCHIVOS_META], todos_meta[MAX_ARCHIVOS_META:]

    destino.mkdir(parents=True, exist_ok=True)
    bajar_metadatos(repo, sha, meta, destino / "meta")
    log.info(f"  [{etiqueta}] {len(archivos)} archivos en total, {len(meta)} de metadatos descargados"
          + (f" ({len(omitidos)} omitidos por el tope)" if omitidos else ""))

    # primeras líneas de los CSV/TSV (sin bajar el archivo entero)
    fs = HfFileSystem(token=token)
    tabulares = [a for a in archivos if extension(a["ruta"]) in EXT_TEXTO_TABULAR]
    vistos_dir, elegidos = set(), []
    for a in tabulares:                       # un archivo por carpeta primero
        d = a["ruta"].rsplit("/", 1)[0] if "/" in a["ruta"] else ""
        if d not in vistos_dir:
            vistos_dir.add(d)
            elegidos.append(a)
    for a in tabulares:
        if len(elegidos) >= MAX_CABECERAS:
            break
        if a not in elegidos:
            elegidos.append(a)
    cabeceras = {}
    for a in elegidos[:MAX_CABECERAS]:
        try:
            def _inicio(ruta=a["ruta"]):
                with fs.open(f"datasets/{repo}@{sha}/{ruta}", "rb") as f:
                    return f.read(BYTES_CABECERA).decode("utf-8", errors="replace")
            cabeceras[a["ruta"]] = _hf(_inicio)
        except Exception as e:
            log.info(f"    no se pudo leer el inicio de {a['ruta']}: {type(e).__name__}")

    inventario = {
        "repo": repo, "revision": rev, "sha": sha,
        "fecha_recoleccion": time.strftime("%Y-%m-%d %H:%M"),
        "archivos": archivos,
        "cabeceras": cabeceras,
    }
    (destino / "inventario.json").write_text(json.dumps(inventario, ensure_ascii=False, indent=1), encoding="utf-8")
    return sha


def bajar_metadatos(repo, sha, rutas, carpeta_meta):
    """Descarga los archivos de metadatos que aún no estén en cache/."""
    faltan = [r for r in rutas if not (carpeta_meta / r).exists()]
    if not faltan:
        return
    from huggingface_hub import hf_hub_download
    token = os.environ.get("HF_TOKEN") or None
    carpeta_meta.mkdir(parents=True, exist_ok=True)
    for r in faltan:
        try:
            _hf(hf_hub_download, repo, r, repo_type="dataset", revision=sha, token=token, local_dir=carpeta_meta)
        except Exception as e:
            log.info(f"    no se pudo bajar {r}: {type(e).__name__}")
