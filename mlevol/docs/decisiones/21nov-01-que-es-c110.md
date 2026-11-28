# 21-nov · 1. Qué cuenta como C110

**Estado:** propuesta del 21-nov (interpretación 1 de `resultados/propuestas_C000_C100_21nov.pdf`), pendiente de confirmar por Alberto.

**Lo que no decía el diagrama MultiFile:** qué cambio entre A y B es "Storage › Fragmentation › Horizontal (C110)".

**Decisión:** C110 = **los mismos datos repartidos de otra forma**: re-sharding (`-of-00009` → `-of-00006`), archivos renombrados con el mismo contenido o reagrupación de archivos.

**Por qué:** el diagrama une los archivos con las mismas columnas en una sola tabla; lo único que puede cambiar en el almacenamiento es *cómo* se reparten.

**Ejemplos:** P13 (la misma tabla pasa de 9 a 6 archivos), P19 (de 50 Parquet a 4 con las mismas columnas).

**En el código:**
- `agente/reglas/fragmentacion.py` · `regla_fragmentacion`: `tipo, interes = REORG, "sí"` cuando en la misma tabla hay archivos nuevos y quitados, o renombrados.
- `agente/reglas/reorganizacion.py` · `regla_reorganizacion` (grupo D): re-sharding, renombrados por hash o tamaño y reagrupación.
- `agente/taxonomia.py` · `nodo_c000`: `REORG` → código `C110`.
- Test: `tests/test_reglas_fragmentacion.py` (`resharding_c110`).
