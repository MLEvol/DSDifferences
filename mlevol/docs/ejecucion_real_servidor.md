# Ejecución real en el servidor de GPU

**Objetivo (miércoles 9-dic).** Hacer una ejecución con datos reales que se pueda ver en la interfaz de Joan:
analizar sin conexión los **188 pares** ya descargados en el servidor de GPU (`srv_a_fork`: 31 pares de una muestra
aleatoria de 5 000 datasets; `srv_b2`: 157 pares que no son una muestra aleatoria), con la herramienta de Joan y con
el agente C000/C100 usando **el modelo en todos los pares** (`--backend ollama`, decisión de los asesores). Después,
exportar al formato de Joan, armar sus carpetas `data/run_<id>/`, construir el DuckDB y abrir la interfaz.

El plan empieza con la **mudanza** que pidió el responsable del servidor: el código y los resultados van al home, los
temporales al scratch y los datasets a la carpeta de datasets del grupo.

Este documento sirve para cualquier persona, no solo para quien lo escribió. Todo lo que hace falta está en el
repositorio (https://github.com/MLEvol/DSDifferences, rama `mlevol/integracion`), menos los valores reales de los
servidores.

## Lo que hay que tener antes

- **Los valores de los servidores**, en `mlevol/servidor/valores_servidor.sh`. Ese archivo no está en Git
  (`mlevol/.gitignore`) y se crea a mano desde la plantilla `mlevol/servidor/valores_servidor.ejemplo.sh`: uno en la
  laptop y otro en el servidor de GPU. **En el repositorio no va ningún valor real**: ni direcciones, usuarios o
  rutas de los servidores, ni nombres de carpetas o grupos, ni notas de la red, del disco o de versiones. Antes de
  cada commit se ejecuta `bash mlevol/servidor/buscar_valores.sh`, que lo comprueba (ver «El escáner de valores»,
  abajo).
- **La contraseña del servidor de GPU.** Se escribe a mano cada vez que la pida `ssh` o `scp`; no se guarda en
  ningún sitio.
- **La rama subida a GitHub** (`git push origin mlevol/integracion`), para clonarla en el servidor.

| Variable | Qué es |
|---|---|
| `SERVIDOR_GPU`, `USUARIO` | para `ssh`/`scp` al servidor de GPU |
| `DATOS_VIEJOS` | la carpeta del servidor donde estaba todo hasta el 6-dic (se vacía al final) |
| `HOME_SERVIDOR` | tu home en el servidor: el código (`DSDifferences/`) y los resultados (`resultados/`) |
| `TEMPORALES` | tu carpeta de temporales en el scratch: `TMPDIR`, `HF_HOME`, `XDG_CACHE_HOME`, `PIP_CACHE_DIR` |
| `DATASETS_DESTINO` | tu subcarpeta de la carpeta de datasets del grupo: allí van las descargas (`mediciones/`) |
| `MODELOS_OLLAMA` | la carpeta compartida de modelos de Ollama: **solo lectura**, no se borra ni se mueve nada |
| `RESULTADOS_LOCAL`, `COPIA_INTERFAZ`, `VENV_INTERFAZ` | solo en la máquina de la interfaz (ver «La interfaz») |

### El escáner de valores (`buscar_valores.sh`, 14-dic)

```bash
bash mlevol/servidor/buscar_valores.sh [ruta de valores_servidor.sh]                  # todo el repositorio
bash mlevol/servidor/buscar_valores.sh --solo-nuevos [<ref>] [ruta de valores_servidor.sh]   # antes de cada commit
bash mlevol/servidor/buscar_valores.sh -h                                             # ayuda completa
```

Se ejecuta desde cualquier carpeta del repositorio que se quiere revisar (también sirve para otros repositorios: se
llama al script por su ruta y se le pasa la ruta del archivo de valores). Nunca escribe un valor: solo el nombre de la
variable y `archivo:línea`.

- **Salida 1** solo si un **valor completo** (o una parte de `usuario@servidor`, o `$USERNAME`/`$USER`) está en un
  archivo no excluido. **Salida 0** en otro caso, aunque haya avisos. **Salida 2**: error de uso.
- **AVISOS**: coincidencias de un solo segmento de una ruta («parte N de la ruta»: un nombre de carpeta). Se revisan
  a mano y no cambian la salida. No se avisa por segmentos de menos de `BUSCAR_VALORES_MIN_SEGMENTO` caracteres (4)
  ni por palabras corrientes (`home`, `data`, `datos`, `tmp`, `temp`, `results`, `resultados`, `venv`, `users`,
  `documents`…; `BUSCAR_VALORES_PALABRAS` añade más).
- **IGNORADO**: coincidencias en archivos excluidos, por motivo y con cuántas son. Se excluyen `data/run_*/` (datos de
  Joan), los archivos **idénticos a `upstream/main`** (sin red, con lo que ya trajo `git fetch upstream`;
  `BUSCAR_VALORES_UPSTREAM` cambia la referencia y vacío lo desactiva), los patrones de `BUSCAR_VALORES_EXCLUIR` y los
  del archivo opcional `.buscar_valores_excluir` de la raíz (un patrón por línea; `carpeta/` = todo lo de dentro).
- **`--solo-nuevos [<ref>]`**: solo los archivos cambiados respecto a `<ref>` (por defecto `origin/<rama actual>`),
  incluido lo no confirmado, más los no rastreados. Si `<ref>` no existe, sale con 2.

Situación de partida en el servidor (Linux, sin sudo; qwen2.5:7b compartido; Ollama con otra versión que la de la
laptop). En `$DATOS_VIEJOS` hay:

- `mlevol_fork/`: el código y el venv viejos, que se sustituyen;
- `mediciones/srv_a_fork/`: unos 930 MB, la descarga completa de la muestra aleatoria con su embudo, 31 pares (23
  por debajo del tope);
- `mediciones/srv_a/`: unos 145 MB, solo resultados;
- `mediciones/srv_b2/`: unos 6,5 GB, 157 pares;
- el archivo de entorno viejo y las estimaciones `.md`.

## Horas que hay que reservar

Las cifras salen de lo ya medido: el modelo en el servidor, **17,4 s por par**; la comparación de Joan sin conexión,
**unos 6,9 s por par** en `srv_a_fork`. Para `srv_b2` se da también el caso de que tarde más por par, escalando por el
tamaño: 6,5 GB / 157 = 41 MB por par, frente a 30 MB por par en `srv_a_fork`.

| Paso | Dónde | Estimación |
|---|---|---|
| 0. Conectar, clonar | servidor | 5 min |
| 1–2. Entorno y venv (pip de pandas, pyarrow, dbt, streamlit…) | servidor | 10–20 min |
| 3. Mudanza | servidor | < 1 min con `mv` (mismo sistema de archivos); 10–30 min con `rsync` (unos 7,6 GB) |
| 4–5. Ollama y preparar | servidor | 2 min |
| 6. Analizar `srv_a_fork` | servidor | Joan 31 × 6,9 s ≈ 4 min + agente 23 × 17,4 s ≈ 7 min → **≈ 11 min** |
| 6. Analizar `srv_b2` | servidor | Joan 157 × 6,9–9,5 s ≈ 18–25 min + agente ≤ 157 × 17,4 s ≈ 46 min → **≈ 64–71 min** |
| 7–10. run_dir, dbt, comprobar, empaquetar | servidor | 5–10 min |
| 11–12. Copiar lo ligero y vaciar `$DATOS_VIEJOS` | servidor | 5–15 min (una confirmación por elemento) |
| Interfaz (traer, copia, warehouse, abrir) | laptop | 15–30 min (más si hay que crear el venv) |

Total en el servidor: unas **2–2,5 h** (el análisis, ≈ 1,3 h). **Reserva 4 h**, porque la GPU es compartida y el
tiempo por par del modelo puede subir. En `srv_b2` se toma como tope que todos los pares pasen por el agente: los
`too_large` no pasan, así que tardará menos.

## 0. Conectar y clonar (servidor, a mano)

```bash
# laptop (Git Bash): carga los valores y entra
source mlevol/servidor/valores_servidor.sh
ssh "$USUARIO@$SERVIDOR_GPU"                    # escribe la contraseña

# servidor (bash)
tmux new -s real                                 # si se corta: ssh … y luego tmux attach -t real
nano ~/valores_servidor.sh                       # copia la plantilla y escribe los valores reales
source ~/valores_servidor.sh
git clone --branch mlevol/integracion https://github.com/MLEvol/DSDifferences.git "$HOME_SERVIDOR/DSDifferences"
cd "$HOME_SERVIDOR/DSDifferences"
git log -1 --oneline                             # tiene que ser el último commit subido (el del plan de ejecución)
mv ~/valores_servidor.sh mlevol/servidor/valores_servidor.sh
git status --short                               # vacío: valores_servidor.sh está ignorado
```

El repositorio es público y no hacen falta credenciales. **Si el servidor no llega a GitHub**, usa el bundle de
respaldo:

```bash
# laptop (Git Bash)
scp ~/Documents/DSDifferences_mlevol_integracion_*.bundle "$USUARIO@$SERVIDOR_GPU:$HOME_SERVIDOR/"
# servidor
git clone --branch mlevol/integracion "$HOME_SERVIDOR"/DSDifferences_mlevol_integracion_*.bundle "$HOME_SERVIDOR/DSDifferences"
```

A partir de aquí, **todos los comandos son en el servidor**, dentro de tmux, desde `$HOME_SERVIDOR/DSDifferences`,
con `bash mlevol/servidor/ejecucion_real.sh <paso>`. Cada paso:

- deja un registro en `$EJECUCION/registros/<paso>.log`;
- anota cuánto tardó en `$EJECUCION/tiempos_pasos.tsv`;
- se para con un mensaje de ERROR si algo no cuadra.

Se puede relanzar.

## 1. `entorno`

```bash
bash mlevol/servidor/ejecucion_real.sh entorno
source "$HOME_SERVIDOR/entorno_mlevol.sh"        # en cada sesión nueva
```

Escribe `$HOME_SERVIDOR/entorno_mlevol.sh`, que hace esto:

- carga `valores_servidor.sh`;
- fija `EJECUCION=$HOME_SERVIDOR/resultados/ejecucion_real_<fecha>`, la carpeta de esta ejecución;
- fija `MEDICIONES=$DATASETS_DESTINO/mediciones`;
- manda los temporales y las cachés a `$TEMPORALES`: `TMPDIR`, `HF_HOME`, `XDG_CACHE_HOME` y `PIP_CACHE_DIR`;
- trabaja sin conexión: `HF_TOKEN=sin_conexion` (de relleno) y `HF_HUB_OFFLINE=1`.

Crea también el informe de resultados, `$EJECUCION/informe_ejecucion_real.md`. **El informe y los registros llevan
rutas reales: se quedan en el servidor y en la laptop, nunca en el repositorio.**

## 2. `venv`

Crea `venv/` en el clon con `requirements.txt` de Joan y `mlevol/requirements.txt`. Hace falta Python 3.11 o más;
si `python3` es más viejo, usa `PYTHON=python3.12 bash … venv`. Al final ejecuta `mlevol/comprobar_upstream.py`.
Sustituye al venv viejo de `$DATOS_VIEJOS/mlevol_fork`, que se borra en el paso 12.

## 3. `mudanza`

Mueve `$DATOS_VIEJOS/mediciones` a `$DATASETS_DESTINO/mediciones`. Antes enseña `du` y `df -P` y compara con `stat`
el dispositivo de las dos carpetas:

- **mismo sistema de archivos**: `mv`, que es instantáneo (no copia nada). Pide confirmación;
- **distinto**: `rsync -aH`, que conserva los enlaces de la caché de Hugging Face. Comprueba la copia con
  `rsync -n` y **no borra el origen**: se borra en el paso 12, con tu confirmación.

## 4. `ollama`

El Ollama del servidor es **compartido**. Este paso solo pregunta al servicio (`$OLLAMA_URL/api/version` y
`/api/tags`):

- **nunca** arranca un `ollama serve` propio;
- **nunca** descarga un modelo;
- **nunca** escribe en `$MODELOS_OLLAMA`.

Si el servicio no responde o no tiene `qwen2.5:7b`, el script **se para** y hay que consultarlo con el responsable
del servidor. Si todo está, anota en el informe la versión de Ollama (`ollama --version`), `ollama list` y el
**digest** del modelo: con otra versión u otro digest, las respuestas del modelo pueden cambiar.

## 5. `preparar`

Crea `$EJECUCION/srv_a_fork/` y `$EJECUCION/srv_b2/` en el home. Cada una lleva:

- **enlaces simbólicos** a las descargas: `descarga/` y `agente/cache/` de `$MEDICIONES/<medición>`;
- una copia de las entradas pequeñas: `pares.csv` (o `pares_joan.csv`), la Fase 0 (`joan/run_*/` con su embudo),
  `versions.csv` y `eligibility_report.csv`.

Así los resultados, y la **caché nueva del modelo** (`agente/resultados/*_llm/`, sin nada copiado de la laptop),
quedan en el home y en esa carpeta, sin tocar las descargas. Se probó en Windows, con enlaces de directorio
(*junction*), sobre la descarga de prueba `prueba_sep`. El resultado fue el mismo que sin enlaces: 0 intentos de
conexión, y los datos enlazados sin ningún cambio.

## 6. `analizar` (el paso largo)

```bash
bash mlevol/servidor/ejecucion_real.sh analizar srv_a_fork     # ≈ 11 min
bash mlevol/servidor/ejecucion_real.sh analizar srv_b2         # ≈ 64–71 min
```

Cada uno ejecuta:

```bash
python -m mlevol --sin-conexion --salida $EJECUCION/<medición> --backend ollama --modelo qwen2.5:7b --horas 24 --max-dataset-mb 500
```

Eso hace, en un proceso:

- la Fase 2 de Joan sin conexión (lee los árboles guardados en `descarga/joan_arboles/`);
- el agente con el modelo en todos los pares que analiza;
- el informe común (`informe_comun_sin_conexion.csv/.md/.json`);
- la exportación al formato de Joan (`formato_joan_sin_conexion/`, con `formato_joan.py`): `change_classification.csv`
  (Joan + mlevol), `change_classification_mlevol.csv` y `change_evidence.csv`.

Las dos cifras:

- **24 h** es el umbral entre sesiones de commits. Se usa en el criterio B de elegibilidad (≥ 2 sesiones que tocan
  datos tabulares) y para agrupar commits en versiones. Es la decisión del asesor: en el código de Joan son 6 h
  (`MIN_SUBSTANTIVE_GAP_HOURS`) y mlevol aplica 24 h con un parche en memoria (`integracion/joan.py`,
  `aplicar_umbral`). Es el mismo valor con el que se hizo la Fase 0 de las dos mediciones, así que los pares no
  cambian.
- **500 MB** es el tope de Joan para un par: la suma del tamaño de los datos de las dos versiones, en MB de 1024².
  Por encima, el par queda `too_large`: no se baja, no se compara y no pasa por el agente. Es el valor por defecto de
  Joan y el que se usó en la descarga.

Un código de salida 1 **no** para el script: quiere decir que algún par dio error o intento de conexión, y el paso 9
lo detalla. **Caso conocido: J0017** (risaleinur, `identical_content`) falla sin conexión porque a su descarga (la
antigua) le falta la información de la revisión. Queda anotado en el informe y no detiene nada. La descarga actual
ya no tiene ese fallo. Si `analizar` se corta, se relanza: el agente reutiliza las respuestas del modelo ya
guardadas en esa carpeta y Joan escribe un `joan/run_N` nuevo (se usa el último).

## 7. `run_dir`

`mlevol/servidor/armar_run_dir.py` arma carpetas como las `data/run_<id>/` de Joan en `$EJECUCION/run_dir/`, en dos
variantes:

- **`joan/run_mlevol_<medición>`**: solo los códigos de Joan. Su warehouse **sin cambios** las acepta.
- **`combinado/run_mlevol_<medición>`**: los códigos de Joan y los nuestros (taxonomía v0.1), para la interfaz con
  la propuesta de `mlevol/docs/propuesta_joan_interfaz/`. En su copia de `comparison_status.csv`, `n_codes` cuenta
  todos los códigos del par y el valor de Joan queda en `n_codes_joan` (el porqué está en `NOTA.md`, punto 8).

De dónde sale cada archivo:

- Fase 0 (`eligibility_report.csv`, `funnel_summary.json`): la de la medición. En `srv_a_fork` es el **embudo real**
  (muestra aleatoria → elegibles → pares).
- `versions.csv`: el que leyó la Fase 2.
- `comparison_status.csv`: el de la Fase 2 sin conexión.
- `failures.csv`: los de la Fase 0 y de la Fase 2, juntos y **validados** (`mlevol/integracion/fallos.py`). Solo
  pasan las filas con todos sus campos, `timestamp` ISO, `source` en `sampling`, `version_extraction` o
  `classification` (lo que acepta `stg_failures.phase` de dbt), `dataset_id` y un mensaje de ≤ 500 caracteres. El CSV
  se escribe con comillas correctas y se vuelve a leer para comprobarlo; si no sale igual, `armar_run_dir.py` falla
  y no llega a dbt. Una fila irreparable **no** se copia: queda en `procedencia.json` (`failures_filas_descartadas`,
  con el archivo, la línea y el texto), en el resumen (`filas_failures_descartadas`,
  `datasets_con_error_sin_fila_en_failures`) y en un AVISO en pantalla.

**El caso de `srv_a_fork` (9-dic, dbt `ERROR=1` en `accepted_values_stg_failures_phase…`).** La fila ya venía rota en
el `failures.csv` de su Fase 0 (25-nov): no la rompió la unión ni el recorte del mensaje. La Fase 0 de Joan escribe
desde varios hilos abriendo el archivo en modo «añadir» sin cerrojo, y dos escrituras se pisaron: quedó la cola
`ade to a PRO user or Team/Enterprise organizatio",5` como una fila propia (`source='5'`). La fila perdida es la de
`sert121/adult_data_instruction_fi_containing_r_m_c_a_o_e_e_h_c_f_s_test_shuffled_0` (287 datasets con error en
`eligibility_report.csv` y 286 filas válidas); no se puede reconstruir (falta su `timestamp` y casi todo el mensaje),
así que queda en `datasets_con_error_sin_fila_en_failures`. Con el arreglo, `failures.csv` sale con 286 filas, todas
`sampling`. La descarga masiva ya escribe `failures.csv` con cerrojo (`docs/descarga_masiva.md`, sección 5).

Para **rehacer** el `run_dir` de `srv_a_fork` y volver a pasar dbt (servidor de GPU, en tmux, tras `git pull`; el
análisis no se repite):

```bash
source "$HOME_SERVIDOR/entorno_mlevol.sh"
cd "$REPO" && git pull --ff-only
ant="$EJECUCION/run_dir/anteriores_$(date +%Y%m%d_%H%M)"; mkdir -p "$ant/joan" "$ant/combinado"
mv "$EJECUCION/run_dir/joan/run_mlevol_srv_a_fork" "$ant/joan/"
mv "$EJECUCION/run_dir/combinado/run_mlevol_srv_a_fork" "$ant/combinado/"
for var in joan combinado; do
  "$PY" mlevol/servidor/armar_run_dir.py --salida "$EJECUCION/srv_a_fork" --destino "$EJECUCION/run_dir/$var" \
      --nombre run_mlevol_srv_a_fork --variante "$var"
done                                               # AVISO: 1 fila rota de failures.csv no se copió …
bash mlevol/servidor/ejecucion_real.sh dbt         # las dos variantes joan/: ERROR=0
bash mlevol/servidor/ejecucion_real.sh comprobar
```

Si la interfaz ya tenía el DuckDB de la variante `combinado/` de `srv_a_fork`, hay que volver a construirlo
(`bash mlevol/servidor/preparar_interfaz.sh warehouse <ejecucion>`, sección «La interfaz»).

**`srv_b2` va aparte**, en su propio `run_dir` y su propio DuckDB, con `sampling_method` = «no_aleatoria: elegibles
conocidos de corridas anteriores de Joan». Juntarla con `srv_a_fork` rompería las pruebas de dbt que cuadran el
embudo con la muestra, y mezclaría una muestra aleatoria con otra que no lo es. La interfaz abre una u otra.

## 8. `dbt`

`src/build_warehouse.py` con las dos variantes `joan/`: es la comprobación de que los datos reales pasan las pruebas
de dbt de Joan sin cambiar nada suyo. Copia los `.duckdb` a `$EJECUCION/warehouse/`. La variante `combinado/` se
construye en la máquina de la interfaz (ver «La interfaz»).

## 9. `comprobar`

`mlevol/servidor/comprobar_ejecucion_real.py`, una vez por medición. Añade el resultado al informe:

| Comprobación | Qué tiene que dar |
|---|---|
| Número de pares | 31 en `srv_a_fork` y 157 en `srv_b2` (188) |
| Intentos de conexión | 0 (J0017 se anota como caso conocido) |
| Estados | los de Joan y los del agente; un error del agente fuera de J0017 se marca para revisar |
| Frente a la ejecución del 1-dic (`$MEDICIONES/<medición>`) | **Joan: mismo estado y mismos códigos en cada par** (cualquier diferencia se lista y hay que explicarla). Agente: solo informativo, porque la taxonomía cambió el 4-dic y la versión de Ollama es otra |
| dbt | `Completed successfully` y `ERROR=0` en las dos variantes `joan/` (si falla en `stg_failures`, mira `procedencia.json` del `run_dir`: sección 7) |

Al final añade los tiempos de cada paso. Con ellos se puede afinar la estimación de arriba.

## 10. `empaquetar`

Escribe `$HOME_SERVIDOR/resultados/ejecucion_real_<fecha>_ligero.tar.gz` con todo lo de la ejecución menos los
enlaces a las descargas. Lleva:

- los resultados de Joan y del agente, con la caché nueva del modelo;
- los informes y los registros;
- los `run_dir` y los `.duckdb`.

## 11. `ligeros` y 12. `vaciar`

- `ligeros` copia lo ligero que queda de antes a `$HOME_SERVIDOR/resultados/previos/`:
  - `srv_a` entero (solo tiene resultados);
  - `srv_a_fork` y `srv_b2`, sin `descarga/joan_hf_cache/` ni `agente/cache/`;
  - los archivos sueltos de `$DATOS_VIEJOS` (las estimaciones `.md` y el entorno viejo).
- `vaciar` borra `$DATOS_VIEJOS` **elemento a elemento, pidiendo confirmación para cada uno** (hay que escribir
  «si»):
  - no empieza sin la copia de `ligeros`;
  - se niega si `$DATOS_VIEJOS` coincide con otra carpeta importante, o si `$MODELOS_OLLAMA` o `$MEDICIONES` están
    dentro;
  - si la mudanza fue con `rsync`, no ofrece borrar `mediciones/` mientras `rsync -n` vea diferencias con la copia.

Organización final en el servidor:

```
$HOME_SERVIDOR/DSDifferences/           código (clon de mlevol/integracion) y venv/
$HOME_SERVIDOR/entorno_mlevol.sh        entorno (carga valores_servidor.sh)
$HOME_SERVIDOR/resultados/ejecucion_real_<fecha>/      esta ejecución (y su .tar.gz al lado)
    srv_a_fork/, srv_b2/                resultados (descarga/ y agente/cache/ son enlaces a $MEDICIONES)
    run_dir/{joan,combinado}/           carpetas data/run_<id>/ de Joan
    warehouse/, registros/, informe_ejecucion_real.md, tiempos_*.tsv, ollama_*.json
$HOME_SERVIDOR/resultados/previos/      resultados ligeros anteriores
$DATASETS_DESTINO/mediciones/           descargas (srv_a_fork, srv_b2, srv_a)
$TEMPORALES/                            tmp, hf_home, cache, pip
```

## La interfaz (laptop u otra máquina)

En Git Bash (Windows) o bash, desde la raíz del repositorio, con `RESULTADOS_LOCAL`, `COPIA_INTERFAZ` y, si quieres
reutilizar un venv que ya tenga dbt y streamlit, `VENV_INTERFAZ` en `valores_servidor.sh`:

```bash
bash mlevol/servidor/preparar_interfaz.sh traer ejecucion_real_<fecha>      # scp del .tar.gz y tar -x
bash mlevol/servidor/preparar_interfaz.sh copia                              # git clone aparte + git apply de la propuesta
bash mlevol/servidor/preparar_interfaz.sh warehouse ejecucion_real_<fecha>   # build_warehouse.py de cada run_dir combinado
bash mlevol/servidor/preparar_interfaz.sh abrir run_mlevol_srv_a_fork        # o run_mlevol_srv_b2
```

Notas:

- La propuesta se aplica en **otra copia** (`$COPIA_INTERFAZ`), nunca en la rama: `ui/` y `warehouse/` del
  repositorio no cambian.
- Si `VENV_INTERFAZ` está vacío, se crea un venv en la copia.
- Para ver solo lo de Joan, sin la propuesta, basta con el `.duckdb` de `warehouse/` del paquete:
  `WAREHOUSE_PATH=<ruta>.duckdb streamlit run ui/app.py` desde cualquier clon.

Comprobado con la descarga de prueba:

- la variante `joan/` da `PASS=145, ERROR=0` con el warehouse de Joan sin cambios;
- la variante `combinado/` da `PASS=145, ERROR=0` con la propuesta;
- los números de Joan salen iguales en las dos (estados, códigos por par y por versión, frecuencias, perspectivas,
  embudo). Solo cambia `mart_change_share`: las unidades «con algún cambio» incluyen los cambios de metadatos.

## Notas sobre estos datos

- **Fase 0 anterior a T-47.** Las mediciones se hicieron antes de la decisión T-47 de Joan: un `.json/.jsonl` que es
  un documento, y no una tabla, no cuenta como datos. Su `eligibility_report.csv` no tiene la columna
  `json_documents`, así que **esa regla no se aplica a estos datos**: todo funciona como antes de T-47 y el registro
  lo avisa. Para aplicarla habría que repetir la Fase 0 con conexión.
- **`versions.csv` anterior a T-46.** En un tag anotado, el código viejo guardaba el SHA del objeto tag y no el del
  commit. Los pares y las descargas son coherentes entre sí (se hicieron con los mismos SHA), pero en esos casos el
  SHA no es el que daría el código de hoy.
- Los `too_large` no pasan por el agente, ni tampoco los pares cuya descarga no se completó (lo dice el informe
  común).

## Si algo falla

- **Se corta la conexión:** `ssh …`, `tmux attach -t real`, `source $HOME_SERVIDOR/entorno_mlevol.sh` y relanza el
  paso.
- **Ollama no responde o no tiene el modelo:** no lo arregles tú (es compartido); consulta al responsable del
  servidor y relanza `ollama`.
- **`preparar` dice que la carpeta ya existe:** muévela tú a otro nombre si quieres repetir desde cero (la caché del
  modelo de esa carpeta se reutilizaría).
- **dbt falla en `joan/`:** mira `$EJECUCION/registros/dbt_joan_<medición>.log`; no cambies nada de Joan, anótalo.
  Si es `accepted_values_stg_failures_phase…`, es un `failures.csv` roto armado con el código de antes del 8-dic:
  rehaz el `run_dir` (sección 7).

## Pendientes

1. **Separar dentro del código las descargas de los resultados.** Hoy `python -m mlevol` escribe los resultados en
   la misma carpeta que la descarga (`--salida`). Aquí se resuelve con enlaces simbólicos (paso 5). Lo limpio sería
   un `--descarga` aparte.
2. **Que `--rehacer` ignore la caché del modelo.** Lo comprobado el 6-dic en el código:
   - `preguntar()` (`agente/llm/respuestas.py`) reutiliza una respuesta guardada en `agente/resultados/<par>_llm/` si
     coinciden el modelo y el prompt, **aunque cambien la versión de Ollama o el digest** (se guardan, pero no
     cuentan);
   - con `--rehacer` no reutiliza nada, pero en `python -m mlevol` con conexión `--rehacer` también repite la
     descarga.

   Falta decidir el comportamiento y probarlo. Por ejemplo: no reutilizar si cambia el digest, o una opción solo
   para el modelo. Esta ejecución usa una carpeta nueva y no depende de eso.
3. **Referencia del servidor para `test_regresion`.** `resultados_referencia_v01/` se hizo en la laptop. Con otra
   versión de Ollama (o en el servidor), las respuestas del modelo pueden cambiar: hace falta una referencia propia
   del servidor, con la versión y el digest anotados.
