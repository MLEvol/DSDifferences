"""Análisis de un par: hechos -> modelo -> reglas (en el orden de REGLAS) -> informe.

El orden de REGLAS es el de la función analizar() original y NO es intercambiable: cada regla lee lo que
dejaron las anteriores. Para añadir una regla, ver docs/ARQUITECTURA.md.
"""

import json
import logging
import time

from agente import config
from agente.config import TAXONOMIA
from agente.hf.cache import dir_version
from agente.informe.par import informe_par
from agente.llm import mixto
from agente.llm.prompts import prompt_comparacion
from agente.llm.respuestas import extraer_version, normalizar_cambios, preguntar
from agente.recoleccion.hechos_version import datos_version, hechos_version
from agente.recoleccion.historial import historial_version
from agente.recoleccion.inventario import recolectar
from agente.reglas.agrupar_otros import AgruparOtrosPorArchivo
from agente.reglas.archivo_inexistente import ArchivoInexistente
from agente.reglas.archivo_por_cita import ArchivoPorCita
from agente.reglas.base import Contexto
from agente.reglas.cabecera_duplicada import CabeceraDuplicada
from agente.reglas.cabecera_yaml import ReglaCabeceraYaml
from agente.reglas.clasificar import ClasificarTextoLibre
from agente.reglas.croissant import ReglaCroissant
from agente.reglas.cita import ReglaCita
from agente.reglas.descartar_sin_sosten import DescartarSinSosten
from agente.reglas.documentos import ReglaDocumentos
from agente.reglas.finalizar import Finalizar
from agente.reglas.formato_separador import FormatoSeparadorMedidos
from agente.reglas.fragmentacion import ReglaFragmentacion
from agente.reglas.fuente import ReglaFuente
from agente.reglas.fuera_c100 import FueraC100
from agente.reglas.historial import ReglaHistorial, datos_par
from agente.reglas.inventario import cambios_inventario
from agente.reglas.lerobot import ReglaLeRobot
from agente.reglas.licencia import LicenciaIgual
from agente.reglas.modalidad import ReglaModalidad
from agente.reglas.otro_a_otros import OtroAOtrosMetadatos
from agente.reglas.reorganizacion import ReglaReorganizacion
from agente.reglas.resharding_cita import ReshardingEnCita
from agente.reglas.respaldo import Respaldo
from agente.reglas.sin_sosten import SplitTemporalSinSosten
from agente.reglas.tamano_real import ReglaTamanoReal
from agente.reglas.temporal import ReglaTemporal
from agente.reglas.unir_inventario import UnirInventario
from agente.taxonomia import cuenta

log = logging.getLogger("agente_c100")

REGLAS = [
    # --- 1. filtros de los cambios del modelo (trabajan sobre ctx.cambios_llm) ---------------------------
    OtroAOtrosMetadatos(),      # primero: el "otro" del modelo pasa a otros_metadatos y lo revisan los filtros
    Respaldo(),                 # la cita tiene que estar en lo que cambió; deja ctx.texto_cambiado
    ArchivoPorCita(),           # (17-nov, N03) tras el respaldo: solo se asigna archivo a lo que sobrevive
    ReshardingEnCita(),         # citas con nombres de trozos: se suman a sin_respaldo (mismo orden en descartados)
    FormatoSeparadorMedidos(),  # formato/separador solo si los midió el inventario; deja ctx.sep_extra
    LicenciaIgual(),            # comparte la lista de descartados de la anterior y arma ctx.descartados
    ArchivoInexistente(),       # (22-nov, P15) DESPUÉS de la de licencia: solo corrige licencias que siguen siendo cambio
    # --- 2. fuera de C100 y unión con el inventario (desde aquí, ctx.cambios) ------------------------------
    FueraC100(),                # tipo de los archivos ajenos y lo que el inventario ve fuera de C100
    UnirInventario(),           # modelo + inventario ("ambos") + separador declarado y decimal (usa ctx.sep_extra)
    AgruparOtrosPorArchivo(),   # (P06) antes de las reglas que añaden cambios: solo junta lo del modelo
    # --- 3. reglas sin modelo que añaden o confirman cambios -----------------------------------------------
    ReglaTemporal(),            # une el temporal del modelo con el de la regla del mismo subtipo
    ReglaCabeceraYaml(),        # campos de la cabecera YAML; marca de_cabecera, que usan las dos siguientes
    ReglaModalidad(),           # justo después de la cabecera, como antes (cabecera + modalidad)
    # --- 4. filtros que necesitan las reglas de arriba -------------------------------------------------------
    SplitTemporalSinSosten(),   # (16-nov, P20) necesita la cabecera YAML (configuraciones o split)
    CabeceraDuplicada(),        # (19-nov N01; 21-nov P07/P09) necesita de_cabecera y las configuraciones
    DescartarSinSosten(),       # quita lo marcado por las dos anteriores y lo añade a los descartados
    # --- 5. reglas que miran lo que queda --------------------------------------------------------------------
    ReglaLeRobot(),             # (4-dic, v0.1) ANTES de documentos: meta/info.json y meta/stats.json campo a campo; los
                                # documentos ya citados no se registran otra vez
    ReglaCroissant(),           # (4-dic, fila 5) versión del croissant -> C000; (8-dic) sus fechas no cuentan; antes de documentos
    ReglaDocumentos(),          # (19-nov, P20) DESPUÉS de los filtros: un split o temporal descartado ya no tapa el README
    ReglaCita(),                # (18-nov) después de documentos, como antes
    ReglaFuente(),              # (23-nov, P01/P04) DESPUÉS de documentos y cita: su archivo no tapa los otros cambios
                                # de ese archivo (documentos) ni lo toma la cita; se une con el "fuente" del modelo
    ReglaReorganizacion(),      # grupo D (C610 renombrar, C710 repartir; no tabular: no cuenta); quita la
                                # reorganización del modelo de "fuera de C100"
    ReglaFragmentacion(),       # (20-nov) después de la reorganización: se suma a ella (C710/C610)
    ReglaHistorial(),           # (18-nov) contribuidores; (8-dic) fecha y commits ya no: van en datos_par
    ReglaTamanoReal(),          # (20-nov) tamaño real (no cuenta en la v0.1: derivado, P2)
    ClasificarTextoLibre(),     # (4-dic, v0.1) después de todas las reglas que crean otros_metadatos: 4ª pregunta al
                                # modelo, C000 o C100 (sin modelo: "C000/C100")
    Finalizar(),                # al final: orden, descripción por defecto (N03), código v0.1 y regla de derivadas
]


