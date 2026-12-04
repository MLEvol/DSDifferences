"""Informe común con CSV sintéticos: con las columnas nuevas de develop y sin ellas (una ejecución antigua)."""
import unittest

import _integracion as I  # noqa: F401  (sys.path)
from integracion import informe

PARES = [{"par": "J0001", "repo": "o/d", "version_a": "a" * 40, "version_b": "b" * 40, "etiqueta_a": "v1",
          "etiqueta_b": "v2", "origen": "tag", "horas_entre": "30.0"},
         {"par": "J0002", "repo": "o/d", "version_a": "b" * 40, "version_b": "c" * 40}]
CLASIF = [{"dataset_id": "o/d", "version_from": "a" * 40, "version_to": "b" * 40, "code": c} for c in
          ("C421", "C221", "C421")]
RESULTADO = {"cambios_c100": [
    {"codigo": "C000", "nodo": "License", "interes": "sí"},
    {"codigo": "C710", "nodo": "Storage › Fragmentation (C700) › Horizontal (C710)", "interes": "sí"},
    {"codigo": "C100", "nodo": "Related Information › Internal (C100) › split declarado", "interes": "no (derivada, P2)"},
    {"codigo": "—", "nodo": "no cuenta › tamano_real", "interes": "no (derivada, P2: refleja otro cambio)"}]}


def status(nuevas):
    r = [{"dataset_id": "o/d", "version_from": "a" * 40, "version_to": "b" * 40, "status": "ok", "n_codes": "2",
          "format_from": "json", "format_to": "json", "n_files_from": "3", "n_files_to": "3",
          "size_bytes": "100"},
         {"dataset_id": "o/d", "version_from": "b" * 40, "version_to": "c" * 40, "status": "identical_content",
          "n_codes": "0"}]
    if nuevas:
        r[0].update(n_rows_from="10", n_rows_to="12", n_columns_from="3", n_columns_to="4",
                    n_files_dropped_from="1", n_files_dropped_to="0")
    return r


def versiones(nuevas):
    filas = [{"dataset_id": "o/d", "commit_sha": s * 40, "version_order": str(i), "approx_size_bytes": "500"}
             for i, s in enumerate("abc", 1)]
    if nuevas:
        for f in filas:
            f.update(data_size_bytes="400", metadata_size_bytes="100", n_data_files="3", n_metadata_files="1")
    return filas


class TestInforme(unittest.TestCase):
    def filas(self, nuevas):
        muestreo = [{"dataset_id": "o/d", "created_at": "2024-01-01T00:00:00", "license": "mit", "downloads": "7"}] \
            if nuevas else []
        return informe.filas_informe(PARES, status(nuevas), CLASIF, versiones(nuevas), muestreo,
                                     {"J0001": RESULTADO}, {"J0001": {"estado": "ok", "intentos": 0}},
                                     {"o/d": {"criterio_codigo": "B", "criterio_umbral": ""}},
                                     {"pares": {"J0001": {"estado_descarga": "completa"}}},
                                     {"J0001": (3, 3), "J0002": (0, 0)})

    def test_columnas_de_develop(self):
        f1, f2 = self.filas(True)
        self.assertEqual(f1["codigos_joan"], "C221;C421")
        self.assertEqual((f1["n_rows_from"], f1["n_rows_to"], f1["n_columns_from"], f1["n_columns_to"]),
                         ("10", "12", "3", "4"))
        self.assertEqual((f1["data_size_bytes_from"], f1["metadata_size_bytes_to"], f1["n_data_files_to"]),
                         ("400", "100", "3"))
        self.assertEqual((f1["created_at"], f1["license"], f1["downloads"]), ("2024-01-01T00:00:00", "mit", "7"))
        self.assertEqual((f1["criterio_codigo"], f1["criterio_umbral"]), ("B", ""))
        self.assertEqual(f1["codigos_agente"], "C000;C710")             # solo lo que cuenta (interés "sí")
        self.assertEqual(f1["codigos_agente_todos"], "C000;C100;C710")  # también lo que no cuenta, sin la marca "—"
        self.assertEqual(f1["n_cambios_agente"], 2)
        self.assertEqual(f1["estado_descarga"], "completa")
        self.assertIn("lista de registros", f1["aviso_json"])          # Joan descartó 1 archivo y hay .json
        self.assertEqual(f2["estado_joan"], "identical_content")
        self.assertEqual(f2["estado_agente"], "sin_analizar")
        self.assertEqual(f2["aviso_json"], "")

    def test_ejecucion_antigua_sin_columnas_nuevas(self):
        f1, _ = self.filas(False)
        for c in ("n_rows_from", "n_columns_to", "n_files_dropped_from", "data_size_bytes_from", "created_at",
                  "license"):
            self.assertEqual(f1[c], "", c)
        self.assertEqual(f1["approx_size_bytes_from"], "500")
        self.assertEqual(f1["estado_joan"], "ok")
        self.assertEqual(f1["aviso_json"], "")                          # sin n_files_dropped no se avisa

    def test_todas_las_columnas_y_archivos(self):
        carpeta = I.carpeta_corta()
        try:
            filas = self.filas(True)
            self.assertEqual(set(filas[0]), set(informe.CAMPOS))
            informe.escribir(carpeta, filas, {"C221": "Afegir columna", "C421": "Afegir fila"})
            md = (carpeta / "informe_comun.md").read_text(encoding="utf-8")
            self.assertIn("**C221** (Joan): Afegir columna", md)
            self.assertIn("**C710** (agente): Horizontal", md)
            self.assertIn("**C421** (Joan): Afegir fila — v0.1: Extra row", md)
            self.assertEqual(len(I.leer_csv(carpeta / "informe_comun.csv")), 2)
        finally:
            I.borrar(carpeta)


if __name__ == "__main__":
    unittest.main()
