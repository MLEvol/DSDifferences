"""
`python -m mlevol` (o `python -m mlevol ejecutar`): la herramienta de Joan y el agente C000/C100 sobre los MISMOS
pares y la MISMA caché de Hugging Face, con un informe común por par.

Pasos (con las funciones de Joan y del agente; nada de Joan se modifica, los cambios son en memoria):
  1. Fases 0 y 1b de Joan (rp.run_full_pipeline sin Fase 2 ni 3), salvo con --versiones o --pares.
  2. Pares: es.version_pairs de Joan sobre versions.csv (la misma regla que su Fase 2) -> <salida>/pares.csv.
  3. Descarga, una vez por par, para las dos herramientas (integracion/descarga.py; la misma que
     `python -m mlevol descargar` en el servidor de descarga). --solo-descargar para aquí.
  4. Fase 2 de Joan: es.run_classification(versions.csv, es.engine_config(MB)).
  5. Agente: agente.pipeline.analizar en cada par (salvo too_large sin --incluir-grandes). Con --backend mixto, el
     modelo solo en los pares con texto de metadatos cambiado (agente/llm/mixto.py). Tiempos por par en
     <salida>/agente/tiempos_agente.csv (o tiempos_agente_sin_conexion.csv), con texto_metadatos_cambia,
     usa_modelo y seg_modelo.
  6. Informe común: <salida>/informe_comun.csv y .md (sin tiempos: dos ejecuciones iguales dan el mismo archivo).
     Además, los códigos en el formato de Joan: <salida>/formato_joan/ (change_classification.csv con todo,
     change_classification_mlevol.csv y change_evidence.csv).
--sin-conexion: solo 4-6, sobre lo que ya hay en <salida>, con HF_HUB_OFFLINE=1 y la guardia de sockets.
"""
import argparse
import json
import logging
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from integracion import comun, manifiesto, rutas


def argumentos(argv=None):
    p = argparse.ArgumentParser(
        prog="python -m mlevol",
        description="Herramienta de Joan + agente C000/C100 sobre los mismos pares, con un informe común. "
                    "Para solo descargar (servidor de descarga): python -m mlevol descargar --help")
    p.add_argument("--salida", default=None,
                   help=f"carpeta de la ejecución (por defecto ${rutas.VARIABLE_SALIDA}/<fecha>; en Windows sin "
                        f"rutas largas C:/mlv/<fecha>; si no, mlevol/resultados/<fecha>)")
    e = p.add_argument_group("entrada (una; con --sin-conexion, la que ya hay en --salida)")
    g = e.add_mutually_exclusive_group()
    g.add_argument("--versiones", default=None,
                   help="versions.csv de Joan: salta las Fases 0 y 1b (como eligibility_scan.py --classify-versions)")
    g.add_argument("--pares", default=None, help="pares.csv (formato del agente); salta las Fases 0 y 1b")
    g.add_argument("--datasets", default=None,
                   help="archivo con dataset_id (uno por línea, o CSV con columna dataset_id): Fases 0 y 1b solo "
                        "sobre ellos")
    g.add_argument("-n", "--sample-size", type=int, default=None, help="Fase 0 de Joan: tamaño de la muestra")
    e.add_argument("-m", "--max-scanned", type=int, default=None, help="Fase 0: como mucho estos datasets vistos")
    e.add_argument("--seed", type=int, default=None, help="semilla aleatoria del muestreo")
    e.add_argument("-t", "--threads", type=int, default=4, help="hilos de la Fase 0")
    p.add_argument("--horas", type=float, default=24.0,
                   help="umbral de horas del criterio B y de las sesiones (parche en memoria; en el código de Joan 6)")
    p.add_argument("--max-dataset-mb", type=float, default=500.0,
                   help="tope de Joan (suma de las dos versiones, MB de 1024²), también tope de bajada del agente")
    p.add_argument("--solo-descargar", action="store_true", help="fases 0 y 1b, pares y descarga; no analiza")
    p.add_argument("--sin-conexion", action="store_true",
                   help="analiza lo que ya hay en --salida sin conectarse (HF_HUB_OFFLINE=1, guardia de sockets)")
    p.add_argument("--incluir-grandes", action="store_true", help="el agente también en los pares too_large")
    p.add_argument("--backend", default="ninguno", choices=["ninguno", "ollama", "mixto"],
                   help="modelo del agente: ninguno (solo reglas), ollama (en todos los pares) o mixto (reglas en "
                        "todos y Ollama solo en los pares con texto de metadatos cambiado)")
    p.add_argument("--modelo", default=None, help="modelo de Ollama (por defecto qwen2.5:7b)")
    p.add_argument("--rehacer", action="store_true", help="repetir la descarga y las respuestas del modelo")
    p.add_argument("--hf-cache", default=None,
                   help="caché de HF compartida (por defecto <salida>/descarga/joan_hf_cache)")
    args = p.parse_args(argv)
    if args.sin_conexion and args.solo_descargar:
        p.error("--sin-conexion y --solo-descargar no van juntos")
    if args.sin_conexion and (args.datasets or args.sample_size):
        p.error("--sin-conexion no hace las Fases 0 y 1b: usa --versiones, --pares o lo que haya en --salida")
    if args.sin_conexion and not args.salida:
        p.error("--sin-conexion necesita --salida (la carpeta de una descarga)")
    if not args.sin_conexion and not (args.versiones or args.pares or args.datasets or args.sample_size):
        p.error("falta la entrada: --versiones, --pares, --datasets o -n (muestreo de Joan)")
    return args


