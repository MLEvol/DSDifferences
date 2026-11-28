"""El parche de horas (integracion/joan.py) con las funciones reales de Joan, en un subproceso."""
import json
import textwrap
import unittest

import _integracion as I

SCRIPT = textwrap.dedent("""
    import json, sys
    from datetime import datetime, timedelta
    from types import SimpleNamespace
    sys.path.insert(0, "mlevol")
    from integracion import joan
    J = joan.cargar(sin_conexion=True)            # HF_TOKEN ficticio en memoria
    es, ve = J.es, J.ve
    t0 = datetime(2026, 1, 1)
    tiempos = [t0, t0 + timedelta(hours=10), t0 + timedelta(hours=40)]   # huecos de 10 h y 30 h
    commits = [SimpleNamespace(created_at=t) for t in tiempos]
    out = {"antes": {"sesiones": len(es.cluster_commit_times(tiempos)),
                     "disperso": es.has_time_dispersed_substantive_commits(tiempos[:2]),
                     "criterio": es.eligibility_criterion(0, 2, commits[:2])}}
    reg = joan.Registro()
    out["umbral_codigo"] = joan.aplicar_umbral(es, 24.0, reg)
    reg.local.dataset_id = "o/d"
    out["despues"] = {"sesiones": len(es.cluster_commit_times(tiempos)),
                      "sesiones_ve": len(ve.cluster_commit_times(tiempos)),      # importada por nombre
                      "disperso": es.has_time_dispersed_substantive_commits(tiempos[:2]),
                      "criterio": es.eligibility_criterion(0, 2, commits[:2]),
                      "criterio_3": es.eligibility_criterion(0, 2, commits),
                      "constante": es.MIN_SUBSTANTIVE_GAP_HOURS,
                      "motivo_B": es.ELIGIBILITY_REASONS["B"]}
    out["registro"] = reg.criterios
    print("JSON" + json.dumps(out))
""")


class TestParcheHoras(unittest.TestCase):
    def test_24h_frente_a_6h(self):
        p = I.python("-c", SCRIPT, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        r = json.loads(p.stdout.split("JSON", 1)[1])
        self.assertEqual(r["umbral_codigo"], 6.0)
        # 6 h (código de Joan): tres sesiones; con dos commits a 10 h, criterio B
        self.assertEqual(r["antes"], {"sesiones": 3, "disperso": True, "criterio": "B"})
        d = r["despues"]
        self.assertEqual(d["sesiones"], 2)                   # 24 h: el hueco de 10 h ya no separa
        self.assertEqual(d["sesiones_ve"], 2)                # también en la Fase 1b (version_extractor)
        self.assertFalse(d["disperso"])
        self.assertIsNone(d["criterio"])                     # 10 h < 24 h: deja de ser elegible por B
        self.assertEqual(d["criterio_3"], "B")               # el hueco de 30 h sí
        self.assertEqual(d["constante"], 24.0)
        self.assertIn("24h", d["motivo_B"])
        self.assertIn("parche en memoria", d["motivo_B"])
        # se anota el criterio con el umbral del código (6 h) y con el aplicado (24 h), sin llamadas nuevas
        self.assertEqual(r["registro"]["o/d"], {"criterio_codigo": "B", "criterio_umbral": "B"})

    def test_classify_dataset_acepta_metadata(self):
        """develop añadió classify_dataset(..., metadata=None): el envoltorio lo pasa (medir_joan.py no lo hacía)."""
        script = textwrap.dedent("""
            import sys
            sys.path.insert(0, "mlevol")
            from integracion import joan
            J = joan.cargar(sin_conexion=True)
            vistos = []
            J.es.classify_dataset = lambda dataset_id, tags_only=False, metadata=None: vistos.append(
                (dataset_id, tags_only, metadata)) or {"ok": True}
            joan.aplicar_umbral(J.es, 24.0, joan.Registro())
            r = J.es.classify_dataset("o/d", tags_only=False, metadata={"license": "mit"})
            assert r == {"ok": True} and vistos == [("o/d", False, {"license": "mit"})], vistos
            print("OK")
        """)
        p = I.python("-c", script, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertIn("OK", p.stdout)


if __name__ == "__main__":
    unittest.main()
