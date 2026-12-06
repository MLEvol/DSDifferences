"""Decisión T-47 de Joan (upstream/main, 7ac3513): los .json/.jsonl que la Fase 0 vio que son documentos no son del
dataset. Las fases siguientes los leen de la columna json_documents de eligibility_report.csv, junto a versions.csv.

Se comprueba que las copias ligeras (integracion/reglas_joan.py) dan lo mismo que Joan con y sin la columna, y que
sin el informe o sin la columna todo sigue como antes (sin error, con un aviso).
"""
import csv
import os
import random
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace

import _integracion as I

os.environ.setdefault("HF_TOKEN", "ci-dummy-token")      # importar eligibility_scan sin token termina el proceso
from integracion import descarga  # noqa: E402
from integracion import reglas_joan as rj  # noqa: E402
from integracion import rutas  # noqa: E402

rutas.preparar_sys_path(joan=True)
import eligibility_scan as es  # noqa: E402
from diffengine import datafiles, pairs  # noqa: E402

RUTAS = ["data/train-0.json", "data/train-1.json", "data/train-10.json", "a.json", "b.jsonl", "c.csv",
         "docs/conf-2024.json", "docs/conf-2025.json", "x.parquet", "meta/info.jsonl", "README.md"]
DOCUMENTOS = [frozenset(), frozenset({"data/train-#.json"}), frozenset({"a.json", "b.jsonl"}),
              frozenset({"docs/conf-#.json", "no/existe.json"})]


def escribir_informe(ruta, filas, con_columna=True):
    campos = ["dataset_id", "eligible", "eligibility_reason"] + (["json_documents"] if con_columna else [])
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


FILAS = [{"dataset_id": "o/a", "eligible": "True", "eligibility_reason": "Criteri A", "json_documents": "a.json"},
         {"dataset_id": "o/b", "eligible": "True", "eligibility_reason": "Criteri B",
          "json_documents": "data/train-#.json;docs/conf-#.json"},
         {"dataset_id": "o/c", "eligible": "False", "eligibility_reason": "", "json_documents": ""}]


class TestCopiasConDocumentos(unittest.TestCase):
    def test_dataset_files_con_documentos(self):
        rnd = random.Random(7)
        for _ in range(200):
            paths = rnd.sample(RUTAS, rnd.randint(0, len(RUTAS)))
            for docs in DOCUMENTOS:
                j = datafiles.dataset_files(paths, datafiles.DEFAULT_CONFIG.formats, docs)
                self.assertEqual((j.files, j.formats),
                                 rj.dataset_files(paths, datafiles.DEFAULT_CONFIG.formats, docs), (paths, docs))

    def test_estado_inicial_con_documentos(self):
        """Un par cuyo único cambio está en un documento JSON: Joan (con documents=) y la copia dan lo mismo."""
        va = [{"path": "c.csv", "size": 10, "blob_id": "x", "lfs_sha256": None},
              {"path": "a.json", "size": 5, "blob_id": "d1", "lfs_sha256": None}]
        vb = [dict(va[0]), {"path": "a.json", "size": 6, "blob_id": "d2", "lfs_sha256": None}]
        for docs in (frozenset(), frozenset({"a.json"})):
            def revision(entradas, rev):
                objs = [SimpleNamespace(path=e["path"], size=e["size"], blob_id=e["blob_id"], lfs=None)
                        for e in entradas]
                orig = pairs.list_repo_tree
                pairs.list_repo_tree = lambda *a, **k: objs
                try:
                    return pairs.list_revision("o/a", rev, None, documents=docs)
                finally:
                    pairs.list_repo_tree = orig
            old, new = revision(va, "a"), revision(vb, "b")
            c = pairs.pair_datasets(old, new)
            estado, fa, fb, size = rj.estado_inicial(va, vb, pairs.DEFAULT_CONFIG.formats,
                                                     pairs.DEFAULT_CONFIG.max_dataset_bytes, docs)
            self.assertEqual((estado, fa, fb, size), (c.status, old.data.files, new.data.files, c.size_bytes))
        self.assertEqual(estado, "identical_content")       # con el documento fuera, el dataset no cambia


class TestInformeDeElegibilidad(unittest.TestCase):
    def setUp(self):
        self.dir = I.carpeta_corta("mlv_doc_")
        self.avisos = []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_con_columna_igual_que_joan(self):
        escribir_informe(self.dir / "eligibility_report.csv", FILAS)
        copia = rj.documentos_del_informe(self.dir / "eligibility_report.csv", self.avisos.append)
        self.assertEqual(copia, es.report_documents(str(self.dir)))
        self.assertEqual(copia, {"o/a": frozenset({"a.json"}),
                                 "o/b": frozenset({"data/train-#.json", "docs/conf-#.json"})})
        self.assertEqual(self.avisos, [])

    def test_sin_columna_como_antes_con_aviso(self):
        escribir_informe(self.dir / "eligibility_report.csv", FILAS, con_columna=False)
        self.assertEqual(rj.documentos_del_informe(self.dir / "eligibility_report.csv", self.avisos.append), {})
        self.assertEqual(es.report_documents(str(self.dir)), {})
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("json_documents", self.avisos[0])

    def test_sin_informe_como_antes_con_aviso(self):
        self.assertEqual(rj.documentos_del_informe(self.dir / "eligibility_report.csv", self.avisos.append), {})
        self.assertEqual(es.report_documents(str(self.dir)), {})
        self.assertEqual(len(self.avisos), 1)

    def test_preparar_pares_copia_el_informe_junto_a_versions(self):
        """Con --versiones (o una medición del kit), el informe de la Fase 0 va a <salida>/, donde lo lee Joan."""
        fase0 = self.dir / "joan" / "run_1"
        fase0.mkdir(parents=True)
        shutil.copyfile(I.VERSIONS_PRUEBA_SEP, fase0 / "versions.csv")
        escribir_informe(fase0 / "eligibility_report.csv", FILAS)
        salida = self.dir / "salida"
        salida.mkdir()
        descarga.preparar_pares(salida, versiones_csv=fase0 / "versions.csv")
        self.assertTrue((salida / "eligibility_report.csv").exists())
        self.assertEqual(es.report_documents(str(salida)), es.report_documents(str(fase0)))

    def test_preparar_pares_sin_informe_no_falla(self):
        salida = self.dir / "salida"
        salida.mkdir()
        pares = descarga.preparar_pares(salida, versiones_csv=Path(I.VERSIONS_PRUEBA_SEP))
        self.assertEqual(len(pares), 4)
        self.assertFalse((salida / "eligibility_report.csv").exists())


if __name__ == "__main__":
    unittest.main()
