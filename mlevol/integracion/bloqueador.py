"""Bloqueador de imports de la descarga ligera (servidor de descarga).

En el servidor de descarga, importar numpy, pandas, pyarrow, scipy o sklearn mata el proceso con
"Illegal instruction", aunque sea dentro de un try. Por eso, ANTES de importar nada que no sea de la biblioteca
estándar, se instala en sys.meta_path un buscador que, si algo intenta importar uno de esos módulos (o duckdb, o
un módulo de Joan), para el proceso en el acto con código 3, el nombre del módulo y la traza, sin lanzar
ImportError (ningún try/except lo traga).

La descarga masiva (`python -m mlevol masiva`, integracion/joan_ligero.py) permite además, por su nombre completo,
los módulos de Joan que necesita para las Fases 0 y 1 (`instalar(permitidos=…)`), y pone en sys.modules módulos
SUSTITUTOS de pandas, diffengine.pairs y diffengine.output: si algo los usa de verdad, `abortar_uso` para el proceso
igual (código 3). Los sustitutos llevan la marca MARCA_SUSTITUTO y no cuentan como módulos prohibidos cargados.

Solo biblioteca estándar.
"""
import importlib.abc
import importlib.machinery
import os
import sys
import traceback

BLOQUEADOS = ("numpy", "pandas", "pyarrow", "scipy", "sklearn", "duckdb",                      # Illegal instruction
              "eligibility_scan", "version_extractor", "run_pipeline", "build_warehouse", "diffengine")   # Joan
CODIGO_SALIDA = 3
MARCA_SUSTITUTO = "__sustituto_mlevol__"


def abortar_uso(nombre):
    """Algo USA un sustituto de la carga ligera (integracion/joan_ligero.py): para el proceso como `_abortar`."""
    try:
        sys.stderr.write(f"\n{'!' * 70}\nUSO DE UN MÓDULO SUSTITUIDO: {nombre}\n"
                         f"La carga ligera de Joan (integracion/joan_ligero.py) sustituye este módulo porque las Fases 0 "
                         f"y 1 no lo usan. Si Joan lo usa ahora, hay que revisarlo (python mlevol/comprobar_upstream.py). "
                         f"Quién lo usa:\n")
        traceback.print_stack(file=sys.stderr)
        sys.stderr.write(f"{'!' * 70}\n")
        sys.stderr.flush()
        sys.stdout.flush()
    finally:
        os._exit(CODIGO_SALIDA)


def _abortar(nombre):
    """Para el proceso sin lanzar ImportError (un try/except lo tragaría y en el servidor de descarga el import ya lo habría
    matado). Escribe el módulo y la traza en stderr (y en el registro, que es el mismo flujo)."""
    try:
        sys.stderr.write(f"\n{'!' * 70}\nIMPORT BLOQUEADO: {nombre}\n"
                         f"En el servidor de descarga importar '{nombre.split('.')[0]}' mata el proceso (Illegal instruction) o no "
                         f"debe usarse aquí. Quién lo importa:\n")
        traceback.print_stack(file=sys.stderr)
        sys.stderr.write(f"{'!' * 70}\n")
        sys.stderr.flush()
        sys.stdout.flush()
    finally:
        os._exit(CODIGO_SALIDA)


class _CargadorQueAborta(importlib.abc.Loader):
    def create_module(self, spec):
        _abortar(spec.name)

    def exec_module(self, module):
        _abortar(module.__name__)


class BloqueadorImports(importlib.abc.MetaPathFinder):
    """Devuelve una especificación cuyo cargador aborta: así `importlib.util.find_spec("numpy")` (que solo
    pregunta si existe, sin ejecutar nada) no lo dispara, pero importarlo de verdad sí. Los nombres de `permitidos`
    (nombres completos, p. ej. "diffengine.datafiles") se importan con normalidad."""

    def __init__(self, permitidos=()):
        self.permitidos = set(permitidos)

    def find_spec(self, fullname, path=None, target=None):
        if fullname in self.permitidos:
            return None
        if fullname.split(".")[0] in BLOQUEADOS:
            return importlib.machinery.ModuleSpec(fullname, _CargadorQueAborta())
        return None


def es_sustituto(modulo):
    return bool(getattr(modulo, MARCA_SUSTITUTO, False))


def instalar(permitidos=()):
    """Instala el bloqueador (una vez). Si algún módulo bloqueado ya estaba cargado, para en el acto.

    :param permitidos: nombres completos de módulos que sí se pueden importar (la carga ligera de Joan). Si el
        bloqueador ya estaba instalado, se añaden a los que tenía."""
    for f in sys.meta_path:
        if isinstance(f, BloqueadorImports):
            f.permitidos.update(permitidos)
            return
    ya = sorted(m for m in sys.modules if m.split(".")[0] in BLOQUEADOS and m not in set(permitidos)
                and not es_sustituto(sys.modules[m]))
    if ya:
        _abortar(ya[0])
    sys.meta_path.insert(0, BloqueadorImports(permitidos))


def instalado():
    return any(isinstance(f, BloqueadorImports) for f in sys.meta_path)


def modulos_cargados(permitidos=()):
    """(módulos de primer nivel no estándar cargados, los que están prohibidos). No cuentan como prohibidos los
    sustitutos (MARCA_SUSTITUTO) ni los nombres completos de `permitidos`."""
    reales = {m for m, mod in list(sys.modules.items()) if mod is not None and not es_sustituto(mod)}
    cargados = sorted({m.split(".")[0] for m in reales} - set(getattr(sys, "stdlib_module_names", ())))
    prohibidos = sorted({m.split(".")[0] for m in reales
                         if m.split(".")[0] in BLOQUEADOS and m not in set(permitidos)})
    return cargados, prohibidos
