"""El par sintético de fixtures/un_par/ (version_a.zip -> version_b.zip) por comparar_par y por la CLI.

A -> B: la columna `city` se llama `town` (C223), se quita `legacy_code` (C222), hay 6 filas nuevas (C421) y la licencia
de la cabecera YAML del README pasa de mit a apache-2.0 (C000, regla de la cabecera YAML). El tamaño real de los datos
también cambia, pero no cuenta (derivado): no sale. Además: las 7 columnas exactas, nada en español en `detail`, ningún
intento de conexión, y que cada subtipo que puede dar el motor de Joan tiene su frase en inglés.
"""
import csv
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _integracion as I

if str(I.RAIZ) not in sys.path:
    sys.path.append(str(I.RAIZ))

from mlevol.un_par import COLUMNAS, comparar_par, version_fork  # noqa: E402
from mlevol.un_par import ingles  # noqa: E402
from mlevol.un_par.zip_seguro import extraer_zip  # noqa: E402

FIXTURES = I.FIXTURES / "un_par"
ESPERADAS = [  # (code, difference, perspective, column_or_file, value_a, value_b)
    ("C000", "Context (External)", "Related Information", "README.md", "mit", "apache-2.0"),
    ("C222", "Absent column", "Schema", "legacy_code", "legacy_code", ""),
    ("C223", "Renamed column", "Schema", "town", "city", "town"),
    ("C421", "Extra row", "Instances", "", "", ""),
]
# palabras y letras que delatan una frase en español (las descripciones del agente y de Joan no deben colarse)
RE_ESPANOL = re.compile(r"[áéíóúñ¿¡]|\b(el|la|los|las|del|de la|cambia|cambian|columna|archivo|filas?|aparece|"
                        r"desaparece|declarad[oa]s?|ninguno|sí|coma|tabulador|cada|diaria|mensual)\b", re.I)


