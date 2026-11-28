"""
CÓDIGO REUTILIZADO DE MLAssetSelection
======================================
Repositorio: MLEvol/MLAssetSelection      Rama: main      Commit: 7f17a3f
Reutilizado en el agente C000/C100 con permiso del proyecto MLEvol (22-nov-2026); los asesores autorizan
incluirlo en mlevol_fork indicando su origen (esta cabecera y mlevol/README.md, "Código reutilizado de
MLAssetSelection"). Todo lo de MLAssetSelection está en ESTE archivo; las secciones 1-4 llevan su origen.

Origen de cada pieza y qué se adaptó:
  1. Normalización de idiomas a ISO 639-3
     Original: shared/utils/language_normalization.py (todo el módulo: LANGUAGE_CATEGORY, OTHER_CATEGORY,
       EXCLUDED_OTHER_LANGUAGE_TAGS, DEPRECATED_ISO_639_1, OTHER_LANGUAGES, DISCARDED_LANGUAGE_TAGS,
       OTHER_ACCEPTED_SOURCES, OTHER_UNAMBIGUOUS_THREE_LETTER, LanguageResolution, normalize_raw_value,
       resolve_language, resolve_other_as_language, is_discarded_tag, build_other_label, classify_tag y sus
       funciones internas).
     Adaptado: pycountry es opcional (import en un try; si falta, resolve_language devuelve None y el agente
       compara los idiomas en minúsculas, con un aviso); se quitó el docstring del módulo y las listas van en menos
       líneas.
       La lógica es la misma.
  2. Normalización de valores de etiquetas
     Original: shared/utils/insert_new_datasets/openml/populate_openml_staging_from_raw.py
       (CATEGORY_NAME_NORMALIZATION, NULL_LIKE_TAG_VALUES, CATEGORY_VALUE_ALIASES, _normalize_tag_value,
       _normalize_category_name, _normalize_value_for_category).
     Adaptado: solo se copiaron esas piezas (no ALLOWED_DATASET_TAG_CATEGORIES ni la carga a la base de datos);
       las listas van en menos líneas. La lógica es la misma.
  3. parse_tag ("categoría:valor")
     Original: shared/utils/insert_new_models/upsert_from_staging.py (parse_tag).
     Adaptado: nada (copiada sin cambios).
  4. Reintentos ante el límite de peticiones de Hugging Face
     Original: shared/utils/utils_funcs.py (decorador @retry de fetch_page) y
       shared/utils/commits/commit_operations.py (decorador @retry de fetch_commits_from_hf).
     Se mantiene: 5 intentos con espera exponencial (tenacity, multiplier=25, min=25, max=100: 25 s, 50 s, 100 s,
       100 s).
     Adaptado: (a) es una función genérica, llamar_hf(funcion, *args), en lugar de un decorador sobre cada
       función; (b) NO se reintentan los errores que no se arreglan esperando (repositorio inexistente, privado o
       "gated", archivo o revisión que no existe, 401/403/404): en el original RepositoryNotFoundError y
       GatedRepoError también se reintentaban porque heredan de HfHubHTTPError; (c) reconoce los errores de httpx
       (huggingface_hub >= 1.0; en la 2.x el módulo es httpx2) además de los de requests; (d) tenacity es
       opcional: sin él, una sola llamada.
  Las funciones del final (normalizar_idiomas, nombre_idioma, normalizar_licencia) son del agente: usan las piezas
  1 y 2 (normalizar_idiomas añade las etiquetas con región, como 'fr-FR' o 'pt_BR').

Si falta pycountry o tenacity, el agente sigue funcionando como antes (sin normalizar idiomas o sin reintentos).
"""

import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, Optional, Tuple

log = logging.getLogger("agente_c100")

try:
    import pycountry
except ImportError:          # sin pycountry: los idiomas se comparan como antes, en minúsculas
    pycountry = None

# =============================================================================
# 1. language_normalization.py (MLAssetSelection, sin cambios salvo el aviso si falta pycountry)
# =============================================================================
LANGUAGE_CATEGORY = "language"
OTHER_CATEGORY = "other"

EXCLUDED_OTHER_LANGUAGE_TAGS = {
    "ia", "ts", "sd", "mt", "pi", "os", "llm", "tts", "rag", "ner", "cv", "ml", "nlp", "ai", "moe", "gan",
    "vit", "vae", "jax", "lora", "code", "art", "map",
}

