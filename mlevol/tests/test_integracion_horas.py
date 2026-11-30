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


SCRIPT_CAMINO = textwrap.dedent("""
    # Uso: python -c SCRIPT <horas> <camino: mlevol|medir_joan> [<umbral base simulado> [aceptar]]
    import csv, json, sys, tempfile
    from datetime import datetime, timedelta
    from pathlib import Path
    from types import SimpleNamespace
    sys.path.insert(0, "mlevol")
    sys.path.insert(0, "mlevol/servidor")
    from integracion import joan
    J = joan.cargar(sin_conexion=True)
    es, ve = J.es, J.ve
    horas, camino = float(sys.argv[1]), sys.argv[2]
    if len(sys.argv) > 3:                                   # Joan cambia MIN_SUBSTANTIVE_GAP_HOURS (simulado)
        b = float(sys.argv[3])
        es.MIN_SUBSTANTIVE_GAP_HOURS = b
        es.cluster_commit_times.__defaults__ = (b,)
        es.has_time_dispersed_substantive_commits.__defaults__ = (b,)
    aceptar = len(sys.argv) > 4
    t0 = datetime(2026, 1, 1)
    tiempos = [t0, t0 + timedelta(hours=10), t0 + timedelta(hours=40)]   # huecos de 10 h y 30 h
    commits = [SimpleNamespace(created_at=t) for t in tiempos]

    def clasificar_falso(dataset_id, tags_only=False, metadata=None):   # sin red: usa el criterio parcheado
        c = es.eligibility_criterion(0, 2, commits[:2])
        return {"eligible": bool(c), "eligibility_reason": c or "", "status": "ok", "error_category": "",
                "num_tags": 0, "num_branches": 2, "num_tabular_commits": 2}

    es.classify_dataset = clasificar_falso
    reg = joan.Registro()
    if camino == "medir_joan":
        import medir_joan
        base = medir_joan.comprobar_umbral_base(es, aceptar)
        ruta = Path(tempfile.mkdtemp()) / "tiempos_joan.csv"
        crono = medir_joan.Cronometros(ruta, medir_joan.campos_tiempos(base))
        medir_joan.instalar_parches(es, ve, J.pairs, horas, crono, reg)
        es.classify_dataset("o/d")
        with open(ruta, newline="", encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        col = [c for c in filas[0] if c.startswith("criterio_") and c != "criterio_umbral"][0]
        anotado = {"columna": col, "base": filas[0][col], "umbral": filas[0]["criterio_umbral"]}
    else:
        base = joan.aplicar_umbral(es, horas, reg)
        es.classify_dataset("o/d")
        c = reg.criterios["o/d"]
        anotado = {"columna": None, "base": c["criterio_codigo"], "umbral": c["criterio_umbral"]}
    out = {"base": base,
           "sesiones": len(es.cluster_commit_times(tiempos)), "sesiones_ve": len(ve.cluster_commit_times(tiempos)),
           "disperso": es.has_time_dispersed_substantive_commits(tiempos[:2]),
           "criterio": es.eligibility_criterion(0, 2, commits[:2]),
           "criterio_3": es.eligibility_criterion(0, 2, commits),
           "constante": es.MIN_SUBSTANTIVE_GAP_HOURS, "motivo_B": es.ELIGIBILITY_REASONS["B"],
           "modulos": [es.has_time_dispersed_substantive_commits.__module__, es.eligibility_criterion.__module__],
           "anotado": anotado}
    print("JSON" + json.dumps(out))
""")


def camino(horas, cual, *extra):
    p = I.python("-c", SCRIPT_CAMINO, horas, cual, *extra, env=I.entorno(sin_token=True))
    return p, (json.loads(p.stdout.split("JSON", 1)[1]) if "JSON" in p.stdout else None)


class TestMismoParche(unittest.TestCase):
    """`python -m mlevol` (integracion/joan.py) y servidor/medir_joan.py aplican el MISMO parche de horas."""

    def test_mismas_sesiones_con_6_y_24_horas(self):
        esperado = {6.0: {"sesiones": 3, "disperso": True, "criterio": "B", "umbral": "B"},
                    24.0: {"sesiones": 2, "disperso": False, "criterio": None, "umbral": ""}}
        for horas, e in esperado.items():
            with self.subTest(horas=horas):
                pm, m = camino(horas, "mlevol")
                pj, j = camino(horas, "medir_joan")
                self.assertEqual(pm.returncode, 0, I.salida_de(pm))
                self.assertEqual(pj.returncode, 0, I.salida_de(pj))
                anot_m, anot_j = m.pop("anotado"), j.pop("anotado")
                self.assertEqual(m, j)                                   # el mismo parche, los mismos resultados
                self.assertEqual(m["modulos"], ["integracion.joan", "integracion.joan"])
                self.assertEqual((m["sesiones"], m["sesiones_ve"]), (e["sesiones"], e["sesiones"]))
                self.assertEqual(m["disperso"], e["disperso"])
                self.assertEqual(m["criterio"], e["criterio"])
                self.assertEqual(m["criterio_3"], "B")
                self.assertEqual(m["constante"], horas)
                self.assertEqual(m["base"], 6.0)
                # el criterio con el umbral base (6 h) y con el aplicado, en registro.criterios y en tiempos_joan.csv
                self.assertEqual(anot_j["columna"], "criterio_6h")
                self.assertEqual((anot_m["base"], anot_m["umbral"]), ("B", e["umbral"]))
                self.assertEqual((anot_j["base"], anot_j["umbral"]), ("B", e["umbral"]))

    def test_medir_joan_se_detiene_si_el_umbral_base_no_es_6(self):
        p, r = camino(24, "medir_joan", 12)
        self.assertNotEqual(p.returncode, 0)
        self.assertIsNone(r)
        self.assertIn("MIN_SUBSTANTIVE_GAP_HOURS ahora es 12 h", p.stderr)
        self.assertIn("--aceptar-umbral-base-distinto", p.stderr)

    def test_medir_joan_acepta_otro_umbral_base_con_la_opcion(self):
        p, r = camino(24, "medir_joan", 12, "aceptar")
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertIn("AVISO", p.stdout)
        self.assertEqual(r["base"], 12.0)
        self.assertEqual(r["anotado"]["columna"], "criterio_12h")       # la columna lleva el valor real
        self.assertIn("en el codi 12h", r["motivo_B"])

    def test_mlevol_avisa_y_el_informe_lleva_el_umbral_base_real(self):
        p, r = camino(24, "mlevol", 12)
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertIn("ahora es 12 h", p.stdout)
        self.assertEqual(r["base"], 12.0)
        from integracion import informe
        umbrales = {"umbral_base_h": r["base"], "umbral_aplicado_h": 24.0}
        filas = informe.filas_informe([{"par": "J0001", "repo": "o/d", "version_a": "a" * 40, "version_b": "b" * 40}],
                                      [], [], [], [], {}, {}, umbrales=umbrales)
        self.assertEqual((filas[0]["umbral_base_h"], filas[0]["umbral_aplicado_h"]), ("12", "24"))
        carpeta = I.carpeta_corta()
        try:
            informe.escribir(carpeta, filas, umbrales=umbrales)
            md = (carpeta / "informe_comun.md").read_text(encoding="utf-8")
            self.assertIn("en el código de Joan 12 h", md)
            self.assertIn("aplicado 24 h", md)
        finally:
            I.borrar(carpeta)


if __name__ == "__main__":
    unittest.main()
