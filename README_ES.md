<p align="center">
  <img src="assets/fitbauer_icon.png" alt="Fitbauer" width="140">
</p>

<h1 align="center">Fitbauer</h1>

<p align="center"><b>Software for Mössbauer spectrum fitting and analysis.</b></p>

<p align="center">
  <a href="README.md">🇬🇧 English version (main README)</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/versi%C3%B3n-6.1.0-0e7490" alt="versión 6.1.0">
  <img src="https://img.shields.io/badge/validado%20frente%20a-NORMOS-2563eb" alt="validado frente a NORMOS">
  <img src="https://img.shields.io/badge/tests-1207%20en%20verde-16a34a" alt="1207 tests en verde">
  <img src="https://img.shields.io/badge/licencia-Apache%202.0-64748b" alt="Apache 2.0">
</p>

Programa de escritorio estable para cargar, doblar, simular y ajustar espectros Mössbauer de Fe-57.

Versión estable actual: **v6.1.0** — [novedades](#novedades-de-la-61)  
La rama `main` ya lleva la próxima versión, la 6.2.0, en desarrollo y sin publicar: solo para probarla.  
**[⬇ Descargar](https://github.com/sullymike/Fitbauer/releases/latest)** — instaladores para Windows, Linux y macOS, sin Python  
Desde el código: `python fitbauer.py`  
Ajuste por línea de comandos (headless): `mossbauer_fit_cli.py` (discreto) · `fit_bhf_distribution_cli.py` (distribuciones)

**Autores:** Jorge Sánchez Marcos · Nieves Menéndez González  
Departamento de Química Física · UAM  
Web: [matelec.qfa.uam.es/es/fitbauer](https://matelec.qfa.uam.es/es/fitbauer/) — vídeos y tutoriales  
📬 **Mantente informado:** [lista de anuncios de Fitbauer](https://listas-correo.uam.es/sympa/info/fitbauer-l) — unos pocos correos al año: versiones nuevas, correcciones importantes, vídeos nuevos

---

## Novedades de la 6.1

Todo el detalle en las [notas de la versión](RELEASE_NOTES_v6.1.0_ES.md).

- **Construir el modelo con el ratón.** En el editor de mínimos se dibuja un
  singlete, un doblete o un sextete sobre el espectro, se retoca con
  tiradores y cualquier componente se borra con **×**.
- **Biblioteca de compuestos propia.** Guarda componentes (varios sitios,
  condiciones de medida) y vuelve a cargarlas; la identificación de fases
  también la consulta. Se exporta e importa para compartirla.
- **Máscaras de ajuste.** *Ajuste › Marcar máscara* deja rangos de velocidad
  fuera del ajuste, en el discreto, las distribuciones, la serie y la CLI.
- **Exportar todo** de una vez (sesión, datos, figura, informes,
  distribución), y la sesión guarda ahora los resultados del ajuste.
- **Distribuciones:** varios bloques con su propio δ (p. ej. Fe³⁺ y Fe²⁺ en un
  vidrio), barrido del δ de arranque, ajustes VBF que ya no dependen del
  arranque, razón de líneas D23 ajustable y una CLI que hace todo lo que hace
  la ventana.
- **Lista de anuncios** para enterarte de las versiones nuevas:
  [fitbauer-l@uam.es](https://listas-correo.uam.es/sympa/info/fitbauer-l).

Lo que trajo la 6.0 (instaladores que se actualizan solos, modo guiado,
diagnóstico del ajuste, el ajuste en serie nuevo) está en sus
[notas de la versión](RELEASE_NOTES_v6.0.0_ES.md).

---

## Novedades de la 6.0

La actualización más grande desde que empezó el programa. Todo el detalle en
las [notas de la versión](RELEASE_NOTES_v6.0.0_ES.md).

- **Se instala y se actualiza solo.** Instalador y `.exe` portable para
  Windows, AppImage y `.deb` para Linux, `.dmg` para macOS. *Ayuda › Buscar
  actualizaciones* instala el paquete equivalente.
- **Modo guiado** (*Vista › Modo guiado*). Acompaña un ajuste en seis pasos, y
  cada paso explica qué hizo y por qué.
- **Diagnóstico del ajuste.** Un indicador ✓ / ⚠ / ✗ dice si el ajuste es
  fiable, con el umbral y qué hacer en cada comprobación.
- **Mejores modelos de partida.** La detección de componentes compara
  interpretaciones alternativas por BIC, y *Autoajustar el residuo* añade lo
  que falta.
- **Ajuste en serie, rehecho.** Revisión paso a paso, gráficas de evolución
  frente a la temperatura o cualquier otro metadato, avisos cuando la muestra
  cambia, informe PDF y series de distribuciones.
- **Más control.** Candados para fijar o liberar una componente de un clic,
  cotas por componente, historial de ajustes en árbol, y δ respecto al α-Fe
  con el error de la calibración propagado.
- **Otros programas.** *Archivo › Otros programas* importa modelos de WMOSS
  (`.po`) y WinNormos (`.pxp`), junto a importar y exportar los `.JOB` de
  NORMOS.
- **Menús por pasos del trabajo:** Archivo · Datos · Modelo · Ajuste ·
  Resultados · Herramientas · Vista · Ayuda.

<p align="center">
  <img src="docs/manual/img/gui_series_evolution.png" alt="Ventana del ajuste en serie: evolución de los parámetros con la temperatura" width="900">
</p>

---

## Contenido

- [Novedades de la 6.1](#novedades-de-la-61)
- [Novedades de la 6.0](#novedades-de-la-60)
- [Fitbauer y NORMOS](#fitbauer-y-normos) — por qué existe y cómo se ha validado contra el programa original
- [Funciones principales](#funciones-principales)
- [Capturas del programa](#capturas-del-programa)
- [Arranque rápido](#arranque-rápido)
- [Modos de ajuste](#modos-de-ajuste) — discreto, distribuciones y relajación
- [Instalación](#instalación) — requisitos, script instalador, instalación manual, ejecución, actualización, problemas
- [Estructura del proyecto](#estructura-del-proyecto)
- [Agradecimientos](#agradecimientos)
- [Historial de cambios](#historial-de-cambios)
- [Licencia](#licencia)

---

## Fitbauer y NORMOS

NORMOS (R. A. Brand, 1990-1994) es el programa con el que se ha analizado buena
parte de la bibliografía Mössbauer publicada; al principio se distribuía gratis
y con su código fuente, y está escrito para MS-DOS. Fitbauer nace para poder **seguir trabajando con esos
análisis** —y con esos ficheros— desde un programa actual, abierto y
multiplataforma.

Eso obliga a dos cosas: dar los mismos números que NORMOS, y hablar su formato.
Las dos se han verificado contra el programa original.

### Validado contra NORMOS, con números

La física de Fitbauer se ha contrastado en dos bancos independientes.

**1. Banco sintético.** NORMOS genera un espectro a partir de parámetros
conocidos, Fitbauer lo ajusta y se compara con la verdad.

| | espectros | ajustes | comparaciones |
|---|---|---|---|
| Round-trip NORMOS → Fitbauer | 411 | ~1.150 | 6.497 |

Desviación mediana respecto al valor verdadero:

| Bloque | posición | BHF | anchura |
|---|---|---|---|
| Sexteto/doblete de primer orden | 2·10⁻⁷ mm/s | 6·10⁻⁶ T | 8·10⁻⁷ mm/s |
| Hamiltoniano completo | 6·10⁻⁵ mm/s | 1.4·10⁻³ T | 5·10⁻⁴ mm/s |
| Textura e intensidades | 2·10⁻⁷ mm/s | 6·10⁻⁶ T | 2·10⁻⁵ mm/s |
| Multisitio y ligaduras (hasta 10 sitios) | 7·10⁻⁶ mm/s | 1·10⁻⁵ T | 7·10⁻⁵ mm/s |

En el núcleo de primer orden la coincidencia es **exacta** dentro de la
precisión numérica. La cola que queda en el Hamiltoniano es la aproximación del
propio NORMOS de 1994, no de Fitbauer.

**2. Banco de trabajos reales.** 407 trabajos distintos ajustados en NORMOS a lo largo
de años —no sintéticos: medidas de laboratorio, con sus modelos y sus
resultados— recargados en Fitbauer y reajustados desde la propia solución de
NORMOS, sobre los datos doblados exactamente como los dobla NORMOS (pares de
canales enteros en ⌊PFP⌋ + 0,5) y con los mismos parámetros libres; así
recalculado, el χ² de NORMOS coincide con el de su `.RES` al ~1 %. Una comparación solo tiene sentido donde NORMOS ajustó bien y los dos
programas ven el mismo espectro, así que solo se conservan esos trabajos:

- χ² reducido de NORMOS ≤ 2: **se descartan 214 trabajos en los que NORMOS
  no ajustó bien**;
- Fitbauer reproduce la curva de NORMOS en su solución (al 1 % del pico), los
  dos ven los mismos datos doblados (a 0,3 del ruido) y el `.JOB` sigue
  correspondiendo a su `.RES` (19 trabajos descartados, casi todos con el
  punto de doblado lejos del centro, donde el doblado de NORMOS no se puede
  reproducir);
- 28 trabajos no se pueden analizar (de distribución, sin espectro o sin
  resultados).

En los **146 trabajos** restantes:

- Fitbauer llega al mismo χ² o a uno menor en **146 de 146**; χ² reducido
  mediano: NORMOS **1,40** · Fitbauer **1,38**.
- Acuerdo mediano en los parámetros:

  | δ | ΔEQ | BHF | Γ | profundidad |
  |---|---|---|---|---|
  | 0,0006 mm/s | 0,0015 mm/s | 0,0034 T | 0,0014 mm/s | 0,0001 |

En unidades de los errores del propio NORMOS, las diferencias tienen una
mediana de 0,15–0,2σ y ningún sesgo; las pocas por encima de 3σ son trabajos
en que NORMOS se paró antes del mínimo (el χ² de Fitbauer es menor, y NORMOS
llega a él si se le arranca en la solución de Fitbauer). Las cifras apenas
cambian con un corte de χ² de 1,5 o 3. Entre los
descartados, en dos NORMOS se había quedado en un mínimo local: desde los
mismos valores iniciales Fitbauer llega a un χ² reducido de ~1,5 en vez de
20–30, y NORMOS lo confirma si se le arranca ahí. Los trabajos son
datos de laboratorio y no se distribuyen; el banco sintético y los informes
están en [`validacion/informe/`](validacion/informe/).

### Abre y escribe ficheros `.JOB`

**Archivo ▸ Otros programas**

- **Importar** un trabajo de NORMOS reconstruye el modelo **y carga su
  espectro**: el `.JOB` nombra sus ficheros en la cabecera, y Fitbauer los busca
  junto a él. Funcionan tanto los trabajos de **NORMOS-SITE** (sitios discretos)
  como los de **NORMOS-DIST** (distribuciones), que se detectan solos y abren el
  panel P(BHF)/P(ΔEQ).
- **Exportar** escribe el modelo actual en formato NORMOS. Se ha comprobado que
  **NORMOS acepta el fichero que produce Fitbauer** y reproduce la teoría
  original con diferencia exactamente cero.
- Las conversiones de convenio delicadas —anchuras `WID`/`W13` frente a Γ₁,
  razones de área `D13`/`D23` frente a razones de profundidad, la numeración
  global de las ligaduras `NDEX`— se hacen solas, y el importador **avisa de
  todo lo que no ha podido trasladar**.
- En el mismo submenú se importan **modelos de WMOSS (`.po`) y ajustes de
  WinNormos (`.pxp`)** sobre el espectro cargado, también con la lista de lo que
  no se ha trasladado.

Fitbauer **no ejecuta NORMOS ni lo distribuye**: solo habla su formato de texto,
que no es propietario.

### Lo que añade Fitbauer

- **Distribuciones 2D**: P(BHF,ΔEQ), P(IS,ΔEQ), P(BHF,IS), como histograma o como gaussianas bivariantes (VBF).
- **Regularizadores**: Tikhonov, máxima entropía y **variación total** (preserva bordes); α con la L-curve, con codo automático y elección con un clic.
- **Formas de distribución**: histograma, gaussiana, binomial y VBF multigaussiano (Rancourt–Ping); P(IS) con núcleo de singlete, doblete o sexteto.
- **Incertidumbres**: matriz de covarianza, bootstrap Monte Carlo e intervalos asimétricos por verosimilitud perfilada.
- **Búsqueda del mínimo**: multiarranque y escalado global (evolución diferencial) automático.
- **Series de espectros**: **ajuste secuencial en serie** con arranque en caliente, viendo y comprobando cada ajuste.
- **Superparamagnetismo**: Néel–Arrhenius con distribución lognormal de tamaños y **ajuste global multitemperatura**.
- **Diagnóstico**: tests de residuos (lag-1, rachas), correlaciones (también de P con Γ, δ…) y aviso de malla insuficiente.
- **Salidas**: informes Markdown/PDF, TSV con subespectros y sesión JSON completa; CLI para ajuste discreto y de distribuciones.
- **En cualquier sitio**: Windows, macOS y Linux, 8 idiomas con ayuda integrada, licencia Apache 2.0.

Algunos cálculos se hacen de forma exacta en vez de aproximada: líneas de Voigt
con la función de Faddeeva, Hamiltoniano hiperfino diagonalizado en doble
precisión con un resolvedor hermítico, kernel de la fuente integrado por canal
e interpolación cúbica al doblar.

### Lo que todavía no hace

Con la misma franqueza. Nada de esto impide el uso habitual en ⁵⁷Fe, pero
conviene saberlo:

- **Solo ⁵⁷Fe.** NORMOS admite además ¹¹⁹Sn, ¹⁹⁷Au, ¹⁵¹Eu y ¹²¹Sb.
- **Distribuciones de Czjzek / Le Caër analíticas.** El histograma reproduce su
  forma, pero no hay una función paramétrica de 2-3 parámetros que ajustar.
- **Campo externo en la relajación de Ising** (`BEXT`): la polarización de
  poblaciones sí está; el desplazamiento de líneas que provoca, no.
- **Espectros de emisión** (fuente en la muestra).
- **Dos bloques de distribución solapados**, cada uno con su malla. Fitbauer
  maneja uno, más componentes nítidos.
- **Octete** (ΔmI = ±2): se modela como sexteto más dos singletes, no como una
  componente propia.
- **Preprocesado**: agrupar canales, sumar varios espectros o reescalar cuentas.
- Al importar un `.JOB` de distribución, el **parámetro de suavizado `LAMDA` no
  se traslada**: el de NORMOS es absoluto y el de Fitbauer adimensional, así que
  hay que fijarlo con la L-curve.

El inventario completo, capacidad por capacidad, está en
[`validacion/informe/COBERTURA_NORMOS.md`](validacion/informe/COBERTURA_NORMOS.md);
lo pendiente, con qué habría que tocar y cómo validarlo, en
[`PENDIENTE_NORMOS.md`](validacion/informe/PENDIENTE_NORMOS.md).

---

## Funciones principales

- Carga local de `.ws5` y `.adt`; descarga de espectros y calibraciones desde la web del laboratorio.
- **Espectros de cualquier equipo**, abiertos por su contenido: un lector genérico deduce el bloque de datos, las columnas y el tipo de intensidad, con una ventana de importación para revisarlo y corregirlo. Doblar es una elección explícita (doblar, un solo barrido o dos ramas).
- **Equipos y calibraciones por fecha** — cada equipo recuerda cómo leer y doblar sus ficheros y qué calibración de velocidad vale en cada fecha; también en el ajuste en serie y el CLI (`--instrument`).
- Doblado del espectro con folding point fraccionario e interpolación cúbica.
- **Ajuste cristalino** — singletes, dobletes y sextetes; perfiles Lorentziano/Voigt; verosimilitud Poisson o Gauss; pérdida robusta; χ²/AIC/BIC.
- **Arranques múltiples** configurables y errores bootstrap Monte Carlo.
- **Intervalos de confianza por verosimilitud perfilada** con escaneo adaptativo.
- **Ajuste de distribuciones** — `P(BHF)`, `P(ΔEQ)`, `P(IS)` y tres modos 2D; regularización Hesse-Rübartsch; L-curve; componentes nítidos simultáneos.
- Cuadrupolo avanzado: primer orden, Kündig fijo, Kündig polvo; textura de intensidades de sextete.
- Presets físicos de restricciones (3:2:1 polvo, anchuras ligadas, δ/Γ atados entre componentes).
- Modelos de relajación: fenomenológico, Blume–Tjon dos estados, Néel–Arrhenius con distribución lognormal de tamaños.
- Límites de parámetros configurables desde la GUI (Modelo → Límites de parámetros…).
- Figura Matplotlib interactiva con editor semi-manual de mínimos: **dibujar, mover y borrar componentes** con el ratón.
- **Biblioteca de compuestos** propia, con varios sitios y condiciones de medida; **máscaras de ajuste** para dejar rangos de velocidad fuera; **Exportar todo** de una vez.
- **Modo guiado** para quien empieza, y **diagnóstico del ajuste** (✓ / ⚠ / ✗) que explica cada aviso.
- **Detección de componentes comparando modelos** (BIC) y autoajuste del residuo.
- **Ajuste en serie** de modelos discretos y de distribuciones: revisión paso a paso, gráficas de evolución, informe PDF.
- Importar modelos de **NORMOS** (`.JOB`, también exportar), **WMOSS** (`.po`) y **WinNormos** (`.pxp`).
- Exportación del ajuste como TSV con **subespectros por componente** y cabecera informativa.
- Informes Markdown/PDF: informe completo e informe reducido.
- Guardado/carga de sesión JSON completa; ajustes persistentes entre arranques.
- Paquetes listos para usar en Windows, Linux y macOS que se actualizan solos.
- Interfaz y ayuda integrada en **inglés**, español, francés, alemán, portugués, ruso, japonés y chino.

---

## Capturas del programa

### Pantalla principal

<img src="docs/img/captura-pantalla-principal.png" alt="Pantalla principal de Fitbauer" width="900">

### Ajuste discreto

<img src="docs/img/captura-ajuste-discreto.png" alt="Ajuste discreto con dos dobletes, áreas y residuos" width="900">

### Distribución P(BHF)

<img src="docs/img/captura-distribucion-bhf.png" alt="Distribución de campo hiperfino P(BHF) con componentes nítidos" width="900">

### L-curve de regularización

<img src="docs/img/captura-lcurve.png" alt="L-curve para elegir el parámetro de regularización α" width="900">

### Informe Markdown/PDF

<img src="docs/img/captura-informe-markdown-pdf.png" alt="Informe PDF condensado con parámetros y figura" width="900">

---

## Arranque rápido

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python fitbauer.py
```

Prueba los datos de ejemplo:

1. **Archivo → Cargar…** → `data_sample/magnetita_Fe3O4.adt`
2. **Archivo → Cargar sesión…** → `data_sample/Fe3O4_session.json`

Flujo rápido:

```
Cargar espectro → revisar folding/Vmax → elegir modelo → ajustar
  → revisar residuos/áreas → exportar sesión/informe
```

---

## Modos de ajuste

### Ajuste discreto

Hasta diez componentes simultáneos (singlete / doblete / sextete, más los tipos de relajación de abajo). Cada componente tiene su tipo, sus parámetros y su estado fijo/libre. El botón **Ajustar** optimiza todos los parámetros libres; el panel de estado muestra las áreas integradas, los errores por covarianza o por bootstrap (Monte Carlo) y la estadística del ajuste.

En los sextetes, los parámetros principales son:

| Parámetro | Significado |
|-----------|-------------|
| δ (IS) | Desplazamiento isomérico (mm/s) |
| ΔEQ | Desdoblamiento cuadrupolar de primer orden (mm/s) |
| BHF | Campo hiperfino (T) |
| Γ 1,6 | FWHM de las líneas externas (mm/s) |
| Γ 2,5 rel / Γ 3,4 rel | Anchuras relativas de las líneas 2,5 y 3,4 |
| Profundidad | Amplitud global de absorción |
| int1 / int2 | Intensidades relativas (≈ D13, D23); int3 fijo a 1 |

### Distribuciones: P(BHF), P(ΔEQ), P(IS) y 2D

El espectro se modela como suma de muchos sextetes (o dobletes) en una malla regular. La optimización, al estilo Hesse-Rübartsch, minimiza:

```
residuo espectral ponderado² + α · rugosidad(P)²
```

Con **L-curve α** se busca un buen compromiso entre residuo y suavidad. Además del histograma hay formas paramétricas (gaussiana, VBF multigaussiana, binomial al estilo NORMOS, fija y, para P(ΔEQ) de vidrios y amorfos, Czjzek pura o extendida); en las gaussianas la anchura σ se puede acotar con **σ mín / σ máx**. La opción **sumar componentes activos nítidos** combina la distribución con fases discretas (p. ej. una distribución ancha + Fe metálico a BHF ≈ 33 T). Los modos bidimensionales ajustan P(BHF, ΔEQ), P(IS, ΔEQ) y P(BHF, IS), como histograma regularizado o como gaussianas bivariantes. El gráfico de la distribución muestra una banda 1σ por Monte Carlo para el histograma y, cuando δ o ΔEQ se correlacionan con la variable de la malla (pendientes κ), la recta δ(x)/ΔEQ(x) con su incertidumbre; cada superposición se puede ocultar.

### Modelos de relajación

| Tipo | Descripción |
|------|-------------|
| Relajacion | Interpolación fenomenológica bloqueado/superparamagnético |
| BlumeTjon | Intercambio dinámico de dos estados ±BHF |
| NeelSize | Néel–Arrhenius + distribución lognormal de tamaños (también como ajuste global multitemperatura) |

---

## Instalación

### Paquetes listos para usar (sin instalar Python)

Cada release de la [página de Releases](https://github.com/sullymike/Fitbauer/releases)
trae paquetes que incluyen Python y todas las dependencias:

| Sistema | Fichero | Cómo se usa |
|---|---|---|
| **Windows** | `Fitbauer-<versión>-windows-x64-setup.exe` | Instalador: menú Inicio, desinstalador, sin permisos de administrador. |
| | `Fitbauer-<versión>-windows-x64.exe` | Portable: un solo fichero, doble clic para abrirlo. |
| **Linux** | `Fitbauer-<versión>-linux-x86_64.AppImage` | Un solo fichero: `chmod +x` y ejecutarlo. |
| | `Fitbauer-<versión>-linux-amd64.deb` | Paquete Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb`. |
| **macOS** | `Fitbauer-<versión>-macos-arm64.dmg` / `-macos-x86_64.dmg` | Abrirlo y arrastrar **Fitbauer** a *Aplicaciones* (Apple Silicon / Intel). |

*Ayuda ▸ Buscar actualizaciones* actualiza cada uno en su sitio con el paquete
equivalente de la release nueva y reinicia el programa. Los paquetes aún no están
firmados: SmartScreen de Windows puede pedir confirmación (*Más información ▸
Ejecutar de todas formas*), y en macOS la primera vez hay que abrirlo con clic
derecho ▸ *Abrir*.

### Desde el código Python

También se puede ejecutar desde el código Python, con el script instalador
incluido (recomendado) o preparando el entorno a mano. La versión en una línea está
en [Arranque rápido](#arranque-rápido); esta sección cubre todos los casos. La
referencia independiente es [`INSTALL.md`](INSTALL.md).

### 1. Requisitos

| | |
|---|---|
| **Python** | 3.11 o posterior (CI usa 3.12). En Windows, marca **«Add Python to PATH»** durante la instalación. |
| **pip** | Viene con Python; el instalador lo actualiza dentro del entorno virtual. |
| **Sistema** | Windows 10/11, macOS 12+ o Linux (X11 o Wayland). |
| **Internet** | Necesario una vez para descargar las dependencias, y para *Ayuda ▸ Buscar actualizaciones*. |
| **Disco** | ~400 MB para el entorno virtual (sobre todo PySide6/Qt). |

Dependencias de ejecución, instaladas automáticamente: `numpy >= 2.0`, `scipy`,
`matplotlib`, `requests`, `PySide6 >= 6.5`.

### 2. Obtener el código

Clona el repositorio:

```bash
git clone https://github.com/sullymike/Fitbauer.git
cd Fitbauer
```

…o descarga un ZIP de release desde la
[página de Releases](https://github.com/sullymike/Fitbauer/releases),
descomprímelo y abre una terminal dentro de la carpeta resultante. **El ZIP de la
release es el código fuente, no un binario**: aún tienes que ejecutar una de las
instalaciones de abajo.

### 3. Instalar — opción A: script instalador (recomendado)

Desde la carpeta del proyecto:

**Linux / macOS**

```bash
python3 install.py
./fitbauer
```

**Windows**

```bat
py install.py
fitbauer.bat
```

Si `py` no se reconoce, usa `python install.py`.

`install.py` lo hace todo en un paso:

- crea un entorno virtual local en `.venv/`;
- instala las dependencias desde `requirements.txt`;
- escribe los lanzadores `fitbauer` (Linux/macOS) y `fitbauer.bat` (Windows);
- ejecuta una prueba rápida de compilación;
- **registra Fitbauer en el menú de aplicaciones del sistema** (por-usuario, sin
  permisos de administrador) para poder abrirlo desde el menú con su icono:
  - Linux — `~/.local/share/applications/fitbauer.desktop` (categoría *Education*);
  - Windows — una carpeta *Fitbauer* en el menú Inicio;
  - macOS — el registro en menús se omite; arranca con `./fitbauer`.

Opciones del instalador:

```bash
python install.py               # instalación completa + registro en menús
python install.py --menu-only   # solo (re)registra la entrada de menú
python install.py --no-menu     # instala sin tocar los menús
python install.py --uninstall   # elimina la entrada de menú
```

### 4. Instalar — opción B: entorno virtual manual

Si prefieres gestionar el entorno tú mismo:

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
python fitbauer.py
```

Para la batería de tests, instala además las dependencias de desarrollo:

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen pytest -q   # añade "xvfb-run -a" en Linux sin pantalla
```

### 5. Ejecutar

- **Vía instalador:** `./fitbauer` (Linux/macOS) o `fitbauer.bat` (Windows), o la
  entrada del menú de aplicaciones.
- **Vía manual:** activa `.venv` y ejecuta `python fitbauer.py`.
- **Ajuste sin interfaz (headless):** `python mossbauer_fit_cli.py` (discreto) o
  `python fit_bhf_distribution_cli.py` (distribuciones).

Primer arranque, con los datos de ejemplo incluidos:

1. **Archivo ▸ Cargar…** → `data_sample/magnetita_Fe3O4.adt`
2. **Archivo ▸ Cargar sesión…** → `data_sample/Fe3O4_session.json`

### 6. Actualizar

- **Desde el programa:** *Ayuda ▸ Buscar actualizaciones…* descarga el ZIP de la
  última release. En los ajustes de actualización se puede elegir canal estable o
  beta.
- **Desde el código:** `git pull` y vuelve a ejecutar `python install.py` —
  reutiliza `.venv` y actualiza las dependencias. Con un ZIP de release,
  descomprime el nuevo sobre la carpeta y vuelve a ejecutar `python install.py`.
- **Recibir avisos:** suscríbete a la [lista de anuncios](https://listas-correo.uam.es/sympa/info/fitbauer-l) (también
  *Ayuda ▸ Lista de anuncios (correo)…*) o, en GitHub, *Watch ▸ Custom ▸
  Releases*.

### 7. Construir un ejecutable independiente (opcional)

```bash
pip install pyinstaller
pyinstaller Fitbauer.spec        # → dist/Fitbauer/
```

La carpeta `dist/Fitbauer/` se ejecuta después sin ninguna instalación de Python.

### 8. Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `python3: command not found` | Instala Python 3 desde [python.org](https://www.python.org/downloads/) o con el gestor de paquetes de tu distribución. |
| La GUI no arranca | Comprueba que el venv está activo, luego `pip install -r requirements.txt` y `python -m py_compile fitbauer.py mossbauer_qt.py`. |
| `ImportError` de PySide6, o error de *"platform plugin"* de Qt en Linux | Instala las bibliotecas de sistema que Qt necesita — en Debian/Ubuntu: `libgl1`, `libxkbcommon-x11-0`, `libegl1`. En una máquina sin pantalla usa `QT_QPA_PLATFORM=offscreen`. |
| Falla la generación del PDF | El informe Markdown se guarda igualmente; la exportación a PDF necesita bibliotecas de render opcionales en algunos sistemas. |
| No se crea la entrada de menú | Vuelve a ejecutar `python install.py --menu-only` (en macOS este paso se omite a propósito). |

---

## Estructura del proyecto

```
core/          Motor de física y ajuste (sin dependencia de la GUI)
gui/           GUI modular Qt/Matplotlib — solo controladores finos
locales/       Traducciones: en / es / fr / de / pt / ru / ja / ch
data_sample/   Espectros y sesiones de ejemplo
tests/         Tests de física, ajuste, CLI y Qt
```

Los motores de física y de ajuste viven solo en `core/`; la GUI es un cliente fino. Los detalles están en [`docs/architecture.md`](docs/architecture.md).

---

## Agradecimientos

Gracias a todas las personas que prueban Fitbauer, informan de errores y
proponen mejoras. Muchas de las funciones y correcciones del programa salen de
esas aportaciones, y todas son muy bienvenidas: los errores y las ideas pueden
enviarse a través de las [incidencias de GitHub](https://github.com/sullymike/Fitbauer/issues).

Quienes han colaborado figuran también en el propio programa, en
*Ayuda → Acerca de*.

---

## Historial de cambios

Consulta [`CHANGELOG.md`](CHANGELOG.md).

---

## Licencia

Fitbauer se distribuye bajo la **licencia Apache 2.0** — ver [`LICENSE`](LICENSE) y
[`NOTICE`](NOTICE).

El programa usa el *toolkit* **Qt** a través de las vinculaciones **PySide6**, bajo los
términos de la **GNU Lesser General Public License v3 (LGPLv3)**. Qt no se modifica; el
texto completo de la licencia se distribuye en [`licenses/LGPL-3.0.txt`](licenses/LGPL-3.0.txt)
y [`licenses/GPL-3.0.txt`](licenses/GPL-3.0.txt). En los ejecutables, las bibliotecas de Qt
viajan como bibliotecas compartidas normales y pueden sustituirse por otra compilación
compatible, tal como prevé el §4 de la LGPLv3.

Cada componente de terceros y su licencia están listados en
[`THIRD-PARTY-LICENSES.md`](THIRD-PARTY-LICENSES.md).

© Jorge Sánchez Marcos, Nieves Menéndez González — Dpto. de Química Física, UAM.
