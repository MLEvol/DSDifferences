# Medición en el servidor: herramienta de Joan + agente C000/C100

> **Desde la integración en mlevol_fork** (ver `mlevol/README.md`):
>
> - **Ubicación del kit.** Está en `mlevol/servidor/`, dentro del repositorio de Joan. Ya no hay dos carpetas una al
>   lado de la otra. `--joan-dir` toma por defecto la raíz del fork.
> - **Venvs.**
>   - Lo que importa a Joan (`medir_joan.py`, `medir_agente.py`, `python -m mlevol`) usa el venv completo del
>     fork: `venv/`, con `requirements.txt` y `mlevol/requirements.txt`.
>   - `descargar_pares.py` usa el venv ligero de `mlevol/requirements-descarga.txt`.
> - **`descargar_pares.py`.** Es un envoltorio de `python -m mlevol descargar`, con las mismas opciones. Lo que baja
>   el agente ya no depende de lo que bajó Joan (el fallo de J0017, `identical_content`). Las columnas de los Parquet
>   se leen del final del archivo sin bajarlo entero. Además escribe `descarga/manifiesto.json`.
> - **Análisis sin conexión de una medición.** Basta con `python -m mlevol --sin-conexion --salida <medición>`:
>   da la Fase 2 de Joan, el agente y el informe común en un solo paso. Lee `pares_joan.csv` y
>   `joan/run_*/versions.csv` si no hay `pares.csv`. `medir_joan.py --modo analizar-pares` y
>   `medir_agente.py --offline` siguen funcionando.
> - **Rutas en Windows.** Las rutas de abajo (`.../agente_c100`, `.../joan_feature`) son las de antes de la
>   integración. Las rutas cortas (`/c/med`) siguen haciendo falta en Windows sin `LongPathsEnabled`.

Mide con una muestra cuánto tardarían las dos herramientas en ~1 000 000 de datasets de Hugging Face, sobre los **mismos pares** y con los criterios del asesor: versión = 24 h, tope de 500 MB (las dos versiones) y solo tabulares.

Trabajo en tres máquinas:

| Paso | Dónde | Script | Python |
|---|---|---|---|
| 1. Elegir los pares (Fases 0–1b de Joan, sin la Fase 2) | laptop o servidor de GPU, con conexión | `medir_joan.py --skip-classification` | el de Joan |
| 2. Descargar todo lo que necesitan las dos herramientas | **gessi2** (solo descarga) | `descargar_pares.py` | el del agente |
| 3. Copiar la carpeta de la medición | de gessi2 al servidor de GPU | `rsync` o `tar` | — |
| 4. Analizar sin conexión | servidor de GPU | `medir_joan.py --modo analizar-pares` y `medir_agente.py --offline` | el de Joan y el del agente |
| 5. Estimar el total | donde estén los resultados | `estimar_total.py` | el del agente |

Todo se escribe en `<raíz de las mediciones>/<etiqueta>/`. La raíz es `servidor/resultados/medicion` si no se da `--raiz-mediciones`; los cuatro scripts aceptan la opción. Ningún script toca `cache/` ni `resultados/` del agente, ni ningún archivo de `joan_feature`.

## Qué cambia respecto a ejecutar la herramienta de Joan tal cual

- **umbral aplicado: 24 h mediante parche en memoria; en el código de Joan es 6 h fijo (MIN_SUBSTANTIVE_GAP_HOURS, sin argumento).** Solo afecta al criterio B (sesiones). Con el criterio A, cada tag sigue siendo una versión aunque estén a menos de 24 h; esos pares se cuentan en el informe.
- En la misma muestra se cuenta qué datasets serían elegibles con 6 h y con 24 h. No hace llamadas nuevas: el criterio se calcula dos veces con los mismos commits.
- Salida en la carpeta de la medición (no en `joan_feature/data/`) y siempre sin la Fase 3 (almacén dbt).
- Paso 1: la opción de Joan `--skip-classification` (sin Fase 2). Paso 4: lo mismo que su `eligibility_scan.py --classify-versions versions.csv` (solo la Fase 2), en el mismo proceso, para cronometrar cada par y leer el árbol de archivos que guardó gessi2 (`list_repo_tree` siempre va a la red; sin conexión se lee de `descarga/joan_arboles/` con un parche en memoria).
- Sin las líneas `HTTP Request` de httpx en el registro.

