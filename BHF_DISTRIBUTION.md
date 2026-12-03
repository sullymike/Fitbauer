# Distribuciones en espectros Mössbauer

Motor de distribución continua integrado en la GUI y disponible por CLI y API Python.
El tratamiento completo (física, matemáticas, ejemplos) está en el manual de usuario,
capítulo *Distribuciones* y sus anexos.

## Archivos principales

- `mossbauer_distribution.py`: el motor — histograma Hesse–Rübartsch (`P ≥ 0` con regularización Tikhonov, TV o MaxEnt), formas paramétricas (gaussiana, VBF, binomial, fija, Czjzek) y distribuciones 2D.
- `mossbauer_ws5.py`: lectura/doblado de `.ws5` y sidecars Normos.
- `mossbauer_bhf_pipeline.py`: función de alto nivel para el endpoint web.
- `fit_bhf_distribution_cli.py`: CLI sin interfaz; escribe ficheros `.dat`, `.json` y `.png`.

## Modos de distribución disponibles en la GUI

| Modo | Variable distribuida | Núcleo | Uso típico |
|---|---|---|---|
| `P(BHF)` | Campo hiperfino $B_{hf}$ | sextetes | Ferritas, óxidos con desorden magnético |
| `P(ΔEQ)` | Desdoblamiento cuadrupolar | dobletes (B = 0) | Silicatos, vidrios, fases amorfas paramagnéticas |
| `P(IS)` | Desplazamiento isomérico | singletes, o dobletes con el ΔEQ global (B = 0) | Distribución de entornos electrónicos |
| `P(BHF, ΔEQ) 2D` | Campo + cuadrupolo | sextetes | Nanopartículas con acoplamiento $B$–$Q$ |
| `P(IS, ΔEQ) 2D` | IS + cuadrupolo | dobletes | Dobletes anchos con variación simultánea de centro y separación |
| `P(BHF, IS) 2D` | Campo + IS | sextetes | Fases magnéticas con distribución de entornos (sensible a calibración) |

En `P(ΔEQ)` una opción avanzada cambia los dobletes por sextetes de primer orden con
campo fijo («Sextete con campo fijo»), para una fase magnética de campo único con el
corrimiento cuadrupolar distribuido. Cada variable recuerda su propia malla (mín/máx/bins).

Todos los modos admiten **componentes nítidos** simultáneos: los componentes activos del
panel discreto (sextetes, dobletes, singletes o modelos de relajación) se suman con
amplitud libre no negativa, ajustada junto a la distribución.

## Formas de la distribución

| Forma | Qué se ajusta | Regularización |
|---|---|---|
| **Histograma** (Hesse–Rübartsch) | un peso libre por bin | α (Tikhonov, TV o MaxEnt) |
| **Gaussiana** | una gaussiana (A, μ, σ) — VBF con N = 1 | ninguna |
| **VBF** (Rancourt–Ping) | suma de N gaussianas, cada una con su área A, centro μ y anchura σ | ninguna |
| **Binomial** (como `DISTRI=3` de NORMOS-DIST) | modelo de vecinos de soluto: valor sin vecinos, cambio por vecino, concentración | ninguna |
| **Fija** | una distribución cargada de fichero; solo su amplitud | ninguna |
| **Czjzek** (solo `P(ΔEQ)` con dobletes) | \|ΔEQ\| de un gradiente de campo aleatorio: $P \propto \Delta^4 e^{-\Delta^2/2\sigma^2}$; solo σ | ninguna |
| **Czjzek extendido** (Le Caër–Brand) | aleatorio sobre un entorno ordenado ΔEQ₀: χ no central de 5 grados de libertad; σ y ΔEQ₀ | ninguna |
| **Le Caër** (solo `P(ΔEQ)` con campo fijo) | el mismo EFG aleatorio en sextetes: marginal de Vzz con signo, malla en e²qQ/2; solo σ | ninguna |

