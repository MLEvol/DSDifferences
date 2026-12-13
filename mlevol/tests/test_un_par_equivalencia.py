"""Equivalencia de `python -m mlevol.un_par` con el camino normal, sobre los pares de referencia (prueba_sep.zip).

Referencia: `python -m mlevol --sin-conexion --backend ninguno` sobre la descarga de fixtures/prueba_sep.zip (4 pares,
J0001-J0004; la misma que test_integracion_sin_conexion). De ahí salen el estado y los códigos de Joan
(joan/run_*/comparison_status.csv y change_classification.csv) y los cambios del agente (agente/resultados/J000x.json).

Para cada par se reconstruyen las carpetas A y B con lo que tiene la descarga: los archivos de la caché de Hugging Face
(snapshots/<sha>/), los meta/ y datos/ del agente y, para lo que nunca se bajó (.zip, .py, .gitattributes…), un relleno
del tamaño real derivado de su identificador en el Hub (mismo identificador -> mismo contenido: así se conservan
"contenido idéntico" y "renombrado"). Luego se corre la CLI de un_par (subproceso, sin red) y se compara:
  - tablas: el mismo comparison_status y los mismos códigos que Joan por su camino normal;
  - reglas: los mismos códigos que cuentan (con cuántas veces sale cada uno), quitando solo lo que depende del historial
    de commits (fecha_version, commits, contribuidores) y el texto libre "C000/C100" (sin modelo no se decide).
Las diferencias que no se pueden evitar irían en EXCEPCIONES, explicadas. Ahora no hay ninguna.
También: los formatos y los documentos JSON (T-47) de tablas.py son los de las funciones de Joan, y el tiempo de cada
comparación (aviso si pasa de LIMITE_S, el corte de la pasarela de MLSToolbox).
"""
import json
import subprocess
import sys
import time
import unittest
import warnings
from collections import Counter
from pathlib import Path

import _integracion as I

LIMITE_S = 300
HISTORIAL = {"fecha_version", "commits", "contribuidores"}
CODIGOS_JOAN = {"C210", "C221", "C222", "C223", "C311", "C312", "C321", "C322", "C323", "C410", "C421", "C422",
                "C510", "C520", "C530"}
# {par: "motivo"} de las diferencias inevitables entre un_par y la referencia (ninguna por ahora).
EXCEPCIONES = {}
TIEMPOS = {}


