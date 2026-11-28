# 22-nov · El archivo del cambio no existe en una versión

**Estado:** regla del 22-nov.

**Caso (P15):** el `LICENSE` es nuevo en B, pero el modelo puso "CC BY 4.0" como licencia de A.

**Decisión:** si el archivo de un cambio de **licencia, fuente, procedencia o cita** no existe en una versión, el modelo no pudo leer ningún valor ahí: el valor de esa versión pasa a "—" y el cambio guarda en `ajuste` el motivo. Se ve en la sección "Valores corregidos por las reglas" del informe del par.

**Solo para esos elementos:** su valor se lee del texto del propio archivo. En formato, split o separador, un archivo nuevo en B sí puede tener un valor legítimo en A (P07: `gbb_jme.parquet` es nuevo y A era `.csv`).

**Orden:** va **después** de la regla de licencia (`LicenciaIgual`). Si la licencia es la misma en A y B, el cambio ya se descartó y no se corrige.

**En el código:** `agente/reglas/archivo_inexistente.py` · `ArchivoInexistente`; su posición está en `agente/pipeline.py` · `REGLAS`.

**Test:** `tests/test_reglas_licencia.py`.
