"""Rutas, umbrales y constantes del agente.

Los límites MAX_* y PARES_CSV cambian en ejecución (Ollama, --pares-csv):
los demás módulos los leen siempre como config.NOMBRE."""

import json
import logging
import os
from pathlib import Path

log = logging.getLogger("agente_c100")


BASE = Path(__file__).resolve().parents[1]   # raíz del proyecto (antes, la carpeta de agente_c100.py)
CACHE = BASE / "cache"
RESULTADOS = BASE / "resultados"
PARES_CSV = BASE / "pares.csv"
REFERENCIA_CSV = BASE / "referencia_c100.csv"

# --- taxonomía v0.1: códigos (único sitio: mlevol/taxonomia.json) -----------------------
# MLEVOL_TAXONOMIA permite usar otra copia (pruebas). Los textos llevan {externa}, {horizontal}… y aquí se
# sustituyen por los códigos de "codigos": cambiar un código cambia todos los textos que lo muestran.
ARCHIVO_TAXONOMIA = Path(os.environ.get("MLEVOL_TAXONOMIA") or BASE / "taxonomia.json")


def cargar_taxonomia(ruta=None):
    """taxonomia.json con los textos ya completados con los códigos."""
    datos = json.loads(Path(ruta or ARCHIVO_TAXONOMIA).read_text(encoding="utf-8"))
    cod = datos["codigos"]
    datos["codigo_filas"] = datos["codigo_filas"].format(**cod)
    datos["nodo_fragmentos"] = datos["nodo_fragmentos"].format(**cod)
    # {cambios} se completa al usarlo (lista de cambios reales de archivos del par)
    datos["motivos"] = {k: v.replace("{cambios}", "{{cambios}}").format(**cod) for k, v in datos["motivos"].items()}
    return datos


TAXONOMIA = cargar_taxonomia()
COD = TAXONOMIA["codigos"]       # COD["externa"] = "C000", COD["horizontal"] = "C710"…

ELEMENTOS = ["fuente", "licencia", "formato", "separador", "split", "temporal"]
OTROS = "otros_metadatos"
NO_C100 = ["tablas_nuevas_o_eliminadas", "reorganizacion_archivos", "archivo_ajeno_al_dataset", "otro"]

# --- qué archivos se consideran metadatos ---------------------------------------
EXT_META = {".md", ".yaml", ".yml", ".cff", ".bib", ".toml", ".cfg", ".rst"}
NOMBRES_META = {"license", "licence", "copying", "notice", "citation", "readme",
                "changelog", "authors", "datasheet", "manifest"}
MAX_JSON_META = 200_000      # un .json más grande que esto se considera datos
MAX_META_BYTES = 1_000_000   # no se descarga ningún archivo de metadatos mayor
MAX_ARCHIVOS_META = 40       # tope de archivos de metadatos por versión
MAX_POR_CARPETA = 5          # más de 5 .json (o .md/.yaml) en una carpeta -> son datos, no metadatos
EXT_CODIGO = {".py", ".ipynb", ".sh", ".bat", ".r", ".js"}     # scripts de carga: ni datos ni metadatos
# archivos de modelos (tokenizadores, pesos): no pertenecen al dataset
NOMBRES_AJENOS = {"tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt",
                  "vocab.json", "merges.txt", "added_tokens.json", "generation_config.json",
                  "tokenizer.model", "spiece.model", "sentencepiece.bpe.model", "pytorch_model.bin"}
EXT_AJENOS = {".safetensors", ".ckpt", ".pt", ".pth", ".onnx", ".h5", ".gguf"}
NOMBRES_META_JSON = {"croissant.json", "dataset_info.json", "dataset_infos.json", "info.json",
                     "manifest.json", "metadata.json", "datapackage.json", "dataset_card.json"}
EXT_TEXTO_TABULAR = {".csv", ".tsv", ".psv", ".tab"}
# Imágenes y PDF: si hay pocos (≤ 5 de esa extensión en la versión) son recursos del README
# (logos, figuras, un PDF de resultados), no datos. Si hay muchos, el dataset es de imágenes.
EXT_RECURSOS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".ico", ".pdf"}
MAX_RECURSOS = 5
REORG = "reorganizacion"       # grupo D: los mismos datos repartidos en otros archivos -> C610 (renombrar) o C710 (v0.1)
FRAGMENTOS = "fragmentos"      # archivos con las mismas columnas que solo se añaden o se quitan (C421/C422, Joan)
CITA = "cita"                  # cita (C000 en la v0.1: "citation")
OTROS_ANALISIS = ["contribuidores", "tamano_real"]   # contribuidores (C000) y tamaño real (no cuenta)
# (8-dic) la fecha de la versión y los commits ya no son cambios: son datos del par (reglas/historial.py, datos_par)
# subtipos de "temporal" (todos C100 en la v0.1: "temporal characteristics such as data collection periods or sampling frequency")
TEMPORAL_SUB = {"periodo": "periodo de recolección", "frecuencia": "frecuencia de recolección o publicación",
                "muestreo": "frecuencia de muestreo"}