- **Czjzek.** En vidrios y amorfos la distribución de ΔEQ no suele ser gaussiana. Si las
  cargas en torno al Fe están al azar, las 5 componentes independientes del gradiente de
  campo son gaussianas y ΔEQ, proporcional a su norma, sigue una χ de 5 grados de
  libertad: asimétrica, cero en ΔEQ = 0, moda en 2σ, media ≈ 2.13σ y anchura relativa
  fija (≈ 0.32). La versión extendida añade un tensor ordenado de norma ΔEQ₀; con
  ΔEQ₀ ≫ σ tiende a una gaussiana. Los dobletes solo ven la marginal de |ΔEQ| (ni η ni
  el signo). Admite κδ y nítidos; el informe da σ y ΔEQ₀ con su error. Para decidir
  entre Czjzek, Gaussiana o Histograma, compara su AIC/BIC. Es el `DISTRI=4` con
  `METHOD=6` de NORMOS-DIST, con σ² = STG² + DTQ² (comprobado con su binario), y los
  `.JOB` así se importan con esta forma. σ y ΔEQ₀ tienen sus controles en el panel
  (arranque del ajuste, con su «Fijo»); en el CLI, `--czjzek-sigma`/`--czjzek-delta0`
  y `--fix-czjzek-sigma`/`--fix-czjzek-delta0`.

- **Le Caër (con campo).** El mismo EFG aleatorio de Czjzek visto por sextetes en un
  campo fijo (fases magnéticas desordenadas: vidrios metálicos, nanocristalinos). La
  malla es el acoplamiento con signo e²qQ/2 —debe cubrir valores negativos y
  positivos— y cada columna del kernel es el promedio de polvo **exacto** de un
  sextete con el EFG orientado al azar respecto al campo (no el kernel de 1er orden).
  Los pesos son la marginal de Vzz con signo de un tensor de Czjzek,
  P(q) = ½√(2/π)·[(3q²−2)e^(−q²/2) + (2 − 8q²/3)e^(−2q²/3)] con q = x/σ (comprobada
  por Monte Carlo). Solo σ, con el mismo control. Es el `DISTRI=4` con `METHOD=7` de
  NORMOS-DIST, con la misma σ² = STG² + DTQ²; NORMOS lee los
  subespectros de un fichero spline y Fitbauer los calcula. CLI: `--shape lecaer`
  con `--variable quad --fixed-bhf B`.

- **Cotas de la anchura de las gaussianas.** En Gaussiana y VBF la anchura σ, común a
  todas las gaussianas, se puede acotar con **σ mín / σ máx** (unidades de la variable;
  0 = automático: desde 0.001, o un cuarto del paso de malla en 2D, hasta la anchura del
  rango). Útil cuando, con varias gaussianas, una colapsa en un pico o se ensancha hasta
  absorber el fondo.
- **Formas 2D.** Los modos 2D ofrecen Histograma (un peso por celda, con αx y αy),
  Gaussiana (una gaussiana bivariante con centro, anchuras σx/σy y correlación ρ) y VBF
  (N gaussianas bivariantes, una por sitio). Gaussiana y VBF tienen un par σ mín / σ máx
  por eje y ajustan δ, ΔEQ y Γ dentro de la misma optimización, así que tardan segundos.

## Regularización

### Tikhonov (segunda diferencia, por defecto)

Penaliza la curvatura de la distribución:

$$\Phi(\mathbf{p}) = \|W^{1/2}(X\mathbf{z} - \mathbf{y})\|^2 + \alpha \|L\mathbf{p}\|^2$$

donde $L$ es el operador de segunda diferencia. Favorece distribuciones suaves. α es
adimensional; con datos ponderados el equilibrio datos/suavidad suele estar en log α ≈ 3–5,
más bajo cuantas más cuentas (banco J de NORMOS-DIST), y el valor por defecto es log α = 3.
El botón **L-curve α** recorre α, marca el codo (máxima curvatura) y sugiere un α
(`choose_alpha`): el codo, salvo que el criterio de discrepancia lo descarte (si empeora χ²ᵣ
más de lo que permite el ruido, o si cae más de dos décadas por debajo del mayor α que no
lo empeora); el diálogo dice qué criterio decidió y permite elegir otro valor con un clic.
Con máxima entropía la L-curve usa su propia penalización (distancia entrópica a P uniforme)
y la sugerencia es su esquina, sin discrepancia (banco J: ×1,13 del óptimo frente a ×1,80).
La CLI hace lo mismo con `--alpha auto`, que es su valor por defecto.

### Variación total (L1, para fases discretas)

Penaliza la variación total de la distribución:

$$\Phi(\mathbf{p}) = \|W^{1/2}(X\mathbf{z} - \mathbf{y})\|^2 + \alpha \|D_1\mathbf{p}\|_1$$

Favorece distribuciones con transiciones bruscas (mezcla de pocas fases bien definidas),
al contrario que Tikhonov, que suaviza. Se resuelve por mínimos cuadrados reponderados.

### Máxima entropía (MaxEnt)

