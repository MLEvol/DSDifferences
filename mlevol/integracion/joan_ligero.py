"""
Carga LIGERA de la herramienta de Joan: sus funciones REALES de las Fases 0 y 1 sin cargar numpy, pandas ni scipy.
La usa la descarga masiva (`python -m mlevol masiva`, integracion/masiva.py), también en el servidor de descarga,
donde esos módulos matan el proceso ("Illegal instruction").

Por qué funciona (decisión del 7-dic, mlevol/docs/descarga_masiva.md):
  - Lo que hace falta de Joan es el listado (`iter_all_dataset_ids`, `listing_metadata`), la Fase 0 por dataset
    (`classify_dataset` y sus auxiliares), la Fase 1 por dataset (`extract_versions_for_dataset` y sus auxiliares) y
    el embudo (`compute_funnel_stats`). Nada de eso usa pandas ni el motor de comparación.
  - Pero eligibility_scan.py importa `pandas`, `diffengine.pairs` (motor: numpy, pandas, scipy) y
    `diffengine.output` (pandas), y version_extractor.py importa `pandas`. Es solo al importar.
  - Así que, antes de importar los dos módulos, se ponen en sys.modules SUSTITUTOS de esos tres módulos (y de
    `dotenv` si no está instalado: el token lo lee `cargar_token`). Acceder a un atributo de un sustituto da un
    marcador (las anotaciones como `pd.DataFrame` se evalúan al definir la función); USARLO (llamarlo, iterarlo…)
    para el proceso con código 3 y la traza (bloqueador.abortar_uso), con os._exit: ningún `except Exception` de
    Joan lo convierte en una fila con status=error.
  - El bloqueador de imports sigue activo para todo lo demás (numpy, pandas reales, pyarrow, scipy…).
Ningún archivo de Joan cambia. comprobar_upstream.py comprueba que sigue siendo posible (imports permitidos y que
las funciones que se usan no tocan pandas ni el motor) y prueba esta carga en un subproceso.

Solo biblioteca estándar (más lo que importen los módulos de Joan: huggingface_hub, httpx, tqdm).
"""
import importlib.machinery
import importlib.util
import logging
import os
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace

from integracion import bloqueador, rutas

# Módulos de Joan que se importan de verdad (nombres completos, para el bloqueador)
PERMITIDOS = ("eligibility_scan", "version_extractor", "diffengine", "diffengine.datafiles", "diffengine.config")
# Módulos que importan eligibility_scan.py y version_extractor.py y que las Fases 0 y 1 no usan
SUSTITUIDOS = ("pandas", "diffengine.pairs", "diffengine.output")
TOKEN_FICTICIO = "masiva-sin-token"           # solo en memoria, para `estado`/`muestra`/`comprobar` sin HF_TOKEN


class Ausente:
    """Marcador de un atributo de un módulo sustituido: existe (se puede nombrar), pero usarlo para el proceso."""
    __slots__ = ("_nombre",)

    def __init__(self, nombre):
        object.__setattr__(self, "_nombre", nombre)

    def __getattr__(self, atributo):
        if atributo.startswith("__") and atributo.endswith("__"):
            raise AttributeError(atributo)
        return Ausente(f"{self._nombre}.{atributo}")

    def __setattr__(self, atributo, valor):
        bloqueador.abortar_uso(f"{self._nombre}.{atributo} = …")

    def __repr__(self):
        return f"<sustituto de {self._nombre}>"

    def _usar(self, *a, **k):
        bloqueador.abortar_uso(self._nombre)

    __call__ = __iter__ = __len__ = __bool__ = __getitem__ = __contains__ = __enter__ = _usar
    __add__ = __sub__ = __mul__ = __truediv__ = __lt__ = __le__ = __gt__ = __ge__ = _usar

    def __mro_entries__(self, bases):
        bloqueador.abortar_uso(f"{self._nombre} (como clase base)")


def modulo_sustituto(nombre):
    """Un módulo cuyo cualquier atributo es un marcador `Ausente`."""
    m = types.ModuleType(nombre, f"Sustituto de {nombre} (integracion/joan_ligero.py): usarlo para el proceso.")
    m.__spec__ = importlib.machinery.ModuleSpec(nombre, None)
    setattr(m, bloqueador.MARCA_SUSTITUTO, True)

    def __getattr__(atributo):
        if atributo.startswith("__") and atributo.endswith("__"):
            raise AttributeError(atributo)
        return Ausente(f"{nombre}.{atributo}")

    m.__getattr__ = __getattr__
    return m


def dotenv_inerte():
    """`dotenv` mínimo (el venv ligero no lo tiene): el token ya lo cargó `cargar_token`."""
    m = types.ModuleType("dotenv", "Sustituto de python-dotenv (integracion/joan_ligero.py): load_dotenv no hace nada.")
    m.__spec__ = importlib.machinery.ModuleSpec("dotenv", None)
    setattr(m, bloqueador.MARCA_SUSTITUTO, True)
    m.load_dotenv = lambda *a, **k: False
    return m


