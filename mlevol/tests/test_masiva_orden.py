"""Descarga masiva: el orden aleatorio fijo (masiva.listar / escribir_poblacion). Sin red.

- es reproducible con la semilla y no depende del orden en que la API devuelve el listado;
- semillas distintas dan órdenes distintos; es una permutación (cada dataset una vez);
- un archivo del orden cambiado se detecta (sha256) y el listado nunca guarda una lista parcial.
"""
import random
import unittest
from pathlib import Path
from types import SimpleNamespace

import _integracion as I
import _masiva_falsa as F
from integracion import masiva


class ApiFalsa:
    def __init__(self, datasets, fallar_veces=0, fallar_tras=3):
        self.datasets, self.fallar_veces, self.fallar_tras, self.llamadas = datasets, fallar_veces, fallar_tras, 0

    def list_datasets(self, limit=None, expand=None):
        assert limit is None and expand == ["disabled", "createdAt", "downloads", "tags"]
        self.llamadas += 1
        for i, d in enumerate(self.datasets):
            if self.fallar_veces and i == self.fallar_tras:
                self.fallar_veces -= 1
                raise ConnectionError("paginación cortada")
            yield d


def es_falso(datasets, **k):
    return SimpleNamespace(api=ApiFalsa(datasets, **k), LISTING_FIELDS=["disabled", "createdAt", "downloads", "tags"],
                           listing_metadata=lambda d: {"created_at": None, "license": "mit", "downloads": 1})


def dataset(ds, disabled=False):
    return SimpleNamespace(id=ds, disabled=disabled)


class TestOrden(unittest.TestCase):
    def setUp(self):
        self.tmp = I.carpeta_corta("mlv_ord_")

    def tearDown(self):
        I.borrar(self.tmp)

    def test_reproducible_e_independiente_del_orden_de_la_api(self):
        filas = [(ds, None, None, 1) for ds in F.ids_falsos(500)]
        revueltas = list(filas)
        random.Random(7).shuffle(revueltas)
        a = masiva.escribir_poblacion(self.tmp / "a", filas, 42, "2026-12-07")
        b = masiva.escribir_poblacion(self.tmp / "b", revueltas, 42, "2026-12-07")
        self.assertEqual(a["sha256_orden"], b["sha256_orden"])
        self.assertEqual(a["sha256_lista"], b["sha256_lista"])
        c = masiva.escribir_poblacion(self.tmp / "c", filas, 43, "2026-12-07")
        self.assertNotEqual(a["sha256_orden"], c["sha256_orden"])
        orden = F.orden(self.tmp / "a", a)
        self.assertEqual(sorted(orden), sorted(ds for ds, *_ in filas))       # permutación: cada uno una vez
        self.assertNotEqual(orden, sorted(orden))
        # prefijos anidados: el de 100 es el principio del de 300, con las mismas posiciones
        p100 = masiva.filas_orden(self.tmp / "a", a, 1, 100)
        p300 = masiva.filas_orden(self.tmp / "a", a, 1, 300)
        self.assertEqual(p100, p300[:100])
        self.assertEqual([int(f["posicion"]) for f in p300], list(range(1, 301)))
        self.assertEqual([f["dataset_id"] for f in masiva.filas_orden(self.tmp / "a", a, 101, 200)],
                         orden[100:200])

    def test_quita_repetidos(self):
        filas = [("a/x", None, None, 1), ("a/y", None, None, 1), ("a/x", None, None, 1)]
        ordenadas, barajadas, rep = masiva.ordenar_y_barajar(filas, 1)
        self.assertEqual(rep, 1)
        self.assertEqual(sorted(f[0] for f in barajadas), ["a/x", "a/y"])

    def test_detecta_orden_cambiado(self):
        info = F.poblacion(self.tmp, 50)
        masiva.leer_info_orden(self.tmp)
        ruta = self.tmp / "poblacion" / info["archivo_orden"]
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        lineas[1], lineas[2] = lineas[2], lineas[1]
        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        with self.assertRaises(masiva.ErrorMasiva) as e:
            masiva.leer_info_orden(self.tmp)
        self.assertEqual(e.exception.codigo, masiva.CONFIG)

    def test_listar_reintenta_el_listado_entero_y_salta_disabled(self):
        ds = [dataset(f"o/d{i}") for i in range(10)] + [dataset("o/apagado", disabled=True)]
        es = es_falso(ds, fallar_veces=1)
        info = masiva.listar(es, self.tmp, 5, espera_s=0, registro=F.nada)
        self.assertEqual(es.api.llamadas, 2)
        self.assertEqual(info["n"], 10)
        self.assertFalse(info["prueba"])
        self.assertNotIn("o/apagado", F.orden(self.tmp, info))
        with self.assertRaises(masiva.ErrorMasiva):                           # no se rehace una lista ya hecha
            masiva.listar(es, self.tmp, 5, espera_s=0, registro=F.nada)

    def test_listar_nunca_guarda_una_lista_parcial(self):
        es = es_falso([dataset(f"o/d{i}") for i in range(10)], fallar_veces=5)
        with self.assertRaises(masiva.ErrorMasiva):
            masiva.listar(es, self.tmp, 5, intentos=2, espera_s=0, registro=F.nada)
        self.assertFalse((self.tmp / "poblacion" / "orden.json").exists())

    def test_max_listado_marca_prueba(self):
        info = masiva.listar(es_falso([dataset(f"o/d{i}") for i in range(10)]), self.tmp, 5, max_listado=4,
                             registro=F.nada)
        self.assertEqual(info["n"], 4)
        self.assertTrue(info["prueba"])
        self.assertTrue(Path(self.tmp / "poblacion" / info["archivo_lista"]).exists())


if __name__ == "__main__":
    unittest.main()
