# CLAUDE.md

Guía de orientación para Claude Code en este repositorio. Pensada para que cualquier
sesión (web o VS Code) arranque con contexto sin tener que re-descubrir la arquitectura.

## Qué es

**Fitbauer** — *Software for Mössbauer spectrum fitting and analysis*. Aplicación de
escritorio para cargar, doblar (fold), simular y ajustar espectros Mössbauer de Fe-57.
Autor: Jorge Sánchez Marcos (Dpto. de Química Física · UAM). Idiomas: ES/EN/FR/DE/PT/RU/JA/ZH (catálogos en `locales/`; `ch` es el chino).

## Arranque y desarrollo

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt  # para los tests
python fitbauer.py                   # abre la GUI Qt
```

- **Una sola GUI: Qt (PySide6 + Matplotlib).** La antigua interfaz Tk fue **eliminada por
  completo**; no la reintroduzcas. Si ves referencias a `mossbauer_app.py`,
  `mossbauer_fe33_gui_v2IA.py`, `panels/`, `sv_ttk` o un fallback Tk, son obsoletas.
- **Plotly/QtWebEngine se retiraron** (adelgazamiento, v4.13.1). El gráfico es solo
  Matplotlib (`gui/canvas.py`) y el editor de mínimos vive en `gui/minima_editor.py`.
  Todo el detalle de la integración anterior, por si se quiere restaurar, está en
  `docs/plotly.md`. No reintroduzcas `plotly` ni `QtWebEngine` sin motivo.
- Python objetivo: 3.11+ (CI usa 3.12).

## Arquitectura (lo más importante)

El cálculo vive en **`core/`** y NO depende de ninguna GUI. La GUI Qt y los CLIs son
clientes finos de `core/`. **Regla de oro: la física/ajuste va en `core/`, nunca dentro
del código de la GUI.**

### `core/` — núcleo puro (sin Tk/Qt)
- `constants.py` — constantes físicas + metadatos (`APP_VERSION` está aquí).
- `isotopes.py` — isótopos Mössbauer (`Isotope`, `FE57`): datos nucleares en un solo sitio;
  `constants.py` los toma de aquí. Primer paso de `docs/otros_isotopos.md` (aparcado).
  El isótopo ACTIVO (`core.constants.isotope`, `uses_model_isotope`) fija patrón, energía y masa;
  rangos por isótopo en `params.py` (`ISOTOPE_SPECS`). En la GUI, `gui/isotope_ui.py`
  (`ref_tr` = textos con «α-Fe»/«Fe-57» leídos con la referencia del isótopo). Una calibración
  solo vale para su isótopo.
- `physics.py` — funciones puras de física Mössbauer (forma de línea, absorción de componentes).
- `hamiltonian.py` — tratamiento Kündig del Hamiltoniano magnético+cuadrupolar.
- `params.py` — registro único de parámetros del modelo (nombres canónicos, p.ej. `SEXTET_PARAM_NAMES`).
- `folding.py` / `data_io.py` — carga `.ws5`/`.adt`/Normos y folding (eje de velocidad conservador).
  Plegado explícito (`FOLD_MODES`: `fold` / `single_sweep` / `two_branches` + `reverse`):
  `prepare_channel_counts` y `channel_velocity_axis` son la fuente única para GUI y headless;
  sin doblar la σ es √cuentas (`is_pair_averaged`), también en el motor.
- `spectrum_import.py` — lector genérico de texto (cualquier equipo): bloque de datos, papeles de
  columna, tipo de intensidad y σ; `ImportHints` = perfil de importación. No dobla.
- `instruments.py` — equipos como perfiles (`InstrumentProfile`: `ImportHints` + forma de onda,
  plegado y sentido) en `InstrumentLibrary`, una carpeta por equipo bajo `CONFIG_DIR/instruments/`.
  Cada equipo guarda sus calibraciones (`CalibrationRecord`, `calibrations.json` + copia del
  espectro). `InstrumentLibrary.choose_calibration` es la fuente única de la elección, según
  `calibration_rule` del perfil: `date` (`calibration_for_date`: la última con fecha ≤ fecha de
  medida, `core.spectrum_import.measurement_date`) o `latest` (sin fechas); o a mano con
  `record_id`. La GUI la asigna al importar con equipo y por
  fichero en el ajuste en serie (`gui/instrument_manager.py` = gestor).
  Reconocimiento: `match_text`/`match_name` del perfil e `InstrumentLibrary.recognize`; *Cargar*,
  arrastrar y recientes (`_open_spectrum`) aplican el único equipo que reconoce el fichero.
- `component_edit.py` — borrar una componente del `model_state` y renumerar las siguientes
  (valores, fijos, cotas, mapas por componente, ligaduras; devuelve las ligaduras que se pierden).
  La GUI (`gui/component_removal.py`, botón «×» del panel) pregunta y lo vuelca en los paneles.
- `component_drawing.py` — del gesto con el ratón a δ/ΔEQ/BHF (patrón activo, convenio
  `LINE_QUAD_PATTERN`) y la profundidad por la altura del clic (`solve_depth`). La GUI
  (`gui/component_drawing_ui.py`, en el editor de mínimos) recoge el gesto y pinta la vista previa.
  `drag_handle` = tiradores de «Mover» sobre componentes existentes (`gui/component_handles_ui.py`).
- `compound_library.py` — biblioteca de compuestos del usuario (`CONFIG_DIR/compounds/compounds.json`):
  compuestos con color y varias entradas por condición (T, campo, medio, disolvente), δ respecto al
  α-Fe o a la fuente; `reference_entries` la une a la base de `phase_id.py` (un dict por sitio).
  Entradas de varios sitios (`CompoundSite`, `extra_sites`, % de área). Importar = `plan_merge` →
  `apply_merge` (choques = misma medida con otros valores: `both`/`mine`/`theirs`; procedencia en
  `origin`). `phase_id.suggest_phases(temperature=, medium=)` corrige δ por Doppler de 2º orden
  (Debye) y penaliza otro medio. Los equipos se exportan/importan en `.zip` (`core/instruments.py`).
- `spectrum_loading.py` — **de un fichero a datos listos para ajustar**, fuente única de la
  ventana, la serie, la comparación, la vista previa de *Importar…* y `HeadlessSession`:
  `open_spectrum` (lee y elige la calibración del equipo → `OpenedSpectrum`),
  `prepare_spectrum` (doblar/normalizar/eje según `Acquisition` = forma de onda, plegado,
  sentido) y la **prioridad entre calibraciones** al cargar (`calibration_after_load`:
  eje propio del fichero > equipo > la fijada), con `calibration_vmax` para el patrón activo.
- `fit_engine.py` — motor de ajuste discreto (singlete/doblete/sextete).
- `fit_mask.py` — máscaras: rangos de velocidad fuera del ajuste (`FitState.fit_mask`,
  `model_state.fit_mask`). Los canales se fijan al empezar y se quitan del residuo; el resultado
  da `n_masked` y `red_chi2_all`. GUI en `gui/fit_mask_ui.py` (*Ajuste › Marcar máscara*). La
  usan el discreto, bootstrap, perfil, la serie (misma máscara para todos), el CLI (`--mask`),
  la detección de mínimos y la distribución: en `mossbauer_distribution.py`,
  `@accepts_fit_mask` pone σ = ∞ en los canales excluidos (peso 0; curva en todos).
- `component_detection.py` — detección de mínimos y propuesta de componentes (reglas y
  propuestas evaluadas por BIC); la GUI (`gui/minima_analysis.py`) solo aplica el resultado.
- `profile_likelihood.py` — intervalos de confianza por verosimilitud perfilada.
- `batch_fit.py` — ajuste en serie por warm-start.
- `session.py` — **capa headless** `ModelState` + `HeadlessSession`: orquesta cargar →
  doblar → ajustar → sesión sin GUI. Es lo que usa el CLI.
- `plot_styles.py` — estilos de gráfico seleccionables desde la GUI.

### Front-ends y módulos de nivel superior
- `fitbauer.py` — **punto de entrada único**; lanza la GUI Qt.
- `mossbauer_qt.py` — wrapper/ensamblador de la ventana principal Qt. Debe permanecer fino:
  importa mixins de `gui/`, define `MossbauerQtWindow`, `main()` y mantiene algunos reexports
  históricos usados por tests/extensiones (`ReleaseInfo`, `latest_release`, `threading`,
  `webbrowser`, `load_credentials`, `save_credentials`). No volver a concentrar aquí lógica
  de paneles, menús o fitting.
- `gui/` — implementación modular de la GUI Qt. Es código de presentación/controlador; puede
  orquestar `core/`, pero la física y los motores de ajuste siguen viviendo en `core/`.
  - `window_mixins.py` — composición ordenada de mixins de `MossbauerQtWindow`.
  - `main_layout.py`, `menu_builder.py`, `layout_manager.py` — construcción visual, menús,
    presets de layout, temas y settings.
  - `panels.py`, `controls.py`, `distribution_panel.py`, `canvas.py` — widgets reutilizables
    (`ParamControl`, paneles, canvas Matplotlib).
  - `model_workflow.py` — carga de datos, folding/refolding, `ModelState`/`FitState`, refresh
    del plot y panel de información.
  - `discrete_fit.py`, `distribution_fit.py`, `minima_analysis.py`, `fit_tools.py` — acciones
    de ajuste discreto/distribución, bootstrap, perfil likelihood, detección de mínimos,
    presets físicos y batch.
  - `import_dialog.py` — ventana *Archivo → Importar…*: texto con cabecera/datos/pie, lo deducido
    por el lector, correcciones, vista previa y guardar/elegir equipo.
  - `minima_editor.py` — editor semi-manual de mínimos sobre el canvas Matplotlib
    (clic para añadir/alternar; alimenta *Inicializar/Autoajustar desde mínimos*).
  - `state.py` — estados runtime (`FileState`, `RuntimeResultState`) y snapshots
    serializables (`ComponentViewState`, `SpectrumState`, `CalibrationState`, `FitOptionsState`,
    `DistributionViewState`, `PlotViewState`, `UiPreferencesState`, `ProjectState`); es el
    inicio de la capa formal de estado para reducir lecturas directas de widgets.
  - `export_all.py` — *Exportar todo…* / *como la última vez* (ventana y serie): lista de
    `ExportItem` con terminación fija; cada exportación tiene su `_write_*` sin diálogo.
    `file_dialogs.py` — todos los diálogos de fichero, abiertos en la última carpeta.
  - `session_io.py`, `reports.py`, `web_api.py`, `updates.py`, `help.py`,
    `calibration_actions.py`, `file_actions.py` — persistencia, informes, API web,
    actualizaciones, ayuda y acciones auxiliares.
- `mossbauer_distribution.py` — ajuste de distribución `P(BHF)`/`P(ΔEQ)` (Hesse-Rübartsch,
  regularización, L-curve, componentes nítidos). Aquí vive `build_sharp_kernel`.
- `mossbauer_fit_cli.py` — ajuste headless (plantilla + espectro → fichero); usa `core.session`.
- `fit_bhf_distribution_cli.py`, `mossbauer_bhf_pipeline.py` — CLIs/pipeline de distribución.
- `mossbauer_ws5.py` — lectura WS5/folding (reexports de `core.folding` + variantes para los CLIs de distribución).
- `mossbauer_api_client.py`, `mossbauer_updater.py` — descarga web de espectros/calibraciones y actualizaciones.
- `mossbauer_i18n.py`, `mossbauer_help.py`, `locales/` — traducciones (8 idiomas) y ayuda.
- `layout/presets.py` — presets de disposición usados por la GUI Qt. (`panels/` es vestigial: vacío.)

## Modos de ajuste

- **Discreto**: hasta diez componentes (singlete/doblete/sextete y tipos de relajación), perfiles Lorentz/Voigt,
  pesos Poisson, χ²/AIC/BIC, multistart, errores por covarianza/bootstrap, textura de sextete.
- **Distribución** `P(BHF)` / `P(ΔEQ)`: suma de muchos sextetes/dobletes en una malla,
  regularización por segunda diferencia (α), L-curve, y **componentes "nítidos"** simultáneos.
  - **Regularizadores** (`reg_mode`): `tikhonov` (curvatura, suave), `tv` (variación total,
    bordes) y `maxent` (máxima entropía; L-BFGS-B con gradiente analítico).
  - **Formas** (`shape`): `Histograma` (Hesse-Rübartsch), `Gaussiana`, `VBF` (multi-gaussiano
    Voigt, Rancourt–Ping; guarda A/μ/σ por componente), `Binomial`, `Fija`, `2D`.
    `Gaussiana` **no tiene función propia**: es VBF con `n_components=1` y `profile="Lorentz"`
    (`fit_vbf_hyperfine_distribution(..., shape="Gaussiana")`); se conserva la etiqueta solo
    para la GUI/sesión/informes.
  - **Correlación δ(H)/ΔEQ(H)** (`delta_slope`/`quad_slope` en el kernel): δ y ΔEQ varían
    linealmente con H (opt-in, 0 = clásico). Aplica a Histograma y VBF.
  - **Cotas σ** de Gaussiana/VBF (1D y 2D, un par por eje): `vbf_sigma_bounds()` en
    `mossbauer_distribution.py`; 0 = automático. Panel `σ mín/máx`, sesión
    `dist_vbf_sigma_min/max[_y]`, CLI `--vbf-sigma-min/max[-y]`.
  - En modo distribución + nítidos, la GUI dibuja **todos los subespectros**: cada nítido por
    separado y la **envolvente de la distribución** (índice `idx=0` con estilo propio), además
    del modelo total. Esto vive en `DistributionFitMixin.on_fit_distribution`
    (`gui/distribution_fit.py`) y se refleja en `SpectrumCanvas.render` (`gui/canvas.py`).
  - Nota: la reconstrucción actual de los nítidos usa `component_absorption` con los valores de
    los widgets + el peso ajustado. Existe un enfoque alternativo (reconstruir con el propio
    kernel del ajuste, `build_sharp_kernel`) que sería más fiel si el ajuste refina δ/Γ globales;
    se descartó como rama redundante (SHA `a7c803b`) por si alguna vez se quiere rescatar.

## Tests

```bash
QT_QPA_PLATFORM=offscreen xvfb-run -a pytest -q     # como en CI (Linux, sin display)
pytest -q                                           # local con display
```

- Suite en `tests/` (física core, fit_engine, folding, CLI, headless golden, distribución,
  batch, profile-likelihood, GUI Qt con pytest-qt).
- CI: `.github/workflows/tests.yml` (Python 3.12, PySide6 offscreen). `release_assets.yml`
  publica el ZIP de código; `build_executables.yml` construye con PyInstaller
  (`Fitbauer.spec`, `packaging/`) el instalador y el `.exe` de Windows, el AppImage
  y el `.deb` de Linux y los `.dmg` de macOS. Sus nombres son un contrato con
  `mossbauer_updater.update_asset_name`, que actualiza cada tipo de instalación con
  su paquete (ver `docs/ejecutables.md`).
- Hay un **golden test headless** (`tests/test_headless_golden.py`): si tocas el núcleo de
  ajuste, espera que sea sensible — revisa que los cambios sean intencionados.

## Datos de ejemplo

`data_sample/` trae espectros sintéticos y medidos, calibración
(`calibration.adt` + `calibration_session.json`) y plantillas JSON. **Ojo:** los
cuatro «de referencia» (`hierro_metalico_alphaFe.adt`, `hematita_Fe2O3.adt`,
`siderita_FeCO3.adt`, `magnetita_Fe3O4.adt`) son SINTÉTICOS (Fitbauer, mayo de 2026,
patrón histórico, Vmax = 12.007), igual que `sintetico_*` y `public/*.adt`; son
medidas `Fe3O4.adt`, `calibration.adt` (calibración web FC210422) y
`public/alphaFe_calibracion_ESRF.dat`. No ejecutes `_generate_synthetic.py`: está
desfasado y sobrescribe los de referencia. Para probar la GUI:
**Archivo → Cargar…** un `.adt` y luego **Archivo → Cargar sesión…** el JSON asociado.

## Convenciones del repo

- Calibración de campo de referencia: **33.0 T** (Vmax ajustada con α-Fe a 33.0 T).
  Patrón por defecto desde la v5.2.5: el derivado de los **momentos nucleares**, con
  las constantes de NORMOS-SITE (`"normos"`, ±0.8410 / ±3.0836 / ±5.3261 mm/s; razón
  g1/g0 de Violet–Pipkorn). El anterior, `"legacy"` (alias `"alpha_fe"`, ±5.3285…),
  NO es una tabla publicada: venía del simulador web del laboratorio; se conserva
  para sesiones antiguas. El viejo argumento «los momentos sesgan el BHF 0.1 T» era
  circular (calibración reutilizada); ver `docs/calibracion_33T.md`.
- **Las calibraciones guardan su patrón** (`calibration_info["sextet_pattern"]`) y la
  GUI aplica la Vmax convertida (`core.constants.convert_vmax`, factor 0.999623). Sin
  patrón: las locales son históricas; las de la API web son VMAX de NORMOS
  («normos»; la API marca «legacy» las que la web ajustó con su patrón antiguo). Las
  sesiones sin patrón se cargan con el histórico.
- **Fuente única del patrón**: `core.constants`. `active_sextet_pattern()` devuelve el
  patrón del convenio activo y de ahí derivan el sexteto de 1er orden, ω_e/ω_g del
  Hamiltoniano, Blume–Tjon y el kernel de distribución — no dupliques posiciones.
  **`fit_discrete` impone el patrón del modelo** (`ModelState.sextet_pattern`): un
  `with sextet_pattern(...)` alrededor del ajuste no basta; sirve para evaluar el
  modelo fuera del ajuste. `LINE_POS_33T` es el patrón por defecto como constante y
  la usan solo los consumidores que NO son física (rótulos, detección de mínimos,
  figuras).
- El historial de cambios se documenta en `CHANGELOG.md` (por versión).
- `APP_VERSION` en `core/constants.py` es la fuente única de versión.
- Idioma del proyecto: español (commits, comentarios, docs internas). Mantén ese registro.
- **Todo texto público de una release va en inglés.** Se dirige a quien descarga
  el programa, no al equipo. Afecta a `RELEASE_NOTES_v*.md` (que el workflow
  publica tal cual como cuerpo de la release en GitHub), al README principal y a
  `NOTICE` / `THIRD-PARTY-LICENSES.md`.
  - Si además se quiere en español, va en un fichero aparte con sufijo `_ES`
    (`RELEASE_NOTES_v5.2.0_ES.md`), enlazado desde la primera línea del inglés,
    igual que `README.md` ↔ `README_ES.md`. **El que se ve por defecto es
    siempre el inglés**: `release_assets.yml` usa `RELEASE_NOTES_${TAG}.md`, así
    que ese fichero, sin sufijo, tiene que ser el inglés.
  - Ese enlace cruzado va con **URL absoluta** a `blob/main/`: el cuerpo de la
    release en GitHub no resuelve rutas relativas al repositorio.
  - El `CHANGELOG.md` NO es texto público de release: sigue en español.
- **Con cada release, revisar lo que vive fuera del código.** Antes de darla por
  terminada (no en commits sueltos ni en ensayos `-rcN`), comprobar que sigue al
  día con lo que cambia la versión y listar lo desfasado:
  - **Vídeos tutoriales** (en español e inglés): ¿alguno enseña menús, diálogos
    o comportamientos que cambian? Proponer regrabar los afectados.
  - **Manuales** (`docs/manual`, `docs/manual_en`): ¿recogen lo nuevo?
    Actualizarlos y recompilar los PDF.
  - **Página de Fitbauer en la web del laboratorio** (matelec): versión en
    descarga y cita, textos de funciones, tarjetas de vídeos y manuales PDF
    (si se recompilan, volver a subirlos).
  Publicar en la web o regrabar vídeos, solo con el visto bueno del autor.