Maximiza la entropía $S(P) = -\sum_j P_j \log(P_j/m_j)$: la distribución menos
comprometida compatible con los datos, positiva por construcción y sin oscilaciones
espurias. Problema convexo, resuelto con L-BFGS-B y gradiente analítico.

### Anclaje de los bordes

Un peso opcional (BETA1/BETA2 de NORMOS-DIST) lleva P hacia 0 en el primer y el último
bin, para que el histograma no apile peso en el borde cuando la distribución se sale de
la malla. El diagnóstico `edge_pileup` avisa cuando ocurre; ampliar la malla es lo primero.

## Física del núcleo

- **Perfil de línea**: Lorentziana o Voigt exacto.
- **Correlación δ(x) / ΔEQ(x)**: las pendientes κδ y κq hacen variar δ y ΔEQ linealmente
  con la variable de la malla, $\delta_j = \delta + \kappa_\delta\,(x_j - x_{\text{ref}})$,
  con $x_{\text{ref}}$ el centro de la malla. En `P(BHF)` son dδ/dH y dΔEQ/dH; en
  `P(ΔEQ)` solo existe dδ/dΔEQ (el acoplamiento de Rancourt–Ping); en `P(IS)` solo
  dΔEQ/dδ. 0 = modelo clásico. Histograma, VBF, binomial y Czjzek.
- **Núcleo hamiltoniano** (histograma `P(BHF)`): cada columna sale del Hamiltoniano
  magnético + cuadrupolar completo con promedio de polvo, con asimetría η del EFG — el
  análogo de EXACT de NORMOS-DIST.
- **Fuente polarizada** (histograma `P(BHF)`): peine de 36 líneas fuente × absorbente,
  como METHOD=4/POLAR de NORMOS-DIST.

## Refinado global en la GUI

δ, ΔEQ, Γ, las pendientes κ y los parámetros de los componentes nítidos se pueden refinar
junto con la distribución desmarcando su candado: un bucle externo no lineal los optimiza
y, en cada paso, la distribución se resuelve de nuevo de forma exacta (esquema VARPRO).

## El gráfico de la distribución

**Ver distribución…** abre el gráfico de P(x) tras el ajuste. Además de la distribución:

- **Banda 1σ de P** (histograma con Tikhonov o TV): la dispersión de cada bin en 100
  reajustes sobre el modelo ajustado con ruido de la σ de los datos (escalada por el χ²
  reducido). Respeta P ≥ 0, a diferencia de la covarianza linealizada de los pesos, que
  con picos rodeados de bins a cero salía varias veces más ancha. Es una incertidumbre
  bin a bin: los bins vecinos están anticorrelacionados, así que las magnitudes
  integradas (área de un pico, ⟨x⟩) son mucho más precisas de lo que sugiere la banda.
  No incluye la incertidumbre de los globales (δ, Γ…).
- **Curva de correlación** (si alguna pendiente κ es distinta de 0): en un eje derecho,
  la recta δ(x) o ΔEQ(x) que aplicó el núcleo, con su banda 1σ si se refinó la pendiente
  o el global, y κ ± σ en la leyenda. Si |κ| no supera claramente su σ, la correlación no
  está demostrada. Continua donde P tiene peso, punteada fuera.

Cada superposición tiene una casilla que la oculta; la elección se recuerda.

## Datos e informes

- **Resultados → Exportar distribución** (o **Guardar datos…** en el diálogo de P(x) o del
  mapa 2D) guarda la distribución en texto tabulado: variable, P normalizada, σ de P,
  peso y, con pendientes κ, la curva δ(x)/ΔEQ(x) con su σ; en 2D, una fila por celda.
  La cabecera (`#`) resume forma, α, χ², ν, χ²ᵣ, AIC, BIC y los globales con su σ.
- **Guardar ajuste…** exporta velocidad, datos, modelo de la distribución y residuo, con
  la misma tabla de P al final.
- El **informe** (completo y reducido, Markdown y PDF) recoge en modo distribución el
  montaje, la bondad del ajuste (N, χ², k, ν, χ²ᵣ, AIC y BIC —misma definición que el
  ajuste discreto, para comparar modelos sobre el mismo espectro—, RMS, autocorrelación
  lag-1 y test de rachas del residuo), los globales con su σ, la distribución, los
  nítidos y los avisos (p. ej. peso acumulado en el borde de la malla). El PDF añade la
  figura de P(x) o el mapa 2D.
