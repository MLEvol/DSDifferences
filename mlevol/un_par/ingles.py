"""Capa de inglés del modo un_par: convierte los cambios de Joan y del agente en las 7 columnas de la tabla.

Solo la usa este modo: el pipeline existente sigue escribiendo sus descripciones en español.
  - `difference` y `perspective` se leen al ejecutar de mlevol/taxonomia.json (taxonomia_v02, a través de
    agente.config.TAXONOMIA, que respeta MLEVOL_TAXONOMIA): el nombre del diagrama de la taxonomía v0.2 y su
    dimensión. No hay ninguna copia de los nombres aquí: si cambia el nombre de C100, se cambia en taxonomia.json.
    El agente, el informe común y el exportador siguen con arbol_v01 (v0.1); este modo, con la v0.2.
  - Las filas se ordenan por el orden del árbol v0.2 (los mismos códigos que la v0.1) y después por column_or_file.
  - `detail` sale de plantillas en inglés: SUBTIPOS_JOAN para los subtipos del motor de Joan y una plantilla por
    elemento (y subtipo) del agente. Nunca se copia la descripción en español del agente.
  - Los valores del agente que llevan palabras en español (separadores, "ninguno", "sí", modalidades, frecuencias)
    se traducen con valor_en.
"""
import re

COLUMNAS = ["code", "difference", "perspective", "column_or_file", "value_a", "value_b", "detail"]

# ---------------------------------------------------------------------------------------------------------------
# taxonomía (de taxonomia.json)
# ---------------------------------------------------------------------------------------------------------------


def _taxonomia():
    from agente.config import TAXONOMIA
    return TAXONOMIA["taxonomia_v02"]


def _arbol():
    return _taxonomia()["arbol"]


def version():
    """Versión de la taxonomía que se muestra ("v0.2"), leída de taxonomia.json."""
    return _taxonomia()["version"]


def nombre(codigo):
    """Nombre del código en el diagrama de la taxonomía ("Extra column", "Context Information")."""
    for n in _arbol():
        if n["codigo"] == codigo:
            return n["nombre"]
    return codigo


def perspectiva(codigo):
    """Dimensión del código en el árbol (Related Information, Schema, Instances, Storage)."""
    for n in _arbol():
        if n["codigo"] == codigo:
            return n["dimension"]
    return ""


def orden(codigo):
    for i, n in enumerate(_arbol()):
        if n["codigo"] == codigo:
            return i
    return 10 ** 6


SEPARADOR_RUTA = " › "


def ruta(codigo):
    """Ruta del código en el árbol: dimensión, nombres de los padres y nombre del código.

    "Schema › Columns Set › Columns › Renamed column"; "Related Information › Context Information". Los nombres salen
    del árbol de taxonomia.json (con nombre()). Un código que no está en el árbol: el propio código.
    """
    nodos = {n["codigo"]: n for n in _arbol()}
    if codigo not in nodos:
        return codigo
    partes, actual, vistos = [], codigo, set()
    while actual and actual in nodos and actual not in vistos:     # `vistos`: por si el árbol tuviera un ciclo
        vistos.add(actual)
        partes.append(nombre(actual))
        actual = nodos[actual].get("padre")
    return SEPARADOR_RUTA.join([nodos[codigo]["dimension"], *reversed(partes)])


def arbol_resumen():
    """{código: {name, parent, dimension, path}} de todo el árbol, en su orden: lo que el diccionario del servicio
    añade como `taxonomy_tree` para que el cliente muestre nombres y rutas sin copiarlos."""
    return {n["codigo"]: {"name": nombre(n["codigo"]), "parent": n.get("padre"), "dimension": n["dimension"],
                          "path": ruta(n["codigo"])} for n in _arbol()}


