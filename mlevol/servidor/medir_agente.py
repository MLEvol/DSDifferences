#!/usr/bin/env python3
"""
Mide cuánto tarda el agente C000/C100 en los MISMOS pares que comparó la herramienta de Joan.

Lee los pares de una medición de medir_joan.py (pares_joan.csv) o de cualquier versions*.csv de Joan (con la
misma regla que su version_pairs). Para cada par, cronometra por separado:
  - recolectar: bajar de Hugging Face la lista de archivos y los metadatos de las dos versiones;
  - analizar: hechos, modelo (según --backend), reglas e informe. Incluye la bajada de datos que hace la regla de
    fragmentación.
Los pares que Joan dejó como too_large (más de 500 MB entre las dos versiones) no se analizan, salvo con
--incluir-grandes; salen contados aparte.

No toca cache/ ni resultados/ del agente: config.CACHE y config.RESULTADOS se redirigen a la carpeta de la
medición, como hacen los tests. La caché de la recolección se comparte entre backends: el tiempo de recolectar
se mide la primera vez y los backends siguientes solo miden analizar.

Uso, desde la carpeta del agente (Git Bash):
    venv/Scripts/python -u servidor/medir_agente.py --medicion srv_a --backend ninguno
    venv/Scripts/python -u servidor/medir_agente.py --medicion srv_a --backend ollama --modelo qwen2.5:7b
    venv/Scripts/python -u servidor/medir_agente.py --medicion srv_a --backend mixto --modelo qwen2.5:7b
(mixto: reglas en todos los pares y Ollama solo en los pares con texto de metadatos cambiado; ver
agente/llm/mixto.py.)

Escribe en servidor/resultados/medicion/<etiqueta>/agente/:
    cache/                       lo recolectado (cache/<par>/A y B)
    resultados_<backend>/        informes y respuestas del modelo de cada backend
    pares.csv                    los pares en el formato del agente
    tiempos_agente.csv           una fila por par y backend; con cualquier backend, texto_metadatos_cambia (sí/no),
                                 usa_modelo (sí/no) y seg_modelo (segundos de las llamadas al modelo)
    registro_agente.txt          lo que sale en pantalla
Se puede cortar y volver a lanzar: los pares ya medidos con ese backend se saltan.

--offline (servidor de GPU, sobre la caché que bajó descargar_pares.py en el servidor de descarga y se copió aquí):
    HF_HUB_OFFLINE=1, no recolecta y cronometra solo analizar, en agente/tiempos_agente_offline.csv (informes en
    resultados_<backend>_offline/). Cualquier intento de conexión cuenta como error del par y lo corta en el acto:
      - un audit hook corta las conexiones (socket.getaddrinfo y socket.connect) que no van a localhost ni al
        host de OLLAMA_URL;
      - se anota toda petición que huggingface_hub rechaza por estar sin conexión (OfflineModeIsEnabled,
        LocalEntryNotFoundError), y en las llamadas que pasan por agente.hf.cliente._hf se convierte en
        IntentoDeConexion (BaseException): así no la tragan los try/except del agente ni la reintenta tenacity
        (25 s, 50 s, 100 s…). Es un cambio en memoria de este proceso; ningún archivo del agente cambia.
"""
import argparse
import csv
import ipaddress
import os
import re
import socket
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _medicion_comun as mc  # noqa: E402

sys.path.insert(0, str(mc.RAIZ))

CAMPOS_TIEMPOS = ["par", "repo", "version_a", "version_b", "backend", "modelo", "estado_joan", "origen",
                  "horas_entre", "recolectado_ahora", "seg_recolectar", "seg_analizar", "seg_total", "estado",
                  "error", "n_cambios", "fecha", "texto_metadatos_cambia", "usa_modelo", "seg_modelo"]
CAMPOS_OFFLINE = CAMPOS_TIEMPOS + ["intento_conexion", "maquina"]


def preparar_csv(ruta, campos):
    """Crea el CSV de tiempos con su cabecera o, si existe con una cabecera antigua (sin las columnas nuevas), lo
    reescribe con la cabecera actual: las filas antiguas quedan con esas columnas vacías."""
    if not ruta.exists():
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=campos).writeheader()
        return
    with open(ruta, newline="", encoding="utf-8") as f:
        lector = csv.DictReader(f)
        cabecera, filas = lector.fieldnames or [], list(lector)
    if cabecera == campos:
        return
    extra = [c for c in cabecera if c not in campos]
    mc.escribir_csv(ruta, filas, campos + extra)
    print(f"{ruta.name}: cabecera actualizada (columnas nuevas: {', '.join(c for c in campos if c not in cabecera)})")