class TestParSintetico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="unpar_sint_"))
        cls.a = extraer_zip(FIXTURES / "version_a.zip", cls.tmp / "a")
        cls.b = extraer_zip(FIXTURES / "version_b.zip", cls.tmp / "b")
        cls.conexiones = []

        def prohibido(*a, **k):
            cls.conexiones.append(a[1:] if len(a) > 1 else a)
            raise OSError("network access is not allowed in this test")
        with mock.patch.object(socket.socket, "connect", prohibido), \
                mock.patch.object(socket, "create_connection", prohibido), \
                mock.patch.dict(os.environ, {"HF_HUB_OFFLINE": "1"}):
            cls.r = comparar_par(cls.a, cls.b)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_cabecera(self):
        h = self.r["header"]
        self.assertEqual(list(h), ["version_a", "version_b", "comparison_status", "n_files_a", "n_files_b",
                                   "n_rows_a", "n_rows_b", "n_columns_a", "n_columns_b", "n_differences",
                                   "fork_version"])
        self.assertEqual((h["version_a"], h["version_b"]), ("version_a", "version_b"))    # nombre de la carpeta
        self.assertEqual(h["comparison_status"], "ok")
        self.assertEqual((h["n_files_a"], h["n_files_b"]), (1, 1))
        self.assertEqual((h["n_rows_a"], h["n_rows_b"]), (30, 36))
        self.assertEqual((h["n_columns_a"], h["n_columns_b"]), (5, 4))
        self.assertEqual(h["n_differences"], len(self.r["differences"]))
        self.assertTrue(h["fork_version"])
        json.dumps(self.r)                                     # se puede pasar a JSON tal cual

    def test_filas_esperadas_y_solo_las_que_cuentan(self):
        filas = [tuple(d[c] for c in COLUMNAS[:6]) for d in self.r["differences"]]
        self.assertEqual(filas, ESPERADAS)                     # en este orden: el de la taxonomía
        self.assertNotIn("C421/C422", {d["code"] for d in self.r["differences"]})

    def test_siete_columnas_exactas(self):
        self.assertEqual(COLUMNAS, ["code", "difference", "perspective", "column_or_file", "value_a", "value_b",
                                    "detail"])
        for d in self.r["differences"]:
            self.assertEqual(list(d), COLUMNAS)
            self.assertTrue(all(isinstance(v, str) for v in d.values()))

    def test_detail_en_ingles(self):
        for d in self.r["differences"]:
            self.assertTrue(d["detail"])
            self.assertIsNone(RE_ESPANOL.search(d["detail"]), d["detail"])
        detalles = {d["code"]: d["detail"] for d in self.r["differences"]}
        self.assertEqual(detalles["C223"], "Column 'city' was renamed to 'town'.")
        self.assertIn("licence", detalles["C000"])

    def test_sin_red(self):
        self.assertEqual(self.conexiones, [])

    def test_nombres_y_version(self):
        r = comparar_par(self.a, self.b, "v1.0", "v2.0")
        self.assertEqual((r["header"]["version_a"], r["header"]["version_b"]), ("v1.0", "v2.0"))
        with mock.patch.dict(os.environ, {"DSD_VERSION": "dsd-9.9"}):
            self.assertEqual(version_fork(), "dsd-9.9")
        with mock.patch.dict(os.environ, {"DSD_VERSION": ""}):
            self.assertNotEqual(version_fork(), "")

    def test_misma_version_no_da_diferencias(self):
        r = comparar_par(self.a, self.a)
        self.assertEqual(r["header"]["comparison_status"], "identical_content")
        self.assertEqual(r["differences"], [])

    def test_estado_no_ok_sin_filas_de_tablas(self):
        """Sin tablas en B: absent_new, sin filas de Joan (las de metadatos sí pueden salir)."""
        b = self.tmp / "solo_readme"
        b.mkdir(exist_ok=True)
        shutil.copy(self.b / "README.md", b / "README.md")
        r = comparar_par(self.a, b)
        self.assertEqual(r["header"]["comparison_status"], "absent_new")
        self.assertIsNone(r["header"]["n_rows_b"])
        self.assertFalse({d["code"] for d in r["differences"]} & {"C221", "C222", "C223", "C421", "C422"})