def _nivel(codigo, nodos):
    """1 para el primer nivel bajo la dimensión (C000, C200), 2 debajo (C220), 3 debajo de este (C221)…"""
    nivel, actual, vistos = 0, codigo, set()
    while actual and actual in nodos and actual not in vistos:
        vistos.add(actual)
        nivel += 1
        actual = nodos[actual].get("padre")
    return nivel


def taxonomia_completa():
    """La taxonomía que se muestra, en inglés y con claves en inglés (GET /taxonomy del servicio): versión, documento,
    `about`, dimensiones (nombre y definición) y nodos en el orden del árbol, cada uno con code, name, text_name,
    parent, dimension, level, is_leaf, path, definition, examples, note y detected_by (solo en las hojas)."""
    t = _taxonomia()
    nodos = {n["codigo"]: n for n in t["arbol"]}
    con_hijos = {n.get("padre") for n in t["arbol"] if n.get("padre")}
    return {
        "version": t["version"],
        "document": t["documento"],
        "about": t["about"],
        "dimensions": [{"name": d["nombre"], "definition": d["definicion"]} for d in t["dimensiones"]],
        "nodes": [{"code": c, "name": nombre(c), "text_name": n.get("nombre_texto"), "parent": n.get("padre"),
                   "dimension": n["dimension"], "level": _nivel(c, nodos), "is_leaf": c not in con_hijos,
                   "path": ruta(c), "definition": n.get("definicion"), "examples": n.get("ejemplos"),
                   "note": n.get("nota"), "detected_by": n.get("detectado_por")}
                  for c, n in nodos.items()],
    }


def fila(codigo, columna_o_archivo="", valor_a="", valor_b="", detalle=""):
    def s(x):
        return "" if x is None else str(x)
    return {"code": codigo, "difference": nombre(codigo), "perspective": perspectiva(codigo),
            "column_or_file": s(columna_o_archivo), "value_a": s(valor_a), "value_b": s(valor_b),
            "detail": s(detalle)}


def ordenar(filas):
    return sorted(filas, key=lambda f: (orden(f["code"]), f["column_or_file"], f["detail"], f["value_a"],
                                        f["value_b"]))


def sin_repetir(filas):
    vistos, out = set(), []
    for f in filas:
        clave = tuple(f[c] for c in COLUMNAS)
        if clave not in vistos:
            vistos.add(clave)
            out.append(f)
    return out


