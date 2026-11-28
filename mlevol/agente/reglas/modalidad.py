"""Modalidad (imagen, audio, vídeo, 3D) según las extensiones de los datos."""

from agente.recoleccion.metadatos import _modalidades
from agente.util import _txt
from agente.reglas.base import Contexto, Regla
from agente.reglas.cabecera_yaml import unir_con_modelo


def regla_modalidad(hA, hB):
    """Modalidad de los datos (imagen, audio, vídeo, 3D) por las extensiones de los archivos de datos."""
    ma, mb = _modalidades(hA), _modalidades(hB)
    if ma == mb:
        return []
    return [{"elemento": "modalidad",
             "descripcion": "Cambia la modalidad de los datos"
                            + (f"; aparece {_txt(mb - ma)}" if mb - ma else "")
                            + (f"; desaparece {_txt(ma - mb)}" if ma - mb else ""),
             "valor_A": _txt(ma), "valor_B": _txt(mb),
             "evidencia": "extensiones de los archivos de datos", "archivo": "(inventario)", "origen": "regla"}]


class ReglaModalidad(Regla):
    """Modalidad (15-nov): imagen, audio, vídeo o 3D según las extensiones de los datos."""
    nombre = "modalidad"

    def aplicar(self, ctx: Contexto) -> Contexto:
        # Va justo después de la cabecera YAML, como antes (regla_cabecera_yaml(hA, hB) + regla_modalidad(hA, hB)).
        unir_con_modelo(ctx, regla_modalidad(ctx.hA, ctx.hB))
        return ctx
