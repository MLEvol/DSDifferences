"""Métrica "Grupo C reconocido" (23-nov): cuenta también lo que ve la regla de fragmentación.

tablas_vistas_por_fragmentacion lee las notas de texto del resumen de fragmentación. Si cambia su redacción
en agente/reglas/fragmentacion.py, este test avisa.
"""

import unittest

import _ayuda  # noqa: F401  (pone la raíz en sys.path)

from agente.evaluacion.evaluar import tablas_vistas_por_fragmentacion


def resultado(frag, cambios=()):
    return {"fragmentacion": frag, "cambios_c100": list(cambios)}


class TestGrupoC(unittest.TestCase):
    def test_tabla_solo_en_b_con_otras_columnas(self):
        """P01, P07, P11: tablas nuevas con otras columnas (C720 en la v0.1: no salen) cuentan como vistas."""
        r = resultado({"A": [], "B": [], "vertical": [
            "versión B: 12 tablas con columnas distintas (fragmentación vertical o tablas distintas: no se unen y no sale)",
            "tabla solo en B (1 archivo, p. ej. judge_audit_200.parquet): otras columnas, no sale"], "nuevas": []})
        self.assertEqual(tablas_vistas_por_fragmentacion(r),
                         ["tabla solo en B (1 archivo, p. ej. judge_audit_200.parquet): otras columnas, no sale"])

    def test_p09_tablas_ignoradas_en_una_sola_version(self):
        """P09: subconjuntos de "overall" que se quitan en B o se añaden en B (sus filas están en overall)."""
        nota = "{}: 100% de sus filas están en benchmark_dataset_overall -> se ignora (el más pequeño)"
        r = resultado({"A": [nota.format("puzzles"), nota.format("truth"), nota.format("comun")],
                       "B": [nota.format("cyber_operations"), nota.format("comun")], "vertical": [], "nuevas": []})
        self.assertEqual(tablas_vistas_por_fragmentacion(r), [
            "vista por la fragmentación; se ignora por filas repetidas (diagrama MultiFile): "
            "2 tablas solo en A, 1 tabla solo en B (sus filas están en benchmark_dataset_overall)"])

    def test_filas_nuevas_y_sin_tabulares(self):
        """FRAGMENTOS (misma tabla con archivos añadidos: filas nuevas) y N05 (sin tabulares en A)."""
        r = resultado({"A": [], "B": [], "vertical": [], "nuevas": ["tabla solo en B (2 archivos, …): filas nuevas (C421)"]},
                      [{"elemento": "fragmentos", "descripcion": "Misma tabla con archivos añadidos o quitados"}])
        self.assertEqual(len(tablas_vistas_por_fragmentacion(r)), 2)

    def test_sin_cambios_de_tablas(self):
        """Una tabla ignorada en las dos versiones (está en A y en B) no es una tabla nueva ni eliminada."""
        nota = "comun: 100% de sus filas están en overall -> se ignora (el más pequeño)"
        self.assertEqual(tablas_vistas_por_fragmentacion(resultado({"A": [nota], "B": [nota], "vertical": []})), [])


if __name__ == "__main__":
    unittest.main()