# ---------------------------------------------------------------------------------------------------------------
# tablas (motor de Joan)
# ---------------------------------------------------------------------------------------------------------------
# Frase por (código, subtipo). {c} es la columna. Los subtipos con un valor detrás de ":" (sorted_by:<col>,
# duplicate_of:<col>, imputed_constant:<estadístico>) van aparte en fila_joan.
SUBTIPOS_JOAN = {
    ("C210", None): "The order of the columns changed.",
    ("C221", "derived"): "Column '{c}' was added; its values can be derived from other columns.",
    ("C221", "unexplained"): "Column '{c}' was added.",
    ("C222", "mostly_null"): "Column '{c}' was removed; it was mostly empty (missing values).",
    ("C222", "unexplained"): "Column '{c}' was removed.",
    ("C223", None): "Column '{o}' was renamed to '{c}'.",
    ("C311", "to_numeric"): "Categorical column '{c}' became numerical.",
    ("C311", "to_categorical"): "Column '{c}' became categorical.",
    ("C311", "one_hot"): "Categorical column '{c}' was replaced by indicator (one-hot) columns.",
    ("C321", "to_categorical"): "Numerical column '{c}' became categorical.",
    ("C321", "to_numeric"): "Column '{c}' became numerical.",
    ("C321", "real_to_integer"): "Numerical column '{c}' changed from real numbers to integers (rounded).",
    ("C312", "recoded"): "The categories of column '{c}' were recoded one-to-one (e.g. as numbers).",
    ("C312", "relabel"): "The categories of column '{c}' were renamed (one-to-one).",
    ("C312", "anonymization"): "The values of column '{c}' were replaced by anonymised codes (one-to-one).",
    ("C312", "merge"): "Several categories of column '{c}' were merged.",
    ("C312", "split"): "A category of column '{c}' was split into several.",
    ("C312", "representation"): "The values of column '{c}' changed only in how they are written (spaces or letter "
                                "case).",
    ("C312", "cell_edits"): "Some values of column '{c}' were edited.",
    ("C322", "renumbered"): "The numbering of column '{c}' changed (it is a sequence).",
    ("C322", "perturbation"): "Noise was added to the values of column '{c}'.",
    ("C322", "cell_edits"): "Some values of column '{c}' were edited.",
    ("C322", "factor"): "The values of column '{c}' were multiplied by a constant factor.",
    ("C322", "linear"): "The values of column '{c}' were transformed linearly (a·x + b).",
    ("C322", "minmax"): "The values of column '{c}' were rescaled to the range 0–1 (min-max).",
    ("C322", "standardization"): "The values of column '{c}' were standardised (z-score).",
    ("C322", "normalization"): "The values of column '{c}' were divided by their total.",
    ("C322", "log"): "The values of column '{c}' were log-transformed.",
    ("C322", "sqrt"): "The values of column '{c}' were replaced by their square root.",
    ("C322", "reciprocal"): "The values of column '{c}' were replaced by their reciprocal (1/x).",
    ("C322", "exp"): "The values of column '{c}' were exponentiated.",
    ("C322", "round"): "The values of column '{c}' were rounded.",
    ("C323", "representation"): "The values of numerical column '{c}' changed only in how they are written "
                                "(decimal comma or scientific notation).",
    ("C410", None): "The order of the rows changed.",
    ("C421", "new"): "New rows were added.",
    ("C421", "duplicate_of_existing"): "Rows were added that repeat existing rows.",
    ("C422", "duplicate_removed"): "Repeated rows were removed.",
    ("C422", "all_rows"): "All the rows of version A were removed.",
    ("C422", "had_nulls"): "Rows were removed; the removed rows had missing values.",
    ("C422", "outlier"): "Rows were removed; the removed rows had extreme values in a column.",
    ("C422", "predicate"): "Rows were removed; the removed rows follow a simple rule (a filter).",
    ("C422", "unexplained"): "Rows were removed.",
    ("C510", "rate"): "The share of missing values in column '{c}' increased.",
    ("C510", "masking"): "Some values of column '{c}' were deleted (now missing).",
    ("C520", "rate"): "The share of missing values in column '{c}' decreased.",
    ("C520", "imputed"): "Missing values of column '{c}' were filled in.",
    ("C530", "distribution"): "The distribution of the values of column '{c}' changed.",
    ("C530", "correlation"): "The correlation between columns '{a}' and '{b}' changed.",
}
CON_VALOR = {"sorted_by": "The rows were sorted by column '{v}'.",
             "duplicate_of": "Column '{c}' was removed; it repeated column '{v}'.",
             "imputed_constant": "Missing values of column '{c}' were filled in with {v}."}
CONSTANTES = {"mean": "the mean of the column", "median": "the median of the column",
              "mode": "the most frequent value of the column", "value": "a constant value"}
TIPOS = {"to_numeric": ("categorical", "numerical"), "to_categorical": ("numerical", "categorical"),
         "real_to_integer": ("real", "integer"), "one_hot": ("categorical", "one-hot columns")}


def detalle_joan(codigo, subtipo, columna, columna_vieja):
    c = columna or columna_vieja or ""
    if subtipo and ":" in subtipo:
        base, v = subtipo.split(":", 1)
        if base in CON_VALOR:
            return CON_VALOR[base].format(c=c, v=CONSTANTES.get(v, v) if base == "imputed_constant" else v)
    if codigo == "C530" and subtipo == "correlation" and "|" in c:
        a, b = c.split("|", 1)
        return SUBTIPOS_JOAN[(codigo, subtipo)].format(a=a, b=b)
    plantilla = SUBTIPOS_JOAN.get((codigo, subtipo)) or SUBTIPOS_JOAN.get((codigo, None))
    if plantilla:
        return plantilla.format(c=c, o=columna_vieja or "")
    extra = f" (engine subtype: {subtipo})" if subtipo else ""
    return (f"Difference in column '{c}'{extra}." if c else f"Difference in the table{extra}.")


