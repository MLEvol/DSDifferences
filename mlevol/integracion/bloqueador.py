"""Bloqueador de imports de la descarga ligera (servidor de descarga).

En el servidor de descarga, importar numpy, pandas, pyarrow, scipy o sklearn mata el proceso con
"Illegal instruction", aunque sea dentro de un try. Por eso, ANTES de importar nada que no sea de la biblioteca
estándar, se instala en sys.meta_path un buscador que, si algo intenta importar uno de esos módulos (o duckdb, o
un módulo de Joan), para el proceso en el acto con código 3, el nombre del módulo y la traza, sin lanzar
ImportError (ningún try/except lo traga).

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
    pregunta si existe, sin ejecutar nada) no lo dispara, pero importarlo de verdad sí."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in BLOQUEADOS:
            return importlib.machinery.ModuleSpec(fullname, _CargadorQueAborta())
        return None


def instalar():
    """Instala el bloqueador (una vez). Si algún módulo bloqueado ya estaba cargado, para en el acto."""
    if not any(isinstance(f, BloqueadorImports) for f in sys.meta_path):
        ya = sorted(m for m in sys.modules if m.split(".")[0] in BLOQUEADOS)
        if ya:
            _abortar(ya[0])
        sys.meta_path.insert(0, BloqueadorImports())


def instalado():
    return any(isinstance(f, BloqueadorImports) for f in sys.meta_path)


def modulos_cargados():
    """(módulos de primer nivel no estándar cargados, los que están prohibidos)."""
    cargados = sorted({m.split(".")[0] for m in sys.modules} - set(getattr(sys, "stdlib_module_names", ())))
    return cargados, sorted(m for m in cargados if m in BLOQUEADOS)