- **Correlaciones.** El panel «Estado y parámetros» muestra la matriz de correlación
  como tabla de colores (rojo positiva, azul negativa, más intenso cuanto mayor |r|;
  negrita si |r| ≥ 0.95) entre los globales refinados (δ, ΔEQ, Γ, κ) y la **media y la
  anchura de P**. El informe lleva la misma matriz y el PDF, su mapa de calor. Es lo que
  dice si la anchura de la distribución se está compensando con Γ en ese ajuste. Se calculan con P reajustada: la parte de los
  globales (sensibilidad de los momentos de P a cada global, por diferencias centradas)
  más la interna (réplicas Monte Carlo del histograma o covarianza de los parámetros de
  la forma). La media y la anchura de P llevan así un error que incluye el de los
  globales.
- **Forma de P.** Junto a la media, la anchura y la moda, el panel y el informe dan la
  **asimetría** (negativa = cola hacia valores bajos) y la **curtosis en exceso** (0 para
  una gaussiana, negativa si P es más plana, positiva si es más picuda), las mismas que
  da NORMOS-DIST para comparar P con una gaussiana. Van sin error.
- **Parámetro de Hesse–Rübartsch.** El informe y el panel dan también el criterio de
  suavizado de NORMOS-DIST, Σ(y − y_teo)²/Σy (Σr²/Σσ² con σ de Poisson), ≈ χ²/N: si
  pasa mucho de 1 el suavizado es excesivo; si queda muy por debajo, P sigue el ruido.
  Sirve para comparar con un λ elegido en NORMOS; en Fitbauer α se elige con la L-curve.

## Avisos del panel de distribución

El panel avisa, con un enlace a la ayuda, de combinaciones que ajustan bien pero no
significan lo que parece:

- **P(IS) con Γ libre**: una distribución de desplazamientos isoméricos ensancha todas
  las líneas por igual y se confunde con Γ. Fije Γ a la anchura instrumental.
- **P(ΔEQ) con dobletes y Γ libre**: P(ΔEQ) ensancha las dos líneas del doblete igual
  que Γ (en sintéticos, correlación σ–Γ de −0.90 a −0.95 y error de σ unas 3 veces
  mayor). Fije también aquí Γ. En P(BHF) no hace falta: el campo ensancha las líneas
  externas unas 6 veces más que las internas y Γ se separa.
- **P(ΔEQ) con sextetes de campo fijo**: el núcleo de primer orden solo vale si ΔEQ es
  pequeño frente al desdoblamiento magnético.
- **P(IS, ΔEQ) con dobletes**: el espectro solo ve la distribución de cada línea, así que
  el mapa IS–ΔEQ no es único. Para la correlación IS–ΔEQ de vidrios use `P(ΔEQ)` con κδ,
  que sí es identificable.

## Uso CLI básico

```bash
python3 fit_bhf_distribution_cli.py muestra.ws5 \
  --bmin 0 --bmax 50 --nbins 50 \
  --gamma 0.18 \
  --plot --scan-alpha

# P(ΔEQ) con dobletes; P(IS) con singletes:
python3 fit_bhf_distribution_cli.py muestra.adt --variable quad --bmax 3
python3 fit_bhf_distribution_cli.py muestra.adt --variable delta --bmin -1 --bmax 2

# Formas: VBF con dos gaussianas y anchuras acotadas; binomial como NORMOS (5 % de soluto):
python3 fit_bhf_distribution_cli.py muestra.adt --shape vbf --vbf-components 2 \
  --vbf-sigma-min 0.5 --vbf-sigma-max 3
python3 fit_bhf_distribution_cli.py muestra.adt --shape binomial \
  --binomial-conc 5 --binomial-start 33 --binomial-step -2.5
# P(ΔEQ) de Czjzek (puro o extendido) para un vidrio:
python3 fit_bhf_distribution_cli.py muestra.adt --variable quad --bmax 3 --shape czjzek-ext
# Le Caër: el mismo EFG aleatorio en sextetes con 30 T (malla con signo):
python3 fit_bhf_distribution_cli.py muestra.adt --variable quad --fixed-bhf 30 \
  --bmin -2 --bmax 2 --shape lecaer

# Regularizador del histograma: tikhonov (defecto), tv, maxent:
python3 fit_bhf_distribution_cli.py muestra.adt --reg-mode maxent

# 2D: histograma P(BHF, ΔEQ), dos gaussianas bivariantes, P(IS, ΔEQ):
python3 fit_bhf_distribution_cli.py muestra.adt --dist-2d --qmin -1 --qmax 1
python3 fit_bhf_distribution_cli.py muestra.adt --dist-2d --shape vbf --vbf-components 2
python3 fit_bhf_distribution_cli.py muestra.adt --dist-2d --pair delta-quad
```