# C421/C422 con conteos. El motor lee todos los archivos de datos de una versión como una sola tabla y su Change no
# lleva cuántas filas añade o quita (ni de qué archivo): value_a y value_b son los totales de filas de cada versión, y
# el número de filas añadidas o quitadas solo se da cuando se sabe exacto (conteo_filas).
MOTIVOS_C422 = {   # subtipo -> (plural, singular): lo que tienen en común las filas quitadas
    "had_nulls": ("the removed rows had missing values", "the removed row had missing values"),
    "outlier": ("the removed rows had extreme values in a column", "the removed row had an extreme value in a column"),
    "predicate": ("the removed rows follow a simple rule (a filter)", "the removed row follows a simple rule (a filter)"),
}


def conteo_filas(cambios, n_a, n_b):
    """Filas de cada versión y, por código, cuántas filas se añadieron (C421) o quitaron (C422) si se sabe exacto.

    El alineamiento de filas del motor es 1 a 1: si en el par hay un solo cambio C421 y ningún C422, cada fila de A
    tiene pareja en B y las añadidas son exactamente n_b - n_a (y al revés para C422). Con C421 y C422 a la vez, o con
    dos subtipos del mismo código, el número de cada fila no se puede saber: None.

    :param cambios: los diffengine.output.Change del par.
    :param n_a: filas de la versión A (cabecera n_rows_a); None si no se leyeron.
    :param n_b: lo mismo, de B.
    :return: {"a": n_a, "b": n_b, "exacto": {"C421": n | None, "C422": n | None}}, o None sin los dos totales.
    """
    if n_a is None or n_b is None:
        return None
    cuenta = {"C421": 0, "C422": 0}
    for c in cambios:
        if c.code in cuenta:
            cuenta[c.code] += 1
    exacto = {}
    for cod, contrario, n in (("C421", "C422", n_b - n_a), ("C422", "C421", n_a - n_b)):
        exacto[cod] = n if cuenta[cod] == 1 and cuenta[contrario] == 0 and n > 0 else None
    return {"a": n_a, "b": n_b, "exacto": exacto}


def _filas(n):
    return f"{n} row" if n == 1 else f"{n} rows"


def _fue(n):
    return "was" if n == 1 else "were"


def detalle_filas(codigo, subtipo, a, b, n=None):
    """`detail` de C421/C422 con las filas de cada versión, y el número de filas solo si se sabe exacto (n).

    "6 new rows were added (30 → 36)."; sin n: "New rows were added (30 → 36)."
    """
    cambio = f"({a} → {b})"
    if codigo == "C421":
        if subtipo == "duplicate_of_existing":
            if n:
                que = "repeats an existing row" if n == 1 else "repeat existing rows"
                return f"{_filas(n)} {_fue(n)} added that {que} {cambio}."
            return f"Rows were added that repeat existing rows {cambio}."
        if n:
            return f"{n} new {'row' if n == 1 else 'rows'} {_fue(n)} added {cambio}."
        return f"New rows were added {cambio}."
    # C422
    if subtipo == "all_rows":
        if a == 1:
            return f"The only row of version A was removed {cambio}."
        return f"All the {a} rows of version A were removed {cambio}."
    if subtipo == "duplicate_removed":
        if n:
            return f"{n} repeated {'row' if n == 1 else 'rows'} {_fue(n)} removed {cambio}."
        return f"Repeated rows were removed {cambio}."
    base = f"{_filas(n)} {_fue(n)} removed" if n else "Rows were removed"
    motivo = MOTIVOS_C422.get(subtipo)
    if motivo:
        return f"{base} {cambio}; {motivo[1] if n == 1 else motivo[0]}."
    return f"{base} {cambio}."