def leer_ids(ruta):
    texto = Path(ruta).read_text(encoding="utf-8").splitlines()
    if texto and "dataset_id" in texto[0].split(","):
        return [r["dataset_id"] for r in comun.leer_csv(ruta) if r.get("dataset_id")]
    return [x.strip() for x in texto if x.strip() and not x.startswith("#")]


def configurar_logging_agente():
    log = logging.getLogger("agente_c100")
    log.handlers.clear()
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(manejador)
    log.setLevel(logging.INFO)
    log.propagate = False
    for nombre in ("httpx", "httpcore", "httpx2"):
        logging.getLogger(nombre).setLevel(logging.WARNING)


# ================================================================================
# pasos
# ================================================================================
def fases_0_1b(J, args, salida):
    """Fases 0 y 1b de Joan con su orquestador (sin Fase 2 ni 3). Devuelve la ruta de versions.csv."""
    es, rp = J.es, J.rp
    from integracion import joan
    joan.usar_carpeta_datos(es, salida / "joan")
    sample_size = args.sample_size
    if args.datasets:
        ids = leer_ids(args.datasets)
        es.iter_all_dataset_ids = lambda: iter(ids)          # sample_entry acepta ids (develop, ff348fd)
        sample_size = len(ids)
        print(f"Fase 0 sobre {len(ids)} datasets de {args.datasets}")
    if args.seed is not None:
        random.seed(args.seed)
    out = rp.run_full_pipeline(sample_size=sample_size, max_scanned=args.max_scanned, num_threads=args.threads,
                               tags_only=False, input_csv=None, skip_version_extraction=False,
                               skip_classification=True, skip_size=False, skip_warehouse=True,
                               max_dataset_mb=args.max_dataset_mb)
    if not out.get("versions_csv"):
        raise SystemExit(f"Las Fases 0 y 1b no dieron versiones ({out.get('eligible', 0)} elegibles); "
                         f"carpeta {out.get('run_dir')}")
    return Path(out["versions_csv"]), Path(out["run_dir"])


