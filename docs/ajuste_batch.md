# Ajuste en serie

Módulos: `core/batch_fit.py` (núcleo puro) · `core/fit_diagnostics.py`
(`check_series`) · `core.session.HeadlessSession.fit_series` (sin interfaz) ·
`gui/series_window.py` (ventana) · `gui/series_report.py` (informe PDF) ·
`mossbauer_fit_cli.py` (línea de comandos).

---

## Motivación

Una serie experimental típica mide el **mismo material a varias temperaturas**, o
varias muestras de una familia, y se quiere extraer la tendencia de un parámetro
(BHF, ΔEQ, δ, área) frente a una variable externa (temperatura, campo, tiempo,
composición). Ajustar cada espectro desde cero es lento y propenso a saltos de
mínimo local entre espectros vecinos. El ajuste en serie por **warm-start** usa los
parámetros ajustados de un espectro como punto de partida del siguiente.

El riesgo es el contrario: un ajuste malo en mitad de la serie se arrastra a los
siguientes. Por eso la serie **enseña cada ajuste con su diagnóstico** y deja
corregirlo y seguir desde ahí.

---

## La ventana (Herramientas → Ajuste en serie…)

No es modal: la ventana principal sigue funcionando mientras tanto.

1. **Ficheros.** «Añadir ficheros…», «Añadir carpeta…» o arrastrarlos. Se ajustan en
   el orden de la tabla («Ordenar»: por nombre, por metadato o invertir; ↑ ↓ a
   mano). El **metadato** (eje de las figuras) sale del nombre con una expresión
   (`extract_metadata`), de la fecha de medida o se escribe con doble clic.
2. **Punto de partida.** La plantilla es el modelo de la ventana principal («Usar el
   modelo de la ventana»). Con ella se fija también **cómo se leen los ficheros**
   (`SeriesReading`, abajo). Cada ajuste parte del anterior aceptado (lo habitual)
   o todos de la plantilla.
3. **Ajustar.** «Ajustar paso a paso» ajusta uno, lo enseña y espera («Aceptar y
   seguir», «Retocar en la ventana», «Descartar y seguir»). «Ajustar todo seguido»
   los hace todos; «Parar si un ajuste sale mal» se detiene en el primero con
   diagnóstico ✗. La ventana no se congela: se ven la iteración y el modelo en
   curso, y «Parar» corta también el ajuste en marcha (el fichero queda pendiente).

Pestañas: **Ajuste** (espectro, subespectros, residuo, diagnóstico y tabla de
parámetros), **Todos** (cuadrícula, cascada o, en modo distribución, todas las P(x))
y **Evolución** (las magnitudes marcadas frente al metadato o al orden; naranja =
con avisos, rojo = mal; clic en un punto para ir a ese ajuste).

Retocar: «Abrir en la ventana» carga ese fichero con su ajuste en la ventana
principal; tras cambiarlo, «Ajustar de nuevo desde la ventana» lo reajusta y los
siguientes parten de él. Clic derecho en la tabla: reajustar ese fichero o desde él
hasta el final, descartar o recuperar, y **«Plantilla nueva desde aquí»**.

Guardar: «Guardar serie…» (JSON, `series_to_dict`) la reabre tal cual con «Abrir
serie…»; «Guardar tabla…» escribe el TSV (`write_results_csv`); «Informe PDF…»
(`gui/series_report.py`) reúne portada con la tabla, cascada, evolución con sus
valores y una página por fichero ajustado. Al salir del programa, si la serie tiene
ajustes sin guardar, se ofrece guardarla.

**Distribuciones.** Si la ventana principal está en modo distribución 1D (con o sin
nítidos), cada fichero se ajusta allí mismo con la configuración de la plantilla y
se guardan sus curvas y P(x). La evolución marca de entrada la media y la anchura
de P y las áreas. Las 2D aún no admiten serie.

---

## El núcleo (`core/batch_fit.py`)

### Lectura fija: `SeriesReading`

Antes cada fichero se leía con lo que hubiera **en ese momento** en la ventana
principal: abrir allí otro espectro a mitad de la serie cambiaba cómo se preparaban
los siguientes. Ahora la serie lleva su propia lectura, tomada con la plantilla:
correcciones de lectura (`import_hints`), equipo, forma de onda, plegado, sentido,
Vmax, recorte de bordes y patrón del sextete.