Límites fijos de Joan que no se cambian: `MAX_COMMITS = 50` (solo mira los últimos 50 commits de cada dataset) y el tope de 500 MB, que ya es su valor por defecto.

## 0. Máquinas y rutas

| Máquina | Acceso | Código y venv | Mediciones (`--raiz-mediciones`) | Temporal y cachés |
|---|---|---|---|---|
| laptop (Windows) | — | `.../agente_c100` y `.../joan_feature`, una al lado de la otra | **`/c/med`** (ruta corta: límite de 260 caracteres de Windows) | — |
| gessi2 | `gessi2` | `~/mlevol/agente_c100` (`source ~/mlevol/entorno.sh`) | `~/mlevol/mediciones` | — |
| servidor de GPU (GAISSA) | `ssh $USUARIO@$SERVIDOR_GPU` (contraseña cada vez) | código en `$HOME/agente_c100` y `$HOME/joan_feature`; venvs en `$HOME` (alternativa: `$DATOS_SERVIDOR/venvs`) | `$DATOS_SERVIDOR/mediciones` | `$DATOS_SERVIDOR/tmp` y `$DATOS_SERVIDOR/hf_home` |

- **Red:** Las copias se lanzan siempre desde gessi2 (o desde la laptop). Las dos máquinas tienen `rsync` (en gessi2, la 3.2.7). La laptop no tiene `rsync`: usa `scp` o `tar` por `ssh`.
- **Contraseña de GAISSA:** se escribe cada vez que se pide (`ssh`, `rsync`). No la guardes en ningún archivo, script ni variable.
- En gessi2 hay que tener la versión nueva de `servidor/` (copia la carpeta `servidor/` del agente; `agente/` no cambia).

## 1. Preparar el servidor de GPU, GAISSA (una vez)

**Revisa el espacio libre antes de empezar.** Todo lo que crece (temporales, caché de pip, caché de Hugging Face, mediciones) va a `$DATOS_SERVIDOR`. Sin sudo.

### `~/entorno_gaissa.sh`

Igual que el `entorno.sh` de gessi2: se carga con `source ~/entorno_gaissa.sh` al entrar en GAISSA, antes de cualquier otro comando. Créalo una vez con este contenido:

```bash
# ~/entorno_gaissa.sh — cargar con: source ~/entorno_gaissa.sh
# Todo lo que crece va a $DATOS.
export DATOS=$DATOS_SERVIDOR
export TMPDIR=$DATOS/tmp                  # temporales de pip, de Python y clones temporales de Joan
export PIP_NO_CACHE_DIR=1                 # pip sin caché (si no, va a ~/.cache/pip, en el disco raíz)
export HF_HOME=$DATOS/hf_home             # caché y configuración de Hugging Face (huggingface_hub, hf_xet)
export XDG_CACHE_HOME=$DATOS/tmp/cache    # otras cachés que irían a ~/.cache
export MED=$DATOS/mediciones              # raíz de las mediciones (--raiz-mediciones)

# venvs: en $HOME, como dicen los administradores. Si responden otra cosa o no caben,
# cambia VENVS a $DATOS/venvs (y crea allí los dos venvs).
export VENVS=$HOME
export PY_AGENTE=$VENVS/agente_c100/venv/bin/python    # con VENVS=$DATOS/venvs: $VENVS/agente/bin/python
export PY_JOAN=$VENVS/joan_feature/venv/bin/python     # con VENVS=$DATOS/venvs: $VENVS/joan/bin/python

mkdir -p "$TMPDIR" "$HF_HOME" "$XDG_CACHE_HOME" "$MED"
cd $HOME/agente_c100
```

Si los venvs van a `$DATOS_SERVIDOR/venvs`, deja `VENVS=$DATOS/venvs` y cambia `PY_AGENTE` y `PY_JOAN` por las rutas del comentario.

### Venvs, git y Ollama

```bash
ssh $USUARIO@$SERVIDOR_GPU             # escribe la contraseña
source ~/entorno_gaissa.sh
df -h / /data                              # los dos venvs ocupan bastante
cd $HOME/joan_feature
git rev-parse --abbrev-ref HEAD            # feature/one-dataset-per-repo
python3 -m venv venv && venv/bin/pip install -r requirements.txt
cd $HOME/agente_c100
python3 -m venv venv && venv/bin/pip install -r requirements.txt
df -h /                                    # comprueba cuánto queda
git --version
```

