"""LeRobot (4-dic, v0.1): meta/info.json y meta/stats.json campo a campo.

criterios_taxonomia_v01.md y respuestas del 4-dic:
  - contadores de meta/info.json (total_episodes, total_frames…) y `splits` (rangos de episodios): no cuentan (P2,
    derivados de las filas);
  - meta/stats.json (estadísticas de los datos): no cuenta (P2);
  - fps, robot_type, features y codebase_version: C100 (explican el contenido);
  - data_path, video_path, chunks_size (y los tamaños de archivo de la v3: files_size_in_mb…): C100 solo si los
    archivos no cambian; si reflejan un C610 o C710 real del par, no cuentan (P2). Lo decide la regla de derivadas
    de Finalizar (papel "declarado_rutas" en taxonomia.json);
  - cualquier otra clave: texto libre (otros_metadatos), que clasifica el modelo en C000 o C100;
  - (4-dic, P19) los archivos de meta/ (episodes, tasks…) son metadatos, no datos del dataset: un cambio de formato
    que solo está en meta/ (jsonl -> parquet en la v3) no es C621; lo explica codebase_version (C100).
Va antes de la regla de documentos: un archivo que ya cita un cambio no se registra otra vez como documento.
"""

import json

from agente.config import OTROS
from agente.recoleccion.metadatos import textos_meta
from agente.reglas.base import Contexto, Regla
from agente.taxonomia import es_tabular
from agente.util import _txt, extension

INFO, STATS = "meta/info.json", "meta/stats.json"
DESCRIPTIVAS = ("fps", "robot_type", "features", "codebase_version")
RUTAS = ("data_path", "video_path", "chunks_size", "files_size_in_mb", "data_files_size_in_mb",
         "video_files_size_in_mb")
GRUPOS = (("lerobot_contadores", "Contadores de LeRobot (derivados de las filas)"),
          ("lerobot_descriptivo", "Datos descriptivos de LeRobot"),
          ("lerobot_rutas", "Rutas y tamaño de los trozos de LeRobot"),
          (OTROS, "Otros campos de meta/info.json de LeRobot"))


def _grupo(clave):
    if clave.startswith("total_") or clave == "splits":
        return "lerobot_contadores"
    if clave in DESCRIPTIVAS:
        return "lerobot_descriptivo"
    if clave in RUTAS:
        return "lerobot_rutas"
    return OTROS


def _json(texto):
    try:
        d = json.loads(texto) if texto is not None else None
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _corto(v, n=80):
    return json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)[:n]


def es_lerobot(info):
    return isinstance(info, dict) and ("codebase_version" in info or "total_episodes" in info)


def regla_lerobot(par, hA, hB):
    """Cambios de meta/info.json y meta/stats.json de un dataset de LeRobot, por grupos de claves."""
    tA, tB = textos_meta(par, "A", hA), textos_meta(par, "B", hB)
    ia, ib = _json(tA.get(INFO)), _json(tB.get(INFO))
    if not (es_lerobot(ia) or es_lerobot(ib)):
        return []
    out = []
    ia, ib = ia or {}, ib or {}
    distintas = sorted(k for k in set(ia) | set(ib) if _corto(ia.get(k), 10**9) != _corto(ib.get(k), 10**9))
    for elemento, titulo in GRUPOS:
        claves = [k for k in distintas if _grupo(k) == elemento]
        if not claves:
            continue
        out.append({"elemento": elemento, "subtipo": "lerobot",
                    "descripcion": f"{titulo}: cambian {_txt(set(claves), 8)}",
                    "valor_A": "; ".join(f"{k}: {_corto(ia.get(k))}" for k in claves[:6]),
                    "valor_B": "; ".join(f"{k}: {_corto(ib.get(k))}" for k in claves[:6]),
                    "evidencia": f"{INFO}: claves {', '.join(claves[:8])}", "archivo": INFO, "origen": "regla"})
    sa, sb = tA.get(STATS), tB.get(STATS)
    if (sa is not None or sb is not None) and sa != sb:
        estado = "nuevo en B" if sa is None else "eliminado en B" if sb is None else "modificado"
        out.append({"elemento": "lerobot_contadores", "subtipo": "lerobot",
                    "descripcion": f"Estadísticas de los datos de LeRobot ({STATS}, {estado}): derivadas de las filas",
                    "valor_A": None, "valor_B": None, "evidencia": f"{STATS}: {estado}", "archivo": STATS,
                    "origen": "regla"})
    return out


def formatos_sin_meta(h):
    """Extensiones de los archivos tabulares de datos de una versión, sin los de meta/ (metadatos de LeRobot)."""
    return {extension(x["ruta"]) for x in h.get("datos") or [] if es_tabular(x["ruta"])
            and not str(x["ruta"]).startswith("meta/")}


class ReglaLeRobot(Regla):
    """meta/info.json y meta/stats.json de LeRobot campo a campo (4-dic, v0.1)."""
    nombre = "lerobot"

    def aplicar(self, ctx: Contexto) -> Contexto:
        if INFO in (ctx.hA.get("meta") or []) or INFO in (ctx.hB.get("meta") or []):
            self.formato_meta(ctx)
        nuevos = regla_lerobot(ctx.par, ctx.hA, ctx.hB)
        if not nuevos:
            return ctx
        # lo que el modelo dijo como texto libre o split de estos archivos lo sustituye la comparación campo a campo
        # (el modelo leía los contadores como cambios de metadatos: J0005, 3-dic)
        quitados = [c for c in ctx.cambios if c.get("origen") == "modelo" and c["elemento"] in (OTROS, "split")
                    and str(c.get("archivo") or "") in (INFO, STATS)]
        for c in quitados:
            c["motivo"] = "meta/info.json y meta/stats.json de LeRobot los compara campo a campo la regla de LeRobot"
        ctx.cambios = [c for c in ctx.cambios if c not in quitados] + nuevos
        ctx.descartados = ctx.descartados + quitados
        return ctx

    @staticmethod
    def formato_meta(ctx):
        """(4-dic, P19) Formato medido que solo cambia en meta/: metadatos de LeRobot, no cuenta (lo explica
        codebase_version). Se deja anotado (trazabilidad), con su motivo."""
        if formatos_sin_meta(ctx.hA) != formatos_sin_meta(ctx.hB):
            return
        for c in ctx.cambios:
            if (c["elemento"] == "formato" and c.get("origen") in ("inventario", "ambos")
                    and c.get("subtipo") not in ("declarado", "no_tabular")):
                c["subtipo"] = "lerobot_meta"
                c["descripcion"] = (f"{c.get('descripcion')} (solo en los metadatos de LeRobot, meta/: no son datos "
                                    "del dataset)")