En la CLI δ, ΔEQ, Γ y las pendientes κ son por defecto valores fijos (`--delta`, `--quad`,
`--gamma`, `--delta-slope`, `--quad-slope`, `--d23`). `--free delta,quad,gamma,delta_slope,quad_slope,d23,sharp`
los refina alrededor del ajuste de P con el mismo bucle que la GUI
(`refine_distribution_globals` en `mossbauer_distribution.py`; `sharp` libera δ, ΔEQ, BHF y Γ
de cada nítido, y `sharp_delta`, `sharp_quad`, `sharp_bhf`, `sharp_gamma` uno a uno, p. ej.
para dejar fija la Γ del sitio cristalino; `d23`, la razón 2-5/3-4 del kernel, en el histograma, la gaussiana y el VBF 1D) y el valor
dado es el de arranque. `*_summary.json` deja en
`refined_globals` el valor, el error, las cotas y si quedó en una cota, y en `area_split` el
reparto del área completa (capa fina, absorción normalizada × mm/s) entre P y cada nítido,
calculado como en la GUI (`distribution_absorption_area`, `sharp_component_areas`). El
antiguo `area_weights_trapz` (integral de los pesos sobre la malla) no es un área física.

La CLI lee también espectros sin doblar, como el ajuste normal: `--fold single_sweep` (un
solo barrido: eje lineal de −Vmax a +Vmax, sin doblar ni recortar bordes), `--fold
two_branches` (crudo, cada canal en su velocidad) y `--reverse-velocity`; un fichero con su
propio eje de velocidad (p. ej. un CSV de velocidad y cuentas) se usa tal cual, con σ =
√cuentas.

La CLI pondera con la σ Poisson de las cuentas dobladas, la misma que la GUI
(`--unweighted` ajusta sin pesos, como hasta la v6.0.0); `*_summary.json` lo
anota en `weighted`.

Salidas (prefijo `<entrada>_bhf` o `--out-prefix`):

- `*_spectrum.dat`: velocidad, datos, ajuste, residuo, cuentas dobladas.
- `*_distribution.dat`: malla, P, P normalizada (1D).
- `*_distribution2d.dat` más `*_<x>_axis.dat` y `*_<y>_axis.dat` (2D).
- `*_summary.json`: parámetros y métricas; con VBF, los (A, μ, σ) ajustados y las cotas de σ aplicadas.
- `*_plot.png` y `*_alpha_scan.dat/.png` con `--plot` / `--scan-alpha`.

La lista completa de opciones es `python3 fit_bhf_distribution_cli.py -h` y el anexo
*Herramientas de línea de comandos* del manual.

## Uso desde Python / endpoint

```python
from mossbauer_bhf_pipeline import fit_ws5_bhf_distribution

payload = fit_ws5_bhf_distribution(
    "muestra.ws5",
    bmin=0,
    bmax=50,
    nbins=50,
    alpha=1e-2,
    gamma=0.18,
    sharp_bhf=[33.0],   # opcional
)

print(payload["BHF_centers"])
print(payload["probability"])
print(payload["fitted_curve"])
```

## Notas prácticas

- `alpha` es el parámetro crítico del histograma: use `--scan-alpha` o el botón
  `L-curve α` de la GUI y compruebe que los rasgos principales de P son estables
  alrededor del valor elegido. Las formas paramétricas no usan α.
- Si `B_min=0`, el ajuste puede usar bajo campo para absorber contribuciones no
  magnéticas. Para una distribución magnética pura, pruebe `--bmin 15` o `--bmin 20`.
- Empiece por lo simple: Gaussiana o VBF con 1–2 componentes antes que un histograma
  libre, y 1D antes que 2D.
- En distribuciones 2D la malla puede ser grande ($N_x \times N_y$ bins): use
  regularizaciones $\alpha_x$, $\alpha_y$ independientes y compruebe la estabilidad
  variando ambas. Ver el anexo de distribuciones bidimensionales del manual.
- Las distribuciones con IS (`P(IS)`, `P(IS, ΔEQ)`, `P(BHF, IS)`) son muy sensibles a la
  calibración de velocidad y al folding point. Ver el anexo de distribuciones P(IS) del manual.
- La corrección de espesor se aplica al modelo discreto; los ajustes de distribución
  suponen absorbente delgado.

## Razón de líneas D23 del kernel