def relleno(identificador, tam):
    base = (identificador or "vacio").encode()
    return (base * (tam // len(base) + 1))[:tam]


def reconstruir(salida, par, fila, lado, destino):
    """Carpeta de una versión de un par a partir de la descarga. Devuelve (carpeta, archivos de relleno)."""
    sha = fila["version_a"] if lado == "A" else fila["version_b"]
    cache_ag = salida / "agente" / "cache" / par / lado
    inv = json.loads((cache_ag / "inventario.json").read_text(encoding="utf-8"))
    snap = salida / "descarga" / "joan_hf_cache" / ("datasets--" + fila["repo"].replace("/", "--")) / "snapshots" / sha
    rellenos = []
    for a in inv["archivos"]:
        partes = a["ruta"].split("/")
        dst = destino.joinpath(*partes)
        dst.parent.mkdir(parents=True, exist_ok=True)
        for origen in (snap.joinpath(*partes), cache_ag.joinpath("meta", *partes), cache_ag.joinpath("datos", *partes)):
            if origen.is_file():
                dst.write_bytes(origen.read_bytes())
                break
        else:
            dst.write_bytes(relleno(a.get("id"), a.get("tam") or 0))
            rellenos.append(a["ruta"])
    return destino, rellenos


def un_par(a, b, salida):
    """La CLI de un_par en un subproceso sin red. Devuelve (diccionario, segundos)."""
    env = I.entorno(sin_token=True, HF_TOKEN="sin_conexion", HF_HUB_OFFLINE="1")
    t = time.perf_counter()
    p = subprocess.run([I.PYTHON, "-m", "mlevol.un_par", "--a", str(a), "--b", str(b), "--salida", str(salida)],
                       cwd=I.RAIZ, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=1800)
    segundos = round(time.perf_counter() - t, 2)
    if p.returncode != 0:
        raise AssertionError(I.salida_de(p))
    return json.loads((Path(salida) / "differences.json").read_text(encoding="utf-8")), segundos


@unittest.skipUnless(I.ZIP_PRUEBA_SEP.exists(),
                     f"no está {I.ZIP_PRUEBA_SEP.name} (los pares de referencia): no se puede comprobar la equivalencia")
class TestEquivalenciaPruebaSep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.carpeta = I.carpeta_corta("mlv_eq_")
        cls.salida = I.extraer_prueba_sep(cls.carpeta / "s")
        p = I.mlevol("--sin-conexion", "--salida", cls.salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
        if p.returncode != 0:
            raise AssertionError("la referencia (python -m mlevol --sin-conexion) falló:\n" + I.salida_de(p))
        run = sorted((cls.salida / "joan").glob("run_*/comparison_status.csv"))[-1].parent
        cls.pares = {q["par"]: q for q in I.leer_csv(cls.salida / "pares.csv")}
        clave = {(q["repo"], q["version_a"], q["version_b"]): par for par, q in cls.pares.items()}
        cls.estado_joan = {clave[(r["dataset_id"], r["version_from"], r["version_to"])]: r["status"]
                           for r in I.leer_csv(run / "comparison_status.csv")}
        cls.codigos_joan = {par: set() for par in cls.pares}
        for r in I.leer_csv(run / "change_classification.csv"):
            cls.codigos_joan[clave[(r["dataset_id"], r["version_from"], r["version_to"])]].add(r["code"])
        sys.path.insert(0, str(I.MLEVOL))
        from agente.taxonomia import SIN_DECIDIR
        from integracion.formato_joan import cambios_del_par
        cls.agente, cls.historial = {}, {}
        for par in cls.pares:
            res = json.loads((cls.salida / "agente" / "resultados" / f"{par}.json").read_text(encoding="utf-8"))
            # lo que cuenta en el informe común: con la regla de derivadas con los códigos de Joan del par
            que_cuentan = [(cod, c) for cod, c, _, cuenta in cambios_del_par(res, cls.codigos_joan[par]) if cuenta]
            cls.agente[par] = Counter(cod for cod, c in que_cuentan
                                      if cod != SIN_DECIDIR and c["elemento"] not in HISTORIAL)
            cls.historial[par] = sorted(c["elemento"] for _, c in que_cuentan if c["elemento"] in HISTORIAL)
        cls.resultados, cls.rellenos = {}, {}
        for par, fila in cls.pares.items():
            a, ra = reconstruir(cls.salida, par, fila, "A", cls.carpeta / "v" / par / "A")
            b, rb = reconstruir(cls.salida, par, fila, "B", cls.carpeta / "v" / par / "B")
            cls.rellenos[par] = ra + rb
            cls.resultados[par], TIEMPOS[par] = un_par(a, b, cls.carpeta / "o" / par)
        print("\nun_par sobre prueba_sep (segundos por comparación, con el arranque de Python):")
        for par, s in TIEMPOS.items():
            print(f"  {par} {cls.pares[par]['repo'][:50]:<50} {s:>7.2f} s")
            if s > LIMITE_S:
                warnings.warn(f"{par}: la comparación tardó {s} s (más que los {LIMITE_S} s de la pasarela)")

    @classmethod
    def tearDownClass(cls):
        I.borrar(cls.carpeta)

    def test_referencia_es_la_esperada(self):
        """La referencia es la de siempre (ESPERADO_PRUEBA_SEP): si cambia, esta prueba no compararía lo mismo."""
        for par, esperado in I.ESPERADO_PRUEBA_SEP.items():
            self.assertEqual(self.estado_joan[par], esperado["estado_joan"], par)
            self.assertEqual(";".join(sorted(self.codigos_joan[par])), esperado["codigos_joan"], par)

    def test_tablas_mismo_estado_y_codigos(self):
        for par, r in self.resultados.items():
            if par in EXCEPCIONES:
                continue
            with self.subTest(par=par):
                self.assertEqual(r["header"]["comparison_status"], self.estado_joan[par])
                codigos = {d["code"] for d in r["differences"] if d["code"] in CODIGOS_JOAN}
                self.assertEqual(codigos, self.codigos_joan[par], f"rellenos: {self.rellenos[par][:10]}")

    def test_reglas_mismos_codigos_que_cuentan(self):
        for par, r in self.resultados.items():
            if par in EXCEPCIONES:
                continue
            with self.subTest(par=par, quitados_del_historial=self.historial[par]):
                codigos = Counter(d["code"] for d in r["differences"] if d["code"] not in CODIGOS_JOAN)
                self.assertEqual(codigos, self.agente[par])

    def test_referencia_agente_como_el_informe_comun(self):
        """Los códigos del agente de la referencia, con el historial y "C000/C100", son los del informe común."""
        from agente.taxonomia import SIN_DECIDIR
        informe = {f["par"]: f for f in I.leer_csv(self.salida / "informe_comun_sin_conexion.csv")}
        for par in self.pares:
            esperado = set(informe[par]["codigos_agente"].split(";")) - {""} - {SIN_DECIDIR}
            historial = {"C000"} if self.historial[par] else set()       # el historial es C000 (taxonomia.json)
            with self.subTest(par=par):
                self.assertEqual(set(self.agente[par]), esperado - (historial - set(self.agente[par])))

    def test_cabecera_de_joan(self):
        """Filas y columnas de cada versión, como en comparison_status.csv (J0001: 84 -> 81 filas)."""
        h = self.resultados["J0001"]["header"]
        self.assertEqual((h["n_rows_a"], h["n_rows_b"]), (84, 81))
        self.assertIsNone(self.resultados["J0004"]["header"]["n_rows_b"])

    def test_tiempo(self):
        for par, s in TIEMPOS.items():
            with self.subTest(par=par):
                self.assertLess(s, LIMITE_S, f"{par} tardó {s} s")


PRUEBA_JOAN = r"""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True
os.environ.setdefault("HF_TOKEN", "sin-conexion")
from mlevol.un_par import tablas
import eligibility_scan as es
assert es.load_formats() == tablas.formatos_joan(), (es.load_formats(), tablas.formatos_joan())
es.use_formats(None)
tmp = Path(tempfile.mkdtemp())
archivos = {"data/train-00000-of-00002.json": b'[{"a": 1}]', "data/train-00001-of-00002.json": b'[{"a": 2}]',
            "croissant.json": b'{"@context": {}}', "docs/notes.json": b'{"x": 1}', "rows.jsonl": b'{"a": 1}\n',
            "list.json": b'[1, 2, 3]', "empty.json": b'', "meta/info.json": b'{"fps": 30}',
            "dataset_infos.json": b'{}', "table.csv": b'a\n1\n'}
for r, b in archivos.items():
    (tmp / r).parent.mkdir(parents=True, exist_ok=True)
    (tmp / r).write_bytes(b)
leer = lambda r: (tmp / r).read_bytes()[:4096]
es.read_prefix = lambda dataset_id, path: leer(path)
joan = es.json_documents("local", list(archivos))
nuestro = tablas.documentos_json(list(archivos), leer, tablas.formatos_joan())
print(json.dumps({"joan": sorted(joan), "un_par": sorted(nuestro)}))
"""


class TestReglasDeJoanIguales(unittest.TestCase):
    """formatos_joan y documentos_json de tablas.py dan lo mismo que las funciones de Joan (en un subproceso: importar
    eligibility_scan carga su configuración de logging y su .env)."""

    def test_formatos_y_documentos(self):
        env = I.entorno(sin_token=True, HF_TOKEN="sin_conexion", HF_HUB_OFFLINE="1")
        p = subprocess.run([I.PYTHON, "-c", PRUEBA_JOAN, str(I.RAIZ)], cwd=I.RAIZ / "src", env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        r = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(r["un_par"], r["joan"])
        self.assertIn("croissant.json", r["joan"])           # la prueba sí distingue documentos de tablas
        self.assertNotIn("rows.jsonl", r["joan"])


if __name__ == "__main__":
    unittest.main()