def fila_joan(cambio, filas=None):
    """Una fila a partir de un diffengine.output.Change (code, column, old_column, subtype).

    :param filas: conteo_filas(...) del par, para C421/C422: value_a y value_b son las filas de cada versión y
        `detail` da el número de filas cuando se sabe exacto. Sin él (o sin totales), C421/C422 van sin valores.
    """
    cod, sub, col, vieja = cambio.code, cambio.subtype, cambio.column, cambio.old_column
    if cod in ("C421", "C422") and filas:
        a, b = filas["a"], filas["b"]
        return fila(cod, "", a, b, detalle_filas(cod, sub, a, b, filas["exacto"].get(cod)))
    columna, va, vb = col or vieja or "", "", ""
    if cod == "C223":
        # column_or_file lleva el nombre de la columna en A (como C222); el nombre nuevo va en value_b
        columna, va, vb = vieja or col or "", vieja, col
    elif cod == "C221":
        vb = col
    elif cod == "C222":
        va = vieja
    elif cod in ("C311", "C321") and sub in TIPOS:
        va, vb = TIPOS[sub]
    elif cod == "C410" and sub and sub.startswith("sorted_by:"):
        columna = sub.split(":", 1)[1]
    return fila(cod, columna, va, vb, detalle_joan(cod, sub, col, vieja))


# ---------------------------------------------------------------------------------------------------------------
# metadatos (reglas del agente)
# ---------------------------------------------------------------------------------------------------------------
FRASES = [            # de lo más largo a lo más corto ("punto y coma" antes que "coma")
    ("punto y coma (;)", "semicolon (;)"), ("tabulador (\\t)", "tab (\\t)"), ("coma (,)", "comma (,)"),
    ("barra (|)", "pipe (|)"), ("punto (.)", "point (.)"), ("no detectado", "not detected"), ("ninguno", "none"),
    ("imagen", "image"), ("vídeo", "video"), ("cada segundo", "every second"), ("cada minuto", "every minute"),
    ("cada hora", "hourly"), ("quincenal", "biweekly"), ("trimestral", "quarterly"), ("diaria", "daily"),
    ("semanal", "weekly"), ("mensual", "monthly"), ("anual", "yearly"),
]
UNIDADES = {"segundos": "seconds", "minutos": "minutes", "horas": "hours", "días": "days", "semanas": "weeks",
            "meses": "months", "años": "years"}
EXACTOS = {"sí": "yes", "no": "no", "—": "", "-": ""}


def valor_en(v, vocabulario=False):
    """Un valor del agente en inglés. Siempre: "—" (lista vacía en `_txt` del agente) -> "(none)" o vacío.
    Con vocabulario=True (separador, formato, temporal, modalidad, acceso: valores que escriben las reglas) se traducen
    además sus palabras en español. Los valores que vienen de los archivos del usuario (licencias, tags…) no se tocan."""
    if v is None:
        return ""
    t = str(v).strip()
    if t in ("—", "-"):
        return ""
    if vocabulario:
        if t in EXACTOS:
            return EXACTOS[t]
        t = re.sub(r"\baños (\d{4})–(\d{4})", r"years \1–\2", t)
        t = re.sub(r"\bcada (\d+) (segundos|minutos|horas|días|semanas|meses|años)\b",
                   lambda m: f"every {m.group(1)} {UNIDADES[m.group(2)]}", t)
        for es, en in FRASES:
            t = re.sub(rf"(?<![\w]){re.escape(es)}(?![\w])", lambda _m, en=en: en, t)   # "\t" literal
    return t.replace("—", "(none)")


TEMPORAL = {"periodo": "The data collection period mentioned in the metadata changed.",
            "frecuencia": "The collection or publication frequency mentioned in the metadata changed.",
            "muestreo": "The sampling frequency mentioned in the metadata changed."}
