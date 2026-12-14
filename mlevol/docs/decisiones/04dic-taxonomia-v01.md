# 4-dic: taxonomía v0.1 (Dataset Version Differences Taxonomy, diciembre 2026)

Fuentes: el documento de los asesores (`DSDifferences taxonomy Validation (1).pdf`, v0.1) y
`criterios_taxonomia_v01.md` (regla del 3-dic: ser fieles al documento). Sustituye a la taxonomía del 20-nov
(C000 = metadatos, C100 = fragmentación con C110/C120, y "fuera de la taxonomía"). Las decisiones del 21-nov sobre el
diagrama MultiFile (01–05) siguen valiendo con los códigos nuevos; la 06 ("fuera de la taxonomía") y la 07 (P03) cambian.

## Principios del documento que aplica el agente

- **P1**: los archivos no tabulares no cuentan (PDF, vídeos…): su reorganización o formato se anota y no cuenta.
- **P2**: las diferencias derivadas no cuentan (tamaños, contadores, columnas declaradas, estadísticas).
- **P4**: no hay lista cerrada para la información relacionada: todo es C000 (External) o C100 (Internal).
- **P5/P6**: MultiFile; un cambio puede llevar varios códigos.

## Códigos que da el agente

| Elemento del agente | v0.1 |
|---|---|
| licencia, fuente, procedencia, cita, fecha de la versión, commits, contribuidores, tareas, etiquetas, acceso, nombre (`pretty_name`) | **C000** Context (External). **Desde el 8-dic** la fecha de la versión y los commits ya no: son datos del par ([08dic-fecha-y-commits-no-son-c000.md](08dic-fecha-y-commits-no-son-c000.md)) |
| idioma, modalidad, temporal (periodo, frecuencia, muestreo), valores categóricos; LeRobot `fps`, `robot_type`, `features`, `codebase_version` | **C100** Semantics (Internal) |
| texto libre (README, documentos, campos YAML sueltos, otras claves de `meta/info.json`) | **C000 o C100** según la 4ª pregunta al modelo (definiciones literales del documento). Sin modelo o con una respuesta inválida: **`C000/C100`** (cuenta, sin decidir) |
| tamaño real, tamaño declarado, columnas declaradas; LeRobot `total_*`, `splits` y `meta/stats.json` | **no cuenta** (P2) |
| renombrar o mover archivos tabulares con el mismo contenido | **C610** Storage location |
| formato medido (extensión de los archivos de datos) | **C621** Format type |
| separador de campos medido; compresión (`.csv` → `.csv.gz`) | **C622** Format configuration |
| separador decimal | C323: lo da la herramienta de Joan; el agente lo anota y no lo cuenta como suyo |
| re-sharding o reagrupación de las filas de la misma tabla | **C710** Horizontal |
| columnas distintas entre archivos | C720 Vertical: se anota, no sale (diagrama MultiFile) |
| archivos añadidos o quitados con las mismas columnas | C421/C422 de Joan (sin cambio) |
| reorganización solo de archivos no tabulares | **no cuenta** (P1) |

Nombres: los del documento. Nombre corto de una palabra **solo** para C000 "Context" y C100 "Semantics"
(provisionales, en `mlevol/taxonomia.json`).

## Regla única de derivadas para lo declarado (respuestas del 4-dic)

Lo que solo **declara** la tarjeta (split, `configs`, formato o separador declarados en un archivo de metadatos, y las
rutas de LeRobot `data_path`, `video_path`, `chunks_size`…) es **C100 solo si los archivos no cambian**. Si lo
declarado refleja un cambio real que ya sale (C421/C422, C610, C621, C622, C710 o tablas nuevas/eliminadas), **no
cuenta** (P2). Las rutas de LeRobot solo dependen de C610/C710.

- Lo calcula `agente/taxonomia.py` (`cambios_fisicos`, `codigo_v01`) con lo que mide el agente en el par.
- En la ejecución integrada (`python -m mlevol`), el exportador y el informe común aplican además los C421/C422 de Joan
  (`integracion/formato_joan.py`, `cambios_del_par`).
- Formato o separador del modelo: C100 solo si la cita sale de un archivo de metadatos; si cita `.gitignore`, un
  script o una lista de archivos, se descarta (P04). Si lo declarado ya estaba en A y las líneas nuevas solo acompañan
  a archivos nuevos, se descarta como "posible diferencia derivada (a revisar)" (P01, croissant).

