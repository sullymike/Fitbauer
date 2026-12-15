# El CLI como servidor (`--serve`)

*English: [cli_server.md](cli_server.md).*

`mossbauer_fit_cli.py --serve` arranca Fitbauer **una vez** y atiende ajustes de
uno en uno: lee una petición JSON por línea de la entrada estándar y escribe una
respuesta JSON por línea en la salida estándar. Está pensado para programas que
ajustan muchos espectros, cada uno con su propio arranque, y quieren el resultado
completo de cada uno sin pagar el arranque de Python cada vez (p. ej. un banco
de comparación entre programas).

| | Un proceso por espectro | `--serve` |
|---|---|---|
| Arranque (Python + Fitbauer) | ~0,7 s por espectro | ~0,3 s, una vez |
| Ajuste local sencillo (α-Fe) | ~1,5 s en total | ~0,04 s por petición (ajuste ~0,006 s) |
| Ficheros por caso | plantilla, espectro y resultado | ninguno |

El ajuste es **el mismo** en los dos modos: comparten las opciones, la carga,
el motor y el bloque de resultado (`core/fit_service.py`), y hay tests que
comprueban que dan lo mismo bit a bit.

## Arrancar y parar

```bash
python mossbauer_fit_cli.py --serve
```

- Al arrancar escribe en la **salida de errores** `Fitbauer 6.0.0 --serve: listo (0.27 s)`.
- Termina con fin de entrada (EOF, cerrar su stdin) o con la línea `{"op": "exit"}`.
- La **salida estándar es solo del protocolo**: una línea JSON por petición, con
  flush inmediato. Cualquier otro mensaje del programa va a la salida de errores.

## Petición

Una línea con un objeto JSON. Tres operaciones (`op`):

- `{"op": "hello"}` → versión y tiempo de arranque:
  `{"id": null, "ok": true, "program": "Fitbauer", "version": "6.0.0", "startup_s": 0.27}`.
- `{"op": "exit"}` → termina, sin respuesta.
- `"fit"`, la operación por defecto (no hace falta escribir `op`):

```json
{"id": "OMBD7-000003",
 "template": {"model_state": {"vars": {...}, "fixed": {...}, "sextet_enabled": {...}, ...}},
 "counts": [100804, 100294, ...],
 "vmax": 3.984375,
 "fold": "single_sweep",
 "sextet_pattern": "normos",
 "intensity_convention": "area",
 "strategy": "local",
 "soft_bounds": false}
```

| Clave | Obligatoria | Qué es |
|---|---|---|
| `id` | no | Se devuelve tal cual en la respuesta (cualquier valor JSON). |
| `template` | sí | Una sesión de Fitbauer (se usa su `model_state`) o directamente el `model_state`. Mismo formato que `--template` (ver `formato_sesion.md`). |
| `counts` | sí | Cuentas por canal **sin doblar**, en el orden de adquisición (≥ 8 canales, finitas). Con `velocity`, la intensidad de cada punto. |
| `vmax` | no | Vmax en mm/s; sin ella, la de la plantilla. No va con `velocity`. |
| `velocity` | no | Eje de velocidad propio (mm/s), un valor por punto de `counts`, p. ej. un espectro ya doblado con drive seno (eje no uniforme). Se usa tal cual: no se dobla, no hay Vmax ni centro (`fit_velocity`/`fit_center` se ignoran) y los puntos se ordenan por velocidad. |
| `sigma` | no | Solo con `velocity`: σ de cada punto; sin ella, √cuentas. |
| `include_session` | no | `true`: añade la sesión completa (`session`), como el fichero del modo normal. |
| `geometry_diagnostics` | no | `true`: añade el efecto geométrico (`geometry_effect`). Por defecto no se calcula. |

Opciones del modelo: son **las mismas que las banderas del CLI**, con la misma
prioridad (la petición manda sobre la plantilla) y los mismos valores. Si no
están, manda la plantilla.

| Clave | Bandera del CLI | Valores |
|---|---|---|
| `fold` | `--fold` | `fold`, `single_sweep`, `two_branches` |
| `reverse_velocity` | `--reverse-velocity` | `true` / `false` |
| `sextet_pattern` | `--sextet-pattern` | `normos`, `legacy` (alias `alpha_fe`) |
| `isotope` | `--isotope` | `Fe57`, `Sn119` |
| `intensity_convention` | `--intensity-convention` | `depth`, `area` |
| `relax_convention` | `--relax-convention` | `blume`, `normos` |
| `strategy` | `--strategy` | `local` (un único punto de partida), `explore` (multiarranque) |
| `soft_bounds` | `--no-soft-bounds` | `true` / `false` |
| `line_asym` | `--line-asym` | número (fijo) |
| `src_frac` | `--src-frac` | número (fijo) |

