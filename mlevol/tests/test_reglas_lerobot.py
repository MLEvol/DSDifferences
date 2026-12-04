"""LeRobot (4-dic): meta/info.json campo a campo y meta/stats.json."""

import json
import unittest

from _ayuda import ConCacheTemporal, hechos

from agente import config
from agente.reglas.base import Contexto
from agente.reglas.lerobot import ReglaLeRobot, regla_lerobot
from agente.taxonomia import clasificar

INFO_A = {"codebase_version": "v2.1", "robot_type": "aloha", "fps": 50, "total_episodes": 50, "total_frames": 20000,
          "total_chunks": 1, "chunks_size": 1000, "splits": {"train": "0:50"},
          "data_path": "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet", "features": {"a": 1}}


class TestLeRobot(ConCacheTemporal):
    def par(self, info_b, stats=(None, None), info_a=INFO_A):
        hs = []
        for lado, info, st in (("A", info_a, stats[0]), ("B", info_b, stats[1])):
            d = config.CACHE / "L" / lado / "meta" / "meta"
            d.mkdir(parents=True)
            meta = []
            if info is not None:
                (d / "info.json").write_text(json.dumps(info), encoding="utf-8")
                meta.append("meta/info.json")
            if st is not None:
                (d / "stats.json").write_text(st, encoding="utf-8")
                meta.append("meta/stats.json")
            hs.append(hechos(meta=meta))
        return hs

    def por_elemento(self, cambios):
        return {c["elemento"]: c for c in cambios}

    def test_contadores_y_splits_no_cuentan(self):
        """P20, N06: solo cambian los contadores y los rangos de episodios."""
        b = dict(INFO_A, total_episodes=60, total_frames=24000, splits={"train": "0:60"})
        cambios = regla_lerobot("L", *self.par(b))
        self.assertEqual([c["elemento"] for c in cambios], ["lerobot_contadores"])
        clasificar(cambios)
        self.assertEqual(cambios[0]["codigo"], "—")

    def test_codebase_version_es_c100(self):
        b = dict(INFO_A, codebase_version="v3.0")
        cambios = regla_lerobot("L", *self.par(b))
        clasificar(cambios)
        self.assertEqual([(c["elemento"], c["codigo"]) for c in cambios], [("lerobot_descriptivo", "C100")])

    def test_rutas_c100_solo_si_los_archivos_no_cambian(self):
        """P19: data_path cambia con el re-sharding (C710): no cuenta; sin cambio de archivos: C100."""
        b = dict(INFO_A, data_path="data/chunk-{chunk_index:03d}/file-{file_index:03d}.parquet", files_size_in_mb=500)
        cambios = regla_lerobot("L", *self.par(b))
        rutas = self.por_elemento(cambios)["lerobot_rutas"]
        self.assertIn("data_path", rutas["descripcion"])
        clasificar([rutas])
        self.assertEqual(rutas["codigo"], "C100")
        rutas2 = dict(rutas)
        clasificar([rutas2, {"elemento": "reorganizacion", "subtipo": "resharding"}])
        self.assertEqual(rutas2["codigo"], "—")

    def test_stats_no_cuenta_y_otras_claves_son_texto_libre(self):
        b = dict(INFO_A, nueva_clave="x")
        cambios = regla_lerobot("L", *self.par(b, stats=(None, "{}")))
        el = [c["elemento"] for c in cambios]
        self.assertEqual(sorted(el), ["lerobot_contadores", "otros_metadatos"])
        self.assertIn("meta/stats.json", [c["archivo"] for c in cambios])

    def test_formato_solo_en_meta_no_cuenta(self):
        """P19: meta/*.jsonl pasan a parquet en la v3; los datos siguen en parquet: no es C621."""
        hA, hB = self.par(dict(INFO_A, codebase_version="v3.0"))
        hA["datos"] = [{"ruta": r} for r in ("data/a.parquet", "meta/episodes.jsonl")]
        hB["datos"] = [{"ruta": r} for r in ("data/b.parquet", "meta/episodes/file-000.parquet")]
        formato = {"elemento": "formato", "descripcion": "desaparece .jsonl", "origen": "inventario", "subtipo": "tipo"}
        ctx = Contexto(par="L", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                       cambios=[formato])
        ctx = ReglaLeRobot().aplicar(ctx)
        self.assertEqual(formato["subtipo"], "lerobot_meta")
        clasificar(ctx.cambios)
        self.assertEqual(formato["codigo"], "—")
        # si los datos (fuera de meta/) también cambian de formato, sigue siendo C621
        hB["datos"] = [{"ruta": "data/b.csv"}]
        formato2 = dict(formato, subtipo="tipo")
        ReglaLeRobot().aplicar(Contexto(par="L", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[],
                                        fuera_inv=[], cambios=[formato2]))
        self.assertEqual(formato2["subtipo"], "tipo")

    def test_no_es_lerobot(self):
        cambios = regla_lerobot("L", *self.par({"x": 2}, info_a={"x": 1}))
        self.assertEqual(cambios, [])

    def test_sustituye_lo_del_modelo(self):
        b = dict(INFO_A, total_episodes=60)
        hA, hB = self.par(b)
        del_modelo = {"elemento": "otros_metadatos", "descripcion": "info.json cambia", "archivo": "meta/info.json",
                      "origen": "modelo"}
        ctx = Contexto(par="L", fila={}, hA=hA, hB=hB, hisA=None, hisB=None, cambios_inv=[], fuera_inv=[],
                       cambios=[del_modelo])
        ctx = ReglaLeRobot().aplicar(ctx)
        self.assertEqual([c["elemento"] for c in ctx.cambios], ["lerobot_contadores"])
        self.assertEqual(ctx.descartados, [del_modelo])


if __name__ == "__main__":
    unittest.main()
