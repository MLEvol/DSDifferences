# Decisiones de interpretación de la taxonomía

**Desde el 4-dic rige la taxonomía v0.1: [04dic-taxonomia-v01.md](04dic-taxonomia-v01.md).** Las decisiones del 21-nov
se conservan como historia; con la v0.1, "C110" es C710 (o C610 si solo cambian los nombres), "C120" es C720, la 06
("fuera de la taxonomía") ya no rige (P4: todo es C000 o C100) y la 07 (P03 → split) cambia por la regla de derivadas.

Interpretaciones ya implementadas en el agente. Las 10 del 21-nov salen de `resultados/propuestas_C000_C100_21nov.pdf` (sección 2) y están pendientes de confirmar por Alberto. Las 1 a 6 son interpretaciones del diagrama MultiFile; las 7 a 10, reclasificaciones de filas del Excel.

| Archivo | Decisión |
|---|---|
| [04dic-taxonomia-v01.md](04dic-taxonomia-v01.md) | **Taxonomía v0.1**: códigos, P1/P2/P4 y regla única de derivadas para lo declarado |
| [08dic-fecha-y-commits-no-son-c000.md](08dic-fecha-y-commits-no-son-c000.md) | **Fecha de la versión y commits**: datos del par, no C000 (Alberto, 8-dic); fechas del croissant, pendiente de confirmar |
| [21nov-01-que-es-c110.md](21nov-01-que-es-c110.md) | C110 = los mismos datos repartidos de otra forma |
| [21nov-02-archivos-anadidos-no-son-c110.md](21nov-02-archivos-anadidos-no-son-c110.md) | Archivos añadidos o quitados con las mismas columnas: filas nuevas o eliminadas (C421/C422) |
| [21nov-03-grupo-c-no-sale.md](21nov-03-grupo-c-no-sale.md) | El grupo C no sale como C100 |
| [21nov-04-subconjuntos-mismas-columnas.md](21nov-04-subconjuntos-mismas-columnas.md) | Subconjuntos con las mismas columnas se unen |
| [21nov-05-umbral-filas-repetidas.md](21nov-05-umbral-filas-repetidas.md) | Filas repetidas: 90 % |
| [21nov-06-fuera-de-la-taxonomia.md](21nov-06-fuera-de-la-taxonomia.md) | Lo que no está en el árbol no sale |
| [21nov-07-p03-split-pooled.md](21nov-07-p03-split-pooled.md) | P03 `pooled` → Train/Test split |
| [21nov-08-p04-procedencia-es-source.md](21nov-08-p04-procedencia-es-source.md) | P04 procedencia → Source |
| [21nov-09-p10-ultima-actualizacion.md](21nov-09-p10-ultima-actualizacion.md) | P10 última actualización → Creation date › Version |
| [21nov-10-p02-autora-de-la-cita.md](21nov-10-p02-autora-de-la-cita.md) | P02 autora de la cita → Citation |
| [22nov-archivo-inexistente.md](22nov-archivo-inexistente.md) | El archivo del cambio no existe en una versión (P15) |
| [23nov-split-desde-dataset-info.md](23nov-split-desde-dataset-info.md) | Split del modelo citado desde `dataset_info` sin splits nuevos en la cabecera (P11) |
| [23nov-reglas-fuente.md](23nov-reglas-fuente.md) | Source sin modelo: dominio de alojamiento (F1, P01) y modelo generador (F3, P04) |

Otros ajustes de reglas del 21-nov (README, "Ajustes del 21-nov"), documentados en el comentario de su regla:
- Se decide por los **nombres** de los archivos (P03): `agente/reglas/fragmentacion.py`.
- Una reorganización que solo toca archivos **no tabulares** queda "pendiente" (P09): `agente/reglas/fragmentacion.py` · `ReglaFragmentacion`.
- Un `split` del modelo cuya cita son las líneas de `configs` se descarta (P07, P09): `agente/reglas/cabecera_duplicada.py`.
- El separador se decide primero por la **cabecera** (N08): `agente/recoleccion/metadatos.py` · `detectar_separador`.
- Si una versión no tiene archivos tabulares, la tabla nueva no es C120 (N05): `agente/reglas/fragmentacion.py`.
- Si el modelo no da descripción, se pone el archivo y la cita (N03): `agente/reglas/finalizar.py`.
