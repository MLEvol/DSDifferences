"""Metadatos: las reglas del agente (backend "ninguno", sin modelo) sobre dos carpetas.

El agente lee cada versión de su caché, cache/<par>/<A|B>/, que normalmente llena recoleccion.inventario.recolectar
bajando de Hugging Face. Aquí esa caché se construye en una carpeta temporal a partir de las dos carpetas, con el mismo
formato, y después se llama a agente.pipeline.analizar tal cual (mismas reglas, mismo orden, misma clasificación):
  - inventario.json: lo mismo que escribe recolectar_version: {repo, revision, sha, fecha_recoleccion, archivos:
    [{ruta, tam, id}] ordenados por ruta, cabeceras: primeros BYTES_CABECERA bytes de hasta MAX_CABECERAS CSV/TSV,
    uno por carpeta primero}. `id` es el sha256 del contenido (en el Hub, el sha256 de LFS o el blob_id de git);
  - meta/<ruta>: los archivos de metadatos que elige clasificar_metadatos, con la lista de la propia versión y con la de
    las dos (hechos_version la recalcula así): con todos presentes, bajar_metadatos no tiene nada que bajar;
  - datos/<ruta>: los archivos tabulares (EXT_TABLA), enlazados (o copiados): la regla de fragmentación los lee de ahí;
  - historial.json con `null`: historial_version devuelve None sin consultar nada. Commits, contribuidores, fechas de
    commit, descargas y likes no existen en un zip.
Todo con el bloqueo de red de red.sin_red(). Nada del agente se modifica: config.CACHE y config.RESULTADOS se cambian
solo durante la llamada (como en integracion/ejecutar.py) y se restauran.
"""
import json
import os
import shutil
import tempfile
from pathlib import Path

from .red import sin_red

PAR = "UNPAR"
REPO = "local"
HISTORIAL = ("fecha_version", "commits", "contribuidores")      # elementos que salen del historial de commits


def _ruta(raiz, ruta):
    return Path(raiz).joinpath(*ruta.split("/"))


def _enlazar(origen, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(origen, destino)
    except OSError:
        shutil.copyfile(origen, destino)


def cabeceras(raiz, archivos):
    """Primeras líneas de los CSV/TSV, con la misma selección que recolectar_version (uno por carpeta primero)."""
    from agente.config import BYTES_CABECERA, EXT_TEXTO_TABULAR, MAX_CABECERAS
    from agente.util import extension
    tabulares = [a for a in archivos if extension(a["ruta"]) in EXT_TEXTO_TABULAR]
    vistos_dir, elegidos = set(), []
    for a in tabulares:
        d = a["ruta"].rsplit("/", 1)[0] if "/" in a["ruta"] else ""
        if d not in vistos_dir:
            vistos_dir.add(d)
            elegidos.append(a)
    for a in tabulares:
        if len(elegidos) >= MAX_CABECERAS:
            break
        if a not in elegidos:
            elegidos.append(a)
    out = {}
    for a in elegidos[:MAX_CABECERAS]:
        try:
            with open(_ruta(raiz, a["ruta"]), "rb") as f:
                out[a["ruta"]] = f.read(BYTES_CABECERA).decode("utf-8", errors="replace")
        except OSError:
            pass
    return out


def preparar_version(cache, lado, nombre, raiz, archivos, archivos_otro):
    """Escribe cache/<PAR>/<lado>/ (inventario.json, meta/, datos/, historial.json) a partir de una carpeta."""
    from agente.config import EXT_TABLA, MAX_ARCHIVOS_META
    from agente.recoleccion.inventario import clasificar_metadatos
    from agente.util import extension
    d = Path(cache) / PAR / lado
    d.mkdir(parents=True, exist_ok=True)
    meta = set(clasificar_metadatos(archivos)[:MAX_ARCHIVOS_META]) | \
        set(clasificar_metadatos(archivos, archivos_otro)[:MAX_ARCHIVOS_META])
    for r in sorted(meta):
        destino = d / "meta" / Path(*r.split("/"))
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_ruta(raiz, r), destino)
    for a in archivos:
        if extension(a["ruta"]) in EXT_TABLA:
            _enlazar(_ruta(raiz, a["ruta"]), d / "datos" / Path(*a["ruta"].split("/")))
    inventario = {"repo": REPO, "revision": nombre, "sha": f"local-{lado}", "fecha_recoleccion": "",
                  "archivos": [{"ruta": a["ruta"], "tam": a["tam"], "id": a["id"]} for a in archivos],
                  "cabeceras": cabeceras(raiz, archivos)}
    (d / "inventario.json").write_text(json.dumps(inventario, ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "historial.json").write_text("null", encoding="utf-8")


def analizar_metadatos(raiz_a, raiz_b, archivos_a, archivos_b, nombre_a, nombre_b):
    """Las reglas del agente (backend "ninguno") sobre las dos carpetas.

    :return: {"resultado": lo que devuelve agente.pipeline.analizar (cambios_c100 con codigo, interes…),
              "hA": hechos de A, "hB": hechos de B} (hechos_version, para los valores en inglés).
    """
    from agente import config
    from agente.pipeline import analizar
    from agente.recoleccion.hechos_version import hechos_version
    tmp = Path(tempfile.mkdtemp(prefix="unpar_"))
    cache_antes, resultados_antes = config.CACHE, config.RESULTADOS
    try:
        config.CACHE, config.RESULTADOS = tmp / "cache", tmp / "resultados"
        config.RESULTADOS.mkdir(parents=True)
        preparar_version(config.CACHE, "A", nombre_a, raiz_a, archivos_a, archivos_b)
        preparar_version(config.CACHE, "B", nombre_b, raiz_b, archivos_b, archivos_a)
        fila = {"par": PAR, "repo": REPO, "version_a": nombre_a, "version_b": nombre_b}
        with sin_red():
            resultado = analizar(PAR, fila, "ninguno", None)
            hA, hB = hechos_version(PAR, "A"), hechos_version(PAR, "B")
        return {"resultado": resultado, "hA": hA, "hB": hB}
    finally:
        config.CACHE, config.RESULTADOS = cache_antes, resultados_antes
        shutil.rmtree(tmp, ignore_errors=True)


def cuentan(resultado, codigos_joan=()):
    """Los cambios del agente que salen en la tabla, como en el informe común (integracion/informe.py):
      - los que cuentan, con la regla de derivadas con Joan (integracion.formato_joan.cambios_del_par: lo declarado
        que el agente dio como C100 deja de contar si Joan da C421/C422 en el mismo par);
      - menos el texto libre que sin modelo queda "C000/C100" (sin decidir: solo el modelo lo clasifica);
      - menos lo que depende del historial de commits (aquí no existe: no sale nunca).
    Devuelve los cambios con su código final."""
    from agente.taxonomia import SIN_DECIDIR
    from integracion.formato_joan import cambios_del_par
    return [{**c, "codigo": codigo} for codigo, c, _, cuenta in cambios_del_par(resultado, codigos_joan)
            if cuenta and codigo != SIN_DECIDIR and c["elemento"] not in HISTORIAL]
