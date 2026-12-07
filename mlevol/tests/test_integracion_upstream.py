"""comprobar_upstream.py: pasa con el código actual de Joan y avisa claro si falta un nombre o cambia una firma."""
import textwrap
import unittest

import _integracion as I


class TestComprobarUpstream(unittest.TestCase):
    def test_pasa_con_el_codigo_actual(self):
        p = I.python("mlevol/comprobar_upstream.py", env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 0, I.salida_de(p))
        self.assertIn("Todo lo que mlevol usa de Joan sigue ahí", p.stdout)
        self.assertIn("reglas_joan.dataset_files = diffengine.datafiles.dataset_files", p.stdout)
        # descarga masiva: la carga ligera sigue siendo posible
        self.assertIn("OK      Fases 0 y 1 sin pandas ni el motor", p.stdout)
        self.assertIn("OK      carga ligera en un subproceso con el bloqueador", p.stdout)
        self.assertIn("OK      huella de version_extractor.run_extraction", p.stdout)

    def test_detecta_nombre_que_falta_y_firma_cambiada(self):
        """Se simula que Joan quita engine_config, cambia la firma de compare_revisions y el valor por defecto
        de cluster_commit_times (en memoria, en un subproceso)."""
        script = textwrap.dedent("""
            import os, sys
            sys.path.insert(0, "mlevol"); sys.path.insert(0, "src")
            os.environ["HF_TOKEN"] = "prueba"
            import eligibility_scan as es
            from diffengine import pairs
            del es.engine_config
            pairs.compare_revisions = lambda repo, viejo, nuevo, config=None: None
            es.cluster_commit_times.__defaults__ = (12.0,)
            import comprobar_upstream
            sys.exit(comprobar_upstream.main())
        """)
        p = I.python("-c", script, env=I.entorno(sin_token=True))
        self.assertEqual(p.returncode, 1, I.salida_de(p))
        self.assertIn("FALTA   eligibility_scan.engine_config", p.stdout)
        self.assertIn("CAMBIA  diffengine.pairs.compare_revisions", p.stdout)
        self.assertIn("encontrado: (repo, viejo, nuevo, config)", p.stdout)
        self.assertIn("CAMBIA  eligibility_scan.cluster_commit_times.__defaults__", p.stdout)
        self.assertIn("PROBLEMA", p.stdout)


if __name__ == "__main__":
    unittest.main()