# Withdrawn ISO 639-1 codes
DEPRECATED_ISO_639_1 = {
    "iw": "he",  # Hebrew
    "in": "id",  # Indonesian
    "ji": "yi",  # Yiddish
    "jw": "jv",  # Javanese
    "mo": "ro",  # Moldavian -> Romanian
}

# Non-code values that still designate a language.
OTHER_LANGUAGES = {
    "multilingual": ("multilingual", "Multilingual"),
    "mul": ("multilingual", "Multilingual"),
}

# Tags that are discarded (und -> undetermined).
DISCARDED_LANGUAGE_TAGS = {"und"}

# Resolutions accepted for an 'other' tag: 2-letter code, language name and aliases. 3-letter values in 'other'
OTHER_ACCEPTED_SOURCES = {"iso639-1", "name", "alias"}

# Exception: 3-letter codes of major languages that are not ML acronyms, model or user names.
OTHER_UNAMBIGUOUS_THREE_LETTER = {"eng", "spa", "fra", "deu", "ita", "por", "rus", "zho", "jpn", "kor"}


@dataclass(frozen=True)
class LanguageResolution:
    value: str
    label: str
    source: str  # how it was resolved, used for logging
    common: bool = False  # True when the language has an ISO 639-1 (2-letter) code (~184 languages).


def normalize_raw_value(raw_value: Optional[str]) -> str:
    return (raw_value or "").strip().lower()


def _build_language_resolution(lang: Any, source: str) -> LanguageResolution:
    return LanguageResolution(
        value=lang.alpha_3.lower(), label=lang.name, source=source, common=hasattr(lang, "alpha_2")
    )


def _resolve_two_letter(code: str) -> Optional[LanguageResolution]:
    lang = pycountry.languages.get(alpha_2=code)
    if lang is not None:
        return _build_language_resolution(lang, "iso639-1")

    if code in DEPRECATED_ISO_639_1:
        lang = pycountry.languages.get(alpha_2=DEPRECATED_ISO_639_1[code])
        if lang is not None:
            return _build_language_resolution(lang, "iso639-1-deprecated")

    return _resolve_name(code)  # fallback for names of 2 letters (should be rare)


def _resolve_three_letter(code: str) -> Optional[LanguageResolution]:
    lang = pycountry.languages.get(alpha_3=code)
    if lang is not None:
        return _build_language_resolution(lang, "iso639-3")

    lang = pycountry.languages.get(bibliographic=code)
    if lang is not None:
        return _build_language_resolution(lang, "iso639-2b")

    family = pycountry.language_families.get(alpha_3=code)
    if family is not None:
        return _build_language_resolution(family, "iso639-5")

    return _resolve_name(code)  # fallback for names of 3 letters (should be rare)


def _resolve_name(value: str) -> Optional[LanguageResolution]:
    # Some values are slugified ('haitian-creole'). We try some variations.
    for candidate in dict.fromkeys((value, value.replace("-", " ").replace("_", " "))):
        try:
            return _build_language_resolution(pycountry.languages.lookup(candidate), "name")
        except LookupError:
            continue
    return None


def resolve_language(raw_value: Optional[str]) -> Optional[LanguageResolution]:
    """Resolve a raw language value to its canonical 3-letter code, or None if it is not a language."""
    if pycountry is None:
        return None
    return _resolve_normalized(normalize_raw_value(raw_value))


@lru_cache(maxsize=512)
def _resolve_normalized(value: str) -> Optional[LanguageResolution]:
    if not value:
        return None

    if value in OTHER_LANGUAGES:
        code, label = OTHER_LANGUAGES[value]
        return LanguageResolution(value=code, label=label, source="alias", common=True)

    if len(value) == 2:
        return _resolve_two_letter(value)
    if len(value) == 3:
        return _resolve_three_letter(value)
    return _resolve_name(value)


def resolve_other_as_language(raw_value: Optional[str]) -> Optional[LanguageResolution]:
    value = normalize_raw_value(raw_value)
    if value in EXCLUDED_OTHER_LANGUAGE_TAGS:
        return None
    if value in OTHER_UNAMBIGUOUS_THREE_LETTER:
        return resolve_language(value)
    resolution = resolve_language(value)
    if resolution is None or not resolution.common or resolution.source not in OTHER_ACCEPTED_SOURCES:
        return None
    return resolution


