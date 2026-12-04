"""Prompts que se envían al modelo.

El texto debe quedar idéntico carácter por carácter: la caché de respuestas
(resultados/<par>_llm/) se indexa por el prompt."""

import json

from agente import config
from agente.config import ELEMENTOS, NO_C100, OTROS
from agente.hf.cache import dir_version
from agente.recoleccion.hechos_version import diff_metadatos
from agente.recoleccion.metadatos import nombre_sep
from agente.util import leer_texto


# ================================================================================
# 3 y 4. PREGUNTAR Y COMPARAR (con modelo)
# ================================================================================
DEFINICIONES = """\
- fuente: de dónde provienen los datos (quién los recolectó o generó, cómo, de qué dataset o sitio derivan) y dónde se aloja o publica el dataset (URL de origen).
- licencia: licencia o términos de uso del dataset.
- formato: formato(s) de archivo en que se distribuyen los datos (csv, parquet, jsonl, json, arrow...).
- separador: delimitador de campos de los archivos de texto tabulares (csv/tsv). "no aplica" si no hay archivos de ese tipo.
- split: particiones de los datos (train/validation/test u otras), sus tamaños y cómo se construyeron.
- temporal: periodo en que se recolectaron los datos, años o fechas que cubren los datos, frecuencia de muestreo (p. ej. fps, Hz) y fechas de actualización del contenido. NO cuenta la fecha de publicación de la versión ni la fecha de un commit."""

PROMPT_SISTEMA = ("Eres un analista de metadatos de datasets de aprendizaje automático. "
                  "Respondes solo con JSON válido, sin texto antes ni después. "
                  "Cuando citas evidencia, copias el texto literal del archivo (máximo 200 caracteres). "
                  "No inventas: si un dato no aparece, pones null.")


def contexto_version(par, lado, h):
    """Texto de los metadatos de una versión para la pregunta de extracción (recortado con config.MAX_*)."""
    d = dir_version(par, lado)
    inv = h["inv"]
    partes = [f"Repositorio: {inv['repo']}  (revisión {inv['revision']}, commit {inv['sha'][:7]})", ""]
    partes.append(f"## Archivos de datos ({len(h['datos'])})")
    partes.append("Formatos: " + (", ".join(f"{k}: {v}" for k, v in h["formatos"].items()) or "ninguno"))
    for a in h["datos"][:120]:
        partes.append(f"- {a['ruta']} ({a['tam']} bytes)")
    if len(h["datos"]) > 120:
        partes.append(f"- ... y {len(h['datos']) - 120} más")
    if h["codigo"]:
        partes.append("Scripts (no son datos): " + ", ".join(a["ruta"] for a in h["codigo"][:20]))
    if h["ajenos"]:
        partes.append("Archivos de modelo (no son del dataset): " + ", ".join(a["ruta"] for a in h["ajenos"][:20]))
    partes.append("")
    partes.append("## Datos medidos automáticamente")
    if h["separadores"]:
        for r, s in h["separadores"].items():
            partes.append(f"- Separador detectado en {r}: {nombre_sep(s) if s else 'no detectado'}")
    else:
        partes.append("- No hay archivos CSV/TSV.")
    if h["yaml"]:
        partes.append("- Cabecera YAML del README: " + json.dumps(h["yaml"], ensure_ascii=False)[:4000])
    partes.append("")
    partes.append("## Archivos de metadatos")
    total = sum(len(p) for p in partes)
    orden = sorted(h["meta"], key=lambda r: (r != "README.md", r.count("/"), r))
    for ruta in orden:
        p = d / "meta" / ruta
        if not p.exists():
            continue
        restante = config.MAX_CONTEXTO - total
        if restante < 500:
            partes.append(f"### {ruta}\n[omitido por tamaño del contexto]")
            continue
        txt = leer_texto(p, min(config.MAX_POR_ARCHIVO, restante))
        bloque = f"### {ruta}\n```\n{txt}\n```"
        partes.append(bloque)
        total += len(bloque)
    if h["meta_omitidos"]:
        partes.append(f"(Otros {len(h['meta_omitidos'])} archivos de metadatos no incluidos por el tope.)")
    return "\n".join(partes)


def prompt_extraccion(contexto):
    """Prompt de las 6 preguntas (fuente, licencia, formato, separador, split, temporal) para una versión."""
    plantilla = {e: {"valor": "texto o null", "evidencia": "cita literal o null", "archivo": "ruta o null"}
                 for e in ELEMENTOS}
    return f"""Te paso los metadatos de UNA versión de un dataset de Hugging Face.

Responde estas 6 preguntas sobre el dataset en su conjunto:
{DEFINICIONES}

Reglas:
- Usa solo lo que aparece en los archivos o en los datos medidos automáticamente.
- "valor" es un resumen corto (máximo 300 caracteres) y concreto: nombres, números, fechas.
- "evidencia" es una cita literal del archivo indicado en "archivo".
- Si el dato no aparece, "valor": null.
- El nombre del repositorio o de la organización NO es evidencia: la fuente, la licencia, etc. tienen que estar escritas en un archivo de metadatos.

Devuelve exactamente este JSON:
{json.dumps(plantilla, ensure_ascii=False, indent=1)}

=== METADATOS ===
{contexto}
"""