- **Tamaño de los venvs:** en la laptop, el del agente ocupa unos 290 MB, y el de Joan más, porque lleva pandas, pyarrow, scipy y dbt-duckdb. Si `df -h /` baja demasiado, o lo piden los administradores, créalos en `$DATOS_SERVIDOR/venvs` (`python3 -m venv $DATOS/venvs/agente` y `python3 -m venv $DATOS/venvs/joan`, con el mismo `pip install -r .../requirements.txt`) y cambia `VENVS`, `PY_AGENTE` y `PY_JOAN` en `~/entorno_gaissa.sh`.
- **Ollama:** en el servidor puede **no estar qwen2.5:7b**. Antes de bajarlo, mira dónde guarda los modelos el servicio de Ollama. Ocupa unos 4,7 GB, que no caben en el disco raíz.

  ```bash
  ollama --version                                   # versión instalada
  ollama list                                        # qwen2.5:7b no está
  systemctl cat ollama | grep -i OLLAMA_MODELS       # dónde guarda los modelos el servicio
  du -sh $MODELOS_SERVIDOR/*                              # ¿están ya en $MODELOS_SERVIDOR?
  df -h /                                            # espacio en el disco raíz
  ```

  - **Si `OLLAMA_MODELS` apunta a `/data/...`** (por ejemplo `$MODELOS_OLLAMA`): `ollama pull qwen2.5:7b`. Comprueba después con `ollama list`.
  - **Si no aparece `OLLAMA_MODELS`, o apunta al disco raíz:** por defecto, `/usr/share/ollama/.ollama/models` en el servicio o `~/.ollama/models`. En ese caso **no bajes nada** y pídeselo a los administradores. El modelo lo guarda el servicio, no tu usuario: cambiar `OLLAMA_MODELS` en tu shell no sirve.
  - Mientras no esté el modelo, se puede medir el agente con `--backend ninguno`. El escenario con modelo queda "pendiente" en la estimación.

El análisis (paso 4) no usa la red. GAISSA solo necesita `.env` con `HF_TOKEN` si allí se eligen los pares (paso 1).

## 2. Paso 1: elegir los pares (laptop o servidor de GPU, con conexión)

Desde la carpeta del agente.

**En la laptop (Windows, Git Bash)**, con una raíz de mediciones corta por el límite de 260 caracteres de las rutas de Windows (las rutas de la caché de Hugging Face son largas):

```bash
MED=/c/med                                     # ruta corta; Git Bash la pasa a Python como C:/med
mkdir -p "$MED"
PY_JOAN=../joan_feature/venv/Scripts/python

# (a) Embudo: muestra aleatoria de 5000 (proporción de elegibles, pares por dataset, coste del listado)
$PY_JOAN -u servidor/medir_joan.py --modo embudo --etiqueta srv_a --sample-size 5000 \
    --threads 4 --seed 42 --skip-classification --raiz-mediciones "$MED"

# (b) Elegibles conocidos de corridas anteriores de Joan, sin los de (a): más pares cronometrados
$PY_JOAN -u servidor/medir_joan.py --modo elegibles-conocidos --etiqueta srv_b \
    --excluir-de srv_a --skip-classification --raiz-mediciones "$MED"
```

**En GAISSA** (dentro de `tmux`, con `source ~/entorno_gaissa.sh`; usa `$MED` y `$PY_JOAN` del entorno), los mismos dos comandos con `$PY_JOAN`.

Cada uno deja en `$MED/<etiqueta>/`: `pares_joan.csv`, `fases_joan.json` (con el embudo de 6 h y 24 h y los formatos), `tiempos_joan.csv` (elegibilidad y versiones) y `joan/run_1/versions.csv`. Ocupa unos pocos KB.

### De dónde salen los candidatos de (b)

- Los `eligibility_report*.csv` de `../joan_feature/data/run_*/` (solo lectura).
- Los CSV de `servidor/resultados/medicion/elegibles_extra/`: corridas run_12 a run_17, con el nombre de la corrida delante (`run_12_eligibility_report_1000_1.csv`…). Esta carpeta va con el código (no depende de `--raiz-mediciones`).

