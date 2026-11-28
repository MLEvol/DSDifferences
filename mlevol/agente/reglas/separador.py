"""Field delimiter (18-nov): separador declarado en el texto y separador decimal."""

import re

from agente.recoleccion.hechos_version import lineas_cambiadas
from agente.recoleccion.metadatos import nombre_sep
from agente.util import _txt


# --------------------------------------------------------------------------------
# Esquema de Alberto del 18-nov: "Dataset metadata (C000)"
# --------------------------------------------------------------------------------
# Separador de campos declarado en el texto y separador decimal (18-nov)
CANON_SEP = {"\\t": "\t", "\t": "\t", "tab": "\t", "tabs": "\t", "tabulador": "\t", "tabuladores": "\t",
             ",": ",", "comma": ",", "commas": ",", "coma": ",", "comas": ",",
             ";": ";", "semicolon": ";", "semicolons": ";", "punto y coma": ";",
             "|": "|", "pipe": "|", "pipes": "|", "barra": "|", "barras": "|"}
PATRONES_SEP_DECL = [
    r"\b(?:delimiter|separator|sep|delimitador|separador)\b['\"]?\s*[=:]\s*['\"]?(\\t|\t|,|;|\||tab\b|comma\b|semicolon\b|pipe\b)",
    r"\b(comma|semicolon|tab|pipe)[- ](?:separated|delimited)\b",
    r"\b(?:separated|delimited)\s+by\s+(?:a\s+)?(commas?|semicolons?|tabs?|pipes?)\b",
    r"\bseparad[oa]s?\s+(?:por|con)\s+(comas?|punto y coma|tabuladores?|barras?)\b",
]


def separadores_declarados(lineas_por_archivo):
    """{separador: (archivo, línea)} de frases como "semicolon-separated", "sep=';'" o "separado por comas"."""
    out = {}
    for ruta, lineas in lineas_por_archivo.items():
        for l in lineas:
            for pat in PATRONES_SEP_DECL:
                for m in re.finditer(pat, l, re.I):
                    d = CANON_SEP.get(m.group(1).lower())
                    if d:
                        out.setdefault(d, (ruta, l.strip()))
    return out


def regla_separador_extra(par, hA, hB):
    """Field delimiter, además de lo que mide el inventario:
    - separador declarado en el texto que cambia ("comma-separated" → "semicolon-separated");
    - separador decimal de los números (3.14 → 3,14), medido en las primeras líneas de los CSV/TSV."""
    salida = []
    quitadas, anadidas = lineas_cambiadas(par, hA, hB)
    da, db = separadores_declarados(quitadas), separadores_declarados(anadidas)
    if da and db and set(da) != set(db):
        dif = sorted(set(db) - set(da)) or sorted(set(da) - set(db))
        ruta, linea = db.get(dif[0]) or da[dif[0]]
        salida.append({"elemento": "separador", "subtipo": "declarado",
                       "descripcion": "Cambia el separador de campos que declaran los metadatos",
                       "valor_A": ", ".join(nombre_sep(x) for x in sorted(da)),
                       "valor_B": ", ".join(nombre_sep(x) for x in sorted(db)),
                       "evidencia": linea[:200], "archivo": ruta, "origen": "regla"})
    dec_a = {v for v in hA.get("decimales", {}).values() if v}
    dec_b = {v for v in hB.get("decimales", {}).values() if v}
    if dec_a and dec_b and dec_a != dec_b:
        salida.append({"elemento": "separador", "subtipo": "decimal",
                       "descripcion": "Cambia el separador decimal de los números en los CSV/TSV",
                       "valor_A": _txt(dec_a), "valor_B": _txt(dec_b),
                       "evidencia": "primeras líneas de los archivos", "archivo": "(inventario)", "origen": "inventario"})
    return salida