def prompt_comparacion(par, hA, hB, cambios_inv):
    """Prompt de la comparación A -> B: diferencias reales de los metadatos y lo medido en el inventario."""
    res_archivos, diff, _ = diff_metadatos(par, hA, hB)
    ejemplo = {
        "cambios": [{"elemento": "licencia", "descripcion": "...", "valor_A": "...", "valor_B": "...",
                     "evidencia": "cita literal", "archivo": "README.md"}],
        "otros_cambios_no_c100": [{"tipo": "tablas_nuevas_o_eliminadas", "descripcion": "..."}],
    }
    return f"""Comparo dos versiones (A -> B) del mismo dataset de Hugging Face. Quiero los cambios de METADATOS: información que describe el dataset en su conjunto.

Elementos de la definición:
{DEFINICIONES}
- {OTROS}: cualquier otra información que describa el dataset en su conjunto y no sea uno de los 6 elementos anteriores (número de versión, autores, título, descripción, palabras clave, tamaño declarado, cita, documentación, notas de publicación). Un registro por tema distinto, no por línea.

Reglas:
- Trabaja SOLO con las diferencias de abajo: líneas añadidas (+), líneas eliminadas (-) y archivos NUEVOS o ELIMINADOS. Lo que no aparece en las diferencias no cambió.
- "evidencia" es una cita literal de una línea +/- o de un archivo nuevo/eliminado. Sin esa cita, no hay cambio.
- Reporta solo cambios de contenido o significado. No reportes cambios de redacción que dicen lo mismo, de mayúsculas o guiones (p. ej. "CC-BY-4.0" y "CC BY 4.0" son la misma licencia), de formato Markdown, de espacios o de enlaces que apuntan al mismo sitio.
- La fecha de publicación de la versión, de un commit o de "lastModified" NO es "temporal": si cambia, va en {OTROS}.
- Autores, afiliaciones o quién publica el dataset NO son "fuente": van en {OTROS}. "fuente" es de dónde salen los datos (sitio, dataset original, método de recolección) o dónde se aloja el dataset (URL).
- Si solo cambia la extensión de los archivos de una partición (p. ej. .csv -> .parquet), es "formato", no "split".
- Si la licencia es la misma aunque la línea donde aparece haya cambiado por otro motivo, NO es un cambio de licencia.
- Un archivo que define cómo se reparten los datos (nombres con "split", umbrales, estratos, tamaños de train/dev/test) es "split".
- Un README u otro documento nuevo o reescrito: reporta cada información de los 6 elementos que aparezca o cambie en él y, aparte, un registro {OTROS} para el resto (descripción, autores, versión, documentación).
- Cambios en los VALORES de los datos (filas, columnas, celdas) no son metadatos: no los reportes.
- Si se añaden o eliminan tablas o archivos de datos enteros, si los mismos datos se reparten en otro número de archivos o cambian de nombre, o si aparece un archivo que no pertenece al dataset (p. ej. de un modelo), NO lo pongas en "cambios": ponlo en "otros_cambios_no_c100" con tipo uno de: {", ".join(NO_C100)}.
- "elemento" debe ser uno de: {", ".join(ELEMENTOS + [OTROS])}.
- Si no hay cambios, devuelve listas vacías.

Devuelve exactamente un JSON con esta forma:
{json.dumps(ejemplo, ensure_ascii=False, indent=1)}

=== CAMBIOS MEDIDOS AUTOMÁTICAMENTE (formato y separador) ===
{json.dumps(cambios_inv, ensure_ascii=False, indent=1) if cambios_inv else "(ninguno)"}

=== CAMBIOS EN LA LISTA DE ARCHIVOS ===
{res_archivos}

=== DIFERENCIAS ENTRE LOS ARCHIVOS DE METADATOS ===
{diff}
"""


# ================================================================================
# 5. CLASIFICAR EL TEXTO LIBRE EN C000 O C100 (taxonomía v0.1, 4-dic)
# ================================================================================
# Definiciones LITERALES del documento "Dataset Version Differences Taxonomy (v0.1, December 2026)" y la prueba de
# criterios_taxonomia_v01.md. Es una pregunta aparte: las tres preguntas anteriores no cambian (su caché se reutiliza).
DEFINICIONES_V01 = """\
- C000 (External): "Differences in generic information of the dataset, which cannot be properly used to process or interpret its content. It typically refers to its origin or usage by other parties." Examples: "Authorship, data collection methodology, provenance, citation, downloads, licensing."
- C100 (Internal): "Differences in information that, despite being found outside the dataset itself (i.e., not under C200 and C300), explains the content of the dataset and/or is relevant to process and interpret its data." Examples: "Temporal characteristics such as data collection periods or sampling frequency, the order or meaning of categorical values.\""""


def prompt_clasificacion(items):
    """Prompt de la 4ª pregunta: cada cambio de texto libre (otros_metadatos) es C000 o C100.
    items: [{"id", "archivo", "descripcion", "valor_A", "valor_B", "evidencia", "lineas_cambiadas"?}]."""
    ejemplo = {"clasificacion": [{"id": 1, "codigo": "C000", "motivo": "..."}]}
    return f"""Clasifico cambios entre dos versiones (A -> B) de un dataset de Hugging Face con la taxonomía "Dataset Version Differences Taxonomy" (v0.1). Todos son diferencias de información relacionada (Related Information): información que describe el dataset pero que no está en los datos. Para cada cambio elige UNO de estos dos códigos. Definiciones del documento:
{DEFINICIONES_V01}

Prueba para decidir: ¿la información que cambia sirve para procesar o interpretar los datos? Si sí, es C100. Si es de origen o de uso por terceros, es C000.

Reglas:
- Decide por lo que dice el cambio (descripción, valores, evidencia y líneas cambiadas), no por el nombre del archivo.
- Si un cambio mezcla las dos cosas, elige el código de la información principal y dilo en "motivo".
- "codigo" es exactamente "C000" o "C100". "motivo" es una frase corta.
- Devuelve un registro por cada id, con el mismo id.

Devuelve exactamente un JSON con esta forma:
{json.dumps(ejemplo, ensure_ascii=False, indent=1)}

=== CAMBIOS ===
{json.dumps(items, ensure_ascii=False, indent=1)}
"""
