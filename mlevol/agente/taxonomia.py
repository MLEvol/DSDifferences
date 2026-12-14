"""Taxonomía v0.1 (diciembre 2026): código de cada cambio que detecta el agente.

Los códigos, nombres y el papel de cada elemento están en mlevol/taxonomia.json (config.TAXONOMIA), el único sitio
donde están; aquí solo se aplican. Criterios: criterios_taxonomia_v01.md (regla del 3-dic: fieles al documento) y
decisiones del 4-dic (docs/decisiones/04dic-taxonomia-v01.md):
  - P1: los archivos no tabulares no cuentan;
  - P2: las diferencias derivadas no cuentan (tamaños, contadores, columnas declaradas…);
  - regla única de derivadas para lo DECLARADO en la tarjeta (split, configs, formato o separador declarados y rutas de
    LeRobot): C100 solo si los archivos no cambian; si lo declarado refleja un cambio real que ya sale, no cuenta.
Decisión del 8-dic (docs/decisiones/08dic-fecha-y-commits-no-son-c000.md): la fecha de la versión y los commits son
datos del par (papel "dato_par"), sin código y sin contar.
"""

from agente.config import CITA, COD, EXT_TABLA, FRAGMENTOS, REORG, TAXONOMIA, TEMPORAL_SUB
from agente.util import extension

# --------------------------------------------------------------------------------
# Metadatos de las notas de Alberto (14-nov) que están en la cabecera YAML del README.
# Son los mismos campos que muestra MLassetSelection. Se comparan sin modelo, campo a campo,
# sin tener en cuenta el orden de las listas.
# --------------------------------------------------------------------------------
ETIQUETAS = ["idioma", "tarea", "tamano_declarado", "configuraciones", "valores_categoricos",
             "esquema_declarado", "procedencia", "acceso", "modalidad", "etiquetas_libres", "nombre"]
NOMBRE_ETIQUETA = {   # nombre en las notas de Alberto / en MLassetSelection
    "idioma": "Languages", "tarea": "ML Tasks", "tamano_declarado": "Size",
    "configuraciones": "partitioning, in general", "valores_categoricos": "Order/Meaning of categorical values",
    "esquema_declarado": "columnas declaradas (dataset_info)", "procedencia": "Source",
    "acceso": "condiciones de acceso (gated)", "modalidad": "Modalities", "etiquetas_libres": "Disciplines / Other",
    "nombre": "Name (pretty_name)",
}
LEROBOT = ["lerobot_descriptivo", "lerobot_rutas", "lerobot_contadores"]

T = TAXONOMIA
ARBOL_V01 = {n["codigo"]: n for n in T["arbol_v01"]}
NOMBRE = {c: n["nombre"] for c, n in ARBOL_V01.items()}              # nombre del documento
CORTO = {c: n["corto"] for c, n in ARBOL_V01.items() if n.get("corto")}   # solo C000 y C100
PAPEL = T["elementos"]                                                 # elemento -> papel
MOTIVO = T["motivos"]
SIN_CODIGO, SIN_DECIDIR = COD["sin_codigo"], COD["sin_decidir"]
CODIGO_FILAS = T["codigo_filas"]                                       # "C421/C422 (Joan)"
CODIGO_C323_JOAN = f"{COD['numerico_formato']} (Joan)"
# códigos del agente que cuentan, en el orden del árbol (los que salen en el informe de cada par)
CODIGOS_AGENTE = [COD["externa"], COD["interna"], SIN_DECIDIR, COD["ubicacion"], COD["formato_tipo"],
                  COD["formato_config"], COD["horizontal"]]
# cambios reales de archivos que ya salen: lo declarado que los refleja es derivado (P2)
FISICOS = (COD["filas_anadidas"], COD["filas_eliminadas"], COD["ubicacion"], COD["formato_tipo"],
           COD["formato_config"], COD["horizontal"], "tablas nuevas o eliminadas")
FISICOS_RUTAS = (COD["ubicacion"], COD["horizontal"])     # rutas de LeRobot (data_path, video_path…): solo C610/C710