De los dos orígenes solo se toman los `dataset_id` con `eligible = True` y se quitan los repetidos. Es solo una lista de candidatos: la elegibilidad se rehace con el código actual de Joan y 24 h, así que algunos pueden dejar de ser elegibles. `registro_joan.txt` dice cuántos IDs salen de cada archivo y de cada origen, y el total sin repetidos. En `fases_joan.json`, `corridas_de_origen` dice de qué corridas sale cada dataset.

### Copiar `srv_a` y `srv_b` a gessi2

Son pequeñas (unos KB, sin enlaces), así que `scp -r` sirve.

**Desde la laptop.** No tiene `rsync`:

```bash
ssh gessi2 'mkdir -p ~/mlevol/mediciones'
scp -r /c/med/srv_a /c/med/srv_b gessi2:~/mlevol/mediciones/
ssh gessi2 'ls ~/mlevol/mediciones/srv_a ~/mlevol/mediciones/srv_b'    # pares_joan.csv, fases_joan.json, joan/...
```

(`gessi2` es el nombre o el `usuario@host` con el que entras en gessi2.)

**Si se eligieron en GAISSA:** se traen desde gessi2:

```bash
# en gessi2
mkdir -p ~/mlevol/mediciones
rsync -a $USUARIO@$SERVIDOR_GPU:$DATOS_SERVIDOR/mediciones/srv_a ~/mlevol/mediciones/
rsync -a $USUARIO@$SERVIDOR_GPU:$DATOS_SERVIDOR/mediciones/srv_b ~/mlevol/mediciones/
```

## 3. Paso 2: descargar en gessi2

gessi2 es un servidor compartido: el script baja **un par a la vez**, sin hilos propios, y limita la concurrencia de hf_xet.

```bash
tmux new -s descarga                       # o tmux attach -t descarga
source ~/mlevol/entorno.sh
cd ~/mlevol/agente_c100
uptime; df -h ~                            # carga de la máquina y espacio libre, antes de empezar
nice -n 10 python servidor/descargar_pares.py --medicion srv_a --raiz-mediciones ~/mlevol/mediciones --min-libre-gb 20
nice -n 10 python servidor/descargar_pares.py --medicion srv_b --raiz-mediciones ~/mlevol/mediciones --min-libre-gb 20
```

- **Se reanuda** lanzando el mismo comando: salta los pares ya hechos.
- `--max-pares N`: como mucho N pares en esta ejecución. `--pausa-seg S`: pausa entre pares (0 por defecto).
- `--min-libre-gb G` (20 por defecto): si en el disco quedarían menos de G GB libres, para limpiamente ("PARADO POR ESPACIO", código 0) sin dejar el par a medias. Libera espacio y relanza.
- **Concurrencia de hf_xet:** si no están definidas, el script pone `HF_XET_FIXED_DOWNLOAD_CONCURRENCY=2`, `HF_XET_CLIENT_AC_MAX_DOWNLOAD_CONCURRENCY=2`, `HF_XET_DATA_MAX_CONCURRENT_FILE_DOWNLOADS=1` y `HF_XET_HIGH_PERFORMANCE=0`. Son los nombres de hf_xet 1.8; otras versiones pueden ignorarlos. Mira la versión con `python -c "import importlib.metadata as m; print(m.version('hf_xet'))"`. huggingface_hub baja cada archivo en un solo flujo. Los valores usados quedan en `descarga/descarga.json`.
- **Bloqueador de imports:** antes de importar nada del agente, el script impide importar numpy, pandas, pyarrow, scipy, sklearn, duckdb y los módulos de Joan. Si algo lo intenta (aunque sea dentro de un `try`), para con "IMPORT BLOQUEADO: <módulo>", la traza y el código 3, en lugar del "Illegal instruction". Al final comprueba además `sys.modules` (código 4 si hubiera alguno).