CABECERA = {           # frase; si sale de la cabecera YAML del README se añade de qué claves (FUENTE_YAML)
    "licencia": "The declared license changed",
    "idioma": "The declared languages changed",
    "tarea": "The declared ML tasks changed",
    "procedencia": "The declared provenance changed",
    "etiquetas_libres": "The free tags of the dataset card changed",
    "acceso": "The access conditions (gated) of the dataset changed",
    "nombre": "The name of the dataset changed",
    "configuraciones": "The declared configurations (subsets) changed, while the data files did not change",
    "valores_categoricos": "The declared values (class_label) of a categorical column changed",
}
FUENTE_YAML = " (README YAML header: {k})."
CLAVES_LICENCIA = ("license", "license_name", "license_link")


def _claves(c):
    """Claves de la evidencia de una regla ("cabecera YAML del README: license, license_name" -> "license, …")."""
    ev = str(c.get("evidencia") or "")
    return ev.split(": ", 1)[1] if ": " in ev else ""


def _licencia(h, claves):
    from agente.util import _conj
    cab = h.get("cabecera") or {}
    partes = [(k, ", ".join(sorted(_conj(cab.get(k))))) for k in claves]
    if len(partes) == 1:
        return partes[0][1]
    return "; ".join(f"{k}: {v or '(none)'}" for k, v in partes)


def _renombrados(hA, hB):
    """(rutas en A, rutas en B) de los archivos tabulares con el mismo contenido en otra ruta, como
    regla_reorganizacion (sin los trozos que ya explica el re-sharding). Solo para enseñar los valores."""
    import re as _re
    from collections import Counter, defaultdict
    from agente.taxonomia import es_tabular
    from agente.util import carpeta, raiz_nombre
    trozo = _re.compile(r"[-_]\d{5}[-_]of[-_]\d{5}", _re.I)

    def trozos(h):
        g = defaultdict(set)
        for a in h["datos"]:
            if trozo.search(a["ruta"]):
                g[(carpeta(a["ruta"]), raiz_nombre(a["ruta"]))].add(a["ruta"])
        return g
    ta, tb = trozos(hA), trozos(hB)
    explicados = set().union(set(), *(ta[k] | tb[k] for k in set(ta) & set(tb) if ta[k] != tb[k]))
    da = [a for a in hA["datos"] if a["ruta"] not in explicados]
    db = [b for b in hB["datos"] if b["ruta"] not in explicados]
    ca = Counter(a.get("id") for a in da if a.get("id"))
    cb = Counter(b.get("id") for b in db if b.get("id"))
    ruta_b = {b["id"]: b["ruta"] for b in db if b.get("id") and cb[b["id"]] == 1}
    pares = [(a["ruta"], ruta_b[a["id"]]) for a in da if a.get("id") and ca[a["id"]] == 1
             and a["id"] in ruta_b and ruta_b[a["id"]] != a["ruta"] and es_tabular(a["ruta"])]
    return [a for a, _ in pares], [b for _, b in pares]


def _lista(rutas, n=4):
    rutas = sorted(rutas)
    return ", ".join(rutas[:n]) + (f" … (+{len(rutas) - n})" if len(rutas) > n else "")


def _n_tabulares(h):
    from agente.taxonomia import es_tabular
    n = sum(1 for a in h["datos"] if es_tabular(a["ruta"]))
    return f"{n} file{'s' if n != 1 else ''}"


