"""Las copias ligeras de integracion/reglas_joan.py dan lo mismo que las funciones de Joan.

Solo importa módulos de Joan (no los cambia): se puede ejecutar en la misma sesión que las pruebas de Joan.
"""
import os
import random
import unittest
from types import SimpleNamespace

import _integracion as I

os.environ.setdefault("HF_TOKEN", "ci-dummy-token")      # importar eligibility_scan sin token termina el proceso
from integracion import reglas_joan as rj  # noqa: E402
from integracion import rutas  # noqa: E402

rutas.preparar_sys_path(joan=True)
import pandas as pd  # noqa: E402
import eligibility_scan as es  # noqa: E402
from diffengine import datafiles, pairs  # noqa: E402

RUTAS = ["data/train-00010-of-00020.parquet", "data/train-2.csv", "data/train-10.csv", "meta/episodes.jsonl",
         "info.json", "README.md", "x/stats.json", "y/Z.JSON", ".github/w.csv", "t.tsv", "d.jsonl", "a.json",
         "dataset_info.json", "meta_data/m.csv", "docs/x.pdf", "img/1.png", "s/state.json", "c/changelog.json",
         "b.Parquet", "nested/dir/file_1.csv", "nested/dir/file_10.csv", "nested/dir/file_9.csv"]
FORMATOS = [("csv", "tsv", "parquet", "jsonl", "json"), ("json", "csv"), ("parquet",), ("jsonl", "json")]


class TestCopiasLigeras(unittest.TestCase):
    def test_dataset_files(self):
        rnd = random.Random(1)
        for _ in range(200):
            paths = rnd.sample(RUTAS, rnd.randint(0, len(RUTAS)))
            for f in FORMATOS:
                j = datafiles.dataset_files(paths, f)
                self.assertEqual((j.files, j.formats), rj.dataset_files(paths, f), (paths, f))

    def test_estado_inicial(self):
        rnd = random.Random(2)
        tab = ["a.csv", "b.csv", "c.parquet", "d.json", "README.md", "meta/x.csv"]
        cfg = pairs.DEFAULT_CONFIG
        for _ in range(300):
            def arbol():
                return [{"path": p, "size": rnd.choice([10, 10 ** 6, 400 * 1024 ** 2]),
                         "blob_id": rnd.choice(["x", "y"]), "lfs_sha256": rnd.choice([None, None, "L1", "L2"])}
                        for p in rnd.sample(tab, rnd.randint(0, len(tab)))]
            va, vb = arbol(), arbol()
            if rnd.random() < 0.3:
                vb = [dict(e) for e in va]                    # mismo contenido: identical_content

            def revision(entradas, rev):
                objs = [SimpleNamespace(path=e["path"], size=e["size"], blob_id=e["blob_id"],
                                        lfs=SimpleNamespace(sha256=e["lfs_sha256"]) if e["lfs_sha256"] else None)
                        for e in entradas]
                orig = pairs.list_repo_tree
                pairs.list_repo_tree = lambda *a, **k: objs
                try:
                    return pairs.list_revision("o/d", rev, None)
                finally:
                    pairs.list_repo_tree = orig
            old, new = revision(va, "a"), revision(vb, "b")
            c = pairs.pair_datasets(old, new)
            esperado = c.status
            if esperado == "pending" and c.size_bytes > cfg.max_dataset_bytes:
                esperado = "too_large"
            estado, fa, fb, size = rj.estado_inicial(va, vb, cfg.formats, cfg.max_dataset_bytes)
            self.assertEqual(estado, esperado, (va, vb))
            self.assertEqual((fa, fb, size), (old.data.files, new.data.files, c.size_bytes))

    def test_pares_de_versiones(self):
        rnd = random.Random(3)
        for _ in range(100):
            filas = []
            for ds in rnd.sample(["a/1", "b/2", "c/3"], rnd.randint(1, 3)):
                ordenes = rnd.sample(range(1, 9), rnd.randint(1, 6))
                for o in ordenes:
                    filas.append({"dataset_id": ds, "version_order": str(o),
                                  "commit_sha": rnd.choice(["s1", "s2", "s3", "s4", ""])})
            df = pd.DataFrame(filas)
            df["version_order"] = df["version_order"].astype(int)
            df["commit_sha"] = df["commit_sha"].replace("", None)
            joan = [(ds, a, b) for ds, g in df.groupby("dataset_id", sort=False) for a, b in es.version_pairs(g)]
            copia = [(ds, a["commit_sha"], b["commit_sha"]) for ds, a, b in rj.pares_de_versiones(filas)]
            self.assertEqual(joan, copia, filas)

    def test_pares_de_joan_y_ligeros_coinciden_en_prueba_sep(self):
        """Los pares de la descarga ligera (servidor de descarga) y los de la máquina completa (es.version_pairs) son los mismos,
        con los mismos nombres J0001…"""
        from integracion import comun, joan
        J = SimpleNamespace(es=es)
        de_joan = joan.pares_de_joan(J.es, I.VERSIONS_PRUEBA_SEP)
        ligeros = comun.pares_desde_versiones(rj.pares_de_versiones(comun.leer_csv(I.VERSIONS_PRUEBA_SEP)))
        self.assertEqual([(q["par"], q["repo"], q["version_a"], q["version_b"]) for q in de_joan],
                         [(q["par"], q["repo"], q["version_a"], q["version_b"]) for q in ligeros])
        self.assertEqual(len(de_joan), 4)


if __name__ == "__main__":
    unittest.main()
