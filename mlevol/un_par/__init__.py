"""Un par de versiones de un dataset, sin Hugging Face: el núcleo de la herramienta mls_dsdifferences de MLSToolbox.

    from mlevol.un_par import comparar_par
    resultado = comparar_par("carpeta_A", "carpeta_B", "v1", "v2")     # dict que se puede pasar a JSON

Tablas con el motor de Joan (tablas.py) y metadatos con las reglas del agente sin modelo (metadatos.py); todo en inglés
(ingles.py). Documentación para el servicio: README.md, dictionary_en.json y RULES.md de esta carpeta.

Importar este paquete añade mlevol/ (paquetes `agente` e `integracion`) y src/ (paquete `diffengine` de Joan) al FINAL
de sys.path, solo si no están ya. Lo pesado (pandas, el agente, el motor) se importa dentro de comparar_par, o antes
con precargar(): zip_seguro se puede importar sin cargarlo.

Dentro de un proceso las comparaciones van de una en una (un threading.Lock): el agente guarda su caché en variables
globales de agente.config. Para comparar en paralelo, varios procesos.
"""
import os
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

MLEVOL = Path(__file__).resolve().parents[1]
RAIZ_REPO = MLEVOL.parent
SRC_JOAN = RAIZ_REPO / "src"
COLUMNAS = ["code", "difference", "perspective", "column_or_file", "value_a", "value_b", "detail"]
VARIABLE_VERSION = "DSD_VERSION"

for _p in (str(MLEVOL), str(SRC_JOAN)):
    if _p not in sys.path:
        sys.path.append(_p)

_CANDADO = threading.Lock()


@lru_cache(maxsize=1)
def _version_git():
    try:
        r = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=RAIZ_REPO, capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip() or None


def version_fork():
    """Versión del fork: $DSD_VERSION (la pone el servicio); si no, git describe; si no, "unknown"."""
    return os.environ.get(VARIABLE_VERSION, "").strip() or _version_git() or "unknown"


def comparar_par(carpeta_a, carpeta_b, nombre_a=None, nombre_b=None):
    """Compara dos versiones de un dataset, ya descomprimidas en dos carpetas.

    :param carpeta_a: carpeta de la versión A (la antigua).
    :param carpeta_b: carpeta de la versión B (la nueva).
    :param nombre_a: nombre de la versión A en la cabecera (por defecto, el nombre de la carpeta).
    :param nombre_b: lo mismo, de B.
    :return: {"header": {...}, "differences": [{code, difference, perspective, column_or_file, value_a, value_b,
        detail}]}: solo las diferencias que cuentan, ordenadas por código (orden de la taxonomía) y por column_or_file.
    """
    from . import carpeta, ingles, metadatos, tablas
    ra, rb = Path(carpeta_a), Path(carpeta_b)
    nombre_a = nombre_a or ra.resolve().name
    nombre_b = nombre_b or rb.resolve().name
    with _CANDADO:
        archivos_a, archivos_b = carpeta.archivos(ra), carpeta.archivos(rb)
        t = tablas.comparar_tablas(ra, rb, archivos_a, archivos_b)
        m = metadatos.analizar_metadatos(ra, rb, archivos_a, archivos_b, nombre_a, nombre_b)
    estado = t["estado"]
    conteo = ingles.conteo_filas(t["cambios"], estado["n_rows_from"], estado["n_rows_to"])
    filas = [ingles.fila_joan(c, conteo) for c in t["cambios"]]
    codigos_joan = {c.code for c in t["cambios"]}
    filas += [ingles.fila_agente(c, m["hA"], m["hB"]) for c in metadatos.cuentan(m["resultado"], codigos_joan)]
    filas = ingles.ordenar(ingles.sin_repetir(filas))
    cabecera = {"version_a": nombre_a, "version_b": nombre_b, "comparison_status": estado["status"],
                "n_files_a": estado["n_files_from"], "n_files_b": estado["n_files_to"],
                "n_rows_a": estado["n_rows_from"], "n_rows_b": estado["n_rows_to"],
                "n_columns_a": estado["n_columns_from"], "n_columns_b": estado["n_columns_to"],
                "n_differences": len(filas), "fork_version": version_fork()}
    return {"header": cabecera, "differences": filas}