def analizar(par, fila, backend, modelo, rehacer=False, medidas=None):
    """Analiza un par: recolecta si hace falta, pregunta al modelo, aplica REGLAS y escribe el .md y el .json.

    backend "mixto": el modelo (Ollama, `modelo`) solo si cambia el texto de los metadatos (agente/llm/mixto.py);
    si no, el resultado es el de "ninguno" (salvo "backend" y la clave "mixto" del .json).
    medidas: si se da un dict, se rellena con texto_metadatos_cambia, usa_modelo y seg_modelo (con cualquier
    backend; no cambia el resultado)."""
    if not (dir_version(par, "A") / "inventario.json").exists() or \
       not (dir_version(par, "B") / "inventario.json").exists():
        recolectar(par, fila)
    hA, hB = hechos_version(par, "A"), hechos_version(par, "B")
    hisA, hisB = historial_version(par, "A", hA), historial_version(par, "B", hB)
    cambios_inv, fuera_inv = cambios_inventario(hA, hB)
    for c in cambios_inv:
        c["origen"] = "inventario"

    respA = respB = None
    cambios_llm, no_c100 = [], []
    carpeta = config.RESULTADOS / f"{par}_llm"
    cambia = mixto.texto_metadatos_cambia(par, hA, hB) if (backend == mixto.BACKEND or medidas is not None) else None
    con_modelo = mixto.usa_modelo(backend, cambia)
    if backend == mixto.BACKEND:
        log.info(f"  [{par}] mixto: el texto de metadatos {'cambia: se pregunta al modelo' if cambia else 'no cambia: solo reglas'}")
    t_modelo = time.perf_counter()
    if con_modelo:
        b = mixto.backend_del_modelo(backend)
        respA = extraer_version(par, "A", hA, b, modelo, carpeta / "1_version_A.json", rehacer)
        respB = extraer_version(par, "B", hB, b, modelo, carpeta / "2_version_B.json", rehacer)
        log.info(f"  [{par}] comparando A -> B ...")
        respC = preguntar(b, modelo, prompt_comparacion(par, hA, hB, cambios_inv),
                          carpeta / "3_comparacion.json", rehacer)
        cambios_llm, no_c100 = normalizar_cambios(respC)
        for c in cambios_llm:
            c["origen"] = "modelo"
        for c in no_c100:
            c["origen"] = "modelo"
    seg_modelo = (time.perf_counter() - t_modelo) if con_modelo else 0.0
    if medidas is not None:
        medidas.update(texto_metadatos_cambia=cambia, usa_modelo=con_modelo, seg_modelo=round(seg_modelo, 3))

    clasificar = None
    if con_modelo:            # (4-dic) 4ª pregunta, solo si hay modelo (las 3 anteriores no cambian: caché intacta)
        def clasificar(prompt):
            return preguntar(mixto.backend_del_modelo(backend), modelo, prompt, carpeta / "4_clasificacion.json", rehacer)
    ctx = Contexto(par=par, fila=fila, hA=hA, hB=hB, hisA=hisA, hisB=hisB, cambios_inv=cambios_inv,
                   fuera_inv=fuera_inv, respA=respA, respB=respB, cambios_llm=cambios_llm, no_c100=no_c100,
                   preguntar_clasificacion=clasificar)
    for regla in REGLAS:
        ctx = regla.aplicar(ctx)
    cambios, no_c100 = ctx.cambios, ctx.no_c100

    resultado = {
        "par": par, "repo": fila["repo"],
        "version_A": fila["version_a"], "version_B": fila["version_b"],
        "sha_A": hA["inv"]["sha"], "sha_B": hB["inv"]["sha"],
        "backend": backend, "modelo": modelo if con_modelo else None,
        "respuestas_A": respA, "respuestas_B": respB,
        "cambios_c100": cambios, "otros_cambios_no_c100": no_c100,
        "descartados": ctx.descartados,
        "esquema": TAXONOMIA["esquema"],
        "cambios_fisicos": ctx.fisicos,
        "fragmentacion": ctx.frag_resumen,
        "datos_version": {"A": datos_version(hA, hisA, respA), "B": datos_version(hB, hisB, respB)},
        # (8-dic) fecha de la versión, días entre A y B y commits: datos del par, no cuentan como diferencia
        "datos_par": datos_par(hisA, hisB),
    }
    if backend == mixto.BACKEND:          # solo con mixto: los demás backends dan el mismo .json que antes
        resultado["mixto"] = {"texto_metadatos_cambia": cambia, "usa_modelo": con_modelo}
    config.RESULTADOS.mkdir(exist_ok=True)
    (config.RESULTADOS / f"{par}.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    (config.RESULTADOS / f"{par}.md").write_text(informe_par(resultado), encoding="utf-8")
    log.info(f"  [{par}] {sum(1 for c in cambios if cuenta(c))} cambios que cuentan ({len(cambios)} anotados), {len(no_c100)} fuera "
          f"-> resultados/{par}.md")
    return resultado
