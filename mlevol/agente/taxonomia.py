"""Taxonomía del 20-nov (PostPaper): nodos de C000 y C100 y cómo se clasifica cada cambio."""

from agente.config import CITA, COD, CODIGO, FRAGMENTOS, REORG, TAXONOMIA, TEMPORAL_SUB
from agente.reglas.temporal import subtipo_temporal


# --------------------------------------------------------------------------------
# Metadatos de las notas de Alberto (14-nov) que están en la cabecera YAML del README.
# Son los mismos campos que muestra MLassetSelection. Se comparan sin modelo, campo a campo,
# sin tener en cuenta el orden de las listas.
# --------------------------------------------------------------------------------
ETIQUETAS = ["idioma", "tarea", "tamano_declarado", "configuraciones", "valores_categoricos",
             "esquema_declarado", "procedencia", "acceso", "modalidad", "etiquetas_libres"]
NOMBRE_ETIQUETA = {   # nombre en las notas de Alberto / en MLassetSelection
    "idioma": "Languages", "tarea": "ML Tasks", "tamano_declarado": "Size",
    "configuraciones": "partitioning, in general", "valores_categoricos": "Order/Meaning of categorical values",
    "esquema_declarado": "columnas declaradas (dataset_info)", "procedencia": "Source",
    "acceso": "condiciones de acceso (gated)", "modalidad": "Modalities", "etiquetas_libres": "Disciplines / Other",
}


# Nodo del esquema de cada cambio, códigos y árbol: de mlevol/taxonomia.json (config.TAXONOMIA), el único
# sitio donde están. Aquí solo se les da nombre.
T = TAXONOMIA
NODO = dict(T["nodos"])
NODO[CITA] = T["nodos"]["cita"]
C110 = T["nodo_horizontal"]                 # "Storage › Fragmentation › Horizontal (C110)"
C120 = T["nodo_vertical"]                   # "Storage › Fragmentation › Vertical (C120)"
CONFIGS = T["nodo_configuraciones"]
ARBOL = list(T["arbol"])    # (nodo, cómo lo obtiene el agente), en el orden de la taxonomía
FUERA_ESQUEMA = T["nodo_fuera"]   # propuesta del 21-nov: lo que no está en el árbol no sale
FILAS_ANADIDAS = T["nodo_filas_anadidas"]
SIN_CODIGO = COD["sin_codigo"]


def nodo_c000(c):
    """(código, nodo del esquema, ¿interesa?) de un cambio."""
    e = c["elemento"]
    if e == "temporal":
        sub = c.get("subtipo") or subtipo_temporal(f"{c.get('evidencia') or ''} {c.get('descripcion') or ''}")
        c["subtipo"] = sub
        return CODIGO, T["nodo_temporal"] + " › " + TEMPORAL_SUB.get(sub, "sin precisar"), "sí"
    if e in NODO:
        irrelevante = e == CITA or NODO[e].startswith("Other › Irrelevant")
        return CODIGO, NODO[e], ("no (irrelevante)" if irrelevante else "sí")
    if e == REORG:
        return COD["horizontal"], C110, c.get("interes_c100", "sí")
    if e == FRAGMENTOS:      # propuesta del 21-nov: no es C110, son filas nuevas o eliminadas
        return T["codigo_filas"], FILAS_ANADIDAS, c.get("interes_c100", "no")
    if e == "configuraciones":
        estado = c.get("estado_c100")
        return COD["fragmentacion"], CONFIGS, {
            COD["horizontal"]: f"sí (es el mismo cambio que el {COD['horizontal']} de este par)",
            "filas": f"no: las tablas nuevas tienen las mismas columnas, son filas nuevas ({COD['filas_anadidas']})",
            "otras_columnas": "no: tablas con otras columnas, no sale",
        }.get(estado, "no: no cambia cómo se reparten las tablas")
    return SIN_CODIGO, FUERA_ESQUEMA, "no (fuera de la taxonomía)"