Una clave desconocida (una errata como `"stratgy"`) o un valor no admitido es un
**error de esa petición**: no se ajusta en silencio con lo de la plantilla.

## Respuesta

```json
{"id": "OMBD7-000003", "ok": true,
 "counts": [100804.0, 100294.0, ...],
 "batch_fit_result": {
   "values": {...}, "errors": {...}, "areas": {"1": {...}}, "stats": {...},
   "free_keys": [...], "verdict": "ok", "diagnostics": [...],
   "bound_releases": [], "best_start": {"label": "local", "n": 1}},
 "timing": {"fit_s": 0.0060, "total_s": 0.037}}
```

- `counts`: las cuentas tal como Fitbauer las ha leído, para comprobar que son
  las enviadas. Con `velocity`, van ordenadas por velocidad y la respuesta
  trae también `velocity` en ese orden.
- `batch_fit_result`: lo mismo que la sección del mismo nombre en el fichero del
  modo normal. En `stats`: `chi2`, `red_chi2`, `n_starts` (puntos de partida),
  `bound_releases` (cuántos parámetros se soltaron de su cota blanda)…
  `bound_releases` (la lista) dice cuáles se soltaron: un parámetro que acabó en
  su cota blanda (profundidad 0,30) se reajusta desde ahí con la cota dura; no es
  otro punto de partida. `best_start` dice de qué arranque sale la solución.
- `areas`: el área de cada componente, por índice: `area` (mm/s, sobre la base
  normalizada) y `pct` (%), con `area_err` y `pct_err` propagados con la
  covarianza del ajuste (`pct_err` es `null` con una sola componente).
  `notes`: lo que se cambió de la plantilla por una opción de la petición
  (p. ej. `strategy: explore` sobre una plantilla sin arranques).
- `timing.fit_s`: solo el ajuste (`time.perf_counter()`); `timing.total_s`:
  toda la petición (leer la plantilla, cargar, ajustar y preparar la respuesta).
  El arranque no está en ninguno de los dos: va en `startup_s` de `hello`.
- Los números que no son finitos (un error sin definir) salen como `null`: la
  salida es JSON estricto. Los demás se escriben con todos sus decimales (el
  mismo `float` al leerlos).

Si algo falla, la respuesta es `{"id": ..., "ok": false, "error": "...", "timing": {...}}`
y el proceso **sigue** atendiendo la siguiente petición. Una línea que no es JSON
da `{"id": null, "ok": false, "error": "JSON no válido: ..."}`.

## Cada ajuste es independiente

- Sesión nueva por petición: no se arrastran valores, cotas ni series.
- El patrón del sextete, el convenio de intensidades y el de relajación se fijan
  durante la petición y se restauran después; el perfil de línea, también.
- Los arranques desplazados al azar usan una semilla fija.

Test: el mismo espectro ajustado solo y después de 50 ajustes con otras opciones
da un resultado idéntico bit a bit (`tests/test_cli_serve.py`).

## Ejemplo de cliente (Python)

```python
import json, subprocess

p = subprocess.Popen(["python", "mossbauer_fit_cli.py", "--serve"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                     cwd="/ruta/a/Fitbauer")

def ajusta(peticion: dict) -> dict:
    p.stdin.write(json.dumps(peticion) + "\n")
    p.stdin.flush()
    return json.loads(p.stdout.readline())

print(ajusta({"op": "hello"}))
r = ajusta({"id": "caso-1", "template": plantilla, "counts": cuentas,
            "vmax": 3.984375, "fold": "single_sweep", "strategy": "local"})
if r["ok"]:
    print(r["batch_fit_result"]["values"], r["timing"])
p.stdin.write('{"op": "exit"}\n'); p.stdin.flush(); p.wait()
```

- **Tiempo límite.** Un ajuste no se puede interrumpir desde dentro. Si uno pasa
  del límite, el cliente mata el proceso y arranca otro para el siguiente caso.
- **stderr.** Si el cliente no lee la salida de errores, que la mande a un
  fichero o a `DEVNULL`: una tubería llena puede bloquear el proceso.
- **Comprobación.** El modo de un proceso por espectro sigue existiendo y da lo
  mismo; sirve para comprobar el adaptador.
