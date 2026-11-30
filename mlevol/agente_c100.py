#!/usr/bin/env python3
"""
agente_c100.py: envoltorio de la línea de comandos del agente C000/C100.

El código está en el paquete agente/ (ver docs/ARQUITECTURA.md). Este archivo:
  - mantiene los comandos del README:
        python agente_c100.py listar | recolectar | analizar | evaluar | verificar
        (con --backend ninguno|ollama|mixto|hf|anthropic, --modelo y --pares-csv);
  - re-exporta las funciones y constantes que tenía antes del refactor, para que
    "import agente_c100" siga funcionando (servidor/estimar_servidor.py usa, por ejemplo,
    cargar_env, clasificar_metadatos, es_oculto, es_codigo, es_ajeno, extension y sin_cabecera).

Los valores que cambian en ejecución (límites MAX_* con Ollama, PARES_CSV con --pares-csv,
CACHE, RESULTADOS, REFERENCIA_CSV) no se re-exportan como copia: se leen en agente.config.
"""

from agente import config  # noqa: F401
from agente.externos import mla  # noqa: F401
from agente.cli import (  # noqa: F401
    configurar_logging,
    verificar,
    main,
)
from agente.config import (  # noqa: F401
    BASE,
    ELEMENTOS,
    OTROS,
    NO_C100,
    EXT_META,
    NOMBRES_META,
    MAX_JSON_META,
    MAX_META_BYTES,
    MAX_ARCHIVOS_META,
    MAX_POR_CARPETA,
    EXT_CODIGO,
    NOMBRES_AJENOS,
    EXT_AJENOS,
    NOMBRES_META_JSON,
    EXT_TEXTO_TABULAR,
    EXT_RECURSOS,
    MAX_RECURSOS,
    REORG,
    FRAGMENTOS,
    CODIGO,
    CITA,
    OTROS_ANALISIS,
    TEMPORAL_SUB,
    MAX_CABECERAS,
    BYTES_CABECERA,
    ajustar_limites_a_ollama,
    MODELOS_POR_DEFECTO,
    EXT_TABLA,
    UMBRAL_REPETIDAS,
    MAX_MB_FILAS,
    MAX_COMPARACIONES,
)
from agente.evaluacion.evaluar import (  # noqa: F401
    evaluar,
)
from agente.hf.cache import (  # noqa: F401
    dir_version,
)
from agente.hf.cliente import (  # noqa: F401
    _hf,
)
from agente.informe.par import (  # noqa: F401
    _celda,
    informe_par,
)
from agente.llm.backends import (  # noqa: F401
    semilla_ollama,
    _contexto_ssl,
    _post,
    llamar_modelo,
    comprobar_ollama,
)
from agente.llm.prompts import (  # noqa: F401
    DEFINICIONES,
    PROMPT_SISTEMA,
    contexto_version,
    prompt_extraccion,
    prompt_comparacion,
)
from agente.llm.respuestas import (  # noqa: F401
    extraer_json,
    preguntar,
    _lista_de_dicts,
    normalizar_cambios,
    licencia_normalizada,
    extraer_version,
)
from agente.pipeline import (  # noqa: F401
    analizar,
)
from agente.recoleccion.hechos_version import (  # noqa: F401
    hechos_version,
    diff_metadatos,
    lineas_cambiadas,
    tamano_real,
    datos_version,
)
from agente.recoleccion.historial import (  # noqa: F401
    historial_version,
)
from agente.recoleccion.inventario import (  # noqa: F401
    clasificar_metadatos,
    recolectar,
    recolectar_version,
    bajar_metadatos,
)
from agente.recoleccion.metadatos import (  # noqa: F401
    detectar_separador,
    nombre_sep,
    front_matter,
    textos_meta,
    sin_cabecera,
    MODALIDAD_EXT,
    _modalidades,
    detectar_decimal,
    es_readme,
    lineas_cabecera_readme,
)
from agente.reglas.cabecera_yaml import (  # noqa: F401
    CLAVES_YAML,
    CLAVES_PROPIAS,
    _licencia_norm,
    _configs,
    _clave_num,
    _buscar_clases,
    _tipo,
    _infos,
    regla_cabecera_yaml,
)
from agente.reglas.cita import (  # noqa: F401
    es_archivo_cita,
    MARCA_CITA,
    lineas_de_cita,
    regla_cita,
)
from agente.reglas.documentos import (  # noqa: F401
    regla_documentos,
)
from agente.reglas.fragmentacion import (  # noqa: F401
    patron_archivo,
    sin_extension,
    _abrir_dato,
    leer_columnas,
    _leer_columnas,
    _leer_tabla,
    filas_repetidas,
    columnas_version,
    tablas_version,
    regla_fragmentacion,
)
from agente.reglas.historial import (  # noqa: F401
    regla_historial,
)
from agente.reglas.inventario import (  # noqa: F401
    cambios_inventario,
)
from agente.reglas.modalidad import (  # noqa: F401
    regla_modalidad,
)
from agente.reglas.reorganizacion import (  # noqa: F401
    regla_reorganizacion,
)
from agente.reglas.separador import (  # noqa: F401
    CANON_SEP,
    PATRONES_SEP_DECL,
    separadores_declarados,
    regla_separador_extra,
)
from agente.reglas.tamano_real import (  # noqa: F401
    regla_tamano_real,
)
from agente.reglas.temporal import (  # noqa: F401
    ANIO,
    PATRONES_RANGO,
    PATRONES_FRECUENCIA,
    FREC,
    _PUB,
    _REC,
    _MUE,
    PATRONES_FREC_TEXTO,
    NORMA_FREC,
    UNIDADES,
    UNA_VEZ,
    _norma_frec,
    _numero,
    marcas_temporales,
    subtipo_temporal,
    regla_temporal,
)
from agente.taxonomia import (  # noqa: F401
    ETIQUETAS,
    NOMBRE_ETIQUETA,
    NODO,
    C110,
    C120,
    CONFIGS,
    ARBOL,
    FUERA_ESQUEMA,
    FILAS_ANADIDAS,
    nodo_c000,
)
from agente.util import (  # noqa: F401
    cargar_env,
    leer_pares,
    leer_texto,
    extension,
    carpeta,
    raiz_nombre,
    es_oculto,
    es_ajeno,
    es_codigo,
    _conj,
    _txt,
    _mb,
    _palabras,
    tiene_respaldo,
    aviso_final,
)


if __name__ == "__main__":
    main()