def nombre_codigo(codigo):
    """'C000 Context (External)', 'C710 Horizontal'… para los informes."""
    if codigo == SIN_DECIDIR:
        return f"{SIN_DECIDIR} (External o Internal, sin decidir)"
    if codigo not in NOMBRE:
        return codigo
    return f"{codigo} {CORTO[codigo]} ({NOMBRE[codigo]})" if codigo in CORTO else f"{codigo} {NOMBRE[codigo]}"


def ruta_codigo(codigo):
    """'Storage › Characteristics (C600) › Storage location (C610)': camino en el árbol del documento."""
    if codigo not in ARBOL_V01:
        return codigo
    camino, c = [], codigo
    while c:
        camino.append(f"{NOMBRE[c]} ({c})")
        c = ARBOL_V01[c].get("padre")
    return " › ".join([ARBOL_V01[codigo]["dimension"]] + camino[::-1])


def es_dataset_info(ruta):
    """¿dataset_info.json o dataset_infos.json (tamaños, filas y columnas declarados)?"""
    return str(ruta or "").rsplit("/", 1)[-1].lower() in ("dataset_info.json", "dataset_infos.json")


def es_tabular(ruta):
    """¿Archivo tabular (CSV, TSV, Parquet, JSONL, JSON), aunque esté comprimido (.csv.gz)?"""
    ext = extension(ruta)
    return ext in EXT_TABLA or any(ext.startswith(e + ".") for e in EXT_TABLA)


def cambios_fisicos(cambios, no_c100=(), frag_resumen=None):
    """Cambios reales de archivos del par que ya salen (C421/C422, C610, C621, C622, C710, tablas nuevas o
    eliminadas). Se calculan con el papel MEDIDO de cada cambio, sin mirar lo declarado."""
    vistos = []
    for c in cambios:
        cod = _codigo_medido(c)
        if cod and cod not in vistos:
            vistos.append(cod)
        if c["elemento"] == FRAGMENTOS:
            for k in (COD["filas_anadidas"], COD["filas_eliminadas"]):
                if k in str(c.get("interes_c100", "")) and k not in vistos:
                    vistos.append(k)
    fr = frag_resumen or {}
    if any(x.get("tipo") == "tablas_nuevas_o_eliminadas" for x in no_c100) or fr.get("nuevas") \
            or any(str(x).startswith("tabla solo en") for x in fr.get("vertical", [])):
        vistos.append("tablas nuevas o eliminadas")
    return [x for x in FISICOS if x in vistos]


def _codigo_medido(c):
    """Código de un cambio MEDIDO en los archivos (None si es información relacionada o no cuenta)."""
    e, sub = c["elemento"], c.get("subtipo")
    if e == REORG:
        return {"renombrado": COD["ubicacion"], "resharding": COD["horizontal"],
                "reagrupacion": COD["horizontal"]}.get(sub)
    if e == "formato" and sub not in ("declarado", "no_tabular", "lerobot_meta"):
        return {"tipo": COD["formato_tipo"], "compresion": COD["formato_config"]}.get(sub, COD["formato_tipo"])
    if e == "separador" and sub not in ("declarado", "decimal"):
        return COD["formato_config"]
    return None


