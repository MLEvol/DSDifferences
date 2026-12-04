"""(4-dic) Exportador al formato de la herramienta de Joan: change_classification.csv (todo junto),
change_classification_mlevol.csv (solo lo nuestro) y change_evidence.csv (evidencia)."""
import csv
import unittest

import _integracion as I

from integracion import formato_joan as F

PARES = [{"par": "J1", "repo": "o/d", "version_a": "a" * 40, "version_b": "b" * 40},
         {"par": "J2", "repo": "o/e", "version_a": "c" * 40, "version_b": "d" * 40},
         {"par": "J3", "repo": "o/f", "version_a": "e" * 40, "version_b": "f" * 40}]


def cambio(codigo, interes="sí", elemento="licencia", **kw):
    return dict({"codigo": codigo, "interes": interes, "elemento": elemento, "descripcion": f"cambio {codigo}",
                 "evidencia": "license: mit\nlínea 2", "archivo": "README.md", "origen": "regla"}, **kw)


RESULTADOS = {
    "J1": {"cambios_c100": [cambio("C000"), cambio("C000", elemento="commits"), cambio("C710", elemento="reorganizacion"),
                            cambio("C000/C100", "sí (sin decidir entre C000 y C100: sin modelo)",
                                   elemento="otros_metadatos"),
                            cambio("—", "no (derivada, P2: refleja otro cambio)", elemento="tamano_real")]},
    "J2": {"cambios_c100": [cambio("C100", elemento="split", declarado="sí"), cambio("C100", elemento="idioma")]},
}
JOAN = [{"dataset_id": "o/e", "version_from": "c" * 40, "version_to": "d" * 40, "code": "C421",
         "description": "Afegir fila"},
        {"dataset_id": "o/d", "version_from": "a" * 40, "version_to": "b" * 40, "code": "C221",
         "description": "Afegir columna"},
        {"dataset_id": "o/d", "version_from": "a" * 40, "version_to": "b" * 40, "code": "C221",
         "description": "Afegir columna"}]


class TestFormatoJoan(unittest.TestCase):
    def test_solo_lo_nuestro(self):
        filas = F.filas_mlevol(PARES, RESULTADOS, JOAN)
        self.assertEqual([(f["dataset_id"], f["code"], f["description"]) for f in filas], [
            ("o/d", "C000", "Context (External)"), ("o/d", "C710", "Horizontal"),
            ("o/e", "C100", "Semantics (Internal)")])
        for f in filas:
            self.assertEqual(list(f), F.CLASSIFICATION_COLUMNS)

    def test_declarado_con_filas_de_joan_no_cuenta(self):
        """J2: el split declarado es C100 para el agente, pero Joan da C421 en el par: derivado (P2). Queda el idioma."""
        self.assertEqual(F.codigos_que_cuentan(RESULTADOS["J2"], {"C421"}), ["C100"])
        self.assertEqual(F.codigos_que_cuentan({"cambios_c100": RESULTADOS["J2"]["cambios_c100"][:1]}, {"C421"}), [])
        self.assertEqual(F.codigos_que_cuentan({"cambios_c100": RESULTADOS["J2"]["cambios_c100"][:1]}, {"C221"}),
                         ["C100"])
        ev = [f for f in F.filas_evidencia(PARES, RESULTADOS, JOAN) if f["elemento"] == "split"][0]
        self.assertEqual(ev["code"], "—")
        self.assertIn("C421", ev["interes"])

    def test_todo_junto_sin_duplicados(self):
        juntas = F.filas_juntas(JOAN, F.filas_mlevol(PARES, RESULTADOS, JOAN))
        self.assertEqual([(f["dataset_id"], f["code"]) for f in juntas], [
            ("o/d", "C000"), ("o/d", "C221"), ("o/d", "C710"), ("o/e", "C100"), ("o/e", "C421")])
        self.assertEqual(juntas[1]["description"], "Afegir columna")          # la de Joan, tal cual

    def test_evidencia(self):
        ev = F.filas_evidencia(PARES, RESULTADOS, JOAN)
        self.assertEqual(len(ev), 7)
        self.assertIn("C000/C100", [f["code"] for f in ev])                   # sin decidir: solo en evidencia
        self.assertIn("—", [f["code"] for f in ev])                           # lo que no cuenta, con su motivo
        self.assertEqual(ev[0]["evidence"], "license: mit línea 2")           # una línea por fila
        for f in ev:
            self.assertEqual(list(f), F.EVIDENCE_COLUMNS)

    def test_escribe_los_tres_archivos(self):
        carpeta = I.carpeta_corta()
        try:
            rutas = F.escribir(carpeta / "formato_joan", PARES, RESULTADOS, JOAN)
            self.assertEqual(sorted(rutas), ["change_classification.csv", "change_classification_mlevol.csv",
                                             "change_evidence.csv"])
            with open(rutas["change_classification.csv"], encoding="utf-8", newline="") as f:
                filas = list(csv.reader(f))
            self.assertEqual(filas[0], F.CLASSIFICATION_COLUMNS)
            self.assertEqual(len(filas), 6)
            self.assertFalse(rutas["change_evidence.csv"].read_bytes().startswith(b"\xef\xbb\xbf"))   # sin BOM, como Joan
            F.escribir(carpeta / "bom", PARES, RESULTADOS, JOAN, bom=True)
            self.assertTrue((carpeta / "bom" / "change_evidence.csv").read_bytes().startswith(b"\xef\xbb\xbf"))
        finally:
            I.borrar(carpeta)


class TestEnLaEjecucion(unittest.TestCase):
    """`python -m mlevol --sin-conexion` sobre prueba_sep escribe los tres archivos en SU carpeta de salida."""

    def test_prueba_sep(self):
        carpeta = I.carpeta_corta()
        try:
            salida = I.extraer_prueba_sep(carpeta / "s")
            p = I.mlevol("--sin-conexion", "--salida", salida, "--backend", "ninguno", env=I.entorno(sin_token=True))
            self.assertEqual(p.returncode, 0, I.salida_de(p))
            d = salida / "formato_joan_sin_conexion"
            juntas = I.leer_csv(d / "change_classification.csv")
            nuestras = I.leer_csv(d / "change_classification_mlevol.csv")
            evidencia = I.leer_csv(d / "change_evidence.csv")
            joan = I.leer_csv(next((salida / "joan").glob("run_*/change_classification.csv")))
            clave = lambda f: (f["dataset_id"], f["version_from"], f["version_to"], f["code"])   # noqa: E731
            self.assertEqual({clave(f) for f in juntas}, {clave(f) for f in joan} | {clave(f) for f in nuestras})
            self.assertTrue({f["code"] for f in nuestras} <= {"C000", "C100", "C610", "C621", "C622", "C710"})
            self.assertIn("C000/C100", {f["code"] for f in evidencia})
            self.assertNotIn("C000/C100", {f["code"] for f in juntas})
            # informe común y formato de Joan dicen lo mismo (sin "C000/C100", que no es un código)
            for f in I.leer_csv(salida / "informe_comun_sin_conexion.csv"):
                del_par = {x["code"] for x in nuestras if x["dataset_id"] == f["dataset_id"]
                           and x["version_from"] == f["version_from"] and x["version_to"] == f["version_to"]}
                self.assertEqual(del_par, set(f["codigos_agente"].split(";")) - {"C000/C100", ""}, f["par"])
        finally:
            I.borrar(carpeta)


if __name__ == "__main__":
    unittest.main()
