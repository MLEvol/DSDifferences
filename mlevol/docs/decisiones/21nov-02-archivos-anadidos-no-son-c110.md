# 21-nov · 2. Archivos añadidos o quitados con las mismas columnas no son C110

**Estado:** propuesta del 21-nov (interpretación 2), pendiente de confirmar por Alberto. Es la que el PDF pide confirmar sobre todo.

**Lo que no decía el diagrama:** qué pasa si entre A y B solo se añaden (o solo se quitan) archivos con las mismas columnas.

**Decisión:** **no es C110**: son filas nuevas o eliminadas (C421/C422, herramienta de Joan). Se anotan en el informe ("Storage › Fragmentation (C100) › archivos añadidos o quitados"), pero no salen como C100.

**Por qué:** al unirlos como dice el diagrama, la tabla solo tiene más o menos filas.

**Ejemplos:** P20 (+10 Parquet), P06 (300 → 900), P03 (`pooled`), P11.

**En el código:**
- `agente/reglas/fragmentacion.py` · `regla_fragmentacion`: `tipo, interes = FRAGMENTOS, "no: son filas nuevas (C421, herramienta de Joan)"` (o eliminadas, C422).
- `agente/taxonomia.py` · `nodo_c000`: `FRAGMENTOS` → `"C421/C422 (Joan)"`, nodo `FILAS_ANADIDAS`.
- Test: `tests/test_reglas_fragmentacion.py` (`filas_nuevas`, `filas_eliminadas`).