def fase_2_joan(J, salida, versions_csv, formatos, max_mb, sin_conexion, registro):
    """Fase 2 de Joan (run_classification) en <salida>/joan/run_N. Devuelve run_dir."""
    from integracion import joan
    es, pairs = J.es, J.pairs
    arboles = salida / "descarga" / "joan_arboles"
    joan.marcar_par(pairs, registro)
    joan.no_comparar_demasiados(pairs, joan.pares_demasiados(salida), print)
    if sin_conexion:
        joan.leer_arboles(pairs, arboles, registro)
        joan.vigilar_descargas(pairs, registro)
    else:
        joan.grabar_arboles(pairs, arboles)
    joan.usar_carpeta_datos(es, salida / "joan")
    es.use_formats(tuple(formatos))
    run_dir = Path(es.new_run_dir())
    print(f"\nFASE 2 de Joan ({'sin conexión' if sin_conexion else 'con conexión'}): {run_dir}")
    es.run_classification(str(versions_csv), es.engine_config(max_mb))
    return run_dir


CAMPOS_TIEMPOS_AGENTE = ["par", "repo", "version_a", "version_b", "backend", "modelo", "estado", "segundos",
                         "texto_metadatos_cambia", "usa_modelo", "seg_modelo"]


def ruta_tiempos_agente(salida, sin_conexion):
    """Como el informe: la ejecución sin conexión no pisa la de con conexión."""
    return Path(salida) / "agente" / ("tiempos_agente_sin_conexion.csv" if sin_conexion else "tiempos_agente.csv")


def agente_en_pares(pares, salida, args, man, estados_joan):
    """El agente en cada par. Devuelve ({par: resultado}, {par: {"estado", "intentos", "segundos",
    "texto_metadatos_cambia", "usa_modelo", "seg_modelo"}}) y escribe <salida>/agente/tiempos_agente.csv."""
    from agente import config
    from agente.config import MODELOS_POR_DEFECTO, ajustar_limites_a_ollama
    from agente.llm.backends import comprobar_ollama
    from agente.llm.mixto import si_no
    from agente.pipeline import analizar
    from integracion import sin_conexion

    config.CACHE = salida / "agente" / "cache"
    config.RESULTADOS = salida / "agente" / "resultados"
    config.PARES_CSV = salida / "pares.csv"
    config.RESULTADOS.mkdir(parents=True, exist_ok=True)
    modelo = None
    if args.backend != "ninguno":
        modelo = args.modelo or os.environ.get("MODELO_LLM") or MODELOS_POR_DEFECTO.get("ollama")
    guardia = sin_conexion.Guardia()
    if args.sin_conexion:
        guardia.instalar()
    lista = [q for q in pares if args.incluir_grandes or estados_joan.get(q["par"]) != "too_large"]
    if args.backend in ("ollama", "mixto") and lista:
        comprobar_ollama(modelo)
        ajustar_limites_a_ollama()
    resultados, estados = {}, {}
    for q in pares:
        if q not in lista:
            estados[q["par"]] = {"estado": "no_aplica (too_large)", "intentos": ""}
    print(f"\nAGENTE ({args.backend}{' ' + modelo if modelo else ''}"
          f"{', sin conexión' if args.sin_conexion else ''}): {len(lista)} pares")
    for k, q in enumerate(lista, 1):
        par = q["par"]
        entrada = man.get("pares", {}).get(par, {})
        guardia.nuevo_par(manifiesto.fallidos_permitidos(entrada) if entrada else None)
        if args.sin_conexion and entrada.get("estado_descarga") == "ruta_larga":
            estados[par] = {"estado": "ruta_larga", "intentos": 0}
            continue
        if args.sin_conexion and entrada and not entrada.get("agente", {}).get("aplica", True):
            estados[par] = {"estado": f"no_aplica ({entrada['agente'].get('motivo', 'no se descargó')})",
                            "intentos": 0}
            continue
        print(f"== [{k}/{len(lista)}] {par}: {q['repo']} {q['version_a'][:7]} -> {q['version_b'][:7]}")
        t = time.perf_counter()
        medidas = {}
        try:
            resultados[par] = analizar(par, q, args.backend, modelo, rehacer=args.rehacer, medidas=medidas)
            estado = "ok"
        except sin_conexion.IntentoDeConexion as e:
            estado = f"intento_de_conexion: {e}"[:200]
        except (Exception, SystemExit) as e:
            estado = f"error: {type(e).__name__}: {e}"[:200]
        estados[par] = {"estado": estado, "intentos": len(guardia.intentos) if args.sin_conexion else "",
                        "segundos": round(time.perf_counter() - t, 2),
                        "texto_metadatos_cambia": si_no(medidas.get("texto_metadatos_cambia")),
                        "usa_modelo": si_no(medidas.get("usa_modelo")), "seg_modelo": medidas.get("seg_modelo", "")}
        if estado != "ok":
            print(f"   {estado}")
    filas_t = [{**{c: q.get(c, "") for c in ("par", "repo", "version_a", "version_b")}, "backend": args.backend,
                "modelo": modelo or "", **estados[q["par"]]} for q in pares if q["par"] in estados]
    comun.escribir_csv(ruta_tiempos_agente(salida, args.sin_conexion), filas_t, CAMPOS_TIEMPOS_AGENTE)
    return resultados, estados