class TestCli(unittest.TestCase):
    def test_cli_escribe_json_y_csv(self):
        salida = Path(tempfile.mkdtemp(prefix="unpar_cli_"))
        try:
            p = subprocess.run([I.PYTHON, "-m", "mlevol.un_par", "--a", str(FIXTURES / "version_a.zip"),
                                "--b", str(FIXTURES / "version_b.zip"), "--salida", str(salida)],
                               cwd=I.RAIZ, env=I.entorno(sin_token=True, HF_TOKEN="sin_conexion"),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            self.assertIn("4 differences", p.stdout)
            self.assertRegex(p.stdout, r"time: \d+(\.\d)? s")
            with open(salida / "differences.csv", encoding="utf-8", newline="") as f:
                filas = list(csv.reader(f))
            self.assertEqual(filas[0], COLUMNAS)
            self.assertEqual([tuple(x[:6]) for x in filas[1:]], ESPERADAS)
            todo = json.loads((salida / "differences.json").read_text(encoding="utf-8"))
            self.assertEqual(todo["header"]["n_differences"], 4)
        finally:
            shutil.rmtree(salida, ignore_errors=True)

    def test_cli_zip_peligroso_da_error_claro(self):
        tmp = Path(tempfile.mkdtemp(prefix="unpar_cli_"))
        try:
            import zipfile
            with zipfile.ZipFile(tmp / "malo.zip", "w") as z:
                z.writestr("../fuera.csv", "a\n1\n")
            p = subprocess.run([I.PYTHON, "-m", "mlevol.un_par", "--a", str(tmp / "malo.zip"),
                                "--b", str(FIXTURES / "version_b.zip"), "--salida", str(tmp / "s")],
                               cwd=I.RAIZ, env=I.entorno(sin_token=True, HF_TOKEN="sin_conexion"),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            self.assertEqual(p.returncode, 2, I.salida_de(p))
            self.assertIn("ERROR: The zip contains a path that goes outside the folder", p.stderr)
            self.assertFalse((tmp / "s").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestTraduccion(unittest.TestCase):
    """Cobertura de la capa de inglés frente al código real del motor de Joan y del agente."""

    def subtipos_joan(self):
        """Subtipos literales que aparecen en src/diffengine (detectores, transforms y columns)."""
        src = I.RAIZ / "src" / "diffengine"
        texto = "\n".join(p.read_text(encoding="utf-8") for p in
                          [*sorted((src / "detectors").glob("*.py")), src / "transforms.py", src / "columns.py"])
        pat = [r'subtype="(\w+)"', r'subtype="\w+" if [^\n]* else "(\w+)"', r'check\("(\w+)"',
               r'Mapping\("(\w+)"', r'Mapping\("\w+" if \w+ else "(\w+)"', r'removed_subtypes\[o\] = "(\w+)"',
               r'"(\w+)" if \w+ else "unexplained"', r'\(True, "(\w+)"\), \(False, "(\w+)"\)',
               r'kind = "(\w+)" if', r'else "(\w+)"\n', r'return "(\w+)"\n']
        out = set()
        for p in pat:
            for m in re.finditer(p, texto):
                out.update(g for g in m.groups() if g and not re.fullmatch(r"C\d{3}", g))    # sin códigos
        return out

    def test_cada_subtipo_de_joan_tiene_frase(self):
        conocidos = {sub for _, sub in ingles.SUBTIPOS_JOAN} | set(ingles.CON_VALOR)
        encontrados = self.subtipos_joan()
        self.assertGreaterEqual(len(encontrados), 30, sorted(encontrados))     # la búsqueda sí encuentra subtipos
        sobran = encontrados - conocidos - {"identity"}          # identity: Joan no lo emite como cambio
        self.assertEqual(sobran, set(), "subtipos del motor sin frase en ingles.SUBTIPOS_JOAN")

    def test_frases_de_joan_en_ingles_y_sin_respaldo_generico(self):
        from diffengine.output import Change
        for (cod, sub) in ingles.SUBTIPOS_JOAN:
            col = "a|b" if sub == "correlation" else "col"
            f = ingles.fila_joan(Change(cod, col, "old", sub))
            self.assertEqual(list(f), COLUMNAS)
            self.assertNotIn("engine subtype", f["detail"], (cod, sub))
            self.assertIsNone(RE_ESPANOL.search(f["detail"]), f["detail"])
        for sub in ("sorted_by:id", "duplicate_of:x", "imputed_constant:mean", "imputed_constant:value"):
            cod = {"sorted_by": "C410", "duplicate_of": "C222", "imputed_constant": "C520"}[sub.split(":")[0]]
            self.assertNotIn("engine subtype", ingles.fila_joan(Change(cod, "c", "c", sub))["detail"])
        self.assertEqual(ingles.fila_joan(Change("C410", None, None, "sorted_by:id"))["column_or_file"], "id")

    def test_nombres_de_taxonomia_json(self):
        from agente.config import TAXONOMIA
        for n in TAXONOMIA["arbol_v01"]:
            self.assertEqual(ingles.perspectiva(n["codigo"]), n["dimension"])
            self.assertIn(n["nombre"], ingles.nombre(n["codigo"]))
        self.assertEqual(ingles.nombre("C100"), "Semantics (Internal)")
        self.assertEqual({ingles.perspectiva(c) for c in ("C000", "C223", "C421", "C710")},
                         {"Related Information", "Schema", "Instances", "Storage"})

    def test_cada_elemento_que_cuenta_tiene_plantilla(self):
        """Todo elemento de taxonomia.json que puede contar sin modelo tiene una frase propia en ingles.py."""
        from agente.config import TAXONOMIA
        from mlevol.un_par.metadatos import HISTORIAL
        papeles_que_cuentan = {"externa", "interna", "declarado", "declarado_rutas", "formato", "separador",
                               "reorganizacion"}
        h = {"datos": [], "cabecera": {}}
        casos = {"formato": ["tipo", "compresion", "declarado"], "separador": [None, "declarado"],
                 "reorganizacion": ["renombrado", "resharding", "reagrupacion"], "temporal": list(ingles.TEMPORAL),
                 "split": [None]}
        for e, papel in TAXONOMIA["elementos"].items():
            if papel not in papeles_que_cuentan or e in HISTORIAL:
                continue
            for sub in casos.get(e, [None]):
                for ev in ("cabecera YAML del README: license", "x.json: claves fps"):
                    c = {"elemento": e, "subtipo": sub, "evidencia": ev, "archivo": "README.md",
                         "valor_A": "coma (,)", "valor_B": "—", "descripcion": "dominio generador"}
                    _, va, vb, detalle = ingles.detalle_agente(c, h, h)
                    with self.subTest(elemento=e, subtipo=sub, evidencia=ev):
                        self.assertNotEqual(detalle, "Difference in the metadata found by a rule.")
                        self.assertIsNone(RE_ESPANOL.search(detalle), detalle)

    def test_valores_de_las_reglas_en_ingles(self):
        v = ingles.valor_en
        self.assertEqual(v("punto y coma (;)", True), "semicolon (;)")
        self.assertEqual(v("coma (,), tabulador (\\t)", True), "comma (,), tab (\\t)")
        self.assertEqual(v("ninguno", True), "none")
        self.assertEqual(v("sí", True), "yes")
        self.assertEqual(v("años 2015–2023", True), "years 2015–2023")
        self.assertEqual(v("años 2015–2023, mensual, cada 10 minutos", True), "years 2015–2023, monthly, every 10 minutes")
        self.assertEqual(v("imagen, vídeo", True), "image, video")
        self.assertEqual(v("task_categories: —"), "task_categories: (none)")
        self.assertEqual(v("—"), "")
        self.assertEqual(v("imagen"), "imagen")                     # un valor del usuario no se toca


def _readme(lic, lang, tasks, tags, name, gated, splits, names, anio, host, autor):
    """README con cabecera YAML, una frase temporal, una URL de alojamiento y una cita BibTeX."""
    lista = lambda xs: "".join(f"- {x}\n" for x in xs)
    cfg = "".join(f"  - split: {sp}\n    path: data/{sp}.csv\n" for sp in splits)
    return (f"---\nlicense: {lic}\nlanguage:\n{lista(lang)}task_categories:\n{lista(tasks)}tags:\n{lista(tags)}"
            f"pretty_name: {name}\n" + ('extra_gated_prompt: "Agree to the terms"\n' if gated else "") +
            f"configs:\n- config_name: default\n  data_files:\n{cfg}"
            "dataset_info:\n  features:\n  - name: text\n    dtype: string\n  - name: label\n    dtype:\n"
            "      class_label:\n        names:\n" + "".join(f"          '{i}': {n}\n" for i, n in enumerate(names)) +
            f"---\n\n# Reviews\n\nShort product reviews. Data collected from 2015 to {anio}.\n\n"
            f"- homepage: https://{host}/reviews\n\n## Citation\n\n```bibtex\n@misc{{reviews,\n  author = {{{autor}}},\n"
            "  year = {2024}\n}\n```\n")


class TestReglasC000C100SinModelo(unittest.TestCase):
    """Las reglas que RULES.md dice que dan C000 o C100 sin modelo, sobre un par hecho a mano (mismos datos en A y B:
    así lo declarado, como los splits, sí cuenta)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="unpar_reglas_"))
        lados = {"A": (("mit", ["en"], ["text-classification"], ["reviews"], "Reviews", False, ["train"],
                        ["neg", "pos"], 2020, "old-host.org", "Smith, A."), "1.0.0", "Web scraping"),
                 "B": (("apache-2.0", ["en", "es"], ["text-classification", "summarization"], ["reviews", "nlp"],
                        "Product reviews", True, ["train", "test"], ["pos", "neg"], 2023, "new-host.org",
                        "Smith, A. and Jones, B."), "1.1.0", "Web scraping and surveys")}
        for lado, (args, version, rai) in lados.items():
            d = cls.tmp / lado
            (d / "data").mkdir(parents=True)
            (d / "README.md").write_text(_readme(*args), encoding="utf-8")
            (d / "croissant.json").write_text(json.dumps({"@context": {}, "@type": "Dataset", "name": "reviews",
                                                          "version": version, "rai:dataCollection": rai}),
                                              encoding="utf-8")
            (d / "data" / "train.csv").write_text("text,label\ngood,1\nbad,0\nok,1\n", encoding="utf-8")
        cls.r = comparar_par(cls.tmp / "A", cls.tmp / "B")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_codigos_y_frases(self):
        self.assertEqual(self.r["header"]["comparison_status"], "identical_content")
        obtenido = sorted((d["code"], d["column_or_file"], d["value_a"], d["value_b"], d["detail"])
                          for d in self.r["differences"])
        yaml = " (README YAML header: {}).".format
        esperado = sorted([
            ("C000", "README.md", "no", "yes", "The access conditions (gated) of the dataset changed"
                                               + yaml("extra_gated_prompt")),
            ("C000", "README.md", "", "", "The citation changed (Citation section, BibTeX entry or CITATION file)."),
            ("C000", "README.md", "task_categories: text-classification",
             "task_categories: summarization, text-classification", "The declared ML tasks changed"
                                                                     + yaml("task_categories")),
            ("C000", "README.md", "mit", "apache-2.0", "The declared licence changed" + yaml("license")),
            ("C000", "README.md", "old-host.org", "new-host.org", "The domain where the dataset is hosted changed."),
            ("C000", "README.md", "tags: reviews", "tags: nlp, reviews", "The free tags of the dataset card changed"
                                                                         + yaml("tags")),
            ("C000", "README.md", "Reviews", "Product reviews", "The name of the dataset changed" + yaml("pretty_name")),
            ("C000", "croissant.json", 'rai:dataCollection: "Web scraping"',
             'rai:dataCollection: "Web scraping and surveys"',
             "The Responsible AI fields (rai:) of the Croissant file changed (rai:dataCollection)."),
            ("C000", "croissant.json", "version: 1.0.0", "version: 1.1.0",
             "The version or dates declared in the Croissant file changed (version)."),
            ("C100", "README.md", "years 2015–2020", "years 2015–2023",
             "The data collection period mentioned in the metadata changed."),
            ("C100", "README.md", "language: eng", "language: eng, spa", "The declared languages changed"
                                                                         + yaml("language")),
            ("C100", "README.md", "", "", "The declared values (class_label) of a categorical column changed"
                                          + yaml("dataset_info")),
            ("C100", "README.md", "", "", "The splits declared in the README YAML header changed, while the data "
                                          "files did not change."),
        ])
        self.assertEqual(obtenido, esperado)
        for d in self.r["differences"]:
            self.assertIsNone(RE_ESPANOL.search(d["detail"] + " " + d["value_a"] + " " + d["value_b"]), d)

    def test_modalidad(self):
        for lado, exts in (("A", [".wav"]), ("B", [".wav", ".mp4"])):
            (self.tmp / "m" / lado).mkdir(parents=True)
            for e in exts:
                (self.tmp / "m" / lado / f"rec{e}").write_bytes(b"x" * 10)
        r = comparar_par(self.tmp / "m" / "A", self.tmp / "m" / "B")
        self.assertEqual(r["header"]["comparison_status"], "no_data")
        self.assertEqual([(d["code"], d["value_a"], d["value_b"]) for d in r["differences"]],
                         [("C100", "audio", "audio, video")])


if __name__ == "__main__":
    unittest.main()