Qué baja por cada par:
- **Joan:** el árbol de las dos revisiones (`list_repo_tree`, se guarda en `descarga/joan_arboles/`) y, si el par se compara (no es `too_large`, ni `identical_content`, ni le faltan datos), los archivos tabulares de las dos versiones, con las mismas llamadas que `diffengine/pairs.py` y la caché de Hugging Face en `descarga/joan_hf_cache/`.
- **Agente** (no en los `too_large`, salvo con `--incluir-grandes`): recolectar, los metadatos que salen al comparar las dos versiones, el historial (`historial.json`) y lo que lee la fragmentación: las columnas de los CSV/TSV/JSON/JSONL (`columnas.json`) y, en `datos/`, los Parquet (su esquema se lee en el servidor de GPU) y las tablas de hasta 100 MB que puede leer la comprobación de filas repetidas. Todo en `agente/cache/<par>/<A|B>/`. Un archivo que ya está en la caché de Joan se enlaza (enlace duro) en lugar de bajarlo otra vez.

`descarga/tiempos_descarga.csv` tiene una fila por par: segundos del árbol y de la descarga de Joan, segundos del agente, bytes, número de archivos y estado.

## 4. Paso 3: copiar de gessi2 a GAISSA

**Cuánto ocupa:** `du -sh ~/mlevol/mediciones/srv_a`, o `ocupa_bytes` en `descarga/descarga.json` (también lo escribe en pantalla al terminar). En la prueba local, 4 pares pequeños ocuparon 0,8 MB (0,12 MB por par de Joan y 0,07 MB por par del agente, más lo enlazado, que no ocupa más). Con datasets reales, cada par puede llegar a 500 MB (el tope); `estimar_total.py` da la media por par y el total extrapolado.

La caché de Hugging Face usa enlaces simbólicos y `datos/` enlaces duros: copia con `rsync -aH` o con `tar`, **nunca con `scp -r`** (seguiría los enlaces y duplicaría los archivos) ni descomprimiendo en Windows.

**Copia principal, desde gessi2.** Dentro de `tmux`; pide la contraseña de GAISSA:

```bash
ssh $USUARIO@$SERVIDOR_GPU 'df -h $DATOS_SERVIDOR; mkdir -p $DATOS_SERVIDOR/mediciones'
rsync -aH --partial --info=progress2 ~/mlevol/mediciones/srv_a/ $USUARIO@$SERVIDOR_GPU:$DATOS_SERVIDOR/mediciones/srv_a/
rsync -aH --partial --info=progress2 ~/mlevol/mediciones/srv_b/ $USUARIO@$SERVIDOR_GPU:$DATOS_SERVIDOR/mediciones/srv_b/
```

Si se corta, relanza el mismo `rsync`: con `--partial` sigue donde iba. Si los pares se eligieron en GAISSA, la copia se junta con la carpeta que ya está allí.

**Alternativa, pasando por la laptop** (solo si la copia directa no funciona):

```bash
# b) Sin guardar nada en la laptop (desde la laptop):
ssh gessi2 'tar -C ~/mlevol/mediciones -cf - srv_a' | ssh $USUARIO@$SERVIDOR_GPU 'tar -C $DATOS_SERVIDOR/mediciones -xf -'

# b') Con un archivo .tar guardado un momento en la laptop (si las dos contraseñas se piden a la vez y se lían).
#     No lo descomprimas en Windows.
ssh gessi2 'tar -C ~/mlevol/mediciones -cf ~/mlevol/srv_a.tar srv_a'
scp gessi2:~/mlevol/srv_a.tar /c/med/
scp /c/med/srv_a.tar $USUARIO@$SERVIDOR_GPU:$DATOS_SERVIDOR/tmp/
ssh $USUARIO@$SERVIDOR_GPU 'tar -C $DATOS_SERVIDOR/mediciones -xf $DATOS_SERVIDOR/tmp/srv_a.tar && rm $DATOS_SERVIDOR/tmp/srv_a.tar'
```

Lo mismo con `srv_b`.

## 5. Paso 4: analizar sin conexión en GAISSA