# ================================================================================
def main(argv=None):
    args = argumentos(argv)
    if args.salida:
        salida = Path(args.salida).resolve()
    else:
        salida = rutas.salida_por_defecto().resolve()
    hay_pares = ((salida / "pares.csv").exists() or (salida / "pares_joan.csv").exists()     # o una medición del kit
                 or bool(list((salida / "joan").glob("run_*/versions.csv"))))
    if args.sin_conexion and not (args.pares or args.versiones) and not hay_pares:
        raise SystemExit(f"--sin-conexion: en {salida} no hay pares.csv (haz antes la descarga).")
    salida.mkdir(parents=True, exist_ok=True)
    cache = comun.preparar_entorno(salida, args.hf_cache, sin_conexion=args.sin_conexion)
    comun.registrar_salida(salida / ("registro_sin_conexion.txt" if args.sin_conexion else "registro_mlevol.txt"))
    rutas.preparar_sys_path(joan=True)
    configurar_logging_agente()
    from agente.util import cargar_env
    cargar_env()                                    # HF_TOKEN de mlevol/.env o ./.env (no se muestra)
    aviso = rutas.aviso_base(cache)
    if aviso:
        print(aviso)

    from integracion import descarga, formato_joan, informe, joan
    registro = joan.Registro()
    J = joan.cargar(sin_conexion=args.sin_conexion)
    umbral_codigo = joan.aplicar_umbral(J.es, args.horas, registro)
    info = {"inicio": datetime.now().isoformat(timespec="seconds"), "salida": str(salida), "caché_hf": str(cache),
            "sin_conexion": args.sin_conexion, "horas": args.horas, "horas_en_codigo_joan": umbral_codigo,
            "max_dataset_mb": args.max_dataset_mb, "backend": args.backend, "maquina": comun.maquina()}

    # 1-2. pares
    if args.sin_conexion:
        pares = descarga.preparar_pares(salida, args.pares, args.versiones)
        versions_csv = salida / "versions.csv"
    elif args.versiones or args.pares:
        descarga.preparar_pares(salida, args.pares, args.versiones)
        versions_csv = salida / "versions.csv"
    else:
        origen, run_fases = fases_0_1b(J, args, salida)
        versions_csv = salida / "versions.csv"
        versions_csv.write_bytes(origen.read_bytes())
        descarga.copiar_informe_elegibilidad(run_fases, salida)     # T-47: junto a versions.csv, como en Joan
        info["run_fases_0_1b"] = str(run_fases)
    de_joan = joan.pares_de_joan(J.es, versions_csv)                   # la función de Joan (version_pairs)
    if args.pares or (args.sin_conexion and not args.versiones):
        pares = comun.leer_csv(salida / "pares.csv")                    # los de la descarga, con sus nombres
        claves = {(q["repo"], q["version_a"], q["version_b"]) for q in pares}
        claves_joan = {(q["repo"], q["version_a"], q["version_b"]) for q in de_joan}
        if claves != claves_joan:
            print(f"AVISO: pares.csv y los pares que compara Joan (version_pairs de {versions_csv.name}) no "
                  f"coinciden: {len(claves - claves_joan)} solo en pares.csv, {len(claves_joan - claves)} solo en "
                  f"Joan. El informe usa los de pares.csv.")
    else:
        pares = de_joan
        comun.escribir_csv(salida / "pares.csv", pares, comun.CAMPOS_PARES)
    print(f"\n{len(pares)} pares en {salida / 'pares.csv'}")

    # 3. descarga
    man = manifiesto.cargar(salida)
    formatos = tuple(man.get("formatos") or J.es.tabular_formats())
    if args.sin_conexion:
        max_mb = float(man.get("max_dataset_mb") or args.max_dataset_mb)
        faltan = {}
        desc_en_cache = _en_cache_hf()
        if not man.get("pares"):
            print("NOTA: esta descarga no tiene descarga/manifiesto.json (es anterior a la integración): no se puede "
                  "comprobar antes de analizar qué falta; un archivo que falte saldrá como intento de conexión.")
        for q in ([] if not man.get("pares") else pares):
            entrada = man.get("pares", {}).get(q["par"])
            if entrada is None:
                faltan[q["par"]] = ["no está en descarga/manifiesto.json (no se descargó)"]
            else:
                f = manifiesto.revisar_par(entrada, salida, salida / "agente" / "cache", desc_en_cache)
                if f:
                    faltan[q["par"]] = f
        for par, f in faltan.items():
            print(f"AVISO {par}: falta para analizarlo sin conexión:")
            for x in f[:10]:
                print(f"   - {x}")
        info["faltan_antes_de_analizar"] = faltan
    else:
        max_mb = args.max_dataset_mb
        desc = descarga.Descargador(salida, formatos, max_mb, args.incluir_grandes, min_libre_gb=1.0)
        resumen = descarga.ejecutar_descarga(desc, pares, rehacer=args.rehacer)
        (salida / "descarga" / "descarga.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False),
                                                           encoding="utf-8")
        man = manifiesto.cargar(salida)
        if args.solo_descargar:
            print(f"\n--solo-descargar: descarga en {salida}. Analízala con:\n"
                  f"  python -m mlevol --sin-conexion --salida {salida}")
            return 2 if resumen["pares_ruta_larga"] else 0

    # 4. Fase 2 de Joan. T-47: Joan lee los documentos JSON de <salida>/eligibility_report.csv (report_documents,
    # junto a versions.csv). Sin el informe o sin la columna no excluye nada (como antes): aquí solo se avisa.
    from integracion.reglas_joan import INFORME_ELEGIBILIDAD, documentos_del_informe
    documentos = documentos_del_informe(salida / INFORME_ELEGIBILIDAD)
    info["datasets_con_documentos_json"] = len(documentos)
    run_dir = fase_2_joan(J, salida, versions_csv, formatos, max_mb, args.sin_conexion, registro)
    status = comun.leer_csv(run_dir / J.es.COMPARISON_STATUS_FILE)
    estados_joan = {}
    por_clave = {(r["dataset_id"], r["version_from"], r["version_to"]): r["status"] for r in status}
    for q in pares:
        estados_joan[q["par"]] = por_clave.get((q["repo"], q["version_a"], q["version_b"]), "sin_estado")

    # 5. agente
    resultados, estados = agente_en_pares(pares, salida, args, man, estados_joan)
    intentos_joan = registro.intentos_por_par()
    for q in pares:
        n = intentos_joan.get((q["repo"], q["version_a"], q["version_b"]), 0)
        if args.sin_conexion and q["par"] in estados:
            estados[q["par"]]["intentos"] = int(estados[q["par"]].get("intentos") or 0) + n

    # 6. informe
    resultados_disco = {}
    for q in pares:
        ruta = salida / "agente" / "resultados" / f"{q['par']}.json"
        if q["par"] in resultados:
            resultados_disco[q["par"]] = resultados[q["par"]]
        elif ruta.exists() and estados.get(q["par"], {}).get("estado") == "ok":
            resultados_disco[q["par"]] = json.loads(ruta.read_text(encoding="utf-8"))
    eleg = sorted((salida / "joan").glob("run_*/eligibility_report.csv"))
    umbrales = {"umbral_base_h": umbral_codigo, "umbral_aplicado_h": args.horas}
    clasificacion_joan = comun.leer_csv(run_dir / "change_classification.csv")
    filas = informe.filas_informe(
        pares, status, clasificacion_joan, comun.leer_csv(versions_csv),
        comun.leer_csv(eleg[-1]) if eleg else [], resultados_disco, estados, registro.criterios, man,
        informe.json_de_datos(salida, pares, formatos, documentos), umbrales=umbrales)
    nombre = "informe_comun_sin_conexion" if args.sin_conexion else "informe_comun"
    ruta_inf = informe.escribir(salida, filas, J.output.CODE_DESCRIPTIONS, umbrales=umbrales)
    # (4-dic) los mismos resultados en el formato de Joan (change_classification.csv…), en NUESTRA carpeta de salida
    carpeta_joan = salida / (f"{formato_joan.CARPETA}_sin_conexion" if args.sin_conexion else formato_joan.CARPETA)
    formato_joan.escribir(carpeta_joan, pares, resultados_disco, clasificacion_joan)
    info["formato_joan"] = str(carpeta_joan)
    if args.sin_conexion:      # no se pisa el informe con conexión: se guarda con otro nombre
        for ext in (".csv", ".md"):
            (salida / f"informe_comun{ext}").replace(salida / f"{nombre}{ext}")
        ruta_inf = salida / f"{nombre}.csv"
    total_intentos = sum(int(e.get("intentos") or 0) for e in estados.values()) + len(
        [1 for clave, _ in registro.intentos if clave is None])
    info.update(fin=datetime.now().isoformat(timespec="seconds"), run_fase2=str(run_dir), pares=len(pares),
                estados_joan=_contar(estados_joan.values()),
                estados_agente=_contar(re.sub(r":.*", "", e["estado"]) for e in estados.values()),
                intentos_conexion=total_intentos if args.sin_conexion else None,
                intentos_joan=[t for _, t in registro.intentos], informe=str(ruta_inf),
                agente_modelo={"backend": args.backend,
                               "pares_texto_metadatos_cambia": sum(1 for e in estados.values()
                                                                   if e.get("texto_metadatos_cambia") == "sí"),
                               "pares_con_modelo": sum(1 for e in estados.values() if e.get("usa_modelo") == "sí"),
                               "seg_modelo_total": round(sum(float(e.get("seg_modelo") or 0)
                                                             for e in estados.values()), 3),
                               "seg_modelo_por_par": {p: e.get("seg_modelo") for p, e in estados.items()
                                                      if e.get("seg_modelo") not in (None, "")},
                               "tiempos": str(ruta_tiempos_agente(salida, args.sin_conexion))})
    (salida / f"{nombre}.json").write_text(json.dumps(info, indent=2, ensure_ascii=False, default=str),
                                           encoding="utf-8")
    print(f"\n{'=' * 70}\n  INFORME COMÚN: {ruta_inf}\n{'=' * 70}")
    print(f"  Pares: {len(pares)}; Joan {info['estados_joan']}; agente {info['estados_agente']}")
    if args.sin_conexion:
        print(f"  Intentos de conexión: {total_intentos}")
    for f in filas:
        print(f"  {f['par']} {f['dataset_id'][:40]:<40} Joan {f['estado_joan']:<18} [{f['codigos_joan'] or '—'}]"
              f"  agente {f['estado_agente'][:12]:<12} [{f['codigos_agente'] or '—'}]")
    print("=" * 70)
    malos = [e for e in estados.values() if not str(e["estado"]).startswith(("ok", "no_aplica"))]
    return 1 if (malos or (args.sin_conexion and total_intentos)) else 0


def _en_cache_hf():
    from huggingface_hub import try_to_load_from_cache

    def en_cache(repo, ruta, rev):
        r = try_to_load_from_cache(repo, ruta, revision=rev, repo_type="dataset")
        return r if isinstance(r, str) and os.path.exists(r) else None
    return en_cache


def _contar(xs):
    out = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items()))