- `read_series_spectrum(path, reading)` lee el fichero (exige cuentas por canal).
- `series_calibration(path, imported, reading, library)`: si la lectura tiene
  equipo, la Vmax es la de **su calibración vigente en la fecha de medida** de ese
  fichero (y la fila lleva qué calibración se usó); si no, la Vmax de la lectura.
- `prepare_series_spectrum(path, reading, library)` → `(vmax, calibración,
  preparado)`: doblado, normalización y eje de velocidad, con la misma
  `core.spectrum_loading.prepare_spectrum` que la ventana.

El **centro de plegado** nunca se hereda: cada espectro detecta el suyo.

### De qué parte cada fichero: `series_start`

```python
from core.batch_fit import series_start, CHAIN_PREVIOUS

modelo, origen, j = series_start(i, plantilla, entradas, CHAIN_PREVIOUS)
# origen: "previous" (parte del fichero j), "template" o "new_template"
```

Con `CHAIN_PREVIOUS` parte del último ajuste **aceptado** (componentes, fijos y
valores: si se retocó uno en la ventana, los siguientes siguen desde ese); si no
hay, de la plantilla. Una entrada puede llevar `new_template` («Plantilla nueva
desde aquí»): desde ella la plantilla es esa y el anterior aceptado solo se busca
hasta esa frontera, para no heredar el modelo viejo (un sextete que colapsa, una
fase que aparece).

### Ajustar un fichero: `fit_series_spectrum`

```python
resultado, modelo_ajustado = fit_series_spectrum(
    modelo, velocity=v, y_data=y, sigma_data=s, counts=c, vmax=vmax,
    progress_cb=cb, previous=previous_result(i, entradas))
```

El resultado lleva valores, errores, estadísticos, parámetros libres, el
**diagnóstico de fiabilidad** (el mismo de la ventana principal, ✓/⚠/✗) y las
**áreas relativas** con su error. `progress_cb` recibe la iteración y los valores
en curso; si lanza una excepción, el ajuste se corta (así funciona «Parar»).

### Avisos de cambio a lo largo de la serie: `check_series`

Con `previous` (resultado del anterior aceptado), el diagnóstico añade avisos
(`core/fit_diagnostics.py`, solo ⚠; qué hacer lo decide quien ajusta):

| Aviso | Umbral |
|---|---|
| `series_area`: una componente casi sin área | < `SERIES_AREA_MIN` = 3 % |
| `series_bhf`: el campo de un sextete cae respecto al anterior | > `SERIES_BHF_DROP` = 20 % |
| `series_chi2`: el χ²ᵣ se dispara | > 1.5 × el anterior y +0.3 |

---

## Sin interfaz: `HeadlessSession.fit_series`

```python
from core.session import HeadlessSession, ModelState

session = HeadlessSession(ModelState.defaults())
session.load_ws5("espectro_300K.ws5")          # primer espectro: lectura y modelo base
session.apply_template_model_state(plantilla)  # opcional: plantilla de componentes

files = ["espectro_300K.ws5", "espectro_200K.ws5", "espectro_80K.ws5"]
rows, entries = session.fit_series(files, metadata_list=[300.0, 200.0, 80.0],
                                   chain="previous", stop_on_bad=False)
```

Es el mismo camino que la ventana. Cada fila de `rows` lleva `file`, `metadata`,
`status`, `values`, `errors`, `stats`, `verdict`, `diagnostics` y `areas`; con
`stop_on_bad=True` la serie se detiene en el primer fallo o ✗ y los demás quedan
`pending`. `entries` se pasa a `series_to_dict` para guardar la serie y reabrirla en
la GUI. `batch_fit_sequential(files, metadata_list)` se conserva y delega en
`fit_series`.

La línea de comandos hace lo mismo con varios espectros:

```bash
python mossbauer_fit_cli.py --template T.json \
    --spectrum serie_*.adt --meta-regex '(?P<v>\d+)\s*K' \
    --chain previous --stop-on-bad \
    --out serie.batch.json --series serie.json --table serie.tsv
```

`--series` escribe la serie para abrirla en la ventana («Abrir serie…») y revisarla
allí; `--table`, el mismo TSV que «Guardar tabla…». La consola resume cada fichero
con ✓/⚠/✗ y sus avisos.