def is_discarded_tag(category_name: Optional[str], raw_value: Optional[str]) -> bool:
    """True for 'language'/'other' tags that must not be stored at all (e.g. 'und' = Undetermined)."""
    return (normalize_raw_value(category_name) in (LANGUAGE_CATEGORY, OTHER_CATEGORY)
            and normalize_raw_value(raw_value) in DISCARDED_LANGUAGE_TAGS)


def build_other_label(raw_value: Optional[str]) -> str:
    """Display label for a non-language tag ('text-generation' -> 'Text Generation')."""
    normalized = ((raw_value or "").strip().replace("_", " ").strip())
    return normalized.title() if normalized else "Unknown"


def classify_tag(category_name: str, raw_value: str) -> Tuple[str, str, str]:
    """
    Returns tuple of (category, value, label) for a tag. The category is normalized to 'language' or 'other'.
    - 'language' + valid language     -> ('language', 3-letter code, language name)
    - 'language' + not a language     -> ('other', value, title label)
    - 'other' + common language       -> ('language', 3-letter code, language name)
    - 'other' otherwise               -> ('other', value, title label)
    """
    category = normalize_raw_value(category_name)
    if category == LANGUAGE_CATEGORY:
        resolution = resolve_language(raw_value)
    elif category == OTHER_CATEGORY:
        resolution = resolve_other_as_language(raw_value)
    else:
        return category_name, raw_value, build_other_label(raw_value)

    if resolution:
        return LANGUAGE_CATEGORY, resolution.value, resolution.label
    return OTHER_CATEGORY, raw_value, build_other_label(raw_value)


# =============================================================================
# 2. Normalización de valores de etiquetas (populate_openml_staging_from_raw.py de MLAssetSelection)
# =============================================================================
CATEGORY_NAME_NORMALIZATION = {
    "licence": "license",
    "licenses": "license",
    "licences": "license",
    "languages": "language",
    "libraries": "library",
    "pipeline_tags": "pipeline_tag",
    "tasks": "pipeline_tag",
    "task": "pipeline_tag",
    "regions": "region",
}

NULL_LIKE_TAG_VALUES = {"null", "none", "nil", "na", "n/a", "nan", "undefined", "unknown"}

CATEGORY_VALUE_ALIASES: Dict[str, Dict[str, str]] = {
    "library": {
        "py_torch": "pytorch",
        "py-torch": "pytorch",
        "pytorch": "pytorch",
        "tensor_flow_1": "tf",
        "tensor_flow_2": "tf",
        "tensorflow": "tf",
    },
    "pipeline_tag": {
        "text-to-text-generation": "text2text-generation",
    },
    "license": {
        "llama-2-community-license": "llama2",
        "llama-3.1-community-license": "llama3.1",
        "llama-3.2-community-license": "llama3.2",
        "llama-3.3-community-license": "llama3.3",
        "other-specified-in-description": "other",
        "bigscience-open-rail-m-license": "bigscience-openrail-m",
        "attribution-noncommercial-4.0-international-cc-by-nc-4.0": "cc-by-nc-4.0",
    },
}


def _normalize_tag_value(raw_value: Any) -> str:
    text = str(raw_value or "").strip().strip("\"'").lower()
    if not text or text in NULL_LIKE_TAG_VALUES:
        return ""
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"[^a-z0-9._/+\-]", "", text)
    if not text or text in NULL_LIKE_TAG_VALUES:
        return ""
    return text


def _normalize_category_name(category: str) -> str:
    lowered = (category or "").strip().lower()
    return CATEGORY_NAME_NORMALIZATION.get(lowered, lowered)


def _normalize_value_for_category(category_name: str, value: str) -> str:
    aliases = CATEGORY_VALUE_ALIASES.get(category_name, {})
    return aliases.get(value, value)


# =============================================================================
# 3. parse_tag (upsert_from_staging.py de MLAssetSelection)
# =============================================================================
def parse_tag(raw_tag: str) -> Tuple[Optional[str], str]:
    """
    If raw_tag looks like 'category:value', split it.
    Otherwise, default category_name = None.
    """
    if ":" in raw_tag:
        category_name, tag_value = raw_tag.split(":", 1)
        return category_name, tag_value
    return None, raw_tag


# =============================================================================
# 4. Reintentos ante el límite de peticiones de Hugging Face
# =============================================================================
INTENTOS = 5
ESPERA = dict(multiplier=25, min=25, max=100)   # 25 s, 50 s, 100 s, 100 s: cubre el bloqueo de 5 min de HF