def detalle_agente(c, hA, hB):
    """(column_or_file, value_a, value_b, detail) en inglés de un cambio del agente que cuenta."""
    e, sub = c["elemento"], c.get("subtipo")
    archivo = str(c.get("archivo") or "")
    archivo = "" if archivo.startswith("(") else archivo
    vocab = e in ("separador", "formato", "temporal", "modalidad", "acceso")
    va, vb = valor_en(c.get("valor_A"), vocab), valor_en(c.get("valor_B"), vocab)
    de_cabecera = str(c.get("evidencia") or "").startswith("cabecera YAML")
    if e == "licencia" and de_cabecera:
        claves = [k for k in CLAVES_LICENCIA if k in _claves(c).split(", ")] or ["license"]
        return (archivo, _licencia(hA, claves), _licencia(hB, claves),
                CABECERA[e] + FUENTE_YAML.format(k=", ".join(claves)))
    if e in CABECERA:
        return archivo, va, vb, CABECERA[e] + (FUENTE_YAML.format(k=_claves(c)) if de_cabecera else ".")
    if e == "split":
        if de_cabecera:
            return archivo, va, vb, ("The splits declared in the README YAML header changed, while the data files "
                                     "did not change.")
        return archivo, va, vb, f"A metadata file about the splits changed ({archivo})."
    if e == "modalidad":
        return archivo, va, vb, "The data modality changed (according to the extensions of the data files)."
    if e == "temporal":
        return archivo, va, vb, TEMPORAL.get(sub, "A temporal characteristic mentioned in the metadata changed.")
    if e == "formato":
        if sub == "compresion":
            return archivo, va, vb, "The compression of the tabular data files changed."
        if sub == "declarado":
            return archivo, va, vb, ("The format declared in the metadata changed, while the data files did not "
                                     "change.")
        return archivo, va, vb, "The file format of the tabular data files changed."
    if e == "separador":
        if sub == "declarado":
            return archivo, va, vb, ("The field delimiter declared in the metadata changed, while the data files "
                                     "did not change.")
        return archivo, va, vb, "The field delimiter of the CSV/TSV data files changed."
    if e == "reorganizacion":
        if sub == "renombrado":
            if not (va or vb):          # la regla de reorganización no da valores; la de fragmentación, sí
                ra, rb = _renombrados(hA, hB)
                va, vb = _lista(ra), _lista(rb)
            return "", va, vb, "Tabular data files were renamed or moved, with the same content."
        if sub == "reagrupacion":
            return "", _n_tabulares(hA), _n_tabulares(hB), ("The data were regrouped into a different number of "
                                                            "files (e.g. one file per item into a few files).")
        va = va or _n_tabulares(hA)          # la regla de fragmentación da las listas de archivos; la otra, nada
        vb = vb or _n_tabulares(hB)
        return "", va, vb, "The same table is distributed over a different set of files (e.g. re-sharding)."
    if e == "cita":
        return archivo, va, vb, "The citation changed (Citation section, BibTeX entry or CITATION file)."
    if e == "fuente":
        desc = str(c.get("descripcion") or "")
        frases = []
        if "dominio" in desc:
            frases.append("The domain where the dataset is hosted changed.")
        if "generador" in desc:
            frases.append("The model declared as generator of the data changed.")
        return archivo, va, vb, " ".join(frases) or "The declared source of the data changed."
    if e == "version_declarada":
        return archivo, va, vb, f"The version or dates declared in the Croissant file changed ({_claves(c)})."
    if e == "rai_croissant":
        return archivo, va, vb, (f"The Responsible AI fields (rai:) of the Croissant file changed "
                                 f"({_claves(c)}).")
    if e == "lerobot_descriptivo":
        return archivo, va, vb, (f"Descriptive fields of LeRobot meta/info.json changed "
                                 f"({_claves(c).replace('claves ', '')}).")
    if e == "lerobot_rutas":
        return archivo, va, vb, (f"File paths or chunk sizes declared in LeRobot meta/info.json changed "
                                 f"({_claves(c).replace('claves ', '')}), while the data files did not move.")
    return archivo, va, vb, "Difference in the metadata found by a rule."


def fila_agente(c, hA, hB):
    """Una fila a partir de un cambio del agente que cuenta (con su 'codigo' v0.1)."""
    return fila(c["codigo"], *detalle_agente(c, hA, hB))
