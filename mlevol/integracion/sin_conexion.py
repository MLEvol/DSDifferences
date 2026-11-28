"""
Guardia del modo sin conexión del agente (la de servidor/medir_agente.py --offline, más el manifiesto).

  - HF_HUB_OFFLINE=1 lo pone comun.preparar_entorno() antes de importar huggingface_hub;
  - un audit hook corta las conexiones (socket.getaddrinfo y socket.connect) que no van a localhost ni al host de
    OLLAMA_URL;
  - toda petición que huggingface_hub rechaza por estar sin conexión (OfflineModeIsEnabled,
    LocalEntryNotFoundError) en una llamada que pasa por agente.hf.cliente._hf se convierte en IntentoDeConexion
    (BaseException): no la tragan los try/except del agente ni la reintenta tenacity, y el par se marca como error;
  - EXCEPTO lo que el manifiesto apunta como fallido en la descarga (el agente con conexión tampoco lo pudo bajar):
    entonces falla con un error normal y el agente sigue como habría seguido con conexión.
Son cambios en memoria de este proceso; ningún archivo del agente cambia. El audit hook no se puede quitar:
las pruebas lo usan en un subproceso.
"""
import ipaddress
import os
import socket
import sys
from urllib.parse import urlparse


class IntentoDeConexion(BaseException):
    """Un intento de conexión sin conexión. Hereda de BaseException para que no lo atrapen los
    `except Exception` del agente ni lo reintente tenacity: corta el par en el acto."""


class FallidoConConexion(RuntimeError):
    """Lo mismo que falló con conexión al descargar: el agente lo trata como entonces."""


class Guardia:
    def __init__(self):
        self.intentos = []           # intentos del par en curso (se vacía antes de cada par)
        self.permitidos = {"meta": set(), "datos": set(), "historial": set()}
        self.instalada = False

    def nuevo_par(self, permitidos=None):
        self.intentos = []
        self.permitidos = permitidos or {"meta": set(), "datos": set(), "historial": set()}

    # ------------------------------------------------------------------
    def instalar_audit_hook(self):
        """Solo se permiten conexiones a localhost y al host de OLLAMA_URL."""
        host_ollama = urlparse(os.environ.get("OLLAMA_URL", "http://localhost:11434")).hostname or "localhost"
        permitidos = {"localhost", "127.0.0.1", "::1", host_ollama}
        try:
            permitidos |= {i[4][0] for i in socket.getaddrinfo(host_ollama, None)}
        except OSError:
            pass

        def es_local(host):
            host = (host.decode() if isinstance(host, bytes) else str(host)).strip("[]")
            if host in permitidos:
                return True
            try:
                return ipaddress.ip_address(host.split("%")[0]).is_loopback
            except ValueError:
                return False

        guardia = self

        def hook(evento, args):
            if evento == "socket.getaddrinfo":
                host = args[0]
            elif evento == "socket.connect":
                direccion = args[1]
                if not isinstance(direccion, tuple):       # socket de Unix: no es red
                    return
                host = direccion[0]
            else:
                return
            if host is not None and not es_local(host):
                msg = f"{evento} a {host}"
                guardia.intentos.append(msg)
                raise IntentoDeConexion(msg)

        sys.addaudithook(hook)

    def _clave(self, funcion, a, k):
        """(tipo, sha, ruta) de una llamada del agente a Hugging Face, si se reconoce."""
        nombre = getattr(funcion, "__name__", "")
        if nombre == "hf_hub_download":
            ruta = k.get("filename") or (a[1] if len(a) > 1 else None)
            tipo = "datos" if "datos" in str(k.get("local_dir", "")).replace("\\", "/").split("/")[-1:] else "meta"
            return tipo, k.get("revision"), ruta
        if nombre == "_leer_columnas" and len(a) >= 4:      # (par, lado, h, ruta, fs_cache)
            return "datos", a[2]["inv"]["sha"], a[3]
        return None

    def vigilar_cliente(self, cliente):
        """Envuelve agente.hf.cliente.mla.llamar_hf (por donde pasa _hf)."""
        from huggingface_hub.errors import LocalEntryNotFoundError, OfflineModeIsEnabled
        guardia = self
        mla = cliente.mla

        class Vigilado:
            def llamar_hf(self, funcion, *a, **k):
                def llamada(*a2, **k2):
                    try:
                        return funcion(*a2, **k2)
                    except (OfflineModeIsEnabled, LocalEntryNotFoundError) as e:
                        clave = guardia._clave(funcion, a2, k2)
                        if clave and (clave[1], clave[2]) in guardia.permitidos.get(clave[0], set()):
                            raise FallidoConConexion(f"{clave[2]}: tampoco se pudo bajar con conexión") from e
                        texto = f"agente: {type(e).__name__}: {e}"[:200]
                        guardia.intentos.append(texto)
                        raise IntentoDeConexion(texto) from e
                return mla.llamar_hf(llamada, *a, **k) if mla else llamada(*a, **k)

        cliente.mla = Vigilado()

    def vigilar_historial(self, pipeline):
        """El historial que no se pudo leer con conexión tampoco se lee sin ella (el agente sigue sin él)."""
        orig = pipeline.historial_version
        guardia = self

        def historial(par, lado, h):
            from agente.hf.cache import dir_version
            if not (dir_version(par, lado) / "historial.json").exists() and \
                    h["inv"]["sha"] in guardia.permitidos.get("historial", set()):
                return None
            return orig(par, lado, h)

        pipeline.historial_version = historial

    def instalar(self):
        """Todo lo anterior (una vez por proceso)."""
        if self.instalada:
            return
        from agente import pipeline
        from agente.hf import cliente
        self.vigilar_cliente(cliente)
        self.vigilar_historial(pipeline)
        self.instalar_audit_hook()
        self.instalada = True
