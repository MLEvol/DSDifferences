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


def serializar_fallos(errors_mod, lock=None):
    """errors.append_failure_row con un cerrojo. Joan lo llama desde los hilos de la Fase 0 (y la Fase 1) y cada
    llamada abre failures.csv en modo "a" sin cerrojo: dos escrituras a la vez pueden pisarse y dejar una fila partida
    (pasó en la Fase 0 de srv_a_fork del 25-nov: la fila de un dataset quedó reducida a su cola, y dbt la rechazó).
    Joan lo llama como atributo del módulo (errors.append_failure_row), así que basta con sustituirlo aquí; ningún
    archivo de Joan cambia. Instalarlo dos veces no lo envuelve dos veces."""
    original = errors_mod.append_failure_row
    if getattr(original, "_serializada_mlevol", False):
        return original
    lock = lock or threading.Lock()

    def append_failure_row(*a, **k):
        with lock:
            return original(*a, **k)

    append_failure_row._serializada_mlevol = True
    append_failure_row._original_mlevol = original
    errors_mod.append_failure_row = append_failure_row
    return append_failure_row


def limitar_agente(limitador, antes=None):
    """Todas las llamadas del agente a Hugging Face por el limitador: las de la descarga (Descargador._hf) y las de
    dentro del agente (recolectar, historial, metadatos, leer_columnas con HfFileSystem, _leer_tabla). Todas pasan
    por agente.hf.cliente._hf, que llama a `mla.llamar_hf` (los reintentos de MLAssetSelection) leyendo `mla` del
    módulo cliente en cada llamada: aquí se sustituye esa referencia por una que, en CADA INTENTO, espera turno en el
    limitador (y cuenta) y llama a `antes()` (el Vigilante del par en curso). Como limitar_peticiones con Joan.
    Ningún archivo del agente cambia.

    :param limitador: Limitador (el mismo de la Fase 0/1).
    :param antes: función sin argumentos o None; se puede cambiar después (`.antes` del objeto devuelto).
    :return: el sustituto de `mla` (con .limitador, .antes y ._original_mlevol)."""
    from agente.hf import cliente
    actual = cliente.mla
    if getattr(actual, "_limitada_mlevol", False):
        actual.limitador, actual.antes = limitador, antes
        return actual
    sustituto = SimpleNamespace(_limitada_mlevol=True, _original_mlevol=actual, limitador=limitador, antes=antes)

    def llamar_hf(funcion, *args, **kwargs):
        def intento(*a, **k):
            if sustituto.limitador is not None:
                sustituto.limitador.esperar()
            if sustituto.antes is not None:
                sustituto.antes()
            return funcion(*a, **k)
        if sustituto._original_mlevol is not None:
            return sustituto._original_mlevol.llamar_hf(intento, *args, **kwargs)
        return intento(*args, **kwargs)

    sustituto.llamar_hf = llamar_hf
    cliente.mla = sustituto
    return sustituto


class MedidorHttp:
    """Cuenta las peticiones HTTP de verdad que hace huggingface_hub (un gancho del cliente httpx): las de la API
    (/api/…, la cuota de 1000 cada 5 min de los 429) y las demás (/resolve/…, árboles de archivos, CDN), con las de
    la API por ventanas fijas de 5 minutos. No limita nada: sirve para ver con datos si el limitador, que cuenta
    LLAMADAS (una llamada puede hacer varias peticiones), deja margen. No ve git (Fase 0) ni hf_xet."""
    VENTANA = 300

    def __init__(self, reloj=time.time):
        self.lock = threading.Lock()
        self.reloj = reloj
        self.api = self.otras = 0
        self.ventanas = {}
        self.activo = False

    def anotar(self, request):
        ruta = request.url.path or ""
        with self.lock:
            if ruta.startswith("/api/"):
                self.api += 1
                v = int(self.reloj() // self.VENTANA)
                self.ventanas[v] = self.ventanas.get(v, 0) + 1
            else:
                self.otras += 1

    def foto(self):
        with self.lock:
            return {"http_api": self.api, "http_otras": self.otras, "t": self.reloj()}

    def resumen_desde(self, foto):
        """Peticiones desde una foto y la ventana de 5 min con más peticiones a la API en ese tiempo."""
        ahora = self.foto()
        with self.lock:
            v0, v1 = int(foto["t"] // self.VENTANA), int(ahora["t"] // self.VENTANA)
            maximo = max((n for v, n in self.ventanas.items() if v0 <= v <= v1), default=0)
        return {"http_api": ahora["http_api"] - foto["http_api"], "http_otras": ahora["http_otras"] - foto["http_otras"],
                "http_api_max_5min": maximo, "http_medido": self.activo}


def medir_http(medidor):
    """Instala el gancho de MedidorHttp en el cliente que huggingface_hub comparte (set_client_factory sobre su fábrica
    por defecto, la de 1.18.0). Si esta versión no la tiene, no mide (medidor.activo queda False). Devuelve
    medidor.activo."""
    try:
        from huggingface_hub import set_client_factory
        from huggingface_hub.utils import _http
        base = _http.default_client_factory
    except Exception:
        return False

    def fabrica():
        cliente = base()
        ganchos = dict(cliente.event_hooks)
        ganchos["request"] = list(ganchos.get("request", [])) + [medidor.anotar]
        cliente.event_hooks = ganchos
        return cliente

    set_client_factory(fabrica)
    medidor.activo = True
    return True
