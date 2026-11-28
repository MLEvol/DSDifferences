"""Ayuda para los tests de reglas: una cache/ temporal con los fixtures y hechos mínimos de una versión.

Los tests nunca tocan la cache/ real: config.CACHE apunta a una carpeta temporal mientras corren.
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from agente import config  # noqa: E402


def hechos(meta=(), archivos=(), yaml=None, separadores=None, formatos=None, inv=None):
    """Hechos mínimos de una versión (las claves que usan las reglas; ver agente/modelos.py)."""
    inv = inv or {"repo": "prueba/repo", "sha": "0" * 40,
                  "archivos": [{"ruta": r, "tam": 100} for r in archivos]}
    datos = [a for a in inv["archivos"] if a["ruta"] not in meta]
    return {"inv": inv, "meta": list(meta), "meta_omitidos": [], "datos": datos, "codigo": [], "ajenos": [],
            "recursos": [], "formatos": formatos or {}, "separadores": separadores or {}, "decimales": {},
            "yaml": yaml or {}, "cabecera": yaml or {}}


class ConCacheTemporal(unittest.TestCase):
    """Cada test corre con config.CACHE en una carpeta temporal."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="agente_test_")
        self._cache_real = config.CACHE
        config.CACHE = Path(self._tmp) / "cache"

    def tearDown(self):
        config.CACHE = self._cache_real
        shutil.rmtree(self._tmp, ignore_errors=True)

    def copiar_meta(self, par, carpeta_fixture):
        """Copia fixtures/<carpeta>/A y B a cache/<par>/<lado>/meta/ y devuelve (hA, hB)."""
        hs = []
        for lado in ("A", "B"):
            origen = FIXTURES / carpeta_fixture / lado
            destino = config.CACHE / par / lado / "meta"
            shutil.copytree(origen, destino)
            meta = sorted(p.relative_to(origen).as_posix() for p in origen.rglob("*") if p.is_file())
            hs.append(hechos(meta=meta, archivos=meta))
        return hs[0], hs[1]


def leer_json(ruta_relativa):
    """Lee un JSON de tests/fixtures/."""
    return json.loads((FIXTURES / ruta_relativa).read_text(encoding="utf-8"))