La razón de áreas de las líneas 2-5 frente a 3-4 de los sextetes del kernel (D23 de NORMOS;
2 = polvo isótropo, 0 = momentos paralelos al rayo γ, 4 = perpendiculares) es en la GUI un
parámetro de la distribución, «D23», visible con el Histograma (1D o 2D), la Gaussiana y el VBF cuando el kernel
lleva sextetes. Está fija en 2 por defecto (y en las sesiones que no la traen); desmarcando
«Fijo» se refina con δ, ΔEQ y Γ en el bucle externo y sale con su error en los globales. En
la CLI es `--d23` (con `--d13`) y `--free d23`. Una razón equivocada es la causa principal de
P(BHF) deformadas en espectros con textura: el ajuste compensa ensanchando P o apilándola
en los bordes.

## Integración por canal

Con barrido continuo cada canal cuenta mientras la velocidad recorre su anchura: el espectro
medido es el modelo promediado sobre el canal. La opción **Integración por canal** de
Opciones avanzadas (`channel_sub`, 1 = centro del canal, por defecto) integra con
Gauss-Legendre también el kernel de la distribución y el de los nítidos, como el ajuste
discreto; en la CLI, `--channel-sub N`. Con Γ fija o calibrada, evaluar en el centro
ensancha P: +0,08 T de σ con Γ = 0,30 mm/s y canal de 0,078 mm/s (±10 mm/s, 256 puntos),
+0,3 T con Γ = 0,20 y hasta +0,5 T con líneas estrechas (canal/Γ ≈ 0,65). Los espectros
generados punto a punto (NORMOS-DIST, banco J) no llevan esa integración.

## Máxima entropía y refinado global

El término de entropía se pesa con el nivel medio de P (`MAXENT_ALPHA_SCALE`), así que es
invariante de escala y el mismo α regulariza aproximadamente igual que con Tikhonov (antes,
~10⁴ veces más). Con máxima entropía y globales libres, el bucle externo se hace con
Tikhonov (suave) y la P final con entropía: el resolvedor de la entropía da una P escalonada
frente a δ y Γ y el bucle no se movía del arranque. La barra de estado lo indica y el
resultado lo anota (`outer_reg_mode`).

El `int2` de un nítido magnético con «Fijo» desmarcado se refina también en el bucle externo;
en la CLI, `--free sharp_int2`.

## Avisos al actualizar desde la v6.0.0

- **CLI**: pondera con σ (`--unweighted` para lo anterior) y `--alpha` es `auto` por
  defecto (antes 0.01). El barrido usa los valores de arranque de los globales, antes de
  refinarlos. Para reproducir un resultado antiguo: `--alpha 0.01 --unweighted`. El
  barrido de `--scan-alpha` va de 10⁻² a 10⁸ (antes 10⁻⁶–10²), su residuo va ponderado y
  `suggested_alpha_lcurve` sigue la regla de la GUI. El resumen trae campos nuevos
  (`weighted`, `refined_globals`, `alpha_selection`, `area_split`, `d13`/`d23`,
  `channel_sub`).
- **α en la GUI**: log α = 3 en sesiones nuevas (antes 0) y atajos 1/3/5 (antes −5/−2/+1).
  Las sesiones con Tikhonov o TV conservan su regularización, pero conviene repasar α con
  la L-curve. En el histograma 2D, α_ΔEQ también arranca en 3 (antes 0), y la L-curve, `--alpha
  auto` y `--scan-alpha` ya barren en 2D (antes, 10³ fijo y error).
- **Máxima entropía**: con el mismo α regulariza ~10⁴ veces menos que antes; las sesiones
  guardadas con `maxent` necesitan elegir α de nuevo. Con globales libres, el bucle externo
  (y la σ de los globales) es el de Tikhonov.
- **Nítidos**: un `int2` con «Fijo» desmarcado ahora se refina; márquelo para el
  comportamiento anterior.
- **Formas paramétricas con globales libres** (Gaussiana, VBF, Binomial, Czjzek…): el bucle
  externo deriva con un paso mayor y converge donde antes se paraba; los globales refinados
  pueden salir algo distintos. El histograma no cambia.
- **D23** fija en 2 por defecto (también con Gaussiana y VBF): sin tocarla no cambia nada. Si cambia, cambia también el
  área de P en el reparto de áreas.
- **Integración por canal** > 1 ya actúa en las distribuciones: con Γ fija, P sale algo más
  estrecha que antes. Las curvas de los nítidos del gráfico se evalúan en el centro del canal.
