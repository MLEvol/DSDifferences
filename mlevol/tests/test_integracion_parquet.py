"""integracion/parquet_ligero.py (sin pyarrow) da las mismas columnas que lee el agente con pyarrow.read_schema."""
import io
import unittest
import zipfile

import _integracion as I
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from integracion.parquet_ligero import ParquetIlegible, columnas_parquet


def como_agente(datos):
    return [n for n in pq.read_schema(io.BytesIO(datos)).names if not n.startswith("__index_level_")]


def parquet(tabla, **k):
    b = io.BytesIO()
    pq.write_table(tabla, b, **k)
    return b.getvalue()


class TestParquetLigero(unittest.TestCase):
    def comprobar(self, datos):
        self.assertEqual(columnas_parquet(io.BytesIO(datos)), como_agente(datos))

    def test_tablas_sinteticas(self):
        casos = [
            pa.table({"a": [1, 2], "b": ["x", "y"]}),
            pa.table({"s": pa.array([{"x": 1, "y": {"z": "a"}}]), "l": pa.array([[1, 2]]),
                      "m": pa.array([[("k", 1)]], type=pa.map_(pa.string(), pa.int64())), "fin": [True]}),
            pa.table({f"col_{i}": [i] for i in range(40)}),                  # más de 15 elementos en la lista
            pa.table({"ñandú é": ["á"], "日本": [1.5], "": [0]}),
            pa.table({"d": pa.array(["a", "b", "a"]).dictionary_encode(), "t": pa.array([1, 2, 3], pa.int8())}),
            pa.table({"vacía": pa.array([], pa.string())}),
            pa.Table.from_pandas(pd.DataFrame({"x": [1, 2]}, index=pd.Index([5, 6], name=None))),   # __index_level_0__
            pa.Table.from_pandas(pd.DataFrame({"x": [1]}, index=pd.MultiIndex.from_tuples([(1, 2)]))),
        ]
        for t in casos:
            for k in ({}, {"compression": "zstd"}, {"version": "1.0"}, {"row_group_size": 1},
                      {"use_dictionary": False, "write_statistics": False}):
                with self.subTest(columnas=t.column_names, opciones=k):
                    self.comprobar(parquet(t, **k))

    def test_archivos_reales_de_la_fixture(self):
        n = 0
        with zipfile.ZipFile(I.ZIP_PRUEBA_SEP) as z:
            for nombre in z.namelist():
                if nombre.endswith(".parquet"):
                    self.comprobar(z.read(nombre))
                    n += 1
        self.assertGreater(n, 0)

    def test_ilegible(self):
        for datos in (b"", b"no es parquet", b"PAR1" + b"\x00" * 3 + b"PAR1", b"x" * 100 + b"\xff\xff\xff\x7fPAR1"):
            with self.assertRaises(ParquetIlegible):
                columnas_parquet(io.BytesIO(datos))

    def test_solo_lee_el_final(self):
        """Un archivo grande del que solo se tienen el principio y el final (lo que lee la descarga)."""
        datos = parquet(pa.table({"a": list(range(50000)), "b": ["x" * 20] * 50000}))
        leidos = []

        class Vigilado(io.BytesIO):
            def read(self, n=-1):
                leidos.append(n)
                return super().read(n)
        self.assertEqual(columnas_parquet(Vigilado(datos)), ["a", "b"])
        self.assertLess(sum(leidos), len(datos) // 10)


if __name__ == "__main__":
    unittest.main()