MAX_CABECERAS = 6            # CSV/TSV por versión de los que se leen las primeras líneas
BYTES_CABECERA = 4096

# --- tamaños máximos del texto que se manda al modelo ------------------------------
MAX_POR_ARCHIVO = 12_000
MAX_CONTEXTO = 70_000
MAX_DIFF_POR_ARCHIVO = 8_000
MAX_DIFF = 60_000


def ajustar_limites_a_ollama():
    """Con Ollama la ventana de contexto es pequeña (OLLAMA_NUM_CTX). Si el texto no cabe,
    Ollama corta el PRINCIPIO, que es donde están las instrucciones, y el modelo se pierde
    (bucles, respuestas sin sentido). Aquí se recortan los límites para que todo quepa,
    dejando sitio para la respuesta (OLLAMA_NUM_PREDICT) y para las instrucciones."""
    global MAX_POR_ARCHIVO, MAX_CONTEXTO, MAX_DIFF_POR_ARCHIVO, MAX_DIFF
    num_ctx = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))
    num_predict = int(os.environ.get("OLLAMA_NUM_PREDICT", "3000"))
    # tokens libres para los metadatos, pasados a caracteres (~3 caracteres por token, estimación prudente)
    libres = max(2000, num_ctx - num_predict - 2500) * 3
    MAX_CONTEXTO = min(MAX_CONTEXTO, libres - 6000)      # -6000: lista de archivos y datos medidos
    MAX_DIFF = min(MAX_DIFF, libres - 8000)              # -8000: instrucciones y lista de cambios de archivos
    MAX_POR_ARCHIVO = min(MAX_POR_ARCHIVO, MAX_CONTEXTO // 2)
    MAX_DIFF_POR_ARCHIVO = min(MAX_DIFF_POR_ARCHIVO, MAX_DIFF // 2)
    log.info(f"Ollama: num_ctx={num_ctx} -> hasta {MAX_CONTEXTO} caracteres de metadatos y "
          f"{MAX_DIFF} de diferencias por pregunta")

MODELOS_POR_DEFECTO = {
    "hf": "openai/gpt-oss-120b",
    "anthropic": "claude-sonnet-5-5",
    "ollama": "qwen2.5:7b",
}

# Trazabilidad (23-nov): versión de Ollama y digest del modelo usado. Se consultan una sola vez por
# ejecución, en llm.backends.comprobar_ollama, y preguntar() los guarda en cada respuesta NUEVA.
# None si no se usa Ollama o si no se pudieron consultar.
OLLAMA_VERSION = None
OLLAMA_DIGEST = None


# ================================================================================
# 2b. FRAGMENTACIÓN (Storage › Fragmentation, C700 en la v0.1) y diagrama
#     "MultiFile Management" de Alberto. Sin modelo.
# ================================================================================
# Cómo se resuelve un repositorio con varios archivos de datos (diagrama MultiFile):
#   - un solo archivo -> se usa tal cual;
#   - formatos distintos -> se leen todos como tablas (el formato no separa tablas);
#   - mismas columnas y SIN filas repetidas entre archivos -> se unen: es fragmentación HORIZONTAL (C710);
#   - mismas columnas y CON filas repetidas -> se ignora el archivo más pequeño;
#   - columnas distintas -> no se resuelve: fragmentación VERTICAL (C720), que se descarta y no sale.
# Un cambio C710 entre A y B es que la misma tabla (mismas columnas) está repartida en otros archivos; si los archivos
# solo cambian de nombre o de carpeta con el mismo contenido, es C610 (Storage location).
EXT_TABLA = {".csv", ".tsv", ".parquet", ".jsonl", ".json"}   # tabulares, los mismos de la herramienta de Joan
UMBRAL_REPETIDAS = 0.9      # parte de las filas del archivo pequeño que está en el grande para "filas repetidas"
                            # (propuesta del 21-nov: el pequeño casi entero dentro del grande; si solo comparten
                            # algunas filas, ignorarlo perdería las suyas, así que se unen)
MAX_MB_FILAS = 100          # tope por archivo para bajar datos y comprobar filas repetidas
MAX_COMPARACIONES = 10      # tope de comparaciones de filas repetidas por versión