# Lo que comparar_par importa dentro de sus funciones (el motor de tablas, el agente y la integración). Se importa en
# la primera comparación; precargar() lo adelanta.
MODULOS_PESADOS = (
    "mlevol.un_par.carpeta", "mlevol.un_par.ingles", "mlevol.un_par.tablas", "mlevol.un_par.metadatos",
    "diffengine.config", "diffengine.datafiles", "diffengine.pairs",
    "agente.config", "agente.util", "agente.taxonomia", "agente.pipeline", "agente.recoleccion.inventario",
    "agente.recoleccion.hechos_version", "integracion.formato_joan",
)


def precargar():
    """Importa ya lo que comparar_par importaría en la primera comparación (pandas, el motor, el agente), para que esa
    primera comparación no espere. Solo importa: no lee datos, no escribe archivos y no abre conexiones.

    Para un servicio, al arrancar. Llamarla otra vez no hace nada (los módulos ya están en sys.modules).

    :return: segundos que tardó.
    """
    import importlib
    import time
    inicio = time.perf_counter()
    for nombre in MODULOS_PESADOS:
        importlib.import_module(nombre)
    return time.perf_counter() - inicio


ARCHIVO_DICCIONARIO = Path(__file__).resolve().parent / "dictionary_en.json"


def _con_version(valor, version):
    """Los textos de dictionary_en.json con "{version}" sustituido (recorre dicts y listas)."""
    if isinstance(valor, str):
        return valor.replace("{version}", version)
    if isinstance(valor, dict):
        return {k: _con_version(v, version) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_con_version(v, version) for v in valor]
    return valor


def diccionario():
    """El diccionario que entrega el servicio (GET /api/dsd/dictionary): los textos de dictionary_en.json (con
    "{version}" sustituido por la versión de la taxonomía) y, calculado al llamar de la taxonomía de taxonomia.json
    (taxonomia_v02), lo que es de la taxonomía:
      - `perspective_values`: la definición oficial de cada dimensión;
      - `codes`: la definición oficial de cada código que la tiene;
      - `taxonomy_tree`: nombre, padre, dimensión y ruta de cada código.
    Ningún nombre ni definición se copia en dictionary_en.json: si cambian en taxonomia.json, cambian aquí.

    :return: dict que se puede pasar a JSON.
    """
    import json
    from . import ingles
    t = ingles.taxonomia_completa()
    datos = _con_version(json.loads(ARCHIVO_DICCIONARIO.read_text(encoding="utf-8")), t["version"])
    datos["perspective_values"] = {**datos.get("perspective_values", {}),
                                   **{d["name"]: d["definition"] for d in t["dimensions"]}}
    datos["codes"] = {**datos.get("codes", {}),
                      **{n["code"]: n["definition"] for n in t["nodes"] if n["definition"]}}
    datos["taxonomy_tree"] = ingles.arbol_resumen()
    return datos


def taxonomia():
    """La taxonomía que se muestra (GET /api/dsd/taxonomy del servicio), tal como está en taxonomia.json
    (taxonomia_v02), con claves en inglés: version, document, about, dimensions [{name, definition}] y nodes, en el
    orden del árbol, [{code, name, text_name, parent, dimension, level, is_leaf, path, definition, examples, note,
    detected_by}]. `note` dice cómo lo muestra esta herramienta (no es texto oficial); `detected_by` (solo en las
    hojas): tables, metadata, both o not_shown.

    :return: dict que se puede pasar a JSON.
    """
    from . import ingles
    return ingles.taxonomia_completa()