# ================================================================================
# vigilante del modo --offline
# ================================================================================
class IntentoDeConexion(BaseException):
    """Un intento de conexión en el modo --offline. Hereda de BaseException para que no lo atrapen los
    `except Exception` del agente ni lo reintente tenacity: corta el par en el acto."""


INTENTOS = []          # intentos del par en curso (se vacía antes de cada par)


def instalar_vigilante():
    """Audit hook: solo se permiten conexiones a localhost y al host de OLLAMA_URL."""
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
            INTENTOS.append(msg)
            raise IntentoDeConexion(msg)

    sys.addaudithook(hook)


def vigilar_hf(cliente):
    """Anota cada petición que huggingface_hub rechaza sin conexión y corta las llamadas que pasan por _hf."""
    from huggingface_hub.errors import LocalEntryNotFoundError, OfflineModeIsEnabled
    for clase in (OfflineModeIsEnabled, LocalEntryNotFoundError):
        original = clase.__init__

        def init(self, *a, _original=original, _clase=clase.__name__, **k):
            INTENTOS.append(f"{_clase}: {str(a[0]) if a else ''}"[:200])
            _original(self, *a, **k)

        clase.__init__ = init
    mla = cliente.mla

    class Vigilado:
        def llamar_hf(self, funcion, *a, **k):
            def llamada(*a2, **k2):
                try:
                    return funcion(*a2, **k2)
                except (OfflineModeIsEnabled, LocalEntryNotFoundError) as e:
                    raise IntentoDeConexion(f"{type(e).__name__}: {e}"[:200]) from e
            return mla.llamar_hf(llamada, *a, **k) if mla else llamada(*a, **k)

    cliente.mla = Vigilado()


def estados_joan(medicion):
    """El estado de Joan de cada par cuando pares_joan.csv no lo tiene (pares elegidos con
    --skip-classification): del análisis sin conexión o, si no lo hay, de la descarga."""
    out = {}
    for ruta, col in ((medicion / "descarga" / "tiempos_descarga.csv", "estado_joan"),
                      (medicion / "tiempos_joan_analisis.csv", "estado")):
        if ruta.exists():
            for r in mc.leer_csv(ruta):
                if r.get("par"):
                    out[r["par"]] = r[col]
    return out


def pares_de_entrada(medicion, versiones):
    """Los pares: de pares_joan.csv de la medición o, con --versiones, de un versions*.csv de Joan."""
    if versiones:
        filas = mc.leer_csv(versiones)
        return [{"par": f"J{i:04d}", "repo": ds, "version_a": a["commit_sha"], "version_b": b["commit_sha"],
                 "etiqueta_a": a.get("version_label", ""), "etiqueta_b": b.get("version_label", ""),
                 "origen": b.get("version_source", ""),
                 "horas_entre": mc.horas_entre(a.get("commit_date"), b.get("commit_date")),
                 "estado_joan": "sin_estado"}
                for i, (ds, a, b) in enumerate(mc.pares_de_versiones(filas), 1)]
    ruta = medicion / "pares_joan.csv"
    if not ruta.exists():
        sys.exit(f"No encuentro {ruta}. Ejecuta antes servidor/medir_joan.py (o usa --versiones).")
    return mc.leer_csv(ruta)


def ya_medidos(ruta, backend, modelo):
    if not ruta.exists():
        return set()
    return {r["par"] for r in mc.leer_csv(ruta) if r["backend"] == backend and r["modelo"] == (modelo or "")
            and r["estado"] == "ok"}