def codigo_v01(c, fisicos=()):
    """(código, nodo, interés) de un cambio en la taxonomía v0.1. `fisicos`: cambios_fisicos() del par."""
    e = c["elemento"]
    papel = PAPEL.get(e, "clasificar")            # P4: no hay lista cerrada; lo desconocido es C000 o C100
    sub = c.get("subtipo")
    if e == "formato" and sub == "declarado" or e == "separador" and sub == "declarado":
        papel = "declarado"
    if papel == "externa":
        return COD["externa"], f"{ruta_codigo(COD['externa'])} › {e}", "sí"
    if papel == "interna":
        if e == "temporal":
            s = c.get("subtipo") or "sin precisar"
            return COD["interna"], f"{ruta_codigo(COD['interna'])} › temporal › {TEMPORAL_SUB.get(s, s)}", "sí"
        return COD["interna"], f"{ruta_codigo(COD['interna'])} › {e}", "sí"
    if papel in ("declarado", "declarado_rutas"):
        reales = [x for x in fisicos if papel == "declarado" or x in FISICOS_RUTAS]
        if reales:
            return SIN_CODIGO, f"no cuenta › {e} declarado", MOTIVO["declarado_P2"].format(cambios=", ".join(reales))
        return COD["interna"], f"{ruta_codigo(COD['interna'])} › {e} declarado", "sí"
    if papel == "clasificar":
        if es_dataset_info(c.get("archivo")):
            # (4-dic, P13) dataset_info.json declara tamaños, filas y columnas: derivado, igual que en la cabecera
            return SIN_CODIGO, f"no cuenta › {e} (dataset_info)", MOTIVO["dataset_info_P2"]
        cod = c.get("clasificacion")
        if cod in (COD["externa"], COD["interna"]):
            return cod, f"{ruta_codigo(cod)} › {e} (texto libre, modelo)", "sí"
        return SIN_DECIDIR, f"Related Information › {SIN_DECIDIR} › {e}", MOTIVO["sin_decidir"]
    if papel == "formato":
        if sub == "no_tabular":
            return SIN_CODIGO, "no cuenta › formato no tabular", MOTIVO["P1"]
        if sub == "lerobot_meta":
            return SIN_CODIGO, "no cuenta › formato de los metadatos de LeRobot (meta/)", MOTIVO["lerobot_meta"]
        cod = _codigo_medido(c)
        return cod, ruta_codigo(cod), "sí"
    if papel == "separador":
        if sub == "decimal":
            return CODIGO_C323_JOAN, ruta_codigo(COD["numerico_formato"]), MOTIVO["joan_C323"]
        return COD["formato_config"], f"{ruta_codigo(COD['formato_config'])} › separador de campos", "sí"
    if papel == "reorganizacion":
        if sub == "no_tabular":
            return SIN_CODIGO, "no cuenta › reorganización de archivos no tabulares", MOTIVO["P1"]
        cod = _codigo_medido(c)
        if cod is None:
            return SIN_CODIGO, "reorganización sin confirmar", MOTIVO["pendiente_modelo"]
        return cod, ruta_codigo(cod), "sí"
    if papel == "filas_joan":
        return CODIGO_FILAS, T["nodo_fragmentos"], c.get("interes_c100") or MOTIVO["joan_filas"]
    if papel == "no_cuenta_P2":
        return SIN_CODIGO, f"no cuenta › {e}", MOTIVO["P2"]
    if papel == "dato_par":
        # (8-dic, Alberto) fecha de la versión y commits: datos del par, no diferencias (no son C000)
        return SIN_CODIGO, f"dato del par › {e}", MOTIVO["dato_par"]
    return SIN_CODIGO, f"no cuenta › {e}", MOTIVO["P2"]


def clasificar(cambios, no_c100=(), frag_resumen=None):
    """Pone codigo, nodo e interes a cada cambio del par (regla Finalizar). Devuelve los cambios físicos del par."""
    fisicos = cambios_fisicos(cambios, no_c100, frag_resumen)
    for c in cambios:
        c["codigo"], c["nodo"], c["interes"] = codigo_v01(c, fisicos)
        if es_declarado(c):
            # para el exportador al formato de Joan: con sus C421/C422 del mismo par, lo declarado también es derivado
            # ("rutas": rutas de LeRobot, que solo dependen de C610/C710)
            c["declarado"] = "rutas" if PAPEL.get(c["elemento"]) == "declarado_rutas" else "sí"
    return fisicos


def cuenta(c):
    """¿El cambio cuenta (sale en el informe y en el formato de Joan)? interés "sí…"."""
    return str(c.get("interes") or "").startswith("sí")


def es_declarado(c):
    """¿Es información DECLARADA en la tarjeta (sujeta a la regla de derivadas)?"""
    e, sub = c["elemento"], c.get("subtipo")
    return PAPEL.get(e) in ("declarado", "declarado_rutas") or (e in ("formato", "separador") and sub == "declarado")