```bash
ssh $USUARIO@$SERVIDOR_GPU             # escribe la contraseña
tmux new -s analisis                       # o tmux attach -t analisis
source ~/entorno_gaissa.sh                 # TMPDIR, HF_HOME, MED, PY_AGENTE, PY_JOAN; deja en $HOME/agente_c100
df -h / /data                              # el disco raíz no debe crecer

# Joan: solo la Fase 2 (como su --classify-versions), sobre la caché copiada; cronometra cada par
$PY_JOAN -u servidor/medir_joan.py --modo analizar-pares --etiqueta srv_a --raiz-mediciones "$MED"
$PY_JOAN -u servidor/medir_joan.py --modo analizar-pares --etiqueta srv_b --raiz-mediciones "$MED"

# Agente: solo analizar, sin modelo y con modelo (el de con modelo, solo si qwen2.5:7b está en `ollama list`)
$PY_AGENTE -u servidor/medir_agente.py --medicion srv_a --raiz-mediciones "$MED" --offline --backend ninguno
$PY_AGENTE -u servidor/medir_agente.py --medicion srv_b --raiz-mediciones "$MED" --offline --backend ninguno
$PY_AGENTE -u servidor/medir_agente.py --medicion srv_a --raiz-mediciones "$MED" --offline --backend ollama --modelo qwen2.5:7b
$PY_AGENTE -u servidor/medir_agente.py --medicion srv_b --raiz-mediciones "$MED" --offline --backend ollama --modelo qwen2.5:7b
```

- Los dos scripts ponen `HF_HUB_OFFLINE=1` ellos mismos.
- **Cualquier intento de conexión cuenta como error del par:** en Joan queda como `download_failed` (lo que haría él) y en la columna `intento_conexion` de `tiempos_joan_analisis.csv`; en el agente, el par se corta en el acto (sin los reintentos de 25 s, 50 s…) y sale en `intento_conexion` de `agente/tiempos_agente_offline.csv`. Al agente solo se le deja conectar con localhost y con el host de `OLLAMA_URL`.
- `medir_joan.py --modo analizar-pares` no se reanuda: con `--rehacer` borra el análisis anterior y lo repite. `medir_agente.py` sí se reanuda.

## 6. Paso 5: estimación

```bash
$PY_AGENTE servidor/estimar_total.py --embudo srv_a --tiempos srv_a srv_b --raiz-mediciones "$MED"   # en GAISSA, con el entorno cargado
```

Resultado: `$MED/estimacion_total.md`. La proporción de elegibles y los pares por dataset salen de (a); el tiempo por par, de (a) + (b). Para cada herramienta, tiempo por par = descarga (gessi2) + análisis (servidor de GPU); para Joan, la descarga incluye el listado del árbol (`list_repo_tree`), igual que en la medición todo en un proceso. El informe dice en qué máquina se midió cada parte, da el desglose por par, el total con los tres escenarios del agente (sin modelo, con modelo en todos los pares y modelo solo en los pares con texto de metadatos cambiado), el total por máquina (y "en cadena", si gessi2 descarga mientras el servidor de GPU analiza) y el espacio que ocuparía la descarga.

**Aviso:** (b) no es una muestra aleatoria nueva. Sirve para tener más pares cronometrados; la proporción de elegibles y los pares por dataset salen solo de (a).

## Qué hay en cada medición

```
pares_joan.csv       los pares en el formato de pares.csv del agente (J0001…)            ← paso 1
fases_joan.json      embudo (6 h y 24 h), umbral aplicado, formatos, máquina, commit de joan_feature
tiempos_joan.csv     una fila por dataset (elegibilidad, versiones)
joan/run_1/          salidas normales de Joan (eligibility_report, funnel_summary, versions)
registro_joan.txt    lo que salió en pantalla
descarga/            joan_hf_cache/, joan_arboles/, tiempos_descarga.csv, descarga.json,   ← paso 2 (gessi2)
                     registro_descarga.txt
agente/cache/        <par>/<A|B>/: inventario, meta/, historial.json, columnas.json, datos/
analisis_joan/run_1/ comparison_status.csv, change_classification.csv (Joan sin conexión)   ← paso 4 (GPU)
tiempos_joan_analisis.csv, analisis_joan.json, registro_joan_analisis.txt
agente/resultados_<backend>_offline/, agente/tiempos_agente_offline.csv, agente/registro_agente.txt
```

## Todo en un proceso (como antes)

Sin `--skip-classification` y sin `--offline`, los scripts funcionan como antes: `medir_joan.py` descarga y compara en la Fase 2, y `medir_agente.py` recolecta y analiza con conexión (`agente/tiempos_agente.csv`). `estimar_total.py` lee las dos formas.