def _es_transitorio(exc: BaseException) -> bool:
    """¿Se arregla esperando? Sí: 429, errores 5xx, cortes de red. No: no existe, privado, gated, sin permiso."""
    try:
        from huggingface_hub.utils import (EntryNotFoundError, GatedRepoError, HfHubHTTPError,
                                           RepositoryNotFoundError, RevisionNotFoundError)
    except ImportError:
        HfHubHTTPError = ()
        EntryNotFoundError = GatedRepoError = RepositoryNotFoundError = RevisionNotFoundError = ()
    # (22-nov) huggingface_hub >= 1.0 usa httpx (en 2.x el módulo se llama httpx2), no requests.
    # requests y httpx son opcionales: solo se usan sus excepciones si están instalados.
    try:
        import requests
        red_requests = (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
        http_requests = (requests.exceptions.HTTPError,)
    except ImportError:
        red_requests = http_requests = ()
    try:
        import httpx2 as httpx
    except ImportError:
        try:
            import httpx
        except ImportError:
            httpx = None
    red_httpx = (httpx.TransportError,) if httpx else ()
    http_httpx = (httpx.HTTPStatusError,) if httpx else ()
    if RepositoryNotFoundError and isinstance(exc, (RepositoryNotFoundError, GatedRepoError,
                                                    RevisionNotFoundError, EntryNotFoundError)):
        return False
    if isinstance(exc, red_requests + red_httpx + (ConnectionError, TimeoutError)):
        return True
    respuesta = getattr(exc, "response", None)
    estado = getattr(respuesta, "status_code", None)
    if isinstance(exc, http_requests + http_httpx) or (HfHubHTTPError and isinstance(exc, HfHubHTTPError)):
        return estado is None or estado == 429 or estado >= 500
    return "429" in str(exc) or "rate limit" in str(exc).lower()


def llamar_hf(funcion, *args, **kwargs):
    """Llama a una función de huggingface_hub con reintentos (si tenacity está instalado)."""
    try:
        from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential
    except ImportError:
        return funcion(*args, **kwargs)

    def _aviso(estado):
        log.info(f"    Hugging Face respondió {type(estado.outcome.exception()).__name__}; "
              f"reintento {estado.attempt_number} de {INTENTOS - 1} en "
              f"{estado.next_action.sleep if estado.next_action else 0:.0f} s")

    for intento in Retrying(stop=stop_after_attempt(INTENTOS), wait=wait_exponential(**ESPERA),
                            retry=retry_if_exception(_es_transitorio), before_sleep=_aviso, reraise=True):
        with intento:
            return funcion(*args, **kwargs)


# =============================================================================
# Funciones que usa el agente
# =============================================================================
_avisado = False


def normalizar_idiomas(valores):
    """Conjunto de idiomas en ISO 639-3 ('en', 'eng', 'English' -> 'eng'); 'und' se descarta.
    Lo que no es un idioma se deja en minúsculas. Sin pycountry, solo minúsculas (como antes)."""
    global _avisado
    if pycountry is None and not _avisado:
        log.info("    aviso: falta pycountry (pip install pycountry); los idiomas no se normalizan a ISO 639-3")
        _avisado = True
    salida = set()
    for v in valores or []:
        crudo = normalize_raw_value(str(v))
        if not crudo or is_discarded_tag(LANGUAGE_CATEGORY, crudo):
            continue
        r = resolve_language(crudo)
        # (agente) etiquetas BCP-47 con región, como 'fr-FR' o 'pt_BR': se usa el idioma
        if r is None and re.fullmatch(r"[a-z]{2,3}[-_][a-z0-9]{2,8}", crudo):
            r = resolve_language(re.split(r"[-_]", crudo)[0])
        salida.add(r.value if r else crudo)
    return salida


def nombre_idioma(codigo):
    r = resolve_language(codigo)
    return f"{codigo} ({r.label})" if r else codigo


def normalizar_licencia(valor):
    """Valor de licencia con la normalización y los alias de MLAssetSelection
    ('Llama 2 Community License' -> 'llama2', 'other-specified-in-description' -> 'other')."""
    v = _normalize_tag_value(valor)
    return _normalize_value_for_category("license", v) if v else str(valor or "").strip().lower()