**P03 cambia frente a `criterios_taxonomia_v01.md`**: el split `pooled` llega con
`data/pooled-00000-of-00001.parquet` (mismas columnas → C421 de Joan), así que con esta regla **no cuenta**. La fila
"P03 → C100" de los criterios suponía que no cambiaban los archivos.

## Implementación

- `mlevol/taxonomia.json`: árbol v0.1, papel de cada elemento (`elementos`) y motivos.
- `agente/taxonomia.py`: `codigo_v01`, `clasificar`, `cambios_fisicos`, `es_tabular`.
- Reglas nuevas: `reglas/lerobot.py` (antes de documentos) y `reglas/clasificar.py` (4ª pregunta, antes de Finalizar).
  Los prompts 1–3 no cambian: las respuestas guardadas del modelo se reutilizan (`tests/test_prompts_sin_cambios.py`).
- Las claves del `.json` (`cambios_c100`, `otros_cambios_no_c100`) se mantienen por compatibilidad.
- Lo que no cuenta sigue en el `.json` y el `.md`, con código "—" y su motivo (P1, P2), para la trazabilidad.

## Decisiones del 4-dic tras revisar el primer informe

1. **P03**: el split `pooled` no cuenta (se corrige `criterios_taxonomia_v01.md`).
2. **P04**: split C100 con el agente solo; a revisar en la ejecución integrada (si Joan da C421, no cuenta).
3. **P01 croissant** (`encodingFormat`): descartado como posible diferencia derivada, a revisar.
4. **Conteos del README** (filas 18, 47 y 63 del Excel): derivados, no cuentan (P2). En P05 solo cuenta la parte de
   descripción del README.
5. **meta/ de LeRobot** (P19): son metadatos, no datos del dataset. Un cambio de formato que solo está en `meta/`
   (jsonl → parquet en la v3) no es C621: lo explica `codebase_version` (C100). `reglas/lerobot.py`, subtipo
   `lerobot_meta`; tampoco cuenta como cambio físico para la regla de derivadas.
6. **P20, fila 128**: no cuenta (P1, vídeos renombrados). Los "103 archivos" del Excel coinciden con los 103 parquet
   de `data/` que conservan el nombre y cambian de contenido (renumerados): cambio de datos de Joan.
7. **dataset_info.json / dataset_infos.json** (P13): no cuentan (P2), igual que `dataset_info` en la cabecera. Se
   aplica a todo archivo con ese nombre (también P10), aunque el modelo lo clasifique.
8. **Versión y fechas del croissant** (fila 5, P01; también P02): `version`, `dateModified`, `datePublished` y
   `dateCreated` → C000 (`reglas/croissant.py`, elemento `version_declarada`). El resto del croissant sigue a revisar.
   **Desde el 14-dic** (extensión de la decisión del 8-dic, pendiente de confirmar con Alberto) las tres fechas van
   aparte, en `fecha_declarada` (dato del par, no cuenta); `version` sigue siendo C000.

La referencia del test de regresión pasa a `resultados_referencia_v01/`; `resultados_referencia/` se conserva.

## Segunda revisión del 4-dic

- **dataset_info(s).json**: confirmado que la regla se aplica a todos (también P10, fila 90). La fecha del README de
  P10 (fila 91) sigue siendo C000.
- **Campos RAI del croissant** (`rai:dataCollection*`, `rai:dataUseCases`, `rai:dataBiases`, `rai:dataLimitations`,
  `rai:personalSensitiveInformation` y el resto de `rai:*`): **C000 sin pasar por el modelo** (metodología de
  recolección y uso: ejemplos explícitos de C000 en la v0.1). `reglas/croissant.py`, elemento `rai_croissant`; lo que
  el modelo diga de esos campos como texto libre se sustituye. Arregla la fila 8 (P01).
- **Revisión manual del texto libre** (columna `codigo_v01` de `excel_v01.csv`): filas 46, 58, 59, 106, 117, 118 y
  119 → C000; filas 71, 72 y 80 → C100; fila 105 → "C000 + C100 (conteos no cuentan)"; fila 127 → no cuenta (P2);
  fila 63 → "C000 (a revisar)". El agente difiere en las filas 80, 105 y 127 (ver el informe).
