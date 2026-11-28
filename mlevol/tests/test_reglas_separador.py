"""Separador de campos decidido por la cabecera (caso N08, 21-nov)."""

import csv
import unittest

from _ayuda import FIXTURES, hechos

from agente.recoleccion.metadatos import detectar_separador
from agente.reglas.inventario import cambios_inventario


def leer(nombre):
    return (FIXTURES / "separador_n08" / nombre).read_text(encoding="utf-8")


class TestSeparadorPorCabecera(unittest.TestCase):
    def test_el_fixture_reproduce_n08(self):
        """Sin mirar la cabecera, csv.Sniffer elige la coma en estos TSV (lo que pasaba en N08)."""
        for nombre in ("A_in_the_wild.tsv", "B_in_the_wild.tsv"):
            lineas = [l for l in leer(nombre).splitlines() if l.strip()][:-1]
            self.assertEqual(csv.Sniffer().sniff("\n".join(lineas), delimiters=",;\t|").delimiter, ",", nombre)

    def test_tsv_con_comas_en_el_texto_es_tabulador(self):
        """N08: los textos llevan comas; la cabecera solo tiene tabuladores."""
        for nombre in ("A_in_the_wild.tsv", "B_in_the_wild.tsv"):
            self.assertEqual(detectar_separador(leer(nombre), ".tsv"), "\t", nombre)
            self.assertEqual(detectar_separador(leer(nombre)), "\t", nombre + " (sin extensión)")

    def test_n08_sin_cambio_falso_de_field_delimiter(self):
        seps = {r: detectar_separador(leer(n), ".tsv") for r, n in (("in_the_wild.tsv", "A_in_the_wild.tsv"),)}
        seps_b = {"in_the_wild.tsv": detectar_separador(leer("B_in_the_wild.tsv"), ".tsv")}
        cambios, _ = cambios_inventario(hechos(separadores=seps), hechos(separadores=seps_b))
        self.assertEqual([c for c in cambios if c["elemento"] == "separador"], [])

    def test_cambio_real_de_separador_si_se_detecta(self):
        sa = {"data/t.csv": detectar_separador(leer("coma.csv"), ".csv")}
        sb = {"data/t.csv": detectar_separador(leer("punto_y_coma.csv"), ".csv")}
        self.assertEqual((sa["data/t.csv"], sb["data/t.csv"]), (",", ";"))
        cambios, _ = cambios_inventario(hechos(separadores=sa), hechos(separadores=sb))
        sep = [c for c in cambios if c["elemento"] == "separador"]
        self.assertEqual(len(sep), 1)
        self.assertEqual((sep[0]["valor_A"], sep[0]["valor_B"]), ("coma (,)", "punto y coma (;)"))


if __name__ == "__main__":
    unittest.main()