def main():
    p = argparse.ArgumentParser(description="Mide el agente en los pares de una medición de Joan.")
    p.add_argument("--medicion", required=True, help="etiqueta (srv_a) o carpeta de la medición")
    p.add_argument("--versiones", default=None, help="en lugar de pares_joan.csv, un versions*.csv de Joan")
    p.add_argument("--backend", default="ninguno", choices=["ninguno", "ollama", "mixto", "hf", "anthropic"],
                   help="mixto: reglas en todos los pares y Ollama solo en los pares con texto de metadatos cambiado")
    p.add_argument("--modelo", default=None)
    p.add_argument("--incluir-grandes", action="store_true", help="analizar también los pares too_large de Joan")
    p.add_argument("--max-pares", type=int, default=None, help="como mucho estos pares (pruebas)")
    p.add_argument("--rehacer", action="store_true", help="volver a medir los pares ya medidos con este backend")
    p.add_argument("--offline", action="store_true",
                   help="sin conexión, sobre la caché copiada del servidor de descarga (descargar_pares.py); solo analizar")
    p.add_argument("--raiz-mediciones", default=None,
                   help="carpeta con las mediciones (por defecto, servidor/resultados/medicion)")
    args = p.parse_args()

    medicion = mc.carpeta_medicion(args.medicion, args.raiz_mediciones)
    base = medicion / "agente"
    base.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    if args.offline:
        if args.backend not in ("ninguno", "ollama", "mixto"):
            sys.exit("--offline solo con --backend ninguno, ollama o mixto (los demás necesitan internet).")
        os.environ["HF_HUB_OFFLINE"] = "1"                # antes de importar huggingface_hub
    mc.registrar_salida(base / "registro_agente.txt")

    from agente import config
    from agente.cli import configurar_logging
    from agente.config import MODELOS_POR_DEFECTO, ajustar_limites_a_ollama
    from agente.llm.backends import comprobar_ollama
    from agente.llm.mixto import si_no
    from agente.pipeline import analizar
    from agente.recoleccion.inventario import recolectar
    from agente.hf.cache import dir_version
    from agente.util import cargar_env

    configurar_logging()
    cargar_env()                       # HF_TOKEN de .env del agente (no se muestra)
    modelo = None
    if args.backend != "ninguno":
        modelo = args.modelo or os.environ.get("MODELO_LLM") or MODELOS_POR_DEFECTO.get(
            "ollama" if args.backend == "mixto" else args.backend)
    nombre = args.backend + (f"_{re.sub(r'[^A-Za-z0-9.-]+', '-', modelo)}" if modelo else "")
    if args.offline:
        nombre += "_offline"
        from agente.hf import cliente
        vigilar_hf(cliente)
        instalar_vigilante()
    campos = CAMPOS_OFFLINE if args.offline else CAMPOS_TIEMPOS
    maq = mc.maquina()

    pares = pares_de_entrada(medicion, args.versiones)
    otros = estados_joan(medicion)
    for q in pares:
        if q.get("estado_joan") in (None, "", "sin_estado") and q["par"] in otros:
            q["estado_joan"] = otros[q["par"]]
    ruta_pares = base / "pares.csv"
    mc.escribir_csv(ruta_pares, pares, list(pares[0].keys()) if pares else ["par", "repo", "version_a", "version_b"])
    config.CACHE = base / "cache"
    config.RESULTADOS = base / f"resultados_{nombre}"
    config.PARES_CSV = ruta_pares
    config.RESULTADOS.mkdir(parents=True, exist_ok=True)

    grandes = [q for q in pares if q.get("estado_joan") == "too_large"]
    lista = pares if args.incluir_grandes else [q for q in pares if q.get("estado_joan") != "too_large"]
    ruta_t = base / ("tiempos_agente_offline.csv" if args.offline else "tiempos_agente.csv")
    hechos = set() if args.rehacer else ya_medidos(ruta_t, args.backend, modelo)
    pendientes = [q for q in lista if q["par"] not in hechos]
    if args.max_pares is not None:
        pendientes = pendientes[:args.max_pares]
    print(f"Pares de Joan: {len(pares)}; too_large: {len(grandes)} "
          f"({'se analizan' if args.incluir_grandes else 'no se analizan (--incluir-grandes para medirlos)'}); "
          f"ya medidos con {nombre}: {len(hechos)}; a medir ahora: {len(pendientes)}")

    if args.offline:
        print(f"Sin conexión (HF_HUB_OFFLINE=1) en {mc.texto_maquina(maq)}: solo se cronometra analizar; un "
              f"intento de conexión es un error del par.")
    if args.backend in ("ollama", "mixto") and pendientes:
        comprobar_ollama(modelo)
        ajustar_limites_a_ollama()

    preparar_csv(ruta_t, campos)
    with open(ruta_t, newline="", encoding="utf-8") as f:
        campos = next(csv.reader(f))                    # la cabecera del archivo (con columnas antiguas, si las hay)
    inicio = time.time()
    for k, q in enumerate(pendientes, 1):
        par = q["par"]
        fila = {c: q.get(c, "") for c in ("par", "repo", "version_a", "version_b", "estado_joan", "origen",
                                            "horas_entre")}
        fila.update(backend=args.backend, modelo=modelo or "", fecha=datetime.now().isoformat(timespec="seconds"),
                    maquina=maq["nombre"])
        print(f"== [{k}/{len(pendientes)}] {par}: {q['repo']} {q['version_a'][:7]} -> {q['version_b'][:7]}")
        faltaba = not all((dir_version(par, lado) / "inventario.json").exists() for lado in ("A", "B"))
        t_rec = t_an = 0.0
        INTENTOS.clear()
        t = time.perf_counter()
        try:
            if faltaba and args.offline:
                raise FileNotFoundError("falta inventario.json en la caché copiada (descargar_pares.py)")
            if faltaba:
                recolectar(par, q)
            t_rec = time.perf_counter() - t
            t = time.perf_counter()
            medidas = {}
            r = analizar(par, q, args.backend, modelo, medidas=medidas)
            t_an = time.perf_counter() - t
            fila.update(estado="ok", n_cambios=len(r.get("cambios_c100") or []),
                        texto_metadatos_cambia=si_no(medidas.get("texto_metadatos_cambia")),
                        usa_modelo=si_no(medidas.get("usa_modelo")), seg_modelo=medidas.get("seg_modelo", ""))
        except IntentoDeConexion as e:
            t_an = time.perf_counter() - t
            fila.update(estado="error", error=f"intento de conexión: {e}"[:200])
        except (Exception, SystemExit) as e:   # como en cli.main: se anota y se sigue con el siguiente par
            fila.update(estado="error", error=f"{type(e).__name__}: {e}"[:200])
            if not isinstance(e, SystemExit):
                traceback.print_exc(limit=3)
        if args.offline and INTENTOS:          # también los que el agente atrapó y siguió
            fila["intento_conexion"] = " | ".join(dict.fromkeys(INTENTOS))[:300]
            if fila.get("estado") == "ok":
                fila.update(estado="error", error=f"intento de conexión: {INTENTOS[0]}"[:200])
        fila.update(recolectado_ahora=faltaba, seg_recolectar=round(t_rec, 3), seg_analizar=round(t_an, 3),
                    seg_total=round(t_rec + t_an, 3))
        with open(ruta_t, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=campos, extrasaction="ignore").writerow(fila)
        print(f"   {fila['estado']}: recolectar {t_rec:.1f} s, analizar {t_an:.1f} s"
              + (f" (modelo {float(fila['seg_modelo']):.1f} s; texto de metadatos cambia: "
                 f"{fila['texto_metadatos_cambia']})" if fila.get("seg_modelo") not in (None, "") else ""))

    filas = [r for r in mc.leer_csv(ruta_t) if r["backend"] == args.backend and r["modelo"] == (modelo or "")]
    ok = [r for r in filas if r["estado"] == "ok"]
    print(f"\n{'=' * 70}\n  MEDICIÓN DEL AGENTE ({nombre}) en {medicion.name}: {len(ok)} pares bien, "
          f"{len(filas) - len(ok)} con error; esta vez {(time.time() - inicio) / 60:.1f} min")
    if ok:
        media = lambda k: sum(float(r[k]) for r in ok) / len(ok)
        con_texto = [r for r in ok if r.get("texto_metadatos_cambia") in ("sí", "no")]
        if con_texto:
            n_si = sum(1 for r in con_texto if r["texto_metadatos_cambia"] == "sí")
            print(f"  Texto de metadatos cambiado: {n_si} de {len(con_texto)} pares; con modelo: "
                  f"{sum(1 for r in con_texto if r.get('usa_modelo') == 'sí')}; segundos de modelo: "
                  f"{sum(float(r.get('seg_modelo') or 0) for r in con_texto):.1f}")
        print(f"  Media por par: analizar {media('seg_analizar'):.1f} s; recolectar (cuando se recolectó) "
              f"{sum(float(r['seg_recolectar']) for r in ok if r['recolectado_ahora'] == 'True') / max(1, sum(1 for r in ok if r['recolectado_ahora'] == 'True')):.1f} s")
    print(f"  Tiempos: {ruta_t}\n{'=' * 70}")


if __name__ == "__main__":
    main()