`--strategy local` hace en cada fichero un único ajuste desde su punto de partida,
sin arranques desplazados al azar ni pasada global automática (la estrategia
*Local* de la ventana). Si un parámetro acaba pegado a su cota blanda (la
profundidad, en 0.30), se reajusta desde esa solución con la cota dura: no es
otro arranque, así que no cuenta en `n_starts`; queda en `bound_releases` (la
lista de parámetros, y su número en `stats`). `--no-soft-bounds` (o
`"soft_bounds": false` en la plantilla) quita las cotas blandas: la cota dura desde el
principio; `--strategy explore`, el multiarranque. Sin la bandera manda
la plantilla (`fit_strategy`) y, si no lo dice, `explore`. Si se pide
`explore` y la plantilla no deja explorar (`multistart_n: 0` o
`auto_global: false`), se usan los arranques y la pasada global del programa y
se dice con una `NOTA` (y en `notes` de la salida).

`--mask=LO:HI` (se puede repetir; con «=» si hay negativos: `--mask=-7:-4`)
excluye ese rango de velocidad (mm/s) del ajuste de todos los ficheros, como
*Ajuste › Marcar máscara* en la ventana; sustituye a la `fit_mask` de la
plantilla y `--no-mask` la anula. Los canales se fijan al empezar cada ajuste;
la consola dice cuántos quedan fuera y χ²ᵣ con todos (`n_masked`,
`red_chi2_all` en `stats`).

---

## Utilidades

### Metadato desde el nombre (`extract_metadata`)

```python
from core.batch_fit import extract_metadata

extract_metadata("muestra_80K.ws5", r"(\d+)K")      # → 80.0
extract_metadata("Fe2O3_300.adt", r"_(?P<v>\d+)")   # → 300.0
```

- Si el patrón tiene un grupo nombrado `(?P<v>...)` se usa ese; si no, el primer
  grupo capturador; si no hay grupos, la coincidencia completa.
- El valor se devuelve como `float` si es convertible, si no como `str`.
- Devuelve `None` si no hay coincidencia o el patrón es inválido.

### Tabla de resultados (`write_results_csv`, `series_columns`)

TSV con **una fila por espectro**: `file`, `metadata`, `status`, `chi2`,
`red_chi2`, y `<key>` / `<key>_err` para cada magnitud. `series_columns(rows)` da
las magnitudes que se pueden seguir, en orden estable: χ²ᵣ, áreas relativas
(`area_s<n>`, si hay más de una componente), globales en el orden en que aparecen
y luego cada componente en el orden de los paneles. `series_value(row, key)` da el
par (valor, error) de cualquiera de ellas.

### Datos de tendencia (`collect_trend_data`)

```python
from core.batch_fit import collect_trend_data

trend = collect_trend_data(rows, ["s1_bhf"])
# trend["s1_bhf"] = [(80.0, 51.2, 0.3), (200.0, 49.8, 0.4), (300.0, 47.1, 0.5)]
#                    (metadato, valor, error), ordenado por metadato
```

Solo filas con `status == "ok"` y metadato numérico.

### Fichero de serie (`series_to_dict` / `series_from_dict`)

JSON con `format = "fitbauer-series"`: la plantilla, las opciones (encadenado,
lectura, modo) y, por fichero, ruta, metadato, nota, estado, modelo ajustado,
resultado, calibración usada, `new_template`, de dónde partió (`start_from`) y,
en distribuciones, `kind` y `payload` (curvas y P(x)).

---

## Notas prácticas

- El orden de los ficheros importa: conviene ordenarlos por la variable externa,
  empezando por donde el modelo está más claro (p. ej. de mayor a menor campo
  hiperfino), para que el warm-start sea suave.
- Ajuste bien el primero (o use una plantilla) antes de lanzar la serie: «Abrir el
  primero en la ventana», ajustarlo allí y «Usar el modelo de la ventana».
- Si el espectro cambia de verdad a lo largo de la serie, no fuerce el modelo
  viejo: «Plantilla nueva desde aquí».
- Todo `core/batch_fit.py` es puro (sin Qt): se prueba y ejecuta sin display
  (`tests/test_series_fit.py`, `tests/test_cli_extended.py`).