def _leer_env(ruta):
    """Las variables de un .env, sin sobrescribir las que ya hay (como agente.util.cargar_env)."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip('"').strip("'"))


def cargar_token(ficticio=False):
    """HF_TOKEN del entorno o de mlevol/.env, ./.env o <raíz del repositorio>/.env (nunca se muestra).

    :param ficticio: si no hay, poner uno ficticio en memoria (para lo que no se conecta).
    :return: True si hay un token de verdad."""
    for ruta in (rutas.MLEVOL / ".env", Path.cwd() / ".env", rutas.RAIZ_REPO / ".env"):
        _leer_env(ruta)
    hay = bool(os.environ.get("HF_TOKEN")) and os.environ.get("HF_TOKEN") != TOKEN_FICTICIO
    if not hay and ficticio:
        os.environ["HF_TOKEN"] = TOKEN_FICTICIO
    return hay


def cargar(ficticio=False):
    """Importa eligibility_scan, version_extractor y errors de Joan con los sustitutos. Antes:
    bloqueador.instalar(permitidos=PERMITIDOS) (lo hace `python -m mlevol masiva`) y, si va a conectarse,
    comun.preparar_entorno (caché de HF).

    :param ficticio: sin HF_TOKEN, usar uno ficticio en lugar de parar (eligibility_scan hace sys.exit sin token).
    :return: SimpleNamespace(es, ve, errors, token_real)."""
    bloqueador.instalar(permitidos=PERMITIDOS)
    rutas.preparar_sys_path(joan=True)
    real = cargar_token(ficticio)
    if not real and not ficticio:
        raise SystemExit("No hay HF_TOKEN (ni en el entorno ni en mlevol/.env, ./.env o .env de la raíz). Crea el "
                         ".env con HF_TOKEN=… (no lo muestres).")
    for nombre in SUSTITUIDOS:
        actual = sys.modules.get(nombre)
        if actual is None:
            sys.modules[nombre] = modulo_sustituto(nombre)
        elif not bloqueador.es_sustituto(actual):
            raise SystemExit(f"{nombre} ya estaba cargado de verdad: la carga ligera tiene que ir antes.")
    if "dotenv" not in sys.modules and importlib.util.find_spec("dotenv") is None:
        sys.modules["dotenv"] = dotenv_inerte()
    escribir = sys.dont_write_bytecode
    sys.dont_write_bytecode = True                     # no dejar __pycache__ en src/ de Joan
    try:
        import diffengine
        diffengine.pairs = sys.modules["diffengine.pairs"]
        diffengine.output = sys.modules["diffengine.output"]
        import errors
        import eligibility_scan as es
        import version_extractor as ve
    finally:
        sys.dont_write_bytecode = escribir
    for nombre, valor in (("pandas", es.pd), ("diffengine.pairs", es.pairs), ("pandas", ve.pd)):
        if not bloqueador.es_sustituto(valor):
            raise SystemExit(f"La carga ligera no sustituyó {nombre}: revisa integracion/joan_ligero.py.")
    for nombre in ("httpx", "httpcore"):               # sin una línea por petición en el registro
        logging.getLogger(nombre).setLevel(logging.WARNING)
    return SimpleNamespace(es=es, ve=ve, errors=errors, token_real=real)


class Limitador:
    """Como mucho `por_minuto` peticiones por minuto entre todos los hilos (espaciadas por igual). Cuenta las
    peticiones. por_minuto <= 0: sin límite (solo cuenta)."""

    def __init__(self, por_minuto):
        self.intervalo = 60.0 / por_minuto if por_minuto and por_minuto > 0 else 0.0
        self.lock = threading.Lock()
        self.proxima = 0.0
        self.contador = 0
        self.espera_total = 0.0

    def esperar(self):
        with self.lock:
            ahora = time.monotonic()
            turno = max(ahora, self.proxima)
            self.proxima = turno + self.intervalo
            self.contador += 1
            espera = turno - ahora
            self.espera_total += espera
        if espera > 0:
            time.sleep(espera)

    def envolver(self, funcion):
        def limitada(*a, **k):
            self.esperar()
            return funcion(*a, **k)
        return limitada


def limitar_peticiones(errors_mod, limitador):
    """Cada intento de errors.with_retry (todas las llamadas a la API de las Fases 0 y 1 de Joan) pasa por el
    limitador. Los reintentos con espera ante 429 y errores de red siguen siendo los de Joan."""
    original = errors_mod.with_retry
    if getattr(original, "_limitada_mlevol", False):
        original = original._original_mlevol

    def with_retry(fn, *args, **kwargs):
        return original(limitador.envolver(fn), *args, **kwargs)

    with_retry._limitada_mlevol = True
    with_retry._original_mlevol = original
    errors_mod.with_retry = with_retry
    return with_retry
