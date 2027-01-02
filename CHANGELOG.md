# Changelog

## v6.2.0 — en desarrollo (sin publicar)

En `main` para que otros desarrolladores la prueben; sin release ni anuncio.
La versión estable publicada sigue siendo la 6.1.0.

- **Revisión de la física de `core/physics.py` y valores exactos en los paneles.** Tests
  en `tests/test_revision_fisica.py`.
  - *Área de una línea según el perfil* (`core.physics.profile_area`): Lorentziana πΓ/2;
    Voigt 1/V(0). El convenio de intensidad «area» y las anchuras por dispersión
    suponían área ∝ Γ, que solo vale para la Lorentziana: con Voigt σ = 0,2, dos líneas
    de áreas pedidas iguales salían 0,57:1 y la dispersión perdía un 16 % de área.
    Afecta también al motor de distribuciones, que usa la misma función.
  - *Convenio «area» en el Hamiltoniano y en la relajación* (Blume–Tjon, Néel): antes se
    ignoraba y las líneas con Γ2 ≠ Γ1 salían con Γ2/Γ1 veces el área pedida.
  - *Relajación de Blume–Tjon con Voigt*: la forma de dos estados se convoluciona con la
    Gaussiana de forma exacta (fracciones simples y función de Faddeeva); el límite lento
    es el sextete Voigt estático. Antes iba siempre en Lorentziana.
  - *Paneles*: `ParamControl.value()` devuelve el valor exacto que puso el ajuste o la
    sesión mientras lo que se ve sea ese valor redondeado; antes devolvía el redondeado
    (p. ej. fondo 0,9996 en vez de 0,99963) y el modelo exportado o guardado no era
    exactamente el ajustado (χ² 303,4 frente a 302,4).

- **Arreglos de una revisión interna de `core/` (tras FB-26).** Tests en
  `tests/test_revision_core.py`.
  - *Curva exportada, dibujada y resumida = la ajustada*: nueva
    `core.reconstruction.reconstruct_for_state`, con el perfil, la σ de Voigt, la
    integración por canal, los convenios, el patrón y el isótopo del ajuste. La usan el
    dibujo, la exportación de datos (TSV), el RMS del panel, la vista previa durante el
    ajuste, el ajuste del residuo y la serie. Antes la exportación iba sin perfil ni
    integración (χ² 17 277 del modelo exportado frente a 1080 del ajuste con Voigt).
  - *Integral de transmisión con el eje descendente* («doblar» + «sentido invertido»):
    el paso del kernel de la fuente va en valor absoluto. Antes se saltaba la
    convolución entera (Γ 0,454 en vez de 0,250).
  - *«Propagar σ de calibración (Vmax)»*: con la Vmax fija suma a los errores, en
    cuadratura, lo que mueve cada parámetro la incertidumbre de la Vmax (linealizado en
    el óptimo). Antes no hacía nada con la Vmax fija, y con la Vmax libre cambiaba los
    pesos del ajuste; ahora con la Vmax libre no se aplica (su error sale del ajuste).
  - *Integración por canal con forma de onda senoidal*: cada canal con su anchura
    (`core.folding.channel_widths`); antes la mediana para todos (Γ 0,1168 en vez de
    0,12 y χ²ᵣ 18 con datos exactos).
  - *Detección de mínimos*: el residuo con el que propone componentes nuevas se calcula
    con el modelo de la propuesta tal como se ajustó (perfil, integración, convenios).

- **Arreglos de la segunda revisión externa: distribuciones, integración por canal,
  máscaras e informes (68afbd5, FB-15 a FB-26).** Tests en
  `tests/test_revision_68afbd5.py`.
  - *Integración por canal con dos ramas*: la anchura del canal salía de la mediana de
    los pasos con signo, y con subida y bajada valía 0, así que no se integraba nada (Γ
    0,269 en vez de 0,200). Ahora hay una fuente única, `core.folding.channel_step`
    (mediana de |Δv|), para el ajuste discreto (FB-16), el kernel de distribuciones
    (FB-17) y el ancho que declara el CLI.
  - *Le Caër* se promedia sobre el canal como los demás kernels; antes solo se evaluaba
    en el centro del canal (FB-18).
  - *P(δ) y P(ΔEQ) con el Hamiltoniano*: se aplica el tratamiento pedido; antes se
    aceptaba y se calculaba en primer orden. La fuente polarizada sigue siendo solo para
    P(BHF) (FB-19).
  - *Refinado de globales*: el bucle exterior minimiza el χ² ponderado por σ, el mismo
    que el ajuste interno. Con σ muy distintas, liberar δ daba χ² 4061 en vez de 3,6
    (FB-15).
  - *Máscara que lo excluye todo*: se rechaza antes de ajustar. En la ventana se aceptaba
    un ajuste sin datos, con fondo 0 (FB-20).
  - *Anclaje de los bordes*: cuenta en los grados de libertad efectivos y en la σ de los
    pesos (k = 7,03, no 9) (FB-21).
  - *Curva L en la ventana*: barre con la misma textura (D23) que el ajuste; antes usaba
    siempre D23 = 2 y recomendaba el α de otro modelo (FB-22).
  - *CLI*: `--free sharp_int2` solo afecta a los nítidos sextete, no al doblete ni al
    singlete (FB-23). `--reverse-velocity` conserva `--norm-percentile`; antes pasaba al
    percentil 90 (FB-24).
  - *RMS del resultado*: con máscara, el de los canales usados, el mismo que el informe
    (FB-25).
  - *Informe tras cambiar la máscara*: usa la máscara con la que se hizo el ajuste, que se
    guarda con el resultado (también en la sesión). Antes, el mismo ajuste exportado dos
    veces daba dos χ² (FB-26).

- **Arreglos de la revisión externa de la 6.2.0 (f51ec6b, FB-01 a FB-14).** Test por
  incidencia en `tests/test_revision_f51ec6b.py`.
  - *Espectros con eje propio* (`.fld`, columnas velocidad–intensidad): una sola
    función, `core.fit_engine.restrict_to_own_axis`, deja el ajuste igual en la
    ventana, la serie y sin ventana: sin Vmax, centro, plegado ni forma de onda, y sin
    Poisson si no son cuentas.
    - Con la forma de onda «seno» se ajustaba sobre otro eje (BHF 31 T en vez de 26,4;
      también en la ventana) (FB-02).
    - Sin ventana, Poisson con «fold» dividía la varianza por dos (FB-07), una
      transmisión con Poisson ignoraba la σ de la columna (FB-08) y la serie ajustaba la
      Vmax de un eje ya dado (FB-06).
  - *La Vmax de un `.fld` ya no pasa al siguiente fichero de cuentas* en la sesión sin
    ventana y la serie del CLI: se devuelve la calibración anterior, como en la ventana
    (FB-03).
  - *Trabajo sin guardar con un eje propio*: la ventana no lo veía. Cerraba sin preguntar y
    no hacía copia de recuperación (FB-04).
  - *Sesiones con eje propio*: guardan velocidad, intensidad, σ y tipo, y se reabren sin
    el fichero original con los mismos pares, sin doblarlos (512 puntos, no 256). Vale
    también para el JSON del CLI, que ahora guarda también la σ y el tipo (FB-05).
  - *CLI*: `--series`, `--table` y `--export-job` ya no pueden pisar la plantilla, un
    espectro ni otra salida; antes se sobrescribían con código 0 (FB-09).
  - *Bootstrap*: las réplicas se generan con el perfil del ajuste (Voigt), no con el
    global. `core.fit_engine.model_for_state` (FB-10).
  - *Perfil de verosimilitud y bootstrap*: conservan la integración por canal; antes, con
    «Integración por canal» > 1, el óptimo no daba Δχ² = 0 (FB-11).
  - *Áreas relativas* sin ventana (servidor, CLI, serie): se calculan con el convenio de
    intensidades del modelo. Con «area», dos dobletes de igual área salían 60/40 (FB-01).
  - *Metadatos de la serie*: con una alternativa sin grupo capturado, p. ej.
    `(?P<v>\d+)K|RT` con «muestra_RT», la serie se paraba. Ahora se toma el texto de la
    coincidencia («RT») (FB-12).
  - *Seguimiento de adc768b*:
    - FB-03 con un equipo sin calibración aplicable: tras un `.fld` se quedaba su
      Vmax (9,30 en vez de 10) y la serie daba «ok». Ahora vuelve la Vmax de antes
      aunque haya equipo. Si el equipo tiene una calibración aplicable, manda ella;
      si no, sigue el aviso.
    - FB-05 al reajustar una sesión con eje propio en la ventana: «Ajustar» pedía
      fijar el BHF por la casilla «Ajustar Vmax», que no interviene con eje propio.
      Ahora la condición solo aplica a cuentas por canal. Además, el eje restaurado
      sin el original se reconoce, y las casillas de Vmax y centro quedan desmarcadas
      e inactivas; lo guardado vuelve con unas cuentas posteriores.
  - *Grados de libertad*: el control previo cuenta también los globales que se ajustan
    (σ de Voigt, Vmax, centro), y sin grados de libertad no se inventa un χ² reducido
    (antes se forzaba dof = 1). Con máscara, 6 canales para 6 parámetros daban
    χ²ᵣ = 0,68 y «éxito»; ahora el ajuste se rechaza (FB-13).
  - *Perfil con un solo parámetro libre*: al fijarlo no queda nada que ajustar y el
    coste salía infinito en toda la rejilla. Ahora es el χ² del modelo fijado y los
    intervalos coinciden con el cálculo analítico (FB-14).

- **La fecha de medida se lee también del nombre del fichero.** Sin fecha dentro
  (los `.ws5` no la guardan), la regla «por fecha» usaba la de modificación del
  fichero, y una copia o una descarga la ponen a hoy: se elegía la última
  calibración. Ahora, antes de esa, se prueba el nombre «letras + DDMMAA» del
  laboratorio (`Ta031224` → 03-12-2024; con el orden de fechas del equipo). La
  ventana «Abrir con equipo», la etiqueta de calibración, *Importar…* y el CLI dicen
  de dónde salió. `core.spectrum_import.date_from_filename`.

- **El punto de plegado detectado ya no sale de la ventana del control.** El refinado
  (segundo ciclo, como NORMOS) podía salirse del rango N/2 ± margen: el control lo
  recortaba, así que los datos se doblaban en un punto (276.99) y el panel y la sesión
  guardaban otro (276.0); al recargar la sesión los datos cambiaban y el ajuste no se
  reproducía. Pasaba en 1 de 957 espectros de la web del laboratorio (un `.ws5`).

- **«Abrir con equipo»: desplegables legibles sin equipo elegido.** Los dos desplegables
  tienen una altura mínima explícita (en algún escritorio se veían como una línea fina
  mientras no había equipo) y el de calibración, vacío, dice «— primero elige un
  equipo —». La ventana se ajusta al cambiar de equipo.

- **Datos procesados: Vmax y punto de plegado desactivados.** Con un fichero que trae su
  propio eje de velocidad, además de forma de onda, plegado y sentido, se desactivan la
  Vmax, el punto de plegado, «Ajustar Vmax» y «Ajustar punto de plegado» (el globo lo
  explica). Las dos casillas se desmarcan para que el ajuste no las use, y vuelven como
  estaban al abrir unas cuentas, sin fijar BHF ni repetir el aviso de «Ajustar Vmax».

- **Regiones del ⁵⁷Fe revisadas** (reglas del autoajuste): bajo espín desde δ = −0.30
  (el nitroprusiato sódico, −0.26, quedaba fuera); Fe⁴⁺–Fe⁶⁺ admite sextetes hasta 35 T
  (SrFeO₃, CaFeO₃ ordenados); techo de Fe³⁺ en δ = 0.65, para que no quede un hueco
  entre 0.60 y 0.70 donde un doblete no cabía en ninguna región; B de Fe²⁺ hasta 40 T
  (antes 46) y del Fe metálico hasta 39 T (antes 37). Siguen siendo orientativas.

- **Manuales y ayuda al día con los menús nuevos** (esquema de la 6.2, paso 5): los
  manuales en español e inglés usan las rutas nuevas (*Archivo › Exportar*,
  *Modelo › Autoajuste*, *Modelo › Ligaduras*, *Ajuste › Máscara*, *Vista › Gráfico/Paneles*,
  *Archivo › Preferencias…*) y tienen apartados nuevos: Preferencias y
  exportar/importar configuración, la barra de herramientas, «Añadir, borrar y trabajar
  sin componentes», cambiar el orden, «Reglas del autoajuste» y la biblioteca como
  tabla. La ayuda integrada (F1, 8 idiomas) cambia unas 250 rutas, sacadas del propio
  programa en cada idioma, y añade Preferencias, Quitar calibración, Añadir
  componente, Ordenar por área, Borrar todas, Avanzado… (reglas) y la barra.

- **Barra de herramientas sin «Importar»** (decisión sobre el esquema de menús):
  «Abrir» ya reconoce casi todos los formatos; *Archivo › Importar…* (Ctrl+I) sigue
  igual. Quedan como estaban el menú *Modelo* con submenús, todas las exportaciones en
  *Archivo › Exportar* y la barra visible por defecto.

- **Reglas del autoajuste** (esquema de la 6.2, paso 4): *Preferencias › Autoajuste*,
  también desde *Modelo › Autoajuste › Avanzado…*. **Por defecto no hay ninguna regla y
  el autoajuste es exactamente el de siempre** (también en OMBD).
  - Tipos que puede proponer (singlete, doblete, sextete), dobletes simétricos y
    sextetes con las tres anchuras iguales (Γ₂, I₂ o Γ₃ fijos a 1 en el panel).
  - Regiones físicas por estado de oxidación (δ vs α-Fe, |ΔE_Q| o 2ε, B), editables y
    por isótopo; solo el ⁵⁷Fe trae valores por defecto, orientativos y anchos (Greenwood
    y Gibb; Gütlich, Bill y Trautwein; Dyar et al.). Con temperatura de medida, δ se
    corrige por el Doppler de segundo orden. Componente fuera de toda región: no
    comprobar, **avisar y penalizar** (+10 al BIC) o descartar la propuesta.
  - Valen para *Autoajustar desde mínimos* y *Autoajustar el residuo*; nunca para el
    ajuste manual. El informe del autoajuste dice qué reglas usó, qué propuestas
    descartó y por qué; si ninguna las cumple, no se cambia nada.
  - Núcleo: `core/autofit_rules.py`; `evaluate_detection(..., rules=RuleContext(...))`.
    Se guardan en la configuración (y entran en exportar/importar configuración).
  Tests en `test_autofit_rules.py`.

- **Trabajar sin componentes y «Borrar todas las componentes»** (esquema de la 6.2,
  paso 3). El modelo puede quedarse sin componentes: se ajusta solo la línea base, y
  se ven y exportan los datos, la figura, los informes y la sesión sin un ajuste
  inventado. Al abrir un espectro se sigue conservando el modelo que había (para
  seguir con un ajuste parecido sin montarlo otra vez); quien no lo quiera lo borra.
  - El «×» de la última componente ya no está apagado.
  - *Modelo › Borrar todas las componentes…*: pide confirmación, dice qué ligaduras se
    pierden y descarta el resultado (`core.component_edit.clear_components`).
    *Modelo › Recuperar componentes borradas* lo repone tal cual (valores, fijos,
    cotas, tipos y ligaduras); la copia se olvida al cargar otra sesión.
  - Con el área vacía, un rótulo dice cómo añadir componentes.
  - **Formatos que necesitan algo que no está definido no se escriben**: el `.JOB` de
    NORMOS exige al menos un subespectro (`NSUB ≥ 1`), así que sin componentes no se
    exporta y se explica por qué.
  Tests en `test_component_order.py`.

- **Arreglo: la ventana de diagnóstico abierta ya no falla al terminar otro ajuste**
  (`NameError` en `_refresh_toolbar_diagnostics`, introducido con el semáforo de la
  barra; `main` no lo tiene). Test en `test_menus_toolbar.py`.

- **Añadir componente de un tipo y reordenar** (esquema de la 6.2, paso 3).
  *Modelo › Añadir componente ▸* (y «Añadir ▾» en la barra): sextete, doblete,
  singlete y, en «Más tipos», relajación, Blume–Tjon y tamaños de Néel; la componente
  nueva entra con los valores por defecto de su tipo en la siguiente casilla libre (en
  un espectro recién abierto sustituye la de por defecto sin tocar, como al dibujar).
  «Dibujar en el espectro ▸» dibuja con el ratón **sin abrir el editor de mínimos**
  (termina al crearla o con «Esc»). Flechas ↑ ↓ en la cabecera de cada componente y
  *Modelo › Ordenar por área*: `core.component_edit.reorder_components` renumera
  valores, fijos, cotas, tipo, modos, color y ligaduras (ninguna se pierde); el modelo
  no cambia, pero el resultado del último ajuste iba por número y se descarta (se dice
  en la barra de estado). El contador de componentes sigue funcionando como antes.
  `gui/component_order.py`; tests en `test_component_order.py`.

- **Biblioteca de compuestos como tabla** (*Exportar como tabla…* en la ventana de
  la biblioteca): CSV (una fila por sitio, columnas fijas en inglés con el error de
  cada parámetro al lado; UTF-8 con BOM para Excel) o Markdown (una sección por
  compuesto con δ, ΔE_Q, B, Γ y área con sus errores, condiciones y referencia).
  Solo para leer o analizar; para compartirla e importarla sigue *Exportar…* (JSON).
  `core.compound_library.export_compounds_csv` / `export_compounds_markdown`.

- **Exportar e importar la configuración** (botones de *Preferencias*). Un `.zip`
  con índice en el que se eligen las partes: preferencias, límites de parámetros,
  equipos con sus calibraciones y biblioteca de compuestos. Las preferencias salen por
  **lista blanca** (`core.config_bundle.PREFERENCE_KEYS`): nunca credenciales,
  recientes, última carpeta, geometría, historial, dirección de Ollama ni nada de la
  sesión abierta. Al importar se ve qué trae (tabla de preferencias distintas, cuántos
  límites cambian) y se marca qué aplicar; equipos y compuestos pasan por sus
  importaciones de siempre (solo añaden y preguntan en los choques). Los convenios
  importados valen para los análisis nuevos; el abierto conserva los suyos.
  `core/config_bundle.py`, `gui/config_transfer.py`; tests en `test_config_bundle.py`
  y `test_preferences.py`.

- **Ventana de Preferencias** (*Archivo › Preferencias…*, Ctrl+,; en macOS, en el
  menú de la aplicación). Esquema de la 6.2, paso 2: reúne la configuración que dura
  entre sesiones, que estaba repartida en cinco menús. Pestañas: *General* (idioma,
  preguntar equipo al abrir, canal y opciones de actualización), *Apariencia* (tema
  visual, tema de color, estilo de gráficos, barra de herramientas, disposición),
  *Ajuste* (las tablas de límites de parámetros) y *Atajos* (el editor de siempre).
  Lo propio de cada análisis (opciones del ajuste, convenios, máscara, ligaduras) se
  queda en su menú porque va con la sesión. Al aceptar o aplicar se llama a los mismos
  métodos que usaban los menús y **solo se aplica lo que ha cambiado** (abrir y
  aceptar no congela los límites por defecto en `param_limits.json`). Durante una
  versión, los menús antiguos dejan un acceso «… → Preferencias…» que abre la pestaña
  (`_prefs_redirect`); tema, color e idioma salen de *Vista*. `gui/preferences_dialog.py`;
  `ParamLimitsEditor` y `_build_shortcuts_editor(standalone=False)` para reutilizar
  las tablas. Tests en `test_preferences.py`.

- **Ayuda › Manual en el idioma de la interfaz.** En español abre ya el manual
  en español (`docs/manual/main.pdf`), que existía pero nunca se abría; el resto de
  idiomas sigue abriendo el inglés, y así lo dice su rótulo. `gui.help.manual_location`.

- **Menús ordenados y barra de herramientas** (esquema de la 6.2, paso 1:
  solo se mueve lo que ya existe). Los ocho menús de arriba no cambian; dentro,
  submenús declarados en `MENU_LAYOUT`: *Archivo › Exportar* reúne todas las
  exportaciones (salen de *Resultados*), *Modelo › Autoajuste* y *Ligaduras*,
  *Ajuste › Estrategia* (sincronizada con el desplegable del panel) y
  *Máscara*, *Resultados › Errores*, *Vista › Gráfico* y *Paneles*. Barra
  nueva bajo los menús (`TOOLBAR_LAYOUT`, *Vista › Barra de herramientas*, se
  guarda): Cargar, Importar, Guardar · Ajustar, Deshacer · Autoajuste ▾,
  Mínimos · Máscara · Diagnóstico con el semáforo ✓ ⚠ ✗ del último ajuste,
  Exportar. Son las mismas acciones de los menús. El botón de Ollama sale del
  panel (queda en *Herramientas*). Atajos sin cambios. 8 idiomas.
- **Los tests ya no escriben en la configuración real.** Al terminar la
  batería, pytest cerraba las ventanas que quedaban después de devolver las
  rutas de configuración a las reales, y cada ventana guardaba al cerrarse sus
  preferencias encima de las del usuario.
- **Bajar y volver a subir el número de componentes ya no borra el sitio.**
  Desde la 6.1.0 una componente añadida empieza con los valores por defecto
  de su tipo, y eso alcanzaba también a la que el usuario acababa de ocultar:
  probar un modelo con un sitio menos (2 → 1 → 2) devolvía el segundo sitio
  con B = 33 T y el ajuste caía en otro mínimo (lo enseñó el vídeo «¿es
  fiable?»). Ahora la que se oculta al bajar el número queda aparcada
  (`ComponentPanel.park`) y, al subirlo, recupera tipo, valores y fijos. Los
  valores por defecto quedan para lo que viene de otro modelo: si se carga una
  sesión, se renumeran componentes al borrar o algo escribe en el panel
  oculto, deja de estar aparcada.

### Otros isótopos (antes en la rama `isotopos`)

- **Lo nuevo de la 6.1.0 sigue al isótopo.** Una componente añadida parte
  de los valores de su tipo en el isótopo activo
  (`NEW_COMPONENT_VALUES_BY_ISOTOPE`; en ¹¹⁹Sn δ = 0 respecto al SnO₂,
  Γ = 0.85, doblete con ΔEQ = 0.50 y sextete de 8 T), y los textos de
  *Quitar calibración* y del δ heredado por los datos procesados nombran la
  referencia del isótopo en vez del α-Fe.
- **¹¹⁹Sn en el núcleo.** `core/isotopes.py` registra el ¹¹⁹Sn (datos de
  ENSDF) y el isótopo pasa a ser un dato del modelo (`ModelState.isotope`,
  `FitState.isotope`, gestor `core.constants.isotope`): fija el patrón del
  sextete —y con él el Hamiltoniano completo, la distribución y la
  relajación—, la energía del γ y la masa del Doppler de 2.º orden. También
  fuera del ajuste (áreas, bootstrap, perfil, serie: `uses_model_isotope`).
  CLI `--isotope` y `"isotope"` en `--serve`. La sesión lo guarda solo si no
  es ⁵⁷Fe: nada cambia en lo existente. Aún sin interfaz. Ver
  `docs/otros_isotopos.md`.
- **Cada calibración es de su isótopo.** El equipo (`InstrumentProfile.isotope`)
  dice qué fuente lleva y cada `CalibrationRecord` guarda la suya. La elección
  de calibración, también a mano, solo mira las del isótopo del equipo, y
  `calibration_vmax` no da la Vmax de una calibración de otro: una de α-Fe no
  vale para ¹¹⁹Sn. Sin GUI, el equipo fija el isótopo del modelo; si
  `--isotope` pide otro, se avisa y no se aplica su calibración. Igual en la
  serie. Equipos y calibraciones sin marca son de ⁵⁷Fe.
- **Rangos, detección de mínimos y fases por isótopo.** El ¹¹⁹Sn tiene sus
  cotas, valores de partida y umbrales (`ISOTOPE_SPECS` en `core/params.py`:
  δ −3…6, ΔEQ ±6, Γ 0.85, BHF de pocos teslas…); los límites que el usuario
  cambió son de ⁵⁷Fe y no los pisan. La detección usa las líneas del isótopo
  y encuentra sextetes de 8 T y dobletes de Sn(II) con δ > 3. La anchura de
  la fuente sigue al isótopo si era la natural. Las entradas de la biblioteca
  de compuestos guardan su isótopo y la identificación de fases solo compara
  con las del activo (la base del programa es de ⁵⁷Fe). El `.JOB` de NORMOS
  solo se exporta para ⁵⁷Fe, y se dice. Referencia de δ del Sn: SnO₂.
- **Isótopo en la ventana** (`gui/isotope_ui.py`). Selector en el cuadro
  *Referencia*, con las líneas del isótopo; también lo ponen el equipo al abrir
  sus ficheros y la sesión. Al cambiar, solo se mueven los valores que seguían
  en el defecto del isótopo anterior (lo tocado se respeta) y la barra de
  estado dice qué ha cambiado. Una calibración de otro isótopo no se borra,
  pero no se aplica, y su rótulo lo avisa. δ se rotula respecto al SnO₂ en el
  ¹¹⁹Sn; la calibración guiada y el patrón histórico, solo de ⁵⁷Fe, quedan
  desactivados con su motivo. *Equipos y calibraciones* tiene el isótopo del
  equipo, deja en gris las calibraciones de otro y no admite como calibración
  un espectro de otro isótopo. Al calibrar con SnO₂ se recuerda que fija el
  cero de δ y no la Vmax. Serie, informes, distribución, biblioteca de
  compuestos y modo guiado siguen el isótopo. 8 idiomas. Tests en
  `tests/test_isotope_gui.py`.
- **Primeras fases de referencia de ¹¹⁹Sn y validación.** SnO₂ y seis haluros
  de estaño, con δ respecto al SnO₂ (arXiv:1705.01565, tabla S1), en
  `data_sample/reference/mossbauer_reference_sn119.json`. Validación: las ocho
  transiciones del Hamiltoniano completo coinciden con una diagonalización
  aparte hecha con los momentos nucleares, y un banco sintético recupera los
  parámetros de singletes, dobletes y sextetes sin sesgo y con errores
  correctos.

## v6.1.0 — Modelo con el ratón, biblioteca de compuestos, máscaras y bloques de distribución

- **Quitar la calibración y datos procesados más claros** (petición de un
  usuario). Probadas todas las secuencias de cargas (Cargar, arrastrar,
  recientes, *Importar…*, cuentas en bruto y ficheros con eje propio): todas
  pasan por la misma regla y los datos procesados nunca recibían la
  calibración. Lo que sí se «heredaba»: «Liberar calibración fijada» (solo en
  el clic derecho del fichero) dejaba la Vmax en el espectro abierto y en los
  siguientes. Ahora *Datos › Quitar calibración* (también en ese clic derecho)
  deja el espectro sin calibrar —Vmax por defecto, sin δ(α-Fe)— y las cargas
  siguientes no la recuperan (`on_clear_calibration`). Con un fichero de eje
  propio, la etiqueta dice «Eje del fichero: no se aplica calibración» y de
  qué calibración sale el δ(α-Fe) si se arrastró; forma de onda, plegado y
  sentido se desactivan, con un globo que lo explica. Sin calibración, la
  etiqueta dice «Sin calibrar» (8 idiomas).
- **Una componente añadida empieza con los valores por defecto de su tipo**
  (petición de un usuario). Al subir el número de componentes, la nueva
  aparecía con lo que quedara en su panel oculto (tipo y valores de una sesión
  o un modelo anterior). Ahora parte siempre de lo mismo para su tipo
  (`core.params.new_component_state`): sextete δ = 0.30 mm/s, B = 33 T;
  doblete δ = 0.35 y ΔEQ = 0.70 mm/s (ΔEQ libre); singlete δ = 0.30 mm/s;
  Γ = 0.30 mm/s, sin cotas propias. Si se cambia el tipo antes de tocarla,
  toma los valores del tipo nuevo. Las sesiones, el dibujo, la biblioteca y
  la detección siguen poniendo los suyos. Reordenar componentes, un botón
  «Añadir componente» y trabajar sin componentes quedan para otra versión.
- **Actualizaciones entre betas y versiones finales** (petición de un
  usuario). Revisados todos los saltos (final → beta, beta → beta siguiente,
  beta → final, final → beta de la siguiente) en los dos canales; funcionaban,
  y ahora un test los cubre (`tests/test_updater_channels.py`). Dos cambios:
  quien tiene una beta y nunca eligió canal recibe también la beta siguiente,
  no solo la final (`update_channel`); y con una beta más nueva que lo último
  del canal (la 6.2.0-rc1 con la estable en la 6.1.0) el aviso ya no dice «al
  día»: explica que no se vuelve atrás y que llegará la próxima final
  (`update_offer`, 8 idiomas). Ojo: las rc1 y rc2 de la 6.1.0 se identifican
  como «6.1.0» (la versión exacta entró en la rc3), así que no recibirán la
  6.1.0 final por sí solas; hay que decirlo al anunciarla.
- **El parámetro que queda en su cota se ve en el panel** (petición de un
  usuario). Hasta ahora solo lo decían la línea de estado, el panel de
  información y el diagnóstico. Tras un ajuste discreto, la casilla de cada
  parámetro pegado a una cota lleva borde naranja, su rótulo «⚠» y el globo el
  aviso con qué hacer (`ParamControl.set_bound_hit`,
  `_refresh_bound_marks`). La marca dura mientras el valor sea el ajustado: se
  quita al cambiarlo a mano.
- **Γ2/Γ3 se leen como cocientes** (misma petición: un «6» se leyó como una
  anchura de 6 mm/s). Son anchuras relativas a Γ1: el globo da ahora la anchura
  en mm/s que resulta (Γ1 × cociente) y en *Límites de parámetros* se llaman
  «Γ₂ / Γ₁ (líneas 2,5; cociente)» (8 idiomas).
- **Equipos: el sentido del eje acompaña a su calibración** (aviso de un
  usuario). Una calibración de equipo no guardaba el sentido del eje: al abrir
  después un fichero sin equipo con esa calibración fijada, el espectro se
  quedaba con el sentido que tuviera el panel. Ahora `calibration_info` lleva
  el `reverse_velocity` del equipo, se aplica igual que el de una calibración
  local y la etiqueta de calibración lo dice. Además, *Equipos y
  calibraciones › Aplicar al espectro actual* pone la forma de onda, el
  plegado y el sentido del equipo y vuelve a preparar el espectro; antes solo
  cambiaba la Vmax.
- **Se ve qué calibración da «Según la regla del equipo»** (petición de un
  usuario). En *Abrir con equipo* e *Importar…* aparecen su título (muestra),
  la fecha de validez, Vmax e IS con sus errores, el patrón y las notas, y por
  qué es esa (fecha de medida, la más reciente o elegida a mano), para
  comprobarla antes de aceptar (`calibration_details`, 8 idiomas).
- **Globos de ayuda en el panel de distribución** (aviso del autor). Solo los
  tenían D23 y los límites σ; ahora todos los parámetros (δ, ΔEQ, Γ, malla,
  α, pendientes κ, kernel, fuente polarizada, binomial, Czjzek) y los
  desplegables explican qué son al posar el ratón, y el clic derecho lleva a
  su capítulo, como en las nítidas (`DIST_PARAM_HELP`, 8 idiomas). El globo
  de D23 decía que solo lo usaba el histograma: también Gaussiana y VBF.
- **Las nítidas se dibujan en distribución antes de ajustar** (petición del
  autor). Sin ajuste de distribución solo se veían los datos; ahora, si se
  suman nítidas, cada una se dibuja con los valores de su panel (como la
  simulación del discreto), para colocarlas antes de ajustar
  (`_sharp_preview_render`). Sin modelo total ni residuo: la distribución aún
  no existe. Tras ajustar se sigue dibujando el ajuste. Test en
  `tests/test_qt_app.py`.
- **El panel de distribución ya no se aplasta en pestañas** (aviso del
  autor). Con la simulación debajo del gráfico (diseño «Estándar») el área de
  componentes va en pestañas con la altura del hueco, y el panel de
  distribución, mucho más alto que el de una componente, se comprimía hasta
  montar unas filas sobre otras (Kernel, fuente polarizada). Ahora va dentro
  de un área con barra de desplazamiento (`_dist_scroll`) y conserva su
  altura mínima; el área pide la altura entera del panel, así que la pestaña
  ocupa el sitio libre y solo se desplaza si no cabe. Además, en «Tres
  columnas» y «Análisis» se apilaba sin caber: la decisión entre apilar y
  pestañas estimaba la distribución en 340 px (mide ~740); ahora usa su
  altura real y se recalcula al cambiar la forma (VBF, 2D…). *Abrir con
  equipo*: los desplegables de equipo y calibración
  ocupan el ancho (mín. 360 px) en vez de cortar los nombres.
- **Editar los sitios de una entrada de la biblioteca; errores de la
  calibración en su rótulo** (comentarios del autor). Al editar una entrada de
  varios sitios, estos se ven en una tabla (`SitesTable`: nombre, tipo, % de
  área, δ, ΔEQ, B, Γ) en vez de una línea de texto por sitio que no cabía, y se
  pueden corregir (el tipo no; un parámetro que el sitio no tiene, tampoco).
  Un aviso recuerda que los sitios suelen venir de un ajuste, y el error de
  un valor cambiado se quita. Al guardar varias componentes la tabla solo se
  ve. El rótulo de la calibración (panel del fichero) da Vmax e IS con su
  error si la calibración lo guarda (ajuste del α-Fe, equipo o web); antes
  solo se veía en el gestor de equipos. Tests en `tests/test_qt_fold_modes.py`.
- **Preguntar equipo y calibración al abrir** (petición de usuarios). Con
  algún equipo dado de alta, *Cargar*, arrastrar y recientes abren antes
  «Abrir con equipo» (`gui/open_instrument_dialog.py`): propone el que
  reconoce el fichero en exclusiva (los que lo reconocen, primero y con ✓),
  la calibración según su regla (o cualquiera de la lista) y enseña forma de
  onda, plegado y sentido que se aplicarán; «sin equipo» abre con la
  calibración fijada y su sentido. Cancelar no abre. Casilla en la ventana y
  en *Datos › Preguntar equipo y calibración al abrir* (preferencia
  `ask_instrument_on_open`, activa por defecto). Al abrir un fichero desde la
  serie no se pregunta (ya trae su calibración), ni con la calibración
  guiada abierta (se está midiendo la calibración, no eligiéndola) ni en el
  modo guiado (la calibración se elige en su paso 1); ahí se abre como antes:
  con el equipo que lo reconoce en exclusiva o, si no, con la calibración
  fijada (aviso del autor). Antes el equipo se aplicaba
  sin preguntar y, si lo reconocían varios o ninguno, se abría sin equipo.
  En los tests, un fixture acepta lo propuesto (el comportamiento anterior).
  Ayuda (8 idiomas), manuales. Tests en `tests/test_open_instrument_dialog.py`.
- **Calibración guiada con α-Fe** (petición de usuarios; completa la
  calibración por equipos de la 6.1.0). *Datos › Calibración guiada (α-Fe)…*,
  y botón en el paso «Calibración» del modo guiado: pestaña en la columna
  izquierda (`gui/calibration_guide.py`; las pestañas extra se generalizan en
  `GuidedModeMixin._set_left_tab`). Pasos, cada uno a la vista en los paneles
  de siempre: (1) espectro y equipo reconocido; δ se muestra respecto a la
  fuente mientras dura y se restaura al cerrar; (2) comprobar el sextete
  (`core.alpha_fe_calibration.check_alpha_fe`: seis mínimos refinados con
  parábola, tres parejas con el mismo centro y razones de separación del
  patrón activo a 33.0 T) y proponer la Vmax nominal enseñando la cuenta;
  aviso si se aleja más de un 15 % de la actual; (3) primer ajuste con B =
  33.0 T, ΔEQ = 0, 3:2:1 y anchuras iguales fijos; (4) liberar intensidades y
  anchuras; (5) ajustar Vmax con B fijo; (6) guardar en el equipo reconocido
  (`CalibrationEntryDialog` + `add_calibration`, y se aplica) o solo en la
  sesión. Los ficheros con eje propio no se pueden usar. Con
  `data_sample/calibration.adt` y la Vmax desajustada a 11.5: nominal 12.018,
  final 12.008 ± 0.002, χ²ᵣ 1.74. Ayuda (8 idiomas), notas de la versión.
  Tests en `tests/test_alpha_fe_calibration.py`.
- **Editar entradas de la biblioteca y calibraciones; medio «otro» escrito;
  sin «disolución»** (comentarios de usuarios). *Editar entrada…* (o doble
  clic) corrige valores y condiciones de una entrada (`CompoundLibrary.update_entry`;
  en las de tipos de relajación, solo las condiciones; la
  σ de un valor cambiado a mano se descarta). *Editar calibración…* (o doble
  clic) corrige fecha, Vmax, patrón, IS, muestra y notas conservando su copia
  del espectro (`InstrumentLibrary.update_calibration`). El medio «otro» abre
  un campo para escribirlo (`CompoundEntry.medium_other`). Se quita
  «disolución»: en un líquido la fracción sin retroceso es prácticamente nula
  (se mide congelada); las entradas antiguas con ella, o con un medio
  desconocido, se leen como «otro» con ese texto. Ayuda (8 idiomas) y manuales.
  Tests en `tests/test_qt_fold_modes.py`.
- **Globo de ayuda de «I rel» y Γ del doblete** (pregunta de usuarios sobre
  dobletes asimétricos y WMOSS). En el doblete, I rel y Γ L1/Γ L2 mostraban
  el globo del sextete (líneas 1,6 / 2,5 / 3,4). Ahora tienen texto propio, e
  I rel dice si es razón de alturas o de áreas según *Razones de intensidad*:
  por profundidad, la razón de áreas es I rel × Γ L2/Γ₁, así que I rel = 1 no
  da áreas iguales; para el modelo de WMOSS (áreas iguales, anchuras
  distintas) indica la ruta del menú. En el sextete se añade de qué razón se
  trata. Cambia al cambiar el convenio; nombres de menú tomados de sus claves.
  Test en `tests/test_qt_fold_modes.py`.
- **Modelos de WMOSS y WinNormos: el resultado ya no depende del orden**
  (aviso de usuarios: «a veces falta algo»). Importados antes de abrir el
  espectro, al abrirlo con *Cargar*, arrastrando, desde recientes o con
  *Importar…* se volvía a los convenios de Fitbauer (intensidades por
  profundidad, relajación Blume), y en WMOSS las áreas relativas se habían
  repartido sobre 0.1 mm/s (profundidades 4-5 veces menores). Ahora la
  importación queda pendiente y se repite al abrir el espectro, con sus
  avisos; el mensaje lo dice. Test en `tests/test_otros_programas.py`.
- **«Dibujar» funciona aunque estén activos la mano o el zoom de la barra**
  (aviso de usuarios). Con *desplazar* o *zoom* de la barra del gráfico
  activos, «Dibujar», «Mover» y *Marcar máscara* ignoraban el ratón sin
  avisar, y arrastrar movía el espectro. Ahora se excluyen: activar uno
  apaga el otro. Test en `tests/test_qt_fold_modes.py`.
- **Exportar y guardar se proponen junto a los datos** (aviso de usuarios).
  Antes se proponía la carpeta de la última exportación, aunque fuera de otro
  espectro. Ahora informes, figuras, sesiones, *Exportar todo…* y *como la
  última vez* se proponen en la carpeta del espectro cargado (en la serie, la
  de su primer fichero), o en la que se eligió antes para ese mismo espectro
  durante la sesión. Equipos y compuestos siguen en la última carpeta.
  `gui/file_dialogs.py` (`save_dir`, `export_data_path()` de cada ventana);
  test en `tests/test_file_dialogs.py`.
- **Versión exacta y commit en Acerca de** (aviso de usuarios: la 6.1.0-rc2
  decía 6.1.0). Las copias publicadas (ejecutables y ZIP del código) llevan
  `_build_info.json` con el tag, el commit y su fecha, que escriben los
  workflows; desde un clon de git se miran el repositorio y sus cambios
  locales (`core/build_info.py`). Se ven en Acerca de, el título, la cabecera,
  la pantalla de inicio y los informes. Python no se compila, así que se da
  el commit en lugar de un número de build. Además, una candidata instalada ya
  se reconoce como tal y la búsqueda de actualizaciones le ofrece la versión
  final, que antes daba por instalada. Test en `tests/test_build_info.py`.
- **Color de componente: desmarcar «Automático (paleta)» funciona** (aviso de
  usuarios). Desmarcarla volvía a poner el color de la paleta, así que la
  casilla reaparecía marcada y el espectro seguía con la paleta. Ahora abre el
  selector de color, que parte del último color elegido; si se cancela, sigue
  la paleta. Test en `tests/test_qt_fold_modes.py`.
- **Distribución: el gráfico ya no enseña nítidas que se han quitado.** Al
  bajar el número de componentes (o desactivar una) en modo distribución con
  nítidos, seguía dibujado el último ajuste con la componente quitada hasta
  volver a ajustar. Ahora se ven solo los datos hasta el próximo ajuste. Test
  en `tests/test_qt_fold_modes.py`.
- **Lista de anuncios: dirección y enlace correctos.** La lista es
  `fitbauer-l@uam.es`; Ayuda › Lista de anuncios, los README y las notas de la
  versión enlazaban `…/sympa/info/fitbauer`, que no existe (Sympa abría su
  portada), y daban la dirección `fitbauer@uam.es`.
- **Nítidos junto a un histograma con D23 ≠ 2 (CLI).** Un nítido sin razón de
  líneas propia heredaba la D23 de los sextetes de la distribución: un
  doblete se ajustaba con las dos líneas desiguales y el resumen decía 1:1, así
  que lo informado no reproducía la curva (hasta un 11 % de la profundidad en
  OMBD8-000037, 000217 y 000573). Ahora es 1:1 (3:2:1 en un sextete) salvo que
  se dé o se refine la suya, como ya hacía VBF. La ventana no tenía el
  problema: pasa siempre la razón de cada componente. `data_convention`
  documenta además las unidades de `area_mm_s`. Test en
  `tests/test_distribution_advanced.py`.
- **Cargar una sesión ya no depende de cómo estuviera la ventana** (aviso de
  usuarios: «carga algunos parámetros, pero no todos»). Comparando control a
  control sesiones al azar cargadas en ventanas en otro estado salieron cinco
  fallos: σ de Voigt quedaba fija al pasar de Lorentziana a Voigt; «Ajustar
  Vmax» volvía a fijar el BHF que se había liberado (y sacaba su aviso); con
  nítidos junto a una distribución se reactivaban las componentes
  desactivadas; «Fuente polarizada» seguía marcada y mandaba sobre el kernel
  guardado; y los valores de calibración y de distribución fuera del rango
  del control se recortaban. Test en `tests/test_qt_app.py`.
- **Importar… no se atasca con el equipo anterior.** Proponía el equipo del
  espectro anterior y, si su forma de leer no valía para el fichero nuevo,
  quedaba «No se puede leer» con OK desactivado. Ahora pasa a detección
  automática y lo dice; un equipo reconocido o elegido a mano se respeta. Un
  fallo inesperado al abrir la ventana también se muestra. Test en
  `tests/test_qt_fold_modes.py`.
- **Punto de doblado: consejo corregido.** La ayuda, los manuales y el
  diagnóstico decían que un centro mal puesto deja un residuo antisimétrico e
  imita cambios de δ, y proponían ajustarlo. Al doblar, las dos mitades se
  desplazan en sentidos opuestos: las líneas se ensanchan de forma casi
  simétrica y δ apenas cambia, así que el ajuste confunde el centro con Γ.
  Ahora se recomienda la búsqueda automática (en dobletes simulados, entre 2
  y 20 veces más precisa) y dejar «Ajustar punto de doblado» sin marcar,
  como viene por defecto, salvo con onda senoidal o dos ramas sin doblar. La
  casilla lo explica al pasar el ratón. El cálculo no cambia. Test en
  `tests/test_folding_interp.py`.

- **VBF y Gaussiana 1D: gaussianas y globales ajustados juntos.** Con
  globales libres, el bucle externo reajusta las gaussianas desde el mismo
  arranque en cada punto; si caen en otra disposición, el χ² salta y el bucle
  se paraba donde estaba. En OMBD8-000613, un δ de arranque distinto en
  2·10⁻¹⁵ daba χ²ᵣ 1,3 o 9,8. Ahora, tras el bucle, gaussianas y globales se
  ajustan en un solo `least_squares` (`free_globals` en
  `fit_vbf_hyperfine_distribution`, kernel rehecho con cada juego) desde tres
  arranques (lo del bucle y N gaussianas en los cuantiles de su P, anchas y
  estrechas; `vbf_joint_starts`); si mejora, se repite el bucle desde ahí con
  las gaussianas arrancando de esa solución (`initial_components`), para que
  covarianzas y σ de momentos salgan como siempre (`vbf_joint_polish`). 613:
  χ²ᵣ 0,98 desde cualquier arranque; 561: 57 → 50. CLI y ventana;
  `vbf_joint` en el resumen y en `global_values`. Solo con globales del
  bloque principal. El conjunto solo se acepta si baja el χ² más de un 0,1 %
  (`VBF_JOINT_MIN_GAIN`) y tiene un tope de 50 evaluaciones por parámetro
  (`VBF_JOINT_NFEV_PER_PARAM`): sin él, un arranque con una gaussiana pegada
  al borde de la malla se arrastraba 6 min. En 46 casos VBF del piloto 0.8:
  5 mejoran, 1 empeora (000499, sin conjunto: tiene nítidos) y el tiempo
  total baja de 1818 a 1180 s. El arranque del conjunto lleva también el fondo y la
  pendiente del bucle (sin ellos arrancaba con el fondo del percentil y podía
  acabar peor que el bucle), y los arranques por cuantiles se prueban
  primero solo con las gaussianas: el conjunto solo se lanza desde el que
  mejore. En un piloto de OMBD en paralelo el tiempo del VBF se duplicaba
  (OMBD8-000607 vbf3: 4,5 → 35 s); ahora vuelve a 4,4 s.
- **σ del δ y del Γ libres de cada bloque en la ventana** (salían sin error).

- **Bloques de distribución y barrido del δ de arranque en la ventana.** El
  panel de distribución tiene la tabla «Bloques adicionales» (otra P de la
  misma variable con su δ, Γ, malla y nº de gaussianas; δ y Γ refinables) para
  Histograma, Gaussiana y VBF 1D, y la casilla «Barrer δ de arranque»
  (marcada por defecto, actúa con δ libre). El gráfico dibuja el subespectro
  de cada bloque; la ventana de la distribución, cada P; el panel de
  resultados, su δ, Γ, media y anchura con σ y su % de área. Todo se guarda en
  la sesión. Textos y ayuda en los 8 idiomas.
- **El barrido de δ nunca empeora el ajuste.** Si elige otro δ, se refina
  también desde el dado y queda el de menor χ² (`refine_from_best_start`, CLI
  y ventana; `delta_scan.kept` en el resumen).
- **CLI: con `--alpha auto` y globales libres, α se elige con los globales ya
  refinados** y, si cambia, se refina otra vez. Antes se elegía con los del
  arranque, que el refinado descarta: en el piloto 0.8 de OMBD el mismo ajuste
  final salía con α distinto según el δ de arranque (000638, 000172, 000115,
  000616 subían de χ² al activar el barrido). `alpha_selection.chosen_at` y
  `alpha_at_start` lo dicen.

- **Barrido del δ de arranque en la CLI de distribuciones (por defecto con
  `--free delta`).** El refinado de los
  globales es local: en el caso OMBD8-000201 (P(BHF) + sextete nítido), con
  δ de arranque 0,77 se quedaba en un mínimo con δ = 1,34 y D23 en su cota
  (χ²ᵣ 15,5); el bueno está en δ ≈ 0,02 (χ²ᵣ 0,92). La opción ajusta P en una
  rejilla de δ antes de elegir α y de refinar, y sigue desde el de menor χ²;
  la tabla va al resumen (`delta_scan`). Va por defecto cuando δ es libre
  (δ₀ ± 1 mm/s, 21 puntos; `--no-delta-scan` lo quita); `--delta-scan
  LO,HI,N` fija otra rejilla. Con δ fijo nada cambia.

- **La CLI de distribuciones ajusta varios bloques y nítidos que no son
  sextetes, y da la σ de ⟨x⟩ y de la anchura** (propuestas d y e de OMBD para
  la 0.8). `--block clave=valor,…` añade otra distribución de la misma
  variable con sus propios δ, ΔEQ/BHF, Γ y malla (p. ej. Fe³⁺ y Fe²⁺ en
  P(ΔEQ)); en el núcleo, `extra_blocks` del histograma (penalizador por
  bloques, α común) y del VBF/gaussiana (una gaussiana por bloque, o `n`), con
  sus globales refinables (`--free block_delta…`). `--sharp-doublet` y
  `--sharp-singlet` añaden nítidos paramagnéticos (antes solo sextetes; el
  refinado ya no intenta mover su BHF). El resumen trae `blocks` (nodos,
  momentos, δ, Γ) y `moments` (media y desviación con σ: réplicas Monte Carlo
  en el histograma, `--moment-replicas`; covarianza en las formas
  paramétricas; más el efecto de los globales refinados). La combinación con
  los globales pasa de la GUI al núcleo
  (`distribution_global_covariance`), que comparten las dos. Cada bloque
  adicional trae también la σ de su media y su desviación (réplicas por
  bloque, covarianza de sus gaussianas y sus filas de `dm_dx`) y su P en
  `*_distribution_block<i>.dat`.

- **La CLI de distribuciones declara su estadística, su malla y su convenio
  de canal** (propuestas de OMBD para la 0.8). El `*_summary.json` añade
  `stats` (χ², ν, χ²ᵣ, AIC y BIC como `batch_fit_result.stats` del discreto,
  con k = grados de libertad efectivos + globales refinados), `grid` (regla,
  límites, número y anchura de bin y nodos; en 2D, uno por eje) y
  `data_convention` (qué es cada columna de `*_spectrum.dat`, la σ con su
  fórmula y si el modelo va en el centro del canal o promediado). Con eso el
  χ² se recalcula desde los ficheros sin suponer nada (test).

- **Borrar la última componente ya no anuncia renumeraciones falsas.** La
  confirmación decía «la componente 3 pasa a ser la 2» y la barra de estado
  listaba 4→3 … 10→9 (casillas vacías) al borrar la última en uso. Ahora solo
  se cuentan las componentes en uso.

- **Primer paso hacia otros isótopos.** `core/isotopes.py`: objeto `Isotope`
  con los datos nucleares (energía del γ, espines, momentos, anchura natural,
  campo de calibración, referencia de δ) y el ⁵⁷Fe como primer isótopo
  registrado. `core/constants.py` y `core/params.py` toman de ahí sus
  constantes, idénticas bit a bit: los resultados no cambian. El patrón
  «normos» sale de la fórmula Zeeman 1/2 → 3/2 del módulo. Plan completo en
  `docs/otros_isotopos.md`.

- **El ajuste para cuando el χ² deja de mejorar.** Si en 50 iteraciones el χ²
  baja menos de 0,01 en total, el optimizador para (`STALL_ITERATIONS`,
  `STALL_DCHI2` en `core/fit_engine.py`). Pasaba con modelos degenerados (una
  componente sin profundidad): miles de iteraciones a pasos minúsculos. Lo
  dice: `stats.stalled` y un aviso propio en el diagnóstico (no un fallo de
  convergencia). En OMBD 0.7, candidatos de 32–99 s pasan a 3–12 s con
  Δχ² ≤ 0,24; los parámetros bien determinados no cambian.

- **La salida del ajuste da el área con su error.** `batch_fit_result.areas`
  (CLI y `--serve`): por componente, área en mm/s y en %, con los errores
  propagados con la covarianza (como el panel de la ventana); la consola lo
  escribe. Lo pedía OMBD: sin la covarianza fuera no se podía calcular la σ
  del área. `core.batch_fit.component_areas` es la fuente única.

- **Promedio por canal unas 3 veces más rápido.** Con la integración por canal
  (Gauss-Legendre), los puntos de cada canal se evalúan en una sola llamada al
  modelo y los nodos se calculan una vez. Resultado idéntico. Visto con OMBD
  0.7: candidatos degenerados del estrato U agotaban los 120 s.
- **`--strategy explore` explora siempre.** Sobre una plantilla con
  `multistart_n: 0` y `auto_global: false` (la de OMBD, por ejemplo), la
  bandera o la clave `strategy` de `--serve` hacían en silencio un ajuste
  local. Ahora se usan los arranques y la pasada global del programa y se dice
  (`NOTA` en la consola, `notes` en la salida). En OMBD 0.7, casos que se
  quedaban en χ²ᵣ 210–354 llegan a ≈ 1.

- **Máscaras de ajuste, fase B.** La máscara llega a todo:
  - *Distribución*: cada ajuste (Histograma, TV, MaxEnt, 2D, Gaussiana/VBF,
    Binomial, Czjzek, Fija) recibe `fit_mask` (`@accepts_fit_mask`): σ = ∞
    en los canales excluidos, que pesan exactamente 0; el kernel y la curva
    siguen en todos los canales (gráfico y nítidos completos). Probado: da
    lo mismo que ajustar solo los canales usados. El bucle de globales
    (`refine_distribution_globals(fit_mask=)`), la L-curve, la banda MC y la
    bondad (`distribution_goodness`: N y ν sin los excluidos, `n_masked`)
    también. Sin σ de los datos no se puede enmascarar y se dice.
  - *Serie*: la misma máscara para todos los ficheros (la de la plantilla,
    o la de su sesión en distribución), dicha en la plantilla, sombreada en
    cada espectro y con los canales fuera en el resumen de cada fichero.
  - *CLI*: `--mask=LO:HI` (repetible) y `--no-mask`; la salida da canales
    fuera y χ²ᵣ con todos.
  - *Detección de mínimos*: no propone mínimos dentro de la máscara y no la
    cuenta al puntuar propuestas.

- **Máscaras de ajuste** (fase A; petición de usuarios externos).
  *Ajuste › Marcar máscara*: arrastrar sobre el gráfico añade un rango de
  velocidad que el ajuste discreto no usa; clic derecho lo quita; *Quitar
  la máscara* las quita todas. Sombreado en el espectro y residuo atenuado;
  se guarda en la sesión (`model_state.fit_mask`, solo si hay) y se quita
  al abrir otro espectro, avisando. Los canales se QUITAN del residuo
  (χ², ν, χ²ᵣ, AIC y BIC cuentan solo los usados) y se deciden al empezar
  el ajuste aunque Vmax o el centro sean libres. Para que no esconda un mal
  modelo: canales excluidos y χ²ᵣ con todos (`red_chi2_all`) en el mensaje,
  el panel y el informe; avisos si quita > 25 % de canales o tapa una línea
  del modelo; no ajusta si deja menos canales que parámetros. El
  bootstrap y el perfil de verosimilitud la respetan (las réplicas llevan
  la misma máscara). La distribución, la serie y el CLI todavía no la usan
  (fase B), y la distribución y la serie lo dicen. `core/fit_mask.py`.

- **Biblioteca de compuestos, 2ª parte.**
  - *Varios sitios*: «Guardar varias componentes como un compuesto…» (botón
    de biblioteca) guarda una entrada con un sitio por componente (nombre y
    % de área en el modelo). Al cargarla se elige un sitio o todos: el 1 en
    la componente del botón y el resto en las siguientes libres, en tonos
    del color del compuesto; la barra de estado dice dónde fue cada uno. El
    JSON sigue leyendo y escribiendo el formato anterior (`extra_sites` solo
    si hay más de un sitio).
  - *Compartir*: al exportar se apunta quién comparte (`origin`); al
    importar, un diálogo enseña lo nuevo, lo repetido y los choques (misma
    medida —tipos de sitio y condiciones— con otros valores), con lo que
    difiere y la decisión por choque: guardar las dos (por defecto),
    quedarse con la propia o usar la importada. Las entradas importadas
    guardan «procedencia · fecha». `CompoundLibrary.plan_merge` /
    `apply_merge`.
  - *Identificar fases con condiciones*: T y medio de la medida en el
    diálogo. δ de cada referencia se lleva a la T de la medida con el
    Doppler de 2º orden (Debye, θ = 450 K; 80 → 295 K: −0.111 mm/s) y la
    tabla lo dice; las de otro medio se penalizan y se marcan. Los
    compuestos con varios sitios se comparan sitio a sitio.
    `core.phase_id.second_order_doppler` / `temperature_shift`.

- **Mover componentes con tiradores** (editor de mínimos › *Mover*). Cada
  componente activa enseña ▼ en sus líneas y ◆ en δ, de su color. El rombo
  traslada δ; una línea del doblete cambia ΔEQ con la otra quieta; una
  exterior del sextete cambia BHF con la opuesta quieta; una interior,
  ΔEQ. Lo fijo o destino de una ligadura no se coge y se dice por qué; con
  líneas solapadas se coge la más cercana. Vista previa con blitting, Esc
  cancela, y la barra de estado dice qué cambió («ΔEQ 1.000 → 1.500»).
  Solo singlete, doblete y sextete de 1er orden. Cuenta en
  `core.component_drawing.drag_handle`.

- **Dibujar una componente sobre el espectro** (editor de mínimos: tipo +
  *Dibujar*). Singlete: clic en el mínimo. Doblete: arrastrar de una línea
  a la otra (δ = punto medio, ΔEQ = separación). Sextete: arrastrar de la
  línea 1 a la 6 (δ y BHF con el patrón activo), soltar y llevar el puntero
  a una línea interior para el cuadrupolo; clic (derecho: sin cuadrupolo).
  La profundidad sale de la altura del clic (la componente sola pasa por
  ese punto). Mientras se dibuja se ven las líneas, la curva y los valores
  (vista previa con *blitting*); Esc cancela; un ΔEQ dibujado queda libre.
  Va a la siguiente casilla libre, o sustituye a la 1 si es la de por
  defecto sin tocar, y la barra de estado dice lo creado. La cuenta vive en
  `core/component_drawing.py`.

- **Borrar una componente** (petición de usuarios; era el pendiente
  prioritario). Botón «×» junto a *Usar componente N*: la borra y sube las
  siguientes un puesto (la 3 pasa a 2) con valores, fijos, cotas propias,
  tipo, modo de intensidades, tratamiento del cuadrupolo y color; las
  ligaduras se renumeran. Antes pregunta enseñando qué cambia: qué
  componentes se renumeran, qué ligaduras se quitan por usar la borrada y
  que el resultado del último ajuste se descarta. El hueco del final queda
  como una componente nueva. La renumeración vive en
  `core/component_edit.py` (sobre el `model_state`); el volcado de una
  componente en su panel se sacó de la carga de sesión
  (`_apply_component_panel_state`) para usarlo en ambos sitios.

- **Lista de anuncios por correo** (`fitbauer@uam.es`, servidor Sympa de la
  UAM): *Ayuda › Lista de anuncios (correo)…* abre la página de alta
  (`APP_NEWS_URL` en `core/constants.py`); también en *Acerca de*, en la
  ayuda (capítulo del menú Ayuda, 8 idiomas) y en los README.

- **La sesión guarda los resultados del ajuste** (petición de usuarios: «al
  recargar la sesión faltan cosas»). Al guardar (y en el autoguardado) va
  también el último resultado: valores con errores, covarianza, χ²/AIC/BIC,
  diagnóstico y, en distribución, P(x), la curva y los subespectros. Al
  cargar la sesión vuelven sin reajustar —informes, ± y gráfico iguales—,
  solo si los datos son los mismos (huella de los datos doblados); si no, se
  avisa en la barra de estado. Solo se reconstruyen clases de una lista
  cerrada (`gui/result_io.py`). Los usos internos del payload (deshacer,
  historial, plantillas de la serie) no cambian.

- **Exportar todo… y Exportar como la última vez** (petición de usuarios).
  *Archivo › Exportar todo…* (Ctrl+Mayús+E) escribe a la vez lo marcado
  —sesión, datos y ajuste, figura PNG, informes reducido y completo (MD y
  PDF) y distribución— con el mismo nombre base y una terminación fija por
  tipo (`_session.json`, `_fit.dat`, `.png`, `_short_report.md`…). Enseña el
  nombre de cada fichero y cuáles se sobrescriben; lo que no aplica sale
  desactivado con el motivo. Recuerda lo marcado y la carpeta: *Exportar
  como la última vez* (Ctrl+Alt+E) lo repite con el nombre del espectro
  actual tras confirmar la lista. La ventana de serie usa el mismo sistema
  (serie, tabla, informe PDF, figuras y evolución). Cada exportación se
  separó en «escribir» (`_write_*`) y «preguntar dónde», así que el
  contenido es idéntico al de los menús de siempre (`gui/export_all.py`).
- **Nombres de fichero propuestos, siempre con terminación en inglés.** Una
  sola tabla (`gui.export_all.TAILS`) da la terminación de cada tipo, igual
  en todos los idiomas, para *Exportar todo…* y para los menús sueltos, que
  ahora proponen también el nombre: `_session.json`, `_fit.dat`,
  `_report.md`, `_short_report.md` (antes «_resumen», «_kurz»… según el
  idioma), `_distribution.dat`, `_map2D.png` (antes `_mapa2D`),
  `fitbauer_compounds.json`, `fitbauer_instruments_….zip`.

- **Los diálogos de fichero recuerdan la última carpeta.** Abrir, importar,
  guardar sesión, exportar informes, figuras, equipos o la biblioteca, la
  serie…: todos se abren en la carpeta del último fichero abierto o guardado
  (también al cargar un espectro arrastrándolo o desde recientes), con el
  nombre propuesto. Se recuerda entre sesiones (`last_dir` en
  `settings.json`); antes casi todos empezaban en la carpeta del programa.
  Todos pasan por `gui/file_dialogs.py`.

- **Biblioteca de compuestos propia.** Cada componente tiene un botón de
  biblioteca: *Guardar en la biblioteca…* guarda su tipo, todos sus
  parámetros (y errores del ajuste) y las condiciones de medida
  (temperatura, campo aplicado, medio, disolvente, referencia, notas) como
  una entrada de un compuesto; *Cargar de la biblioteca…* pone el tipo, los
  parámetros y el color del compuesto en la componente, opcionalmente fijos.
  Un compuesto admite cualquier número de entradas y un color. δ se guarda
  respecto al α-Fe si la calibración trae su δ (vale entre equipos); si no,
  respecto a la fuente, y se avisa. *Identificar fases* y el modo guiado
  buscan también en la biblioteca (entradas con ★ y sus condiciones).
  *Modelo › Biblioteca de compuestos…*: añadir entradas a mano (tipo, δ,
  ΔEQ, B, Γ y referencia de δ; p. ej. valores de la bibliografía),
  renombrar, color, borrar, exportar e
  importar (`.json`, también arrastrándolo; importar solo añade, sin
  duplicar) y abrir su carpeta. Núcleo en `core/compound_library.py`. Lo
  pidió un grupo usuario; quedan para más adelante los compuestos con varios
  sitios (componentes y razón de áreas juntas) y la búsqueda que pese las
  condiciones de medida.

- **Equipos: exportar, importar y encontrar su carpeta.** En *Datos ›
  Equipos y calibraciones*, *Exportar equipos…* guarda los equipos marcados
  (perfil, calibraciones y copia de cada espectro de calibración) en un
  `.zip`, e *Importar equipos…* lo añade en otro ordenador; también se abre
  con *Archivo › Cargar…* o arrastrándolo a la ventana. Antes de importar se
  ve qué trae (equipos nuevos o existentes, calibraciones nuevas y repetidas);
  solo se añaden calibraciones y un equipo existente conserva su perfil salvo
  que se marque sustituirlo. El ZIP se lee sin seguir rutas (un nombre de
  fichero manipulado no escribe fuera de la carpeta). El botón *Carpeta* abre
  o copia la ruta de la biblioteca de equipos. Núcleo en `core/instruments.py`
  (`export_instruments`, `read_instrument_bundle`,
  `import_instrument_bundle`). Lo pidió un grupo usuario.

- **Distribuciones: α de la máxima entropía con su propia L-curve.** La
  máxima entropía salía peor que Tikhonov (W1 0,25–0,95 en un control
  externo). Banco J (44 casos, 10⁴–10⁷ cuentas): con el α óptimo de cada uno
  la entropía queda solo un 15 % detrás de media; el problema era la
  elección de α. La L-curve medía la curvatura (penalización de Tikhonov) y
  la regla de discrepancia, con un χ²ᵣ que sube muy despacio con α, la
  llevaba 1–2 décadas por encima: W1 ×1,80 del óptimo de media (máx. ×3,2).
  Ahora, con `reg_mode="maxent"`, `lcurve_metrics` usa la distancia
  entrópica a la P uniforme (`entropy_distance`) y `choose_alpha` propone la
  esquina sin discrepancia (regla `corner_entropy`, texto propio en el
  diálogo): ×1,13 (máx. ×1,43). GUI (L-curve α) y CLI (`--alpha auto`,
  `--scan-alpha`). Test en `tests/test_distribution_outer.py`.

- **Distribuciones: D23 también en la Gaussiana y el VBF; el bucle externo
  converge con las formas paramétricas.** (1) La razón de líneas D23 solo
  llegaba al kernel del histograma: la Gaussiana y el VBF seguían en polvo
  (D23 = 2), y en un control texturado la gaussiana quedaba en χ²ᵣ ≈ 13
  frente a 1,2 de otro programa con la razón libre.
  `fit_vbf_hyperfine_distribution` acepta `int2_rel`/`int3_rel`; en la GUI el
  control D23 aparece también con Gaussiana y VBF (y entra en el reparto de
  áreas), y en la CLI `--d13`/`--d23` y `--free d23` valen con `--shape
  gaussiana|vbf`. (2) Al probarlo salió otro fallo: con un ajuste interno no
  lineal (Gaussiana, VBF, Binomial, Czjzek…) el bucle externo derivaba con
  el paso de `least_squares` (~1e-8), por debajo del ruido de la tolerancia
  interna, y se paraba antes del mínimo o agotaba las evaluaciones (VBF con
  D23 = 3,2: salía 2,66). `refine_distribution_globals` acepta `diff_step`, y
  la GUI y la CLI usan `OUTER_DIFF_STEP_PARAMETRIC` = 1e-3 con esas formas;
  afecta también a δ, ΔEQ, Γ y los nítidos refinados con ellas. El
  histograma no cambia. Tests en `tests/test_distribution_outer.py` y
  `tests/test_qt_app.py`.

- **CLI de distribuciones: parámetros del nítido libres uno a uno.**
  `--free sharp` liberaba a la vez δ, ΔEQ, BHF y Γ de cada nítido; en un
  control con la Γ del sitio cristalino publicada (0,283 mm/s) salía
  0,286–0,300, y los demás programas la dejan fija. Ahora también
  `sharp_delta`, `sharp_quad`, `sharp_bhf` y `sharp_gamma` por separado
  (p. ej. `--free sharp_delta,sharp_bhf`); `sharp` sigue siendo los cuatro.
  Test en `tests/test_cli_extended.py`.

- **CLI de distribuciones: espectros sin doblar y CSV de velocidad.** La CLI
  siempre doblaba y recortaba los bordes (`folded_velocity_data`), así que un
  solo barrido sin doblar (como los que publica OMBD) o un CSV de velocidad y
  cuentas no se podían ajustar sin adaptarlos a mano. Ahora `load_spectrum`
  lee con `core.spectrum_import`: un fichero con eje de velocidad propio se
  usa tal cual (σ = √cuentas, o la del fichero), y las cuentas por canal
  admiten `--fold single_sweep|two_branches` y `--reverse-velocity`, por
  `core.spectrum_loading.prepare_spectrum`, como el ajuste normal y la GUI.
  Con `--fold fold` (por defecto) el camino no cambia. Test en
  `tests/test_cli_extended.py`.

- **Distribuciones: α del histograma 2D medido y elegido como en 1D.** En 2D
  no había L-curve en la GUI, `--alpha auto` usaba 10³ fijo y `--scan-alpha`
  daba error, y una sesión nueva arrancaba con α_ΔEQ = 1 (log 0) frente a
  α = 10³. Banco sintético propio (cinco P(BHF, ΔEQ): gaussianas con y sin
  correlación, bimodal, estrecha y ancha; verdad en malla de 0,25 T × 0,01
  mm/s y ajuste en 2 T × 0,1 mm/s; 10⁴–10⁷ cuentas, dos semillas; métrica:
  W1 de las marginales entre la σ verdadera): el α óptimo está entre 10² y
  10⁴·⁵ y baja con las cuentas; `choose_alpha` queda de media un 4,8 % por
  encima del óptimo (máx. +20 %), y α = 10³ fijo, +4,3 % (máx. +42 %). La
  razón α_ΔEQ/α apenas importa (10⁻²–1: < 2 % de media). Cambios: (1)
  `lcurve_metrics` mide en 2D la rugosidad de los dos ejes (antes aplanaba
  los pesos y mezclaba filas). (2) La L-curve de la GUI se abre con el
  histograma 2D: barre α y α_ΔEQ lo sigue con la diferencia de log α del
  panel; «Usar» fija los dos. (3) La CLI barre y elige también en 2D
  (α_ΔEQ = α, o el `--alpha-quad` dado, fijo) y escribe el
  `*_alpha_scan.dat` y `alpha_selection`. (4) log α_ΔEQ por defecto 3 (antes
  0). Tests en `tests/test_distribution_outer.py`,
  `tests/test_cli_extended.py` y `tests/test_qt_app.py`.

- **Avisos: lo que cambia al actualizar (distribuciones e historial).**
  Resumen de los cambios de comportamiento de los apartados de debajo, para
  quien ya tenga sesiones, guiones o resultados hechos con la v6.0.0.
  - *CLI de distribuciones, resultados distintos con los mismos argumentos.*
    (1) Pondera con la σ Poisson de las cuentas dobladas; `--unweighted`
    vuelve al ajuste sin pesos. (2) `--alpha` vale `auto` por defecto (antes
    0,01, casi sin regularizar): barre α en 10⁻²–10⁸ con los valores de
    arranque de los globales (antes de refinarlos) y elige con
    `choose_alpha`; para reproducir un resultado antiguo, `--alpha 0.01
    --unweighted`. (3) `--scan-alpha` barre por defecto 10⁻²–10⁸ (antes
    10⁻⁶–10²), la columna de residuo del `*_alpha_scan.dat` va ponderada con
    σ y `suggested_alpha_lcurve` sale de la misma regla que la GUI.
    (4) El resumen gana `weighted`, `refined_globals`, `alpha_selection`,
    `area_split`, `d13`/`d23` y `channel_sub`; quien lo lea con un guion
    estricto debe admitirlos. (5) Los guiones de banco de `validacion/`
    (series J, L y V) llaman a la CLI: al repetirlos salen otros números
    (ponderación, α automático y barrido nuevo), y los informes de
    `validacion/informe/` reflejan la versión anterior.
  - *α en la GUI.* Una sesión nueva arranca en log α = 3 (antes 0) y los
    atajos Fino/Medio/Suave valen 1/3/5 (antes −5/−2/+1). Las sesiones
    guardadas con Tikhonov o TV conservan su α y su regularización
    (`ALPHA_REF_SCALE` no cambia), pero ese α puede quedar corto: conviene
    repasarlo con la L-curve. La sugerencia de la L-curve puede no ser ya la
    esquina: el diálogo dice si decidió la esquina o la discrepancia.
    *Histograma 2D:* una sesión nueva arranca con α_ΔEQ también en log α = 3
    (antes 0, el eje ΔEQ casi sin regularizar); la L-curve ya lo barre y en
    la CLI `--alpha auto` y `--scan-alpha` también barren en 2D (antes, 10³
    fijo y error).
  - *Máxima entropía.* Con el mismo α regulariza unas 10⁴ veces menos que
    antes: una sesión guardada con `maxent` da otra P al reajustarla, más
    detallada; hay que volver a elegir α con la L-curve. Con globales libres,
    estos se refinan con Tikhonov y solo la P final usa la entropía (la barra
    de estado lo dice; `outer_reg_mode` en el resultado y en el resumen de
    la CLI); su σ y sus correlaciones son las del bucle con Tikhonov.
  - *Nítidos junto a una distribución.* El `int2` de un nítido magnético
    con «Fijo» desmarcado ahora se refina (antes se ignoraba aunque
    estuviera libre): una sesión antigua con int2 libre puede salir con otra
    razón 2-5 y otro reparto de áreas. Para el comportamiento anterior,
    marque «Fijo».
  - *α sugerido con máxima entropía*: la L-curve y la regla cambian; con
    `--alpha auto` (o «Usar L-curve») sale otro α, normalmente menor.
  - *Formas paramétricas con globales libres* (Gaussiana, VBF, Binomial,
    Czjzek…): el bucle externo deriva ahora con un paso mayor y converge
    donde antes se paraba; δ, ΔEQ, Γ y los nítidos refinados pueden salir
    algo distintos (mejor ajustados). El histograma no cambia.
  - *D23 del kernel.* Fija en 2 por defecto y en las sesiones antiguas: sin
    tocarla, nada cambia. Ahora también con Gaussiana y VBF. Si se libera o se cambia, también cambia el área
    de la distribución en el reparto de áreas (×1,2 con D23 = 3,2).
  - *Integración por canal.* Con un valor > 1 en Opciones avanzadas, el
    ajuste de distribuciones (y su L-curve) también integra el kernel: las
    sesiones que ya la tenían activa dan una P algo más estrecha que antes
    con Γ fija. Por defecto sigue en 1. Las curvas de los nítidos del
    gráfico se siguen evaluando en el centro del canal.
  - *Historial de ajustes.* Se guarda en formato compacto; los historiales
    anteriores se leen y se compactan al guardar. Volver a una versión
    anterior con un historial ya compactado no es seguro: sus entradas no
    llevan las cuentas ni los parámetros sin usar, y restaurarlas desde
    ella puede fallar. El límite de ficheros (20) se elige ahora en la
    ventana del historial.
  - *Sobre el análisis externo de las distribuciones.* Dos afirmaciones no
    se sostenían: el `int2` de los paneles nunca llegaba al kernel de la
    distribución en la GUI (solo a los nítidos), y el ajuste discreto no
    promedia con 8 submuestras por defecto (`channel_sub` vale 1).

- **Distribuciones: máxima entropía con la misma escala de α que Tikhonov
  y refinado global que funciona; int2 de los nítidos refinable.**
  (1) El término de entropía se pesaba con α_eff a secas: su curvatura
  (α/Pⱼ) dependía del tamaño de P, es decir de la profundidad de absorción,
  y con el mismo α regularizaba ~10⁴ veces más que Tikhonov (en el banco J,
  χ²ᵣ = 450 con α = 10⁴ frente a 1). Ahora se pesa con α_eff·m·c (m, el
  nivel medio de P; c = `MAXENT_ALPHA_SCALE` = 10⁻¹·⁵, calibrada en el banco
  J para que la transición coincida con la de Tikhonov con 10⁴–10⁷ cuentas):
  invariante de escala y con el mismo α útil. (2) Con máxima entropía el
  bucle externo no se movía del arranque: el resolvedor interno (L-BFGS-B,
  para por tolerancia) da una P escalonada frente a δ/Γ y las diferencias
  finitas ven pendiente cero. `refine_distribution_globals` acepta
  `run_fit_outer`: con máxima entropía la GUI y la CLI refinan los globales
  (y su jacobiana) con Tikhonov y resuelven la P final con entropía; en el
  banco, δ y Γ vuelven a la verdad (antes χ²ᵣ ≈ 20). La barra de estado lo
  dice y `global_values`/`refined_globals` anotan `outer_reg_mode`. (3) El
  `int2` de un nítido magnético con «Fijo» desmarcado (y modo de intensidad
  libre) entra en el refinado global (antes se ignoraba aunque estuviera
  libre), en el convenio del motor y de vuelta al panel en el suyo; en la
  CLI, `--free sharp_int2` (el resumen da su `d23`). Tests en
  `tests/test_distribution_outer.py`, `tests/test_qt_app.py` y
  `tests/test_cli_extended.py`.

- **Distribuciones: la «Integración por canal» también integra el kernel.**
  La opción de Opciones avanzadas (`channel_sub`) solo actuaba en el ajuste
  discreto; la distribución evaluaba siempre en el centro del canal. Ahora
  `channel_integration` (motor) envuelve los cuatro constructores de kernel
  (`build_bhf_kernel`, `build_bhf_quad_distribution_kernel`,
  `build_hyperfine_distribution_kernel`, `build_sharp_kernel`) con la misma
  cuadratura de Gauss-Legendre que el discreto, sin promediar dos veces las
  llamadas anidadas; la GUI la aplica al ajuste y a la L-curve, y la CLI
  gana `--channel-sub` (anotado en el resumen). Por defecto sigue en 1 (sin
  cambios). Medido: con Γ fija, evaluar en el centro ensancha σ de P en
  +0,08 T (Γ = 0,30, canal 0,078 mm/s) y hasta +0,5 T (canal/Γ ≈ 0,65). Nota:
  el análisis externo decía que el discreto promedia con 8 submuestras por
  defecto; no es así (por defecto 1). Tests en `tests/test_distribution_outer.py`,
  `tests/test_cli_extended.py` y `tests/test_qt_app.py`.

- **Distribuciones: α por defecto y elección automática recalibrados con el
  banco J de NORMOS-DIST.** El comentario de `ALPHA_REF_SCALE` decía que el
  codo de la curva L caía en log α ≈ 0; midiendo W1 frente a la P verdadera
  (gaussianas y bimodales P(BHF), 10⁴–10⁷ cuentas, ponderando con σ) el α
  óptimo está entre 10³ y 10⁶ y baja con las cuentas. Con α = 1 (el valor por
  defecto de la GUI) W1 quedaba de media un 45 % por encima del óptimo y hasta
  4,4 veces; con el 0,01 de la CLI, igual. Cambios: (1) `choose_alpha` en el
  motor: la esquina de la L (ahora `lcurve_corner_index`, también en el
  motor) salvo que el criterio de discrepancia la descarte — si empeora χ²ᵣ
  más de 2·√(2/n) sobre el mínimo, o si cae más de dos décadas por debajo del
  mayor α que no lo hace —; en el banco queda de media un 10 % por encima del
  óptimo (máx. +51 %). El diálogo de la L-curve la sugiere, dice qué criterio
  decidió y usa el residuo ponderado con σ. (2) La CLI pasa a `--alpha auto`
  por defecto con el mismo barrido que la GUI (10⁻²–10⁸, 25 puntos; antes
  10⁻⁶–10², que no llegaba al codo) y su propia fórmula de esquina desaparece;
  el resumen anota `alpha_selection`. (3) log α por defecto 3 (antes 0) y
  presets Fino/Medio/Suave en 1/3/5 (antes −5/−2/+1, los tres casi sin
  regularizar). `ALPHA_REF_SCALE` no cambia: las sesiones guardadas conservan
  su regularización. El histograma 2D no se ha medido y no cambia (con
  `--alpha auto` en 2D se usa 10³). Tests en `tests/test_distribution_outer.py`
  y `tests/test_cli_extended.py` (el de P(ΔEQ) usaba δ = 0, otro modelo).

- **Distribuciones: reparto de áreas en mm/s en el motor y en la CLI; el
  área de P respeta D23.** La CLI solo daba `area_weights_trapz`, la
  integral de los pesos sobre la malla, que no es un área física. Ahora el
  resumen trae `area_split`: el área completa (capa fina) de P y de cada
  nítido, con su porcentaje, calculada como en la GUI. El motor gana
  `sharp_component_areas` (área con la columna del propio ajuste) y
  `area_shares`; `kernel_column_area`/`distribution_absorption_area` aceptan
  la razón de líneas, porque D23 ≠ 2 cambia el área de cada columna (×1.2
  con D23 = 3.2), y la GUI la pasa: sin esto, con D23 libre el reparto de
  áreas con nítidos salía sesgado. Tests en `tests/test_distribution_outer.py`
  y `tests/test_cli_extended.py`.

- **Distribuciones: la razón de líneas D23 del kernel, ajustable.** En la
  GUI el kernel de la distribución usaba siempre 3:2:1 (D23 = 2, polvo
  isótropo) y no había control: el `int2` de los paneles solo llegaba a los
  nítidos. Una razón equivocada (textura) deforma P(BHF): el ajuste la
  ensancha o la apila en los bordes. Ahora el panel de distribución tiene
  «D23» (razón 2-5/3-4, 0–4), visible con Histograma 1D/2D y sextetes en el
  kernel, fija en 2 por defecto y en las sesiones antiguas; desmarcada, se
  refina en el bucle externo (`dist_d23` en `refine_distribution_globals`) y
  sale con su error en los globales. Sesión `dist_d23`/`dist_fixed.d23`. En la
  CLI, `--free d23` (histograma 1D) y `d13`/`d23` en el resumen. Tests en
  `tests/test_distribution_outer.py` (recupera D23 = 3.2 de un sintético),
  `tests/test_qt_app.py` y `tests/test_cli_extended.py`.

- **Refinado global de las distribuciones en el motor, también en la CLI.**
  El bucle externo que refina δ, ΔEQ, Γ, las pendientes κ y los parámetros de
  los nítidos alrededor del ajuste de P estaba dentro de la GUI
  (`compute_distribution`); la CLI los dejaba fijos. Ahora es
  `refine_distribution_globals` en `mossbauer_distribution.py` (con
  `outer_derivatives` para la jacobiana y las derivadas de los momentos); la
  GUI lo llama sin cambiar resultados y la CLI lo expone con `--free
  delta,quad,gamma,delta_slope,quad_slope,sharp`, con las mismas cotas por
  defecto que la GUI y valor ± error en `refined_globals` del resumen. Tests
  en `tests/test_distribution_outer.py` y `tests/test_cli_extended.py`.

- **La CLI de distribuciones pondera con σ, como la interfaz.**
  `fit_bhf_distribution_cli.py` llamaba al motor sin `sigma`: ajustaba sin
  pesos, mientras la GUI pondera con la σ Poisson de las cuentas dobladas, así
  que con los mismos datos daban resultados distintos. Ahora pasa la misma σ
  (`poisson_sigma`, la fórmula de `core.folding.fold_and_normalize`) a todas
  las formas, 1D y 2D, y al barrido de α. `--unweighted` recupera lo
  anterior; el `summary.json` anota `weighted`. Test en
  `tests/test_cli_extended.py`.

- **Historial de ajustes compacto en disco, con límite de ficheros visible.**
  Cada ajuste guardaba su sesión entera en `fit_history.json`: las cuentas
  del espectro (repetidas en cada ajuste del mismo fichero) y los parámetros
  de las diez componentes aunque solo hubiera dos activas, ~20 KB por ajuste.
  Ahora en disco las cuentas van una vez por espectro (`spectra`, por su
  huella) y de cada componente solo lo que se usa (activa y parámetros de su
  tipo); al leer se repone todo (lo no guardado, con los valores por
  defecto), así que restaurar funciona igual, también si el fichero original
  se movió o borró. ~3,8 KB por ajuste: un historial real de 65 ajustes pasa
  de 1,4 MB a 0,32 MB. El límite de ficheros (20, ya existía pero fijo e
  invisible) se elige ahora en la ventana del historial, junto al de ajustes
  por fichero. Los historiales anteriores se leen tal cual y se compactan al
  guardar. Tests en `tests/test_history_tree.py` y `tests/test_qt_app.py`.

- **Colores de las componentes: diez por estilo y uno a elegir.** Cada estilo
  de gráfico tenía solo tres colores en ciclo: la componente 4 salía del mismo
  verde que la 1, la 7 también… Ahora hay diez, elegidos con un validador de
  paletas (vecinos separados también para daltonismo, ninguno parecido al azul
  de los datos ni al rojo del modelo); el estilo oscuro tiene los suyos y el
  de publicación combina tres grises con diez tipos de línea. El clásico usa
  ya la misma paleta que el moderno (sus dos primeros tonos cambian
  ligeramente). Cada componente tiene junto a «usar componente» una muestra
  de su color: clic → elegir otro o volver al automático; se guarda en la
  sesión (`component_color`). Fuente única `core.plot_styles.component_style`
  para la ventana, la serie y su informe. Tests en
  `tests/test_component_colors.py`.

- **Editor de mínimos: botón «Añadir mínimo…».** Añadir mínimos a mano solo
  se podía con un clic en zona vacía del gráfico, y la ayuda traducida ni
  siquiera lo decía (solo el texto por defecto del código). Ahora hay un
  botón que pide la velocidad (y avisa si ya hay un mínimo ahí), el cursor
  pasa a cruz sobre el gráfico en modo edición y la ayuda lo explica en los
  8 idiomas. Sin mínimos detectados ya se entra a la edición para añadirlos
  (antes avisaba y no dejaba hacer nada). Test en `tests/test_qt_app.py`.

- **La calibración fijada guarda el sentido del eje.** «Usar como
  calibración» no guardaba si el α-Fe se midió con «Invertir sentido», y un
  fichero abierto sin equipo heredaba el sentido del último espectro abierto.
  Ahora la calibración local guarda `reverse_velocity` y, al abrir un fichero
  sin equipo (Cargar, arrastrar, recientes; también es lo que propone
  *Importar…*), el panel toma ese sentido, con aviso en la barra de estado si
  cambia; la etiqueta de la calibración lo indica. Con equipo manda su perfil,
  como antes; las calibraciones que no lo guardan (web, anteriores) dejan el
  panel como esté. Test en `tests/test_qt_fold_modes.py`.

- **Eliminar equipos desde el gestor, enteros y a la papelera.** El gestor de
  equipos tiene «Eliminar equipo…» junto a «Nuevo equipo…» (antes solo se
  podía desde *Archivo › Importar…*). Borrar un equipo se lleva ahora su
  carpeta ENTERA, calibraciones incluidas, a `<raíz>/.borrados/<equipo>-<fecha>`
  en lugar de borrar solo el perfil: las calibraciones se quedaban invisibles
  y un equipo nuevo con el mismo nombre las heredaba sin avisar. La
  confirmación dice cuántas calibraciones se van y dónde quedan; los dos
  sitios usan la misma (`confirm_and_delete_instrument`). Las sesiones
  guardadas conservan su calibración. Tests en `tests/test_instruments.py` y
  `tests/test_qt_fold_modes.py`.

- **Área relativa en cada componente y profundidad vista como área.** La
  cabecera de cada componente activa enseña su área relativa (con su error tras
  un ajuste); antes solo salía en el panel de información. Nueva opción
  *Vista › Mostrar la intensidad de las componentes como área (mm/s)*: el
  control de profundidad muestra y edita el área absoluta de absorción (sobre
  la base normalizada; con integral de transmisión, la de τ). Como la
  referencia de δ, solo cambia lo que se ve: se ajusta, se fija, se acota, se
  liga y se guarda la profundidad, y el área = profundidad ×
  `core.reconstruction.component_area_per_depth` (el área con profundidad 1,
  calculada como el reparto de áreas). El diálogo de cotas usa la misma
  conversión (`ParamControl.to_display`/`from_display`, que generaliza el
  desplazamiento de δ a desplazamiento y escala). El panel de información da
  también el error del área absoluta, y el reparto aparece con una sola
  componente. Tests en `tests/test_reconstruction.py` y `tests/test_qt_app.py`.

- **El CLI y `--serve` ajustan espectros con eje de velocidad propio.** Un
  fichero de velocidad–cuentas (o transmisión), como los `.fld` de Moessfit o
  un espectro ya doblado con drive seno, se rechazaba sin ventana («no contiene
  cuentas por canal»), aunque la GUI sí lo abría. Ahora
  `HeadlessSession.load_ws5` lo carga como la GUI (`load_velocity_data`): eje
  tal cual y ordenado, base en el percentil 90, σ = √cuentas o la del fichero,
  sin doblar, sin Vmax ni centro que ajustar, y calibración «embedded». La
  salida lleva `velocity`. En `--serve`, una petición puede traer `velocity`
  (y `sigma`) junto a `counts`. Tests en `tests/test_velocity_axis_headless.py`;
  documentado en `docs/servidor_cli.md` y `docs/cli_server.md`.

- **Integral de transmisión en ejes de velocidad no uniformes.** La
  convolución con la línea de la fuente iba por índice de canal con el paso
  mediano, que solo vale con paso constante. En un eje sinusoidal (drive seno,
  o un fichero que trae su propio eje, como los `.fld` de Moessfit, con pasos
  de 10⁻⁴ a 10⁻² mm/s) el modelo se equivocaba hasta un 2 % de la base en el
  centro de las líneas, unas cinco veces el ruido. Ahora, si el paso no es
  constante, `total_model` evalúa 1 − e^{−τ} en una malla uniforme auxiliar
  (paso ≤ ¼ del mediano y ≤ FWHM/16), convoluciona por FFT y lo interpola al
  eje (error ~10⁻⁵, ~1 ms por evaluación). Con paso constante (eje triangular
  doblado) el cálculo es el de siempre, bit a bit. Lo destapó ajustar la
  Testsuite de Moessfit (FeS-LiOH, absorbente grueso). Tests en
  `tests/test_transmision_normos.py`.

- **CLI: `--strategy local|explore`.** `mossbauer_fit_cli.py` puede pedir
  desde la línea de comandos un único ajuste desde la plantilla, sin arranques
  desplazados al azar ni pasada global automática (`local`, la estrategia
  *Local* de la GUI), o el multiarranque (`explore`). Sin la bandera manda la
  plantilla (`fit_strategy`) y, si no lo dice, `explore`, como hasta ahora.
  Vale también para series. Test en `tests/test_cli_fit.py`; documentado en
  `docs/ajuste_batch.md` y `docs/batch_fit.md`.

- **Soltar una cota blanda ya no cuenta como arranque.** Cuando un parámetro
  acaba en su cota blanda (profundidad 0.30) y se reajusta con la dura (paso
  5c de `fit_discrete`), antes se sumaba a `n_starts`: un ajuste *Local*, con
  un único punto de partida, podía decir `n_starts = 2` (en la GUI, el informe
  y el CLI). Ahora va aparte: `FitResult.bound_releases` (parámetros
  liberados), `stats["bound_releases"]` (cuántos) y `bound_releases` en la
  salida del CLI; no entra en `starts`, así que tampoco lo ven las
  comprobaciones de arranque y de mínimos múltiples. Los valores ajustados no
  cambian. La ayuda de `--strategy local` lo explica.

- **Cotas blandas, opcionales.** `ModelState.soft_bounds` (por defecto `True`,
  como siempre) se lee y se guarda en la plantilla y la sesión
  (`"soft_bounds": false`); el CLI tiene `--no-soft-bounds` y la GUI una casilla
  en *Ajuste › Opciones avanzadas de ajuste › Búsqueda del mínimo*, que va con la sesión y no como preferencia, porque cambia el
  ajuste. Sin ellas el ajuste usa la cota dura desde el principio (profundidad
  hasta 1). Antes la única vía era dar `bounds_user` iguales a las duras. Textos
  en los 8 idiomas; tests en `test_spectrum_loading`, `test_cli_fit` y
  `test_gui_state`. El valor 0.30 no cambia: se puso por el banco NORMOS
  (D1_n05), no por el modo guiado, y antes de tocarlo hay que medirlo.

- **Los límites de cada ordenador ya no quitan la cota blanda.** Cambiar los
  límites de la profundidad en *Vista › Límites de parámetros…* cambiaba la
  cota dura y además quitaba la blanda, así que la misma sesión ajustaba
  distinto en la ventana (que lee esos límites) y en el CLI (que no). Ahora
  solo cambian la cota dura; la blanda sigue dentro de ella (si la dura queda
  por debajo de 0.30, el motor ya no la usa). Las cotas propias de una
  componente (`bounds_user`) siguen siendo duras y la quitan, como antes.

- **La cota blanda se suelta en cada arranque, no solo en el ganador.** En
  exploración, cada arranque ajustaba con la profundidad en 0–0.30 y solo el
  mejor se soltaba después (paso 5c). Un arranque bueno frenado por la cota
  (doblete del 45 % parado en 0.30) perdía contra otro en una cuenca
  equivocada que no la tocaba, y la liberación no llegaba a aplicarse: dos
  dobletes de 0.45 y 0.35 daban χ²ᵣ 185.8 en vez de 0.97. Ahora cada arranque
  pegado se reajusta con la cota dura antes de compararlo. En modo local no
  cambia nada (un solo arranque). Medido con
  `validacion/generador/compara_cotas_blandas.py` (banco NORMOS con y sin
  cotas blandas y casos sintéticos profundos): con el arreglo, con y sin
  cotas blandas salen los mismos χ²ᵣ en los profundos.

- **El CLI respeta el convenio de intensidades de la plantilla.**
  `--intensity-convention` valía `depth` por defecto y pisaba siempre la
  plantilla: un `.JOB` de NORMOS (que se importa con `area`) se ajustaba por
  profundidad en el CLI y por área en la ventana. Ahora, sin la bandera, manda
  la plantilla. Test en `test_cli_fit`.

- **Modo servidor del CLI (`--serve`).** Arranca una vez y atiende ajustes de
  uno en uno: una petición JSON por línea en stdin (plantilla, cuentas por
  canal y las mismas opciones que las banderas: `fold`, `strategy`,
  `soft_bounds`, `sextet_pattern`…) y una respuesta por línea en stdout (las
  cuentas leídas, `batch_fit_result` y `timing` con `fit_s`/`total_s`). Un
  fallo no tumba el proceso; termina con EOF o `{"op": "exit"}`; stdout es solo
  del protocolo. Para comparadores externos (OMBD): un ajuste local pasa de
  ~1,5 s por proceso a ~0,04 s por petición. El modo por fichero y el servidor
  comparten `core/fit_service.py` (opciones, bloque de resultado), y
  `HeadlessSession.load_counts` carga cuentas sin fichero con el mismo
  plegado que `load_ws5`. `batch_fit_result` incluye ahora en los dos modos
  `bound_releases` (lista) y `best_start`. El efecto geométrico se calcula al
  pedirlo, no al cargar (el ajuste no lo usa). Documentado en
  `docs/servidor_cli.md` / `docs/cli_server.md`; tests en
  `tests/test_cli_serve.py` (mismo resultado que el modo por fichero, ajuste
  idéntico bit a bit solo y tras otros 50, errores y fin del protocolo).

## v6.0.0 — Instaladores, modo guiado, diagnóstico del ajuste y ajuste en serie nuevo

- **Sin referencias al código de NORMOS.** Comentarios, docstrings, tests,
  documentación, informes de validación y este historial dejan de citar sus
  ficheros, líneas, rutinas y variables internas: se describe lo que hace
  NORMOS, no cómo está escrito. Las claves del formato `.JOB` (`IRELAX`,
  `BSAT`, `DTQ`…) se mantienen, porque son su formato público. Sin cambios de
  comportamiento.

- **README (EN/ES): comparación con NORMOS más suave.** La tabla «Lo que
  Fitbauer hace y NORMOS no» pasa a una lista de lo que añade Fitbauer, sin
  columna de NORMOS; la precisión se cuenta sin referirse a su código, y la
  presentación de NORMOS dice que se distribuía gratis y con su fuente.

- **Importar modelos de WMOSS (`.po`) y de WinNormos (`.pxp`).** Nuevo
  submenú *Archivo › Otros programas*, que reúne también importar y exportar
  los `.JOB` de NORMOS (antes en *Herramientas › NORMOS (.JOB)*): todos los
  formatos de otros programas en un sitio. También vale arrastrar el fichero a
  la ventana. El modelo se aplica al espectro cargado; lo que no se traslada
  sale en los avisos, como con los `.JOB`. Ayuda (8 idiomas), manual (ES/EN),
  `docs/normos_job*.md` y README al día.
  - **WMOSS** (`core/wmoss_po.py`): dobletes de Lorentzianas (`Theor.Modl 3`).
    `Gamma L/R` son las FWHM de cada línea, con la misma área las dos
    (convenio de intensidades por área); `Rel. Area` es la fracción del área
    total y se pasa a profundidades con el área del espectro cargado; `kon`
    da libre / fijo (0) / ligado a otro parámetro; `lb`/`ub` pasan a cotas
    propias. El `Shift` va referido al α-Fe: se le suma el δ(α-Fe) de la
    calibración, salvo que el eje del espectro ya esté referido al α-Fe.
    Comprobado con las curvas que exporta WMOSS (`.b`): mismas posiciones,
    anchuras y reparto de áreas.
  - **WinNormos** (`core/winnormos_pxp.py`): lee el experimento de Igor
    (formato «packed experiment», ondas IBW v5) y, del espectro elegido,
    el ajuste SITE (`SiteL`, `SiteValues`, `SiteIndex`); lo escribe como
    `.JOB` y lo traduce `core.normos_job`. Singletes y dobletes reproducen la
    curva teórica que guarda WinNormos a 1e-8. Los sextetes difieren en las
    posiciones porque WinNormos 2020 usa otras constantes del ⁵⁷Fe
    (GFR = −0.56978, μ = 0.09062) que el NORMOS de DOS: con ellas coincide a
    3e-5; se avisa de que el campo sale ~0.25 % distinto al reajustar. La
    Vmax de WinNormos no se aplica.
  - Tests con ficheros sintéticos (`tests/test_otros_programas.py`).

- **Instaladores y ejecutables de un solo fichero, que se actualizan solos.**
  Cada release publica (workflow `build_executables.yml`, PyInstaller):
  instalador de Windows (`-windows-x64-setup.exe`, Inno Setup, por usuario y sin
  administrador), `.exe` portable de un solo fichero, AppImage y `.deb` de Linux,
  y `.dmg` de macOS para Apple Silicon e Intel, cada uno con su `.sha256`. El
  workflow instala/arranca cada paquete antes de subirlo.
  *Buscar actualizaciones* reconoce cómo está instalado el programa
  (`mossbauer_updater.install_kind`) y descarga el paquete equivalente: lanza el
  instalador nuevo, sustituye el `.exe`/AppImage, instala el `.deb` con
  `pkexec` o cambia el `.app`, y reinicia Fitbauer. La instalación desde código
  sigue con el ZIP, y ya no se descarga un `.exe` en Windows por preferir
  cualquier `.exe` de la release. En los ejecutables no se lanza `pip`. El
  `.spec` añade el icono, el `.app` de macOS, el modo de un solo fichero
  (`FITBAUER_ONEFILE=1`) y los datos que faltaban (CHANGELOG, `data_sample/`,
  incluida la base de fases de referencia). Detalle en `docs/ejecutables.md`.

- **Agradecimientos en «Acerca de».** Se añade al Dr Benedek Stadler (Neidig
  group, University of Oxford) por sus comentarios y sugerencias para mejorar
  el programa.

- **`docs/ajuste_batch.md` / `docs/batch_fit.md` describen la serie actual.**
  Solo contaban el bucle por warm-start de antes; ahora explican la ventana
  (pasos, pestañas, retocar, plantilla nueva, guardar, informe PDF,
  distribuciones), el núcleo (`SeriesReading`, `series_start`,
  `fit_series_spectrum`, `check_series` con sus umbrales), `fit_series` sin
  interfaz, las opciones del CLI, las utilidades y el formato del fichero de
  serie.

- **Manual (ES y EN) al día con los menús y lo nuevo.** Las rutas de menú
  (`Ajuste > Fijar todos`, `Archivo > Guardar ajuste…`, `Vista > Límites…`,
  `Archivo > NORMOS…`…) siguen la barra actual. Apartados nuevos: la ventana de
  opciones avanzadas, la estrategia Local/Exploración con «Paso máx.», límites
  y cotas por componente, los dos niveles del panel («Más/Menos») y los
  candados, herramientas al día (autoajustar el residuo, fases, historial en
  árbol, copiar resultados), «Diagnóstico del ajuste», «Modo guiado» y «Ajuste
  en serie» con capturas (una serie sintética de temperatura: el campo sigue
  la ley de Bloch), σ(Vmax)/σ(IS) de la calibración, α en directo y reparto del
  área con nítidos; el anexo de la línea de comandos describe las opciones de
  la serie (`--chain`, `--stop-on-bad`, `--meta-regex`, `--series`, `--table`).
  PDF recompilados.

- **Ayuda por los menús de verdad.** Los capítulos «Menú Archivo / Ajuste /
  Vista / Ayuda» describían la barra de antes de la v6: el ajuste guardado y los
  informes seguían en Archivo, los límites en Vista y «Menú Ajuste» mezclaba
  cinco menús. Ahora hay un grupo «Menús» con un capítulo por menú (Archivo,
  Datos, Modelo, Ajuste, Resultados, Herramientas, Vista, Ayuda), cada entrada en
  su sitio, y las remisiones de los demás capítulos («→ Menú Ajuste») apuntan al
  menú correcto. Se añade lo que faltaba: capítulo «Modo guiado»; Importar,
  Equipos, Comparar, Autoajustar el residuo, Predicción e identificación de
  fases, candados, Deshacer, la ventana de opciones avanzadas, Diagnóstico, Ver
  distribución, Copiar resultados, informe reducido, Néel, NORMOS y atajos;
  σ(Vmax)/σ(IS) de las calibraciones; el panel de componente en dos niveles
  («Más/Menos») y su candado (Modelo discreto); α en directo y el reparto del
  área con nítidos (distribuciones). En los ocho idiomas. Los enlaces «Más
  información» de los parámetros siguen llevando al mismo capítulo.

- **Ajuste en serie: informe PDF.** «Informe PDF...» escribe un documento
  con todo lo de la ventana: portada con la plantilla (y las plantillas
  nuevas), cómo se leyeron los ficheros, las opciones, el resumen y la
  tabla de la serie; la cascada de espectros (y de distribuciones); las
  figuras de evolución de las magnitudes marcadas con una tabla de sus
  valores ± error; y una página por fichero ajustado (no los descartados)
  con espectro, subespectros y residuo, P(x) si es una distribución, de
  dónde partió, los avisos del diagnóstico con qué hacer, la nota y sus
  parámetros (`gui/series_report.py`). Las figuras las dibujan las mismas
  funciones que las pestañas (`draw_evolution`, `draw_cascade`,
  `draw_distributions`, `params_rows`), así que el informe enseña lo mismo.
  Los errores de las magnitudes de una distribución se dan con dos cifras
  significativas (antes podía salir «± 0.00»).

- **Ajuste en serie de distribuciones.** Con la ventana en modo distribución
  (1D: Histograma, Gaussiana, VBF, Binomial, Fija…, con o sin nítidos), la
  plantilla de la serie es la sesión de la ventana y cada fichero se ajusta
  con el ajuste de distribución de la ventana principal (su diálogo de
  progreso y su «Cancelar»), partiendo del anterior aceptado o de la
  plantilla, sin abrir la ventana de la distribución en cada uno.
  - De cada ajuste se guardan las magnitudes del panel de resultados con su
    σ (media y anchura de P, globales, reparto de áreas…), la bondad, el
    diagnóstico de la distribución, las curvas y P(x): se ven sin volver a
    ajustar y se guardan con la serie.
  - Pestaña Ajuste: espectro con la envolvente de la distribución y los
    nítidos, y P(x) con su banda debajo. «Todos» añade la disposición
    «Distribuciones» (todas las P desplazadas). La evolución marca de entrada
    la media y la anchura de P y el reparto de áreas.
  - Como se usa la ventana principal, antes de empezar se pregunta si hay
    trabajo sin guardar en ella. Las distribuciones 2D aún no admiten serie.
  - Las magnitudes del panel de una distribución salen de un método común
    (`_distribution_values`), el mismo para el panel y la serie.
  - En la evolución, el eje y ya no usa la notación «+1.48e1».

- **CLI de series con el mismo camino que la ventana.** `mossbauer_fit_cli.py`
  con varios espectros usa ahora `HeadlessSession.fit_series` (el núcleo de
  la ventana de la serie): cada fila trae el veredicto, el diagnóstico, los
  avisos de cambio a lo largo de la serie y las áreas relativas con error, y
  la salida en consola marca ✓/⚠/✗ con los avisos. Opciones nuevas:
  `--chain previous|template`, `--stop-on-bad`, `--meta-regex` (metadato del
  nombre), `--series SERIE.json` (se reabre en la GUI con «Abrir serie...») y
  `--table TABLA.tsv`. `batch_fit_sequential` se mantiene y delega en
  `fit_series`.

- **Ajuste en serie: aviso al cerrar con ajustes sin guardar.** Al salir del
  programa, si la serie tiene ajustes hechos y cambios desde la última vez
  que se guardó o se abrió, se ofrece guardarla (Guardar / Descartar /
  Cancelar), como con la sesión. Si hay un ajuste en marcha, se para. Una
  serie sin ningún ajuste no pregunta.

- **Ajuste en serie: cuando el espectro cambia a lo largo de la serie.**
  - El diagnóstico de cada ajuste avisa (⚠, nunca ✗) de tres señales de que
    el modelo heredado ya no le va: una componente casi sin área (< 3 %), un
    campo de sextete que cae más de un 20 % respecto al anterior aceptado
    (colapso por relajación, superparamagnetismo o una transición) y un χ²ᵣ
    que pasa de 1,5 veces el anterior. Cada aviso dice qué significa y qué
    hacer (`core.fit_diagnostics.check_series`).
  - Clic derecho → «Plantilla nueva desde aquí (el modelo de la ventana) y
    ajustar de nuevo»: desde ese fichero se parte del modelo que hay en la
    ventana (otras componentes o tipos) y los siguientes ya no heredan el
    modelo viejo (`core.batch_fit.series_start`). Se marca con ▸ en la
    tabla, se lista bajo la plantilla, se puede quitar y se guarda con la
    serie.
  - Cada ajuste dice de dónde partió: del anterior (n.º y fichero), de la
    plantilla, de la plantilla nueva o del modelo retocado en la ventana.
  - Un fichero pendiente de ajustarse de nuevo ya no enseña en la tabla el
    resultado que tuvo.

- **Ajuste en serie: la ventana ya no se congela mientras ajusta.** Cada
  ajuste atiende la interfaz mientras trabaja: se ve la iteración y el rms
  bajo la barra de progreso y el modelo en curso dibujándose en la pestaña
  Ajuste; se pueden mirar las otras pestañas y otros ficheros. «Parar» corta
  también el ajuste que está en marcha (antes esperaba a que acabara); ese
  fichero queda pendiente. Durante el ajuste no se pueden quitar, mover ni
  reordenar ficheros ni editar la tabla.

- **Ajuste en serie: la lectura de los ficheros se fija con la plantilla.**
  Antes cada fichero se leía y se doblaba con lo que hubiera en ese momento
  en la ventana principal (equipo, plegado, Vmax, recorte); si a mitad de
  la serie se abría allí otro espectro, los siguientes se preparaban con
  otra configuración sin avisar. Ahora la serie guarda la suya al tomar la
  plantilla (`core.batch_fit.SeriesReading`, `prepare_series_spectrum`), la
  enseña bajo la plantilla y la guarda con la serie. El retoque en la
  ventana tampoco la cambia.

- **Ajuste en serie (3/3): guardar y reabrir la serie, tabla y reajustar
  desde un fichero.**
  - «Guardar serie...» (JSON) guarda ficheros, metadatos (también los
    escritos a mano), notas, plantilla, opciones y el modelo y el resultado
    de cada fichero; «Abrir serie...» la reabre tal cual y avisa de los
    ficheros que ya no están (se ven sus resultados, no sus datos).
  - «Guardar tabla...» (TSV) añade al formato anterior el diagnóstico, la
    nota y las áreas relativas con error (`write_results_csv` las escribe al
    final y solo si existen, así que las columnas de antes no se mueven).
  - Clic derecho en la tabla: ajustar de nuevo ese fichero, o desde él hasta
    el final (paso a paso o seguido), y descartarlo o recuperarlo.
  - Ayuda (menú Ajuste › Herramientas → Ajuste en serie) reescrita en los
    ocho idiomas.

- **Ajuste en serie (2/3): todos los espectros y figuras de evolución.**
  - Pestaña «Todos»: cuadrícula con un panel por fichero (datos, modelo y,
    si se quiere, subespectros; título con ✓/⚠/✗ y χ²ᵣ) o cascada de los
    espectros desplazados. Clic en uno para verlo en la pestaña Ajuste.
  - Pestaña «Evolución»: se eligen con casillas las magnitudes (χ²ᵣ, áreas
    relativas y los parámetros libres, con su nombre legible), frente al
    metadato o al orden. Barras de error, puntos en naranja o rojo si el
    ajuste tiene avisos o sale mal, clic en un punto para ver ese ajuste.
    Los descartados no entran; los que están por revisar, solo si se marca.
    δ sigue Vista › δ respecto al α-Fe.
  - Guardar cada figura (PNG/PDF/SVG) y los datos de la evolución (TSV/CSV).

- **Ajuste en serie, ventana nueva (1/3): preparar, ajustar viendo cada paso
  y revisar uno a uno.** Herramientas › Ajuste en serie abre una ventana no
  modal que sustituye al diálogo anterior:
  - Se preparan los ficheros sin haber ajustado nada antes (añadir ficheros o
    una carpeta, arrastrarlos, ordenarlos por nombre, por metadato o a mano;
    metadato del nombre o de la fecha de medida, o escrito en la tabla).
  - Plantilla: el modelo de la ventana principal, o «Abrir el primero en la
    ventana» para ajustarlo allí (también en modo guiado) y «Usar el modelo
    de la ventana».
  - «Ajustar paso a paso» ajusta uno, lo enseña y espera: aceptar y seguir,
    retocarlo en la ventana o descartarlo. «Ajustar todo seguido» enseña cada
    uno, se puede parar y, si se quiere, se para en el primer ajuste malo.
  - Cada fichero se ve con su gráfico (datos, subespectros, modelo y
    residuo), χ²ᵣ, el diagnóstico de fiabilidad (lo que falla, con su umbral
    y qué hacer) y una tabla de δ, ΔEQ, BHF, Γ y áreas relativas con error.
  - Cada fichero guarda su modelo: «Abrir en la ventana» lo carga con su
    ajuste para retocarlo y «Ajustar de nuevo desde la ventana» lo vuelve a
    ajustar desde lo retocado; los siguientes parten de él.
  El ajuste de cada fichero vive en `core.batch_fit` (`fit_series_spectrum`,
  `chained_start`), sin Qt.

- **Modo guiado: δ en la referencia de los paneles.** La tabla del paso 6 y
  los «δ ≈» de la detección y de «Buscar lo que falta» siguen Vista ›
  Mostrar δ respecto al α-Fe (la cabecera dice «δ (α-Fe)»), y la fase
  sugerida de la tabla se busca con δ respecto al α-Fe, como el sugeridor.

- **La identificación de fases compara δ respecto al α-Fe.** La base de fases
  da δ respecto al α-Fe y el panel respecto a la fuente, pero se comparaban
  sin restar el δ(α-Fe) de la calibración: con la del Fe₃O₄ (−0.11 mm/s), el
  sitio B de la magnetita salía «lepidocrocita 68 %» y ahora «magnetita
  89 %». Al aplicar los valores de una fase se suma ese δ(α-Fe), y la
  cabecera de cada componente dice «δ(α-Fe)=» cuando se ha restado. Sin
  δ(α-Fe) en la calibración se compara tal cual, como antes.

- **Historial de ajustes en árbol** (Ajuste › Historial de ajustes). Cada
  ajuste guarda de cuál partió: restaurar una entrada y volver a ajustar abre
  una rama nueva desde ella, sin perder las posteriores (como en Olex2). El
  diálogo agrupa por espectro, marca el nodo actual, da Δχ²ᵣ respecto al
  padre, admite una nota por entrada y, para la elegida, dice qué cambió
  respecto a su padre (componentes, tipo, tratamiento del cuadrupolo,
  parámetros fijados o liberados, restricciones, cotas propias, opciones y
  χ²ᵣ). Cargar otro espectro o sesión empieza árbol; «Deshacer ajuste» vuelve
  al padre. El tope pasa a ser por espectro (y 20 espectros); al recortar se
  quitan primero las ramas abandonadas, nunca las entradas con nota ni el
  nodo actual. El historial antiguo se encadena en orden por fichero. Lógica
  sin Qt en `gui/history_tree.py`; entrada nueva en la ayuda (8 idiomas).

- **δ respecto al α-Fe en los paneles de componente** (Vista › Mostrar δ
  respecto al α-Fe). Con la opción activa y una calibración con δ(α-Fe), el
  panel muestra y edita δ − δ(α-Fe), para comparar a cada paso con valores de
  tablas al ajustar mezclas de fases conocidas. El rótulo dice siempre la
  referencia: «δ (α-Fe)» o «δ (fuente)»; si falta el δ(α-Fe), se ve respecto a
  la fuente con el rótulo en color de aviso. Solo cambia lo mostrado: el
  valor interno (sin perder decimales), el ajuste, la sesión, las plantillas
  y las cotas siguen respecto a la fuente. Las cotas por componente se ven y
  se escriben en la referencia del valor; la general de Límites de
  parámetros, siempre respecto a la fuente. Los avisos de cotas y las
  restricciones nombran δ «(fuente)», porque dan valores internos. Se
  recuerda entre sesiones.

- **Modo guiado en la columna izquierda, en pestañas.** El asistente ya no es
  un panel acoplado a la derecha (una tercera columna de ~500 px que dejaba
  sin sitio al gráfico y a los parámetros): ocupa el sitio de la columna
  izquierda, con el mismo ancho, en dos pestañas, «Paneles» (lo de siempre:
  fichero, estado, velocidad y fondo) y «Guiado», que se abre al entrar en el
  modo. Al salir del modo guiado la
  columna vuelve a ser la de antes. Los botones de cada paso van en dos
  columnas para caber en ese ancho.

- **Modo guiado: candado en el paso «Ajustar».** El mismo candado global que
  hay junto a «Ajustar» (fijar todo / volver a como estaba), y una línea con
  cuántos parámetros se van a ajustar. «Más/Menos» de cada componente sigue
  al candado: al fijar en bloque los secundarios se pueden plegar y, si se
  liberan estando plegados, aparecen.

- **Modo guiado: las propuestas de la detección.** El paso «Componentes» dice
  cuántas propuestas se compararon por BIC, cuál ganó y su ΔBIC frente a las
  reglas, y cada simplificación o componente añadida desde el residuo; el
  botón «Ver propuestas…» abre la tabla completa.

- **Modo guiado: la calibración es el primer paso.** Explica qué fija (Vmax y
  el origen de δ, el IS del α-Fe) y cómo conseguirla: equipo dado de alta (se
  elige sola por la fecha al cargar), calibraciones web o calibrar con un α-Fe
  ajustado en los pasos siguientes («Usar el ajustado como calibración…»,
  activo tras ajustar). Muestra la activa con su origen, Vmax e IS ± σ, o el
  aviso de que no hay. Los demás pasos pasan a 2–6.

- **Fijar un parámetro secundario permite ocultarlo.** Al fijar uno a la vista
  (p. ej. las Γ relativas tras un ajuste) no se esconde en el acto: el botón
  pasa a «Menos (n) ◂» y, al pulsarlo, se ocultan los fijos. Antes el botón no
  se enteraba del cambio y seguía ofreciendo solo «Más».

- **El botón «Más ▸» de cada componente está siempre.** Antes aparecía y
  desaparecía según el tipo o lo que estuviera fijo; ahora, si no hay nada que
  plegar, queda desactivado y su tooltip dice por qué.

- **Modo guiado: errores en la tabla de resultados.** δ, ΔEQ, BHF y el área
  llevan debajo su ± (covarianza del ajuste; el del área, propagado como en el
  informe); un parámetro fijo sale sin ±. Unidades en la cabecera y celdas en
  dos líneas para que la tabla quepa en el panel sin barra horizontal.

- **El modo guiado cuenta lo que hace cada paso.** Detectar: cuántos mínimos
  y cómo se agruparon (componente, nº de líneas, δ/BHF/ΔEQ de partida, los no
  usados), marcados en la gráfica (▼ con el número de su componente) hasta el
  siguiente ajuste. Ajustar: nº de parámetros libres y arranques y los que más
  se movieron (antes → después ± error, ordenados respecto a su rango).
  Buscar lo que falta: qué se propuso y la decisión con su ΔBIC, en el panel y
  no en una ventana emergente; si se descarta, el relato vuelve al ajuste
  restaurado. El paso 1 avisa si no hay calibración (δ sin referir al α-Fe:
  δ y la fase probable pueden salir desplazados).

- **Modo guiado** (Vista › Modo guiado). Panel lateral con los pasos de un
  ajuste discreto para quien no conoce el programa: 1) espectro y calibración,
  2) detectar componentes desde los mínimos, con la fase de referencia más
  parecida (solo si la similitud es ≥ 75 %), 3) ajustar y «buscar lo que
  falta» (autoajuste del residuo), 4) «¿es fiable?»: el veredicto del
  diagnóstico en lenguaje llano con un botón de arreglo por aviso (añadir
  componente, cambiar límites, probar varios arranques), 5) resultado (tipo,
  δ, ΔEQ, BHF, área, fase probable) con informe PDF y guardar sesión. Solo
  llama a acciones que ya existían; el resto de la ventana sigue igual y lo
  que se cambie allí se ve en el panel. Se recuerda entre arranques
  (`gui/guided_mode.py`).

- **Panel de componente en dos niveles.** Se ven δ, ΔEQ, BHF, Γ, profundidad y
  los parámetros propios de cada tipo de relajación; los secundarios (Γ
  relativas, intensidades, textura, β/η/φ, Bex/Gax, polarización, campo
  externo, σ/τ₀/bins de Néel) se esconden tras «Más (n) ▸» **solo si están
  fijos**: uno libre se ve siempre, también si lo libera una sesión o un preset
  estando plegado. Ocultar es solo presentación: no cambia lo que se ajusta
  (`SECONDARY_PARAMS` en `gui/panels.py`).

- **Opciones avanzadas en una ventana.** Ajuste › Opciones avanzadas de ajuste…
  abre una ventana con pestañas (Modelo físico, Estadística, Búsqueda del
  mínimo, Convenios NORMOS, Distribución) y una línea de explicación por opción,
  en lugar de seis submenús. Las acciones del menú siguen siendo el estado (lo
  que leen sesión, presets y ajuste); la ventana las refleja y las cambia, en
  los dos sentidos (`gui/advanced_options_dialog.py`).

- **Menús por pasos del trabajo.** La barra pasa de Archivo / Ajuste / Vista /
  Ayuda a Archivo / Datos / Modelo / Ajuste / Resultados / Herramientas / Vista /
  Ayuda. Ajuste tenía ~20 entradas que mezclaban preparación, errores, serie,
  Néel e IA: ahora Datos reúne equipos, calibración, centro y comparación;
  Modelo, la inicialización desde mínimos, fases, fijar/liberar, restricciones y
  límites (Límites de parámetros sale de Vista); Resultados, el diagnóstico
  (nueva entrada), la distribución, los errores y la exportación; Herramientas,
  serie, Néel, NORMOS e IA local. La disposición es una lista declarativa
  (`MENU_LAYOUT` en `gui/menu_builder.py`) y los atajos indican su menú nuevo.
  La ayuda (8 idiomas), los avisos y los README nombran las rutas nuevas; los
  capítulos de la ayuda siguen organizados por los menús antiguos.

- **Cotas de ajuste por componente, fuera del panel.** Las casillas mín/máx
  junto a «fijo» (Vista › Mostrar cotas de ajuste por componente) eran dos
  casillas más por parámetro y no cabían. Ahora se editan con clic derecho
  sobre el parámetro → «Cotas de ajuste…» (mín, máx, la cota general de
  referencia y «Quitar») o en Ajuste › Cotas por componente…, una tabla con
  todos los parámetros ajustables de las componentes activas. En el panel
  solo queda la marca «↔» junto al nombre. Cada parámetro tiene un único menú
  contextual (modo de intensidades o tratamiento del cuadrupolo donde toca,
  cotas y ayuda); antes, al cambiar de tipo de componente, el menú de ayuda
  se conectaba otra vez. Las sesiones y plantillas con cotas no cambian.

- **Candados para fijar/liberar.** Cada componente tiene un candado en su
  cabecera (abierto = todo libre, medio = algunos fijos, cerrado = todo fijo)
  que fija de una vez lo ajustable de esa componente; un segundo clic vuelve
  a como estaba (lo fijado a mano se respeta). El botón «Liberar todos» junto
  a «Ajustar» pasa a ser el mismo candado para todo (línea base, pendiente,
  saturación si el absorbente es grueso y las componentes activas); su rótulo
  dice lo que hará el clic, y la flecha ofrece «Fijar todos» / «Liberar
  todos». Liberar una componente tras fijar todo vuelve a lo que tenía antes.
  Sirve para ajustar por partes (fijar el sextete A del Fe3O4 y ajustar el
  B) o para congelar una fase conocida.
  Al pulsar el candado no se recalcula ni se redibuja el modelo (fijar no
  cambia la curva): antes cada parámetro disparaba su propio refresco del
  gráfico y el clic tardaba en responder.

- **Detección de componentes: propuestas evaluadas por BIC.** «Inicializar
  desde mínimos» ya no aplica solo las reglas fijas (mejor sextete, dobletes
  por separación, singletes con lo que sobra), que no comprobaban si la
  propuesta explicaba el espectro. Ahora, con los mismos mínimos,
  `core.component_detection.evaluate_detection`:
  1. genera varias interpretaciones: la de las reglas, las reglas sin cada
     componente, cada singlete como doblete con otro mínimo, y una búsqueda
     en haz con un ajuste lineal de profundidades (NNLS) sobre singletes,
     dobletes —también los que comparten una línea— y los sextetes de las
     reglas;
  2. ajusta en local las mejores y gana la de menor BIC; una con más
     componentes tiene que bajarlo al menos 6. Para comparar, dobletes
     simétricos y sextetes con las tres anchuras iguales (si no, un doblete
     y dos singletes empatan);
  3. simplifica: quita una componente o junta dos singletes en un doblete
     (asimétrico) si el BIC no sube 6;
  4. mira el residuo y añade una componente donde quede estructura, solo si
     baja el BIC al menos 6.

  Una ventana enseña todas las propuestas con su χ²red y ΔBIC, la regla de
  elección y cada paso posterior; los paneles quedan con los valores del
  ajuste rápido de la ganadora. Con contribuciones marcadas a mano en el
  editor de mínimos se respetan las reglas. En los 21 espectros de ejemplo
  con respuesta conocida acierta los tipos en 21 (las reglas, 17: fallaban
  doblete + singlete, sextete + doblete, pirrotita y un singlete que salía
  doble); test `tests/test_component_detection.py`.

- **La detección de componentes pasa a `core/component_detection.py`.** Era
  código de la interfaz (`gui/minima_analysis.py`); ahora es un módulo del
  núcleo sin Qt, utilizable desde un CLI o un test, y la GUI solo aplica su
  resultado. Mismo comportamiento (mismos tipos en los 21 espectros de
  ejemplo).

- **«Acerca de» renovado.** Muestra los autores (Jorge Sánchez Marcos, Nieves
  Menéndez González) y el departamento, una sección de **agradecimientos** a
  quienes prueban el programa, informan de errores y proponen mejoras, la
  licencia y los enlaces a la web del programa (en el idioma de la interfaz:
  `/es/fitbauer/` o `/en/fitbauer/`) y al repositorio; se cierra con «Cerrar»
  en vez de al pulsar. Los README (inglés y español) ganan la sección
  *Acknowledgements* / *Agradecimientos* y el enlace a la web. Los nombres salen de `core/constants.py`: `APP_AUTHORS` (también la
  cabecera) y `APP_ACKNOWLEDGMENTS`, una lista (nombre, aportación) para
  añadir colaboradores.

- **El ± del panel de estado está siempre.** Cada parámetro lleva su error,
  «(fijo)», «(ligado)» o «± —» (sin ajustar todavía o valor cambiado después,
  con una línea que lo explica). Antes desaparecía sin aviso: el redondeo de la
  casilla (BHF e intensidades con 3 decimales) bastaba para darlo por cambiado
  y con Vmax negativo nunca salía. Ahora se acepta una diferencia de hasta
  medio error o el redondeo de la casilla, y Vmax se compara en valor absoluto.

- **Las calibraciones guardan σ(Vmax) y σ(IS), y el δ referido al α-Fe sale
  con su error.** `CalibrationRecord` (y la calibración local rápida/detallada)
  guarda `vmax_uncertainty` e `isomer_shift_uncertainty`; al crearla desde el
  α-Fe ajustado se rellenan con los errores del ajuste (Vmax si se ajustó, δ
  de la componente 1), y en la ventana de calibración y en el gestor de
  equipos se ven y se pueden editar («± —» = no consta). Las calibraciones
  antiguas siguen valiendo, sin σ. En el panel de estado, «δ corregido» lleva
  σ² = σ_δ² (ajuste) + σ_IS² (calibración) + (δ_corr·σ_V/V)²; si la
  calibración no trae σ del IS, lo indica. La API web acepta también
  `isomer_shift_uncertainty`/`_error` si los envía.

- **Panel «Estado y parámetros» ampliable.** Las líneas largas se siguen
  partiendo al ancho del panel (sin barra horizontal). El botón «⤢ Ampliar»
  abre el mismo contenido en una ventana aparte, grande, redimensionable y no
  modal, donde cada dato cabe en su línea; se actualiza con cada ajuste y
  permite copiarlo como texto (Ctrl + rueda cambia el tamaño de letra).
  El botón va en la línea del título, sin gastar una fila. Los parámetros
  ajustados llevan su error (Vmax, fondo, pendiente; BHF, δ, ΔEQ, Γ₁ y
  profundidad de cada componente), con el valor redondeado a la precisión
  del error; si se toca la casilla después del ajuste, sale «± —» porque el
  error ya no corresponde a ese valor.
  Γ₂ y Γ₃ reales e intensidades reales (I = I₃·Iₖ/I₃) llevan su error por
  propagación lineal con la covarianza del ajuste (σ² = J·Cov·Jᵀ, con las
  correlaciones), como el % de área.

- **Vmax negativo ya no se rechaza, y la pestaña Calibración de los límites
  también acota el ajuste.** El aviso decía que Vmax = −5 estaba fuera de
  [1, 15], aunque la casilla admite −15…15: el ajuste trabaja con |Vmax| (el
  signo solo invierte el eje) y la validación comparaba el valor con signo.
  Ahora se valida |Vmax|. Además, igual que se hizo con las componentes, el
  extremo cambiado en Vista › Límites de parámetros › Calibración (fondo,
  pendiente, σ Voigt…) pasa a ser la cota del ajuste
  (`core.param_overrides.global_fit_bound_overrides`); para Vmax, el mayor
  |extremo| de la casilla es la cota superior de |Vmax|. El aviso nombra la
  pestaña que corresponde (Componentes o Calibración).

- **Regularización de distribuciones: aviso cuando casi no actúa y curva L
  que llega al codo.** Medido con los sintéticos de distribución, por debajo
  de log α ≈ 1 la P sale igual que sin regularizar (k_eff ≈ nº de bins, P con
  picos de ruido) y el codo de la L-curve cae en log α ≈ 5.5–6.5, no en ≈ 0
  como decía la ayuda. El cálculo de k_eff y de las bandas de P era correcto
  (el escalado de columnas se cancela en el penalizador); lo que fallaba es la
  calibración de `ALPHA_REF_SCALE`, que no se toca aquí porque cambiaría todo
  ajuste guardado.
  - Diagnóstico: nueva comprobación «Regularización» (Histograma con
    Tikhonov/TV) que avisa si k_eff ≥ 90 % de los parámetros posibles.
  - Barrido de la L-curve por defecto [−2, +8] (antes [−4, +4], que dejaba el
    codo fuera y proponía un punto sin regularizar); log α admite hasta +10.
  - Ayuda (8 idiomas): dónde empieza a actuar α y dónde suele caer el codo.

- **Estrategia de ajuste por defecto: local** (desde los valores actuales). La
  exploración con varios arranques queda a un clic en el mismo desplegable. Las
  sesiones guardadas con exploración la conservan; las que no dicen nada se
  abren en local. El CLI/headless sigue con exploración por defecto (las
  plantillas suelen partir lejos del mínimo).

- **Vista › Límites de parámetros también acota el ajuste.** Antes solo
  cambiaba el rango de las casillas; el ajuste y el aviso «fuera de límites»
  seguían con las cotas del código (δ en [−2, 3] aunque la ventana dijera −5).
  Ahora el extremo que se cambie en la pestaña Componentes pasa a ser la cota
  general del ajuste (`ModelState.general_bounds`,
  `core.param_overrides.component_fit_bound_overrides`); los no tocados siguen
  como estaban (profundidad e intensidades conservan su cota amplia). El aviso
  distingue la cota propia de una componente (casillas mín./máx.) de la
  general, y solo ofrece «Cambiar límites…» cuando es la general.

- **Diagnóstico de los ajustes de distribución.** Además de χ² y residuo:
  convergencia (avisa si el refinado de los globales agotó su presupuesto de
  evaluaciones), P apilada en el borde de la malla (> 30 % del máximo: rango
  corto), paso de la malla frente a Γ (desplazamiento de línea por bin > Γ: P a
  escalones), gaussianas del VBF/Gaussiana sobrantes (< 2 % del área o encima de
  otra), en su límite de σ o con el centro fuera de la malla, componentes nítidas
  con < 1 % del área, globales y nítidos en su cota, sin error o con |r| ≥ 0.95.
  `diagnose_distribution` en `core/fit_diagnostics.py`. Se probó y se descartó
  un aviso por parámetros efectivos de la regularización: la traza de Tikhonov
  ignora P ≥ 0 y daba ≈ nº de bins incluso en ajustes buenos.

- **Bocadillo de «Paso máx.»** también en los rótulos de la fila de estrategia
  (la casilla está desactivada fuera del modo Local y no se veía), con un texto
  que explica qué limita, con un ejemplo, y para qué sirve.

- **Validación antes de ajustar: solo lo que interviene.** Un valor fuera de
  límites en una componente desactivada o por encima del número elegido (p. ej.
  de cuando se usaron tres) seguía bloqueando el ajuste. Ahora solo se comprueban
  las componentes activas y, de cada una, los parámetros que usa su tipo
  (`core.validation._keys_in_use`). El aviso da el nombre legible
  («δ isomérico · comp. 3», no `s3_delta`) y un botón *Cambiar límites…* que abre
  la ventana de límites.

- **Exportar a `.JOB` con drive senoidal.** Se escribía siempre `TRIANG=.TRUE.`,
  así que NORMOS doblaba como triangular un ajuste senoidal. Ahora sale
  `TRIANG=.FALSE.`, `FOLD=.FALSE.` y sin `PFP` (en seno el centro de Fitbauer
  es el punto de simetría del drive, no un punto de doblado); al reimportarlo
  vuelve como seno.

- **Autoajustar el residuo.** Nueva acción (flecha del botón «Autoajustar desde
  mínimos» y menú Ajuste): quita a los datos la absorción de las componentes
  activas, busca mínimos en lo que queda (con umbral de 2σ del ruido y 25 % del
  más profundo), coloca las componentes nuevas en los huecos libres y ajusta con
  TODOS los parámetros de las previas fijos; al terminar restaura el «fijo» de
  cada uno. Si las nuevas no bajan el BIC al menos 6 se descartan y se restaura
  el modelo y el ajuste anteriores. `detect_absorption_minima` admite otra
  curva (`y_override`) y la construcción de componentes desde mínimos queda en
  `_components_from_peaks`.

- **Diagnóstico del ajuste.** El «⚠ ajuste poco fiable» de la barra de estado
  (solo miraba χ²red y se perdía con el siguiente mensaje) pasa a ser un
  indicador fijo y pulsable abajo a la izquierda (✓ / ⚠ con avisos / ✗ poco
  fiable) que abre la ventana *Diagnóstico del ajuste*: una fila por
  comprobación con estado, valor, umbral (fijo y visible), qué significa y qué
  hacer. Comprueba convergencia, χ²red alto y también bajo (< 0.7, σ
  sobrestimada), estructura del residuo, errores, parámetros en una cota,
  correlaciones ≥ 0.95, de qué arranque sale la solución, si otros arranques dan
  soluciones distintas con χ² indistinguible (Δχ² ≤ max(1, χ²red) y parámetros
  a > 3σ) y si dos componentes del mismo tipo se han intercambiado. El veredicto
  es el peor de todos. Fuente única `core/fit_diagnostics.py`: también va al
  informe, a la salida de `HeadlessSession.run_fit` y al CLI. En distribución,
  χ² y residuo.
- **Estrategia de ajuste: Exploración o Local, con paso máximo.** En el panel de
  ajuste. *Exploración* (por defecto) es el multiarranque de siempre; *Local*
  hace un único mínimos cuadrados desde los valores actuales, sin
  perturbaciones ni búsqueda global, y admite un *paso máximo* por iteración en
  fracción del rango de cotas (región de confianza móvil). Se guardan en la
  sesión y la plantilla (`fit_strategy`, `max_step_frac`). El resultado guarda
  cada arranque y cuál ganó, y la gráfica en vivo ya no dibuja los arranques
  perturbados ni la búsqueda global (los «ajustes imposibles» que se veían):
  sigue el arranque del usuario y, en los demás, el mejor hasta el momento.

- **Panel «Estado y parámetros» más legible.** «Sextetes activos» pasa a
  «Componentes activas: 1 (Doblete), 2 (Sextete)», con el tipo de cada una; la
  lista de fijos y la matriz de correlaciones usan los rótulos de los controles
  («Γ 2,5 / Γ₁», «ΔEQ (2)») en vez de claves internas (`s1_gamma2`), agrupados
  por componente y sin la intensidad de referencia oculta; las líneas largas
  se parten al ancho del panel en vez de obligar a desplazarse en horizontal.

- **Rótulo de calibración y «punto de doblado» en español.** El rótulo mostraba
  el código interno del origen y la raíz del fichero («Calibración [local]
  calibration»); ahora traduce el origen y enseña el nombre del fichero
  («Calibración local: calibration.ADT»). En la interfaz, los informes y la
  ayuda en español, «Folding point» pasa a «Punto de doblado».

- **Cotas de ajuste por componente.** *Vista → Mostrar cotas de ajuste por
  componente* añade casillas mín/máx junto a «fijo» en cada parámetro de cada
  componente. Vacías, el ajuste usa la cota general; con valor la sustituyen
  solo en ese lado (y quitan la cota blanda de la profundidad). Ocultas, el
  rótulo lleva «↔». Se guardan en la sesión y la plantilla (`bounds_user`), así
  que valen también para el CLI y la serie, y acotan los nítidos del ajuste de
  distribución. Un valor de partida fuera de sus cotas se lleva a la cota con
  aviso; tras el ajuste, los parámetros libres que acaban en una cota (su error
  no es fiable) y los dependientes de una restricción que quedan fuera de sus
  cotas se avisan en la barra de estado, el panel de información y el informe.

- **Los límites de parámetros se aplican sin reiniciar.** *Vista → Límites de
  parámetros…* solo se leía al construir los controles. Ahora, al guardar,
  cambian al momento el rango, el paso y los decimales de los controles de
  componentes, calibración y distribución (sin tocar los valores: si uno queda
  fuera, el rango se amplía), la ventana del punto de doblado y los umbrales de
  inicialización y detección de mínimos.

- **Reparto del área entre la distribución y los componentes nítidos.** En modo
  distribución con nítidos no se daba ningún %: solo las profundidades. Ahora el
  panel de información y el informe dan el % del área completa de la
  distribución y de cada nítido (tabla «Reparto del área (cuantificación)»). El
  área de la distribución es Σ pesos × área de una columna del kernel (todas
  valen lo mismo, caigan donde caigan sus líneas), comprobado con Histograma,
  VBF, Binomial, P(ΔEQ), Czjzek, Le Caër y 2D. En el sintético
  `sintetico_dist_bhf_nitido` el α-Fe sale con 14.8 % (verdad: 15.2 %).

- **% de área de las componentes: área completa y con el modelo del ajuste.**
  Para cuantificar mezclas, el área de cada componente se integraba solo dentro
  del rango de velocidad medido, así que las colas lorentzianas de fuera se
  perdían, y más en las componentes anchas o con líneas cerca del borde (un
  sextete de Γ = 0.5 mm/s medido a ±6 mm/s perdía la mitad). Ahora se integra
  entera en una rejilla amplia (±1000 mm/s), y cada componente se evalúa como en
  el ajuste: restricciones y textura resueltas, parámetros propios del tipo (la
  relajación usaba siempre ν por defecto, y su área cambia con ν), perfil Lorentz/Voigt
  del panel (antes el que hubiera dejado el último ajuste) y asimetría. Afecta al
  panel de información, los informes y los errores del %.

- **«Ajustar Vmax» se desmarca al abrir datos con una calibración fijada.** Tras
  calibrar con el α-Fe la casilla seguía marcada y el ajuste de la muestra
  reajustaba la Vmax con un BHF que no es 33 T, sustituyendo la calibración por un
  valor incorrecto. Al cargar un espectro con calibración fijada (local, del
  equipo, de la web o el eje propio del fichero) se desmarca y se avisa en la
  barra de estado; sin calibración fijada se respeta (se está calibrando).
  Comprobado además que las calibraciones de los equipos traen, con la Vmax, el
  δ(α-Fe) de referencia.

- **Tipos de componente y formas de distribución traducidos.** El selector de
  tipo mostraba en cualquier idioma los códigos internos («Sextete», «Doblete»,
  «Relajacion», «BlumeTjon», «NeelSize»), y la barra de estado, el aviso de
  progreso y el informe, la forma interna de la distribución («Histograma»).
  Ahora se ve el rótulo del idioma activo; los códigos siguen siendo los mismos
  en sesiones, plantillas e informes JSON (`CodeComboBox` en `gui/controls.py`).

- **α en directo en el histograma P(BHF)/P(ΔEQ)/P(IS).** Tras un primer ajuste
  con la forma Histograma, cambiar log₁₀ α (campo, deslizador, preajustes
  fina/media/suave o «Usar L-curve») reajusta solo, 300 ms después del último
  cambio: sin ventana de progreso ni entrada en el historial de ajustes. La
  ventana de P(x) 1D deja de ser modal: si está abierta se redibuja con cada
  reajuste; si se cerró, el directo no la reabre. Solo actúa si el ajuste
  anterior tardó menos de 2 s (con globales libres y muchos bins se sigue
  usando *Ajustar*). «Usar L-curve» avisa ahora del cambio de α al resto de la
  ventana, como ya hacían los preajustes.

- **«Autoajustar desde mínimos» con dos sextetes que comparten líneas
  (magnetita).** El segundo sextete de `data_sample/Fe3O4.adt` solo deja tres
  mínimos propios; los demás se solapan con el primero. Los sobrantes se
  emparejaban como un doblete centrado en −5.27 mm/s, fuera de las cotas de δ, y
  el ajuste ni arrancaba («parámetros no válidos»). Ahora, si sobran mínimos que
  no pueden ser el centro de un componente paramagnético, se busca un sextete que
  use al menos dos de ellos y comparta el resto con los ya encontrados; y nunca se
  propone un singlete o doblete con el centro fuera de las cotas. En los demás
  espectros de `data_sample/` el resultado no cambia.

- **Leyenda del gráfico al cambiar el tipo de una componente.** Con las curvas ya
  dibujadas, pasar una componente de sextete a doblete (o a cualquier otro tipo)
  dejaba su entrada antigua en la leyenda («Sextet 3»): el refresco incremental del
  canvas no incluía los tipos en su firma de disposición. Ahora sí.

## v5.3.0 — Espectros de cualquier equipo, equipos y calibraciones por fecha

- **La σ descuenta el suavizado de la interpolación del doblado.** Con un punto de
  doblado fraccionario, interpolar promedia canales vecinos: la varianza del punto
  doblado baja hasta al 76 % de la de Poisson (centro entero, interpolación cúbica) y
  χ²ᵣ salía hasta un 24 % bajo, con errores sobrestimados en la misma proporción
  (raíz). `core.folding.fold_noise_factor` da ese factor (g = Σ w², pesos de la
  interpolación en el desfase del par) y `fold_and_normalize` y el re-doblado del
  ajuste con centro libre lo aplican. Con centro semientero (g = 1) no cambia nada;
  en otro caso los parámetros ajustados tampoco (el factor es el mismo para todos los
  puntos), solo χ²ᵣ y los errores; con el centro libre se quita además el sesgo que
  premiaba los centros fraccionarios. Ruido de Poisson puro da ahora χ²ᵣ = 1 con
  cualquier centro (test).

- **Documentado: doblado de WMOSS frente al de Fitbauer y su efecto en χ².** WMOSS
  calcula el χ² igual que Fitbauer (σ² = cuentas sumadas del punto doblado,
  χ²ᵣ = χ²/(N − Nvar) con áreas y línea base), comprobado reconstruyendo las cuentas
  de sus `.b`. Pero sus datos doblados están suavizados (suma con punto fraccionario
  y reproyección por interpolación): la varianza entre puntos vecinos es el 38 % de la
  de Poisson, así que el mismo modelo da un χ²ᵣ más bajo en WMOSS (2,42 frente a 2,89
  en un espectro real de cuatro dobletes). La interpolación cúbica de Fitbauer también
  reduce la varianza (al 76 % con centro entero; χ²ᵣ hasta un 24 % bajo). En la ayuda
  (Folding y Estadística, 8 idiomas), el manual ES/EN y `docs/folding*.md`, que además
  decía que se interpolaba de forma lineal (es cúbica desde la v5.0.0).

- **Sesiones movidas de sitio.** Si el espectro de una sesión no está en la ruta
  guardada (otro ordenador, carpeta copiada), se busca junto a la sesión, también
  con otras mayúsculas (`core.spectrum_loading.resolve_session_spectrum`). Las
  sesiones de `data_sample/` apuntaban a rutas de otros ordenadores y se abrían
  con las cuentas embebidas; ahora guardan solo el nombre del fichero.

- **Doblete con ΔEQ libre.** Al pasar un componente de sextete (ΔEQ fijado en 0
  por defecto) a doblete, ΔEQ se quedaba fijado y el ajuste no lo movía. Ahora
  queda libre al cambiar a doblete.

- **Dobletes profundos y resultados fuera del rango del panel.** La cota de
  ajuste de la profundidad era 0.30: un doblete con líneas del 33 % (equipo 3 del
  grupo) se quedaba en ella y compensaba ensanchando Γ (0.332 frente a 0.31 de
  WinNormos; χ²ᵣ 3.08). Ahora es una cota *blanda*: el ajuste trabaja en 0–0.30
  como siempre y, si una profundidad queda pegada, la suelta hasta 1.0 y refina
  (Γ 0.306, χ²ᵣ 1.08). Subir la cota dura a 1.0 sin más cambiaba el multiarranque
  y el TRF y empeoraba ajustes multisitio del banco NORMOS (D1_n05: χ²ᵣ 0.05 →
  0.91); con la cota blanda, si nada toca 0.30 el ajuste es idéntico. Además, el panel
  recortaba en silencio al rango del control (profundidad 0.07 por defecto) los
  valores de un ajuste o de una sesión: el modelo dibujado y el siguiente ajuste
  partían del valor recortado. Ahora el rango se amplía para mostrarlo.

- **El eje de los datos sigue a la Vmax del panel.** Cuando la Vmax cambiaba por
  código (calibración aplicada desde el gestor, sesión, web, resultado de un
  ajuste), el eje de velocidad de los datos se quedaba con la anterior hasta el
  siguiente redibujado; un ajuste justo después usaba el eje viejo (tras «Aplicar
  al espectro actual», ±12.007 con la Vmax en 6.0915) y, con «ajustar Vmax», el
  ajuste no se movía del valor de arranque. `_sync_velocity_axis` lo alinea al
  construir el ajuste discreto o de distribución y al redibujar.

- **Avisos de carga visibles.** «El equipo no tiene calibración para esta fecha»,
  «calibración sustituida por la del fichero» y los avisos de lectura se mostraban
  en la barra de estado y el mensaje de «fichero cargado» los tapaba al instante
  (o al revés). Ahora salen juntos, delante del mensaje de carga.

- **La Vmax de un fichero procesado ya no se queda fijada.** Al abrir un fichero
  con eje de velocidad propio, su máximo |v| pasaba a ser la calibración fijada y
  se imponía a las cuentas en bruto abiertas después (p. ej. el `raw-data.t` del
  equipo 2 se abría con 6.2179, el máximo del procesado del equipo 3, en vez de su
  6.0014). Ahora esa calibración es solo de ese fichero: guarda la que sustituyó
  (`replaced_calibration`) y la Vmax del panel (`replaced_vmax`), que vuelven con
  las siguientes cuentas. Regla en `core.spectrum_loading.calibration_after_load`.

- **Punto de plegado de NORMOS: el mismo en la ventana y en el CLI, y solo si es
  plausible.** El CLI (y los de distribución) doblaban en el «Final folding point»
  del `.RES` de un ajuste previo de NORMOS y la ventana lo ignoraba. En
  `validacion/` hay 68 `.RES` con 0 (se doblaba en 0) y 8 de 1024 canales en los
  que la regla «≥ 400 → ÷2» daba 256.25 en vez de 512.5. Ahora todos usan
  `core.spectrum_loading.initial_fold_center`: el de NORMOS si cae en N/2 ± margen
  y, si no, el detectado. También al cambiar la forma de onda, en la serie y en la
  comparación. «Detectar centro» sigue detectando.

- **Interno: carga de espectros en el núcleo** (`core/spectrum_loading.py`). La
  ventana, el ajuste en serie, el ajuste global de Néel, la comparación, la vista
  previa de *Importar…* y la sesión sin GUI preparan los datos y eligen la
  calibración con las mismas funciones; la prioridad entre calibraciones (eje propio
  del fichero > equipo > la fijada) está escrita en un solo sitio. Sin cambios de
  resultados: con los datos de los tres equipos del grupo, 39 escenarios de carga
  (ventana, serie, comparación, «Aplicar», «Abrir calibración», CLI y ajustes) dan
  los mismos números bit a bit.

- **Ventana: eje de velocidad con recorte adaptativo de bordes.** Cuando el
  doblado quita canales extremos atípicos (p. ej. `data_sample/calibration.adt`,
  uno por lado), la ventana estiraba el eje a ±Vmax sobre menos puntos (escala
  ~0.8 % mayor, y con ella el BHF o la Vmax calibrada); la serie y el CLI ya lo
  recortaban. Ahora la ventana usa el mismo eje (`channel_velocity_axis`). Con
  ficheros sin ese recorte no cambia nada.

- **Comparar espectro: ficheros procesados de WMOSS/WinNormos.** Se puede elegir
  la columna que se superpone (datos, ajuste total o un sitio de WinNormos) y
  llevar a la fuente un eje con el α-Fe en 0 sumando el δ(α-Fe) de la calibración
  activa (propuesto cuando el centro del eje lo delata). Con los ficheros del
  grupo, el desajuste del eje pasa de ~0.11 mm/s a ≤ 0.003 mm/s. `*.b` y `*.t`
  entran en el filtro. Ayudantes en `core.spectrum_import`
  (`intensity_column_choices`, `with_intensity_column`, `axis_referred_to_alpha_fe`).

- **Importación: traza de un subespectro de WMOSS.** Con la línea base desplazada
  por debajo de cero (p. ej. `fit-2.b`, el sitio menor) se leía como «cuentas»
  negativas; ahora es T − 1 en %, como el resto de ficheros de WMOSS.

- **Equipos: «Abrir espectro de calibración».** El gestor abre la copia del α-Fe
  guardada con una calibración, con su equipo y esa calibración, para revisarla
  o reajustar la Vmax.

- **Equipos: elegir la calibración a mano.** *Importar…* tiene una lista
  «Calibración» junto al equipo (la de la regla o cualquiera de las suyas) y el
  gestor de equipos, el botón «Aplicar al espectro actual». El rótulo indica
  «elegida a mano».
- Tests Qt: el fixture `make_window` marca las ventanas como guardadas antes de
  cerrarlas (con cambios pendientes, el «¿Guardar?» modal colgaba la suite).

- **Equipos: regla de calibración «la más reciente».** Cada equipo elige cómo
  se asigna la calibración a sus espectros: por fecha de medida (como hasta
  ahora) o la más reciente, sin mirar fechas, para equipos cuyos ficheros no
  las traen. Selector en el gestor de equipos; lo respetan la carga, *Importar…*,
  el ajuste en serie y el CLI (`calibration_rule` en el perfil y en la sesión).
  La elección vive en un único sitio, `InstrumentLibrary.choose_calibration`.

- **WS5: el bloque `<data>` ya no aparece como metadato.** El lector lo
  guardaba entero (los 1023 números) y el resumen de *Importar…* salía enorme.

- **«% absorbance» de WMOSS: (T − 1) en %.** Nuevo tipo de intensidad
  `transmission_deviation_percent` (T = 1 + y/100). La detección lo elige
  cuando la desviación pasa de ±1, porque en fracción no puede; antes se
  leía como fracción (T entre −14.8 y 1.4 en un procesado de WMOSS) y las
  profundidades salían ×100. Seleccionable en *Importar…*.

- **Punto de plegado relativo a N/2 (arregla el tope en 263 con 1024
  canales).** El límite del centro era absoluto, 250–263, pensado para 512
  canales: con 1024 el control del panel recortaba el centro detectado
  (~512) a 263. Ahora el margen es relativo a N/2 (N = canales leídos), por
  defecto ±20, y se ajusta en *Vista → Límites de parámetros… → Calibración*
  (`center`, Mín/Máx como desplazamiento). Fuente única
  `core.folding.fold_center_window`: la usan el control de la GUI (se
  reajusta al cargar cada fichero y al cambiar la forma de onda), la detección
  automática y el ajuste del centro (antes ±7 en el ajuste y ±20 en la
  detección). En seno, el rango de la fase (0.05·N–0.45·N).
  - Límites del centro guardados antes en `param_limits.json` (absolutos,
    p. ej. 250–263 o 250–524) se ignoran: no tienen sentido como margen.

- **Reconocimiento automático del equipo.** Cada equipo puede decir cómo
  reconocer sus ficheros (gestor de equipos, «Reconocer sus ficheros por»):
  textos de su cabecera o pie y patrones del nombre de fichero (`*.ws5`,
  `FeB*`), separados por `;`; dentro de cada campo basta uno y, si se
  rellenan los dos, se exigen ambos. Al abrir con *Cargar…*, arrastrando o
  desde los recientes, si un único equipo reconoce el fichero se aplica solo
  (correcciones, forma de onda, plegado y calibración por fecha) y la barra de
  estado lo dice; con varios candidatos se abre sin equipo y se avisa. En
  *Importar…* el reconocido aparece ya elegido. Un equipo sin criterios (los
  ya guardados) nunca se elige solo.
  - `core.instruments`: `InstrumentProfile.match_text`/`match_name`,
    `InstrumentLibrary.recognize`; `HeadlessSession.recognize_instrument`.
  - CLI: `--instrument auto` (el equipo del primer espectro; falla si no lo
    reconoce ninguno o varios). La salida de una serie lleva `instrument`.
  - En la ventana de importación, «(detección automática)» pasa a «(sin
    equipo)», que es lo que significa.
  - Tests: el directorio de equipos también se redirige a uno temporal, para
    que los equipos de quien ejecuta la suite no reconozcan sus ficheros.

- **Ajuste global Néel (multi-T) con calibración por fecha.** Si el espectro
  activo se abrió con un equipo, cada fichero se lee con sus correcciones y
  se dobla con la calibración vigente en su fecha de medida (antes, una sola
  Vmax para toda la serie); sin calibración anterior, la Vmax del panel, y se
  avisa. El texto de resultados dice qué calibración usó cada fichero y el
  TSV añade `measured`, `calibration` y `vmax_cal`.

- **CLI con equipo** (`mossbauer_fit_cli.py --instrument NOMBRE
  [--instruments-dir DIR]`): usa las correcciones de lectura, la forma de onda
  y el plegado del equipo y, para cada espectro (también en serie), la
  calibración vigente en su fecha de medida; el JSON lleva `calibration` y,
  si no hay fecha o calibración anterior, `warning`. Incompatible con
  `--vmax`. Vive en `HeadlessSession.use_instrument`, así que cualquier
  script headless puede usarlo. Sin `--instrument` nada cambia.
  - Apéndice del CLI (ES/EN): `--instrument`, `--instruments-dir` y, que
    faltaban, `--fold` y `--reverse-velocity`. Manual y ayuda dicen que los
    equipos son opcionales.

- **Calibraciones por equipo y asignación por fecha.** Cada equipo guarda sus
  calibraciones de velocidad (fecha desde la que valen, Vmax, patrón del
  sextete, IS, notas y copia del espectro α-Fe) en `calibrations.json` de su
  carpeta. Nuevo *Archivo → Equipos y calibraciones…* (también *Calibraciones…*
  en la ventana de importación): «Añadir el espectro actual…» tras ajustar un
  α-Fe, o «Añadir a mano…».
  - Al importar con un equipo, el espectro recibe la última calibración con
    fecha ≤ su fecha de medida (`core.spectrum_import.measurement_date`: de
    cabecera o pie, con fechas ISO, numéricas y con el mes en letra; si no hay,
    la de modificación del fichero, con aviso). Patrón distinto → Vmax
    convertida. El rótulo de calibración dice cuál se usó; si no hay ninguna
    anterior se mantiene la vigente y se avisa.
  - El equipo dice si sus fechas ambiguas son día/mes/año o mes/día/año.
  - Ajuste en serie: con equipo, cada fichero se lee con las correcciones del
    equipo y se dobla con la calibración de su fecha; el TSV añade
    `measured`, `calibration` y `vmax_cal`.
  - La ventana de importación muestra la fecha y la calibración que se
    asignará, y la vista previa usa su Vmax.
  - Manual (ES/EN) y ayuda (8 idiomas).

- **Ventana de importación (Archivo → Importar…, Ctrl+I).** Enseña el
  fichero antes de cargarlo: texto con los datos en verde y cabecera/pie en
  gris, lo que ha deducido el lector (líneas, separador, decimal, papel de cada
  columna, varias cuentas por línea, tipo de intensidad), forma de onda,
  plegado y sentido, y una vista previa del espectro. Todo se puede corregir.
  - **Equipos** (`core/instruments.py`): «Guardar como equipo…» guarda las
    correcciones (no lo detectado) con forma de onda, plegado y sentido, en
    una carpeta por equipo bajo `~/.config/mossbauer_fe33_gui/instruments/`;
    sin equipos predefinidos ni límite. La carpeta acogerá sus calibraciones.
  - La sesión guarda `import_hints` e `instrument` y relee el fichero igual.
  - `core.folding.detect_fold_center`: detección del punto de plegado según
    forma de onda y modo, compartida por la ventana principal y la vista previa.
  - Manual (ES/EN) y ayuda (8 idiomas).

- **La GUI abre los espectros por su contenido, no por la extensión.** Todo
  pasa por el lector genérico: las cuentas por canal (una columna, canal y
  cuentas, varias por línea, con cabecera y pie) van al plegado y los ficheros
  con eje de velocidad se usan tal cual, sea cual sea la extensión; al
  arrastrar se intenta abrir cualquier fichero que no sea claramente otra cosa
  (PDF, imagen, documento…). Antes un CSV «canal, cuentas» se tomaba como
  velocidad y una absorbancia se trataba como transmisión.
  - Datos con eje de velocidad: si son cuentas, σ = √cuentas (antes
    √(cuentas/2), como si fueran pares doblados); si son transmisión o
    absorción, la σ es la de la columna de errores o la estimada del ruido, y
    el ajuste usa pesos gaussianos (sin cuentas no hay Poisson). La barra de
    estado avisa de la σ estimada y de unidades de absorción dudosas.
  - Serie, relajación global y comparación leen con el mismo lector.
  - Manual (ES/EN) y ayuda (8 idiomas): formatos y plegado.

- **Plegado explícito.** Doblar ya no lo decide el formato del fichero: el
  panel de calibración tiene un desplegable **Plegado** (el `FOLD` de NORMOS,
  aparte de la forma de onda) con tres modos para las cuentas por canal:
  *Doblar* (el de siempre), *Sin doblar: un solo barrido* (datos ya doblados
  por el equipo: eje lineal de −Vmax a +Vmax en N canales) y *Sin doblar: dos
  ramas* (espectro crudo ajustado entero, cada canal en su velocidad del
  triángulo, coherente con el doblado). La casilla **Invertir sentido** sirve
  a los equipos que barren de + a −. Sin doblar, cada punto es un canal y no
  un promedio de dos: el motor usa σ = √cuentas (no √(cuentas/2)) en el ajuste,
  el bootstrap y los perfiles, no re-dobla al ajustar el centro y, en un solo
  barrido, no lo ajusta (no interviene). El modo viaja en sesiones, plantillas,
  ajuste en serie, relajación global y comparación de espectros, y en el CLI
  (`--fold`, `--reverse-velocity`). Los `.JOB` con `FOLD=.FALSE.` se importan
  como un solo barrido (`V1` positivo = sentido invertido) y se exportan igual.
  - De paso: «Detectar centro», la serie, la relajación global y la
    comparación usaban siempre el doblado triangular aunque la forma de onda
    fuese senoidal; ahora respetan la de la ventana.
  - Al restaurar una sesión, la forma de onda y el plegado se fijan antes de
    cargar los datos (antes los datos quedaban preparados con el modo previo).
  - El modo headless lee los ficheros con el lector genérico (cabecera y pie).

- **Lector genérico de espectros (`core/spectrum_import.py`).** Primer paso
  para importar ficheros de cualquier equipo sin convertirlos antes. Sin
  formatos concretos: localiza el bloque de datos numéricos (lo anterior es
  cabecera y lo posterior pie, aunque tengan números), detecta separador y coma
  decimal, deduce el papel de cada columna (canal, velocidad, intensidad, error,
  o varias cuentas por línea) y el tipo de intensidad (cuentas, transmisión o
  absorción, en fracción o %). Sin cuentas, la σ sale de la columna de errores
  o se estima del ruido (segundas diferencias). Lee también el XML de WS5 y
  recoge los metadatos «clave: valor» y las fechas de cabecera y pie. Todo lo
  deducido se puede corregir con `ImportHints`, serializable: será el perfil
  de importación de cada equipo. No dobla ni ordena; aún no está conectado a la
  carga de la GUI (irá con el plegado explícito).

## v5.2.5 — Patrón del sextete de los momentos nucleares, como NORMOS

- **Patrón del sextete por defecto: el de los momentos nucleares, como NORMOS.**
  El patrón que Fitbauer usaba desde la v4.0.3 (±0.8385/±3.0835/±5.3285 mm/s a
  33 T), descrito como «posiciones publicadas de α-Fe», **no tiene fuente
  publicada**: son las constantes del simulador web del laboratorio, donde eran
  el patrón a 32.95 T, reetiquetadas en la v4.0.2 como el de 33.0 T. Su razón
  g1/g0 (0.5724) no es la de ningún par de momentos medido; la de NORMOS (0.5714)
  es la de Violet y Pipkorn (J. Appl. Phys. 42, 4339, 1971). Y el argumento de la
  v4.0.3 contra los momentos nucleares («un α-Fe lee 33.12 T») era circular: venía
  de reutilizar una calibración hecha con el patrón anterior. Ahora:
  - el defecto es `"normos"`; el anterior queda como `"legacy"` (alias
    `"alpha_fe"`) en el menú Convenios y en `--sextet-pattern`;
  - las calibraciones guardan su patrón; las locales que no lo dicen (anteriores
    a esta versión) se aplican convertidas (Vmax × 0.999623,
    `core.constants.convert_vmax`), también al cambiar de patrón, y la etiqueta y
    el informe lo indican. Las de la API web son las VMAX de NORMOS, ya con su
    patrón, y se aplican tal cual; solo se convierten las que la API marca
    `"legacy"` (guardadas con el ajuste antiguo de la propia web);
  - las sesiones sin patrón o con `"alpha_fe"` se cargan con el histórico y se
    reproducen exactamente; las preferencias antiguas pasan al nuevo defecto;
  - con la calibración convertida, el BHF de una muestra cambia < 0.01 % y δ, ΔEQ
    un −0.038 %; Fitbauer y NORMOS dan el mismo campo sin tocar nada.
  Documentación rehecha (`docs/calibracion_33T.md`, especificación del sextete,
  manuales ES/EN, ayuda en 8 idiomas, `CLAUDE.md`); `LINE_POS_33T`, la detección
  de mínimos y las figuras usan el patrón nuevo; el banco de validación ya no
  necesita el factor `BHF_SCALE_SITE`. Banco regenerado (432 casos, 6520
  comparaciones): la mediana del BHF baja uno o dos órdenes en casi todos los
  bloques (1er orden 4·10⁻⁵ → 6·10⁻⁶ T, textura 2·10⁻³ → 6·10⁻⁶ T, multisitio
  2·10⁻⁴ → 1·10⁻⁵ T) y los fallos de criterio de 745 a 711; solo el
  Hamiltoniano completo sube (8·10⁻⁴ → 1.4·10⁻³ T), dentro de la aproximación
  de SITE-1994. Valores *golden* recalculados: sus espectros
  son sintéticos generados con el histórico.
- **Los convenios que trae una sesión o un `.JOB` ya no se guardan como
  preferencia.** Solo lo elegido en el menú Convenios pasa a ser el defecto de los
  análisis nuevos. Antes, abrir una sesión antigua y cerrar el programa dejaba
  sus convenios como preferencia (con el patrón histórico, todos los análisis
  siguientes lo habrían usado sin elegirlo).
- Los cuatro espectros «de referencia» de `data_sample/` (α-Fe, hematita,
  siderita, magnetita) son sintéticos; la documentación ya no los presenta como
  medidas.

## v5.2.4 — Correcciones en la importación y exportación de `.JOB` de NORMOS

- **Al cargar otro espectro se vuelve a los convenios de Fitbauer** si los de
  NORMOS los puso un `.JOB` importado (aviso en la barra de estado). Los
  elegidos a mano en el menú Convenios y los que trae una sesión se respetan,
  y los del `.JOB` no se guardan como preferencia.
- **Aviso si W13 queda libre sin WID y W23 a la vez**: las anchuras de
  Fitbauer mezclan las de NORMOS y quedan una o dos variables más libres. El
  aviso de la relajación de Ising ya no pide elegir a mano el convenio de
  NORMOS, que se activa solo. Ayuda (8 idiomas) y manuales ES/EN al día.
- **Exportar a `.JOB` escribe las ligaduras (`NDEX`/`FACTOR`/`CONST`).**
  Antes se perdían. Se traducen las lineales —δ, ΔEQ, BHF, área, anchura de
  las líneas 3-4, razones de intensidad y W21— con la escala de cada
  parámetro (área por unidad de profundidad, WID = gamma1/W13); las razones
  de anchura de un sextete (gamma2/gamma3) no son lineales en W13/W23 y se
  omiten. Al importar, la misma escala se aplica a las ligaduras de WID, y
  W13/W23 de un sextete van a gamma3/gamma2 (estaban cruzados).
- **Importar un `.JOB` activa los convenios de NORMOS.** Patrón de líneas de
  los momentos nucleares, intensidades por área y su regla de relajación, en
  SITE y en DIST: el trabajo importado da los valores de NORMOS, con el BHF en
  su escala. Antes solo se avisaba, y el ajuste en la GUI usaba el patrón de
  α-Fe (BHF un 0.035 % más bajo, ~0.01 T a 33 T). El aviso dice ahora dónde se
  cambian. La documentación ya no recomienda `with sextet_pattern("normos")`
  alrededor del ajuste: `fit_discrete` impone el convenio del modelo.
- **Los `.JOB` de NORMOS se importan con intensidades por área.** D13/D23/D21
  son razones de ÁREA y pasan tal cual a int1/int2 con el convenio «área»
  (el de NORMOS), que la importación deja puesto. Con el de profundidad
  (int = D/W), liberar W13/W23 liberaba también int1/int2: dos variables de
  más por subespectro (en un trabajo real, 19 frente a 15). La exportación respeta el
  convenio del modelo.
- **Los `.JOB` de NORMOS se importaban con parámetros de más libres.** Solo
  se trasladaban las banderas `FIT` de ISO, QUA, BHF, WID y DEP; las de
  D13/D23/W13/W23 (y D21/W21, ETA, THE, PHI, BEX, GAX, `BKGFIT`) se
  ignoraban, y lo que el `.JOB` no menciona quedaba como estuviera en la
  sesión, libre por defecto. En NORMOS todo lo que no lleva `…FIT=.TRUE.`
  está fijo. Resultado: Fitbauer ajustaba un modelo con más variables
  (intensidades relativas, anchuras por par, pendiente del fondo). Ahora cada
  parámetro queda fijo salvo que su bandera lo libere; las razones de
  Fitbauer que mezclan dos parámetros de NORMOS (int1 = D13/W13…) se liberan
  si cualquiera de los dos lo está. Lo mismo para los nítidos de NORMOS-DIST.
  La exportación escribe ahora esas banderas en lugar de fijarlas siempre.
- `docs/normos_job*.md` y `core/normos_job.py` explican el doblado de NORMOS
  en prosa, sin citar su Fortran.
- **Banco de trabajos reales rehecho sobre los datos y el χ² de NORMOS.** El
  análisis tenía sesgos propios: el patrón de NORMOS lo anulaba durante el
  reajuste el del modelo (α-Fe; BHF un 0.035 % bajo), Fitbauer doblaba en el
  PFP continuo interpolando (Γ y área algo menores) y el χ² se calculaba con
  el promedio de cada par, la mitad del de NORMOS (el corte χ²ᵣ ≤ 2 era en
  realidad ≤ ~3.6). Ahora se dobla como NORMOS y su χ² coincide con el del
  `.RES` al ~1 %; se exige además que los datos doblados coincidan a 0.3 del
  ruido y que el NVAR del `.RES` sea el del `.JOB` (no editado después).
  Quedan 146 comparables (214 descartados por mal ajuste de NORMOS, 19 por
  no ver los mismos datos); Fitbauer iguala o mejora el χ² en los 146,
  mediana 1.40 → 1.38. Acuerdo mediano: δ 0.0006 mm/s, ΔEQ 0.0015, BHF
  0.0034 T, Γ 0.0014, profundidad 0.0001; 0.15–0.2σ de NORMOS sin sesgo, y
  lo que pasa de 3σ son ajustes en que NORMOS se paró antes del mínimo (el 1.08 → 0.81 de la v5.2.3 venía de parámetros
  sueltos de más). Entre los descartados, dos son mínimos locales de NORMOS
  que Fitbauer evita desde los mismos valores iniciales, confirmados con
  NORMOS arrancado en la solución de Fitbauer. El lector de `.RES` ya no
  pierde los finales con error pegado a «+-» o «***».

## v5.2.3 — Le Caër con campo, campo externo BEXT y más compatibilidad con NORMOS

- **Czjzek y Le Caër se eligen directamente en P(ΔEQ).** Le Caër salía en gris
  hasta marcar el sextete con campo y subir el BHF fijo, que arranca en 0. Ahora
  las dos formas se ofrecen siempre en P(ΔEQ) y al elegirlas se pone el campo
  que piden (Le Caër: sextete con 33 T si estaba en 0; Czjzek: dobletes).
- **`METHOD=5`/`7` de NORMOS-DIST se importaban como forma «Fija».** El aviso
  decía que leían la distribución de un fichero, pero el fichero spline guarda los subespectros
  (espectros de polvo de Blaes), no P. Ahora se conserva la forma del
  `DISTRI`; `METHOD=7` va con sextetes de campo fijo (33 T y aviso si el
  `.JOB` no trae BHF), y el aviso explica que el kernel de Fitbauer es de 1er
  orden salvo con «Le Caër».
- **La relajación de Ising de NORMOS (`IRELAX`) se importa.** Antes solo daba
  el aviso «no se traslada». Ahora el subespectro pasa a componente Blume–Tjon
  con ν = OME·10⁶/2, P = BHF/BSAT (o `BH0`) y el `BEXT` global, equivalencias
  ya validadas contra el binario de SITE. La ligadura sobre `OME` no se
  traslada (Fitbauer guarda log10 ν). Notas de NORMOS.
- **Los `.JOB` con VMAX negativo se abrían reflejados.** En NORMOS el signo de
  VMAX invierte el espectro; el importador tomaba su valor absoluto, así que
  esos trabajos se abrían como imagen especular y δ salía con el signo
  cambiado. Lo destapó el banco de trabajos reales: los 40 con VMAX < 0 tenían
  el doblado «distinto» del de NORMOS, y con el signo coinciden al nivel del
  ruido. Ahora se conserva el signo al importar y al exportar, con un aviso (y
  otro si el PFP es el superior, donde el manual de NORMOS dice que el
  convenio cambia).
- **Banco de trabajos reales: solo los ajustes de NORMOS que valen como
  referencia.** Rehecho el análisis (`analiza_jobs.py`) sobre los trabajos de
  `jobs/` y `jobs/pruebas_job/`: 564 `.JOB`, 407 ajustes distintos (mismo `.RES`
  = duplicado). Se descartan los 161 en que NORMOS no ajustó bien (χ² reducido,
  recalculado en su convenio, > 2), 2 en que los dos programas no ven el mismo
  espectro y 28 no analizables. En los 216 restantes Fitbauer, partiendo de la
  solución de NORMOS, llega al mismo χ² o a uno menor en 211; acuerdo mediano
  δ 0.0014 mm/s, ΔEQ 0.0021 mm/s, BHF 0.016 T, Γ 0.012 mm/s. Sustituye a las
  cifras anteriores (564 ajustes, 355 de 503), que contaban también los malos
  ajustes de NORMOS. README, notas de NORMOS y wiki.
- **Campo externo BEXT en la relajación Blume–Tjon.** Nuevo parámetro
  «Campo externo BEXT (T)» del componente Blume–Tjon, el `BEXT` de la
  relajación de Ising de NORMOS: el campo hiperfino se invierte con el espín y
  el aplicado no, así que los dos estados ven BEXT ± BHF. En el límite rápido
  el espectro colapsa a un sextete de campo BEXT (o BEXT + P·BHF) en vez de a
  una línea. Es un dato del experimento: fijo por defecto, y «Liberar todos» no
  lo suelta; con 0 no cambia nada. Validado contra la ecuación matricial de
  Blume. Ayuda (8 idiomas), manuales (anexo de relajación) e informes de
  cobertura.
- **Forma Le Caër (con campo).** El EFG aleatorio de Czjzek en sextetes con
  campo fijo, para fases magnéticas desordenadas (vidrios metálicos,
  nanocristalinos): malla en el acoplamiento con signo e²qQ/2, kernel de polvo
  exacto (EFG orientado al azar respecto al campo) y pesos de Le Caër, la
  marginal de Vzz con signo de un tensor de Czjzek (comprobada por Monte
  Carlo). Es el `DISTRI=4` + `METHOD=7` de NORMOS-DIST, que
  ahora se importa con esta forma y σ = √(STG² + DTQ²); antes, como histograma.
  Solo en P(ΔEQ) con campo fijo; σ con el control «σ Czjzek». CLI
  `--shape lecaer`. Ayuda (8 idiomas), manuales, `BHF_DISTRIBUTION`, notas de
  NORMOS e informes de cobertura. Los manuales recogen además la asimetría, la
  curtosis y el parámetro de Hesse–Rübartsch.
- **Parámetro de Hesse–Rübartsch.** El criterio de suavizado que imprime
  NORMOS-DIST, Σ(y − y_teo)²/Σy, sale en el informe, en el
  panel y en la cabecera del `.dat` exportado como `hesse_ruebartsch`
  (Σr²/Σσ², independiente de normalizar el espectro; ≈ χ²/N).
- **Asimetría y curtosis de P.** Como hace NORMOS-DIST, el panel «Estado y
  parámetros» y el informe dan, junto a la media, la anchura y la moda, la
  asimetría y la curtosis en exceso de la distribución (0 para una gaussiana).
  Sirven para ver de un vistazo si P se aparta de una gaussiana (p. ej. la cola
  de un Czjzek). `distribution_moments` las devuelve como `skew` y `kurtosis`.
- **La gaussiana de NORMOS-DIST no tiene la anchura STG.** El manual de
  WinNormos (§2.3.2) dice que en toda distribución de forma fija NORMOS
  ensancha STG con el paso de la malla, σ = √(STG² + DTX²), como vimos con la
  sonda del Czjzek. Los ajustes del banco J1 (DTB = 1 T) lo confirman: σ
  1.801/3.163/5.112 frente a √(STG²+1) = 1.803/3.162/5.099. Al importar un
  `.JOB` con `DISTRI=2` y STG el aviso daba «STI/STG no se traslada; usa el
  perfil Voigt», que es falso para la gaussiana: ahora da la σ equivalente.
  Ayuda (8 idiomas) y notas de NORMOS.
- **Validación: la σ de referencia del banco J/L era demasiado pequeña.** Además
  de usar STG en vez de √(STG² + DTB²), el parser de la tabla de áreas de
  `serie_J.py` descartaba las filas sin «I» en la columna del gráfico (las colas
  con P < 0.5) y truncaba la verdad (3.07 en vez de 3.162). Corregido, coincide
  con la σ que imprime NORMOS en los 32 casos de un bloque. Recalculados
  `resumen.csv` y los informes: el sesgo de σ del histograma en J1 baja de
  +0.17…+0.40 a +0.03…+0.33 T, y la forma gaussiana recupera σ a ≤0.02 T.

## v5.2.2 — Czjzek de NORMOS, mallas en sus nodos y ponderación con la σ de los datos

- **σ y ΔEQ₀ de Czjzek se pueden fijar.** Nuevos controles «σ Czjzek» y
  «ΔEQ₀ ordenado» en el panel (solo con las formas de Czjzek): dan el arranque
  del ajuste, recogen los valores ajustados y, con su «Fijo», no se ajustan.
  Así se reproduce un STG fijo de NORMOS: el importador pone σ = √(STG² + DTQ²)
  en el control y lo fija si el `.JOB` trae `STGFIT=.FALSE.`. Se guardan en la
  sesión. CLI: `--czjzek-sigma`, `--czjzek-delta0`, `--fix-czjzek-sigma`,
  `--fix-czjzek-delta0`.
- **El estilo de gráfico «clásico» heredaba el anterior.** No define
  parámetros de matplotlib, así que tras «publicación» se quedaban la letra
  serif, los ticks hacia dentro y el marco de la leyenda. Al cambiar de
  estilo, todo lo que algún estilo modifica vuelve antes a su valor por defecto.
- **Errores de los globales en 2D aunque se agote el presupuesto.** Si el
  bucle externo agotaba sus evaluaciones, los globales del histograma 2D se
  quedaban sin error; ahora la jacobiana se calcula en el mejor punto por
  diferencias centradas. Con el optimizador convergido se sigue usando la
  suya, que en 2D es estable (el ajuste interno es lineal). Esa fase, en 1D y
  en 2D, se muestra en la barra de progreso con su propio tope.
- **Gaussiana, VBF, Binomial y Fija ponderan con la σ de los datos.** El
  histograma, el Czjzek y las formas 2D ya lo hacían; estas cuatro ajustaban
  con todos los canales pesando igual. Con la σ de conteo los canales con
  menos cuentas pesan menos, y los errores y la covarianza de la media y la
  anchura de P quedan en la misma escala para todas las formas. **Cambian
  ligeramente los resultados de esas formas.**
- **La malla importada de NORMOS-DIST no coincidía con la suya.** NORMOS
  calcula los subespectros en los nodos QUA + k·DTQ (o BHF + k·DTB…); el
  importador pasaba ese rango como bordes y Fitbauer pone los nodos en los
  centros de los bins, así que quedaban desplazados medio paso y con un paso
  (NSB−1)/NSB del de NORMOS (0.173 en vez de 0.18 con NSB = 25). Ahora los
  bordes van medio paso por fuera y los centros caen en los nodos. Para que
  quepa, `bmin`/`bmax` admiten 4 decimales y un mínimo algo por debajo de 0
  (−10 T en BHF, −2 mm/s en ΔEQ); los rangos por defecto no cambian.
  **Cambian los resultados de los `.JOB` de DIST importados.**
- **Segfault al terminar la suite en CI** (exit 139 en 6 de 9 ejecuciones):
  los tests pasaban y el proceso moría al apagar Python, al destruir PySide6
  los objetos Qt en desorden. La sesión de pytest cierra ahora los widgets y
  sale con su propio código.
- **El Czjzek de NORMOS se importa como forma Czjzek.** Una sonda del binario
  de NORMOS-DIST (09.09.1993, `DISTRI=4` con `METHOD=6`) muestra que usa
  exactamente la misma P ∝ ΔEQ⁴·exp(−ΔEQ²/2σ²) que la forma «Czjzek» de
  Fitbauer —exponente 4.000 y residuos al nivel del redondeo de su tabla—, con
  σ² = STG² + DTQ²: NORMOS ensancha su STG con el paso de la malla (σ al 1e-5
  con DTQ de 0.06 a 0.36; no depende de QUA ni de WID). Los `.JOB` con
  `DISTRI=4` y `METHOD=6` se importan ahora con la forma Czjzek y un aviso con
  el σ equivalente (antes, como histograma). Con otro `METHOD`, o con sextetes
  de campo fijo, siguen como histograma. Test con la tabla de pesos de NORMOS.

## v5.2.1 — informes y exportación de distribuciones, forma de Czjzek y matriz de correlación

- **Media y anchura de P rotuladas como tales.** En el panel, la matriz de
  correlación y el informe, ⟨ΔEQ⟩ y σ(ΔEQ) pasan a «⟨ΔEQ⟩ media de P» y
  «σ(ΔEQ) anchura de P»: no son controles del panel sino momentos de la
  distribución ajustada, y se confundían con parámetros. El panel muestra
  también la σ de cada gaussiana (`vbf{i}_sigma`) junto a su μ, para
  compararlas (en la Gaussiana coinciden casi con la media y la anchura de P).
- **Correlaciones como matriz de colores.** El panel «Estado y parámetros»
  muestra la matriz de correlación como tabla: filas y columnas son los
  parámetros, rojo si r > 0 y azul si r < 0, más intenso cuanto mayor |r|,
  negrita si |r| ≥ 0.95; se lee sin leer números. El informe lleva la misma
  matriz (lista de parejas si hay más de 12 parámetros) y el PDF, su mapa de
  calor.
- **Errores de los globales de las distribuciones inestables.** La
  covarianza de δ, ΔEQ, Γ y κ salía de la jacobiana que deja `least_squares`,
  con paso ~1e-8: a esa escala manda la tolerancia del ajuste interno de P, y
  la derivada respecto a Γ cambiaba ×3.6 entre ajustes casi idénticos (σ(Γ) y
  sus correlaciones con ella). En 1D se recalcula al final por diferencias
  centradas con paso de una milésima del rango, en los mismos ajustes que dan
  la sensibilidad de los momentos de P.
- **Informe de P(ΔEQ)/P(IS): la malla se rotulaba «(BHF)».**
- **Correlaciones en «Estado y parámetros» y en el informe.** El panel solo
  daba la correlación máxima y las parejas con |r| ≥ 0.95, y en modo
  distribución nada. Ahora lista todas las parejas con |r| ≥ 0.5, de mayor a
  menor (⚠ ≥ 0.95, ! ≥ 0.8), y si no hay ninguna da la máxima; el informe
  añade la misma tabla.
  - Discreto: entre todos los parámetros libres, incluidos vmax, el centro y
    σ Voigt cuando se ajustan (antes quedaban fuera).
  - Distribución: entre los globales refinados (δ, ΔEQ, Γ, κ) y la **media y
    la anchura de P**, que llevan ahora su error. Con P reajustada en cada
    punto: cov(m, g) = D·C y cov(m) = C_int + D·C·Dᵀ, con D la sensibilidad
    de los momentos a cada global (diferencias centradas, 2n ajustes internos
    al final) y C_int de las réplicas Monte Carlo del histograma o de la
    covarianza de los parámetros de la forma (nuevo `moment_cov` del
    resultado). Comprobado contra el ajuste conjunto de todos los parámetros
    (σ_P–Γ: −0.93 frente a −0.94).
  - El panel de estado en modo distribución ponía el RMS como «χ²red» y dof,
    AIC y BIC a 0 (también en el historial de ajustes): ahora da la bondad
    real y los globales con su σ.
  - La ayuda y los manuales dejan de mencionar la correlación antisimétrica,
    retirada del diagnóstico del residuo.
- **Formas de Czjzek para P(ΔEQ).** Dos formas paramétricas nuevas para la
  distribución de |ΔEQ| de sólidos desordenados (vidrios, amorfos), solo en
  P(ΔEQ) con dobletes:
  - **Czjzek**: gradiente de campo aleatorio (Czjzek et al. 1981); las 5
    componentes del tensor son gaussianas y ΔEQ/σ sigue una χ de 5 grados de
    libertad, P ∝ ΔEQ⁴·exp(−ΔEQ²/2σ²): asimétrica, cero en el origen, moda
    en 2σ. Se ajusta σ.
  - **Czjzek extendido** (Le Caër–Brand 1998): aleatorio sobre un entorno
    ordenado de norma ΔEQ₀, χ no central de 5 grados de libertad; tiende a
    una gaussiana con ΔEQ₀ ≫ σ. Se ajustan σ y ΔEQ₀.

  Residuos ponderados con la σ de los datos, errores de σ y ΔEQ₀ por la
  jacobiana, varios arranques, κδ y nítidos. En el panel, el informe, la
  cabecera del `.dat` exportado, la sesión y el CLI (`--shape czjzek` /
  `czjzek-ext`). Ayuda (8 idiomas), `BHF_DISTRIBUTION`, README y manuales. El
  importador de NORMOS sigue leyendo `DISTRI=4` como histograma (no se ha
  comprobado que la parametrización coincida) y su aviso lo dice.
- **Japonés y chino en gráficos e informes PDF.** matplotlib solo usaba
  DejaVu, que no tiene kanji ni hanzi: los rótulos del gráfico y los informes
  PDF en `ja` y `ch` salían con cuadros vacíos. Ahora la familia activa lleva
  como respaldo por glifo la primera fuente CJK instalada (Noto Sans CJK,
  Yu Gothic, Microsoft YaHei, Hiragino…; serif con el estilo «publicación»).
  Además, la tipografía del estilo de gráfico guardado se aplica al arrancar
  (antes solo al cambiarlo en el menú).
- **Diagnóstico del residuo en el ajuste discreto.** El panel de información
  y el informe leían la autocorrelación lag-1, el test de rachas y una
  «correlación antisimétrica» que nada calculaba desde que se retiró la
  interfaz Tk: el panel mostraba `nan` y la sección del informe no salía
  nunca. El motor discreto los calcula ahora (sobre los residuos normalizados,
  en orden de velocidad) con las mismas funciones que la distribución, que
  pasan a `core/residual_diagnostics.py`. La correlación antisimétrica se
  retira: reflejaba el residuo respecto al centro del eje, y con δ ≠ 0 las
  líneas no son simétricas respecto a ese punto. Los umbrales de la tabla se
  escriben «∉ [−0.35, 0.35]» en lugar de «\|·\| > 0.35», que rompía la
  tabla del PDF.
- **Aviso de P(ΔEQ) con Γ libre.** El panel avisaba de P(IS) con Γ libre pero
  no de P(ΔEQ) con dobletes, donde la compensación es igual de fuerte (en
  espectros sintéticos con P gaussiana, correlación σ–Γ de −0.90 a −0.95 y
  error de σ unas 3 veces mayor; con P(BHF), −0.5 a −0.7). Nuevo aviso con su
  sección de ayuda (`#quad-gamma`) en 8 idiomas; no salta con la opción de
  sextetes de campo fijo, donde Γ sí se separa.
- **Informes de distribución.** En modo distribución, el informe completo y el
  reducido (Markdown y PDF) mostraban el componente discreto de los paneles —un
  sextete que no formaba parte del ajuste—, un RMS que era el del modelo
  discreto y la figura del espectro, y nada más. Ahora cuentan el ajuste hecho:
  montaje (modo, forma, regularizador, α, malla); bondad (N, χ², k, ν, χ²ᵣ,
  AIC y BIC con la misma definición que el discreto, para poder comparar
  modelos, RMS, autocorrelación lag-1 y test de rachas del residuo);
  parámetros globales con su σ y si se refinaron (δ corregido si hay
  calibración); la distribución (media, σ, moda, gaussianas VBF/2D,
  binomial); los componentes nítidos con su profundidad ajustada, y avisos
  (peso acumulado en el borde de la malla, que se calculaba pero no se
  mostraba en ningún sitio, y el aviso del panel). Los PDF añaden la figura
  de P(x) con su banda o el mapa 2D del ajuste actual (antes, el del último
  diálogo 2D abierto, aunque fuera de otro ajuste). Glosario sin los
  parámetros exclusivos del discreto y con P(x), α, κ, k y ν. 8 idiomas.
- **Exportar los datos de la distribución.** Botón «Guardar datos…» en los
  diálogos de P(x) y del mapa 2D, y **Archivo → Exportar distribución…**:
  TSV con la variable, P normalizada, σ de P (banda Monte Carlo), el peso y las
  curvas δ(x)/ΔEQ(x) con su σ; en 2D, una fila por celda. La cabecera resume
  forma, α, χ²/ν/χ²ᵣ/AIC/BIC y los globales con sus errores.
- **«Guardar ajuste…» en modo distribución exportaba el modelo discreto** de
  los paneles en lugar de la curva de la distribución, y en 2D solo la marginal
  de un eje. Ahora exporta el modelo ajustado y el mapa completo.
- **Anexo de espesor corregido.** Describía para el modo distribución una
  transformada inversa con refinado de C que nunca se implementó; ahora dice
  que las distribuciones suponen absorbente delgado. Además el selector tiene
  tres opciones (no dos) y la integral de transmisión completa sí existe en el
  ajuste discreto, al contrario de lo que decía su nota.
- **Aviso de absorbente grueso en distribución.** Con «Absorbente» en grueso o
  integral de transmisión, el ajuste de distribución se hacía en silencio como
  delgado (la corrección no está implementada ahí). El panel de distribución lo
  avisa ahora, con su sección en el capítulo de avisos de la ayuda (8 idiomas).
- **La elección de α describe lo que hace la GUI.** La ayuda (8 idiomas), los
  README, `BHF_DISTRIBUTION(_EN).md` y el anexo matemático del manual decían
  que la L-curve proponía tres valores (codo, «compromiso» y GCV) con una
  gráfica de χ² reducido y un botón «Guardar tabla»; eso era de la interfaz Tk.
  El diálogo marca el codo (curvatura de Menger) y se elige otro α con un clic.
  El anexo 2D describía una L-surface (αB, αQ) que la GUI no tiene: ahora explica
  cómo elegir αB/αQ a mano, y se retira su figura ilustrativa. La ayuda 2D
  ofrecía además una exportación TSV del mapa que no existe: el diálogo guarda
  la figura y la malla numérica la escribe el CLI.

## v5.2.0 — distribuciones P(ΔEQ)/P(IS), binomial de NORMOS, formas 2D y bandas de error

- **Documentación pública al día.** `BHF_DISTRIBUTION(_EN).md` reescritos:
  P(IS) y los núcleos de cada modo, formas (gaussiana, VBF con cotas de σ,
  binomial, fija) también en 2D, MaxEnt, anclaje de bordes, física del núcleo,
  refinado global, banda 1σ y curva de correlación, avisos del panel y CLI con
  `--pair`, binomial y cotas σ. Decían que la corrección de espesor funcionaba
  en modo distribución; no está implementada y ahora lo dicen. README,
  `docs/architecture*.md` y `gui/README.md` con los módulos nuevos; fuera los
  restos de Plotly (`gui/README.md`, `docs/user-flows*.md`). El generador del
  wiki (`scripts/build_wiki.py`) lleva los ejemplos nuevos de la CLI y remite
  al anexo de línea de comandos del manual en español.
- **Etiqueta de la polarización de Blume–Tjon.** En un componente Blume–Tjon
  el control salía rotulado «slider.s_relax_polarization» en los ocho idiomas
  porque faltaba la clave. Nuevo test: todo parámetro de componente tiene
  etiqueta en los 8 catálogos.
- **pytest ya no se queda colgado al terminar.** Tras el resumen, el proceso
  seguía al 100 % de CPU y acumulando memoria hasta que el sistema lo mataba
  (en CI, timeout con todos los tests en verde). Dos fugas de widgets, vistas
  con gdb en `PySide::destroyQCoreApplication`, que al salir destruía uno a uno
  los ~64 000 widgets que seguían vivos:
  - El fixture `make_window` hacía `deleteLater()` + `processEvents()`, pero
    `processEvents()` no ejecuta los `DeferredDelete`: ninguna ventana se
    destruía en toda la sesión. Ahora se vacían con `sendPostedEvents`.
  - Los 16 controles de parámetros que el tipo de componente no coloca en el
    grid (Kündig, textura, relajación, Néel…) se creaban sin padre y quedaban
    como ventanas huérfanas que no se destruían con la ventana: 160 por
    ventana, también en la aplicación real. Ahora nacen con el panel como
    padre.
- **Banda 1σ de P(x) en el gráfico de la distribución, con check.** La ayuda
  decía que tras el ajuste se dibujaba una banda 1σ alrededor de P, pero
  `weight_sigma` no se usaba en ningún gráfico. Además, esa σ (covarianza
  linealizada) ignora P ≥ 0: con picos rodeados de bins a cero salía de 2 a 16
  veces más ancha que la dispersión real de reajustes con ruido (sin cotas sí
  coincide con el Monte Carlo al 1 %). La banda que se dibuja ahora sale de un
  Monte Carlo paramétrico en `fit_hyperfine_distribution(band_replicas=…)`: se
  re-resuelve el mismo problema acotado sobre el modelo más ruido σ·√χ²_ν
  (TV repite su IRLS en cada réplica; congelar los pesos la estrechaba ~2×) y
  se guarda la σ de la P normalizada (`probability_sigma`). Validada contra
  reajustes completos (cociente 1.02–1.06 con Tikhonov y TV). La GUI la pide
  solo en el ajuste final del Histograma (100 réplicas: ~0.05 s Tikhonov,
  ~0.5 s TV). El check «Banda 1σ de P» la oculta y se recuerda. Ayuda (8
  idiomas) y manual (es/en, capítulo y anexo matemático) explican qué mide y
  que es bin a bin. `weight_sigma` se conserva sin cambios.
- **Curva de correlación δ(x)/ΔEQ(x) en el gráfico de la distribución.** Con
  una pendiente κ distinta de 0, el diálogo «Ver distribución…» dibuja en un
  eje derecho la recta que aplicó el kernel: δ(ΔEQ) en P(ΔEQ) (Rancourt–Ping),
  δ(H) y ΔEQ(H) en P(BHF), ΔEQ(IS) en P(IS). Lleva banda 1σ cuando el global o
  la pendiente se refinaron: la covarianza sale de la jacobiana del bucle
  externo en el óptimo (`global_parameter_covariance`), y la banda propaga
  σ_δ, σ_κ y su covarianza (`correlation_curve`). La leyenda da κ ± σ, o «fija»,
  o «sin σ» si el refinado agotó sus evaluaciones. Continua donde P tiene peso
  (≥ 2 % del máximo) y punteada fuera; el eje se escala a esa zona. Un check la
  oculta y la elección se recuerda. El resultado guarda la referencia de la
  correlación (`slope_ref`: media de la malla, o el valor sin vecinos en la
  binomial) y, en memoria, la variable, los globales finales y su covarianza.
  Ayuda (8 idiomas) y manual (es/en) actualizados.
- **Cotas de la anchura σ en las formas Gaussiana y VBF (1D y 2D).** Hasta
  ahora σ solo estaba limitada por dentro, entre 0.001 (¼ de paso en 2D) y la
  anchura del rango, y con VBF de varias componentes una gaussiana podía
  colapsar en un pico o ensancharse hasta comerse el fondo. El panel muestra
  `σ mín`/`σ máx`, comunes a todas las gaussianas y en unidades de la
  variable; en 2D hay un par por eje. 0 = «auto», el comportamiento anterior.
  Las cotas se validan antes del ajuste (máx > mín; una mín sola, menor que
  el rango), se guardan en la sesión (`dist_vbf_sigma_min/max[_y]`) y
  vuelven a auto al cambiar la variable del eje. El informe muestra las
  cotas efectivas y la tabla de componentes VBF da μ y σ en la unidad de la
  variable (decía T siempre). El resultado las expone (`vbf_sigma_bounds`,
  `vbf2d_sigma_bounds`) y la CLI admite `--vbf-sigma-min/--vbf-sigma-max` y
  `--vbf-sigma-min-y/--vbf-sigma-max-y`. Figuran también en el diálogo de
  límites, la ayuda de los 8 idiomas y el manual (es/en). Los mensajes de
  `core/validation.py` pasan a `tr()` (`valid.*`).
- **Avisos del motor de distribuciones traducidos.** Las notas que acompañan
  al ajuste 2D (grados de libertad altos, malla con más pesos que canales,
  gaussiana en el borde de la malla, mapa IS–ΔEQ no único con dobletes) y el
  error de cotas σ de `vbf_sigma_bounds` estaban en español fijo; ahora usan
  `tr()` (`bhf.note_*`, `bhf.vbf_sigma_order`). La nota de los dobletes dice
  qué se compensa (σ IS, σ ΔEQ y ρ) en vez de «σ, σ y ρ».
- **Botones estándar de Qt en el idioma de la interfaz.** «Cancel», «Yes»,
  «Open» y los diálogos de fichero salían en inglés en los ocho idiomas
  porque nunca se instalaba el traductor de Qt; ahora se carga el
  `qtbase_<idioma>.qm` que trae PySide6 (sin error si falta). El informe
  muestra el perfil de línea traducido en vez del valor interno.
- **README_ES** recupera las secciones «Modos de ajuste» y «Estructura del
  proyecto». En los dos README, el ajuste discreto admite hasta diez
  componentes (decían tres), Γ es FWHM (decía HWHM) y se citan P(IS) y los
  modos 2D. `CLAUDE.md` ya no habla de tres idiomas ni de tres componentes.
- **La CLI de distribuciones admite las tres parejas 2D** de la GUI con
  `--pair bhf-quad|delta-quad|bhf-delta`. Los rangos por defecto de la
  segunda variable son los de la GUI (ΔEQ −1…1 con campo y 0…3 sin él; IS
  −1…2), y los ficheros de ejes se nombran por variable
  (`*_delta_axis.dat`…). La ayuda (`-h`) lleva las tildes que le faltaban y
  el anexo «Herramientas de línea de comandos» del manual (es/en) lo explica.
- **`EDGE_OUTLIER_SIGMAS` era una constante muerta** que decía 8 σ, mientras
  `edge_outlier_trim` aplicaba 25 σ por defecto. Ahora vale 25 y es el valor
  por defecto de la función, junto a `EDGE_OUTLIER_REL_DROP` (20 %). Sin
  cambio de resultados.
- **Mensajes de `core/` que ve el usuario, traducidos.** El progreso del
  ajuste (fases DE, arranques, bootstrap, verosimilitud perfilada), los
  errores al cargar CSV/WS5 y los 26 avisos de importación de `.JOB` de NORMOS
  usan `tr()` (`mossbauer_i18n` no depende de Qt). Se conservan los tokens
  técnicos (`METHOD=8`, `NSB=…`, `PFP=`…) y los tests los comprueban a ellos
  en vez de palabras españolas. Nuevo test: cada clave usa los mismos
  marcadores `{…}` en los 8 catálogos y ninguno se llama `key` (chocaba con
  el primer argumento de `tr()`).
- **Diálogo de límites de parámetros en los 8 idiomas.** Sus etiquetas
  vivían en el propio diálogo solo en es/en/fr, y en alemán, portugués, ruso,
  japonés y chino caían al español. Pasan a los catálogos (`plimit.*`), con
  etiqueta también para los 11 parámetros que mostraban solo su nombre
  técnico (η, φ, θγ, φγ, polarización, curvaturas, Γ fuente, FSO, AKS).
- **Informes Markdown/PDF en el idioma activo.** El informe completo, el
  reducido, sus PDF, el glosario, los mensajes de guardado y «Copiar
  resultados» estaban escritos en español fijo (149 claves `rep.*` nuevas).
  La fuente de σ se traduce al mostrarla; su valor interno no cambia. El test
  que comprueba que las claves `tr()` existen cubre también el atajo `_r()`
  de los informes, y otro genera los dos informes en los 8 idiomas.
- **Interfaz sin textos fijos en español.** Diálogos (ajuste global Néel,
  batch, tendencias), barra de estado, registro del diálogo web, filtros de
  fichero, etiqueta del fichero y de la calibración, temas de color, leyenda
  «Nítido», mensajes de L-curve y de P fija pasan por `tr()` con 50 claves
  nuevas en los 8 idiomas. El título por defecto del `.JOB` exportado queda
  en inglés (va en un fichero ASCII).
- **Ayuda en alemán, ruso, japonés y chino retraducidas y alineadas** con la
  española, igual que la francesa: los ocho idiomas tienen ya los mismos 32
  capítulos en el mismo orden (el test lo exige para todos). El texto por
  defecto de la ruta de configuración en la ayuda se traduce también a esos
  cuatro idiomas (antes salía «(settings)»).
- **Ayuda en francés retraducida y alineada** con la española: los 32
  capítulos en el mismo orden (los identificadores «grupo.posición» de los
  enlaces «Más información…» apuntan ya al capítulo correcto), con los nombres
  de menú de la interfaz francesa y «pliage» como en ella. La ayuda inglesa
  decía «Show difference» donde el menú pone «Show residual», y la de
  «Novedades» (es/en/pt) aún hablaba de δ2/δ3 en los presets «Ligar».
- **Ayuda en portugués al día con la española**: NORMOS (.JOB), ajuste
  global Néel, P(ΔEQ), P(IS) y 2D retraducidos; añadidos parámetros
  compactos, cómo dobla Fitbauer, parámetros visibles por componente,
  polarización Blume-Tjon, anclaje de bordes y referencia de la CLI; fuera la
  sección duplicada de «Exportar relatório». Corrige el preset 3:2:1
  (int1=3, int2=2, int3=1), los ocho idiomas y el ajuste global Néel. La
  ayuda de los presets «Ligar δ/Γ1» (es/en/pt) ya no habla solo de s2 y s3.
- **La ayuda de «Folding» ya no se contradice** (es/en/pt): decía que se
  quitan siempre el primer y el último punto doblado y, más abajo, que los
  bordes ya no se recortan por sistema. Lo cierto es lo segundo: solo se
  recortan los extremos anómalos, con el mismo número n por lado. También
  `docs/folding*.md` decían `EDGE_TRIM_DEFAULT = 1`.
- **«Ligar δ» y «Ligar Γ1» atan todos los componentes activos** al
  componente 1. Solo actuaban sobre los componentes 2 y 3, aunque el modelo
  admite hasta 10.
- **P(ΔEQ) y P(IS) dibujaban sextetes.** Había dos causas:
  - En modo distribución la vista previa seguía simulando el modelo discreto
    de los componentes (ocultos): al tocar cualquier parámetro aparecía el
    sextete por defecto del componente 1, y tras un ajuste el refresco lo
    sustituía. Ahora redibuja el último ajuste de distribución o solo los datos.
  - El kernel de P(ΔEQ)/P(IS) eran sextetes al «BHF fijo» del panel, 33 T por
    defecto.
- **P(IS) usa siempre B = 0** (singletes o dobletes con el ΔEQ global), como
  el METHOD=8 de NORMOS-DIST, y avisa de que con Γ libre la distribución se
  confunde con la anchura de línea. Las sesiones antiguas de P(IS) con BHF > 0
  se ajustan ahora sin campo.
- **P(ΔEQ) y P(IS, ΔEQ) usan dobletes.** Los sextetes con campo fijo quedan
  como opción avanzada («Sextete con campo fijo»), con aviso de que el kernel es
  de primer orden. Las sesiones antiguas sin la clave la activan si guardaban
  BHF > 0, para reproducir el ajuste. La sesión de ejemplo
  `sintetico_dist_deq` (dobletes) se ajustaba con sextetes a 33 T; ahora
  recupera ⟨ΔEQ⟩ = 0.87 mm/s (verdad 0.85).
- **El panel de distribución enseña solo lo que se usa**:
  - Título y pestaña con la distribución activa (P(BHF), P(ΔEQ), P(IS),
    P(x, y)); «log10 α» sin el «BHF» fijo; la ventana del resultado de P(IS)
    ya no dice P(BHF).
  - «2D» deja de ser una forma elegible en los modos 1D (ajustaba BHF-ΔEQ
    aunque el modo dijera P(IS)); los modos 2D tienen sus propias formas.
  - La física del kernel (1er orden/Hamiltoniano/fuente polarizada) solo
    aparece con P(BHF) e Histograma, que es donde se usa; δ global queda
    inactivo en P(IS).
  - Pendientes de correlación con su significado y unidades: dδ/dH y dΔEQ/dH
    en P(BHF), dδ/dΔEQ (Rancourt–Ping) en P(ΔEQ), dΔEQ/dδ en P(IS) y ninguna
    en 2D. Vuelven a 0 al cambiar de variable.
- **Cada variable recuerda su malla**: al pasar de P(BHF) a P(IS) los límites
  se recortaban (0–2.5 mm/s, sin IS negativos) y al volver quedaba una malla de
  0–2.5 T. Los valores iniciales son los de la CLI (BHF 0–50 T, ΔEQ 0–3 mm/s,
  IS −1–2 mm/s). El eje ΔEQ de P(BHF, ΔEQ) admite valores negativos (es el
  corrimiento 2ε de un sextete).
- **Binomial de vecinos al estilo NORMOS-DIST** (`DISTRI=3` con `CONC`). La
  forma «Binomial» repartía una binomial de nbins−1 ensayos sobre la malla, sin
  relación con ningún número de vecinos. Ahora: n vecinos (12 por defecto, como
  NORMOS), concentración de soluto c y n+1 subespectros en «valor sin vecinos +
  k·cambio por vecino» con pesos C(n,k)·cᵏ·(1−c)ⁿ⁻ᵏ; se ajustan amplitud,
  valor sin vecinos y cambio por vecino, y la concentración es dato salvo que
  se libere. Los pesos coinciden con los del binario de DIST (sonda en DOSBox,
  CONC = 50 %). Vale para BHF, ΔEQ e IS, admite las correlaciones y se
  representa como barras. En la CLI: `--binomial-conc`,
  `--binomial-neighbors`, `--binomial-start`, `--binomial-step` y
  `--fit-conc`; el importador de `.JOB` traslada `CONC`, `BHF` y `DTB`.
- **Formas Gaussiana y VBF en las distribuciones 2D.** Los modos 2D solo
  admitían el histograma regularizado. Ahora el selector ofrece Histograma (el
  de siempre; las sesiones con forma «2D» lo siguen cargando), Gaussiana (una
  gaussiana bivariante: μx, μy, σx, σy y correlación ρ) y VBF (N gaussianas
  bivariantes, una por sitio), sin α. ρ generaliza las pendientes κ del 1D
  (κ = ρσy/σx más una anchura propia σy√(1−ρ²)). δ, ΔEQ y Γ libres se ajustan
  dentro del mismo problema que las gaussianas: en un bucle externo, como el
  del histograma, el ruido de convergencia del ajuste interno impedía mover δ
  y Γ. Con jacobiano analítico tarda unos segundos. Informe con la tabla de
  gaussianas; en la CLI, `--dist-2d --shape gaussiana|vbf`.
- **Aviso: P(IS, ΔEQ) con dobletes no es única.** El espectro solo ve las
  líneas δ ± ΔEQ/2, así que σ IS, σ ΔEQ y ρ se compensan (vale también para el
  histograma 2D). El panel lo avisa y remite a P(ΔEQ) con κδ. Con campo (pares
  con BHF) los parámetros se recuperan bien.
- En los modos 2D, un δ libre se refinaba aunque IS fuera un eje del mapa.
- El kernel 2D se construye vectorizado por línea (mismo resultado, bit a
  bit; unas 4 veces más rápido).
- **Los avisos del panel de distribución enlazan a su explicación.** Cada
  aviso (P(IS) con Γ libre, P(ΔEQ) con sextetes de campo fijo, P(IS, ΔEQ) con
  dobletes) termina en «Más información…», que abre la ayuda en la sección que
  lo explica en detalle: por qué ocurre, cuándo es válido y qué hacer. Capítulo
  nuevo «Avisos de las distribuciones» en los ocho idiomas; la ayuda admite
  anclas `[[#id]]` y `on_help(chapter="grupo.n#id")`.
- **El mapa 2D bajo el espectro no se refrescaba** tras un segundo ajuste 2D:
  con la misma disposición, el refresco incremental del gráfico solo
  reescribía las curvas y dejaba el heatmap del primer ajuste. Ahora un mapa
  nuevo reconstruye la figura.
- **Los ajustes de distribución con globales o nítidos libres parecían no
  terminar.** El tope del bucle externo (`max_nfev=60` de `least_squares`) no
  contaba las evaluaciones de la jacobiana: con un nítido el histograma 2D
  hacía 230–360 ajustes internos mientras la barra marcaba 60/60, y con VBF 2D
  (segundos por evaluación) podía irse a decenas de minutos. Ahora el tope
  cuenta todas las evaluaciones (25 por parámetro libre + 25), la barra lo
  refleja y, si se agota, se usa el mejor punto evaluado (magnetita con un
  nítido: 151 ajustes en lugar de 229, RMS 0.5 % mayor).
- «Cancelar» responde durante un ajuste VBF 2D: antes solo se atendía entre
  evaluaciones externas, que en VBF 2D duran hasta 12 s.
- **«Cancelar» se perdía durante el escalado global automático (DE)** del
  ajuste discreto, activo por defecto: la pasada DE capturaba cualquier
  excepción, también la de cancelación, y el ajuste terminaba y se aplicaba.
  Con la pre-pasada DE la cancelación llegaba, pero un paso más tarde.
- **`--scan-alpha` de la CLI de distribución barría otro modelo**: omitía
  `--edge-anchor`, `--d13/--d23`, `--kernel-treatment/--kernel-eta` y la fuente
  polarizada, así que el α sugerido por la L-curve no correspondía al ajuste.
  Ahora cada punto del barrido es el mismo ajuste cambiando solo α.
- **El manual en español tiene ya el anexo de la línea de comandos**, que solo
  existía en inglés. El anexo (en los dos idiomas) se ha puesto al día: estaba
  en v4.15 y le faltaban P(IS), la binomial de NORMOS, la física del kernel
  (Hamiltoniano, fuente polarizada, D13/D23), `--edge-anchor`, las formas
  gaussianas en 2D, los convenios de NORMOS, `--export-job`, `--src-frac` y
  `--line-asym`.
- **Los anexos del manual son la única fuente de la matemática.** Se retiran
  los `.tex`/`.pdf` sueltos de `docs/` (manual matemático, relajación, espesor,
  P(IS), 2D y sus traducciones de junio), que iban por detrás de los anexos, y
  `make_appendices.py`, que al regenerar borraba lo editado en los anexos (y en
  el manual inglés los sustituía por texto en español). La ayuda y los `.md`
  remiten ahora al anexo correspondiente del manual.
- **La ayuda en inglés vuelve a estar completa y en el mismo orden que la
  española.** Se había quedado en una versión anterior: en unos quince
  capítulos tenía entre un 15 % y un 60 % del texto (Restricciones,
  Estadística, Diagnóstico, Guardar, Fundamentos, Modelo discreto,
  Relajación…), y el grupo de distribuciones tenía «L-curve» donde el español
  tiene «P(ΔEQ): parámetros». Un test fija ahora el orden capítulo a capítulo
  en los idiomas alineados (es, en, pt), no solo el recuento por grupo. De paso
  se corrigen en ambos idiomas:
  - El ajuste global Néel-Arrhenius se describía como un ajuste de τ₀ y Eₐ
    sobre temperaturas de bloqueo; en realidad ajusta los espectros a la vez
    con una componente NeelSize compartida (Keff, d50, σ, τ0). El capítulo de
    relajación decía además que ese ajuste aún no tenía diálogo.
  - El preset «Sextetes polvo 3:2:1» se describía como int1=int2=int3=1; fija
    int1=3, int2=2, int3=1.
  - El selector de idioma ofrece ocho idiomas, no tres; tildes que faltaban
    en «P(BHF): método»; una sección duplicada en «Guardar y exportar».
- Ayuda (es/en) y manual (es/en) actualizados.
- **Ajustes mucho más rápidos** (medido en un equipo de 14 núcleos):
  - P(BHF) con δ, ΔEQ y Γ libres: de 30 s a 0.6 s. OpenBLAS repartía cada
    operación entre todos los núcleos y, con matrices tan pequeñas, coordinar
    los hilos costaba 100 veces más que el cálculo. Ahora BLAS usa un hilo
    (`core.blas_threads`; manda `OPENBLAS_NUM_THREADS` si se exporta).
  - P(BHF, ΔEQ) 2D: de más de 30 min a ~1.5 min. Las distribuciones resuelven
    el sistema regularizado con NNLS (Lawson–Hanson) en lugar de
    `lsq_linear`, con el mismo óptimo, y la 2D no calcula los grados de
    libertad efectivos en cada paso del refinado de δ/Γ.
  - Ajuste discreto: el modelo intermedio se redibuja como mucho cada 0.5 s.
  - La suite de tests pasa de 10.5 a 3 minutos.

## v5.1.2 — convenios NORMOS en la GUI y relajación validada frente a NORMOS

- **El autoguardado seguía activo tras cerrar la ventana.** El cierre limpio
  borra el punto de recuperación, pero el temporizador de autoguardado no se
  paraba: si el objeto de la ventana seguía vivo un rato, volvía a escribir
  `recuperacion.json` y el siguiente arranque ofrecía recuperar un trabajo que
  ya se había cerrado bien. Ahora se para al cerrar. Aparecía como un fallo
  intermitente de `test_autoguardado_y_recuperacion` en la suite completa.
- **Convenios NORMOS en la GUI**: *Ajuste ▸ Opciones avanzadas de ajuste ▸
  Convenios (compatibilidad NORMOS)*, con tres elecciones —patrón de líneas
  del sextete (α-Fe publicado / momentos nucleares), razones de intensidad
  (profundidad / área) y relajación con poblaciones desiguales (Blume /
  NORMOS)—. Fijan el convenio global del núcleo, así que los respetan la
  simulación en vivo, los ajustes discretos y de distribución, el bootstrap y
  el perfil. Se guardan en la sesión (son parte del análisis; una sesión
  anterior vuelve a los de Fitbauer) y en los settings, y el panel de estado
  avisa cuando hay alguno distinto del de Fitbauer. Traducido a los 8 idiomas.
  Ajustando α-Fe en la GUI con cada patrón se obtiene lo mismo que con la
  línea de comandos (33.046 / 33.058 T).
- El patrón del sextete pasa a viajar en la sesión y en el estado del ajuste
  (`ModelState`/`FitState.sextet_pattern`); `--sextet-pattern` sobrescribe el
  de la plantilla en lugar de envolverla.
- **El bootstrap y el perfil de verosimilitud ignoraban el convenio de
  intensidades**: las réplicas (`_replica_state`) no lo copiaban y se
  reajustaban con el de profundidad aunque el ajuste base usara áreas. Ahora
  heredan los tres convenios.
- **Banco de validación NORMOS regenerado** con la versión actual
  (2026-10-09): 432 casos con espectro de NORMOS y 6 520 comparaciones; las
  medianas del veredicto se reproducen (1er orden: 2·10⁻⁷ mm/s en posición y
  4·10⁻⁵ T en BHF; Hamiltoniano completo: 6·10⁻⁵ mm/s y 8·10⁻⁴ T). Se
  regenera entero con `validacion/generador/banco_completo.sh`. El generador
  tenía rutas absolutas del antiguo emplazamiento del repositorio: ahora se
  deducen de su ubicación, y los ejecutables y DOSBox se indican con
  `NORMOS_SITE_EXE`, `NORMOS_DIST_EXE` y `DOSBOX`. Requiere dosbox-staging: con
  el DOSBox clásico 0.74 SITE se corta al leer el espectro.
- **Relajación con poblaciones desiguales: implementación propia, con dos
  convenios.** La rama polarizada de la relajación de dos estados
  (`relax_polarization`) seguía demasiado de cerca la de NORMOS. Se sustituye por el
  modelo estocástico de dos estados de Blume (Phys. Rev. 174, 351, 1968) en
  forma cerrada, con poblaciones `(1 ± P)/2` y tasas con balance detallado:
  simétrico al intercambiar los estados, no negativo y con el área conservada.
  Es el defecto. Para P ≤ 0 coincide con lo anterior (10⁻¹¹); para P > 0 no:
  **cambian los resultados con P > 0.**
- **Convenio NORMOS para la relajación polarizada** (`relax_convention =
  "normos"`, `--relax-convention normos`). La sonda nueva contra el binario de
  SITE (`validacion/generador/sonda_relajacion*.py`) mostró que lo que hacía la
  transcripción con P > 0 —espectro que cambia al intercambiar los estados,
  regiones negativas— es lo que calcula **el propio NORMOS**: mismos pesos
  `(1 ± P)/2`, pero la tasa mayor `k(1 + |P|)` siempre en el estado a, sin
  balance detallado. Se implementa desde esa regla (no desde su código) para
  poder reproducir ajustes de NORMOS; el defecto sigue siendo el modelo físico.
  La sonda confirma además contra el binario la equivalencia de tasas
  `OME (MHz) = 2k`, es decir ν = OME·10⁶/2, y explica por qué la relajación
  «no era validable»: la sonda de agosto usaba `BH0 = BHF` (polarización total,
  sin intercambio posible), y el demo coloca toda la absorción en las líneas
  3/4. Con eso en cuenta, el binario reproduce el modelo a ~10⁻⁵.
- **Las sesiones antiguas discretas se abrían en modo distribución.** Sin
  `mode_combo_idx`, el modo se deducía solo de `dist_variable`, que se guarda
  siempre aunque no se use, e ignoraba `fit_mode: "discrete"`. Afectaba a las
  sesiones de ejemplo que recomiendan los README. Ahora manda `fit_mode`.
- **Sesiones de ejemplo regeneradas** (`calibration_session.json`,
  `Fe3O4_session.json`) con el formato y el convenio de intensidades actuales.
  Guardaban I23 = 1 fijo de un convenio antiguo, con profundidad e intensidad
  totalmente correlacionadas: χ²red 18.8 y 2.08 (y 13.7 y 3.8 al reajustarlas
  hoy). Ahora 1.14 y 1.51.
- **El gráfico se quedaba «congelado» tras usar zoom o desplazar.** Un zoom o
  desplazamiento con la barra de Matplotlib desactiva el autoescalado, y el
  refresco incremental del canvas reutiliza los ejes cuando la disposición no
  cambia: el siguiente espectro con el mismo número de canales se dibujaba con
  los límites del anterior y quedaba fuera de la vista. Tras hacer zoom sobre
  α-Fe, al cargar hematita se veía el 7 % de los puntos y con magnetita el
  20 %. Ahora, si cambian los datos, se reactiva el autoescalado y se vacía el
  historial de vistas («Inicio» lleva al espectro nuevo); si solo cambia el
  modelo (sliders, ajuste) se respeta el zoom del usuario.
- **Restricciones entre parámetros con los nombres del panel.** El diálogo
  listaba todas las claves internas (`s1_delta`, …) de todos los componentes,
  incluidos los desactivados y los parámetros que la forma no usa. Ahora ofrece
  solo lo que se ve en el cuadro de simulación y ajuste, con su etiqueta
  («Componente 1 · δ isomérico»). Por dentro se sigue guardando la clave, así
  que las sesiones no cambian; una restricción sobre un parámetro que ya no se
  muestra se conserva. Las cabeceras están traducidas y, al aceptar, el panel
  muestra ya el valor resultante del parámetro destino.

## v5.1.0 — comodidad de uso de la interfaz y licencias de terceros

- **Importar JOB: las ligaduras de área se reescalan a profundidad.** NORMOS
  liga áreas (`ARE(2)=f·ARE(1)`); el parámetro de Fitbauer es la profundidad
  (área = depth·(π/2)·ΣΓ), así que con anchuras distintas copiar el factor tal
  cual desescalaba el subespectro ligado (en un trabajo real, un 14 % fuera de
  la curva de NORMOS). El factor y el offset se reescalan ahora con los
  denominadores del propio JOB, con aviso de que la razón deriva si el ajuste
  mueve las anchuras. Detectado en el análisis masivo de 357 trabajos JOB
  reales (`validacion/generador/analiza_jobs.py`): tras esto, Fitbauer
  reproduce la curva de NORMOS con mediana 0.022 % del pico en 336 de los 337
  analizables —el restante es un ajuste donde el propio NORMOS divergió— y su
  re-ajuste iguala o mejora el χ² del propio NORMOS en 321 de 336.
- **El desplazamiento isomérico vuelve a encabezar el panel.** Al mostrar solo
  los parámetros ajustables, un sexteto quedó en 6 controles contra 3 y eso
  disparó el reequilibrio de columnas, que movía el PRIMERO de la columna larga
  pese a que su comentario decía «desde el final»: δ acababa al final de la
  columna derecha, detrás de I23. Ahora mueve el último y el margen sube de 2 a
  3, así que ese caso ni se reequilibra y Γ1/Γ2/Γ3 quedan juntas.
- **La calibración también oculta lo que no aplica**, con el mismo criterio que
  los componentes: σ de Voigt, escala de saturación y Γ de la fuente solo
  aparecen con el perfil o el absorbente que los usa. El panel pasa de 576 a
  441 px (−23 %). El perfil se sigue eligiendo en Ajuste ▸ Opciones avanzadas.
- **Arrastrar y soltar**: soltar un `.ws5`/`.adt`/`.mos` sobre la ventana lo
  abre, un `.json` restaura la sesión y un `.JOB` importa el trabajo de NORMOS
  con su espectro. Lo que no se sabe abrir ni siquiera acepta el arrastre.
- **Autoguardado y recuperación.** Cada tres minutos se vuelca el trabajo en
  curso a `recuperacion.json` (escritura atómica), y si Fitbauer se cerró sin
  guardar, al arrancar ofrece recuperarlo indicando el espectro y la hora. Al
  cerrar bien se borra solo. No sustituye a guardar la sesión: es una red de
  seguridad para las horas de ajuste fino.
- **Atajos del flujo diario**: Ctrl+M inicializar desde mínimos, Ctrl+Shift+M
  autoajustar, Ctrl+E editar mínimos, Ctrl+F liberar todo y Ctrl+Shift+F fijar
  todo. Con los que ya había, el ciclo completo se hace con teclado: abrir
  (Ctrl+O) → arrancar el modelo (Ctrl+M) → ajustar (Ctrl+R) → deshacer si no
  convence (Ctrl+Z) → guardar (Ctrl+S). Verificado que ninguno colisiona.
- **Globo de ayuda en todos los parámetros**, de componente y de calibración,
  sobre la etiqueta, la casilla numérica y la barra —el ratón se posa en
  cualquiera de las tres—. Los que abren menú contextual con el botón derecho
  (ΔEQ el tratamiento del cuadrupolo, las intensidades y la profundidad el modo
  de intensidades, σ el perfil de línea) lo dicen en el globo: sin esa pista el
  menú es invisible, porque nadie prueba el clic derecho sobre una casilla
  numérica si nada lo insinúa. 38 claves nuevas × 8 idiomas = 304 cadenas, con
  un test que falla si alguna queda idéntica al español (que es como se colaría
  una traducción olvidada: `tr()` cae al idioma por defecto).
- **El perfil de línea pasa a ser un desplegable** del panel, junto a los de
  forma de onda y absorbente: los tres eligen el MODELO y este era el único
  escondido tras un clic derecho y un submenú de opciones avanzadas. Con σ
  oculta en modo lorentziano no quedaba ninguna pista visible de que existiera
  el perfil Voigt. Cada desplegable queda ahora justo encima de los parámetros
  que gobierna —σ bajo el perfil, saturación y Γ de la fuente bajo el
  absorbente—, así se ve de dónde salen y por qué aparecen o desaparecen. Los
  tres caminos (desplegable, clic derecho sobre σ y menú Ajuste) quedan
  sincronizados; el radio del menú, que antes no seguía a los otros dos, ahora
  sí.
- **Del parámetro a su capítulo de la ayuda, en un clic.** El globo anuncia
  «Clic derecho ▸ Más información» y esa entrada abre la ayuda directamente en
  el capítulo que explica ese parámetro: Modelo discreto para δ/ΔEQ/BHF/Γ,
  Relajación magnética para los de relajación, Néel-Arrhenius para los de
  tamaño, Folding para vmax/centro/fondo y Perfil de línea para σ. El enlace no
  puede ir dentro del globo —Qt lo cierra en cuanto el ratón sale del control,
  así que un `<a href>` ahí sería inalcanzable—, por eso el globo lo anuncia y
  el menú del clic derecho lo ofrece. Los parámetros que ya tenían menú lo
  reciben al final del suyo; los demás estrenan uno.
  `on_help(chapter="grupo.n")` localiza el capítulo por grupo y posición dentro
  del grupo, no por índice global: los ocho catálogos NO ordenan los capítulos
  igual —el inglés tiene capítulos que el español no— pero sí coinciden en
  cuántos tiene cada grupo y en su orden interno, y un test lo vigila.
- **Aviso al cerrar con trabajo sin guardar**, con Guardar / Salir sin guardar /
  Cancelar. Antes la ventana se cerraba en silencio y el ajuste se perdía, y
  desde el autoguardado era peor: el cierre limpio borra el punto de
  recuperación, así que se iba el trabajo Y la red de seguridad. Si se elige
  Guardar y luego se cancela el diálogo de fichero, la ventana no se cierra.
- **El estado vacío enseña cómo empezar**: «Arrastra aquí un espectro (.ws5,
  .adt, .csv…) o pulsa Ctrl+O». Decía «Carga un fichero .ws5» cuando el
  programa abre ocho extensiones, y desde esta misma versión también acepta
  arrastrar.
- **Copiar resultados** (*Archivo ▸ Copiar resultados*, Ctrl+Shift+C): deja en
  el portapapeles la tabla de parámetros con sus errores, χ², AIC y BIC, en
  texto tabulado que Excel y Origin pegan en columnas. Solo los componentes
  ACTIVOS y los parámetros que su tipo usa: volcarlo todo daban 269 líneas para
  el ajuste de un doblete, y así son 19.
- **La configuración del usuario dejaba de estar a salvo al ejecutar la suite.**
  La ventana guarda sus preferencias sola durante el arranque
  (`_apply_layout_preset` llama a `_save_settings`), y los módulos resuelven
  `~/.config/mossbauer_fe33_gui/` al importarse, así que bastaba con construir
  una `MossbauerQtWindow` en un test para machacar los ajustes reales de quien
  estuviera ejecutando pytest. Medido: `test_layout_presets_change_splitter_sizes`
  cambiaba el `layout_preset` de «Tres columnas» a «Compacto», y los layouts
  personalizados desaparecían. Un fixture autouse de ámbito de sesión en
  `conftest.py` desvía ahora el directorio de configuración a un temporal —
  autouse a propósito: si dependiera de que cada test se acuerde, volvería a
  pasar.
- **`settings.json` se escribe de forma atómica** (temporal + `replace`). Un
  corte a media escritura dejaba un JSON truncado y, como `load_settings`
  devuelve `{}` ante un fichero corrupto, el siguiente guardado lo reemplazaba
  entero: la corrupción se convertía en pérdida total. Y si el fichero existe
  pero no se puede leer, ahora se aparta como `settings.json.corrupto` en vez
  de pisarse, para poder rescatar a mano lo que hubiera dentro.
- Tests: 36 nuevos. Traducciones del diálogo de recuperación en los 8 idiomas.
- **Cumplimiento de licencias de terceros.** El código sigue siendo Apache 2.0,
  pero al distribuir ejecutables que empaquetan Qt se asumen las obligaciones de
  la LGPLv3 sobre esa parte. Se añaden `NOTICE` y `THIRD-PARTY-LICENSES.md` en
  la raíz —con cada dependencia y su licencia— y el texto íntegro de LGPLv3 y
  GPLv3 en `licenses/`. Los cuatro viajan ya dentro del ZIP de la release y del
  build de PyInstaller. El diálogo *Acerca de* declara el uso de Qt vía PySide6
  bajo LGPLv3 en los 8 idiomas, y los README explican cómo sustituir las
  bibliotecas de Qt (§4 de la LGPLv3): en el build *one-dir* basta con
  reemplazar los `.so`/`.dll` de `_internal/PySide6/`, sin recompilar.

## v5.0.0 — paridad verificada con NORMOS e interoperabilidad de ficheros

Salto de versión mayor. Tras comparar `core/` con NORMOS (SITE + DIST) por completo, Fitbauer reproduce su física dentro de la
precisión numérica en el núcleo de primer orden, lee y escribe sus ficheros
`.JOB` en los dos sentidos, y se ha contrastado sobre **564 ajustes reales**
hechos con el programa original además del banco sintético de 411 espectros.
En 355 de 503 trabajos comparables (71 %) iguala o mejora su χ² reducido.

El detalle de la comparación está en `validacion/informe/` (cobertura,
veredicto y lo que queda pendiente) y en `jobs/_analisis/` (trabajos reales).

### El panel de simulación vuelve a admitir varios componentes

Al crecer el número de parámetros por componente ya no cabían dos a la vez.
Dos cambios que se suman:

- **Solo se muestra lo ajustable.** La visibilidad pasa de ser por TIPO
  (`USED_BY[kind]`, con lo no aplicable agrisado) a
  `relevant_params(tipo, modo de intensidad, tratamiento del cuadrupolo)`. Un
  sextete de primer orden enseñaba 15 controles de los que solo 9 se podían
  tocar: η, φ, β, Bex, Gax y textura ocupaban 3 filas sin servir para nada.
  Reaparecen al cambiar el tratamiento o el modo de intensidad, que son combos
  siempre visibles, y conservan su valor mientras están ocultos. **397 → 262 px.**
- **Modo compacto** (*Ver ▸ Parámetros compactos*): cada `ParamControl` pierde
  el slider y pasa de dos filas a una. **No esconde ningún parámetro** —el
  spinbox los sigue editando todos—, que es la ventaja sobre un modo
  «básico/avanzado»: no hay que decidir qué es básico ni se corre el riesgo de
  no reencontrar un parámetro. Se aplica también a calibración y distribución,
  porque es una preferencia de densidad de la interfaz. Global y recordado en
  `settings.json`. **262 → 177 px.**

Tres sextetes apilados pasan de **1191 px a 531 px (−55 %)**: donde antes se
veía uno, ahora caben tres. Los tipos sin parámetros condicionales
(Doblete, BlumeTjon, NeelSize) ganan el 31-34 % del modo compacto.

Ocultar es solo presentación: los valores se conservan, `to_view_state()` los
sigue exponiendo y `active_param_keys()` no depende de qué se ve, así que el
ajuste no cambia. Cuatro tests nuevos lo fijan.

### Interoperabilidad con los ficheros .JOB de NORMOS

Fitbauer lee y escribe el formato de trabajo de NORMOS-SITE. **No ejecuta
NORMOS ni lo distribuye**: solo habla su formato de texto.

- **`core/normos_job.py`**: `job_to_model_state()` y `model_state_to_job()`.
- **Importar**: `mossbauer_fit_cli.py --template MI_TRABAJO.JOB` acepta
  directamente un `.JOB` (se detecta por contenido, no por extensión). Un
  usuario que viene de NORMOS abre su fichero de siempre y ajusta con Fitbauer.
- **Exportar**: `--export-job FICHERO` escribe el modelo ajustado en formato
  NORMOS, para comparar allí o compartir la configuración.
- Traslada las conversiones de convenio, que es la parte delicada: `WID` es la anchura de las líneas 3,4 y `gamma1` la
  de las 1,6 (`gamma1 = WID·W13`); `D13`/`D23` son razones de ÁREA e
  `int1`/`int2` de PROFUNDIDAD; `DEP` es el área del subespectro. Verificado
  contra los valores que el banco calculaba a mano para `C2_invertida_b33`, el
  caso con anchuras por par invertidas donde más se separan los convenios.
- Ligaduras `NDEX`/`FACTOR`/`CONST` con la numeración GLOBAL de NORMOS
  (13 + 15·(n−1)), que si se equivoca liga el parámetro que no es en silencio.
- **Avisa de lo que NO traslada** (`POLAR`, `IFSC`, `EFGB`, relajación,
  octete, otros isótopos) y de que `BHF` viene en la escala de NORMOS, que se
  reproduce con `sextet_pattern("normos")`.
- Comprobado que **NORMOS acepta el `.JOB` que escribe Fitbauer**: se generó
  uno, se ejecutó SITE bajo DOSBox y reprodujo la teoría original con
  diferencia exactamente 0, sin avisos.
- **En la GUI**: submenú *Archivo ▸ NORMOS (.JOB)* con importar y exportar.
  Al importar se conserva el espectro y la calibración actuales —el `.JOB`
  apunta a su propio fichero de datos, que aquí no tiene por qué existir— y los
  avisos de la conversión se muestran en un diálogo, porque lo que NO se
  traslada importa tanto como lo que sí. Traducido a los 8 idiomas.
- Tests: `tests/test_normos_job.py` (20 nuevos), incluido el ciclo completo
  importar → aplicar → exportar sobre la ventana real.

#### Los `.JOB` de NORMOS-DIST también se cargan

Antes se rechazaban con un mensaje claro (su `NSUB` son los puntos de una
MALLA, no sitios discretos: importarlos como SITE creaba decenas de sextetos
sin sentido). Ahora se traducen al panel de distribución.

- **`job_to_distribution_state()`**: malla `x_k = X + (k−1)·DTX` con
  `BHF`/`DTB`, `QUA`/`DTQ` o `ISO`/`DTI` según el `METHOD` (1-5 campo,
  6-7 cuadrupolo, 8 desplazamiento isomérico); forma según `DISTRI`
  (histograma / gaussiana / binomial / fija); correlación δ(x) desde `DTI`;
  anclajes de borde desde `BETA1`/`BETA2`; y los sitios cristalinos
  (`NXLS`/`NXLL`/`ISX`/`WIX`/`QUX`/`BHX`/`DEX`) como **componentes nítidos**.
- **En la GUI**: el mismo *Archivo ▸ Importar .JOB* detecta si es de DIST y
  abre el panel P(BHF)/P(ΔEQ) en vez del modo discreto. Nueva clave i18n en
  los 8 idiomas.
- **`DTQ` ya no se traslada en distribuciones de campo.** Con METHOD 1-5, NORMOS avanza BHF e ISO
  por la malla pero **no toca ΔEQ**: un `DTQ` escrito en un `.JOB` de campo no hace nada en
  NORMOS. Trasladarlo metía una correlación inexistente (con `DTQ=0.03` y 40
  puntos, un ΔEQ moviéndose > 1 mm/s).
- Avisa de lo que no traslada: `DISTRI=4` (Czjzek / Le Caër), `METHOD=3`
  (Billard–Chamberod), `METHOD=5`/`7` (P de fichero), varios bloques de
  distribución, `STI`/`STG`, y de que **`LAMDA` no es trasladable 1:1** —es
  absoluta y multiplica `D₂ᵀD₂` sobre cuentas sin normalizar, mientras `alpha`
  es adimensional y normalizado por `λ_ref`—, aunque la razón `BETA/LAMDA` sí
  se conserva. También de que el namelist de DIST **ignora en silencio**
  `NLINE`/`DEP`/`W13`/`W23`… si vienen copiadas de un `.JOB` de SITE.
- Reproducidos los 15 trabajos de DIST reales de `jobs/`
  (`jobs/_analisis/INFORME_DIST.md`): en los 7 comparables **Fitbauer da
  siempre menor χ²** que NORMOS y ⟨x⟩ coincide al 0.1 % en 5 de 6.
- Tests: 12 nuevos en `tests/test_normos_job.py`, incluido que la GUI abre el
  panel de distribución con la malla correcta.

#### Al importar un `.JOB` se carga también su espectro

Un `.JOB` nombra sus ficheros en las cuatro primeras líneas, sin ruta: NORMOS
corría en DOS con todo en el mismo directorio. Antes se importaba solo el
modelo y había que abrir el espectro a mano.

- **`resuelve_fichero_de_datos()`**: busca el espectro declarado junto al
  propio `.JOB`, sin distinguir mayúsculas —vienen de DOS y la caja rara vez
  casa—, cayendo al nombre del trabajo y, si no, al único espectro de la
  carpeta. Nunca devuelve una salida de NORMOS (`.RES`/`.PLT`). Resuelve casos
  como `YU30031D.JOB → YU300317.ADT`, donde el nombre no coincide con el del
  trabajo. Si no encuentra nada, conserva el espectro cargado y lo avisa.
- **`PFP` deja de imponerse como centro.** En NORMOS es la SEMILLA de la
  búsqueda del punto de doblado, no el punto final: NORMOS la refina en
  dos ciclos, y en varios trabajos reales el `.RES` acaba a más de un canal del
  `PFP` que pedía el `.JOB`. Se informa como metadato y se avisa, pero manda la
  búsqueda de Fitbauer, que es el análogo correcto.
- **`punto_de_doblado_normos()`**: el punto continuo que NORMOS imprime tampoco
  es donde dobla. Al doblar lo trunca y suma canales
  enteros, sin interpolar, con el eje en `⌊PFP⌋ + 0.5`. Reproducir sus
  ajustes exige doblar ahí.

### Polarización de poblaciones y bloque de distribuciones

#### Relajación: poblaciones desiguales (cierra el hueco del nivel 9)

- Nuevo parámetro `relax_polarization` (P ∈ [−1, 1]) del componente
  `BlumeTjon`: desequilibra las poblaciones de los dos estados,
  `p± = (1 ± P)/2`. Es el `BHF/BSAT` de NORMOS, o sea el efecto de un
  campo externo que polariza los dos estados. Con P=0 (defecto) nada cambia.
- Coincide con la relajación polarizada de NORMOS-SITE, con `k = OME/2`.
- Corrección de la conclusión del nivel 9: el residuo del 2 % que se había
  medido era un artefacto del test, no del modelo — NORMOS usa DOS anchuras
  (`WD` en los autovalores y `WDS` en la convolución) y contarlas ambas
  duplicaba Γ. Con la correspondencia correcta (`WD=0`, `WDS=Γ`) la
  equivalencia es exacta y `k = OME/2` no es asintótico sino exacto.
- La forma polarizada **no se recorta a ≥0**: con poblaciones muy desiguales
  tiene regiones negativas (hasta el 27 % de los canales con P=0.9) y NORMOS
  tampoco las recorta. Se comprueba que el área se conserva (`AC+BD = 1`).
- Verificado que un sexteto NO se asimetriza con P, y no debe: los dos estados
  entre los que salta (+B y −B) dan el mismo espectro estático.

#### Bloque DIST (distribuciones)

- **Matriz de suavizado idéntica**: NORMOS-DIST usa `λ·D₂ᵀD₂`
  con diagonal `[1,5,6,…,6,5,1]`, exactamente el penalizador Tikhonov de aquí
  (comprobado elemento a elemento para varios tamaños).
- **Anclajes de borde**, que faltaban: `edge_anchor` (los `BETA1`/`BETA2` de
  NORMOS) fuerza P→0 en el primer y último bin. Van con peso PROPIO, no
  multiplicados por α — igual que en NORMOS, que los suma a las esquinas
  después de escalar por λ. En forma de raíz cuadrada son dos filas `√β·e₀ᵀ`
  y `√β·e_{n−1}ᵀ`. CLI: `--edge-anchor`.
- **Diagnóstico `edge_pileup`** en el resultado, que es lo verdaderamente
  accionable: `max(P[0], P[−1]) / max(P)`. Si la distribución real se sale de
  la malla, Hesse–Rübartsch no tiene dónde poner ese peso y lo APILA en el bin
  extremo. Medido: una gaussiana centrada en 45 T con la malla truncada a
  0–40 T deja el último bin al 100 % del máximo y hunde ⟨B⟩ de 44.9 a 28.5 T.
  Con la malla amplia el indicador baja a 0.01.
- Dicho con claridad: el anclaje encarece ese refugio pero **no arregla una
  malla mal elegida** (la información no está en los datos); por eso lo que se
  añade es sobre todo el diagnóstico.
- Tests: `tests/test_distribucion_normos.py` (9), con un port literal de
  `SMOOTH` como referencia, y 8 nuevos de polarización en
  `tests/test_relajacion_normos.py`.

### Hamiltoniano y relajación verificados

Niveles 8 y 9 de la comparación con NORMOS. **Ninguno de los dos
requiere corregir nada en Fitbauer**; lo que aportan es verificación y el
inventario de lo que sigue faltando.

#### Hamiltoniano completo (GMFP de Ruebenbauer–Birchall)

- Las 8 energías de transición de Fitbauer coinciden con una diagonalización
  **independiente** —escrita desde cero en el test, con el excitado I=3/2
  (cuadrupolo y η) y el fundamental I=1/2 diagonalizados por separado y el
  campo en dirección arbitraria— a **1.8·10⁻¹⁵**, precisión de máquina.
- Confirmado que el modelo es el de NORMOS: EFG en z y campo rotado,
  cuadrupolo solo si S>1/2, suma **incoherente** entre canales q en polvo y
  **coherente** en cristal único (que es la diferencia entre
  `full_hamiltonian_lines` y `full_hamiltonian_lines_sc`).
- El **Goldanskii–Karyagin** de NORMOS resulta ser un peso por canal q, con
  aplicado a la amplitud; equivale
  exactamente a los pesos `int1`/`int2` que aquí multiplican la INTENSIDAD, así
  que la capacidad ya estaba, solo con otro nombre.
- Capacidad que sigue faltando: **mezcla multipolar M1+E2** (`AMIX`/`PHASE`).
  Irrelevante para ⁵⁷Fe.

#### Relajación

- **Primera validación de la relajación de Fitbauer.** Con el binario del demo
  no era comprobable (§19: `BSAT` no está en su namelist y sus espectros
  `IRELAX` salen colapsados incluso con `OME=0`). La relajación de SITE es la forma
  cerrada de Blume para dos estados ±B_hf, y `two_state_exchange_profile` reproduce su forma con un residuo
  **≤2 % del pico** en todo el rango de tasas, y del 0.1 % en relajación
  rápida: es el mismo modelo con otra parametrización.
- El mapeo `k ↔ OME` **no es una constante**: tiende a `k = OME/2` en el límite
  rápido, pero en el lento la forma apenas depende de la tasa y el cociente se
  dispara. Por eso no se publica un factor de conversión único.
- Capacidad que sigue faltando: **poblaciones desiguales** (BHF/BSAT),
  o sea relajación con un campo externo que polariza los dos estados. Se
  comprueba que no es un caso degenerado: con BHF/BSAT=0.6 el espectro deja de ser
  simétrico, así que la asimetría no la absorbe la tasa.
- Tests: `tests/test_hamiltoniano_normos.py` (9) y
  `tests/test_relajacion_normos.py` (10).

### Estadística del ajuste: barras de error

Nivel 7 de la comparación con NORMOS.

- **Las σ dejan de reescalarse por χ²red** (`absolute_sigma=True`, nuevo campo
  de `FitState`). La incertidumbre por canal es la estadística de conteo, que
  se conoce, así que la barra debe salir solo de ella — es lo que hace NORMOS.
  Reescalar hacia abajo cuando χ²red < 1 daba
  barras por debajo del límite de Poisson, que no tiene sentido físico.
  Se sigue reescalando cuando las σ NO son absolutas (sin `sigma_data`, o modo
  Poisson sin `norm_factor`, donde el residual usa √m).
  - Contrastado con un ajuste real de SITE (K4 del banco): los errores pasan de
    coincidir al 1.4–6.2 % a coincidir al **0–4 %**, con `s1_delta` exacto.
- **Error de los parámetros LIGADOS**, que no se reportaba: se propaga
  `σ_target = |factor|·σ_source` (el offset no aporta incertidumbre), con
  soporte de cadenas. NORMOS da para una ligadura multiplicativa pura (`CONST=0`, el caso más
  común) un error cero.
- Validación Monte Carlo de las barras (150 réplicas con ruido Poisson y
  modelo exacto): χ²red = 1.0008 y las σ reproducen la dispersión real dentro
  de la precisión del test (±6 %). Se descartó que la redetección del punto de
  doblado contribuyera: fijándolo, los ratios no se mueven.
- Verificado equivalente: los pesos (`1/√Y` sobre las cuentas dobladas)
  y la forma de las ligaduras (`FACTOR·fuente + CONST`).
- Corrección de una nota anterior: el χ² del `.RES` divide por los **datos**,
  no por el modelo, con DF = NP−1−NVAR (comprobado: 1.0282 frente al 1.028
  que imprime SITE). Fitbauer usa DF = NP−NVAR, un 0.4 % de diferencia.
- Tests: `tests/test_estadistica_normos.py` (13 nuevos).

### Integral de transmisión: FSO y kernel de la fuente

Nivel 6 de la comparación con NORMOS (rama `IFTRAN`).

- **Fracción resonante de la fuente (FSO), capacidad que faltaba**: nuevo
  parámetro global ajustable `src_frac`, activo solo con
  `absorber_model="transmission"`. La transmisión pasa a
  `T = baseline − f_s · L_src ⊗ [1 − exp(−τ)]`: solo una fracción de los
  fotones que llegan pertenece a la línea Mössbauer, así que la absorción
  satura en `1 − f_s` y no en 0. Con 1 (el defecto) no hay cambio. **No es
  degenerado con la profundidad** salvo en el límite fino: `depth` escala τ
  dentro de la exponencial y `f_s` escala el resultado ya saturado.
  - Sonda sobre el binario demo: FSO está **operativo** y la fórmula lo
    describe exactamente — con FSO=0.7 la base medida es
    1−0.7+0.7·0.996811 = 0.997768 y el mínimo 1−0.7+0.7·0.239481 = 0.467637.
  - Con la misma integral (malla de NTRA=600 puntos y corrección de las alas)
    se recupera el `.PLT` del binario con rms **2.7·10⁻⁷**.
- **Kernel de la fuente 19× más exacto**: se truncaba a ±20 FWHM y se
  **renormalizaba**. La Lorentziana tiene colas ~1/v², así que a ±20 FWHM
  falta un 1.6 % del peso y renormalizar lo redistribuye al centro, falseando
  la absorción. Ahora la ventana es ±200 FWHM (acotada a 4× la malla) y **no
  se renormaliza**: el déficit se deja fuera, que es justo lo que hace el
  `WING` de NORMOS (allí no hay absorción). El rms del modelo frente al
  binario baja de 2.8·10⁻³ a 1.5·10⁻⁴, y con ello el sesgo al recuperar FSO
  de −2.5 % a −0.0…+0.4 % y el de Γ de −2.1 % a ±0.4 %.
- **CLI**: `--src-frac` en `mossbauer_fit_cli.py`.
- **Serie N del banco** (`validacion/generador/series_N.py`): round-trip con
  FSO ∈ {0.40, 0.55, 0.70, 0.85, 1.00} sobre absorbente grueso (N1), FSO fijo
  con TAB ∈ {2, 5, 10, 30} (N2) y un control de degeneración (N3).
  FSO se recupera a **+0.6 %** en N1 con δ exacto y Γ a +0.3 %. N2 muestra que
  el parámetro **solo es medible si el absorbente satura**: con TAB=2 queda
  indeterminado (σ=0.27), con TAB=30 sale a +0.4 %. N3 confirma que en el
  límite fino el ajuste no lo inventa — devuelve 1.0 con σ=19, es decir
  declara la degeneración, y δ/Γ salen exactos igualmente.
- Diferencia residual documentada: el sesgo que queda (+0.6 % en FSO, +1.4 %
  en Γ a vmax=10 y +0.4 % a vmax=4) es la **discretización de la convolución
  de SITE**, que la evalúa en una malla de velocidades. Se comprobó
  imitando su kernel muestreado puntualmente: ajusta PEOR (rms 8.1·10⁻⁶ frente
  a 3.7·10⁻⁶), así que el kernel integrado por canal de Fitbauer es el más
  exacto de los dos y el residuo es suyo, no nuestro.
- Tests: `tests/test_transmision_normos.py` (14 nuevos).

### Doblado con interpolación cúbica

Nivel 5 de la comparación con NORMOS (folding).

- **La interpolación lineal subcanal del doblado ensanchaba las líneas.** Es un
  filtro paso bajo: al promediar canales vecinos infla Γ. Medido sobre un
  sexteto sintético (Γ = 0.28 mm/s, 512 canales), el Γ ajustado salía hasta un
  **9.5 % alto**. El error escala como `f·(1−f)` con `f` la parte fraccionaria
  del canal emparejado, así que con centro **semientero** —el caso habitual, y
  el de todo el banco de validación— no hay interpolación y no había sesgo.
- **`FOLD_INTERP_ORDER_DEFAULT = 3`**: el doblado pasa a interpolación cúbica
  (B-spline interpolante + extrapolación lineal en bordes). Reduce el sesgo de
  Γ a un 2.8 % (factor 2–4) y, de paso, el doblado es **6.7× más rápido**
  (61.8 µs frente a 412 µs) al vectorizarse y cachear la spline. El orden se
  resuelve en tiempo de ejecución y se puede fijar por llamada (`order=1`
  reproduce el resultado histórico exacto).
- La spline es **global**, así que se construye excluyendo los `edge_trim`
  canales de cada extremo al buscar el folding point: sin eso, un canal 1
  muerto (habitual en ADT reales) se propagaba hacia el interior con peso
  ~0.27 por canal y desplazaba el centro detectado 0.056 canales.
- **Golden recalibrado**: Γ baja en los cuatro espectros de referencia
  (−6·10⁻⁵ siderita, −4·10⁻⁴ jarosita, −9·10⁻⁴ αFe, −2·10⁻³ hematita) y
  `depth` sube compensando (el área se conserva); δ/BHF/ΔEQ no se mueven. El
  χ²red sube un 2–4 % porque la interpolación lineal suavizaba también el
  RUIDO y deprimía el χ² artificialmente. El banco NORMOS no cambia
  (2·10⁻¹⁰ sobre 10⁶ cuentas: sus espectros tienen PFP = 256.5).
- Documentación matemática ES/EN actualizada (§7.3, §7.7) con el contrato
  numérico nuevo.
- Descartado tras medirlo: la **parábola de 9 puntos** de NORMOS para refinar
  el mínimo de χ² es PEOR que la de 3 (sesgo +0.049 vs +0.015 canales — la
  χ²(c) no es parabólica en esa ventana), el refinamiento por Brent no cambia
  nada (el mínimo real ya está ahí), y la corrección del **efecto geométrico**
  que NORMOS resta antes de buscar el centro no lo mueve
  (+0.0006 canales con una amplitud del 2 % de la base), porque el término es
  antisimétrico y contribuye a la χ² de simetría casi igual para todo centro.
- **Efecto geométrico** (`geometry_effect_amplitude` / `remove_geometry_effect`),
  portado de NORMOS: modulación de la tasa de cuentas con la POSICIÓN
  del transductor, modelada como `A·sin(π(i−c)/PHALF)` y ajustada por mínimos
  cuadrados sobre las diferencias espejo. Es un **diagnóstico**, no una
  corrección: al doblar se cancela exactamente, así que no toca el ajuste. Se
  expone en `HeadlessSession.geometry_effect`, en el payload de sesión y en el
  resumen del CLI, con aviso si supera el 1 % de la base. En los espectros de
  referencia sale a 3–6·10⁻⁵ (espectrómetro sano).
- **Dos ciclos de búsqueda del folding point** (`CENTER_SEARCH_CYCLES = 2`),
  como NORMOS: el primero localiza en la ventana ancha, se resta el efecto
  geométrico estimado con ese centro y el segundo refina en ±6 canales (el
  `MS=25` de NORMOS). Sobre un sexteto sintético con centro 255.77 el error
  pasa de +0.0036 a −0.0006 canales.
- **Se dejan de perder los canales de borde**: `EDGE_TRIM_DEFAULT` pasa de 1 a
  **0** y el recorte lo decide `edge_outlier_trim` mirando los datos — solo se
  van los extremos que sean canales muertos de verdad (caída >20 % respecto a
  sus vecinos; un canal a cero deja el punto doblado al 50 %). El espectro
  doblado pasa de N/2−2 a **N/2 puntos**. El recorte fijo tiraba dos puntos
  buenos: el primero del array doblado promedia los canales adyacentes al
  vértice, los más fiables, y solo el último toca los extremos. `velocity_axis`
  deduce ahora el recorte del número de puntos, así que la escala no se estira
  con el recorte adaptativo. Unificado con la GUI Qt (`_edge_trim`) y con
  `core.session`, que forzaba su propio 1 y anulaba la mejora en el CLI.
  El guardia de la BÚSQUEDA del centro se mantiene aparte
  (`CENTER_SEARCH_EDGE_GUARD = 1`): ahí sí hace falta.
- Golden recalibrado por tercera vez al conservar los 2 canales; todos los
  parámetros se mueven ≤2·10⁻⁴.
- Tests: `tests/test_folding_interp.py` (22 nuevos).

### Asimetría de línea (AKS) y convenio de intensidades

Nivel 1 de la comparación con NORMOS (forma de línea).

- **Asimetría de línea por interferencia (AKS de NORMOS-SITE)**, capacidad que
  faltaba: nuevo parámetro global ajustable `line_asym`, que multiplica cada
  perfil por `1 − A·(v−v₀)/Γ`. Con 0 (el
  defecto) el modelo es idéntico al histórico. Vive en
  `core.physics.lorentzian`, así que lo heredan el sexteto discreto, el
  Hamiltoniano completo y el kernel de distribución.
  - Sonda sobre el binario demo 27.01.1994: AKS está **operativo** (no es de
    los interruptores inertes del demo) y la fórmula
    describe al ejecutable — rms 1.2·10⁻⁴, el suelo de precisión de su
    `.PLT`, frente a 5.9·10⁻³ con el signo invertido.
  - Divergencia deliberada: SITE aplica AKS solo a la mitad lorentziana de su
    pseudo-Voigt (su parte gaussiana lo ignora); aquí se aplica al perfil completo.
- **Convenio de razones de intensidad** `core.physics.intensity_convention`:
  `"depth"` (histórico, razones de profundidad) o `"area"` (razones de ÁREA).
  El patrón 3:2:1 son probabilidades de transición, o sea **áreas**, y es lo
  que significan D13/D23 en NORMOS; con `gamma2`/`gamma3` libres los dos
  convenios se separan hasta un 100 % en A13. Opt-in: el defecto no cambia
  porque cambiaría el significado de los parámetros de sesiones guardadas.
- **CLIs**: `--line-asym` y `--intensity-convention` en `mossbauer_fit_cli.py`
  y en `fit_bhf_distribution_cli.py`.
- **Serie M del banco de validación** (`validacion/generador/series_M.py`):
  round-trip SITE→Fitbauer con AKS ∈ {−0.40, −0.15, +0.10, +0.30, +0.60}
  sobre singlete (M1), doblete (M2) y sexteto con intensidades libres (M3),
  más un control sin AKS (M4). `line_asym` se recupera a 5·10⁻⁶ (M1/M2) y
  3·10⁻³ (M3, degenerado con D13/D23); el control devuelve 0 (−3·10⁻⁵), es
  decir no inventa asimetría donde no la hay. Todos los |z| ≤ 2.3.
  `depth` se excluye de la comparación en esta serie: con asimetría fuerte
  casi la mitad del espectro queda por encima de la base y el percentil 90
  con el que el banco normaliza reescala todo ~0.2 %, arrastrando a `depth` y
  `baseline` juntos (su cociente sigue exacto a 4·10⁻⁶).
- No se corrige: el pseudo-Voigt de David (1986) es la aproximación de SITE
  —Fitbauer usa el Voigt exacto—, y que SITE descarte en silencio las líneas
  con área ≤ 0 es una diferencia de robustez a nuestro favor.
- Tests: `tests/test_forma_linea_normos.py` (19 nuevos).

### Convenio de posiciones del sexteto seleccionable

Primer resultado de la comparación sistemática con NORMOS
(nivel 0: constantes y patrón de líneas).

- **Hallazgo**: SITE deriva las posiciones del sexteto de los momentos
  nucleares (GFACT=0.090604, GFR=−0.5714, Eγ=14.4 keV),
  no del patrón publicado de α-Fe que usa Fitbauer. A 33 T da
  ±5.326107 / ±3.083577 / ±0.841047 frente a ±5.3285 / ±3.0835 / ±0.8385.
  **La diferencia no es una escala**: la razón de momentos de SITE (−1.7142)
  no es la que implica α-Fe (−1.71723), así que tras el mejor factor de
  escala queda un residuo IRREDUCIBLE de ±2.8·10⁻³ mm/s en las líneas
  internas — es antisimétrico, ni δ ni ΔE_Q lo absorben. Verificado contra el
  binario demo 27.01.1994 ajustando un sexteto sintético del banco: el
  ejecutable coincide con la fórmula de los momentos a 6·10⁻⁶ mm/s.
- **`core.constants.sextet_pattern(nombre)`** — convenio seleccionable con
  gestor de contexto (mismo patrón que `core.physics.line_profile`):
  `"alpha_fe"` (por defecto, sin cambios) y `"normos"`. Como todo el núcleo
  deriva de esta única fuente, el convenio gobierna a la vez el sexteto de
  primer orden, el Hamiltoniano completo (ω_e/ω_g pasan a leerse del patrón
  activo en vez de ser constantes congeladas), Blume–Tjon y el kernel de
  distribución.
- **CLIs**: `--sextet-pattern {alpha_fe,normos}` en `mossbauer_fit_cli.py` y
  en `fit_bhf_distribution_cli.py`.
- **Efecto medido** sobre el espectro `B1_x1` del banco (SITE, BHF=33 T):
  con `alpha_fe` Fitbauer recupera 32.9860 T (−0.014 T) y con `normos`
  32.999995 T, bajando el rms del residuo de 3.3·10⁻⁵ a 2.6·10⁻⁶. Esto
  sustituye al factor global `k=0.9996195` que se venía usando para comparar
  con NORMOS, que solo era exacto con anchuras de línea iguales (el k
  efectivo va de 0.99957 a 0.99984 según W13).
- Tests: `tests/test_patron_sexteto.py` (9 nuevos). El comportamiento por
  defecto no cambia.

### Fuente polarizada y nuevas comparaciones con NORMOS

Se cerró la última capacidad pendiente y se corrigieron atribuciones
(informe §19):

- **Fuente polarizada** (paridad METHOD=4/POLAR de NORMOS-DIST):
  `polarized_sextet_absorption` — peine de 36 líneas fuente×absorbente con
  intensidades por selección de helicidad desde primeros principios
  (I(i,j) ∝ |m_q(i)|²|m_q(j)|² Σ_λ |d¹_{q_iλ}(θ_s)|²|d¹_{q_jλ}(θ_a)|²).
  Validada contra el binario de DIST a 0.4 % del pico (θ_s=0) y 1.1 %
  (θ_s=90); round-trip del banco (L7): ⟨B⟩ a 0.08 T. Disponible como
  kernel de distribución (`kernel_treatment="polarized"`) y en el CLI
  (`--source-polarized --source-bhf --source-theta --absorber-theta`).
  Tests: 3 nuevos en tests/test_mejoras_v4_19.py.
- **Corrección de atribución**: la desviación del HAMILT de SITE-1994 no es
  una aproximación analítica (su GMFP es exacto, incluida la coherencia del
  fundamental) sino DEGRADACIÓN NUMÉRICA de su diagonalizador (precisión
  simple).
  La conclusión práctica no cambia: Fitbauer es más exacto.
- **Voigt de SITE resuelto**: el binario 1994 usa STG(n) como σ gaussiana
  (mm/s en paramagnéticos — la misma convención de Fitbauer —, Tesla en
  sextetes); deja de ser "no validable".
- **Serie V (Voigt) validada**: round-trip σ paramagnética a ≤4e-3 mm/s
  (σ libre en el ajuste discreto) y σ_B magnética exacta con la forma
  Gaussiana de distribución.
- **Fuente polarizada expuesta en la GUI Qt**: casilla + B fuente + ángulos
  en el panel de distribución, con sesión, i18n (8 idiomas), manuales y
  test de cableado.
- Relajación cerrada como no-validable con el binario (BSAT ausente del
  namelist; espectros colapsados incluso con OME=0): física de referencia
  identificada (Blume de dos estados, OME en mm/s), cableado del demo
  irreproducible por caja negra.
- Resueltos además: EXACT (perturbativo en R=−14.755·QUP/H; S2T comparte
  ranura con D23), GAX (+90° = convención zxz del binario), IFGK inerte con
  IFSC, IFTRAN idéntico al de Fitbauer, convenio BKG exacto, relajación con
  OME en mm/s (mapeo completo pendiente).

### Auditoría y endurecimiento de la suite de tests

Tras cazar el bug de la ventana en blanco (un test de presets usaba nombres
inexistentes y pasaba ejercitando el fallo), se auditó la suite completa
buscando esa clase de problema (tests que pasan sin verificar lo que dicen),
con verificación por mutaciones deliberadas del código:

- **Validación estricta de `treatment`** en `core.physics.sextet_absorption`
  y en el kernel de distribución: un tratamiento desconocido (typo, valor
  antiguo) caía EN SILENCIO al 1er orden — misma clase que el bug de
  presets; ahora lanza `ValueError`.
- **Test nuevo del sector de interferencia** del cristal único: una mutación
  del signo de la matriz d¹ (o de la fase e^{−iqφ}) pasaba la suite porque
  los tests axial/isótropo no ven la interferencia; ahora se compara contra
  la fórmula independiente de radiación M1 transversal (|A|²−|k̂·A|²).
- **Test de cobertura i18n**: toda clave `tr("...")` estática del código
  debe existir en el catálogo (antes una clave inexistente caía al default
  sin detectarse).
- ~20 endurecimientos más: el test del preset 3:2:1 ahora ejecuta el código
  de producto (extraído como `apply_preset_321`); los Monte Carlo de
  calibración de σ fallan ruidosamente si el motor deja de reportar errores
  (antes pasaban con cero aserciones); la familia "recuperación" arranca
  desplazada de la verdad (un ajuste no-op ya no pasa); estilos de gráfico
  verificados contra el registro y el rc aplicado; aserciones tautológicas o
  invertibles corregidas; fugas de estado global (Qt estáticos, perfil
  Voigt) restauradas en finally. Suite: 352 tests.

## v4.19.0 — tres capacidades de paridad con NORMOS: cristal único, kernel Hamiltoniano en distribuciones y fondo v³/v⁴

Cierra tres de las cuatro capacidades que el veredicto del banco
(validacion/informe/VEREDICTO.md) señalaba como "lo que le falta a Fitbauer
para llegar a NORMOS" (queda solo la fuente polarizada, bajo demanda):

- **Cristal único / muestra orientada** (`quad_treatment="hamiltonian_sc"`):
  el haz γ deja de promediarse isótropo y toma dirección fija (parámetros por
  componente `bex`/`gax`, polar/azimutal en el marco del EFG) con suma
  COHERENTE entre canales de radiación (matriz de Wigner d¹). En el límite
  axial reproduce los patrones clásicos 3:0:1 (haz ∥ B) y 3:4:1 (haz ⊥ B) y
  su promedio isótropo recupera el polvo a 1e-15. Equivale al IFSC/BEX/GAX de
  SITE; re-ajuste del banco K3: χ²red 3.5–20 → 2.3–3.4 con intensidades
  FIJAS (el residuo restante es la aproximación de SITE-1994). Convención
  descubierta: el GAX del demo está desplazado 90° del azimut geométrico.
- **Kernel Hamiltoniano en distribuciones** (`kernel_treatment="hamiltonian"`
  en el panel de distribución y `--kernel-treatment hamiltoniano` en el CLI):
  cada columna del kernel P(BHF) es el promedio de polvo del Hamiltoniano
  completo (EFG aleatorio, control η); ΔEQ pasa a ser el módulo del EFG —
  análogo exacto (no perturbativo) del EXACT/QUP de NORMOS-DIST. La textura
  del kernel va ligada a B (marco del campo, nueva
  `full_hamiltonian_lines_field`). Round-trip sintético: momentos exactos;
  banco L4: σ a QUP=1 pasa de +2.4 T (1er orden) a +1.0 T (resto =
  aproximación perturbativa del propio EXACT).
- **Fondo cúbico/cuártico** (`curv3`/`curv4`, panel de calibración): paridad
  con BKG(4)/BKG(5) de NORMOS; banco K2: el fondo cúbico pasa de χ²red 2.5
  (sesgo documentado) a exacto, y el cuártico nuevo se recupera a 3 cifras.

Todo expuesto en la GUI Qt (menú contextual de ΔEQ, panel de distribución,
calibración) con sesiones, i18n en 8 idiomas y manuales ES/EN recompilados.
Tests nuevos: tests/test_mejoras_v4_19.py (11). Validación:
validacion/generador/valida_v4_19.py e informe §18.

Corrección: si el layout guardado en los ajustes referenciaba un preset o
layout personalizado que ya no existe tras actualizar, la ventana arrancaba
EN BLANCO (todos los paneles ocultos). Ahora un nombre huérfano o un spec
sin paneles cae automáticamente al preset por defecto (test de regresión en
tests/test_qt_app.py).

## v4.18.1 — 2ª ampliación del banco NORMOS (series K/L) y tres ajustes de paridad

Con el manual de NORMOS (Brand 1990) se amplió el banco de validación con
pruebas de **extremos y centro** de cada capacidad de SITE/DIST que faltaba
(octetes NLINE=8, fondos BKG(k), cristal único IFSC, ligaduras nativas NDEX,
binomial CONC, Czjzek, PNEG, EXACT, textura D23 en distribuciones; informe
§16, ~50 espectros y ~230 filas nuevas). Tres huecos de paridad detectados y
corregidos (tests en `tests/test_mejoras_banco_normos2.py`; suite 337):

- **`wide_delta` amplía también ΔEQ** a ±2·(v_max+2): SITE admite dobletes
  con ΔEQ=5 y la cota clásica ±4 degeneraba el ajuste (caso K5_dob_q5:
  χ²red 82 → 1e-7).
- **Cota de `slope` ±0.005 → ±0.02**: los fondos lineales de NORMOS
  (BKG(2)) alcanzan 7.5e-3 mm/s⁻¹ (caso K2_lin_p60: χ²red 61 → 3e-7).
- **`--d13`/`--d23` en `fit_bhf_distribution_cli.py`**: textura del kernel
  de distribución (convenio de áreas NORMOS-DIST; el kernel 3:2:1 fijo
  sesgaba σ hasta +134 % con D23≠2, serie L6).

## v4.18.0 — cuatro extensiones de modelo derivadas del banco de validación NORMOS

Un banco round-trip contra NORMOS-SITE/DIST (327 espectros sintéticos, ~850
ajustes; `validacion/informe/INFORME.md`) localizó los sesgos de modelo de
Fitbauer. Esta versión los elimina con cuatro extensiones **opt-in** (el
comportamiento por defecto no cambia; los 310 tests previos pasan intactos):

- **Hamiltoniano estático completo** (`quad_treatment="hamiltonian"`):
  diagonalización general con EFG no axial (nuevos parámetros por componente
  `eta`, `phi`) e **intensidades de transición calculadas desde los
  autovectores** (Clebsch-Gordan, promedio isótropo del haz, 8 líneas con las
  ΔmI=±2 incluidas; regla de suma conservada). Sesgo mediano del banco:
  |ΔBhf| ×23 menor en A4 (axial) y ×33 en A5 (η≠0). Nota: a mezcla fuerte la
  implementación es MÁS exacta que NORMOS-SITE 1994, que degrada numéricamente los autovectores en su diagonalizador
  (informe §19) y viola la invariancia rotacional
  (demostrado en el informe §13).
- **Integral de transmisión** (`absorber_model="transmission"`): T = base −
  L_fuente ⊗ (1 − exp(−τ)) con kernel de fuente integrado por canal
  (`src_fwhm`, fijo por defecto en 0.097 mm/s) y `depth` como profundidad
  óptica (límite del ajuste relajado a 5 en este modo). Γ recuperada a
  ≤0.02 mm/s hasta t_a=30 (antes: +0.09 a t_a=10 con modelo fino).
- **Curvatura de base** (global `curv`, fijo a 0 por defecto): absorbe el
  efecto geométrico parabólico residual tras el doblado (sesgo de Γ 0.034 →
  8·10⁻⁵ con parábola del 1.5 %).
- **Integración del modelo sobre el canal** (`channel_sub`, por defecto 1):
  cuadratura Gauss-Legendre sobre la anchura del canal; con canal ≈ 1.3Γ el
  sesgo de Γ pasa de +0.091 a <0.002.

`core/session.py` expone todo en la capa headless (`channel_sub`, `curv`,
`src_fwhm` en plantillas/sesión); tests nuevos en
`tests/test_mejoras_normos.py` (límites exactos: θ=0 ≡ 1er orden, regla de
suma, invariancia rotacional, límite fino, identidades por defecto).

**GUI, ayudas y robustez** (3ª fase):

- Todo lo anterior queda expuesto en la GUI Qt: tratamiento «Hamiltoniano
  completo» en el menú contextual de ΔEQ (con controles η y φ del componente),
  «Integral de transmisión» en el selector de absorbente (+ control «Γ fuente»),
  «Curvatura base» en calibración, e «Integración por canal», «Líneas sueltas»
  y «Escalado global automático» en Opciones avanzadas. Persistencia en
  settings y sesiones; los ajustes devuelven curv/src_fwhm al panel.
- **Robustez del motor** (banco §6.10): (1) el corte por estancamiento del
  multistart ya no abandona mientras el mejor χ²red siga alto; (2) escalado
  automático a evolución diferencial + refinado local cuando el multistart
  acaba con χ²red>10 (`auto_global`, activo por defecto en sesión/GUI).
  Re-medido el experimento de 20 semillas de dos sextetos solapados con
  arranques ±15 %: **de 8/20 fallos a 0/20**.
- Manuales de usuario ES/EN actualizados (capítulo Simular y ajustar:
  absorbente, cuadrupolo, opciones) y recompilados; cadenas i18n y capítulos
  de ayuda en los 8 idiomas.

Con el manual de NORMOS (R.A. Brand, 1990; `validacion/sitedistmanual.odt`)
se cerró además el resto de la lista de capacidades:

- **`wide_delta`** (`ModelState`, opt-in): límites de δ ampliados a ±(vmax+2)
  para usar singletes como líneas Lorentzianas libres en cualquier posición
  (caso C3 fuera de rango: χ²red 1702 → 0.0002).
- **GUI hasta 10 componentes**: `MAX_COMPONENTS` = 10 como fuente única en
  `core/params.py`, importado por los módulos Qt (antes 6 duplicado en tres
  ficheros); el banco había demostrado que el motor ajusta 10 sitios.
- El manual confirmó que la convención θ/φ y el promedio de polvo del nuevo
  Hamiltoniano coinciden con los de SITE, que las ligaduras de SITE
  (`NDEX/FACTOR/CONST`) son formalmente idénticas a las de Fitbauer, y
  permitió validar el kernel P(ΔEQ) contra la distribución continua real de
  DIST (`METHOD=6`). La relajación Ising del demo resultó no monotónica en
  OME y no permite verificar el mapeo cuantitativo OME(MHz)↔ν.

## v4.17.3 — traducción al portugués

- **Nuevo idioma: portugués** (europeo, AO90). Traducción completa desde el
  español de la interfaz (`locales/pt/strings.json`, 803 claves) y de los 30
  capítulos de la ayuda (`locales/pt/help.json`), con terminología revisada
  (Ficheiro, Dobragem, Desvio isomérico, Definições…) y registro formal
  unificado. Los placeholders de formato y los grupos temáticos de la ayuda
  se verificaron idénticos a `es`; el test de paridad de locales cubre ahora
  8 idiomas.
- `mossbauer_help.py`: fallback «(definições)» para `{settings_path_str}`
  en portugués. El idioma aparece automáticamente en Vista → Idioma
  (descubrimiento por carpeta) y se incluye en los ejecutables (el spec ya
  empaqueta `locales/` completo).

## v4.17.2 — caza de bugs multi-agente II: E/S y folding, distribución, sesiones y CLIs

Segunda auditoría con cuatro revisores independientes (E/S+folding,
distribución, sesiones/estado, CLIs+i18n) y verificación manual de cada
hallazgo con scripts de reproducción. Corregidos 21 fallos + 1 refuerzo.

### E/S de datos y folding (`core/folding.py`, `mossbauer_ws5.py`)

- **La búsqueda del centro de doblado usaba una ventana fija 250.5–262.5**
  (válida solo para 512 canales) en la GUI y en `folded_velocity_data`: con
  256 o 1024 canales el centro detectado era absurdo (256.25 / 255.39) y el
  espectro se doblaba mal. El default ahora deriva de N (N/2 ± 20, como ya
  hacía `core.session`).
- **`chi2_for_center` deflactaba el χ² de los candidatos junto al borde**:
  saltaba los pares fuera de rango pero normalizaba por el total. En modo seno
  con absorción débil (≤1 %) el centro se iba hasta 50 canales; ahora se
  normaliza por los pares realmente evaluados y el centro se recupera.
- **El χ² de simetría usaba `round` en vez de la interpolación del folding** y
  no excluía los canales de borde: un canal 1 muerto (habitual en ADT reales)
  sesgaba el centro ±0.4 canales — con la normalización nueva, hasta +1.8. El
  χ² ahora interpola igual que el fold y excluye `EDGE_TRIM_DEFAULT` canales
  extremos; el sesgo queda < 0.01 canales. *(Recalibrados los golden del CLI:
  el centro se mueve ≤ 0.16 canales; δ/BHF/ΔEQ no cambian a 1e-4.)*
- **`read_normos_plt_velocity` se envenenaba con títulos con dígitos**
  (`Fe3O4`, `T=300K`, `Fc211025` → vmax = 211025 mm/s sin error): ahora solo
  cuentan las líneas puramente numéricas del .PLT.
- **`load_velocity_csv` corrompía en silencio CSV con decimales de coma**
  (locale es_ES): la coma dentro de campo sin punto se interpreta ahora como
  separador decimal; la coma entre columnas sigue funcionando.
- **`folded_velocity_data` (CLIs de distribución) no recortaba bordes**: el
  canal muerto de un ADT real entraba como línea de absorción falsa del 8.5 %.
  Ahora aplica el mismo `edge_trim=1` y eje que GUI/sesión.
- **Un WS5 truncado (sin `</data>`) anteponía números de la cabecera XML**
  como cuentas (espectro desplazado en silencio): ahora se usa el contenido
  tras `<data>` y un XML sin bloque legible da error claro.

### Distribución (`mossbauer_distribution.py`, `gui/distribution_fit.py`, `core/`)

- **Los nítidos Relajación/Blume-Tjon/Néel se ajustaban con un patrón de
  líneas erróneo** ([3, 4, 1] en vez de [3, 2, 1]): la conversión de
  intensidades GUI→engine solo se aplicaba al tipo Sextete. Ahora aplica a los
  cuatro tipos magnéticos y el subespectro dibujado coincide con el ajustado
  (desajuste 0.665 → ≤ 2.4e-4).
- **`sharp_component_params` no traducía la convención engine→core** (latente;
  el test que la consagraba se ha corregido): ahora las intensidades
  `int2_rel`/`int3_rel` se traducen al vector canónico y la reconstrucción
  reproduce el kernel del ajuste exactamente.
- **Gaussiana/VBF/Binomial/Fija ignoraban baseline/slope FIJOS** (los
  ajustaban libres y sobreescribían el valor fijado por el usuario, también
  vía CLI `--no-fit-baseline`/`--no-fit-slope`): los cuatro motores aceptan
  ahora `fit_baseline`/`fit_slope` y la GUI/CLI los pasan siempre.
- **Binomial y Fija heredaban el perfil de línea de un ajuste anterior**: no
  envolvían su kernel en `line_profile(...)` y `fit_discrete` dejaba el perfil
  en el estado global (un discreto Voigt previo cambiaba la curva hasta 0.04).
  Doble arreglo: ambos motores aceptan `profile`/`voigt_sigma` y
  `fit_discrete` restaura el estado global al salir.
- **La L-curve en modo P(IS) escaneaba `variable="bhf"`** con la malla de IS
  interpretada como teslas: ahora escanea `variable="delta"`.
- **VBF: σ en la cota inferior subdesbordaba la gaussiana discretizada** (todo
  ceros con μ entre nodos → componente desaparecido con jacobiano nulo): se
  colapsa al nodo más próximo.

### Sesiones y estado (`gui/session_io.py`, `gui/state.py`, `core/session.py`)

- **Las 4 sesiones de distribución de ejemplo del repo no cargaban**
  (`AttributeError`): las sesiones legacy guardan `sextet_enabled`/
  `component_kind`/`intensity_mode` como listas y el cargador (GUI y
  `ModelState.apply_template`) asumía dicts. Ahora se normalizan.
- **Las sesiones legacy perdían los ajustes del panel de distribución**
  (`dist_bmin/bmax`, `nbins`, Γ, log α… dentro de `vars`): el cargador ahora
  mira también dentro de `vars`.
- **Restaurar una sesión de espectro CSV corrompía los datos**: la recarga
  usaba siempre el lector WS5+folding; ahora bifurca por extensión igual que
  *Abrir* (las dos columnas ya no se leen como cuentas intercaladas).
- **Multistart = 0 no sobrevivía al reinicio** (`int(x or 8)` convertía el 0
  válido en 8): default solo si el valor es None.

### CLIs, i18n y utilidades

- **`mossbauer_fit_cli --out` igual a la plantilla o al espectro los
  destruía sin aviso** (rc=0): ahora falla con rc=2 antes de ajustar.
- **`fit_bhf_distribution_cli --scan-alpha` con forma no-histograma** se
  validaba tras completar el ajuste y escribir 2 de 3 ficheros: ahora es un
  error de `parse_args` (rc=2, sin salida parcial). Entrada inexistente da
  mensaje limpio en vez de traceback.
- **10 claves i18n usadas en el código no existían en ningún locale** (la GUI
  en EN/FR/DE/JA/RU/CH mostraba el texto español): añadidas a los 7 idiomas
  con test de paridad de claves. La ayuda además sustituye ahora solo los
  placeholders conocidos (un capítulo con llaves literales no rompe el
  formateo).
- `find_crossing` con barrido vacío devolvía crash (`argmin` de secuencia
  vacía) → `(None, None)`; el filtro local del navegador web restaura las
  filas al borrar la búsqueda; cancelar el diálogo «Nota» aborta la subida de
  sesión; la heurística de prerelease del updater compara tokens (ya no marca
  `-mac`/`-stable`/`-final` como prerelease); `_iter_paginated` tolera
  respuestas DRF sin paginación.

21 tests de regresión nuevos (`tests/test_bugfixes_v4_17_2.py`); suite
completa en verde.

## v4.17.1 — Γ inicial físico en «Inicializar desde mínimos»

- **El estimador de anchura CWT proponía Γ ~3× demasiado grande**: para una
  Lorentziana de FWHM Γ, la escala Ricker de máxima respuesta cumple
  2·a·dv ≈ 2.85·Γ (ratio empírico estable 2.6–3.0 en Γ = 0.2–1.0 mm/s), pero
  la conversión no aplicaba ese factor. Resultado: α-Fe arrancaba con
  Γ = 0.75 mm/s (real ≈ 0.28), hematita con 0.94 y magnetita saturaba el tope
  de 2.0 — el autoajuste partía de líneas absurdamente anchas y la rama CWT era
  además inconsistente con la rama directa a media altura (que sí mide FWHM).
- Con la calibración (`_CWT_LORENTZ_WIDTH_RATIO = 2.85`): α-Fe → 0.26,
  hematita → 0.33, magnetita → 0.46/0.73. Test de regresión nuevo; suite
  completa 288 en verde.

## v4.17.0 — caza de bugs multi-agente: motor, GUI, sesiones y CLI

Auditoría en profundidad con cuatro revisores independientes (motor de ajuste,
GUI, sesiones/estado, CLI+i18n) y verificación manual de cada hallazgo.
Corregidos 20 fallos; i18n resultó estar limpio (793 claves idénticas y
placeholders coherentes en los 7 idiomas).

### Motor de ajuste (`core/fit_engine.py`, `core/session.py`)

- **Vmax negativo + «Ajustar velocidad» invertía el eje**: el optimizador
  trabaja con |vmax| pero el reescalado dividía por el vmax de referencia con
  signo → el eje quedaba des-invertido en todas las iteraciones (δ espejado) y
  el signo se perdía al terminar. Ahora el signo de la convención de eje se
  conserva (triangular y seno).
- **`fit_center` roto fuera de 512 canales**: los límites del centro caían al
  default (250, 263); con otros tamaños el centro quedaba clavado en el límite
  y el re-doblado destruía el ajuste. Ahora los límites derivan de N (N/2 ± 7).
- **σ Poisson en modo seno**: la fórmula asumía el promedio de dos canales del
  doblado (÷2) también en seno (sin doblar) → σ subestimada ×√2 y χ² inflado
  ×2; ídem en la generación de réplicas bootstrap. Corregido en ambos sitios.
- **Perfil de verosimilitud con `fit_center` comparaba datasets distintos**: el
  χ² mínimo venía de los datos re-doblados en el centro ajustado c\*, pero los
  puntos del perfil usaban los datos del centro inicial → Δχ² con offset
  constante (verificado: +72.5 en α-Fe) e intervalos `null` silenciosos en el
  CLI. Ahora el perfil se condiciona al dataset de c\* (re-doblado + χ² mínimo
  recalculado sobre él).
- **Los errores de vmax/centro/σ ajustados se descartaban**: la covarianza los
  calculaba pero se truncaba a los parámetros libres «normales». Ahora se
  informan (GUI, informes y CLI).
- **Réplicas bootstrap/perfil**: usaban la σ-Voigt pre-ajuste con «Ajustar σ»
  activo y no heredaban la forma de onda. Corregido.
- **`HeadlessSession` no re-doblaba tras `fit_center`** (el análogo headless
  del bug de GUI de v4.16.1): sesión y stats quedaban incoherentes; en seno el
  eje usaba la fase vieja. Ahora re-dobla (o actualiza la fase) y además la
  salida del CLI muestra centro/vmax/σ ajustados (antes invisibles).
- **«Propagar incertidumbre de calibración» era un no-op**: `sigma_vmax` no se
  cableaba nunca. Ahora se toma de la calibración asociada (si consta σ de
  vmax) y el inflado de errores funciona.

### GUI

- **Menú Ajuste → Avanzado → Modelo de absorbente no hacía nada**: solo
  escribía un atributo que el siguiente cambio de parámetro machacaba; el
  ajuste seguía usando el modelo del combo del panel. Ahora sincroniza el
  panel (y `sat_scale` se activa/agrisa correctamente).
- **Ajuste en serie (batch)**: el warm-start descartaba vmax/σ/sat_scale
  ajustados y al cerrar el diálogo el plot y el panel de info no se
  refrescaban (quedaban con el modelo previo al batch). Corregido.
- **Bootstrap sin ajuste previo**: el ajuste base calculado internamente se
  registraba como resultado pero no se volcaba a los widgets ni al plot.
- **`_sync_constraint_targets` desbloqueaba las señales a mitad de carga de
  sesión** (ponía `_building=False` incondicionalmente): con restricciones
  activas, la restauración podía re-detectar el centro y pisar el guardado.
- Menores: «Buscar centro» no actualizaba la etiqueta del fichero; exportar
  ajuste de distribución tras re-doblar podía desalinear el modelo guardado.

### Sesiones (guardar/cargar, historial, deshacer)

- **Restaurar un componente con tipo distinto machacaba valores recién
  restaurados** (int1/int2 del doblete asimétrico): ahora se restaura primero
  el tipo y los modos (con re-layout del grid, que antes quedaba agrisado
  obsoleto) y después valores y casillas «Fijo».
- **Restaurar desde otro modo pisaba el patrón activo/inactivo de componentes**
  y **recortaba los valores de la malla con los rangos de la variable
  anterior**: el modo se restaura ahora antes que las casillas y valores.
- Menores: la rama de cuentas embebidas no limpiaba resultados runtime ni el
  mapa 2D; una sesión sin calibración heredaba la calibración previa; una ruta
  de P fija previa sobrevivía a sesiones sin ella; `multistart_n: null` de
  sesiones antiguas abortaba la carga completa.

### CLI de distribución

- **Default de Γ unificado (0.36 mm/s, fuente única en `core.params`)**: el
  pipeline web usaba 0.18 como fallback sin sidecar mientras GUI y CLI usaban
  0.36 — el mismo espectro daba P(BHF) distintas según el punto de entrada.
  Nota: los resultados del pipeline web sin `--gamma` ni sidecar cambian
  respecto a versiones anteriores (kernel más ancho → distribución más
  estrecha); pasar `--gamma 0.18` reproduce el comportamiento antiguo.

7 tests de regresión nuevos (todos fallan sin los fixes); suite completa: 287
en verde, golden headless incluido.

## v4.16.3 — auditoría de sesiones: todo se guarda y se restaura

Auditoría de la persistencia (sesiones, historial de ajustes, undo) comprobando
que cada ajuste de la GUI se guarda en el payload y se restaura al cargarlo.
Dos huecos encontrados y corregidos:

- **La malla 2D no se persistía**: los controles del eje Y de la distribución 2D
  (`qmin`/`qmax`/`qbins`/`log α_q`) no formaban parte del estado de sesión — al
  recargar volvían a sus valores por defecto. Ahora se guardan y restauran
  (`dist_qmin`/`dist_qmax`/`dist_qbins`/`dist_log_alpha_q`).
- **Las casillas «Fijo» de calibración no se restauraban**: `baseline`, `slope` y
  `sat_scale` guardaban su estado fijo/libre en la sesión pero al cargarla solo
  se restauraban las de los componentes (y σ vía «Ajustar σ»). Ahora se restauran
  también las tres de calibración.

Como el historial de ajustes y «Deshacer ajuste» reutilizan el mismo payload,
ambos quedan corregidos a la vez. Test nuevo de **ida y vuelta completa**
(`test_session_payload_full_roundtrip`): guardar → cargar → guardar debe
reproducir el `model_state` exactamente, con lo que cualquier deriva futura
entre guardado y restauración hará fallar la suite.

### Documentación

- Manuales ES y EN: documentadas la casilla «Ajustar folding point dentro del
  ajuste» (§ El folding y el centro) y el diálogo «Historial de ajustes»
  (§ Herramientas de ayuda al ajuste); PDFs recompilados.
- Verificado que la ayuda in-app cubre en los 7 idiomas el folding point
  ajustable, sesiones, historial, absorbente grueso/saturación, L-curve,
  bootstrap, verosimilitud perfilada, CLI, mínimos y batch (misma estructura de
  30 capítulos por idioma).

## v4.16.2 — auditoría: todo lo ajustable se vuelca a la GUI

Auditoría sistemática del camino widget → estado → motor → resultado → widget para
todos los parámetros ajustables (calibración, componentes, distribución, sesiones).
Dos huecos encontrados y corregidos (mismo patrón que el del centro en v4.16.1):

- **`sat_scale` no se volcaba tras el ajuste**: con absorbente grueso y la casilla
  «Fijo» desmarcada, el motor ajustaba la escala de saturación pero `on_fit` no
  escribía el valor ajustado en el widget de calibración. Ahora sí.
- **Cargar sesión / deshacer ajuste no re-doblaba con el centro guardado**: la
  restauración doblaba los datos con el centro auto-detectado y luego ponía el
  centro de la sesión solo en el widget — datos y widget quedaban incoherentes
  (relevante tras guardar una sesión con centro ajustado). Ahora, si el centro de
  la sesión difiere del auto-detectado, se re-dobla con él.

Verificado además (sin cambios): baseline, slope, vmax («Ajustar velocidad», con
recálculo del eje), σ-Voigt («Ajustar σ»), parámetros de componentes y targets de
restricciones en modo discreto; y en modo distribución δ/ΔEQ/Γ, pendientes de
correlación, parámetros de nítidos y pesos, respetando las casillas «Fijo».
Tests de regresión nuevos en `tests/test_qt_app.py`.

## v4.16.1 — el centro ajustado vuelve a la GUI

- **«Ajustar centro» no se reflejaba en la interfaz**: el motor de ajuste sí
  optimizaba el folding point (corregido en v4.15.0), pero la GUI descartaba el
  resultado — no volcaba el centro ajustado al widget de calibración ni re-doblaba
  los datos con él, por lo que el usuario veía siempre el mismo valor. Ahora, tras
  el ajuste discreto con «Ajustar centro» activo, el widget muestra el centro
  ajustado y los datos se re-doblan con él (GUI y motor quedan coherentes).
  Test de regresión en `tests/test_qt_app.py::test_fit_center_updates_widget_and_refolds`.

## v4.16.0 — renombrado del repositorio a Fitbauer (release acumulativa)

> **Nota de release.** Ésta es la primera versión publicada en GitHub desde `v4.14.2`:
> las versiones intermedias `v4.14.3` y `v4.15.0` se documentaron en este CHANGELOG pero
> nunca se tagearon/publicaron por separado. Por tanto, las notas de la release `v4.16.0`
> agrupan **todo** lo hecho desde `v4.14.2`: el renombrado del repositorio (abajo), la
> paridad completa GUI ↔ línea de comandos y la física unificada (ver [v4.15.0](#v4150--todos-los-ajustes-desde-línea-de-comandos-física-unificada-y-correcciones))
> y el registro en los menús del sistema (ver [v4.14.3](#v4143--el-instalador-registra-fitbauer-en-los-menús-del-sistema)).

El repositorio de GitHub se ha renombrado de `Mossbauer` a **`Fitbauer`**, alineándolo
con el nombre del programa. Se actualizan todas las referencias codificadas al slug del
repositorio para que apunten a `sullymike/Fitbauer`:

- **Actualizador** (`mossbauer_updater.py`): `GITHUB_REPO = "sullymike/Fitbauer"`, que
  propaga a las URLs de la API, el feed atom, la página de releases y las descargas. La
  comprobación de actualizaciones y la descarga de nuevas versiones usan ya el nombre nuevo.
- **Ayuda** (`gui/help.py`): enlace al manual en inglés (`MANUAL_EN_URL`).
- **Documentación** (`INSTALL_EN.md` y `docs/`) y el `git clone`/`cd`.

GitHub mantiene la redirección desde el nombre antiguo, por lo que los enlaces previos
siguen funcionando; este cambio evita depender de esa redirección.

## v4.15.0 — todos los ajustes desde línea de comandos, física unificada y correcciones

Auditoría completa del programa (fallos, duplicados, menús, ayuda) y paridad
GUI ↔ CLI:

### CLI: paridad completa con la GUI

- **`fit_bhf_distribution_cli.py`** ahora expone todo el motor de distribución:
  `--variable quad` (P(ΔEQ) con `--fixed-bhf`), `--shape
  histograma|gaussiana|vbf|binomial` (+`--vbf-components`), `--reg-mode
  tikhonov|tv|maxent`, `--profile Voigt` + `--voigt-sigma`, correlaciones
  `--delta-slope`/`--quad-slope` y la distribución 2D `--dist-2d`
  (+`--qmin/--qmax/--nbins-quad/--alpha-quad`). El `--scan-alpha` respeta
  ahora regularizador/variable/perfil.
- **`mossbauer_fit_cli.py`**: `--bootstrap N` (errores Monte Carlo),
  `--profile-likelihood` (intervalos asimétricos 1σ/2σ por Δχ²=1/4) y serie
  con **warm-start secuencial** al pasar varios `--spectrum` (espejo del
  batch de la GUI).
- Manual en inglés: nuevo apéndice «Command-line tools (headless fitting)»;
  `BHF_DISTRIBUTION.md` actualizado. Tests nuevos en `tests/test_cli_extended.py`.

### Corrección de fallos (auditoría)

- **«Ajustar centro» era un no-op en modo triangular**: el re-doblado por
  iteración nunca casaba con la malla recortada (`edge_trim`) y se descartaba.
  Ahora recorta bordes simétricamente y el centro se ajusta de verdad.
- **Bootstrap y verosimilitud perfilada** no propagaban `norm_factor`: en modo
  Poisson las réplicas usaban otra escala de σ (σ_MC e intervalos sesgados).
- **CLI**: la plantilla se aplica antes de cargar el espectro, con lo que
  `drive_form="sine"` dobla correctamente.
- El diálogo de bootstrap respeta el idioma de la interfaz.

### Física unificada (fuente única)

- Los perfiles de absorción de `mossbauer_distribution.py` (sextete, singlete,
  doblete, relajación, Blume-Tjon, Néel) son ahora adaptadores finos sobre
  primitivos nuevos de `core/physics.py` (`sextet_line_positions`,
  `sum_lorentzian_lines`, `two_state_sextet_absorption`,
  `relaxation_transition_factors`, `match_positive_area`). Equivalencia
  garantizada por 21 tests de caracterización (atol 1e-12) y salida del CLI
  idéntica bit a bit antes/después.
- `mossbauer_ws5.py` reexporta de `core.folding`; `read_normos_sidecar_params`
  plano es adaptador de la versión canónica. Retirado `fold_mossbauer.py`
  (legacy sin usuarios). Persistencia de `settings.json` centralizada en
  `core/data_io.py` (`load_settings`/`update_settings`).

### Ayuda y menús

- Ayuda in-app (7 idiomas): eliminados los restos de Plotly/QtWebEngine
  (retirados en v4.13.1) y documentadas las acciones que faltaban («Mostrar
  área de componentes», «Límites de parámetros…», «Manual (PDF)»).
- «Manual (PDF)» entra en el registro de atajos configurables.

## v4.14.3 — el instalador registra Fitbauer en los menús del sistema

`install.py` ahora, además de crear el entorno y los lanzadores, **añade Fitbauer a
los menús de aplicaciones** del sistema (por-usuario, sin permisos de administrador),
para poder abrirlo desde el menú con su icono:

- **Linux**: fichero `~/.local/share/applications/fitbauer.desktop` (categoría
  `Education`, `Exec` al Python del `.venv`) e icono en `hicolor/256x256/apps`;
  refresca las cachés (`update-desktop-database`, `gtk-update-icon-cache`) si están.
- **Windows**: acceso directo dentro de una carpeta propia *Fitbauer* del menú Inicio
  (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Fitbauer\Fitbauer.lnk`) creado con
  PowerShell/WScript.Shell (sin dependencias extra), apuntando a `pythonw` para no
  abrir consola, con el icono `.ico`.
- Nuevas opciones de CLI: `--menu-only` (solo registrar), `--no-menu` (instalar sin
  tocar menús) y `--uninstall` (eliminar la entrada). `INSTALL.md`/`INSTALL_EN.md`
  actualizados. Validado en Linux (`desktop-file-validate` sin avisos) e
  instalar/desinstalar limpio.

## v4.14.2 — distribución: «Gaussiana» pasa a ser VBF con N=1 (sin duplicar código)

La forma **Gaussiana** era un caso particular estricto de **VBF** (una sola
gaussiana): mismos parámetros libres (baseline, slope, A, μ, σ), misma malla y la
misma normalización de área. Se unifican ambos caminos.

- La GUI **mantiene la etiqueta «Gaussiana»** (opción amigable, sin jerga), pero
  internamente ajusta con `fit_vbf_hyperfine_distribution(n_components=1,
  profile="Lorentz")`. El resultado conserva `shape="Gaussiana"`, así que sesiones,
  informes y export siguen igual; ahora además reporta el componente como A/μ/σ.
- Se **elimina la función duplicada** `fit_gaussian_hyperfine_distribution`. VBF es
  su generalización (N>1, perfil Voigt, correlación δ(H)/ΔEQ(H)).
- Efecto colateral positivo: el camino antiguo dependía del **perfil de línea global
  ambiente** (podía «contaminarse» tras un ajuste discreto en Voigt); ahora fija el
  perfil explícitamente (Lorentz), como el resto de VBF.
- Test de regresión (`test_gaussiana_shape_is_vbf_single_lorentz`): recupera una
  gaussiana de BHF conocida y verifica que se conserva la etiqueta.
- **Documentación**: ayudas actualizadas en los **7 idiomas** (Gaussiana = VBF con
  N=1); el capítulo P(BHF) del manual lo aclara; y **nuevo anexo B del manual**
  («Ajuste por Voigt (VBF)», `docs/manual/appendices/apx_vbf.tex`) con la matemática
  completa: modelo directo y núcleo, perfil Voigt y la doble lectura del
  ensanchamiento, mínimos cuadrados y parametrización, áreas/poblaciones,
  correlación δ(H)/ΔEQ(H), el caso N=1 y comparación con el histograma.
- **Manual en inglés**: nuevo árbol `docs/manual_en/` con el manual completo
  traducido (capítulos y anexos), figuras regeneradas en inglés y `main.pdf`
  (76 págs., compila limpio). Se mantiene en paralelo al manual en español.
- **Enlace al manual en la app**: nueva acción **Ayuda → Manual (PDF)** que abre el
  manual **en inglés** (única versión enlazada): copia local `docs/manual_en/main.pdf`
  si está presente, o el PDF en GitHub en su defecto (robusto en builds congelados,
  que no empaquetan `docs/`). Cadena `help.manual` en los 7 idiomas.

## v4.14.1 — comprobar actualizaciones sin caer en el rate-limit (HTTP 403)

La comprobación de actualizaciones usaba solo la API REST de GitHub sin
autenticar (`api.github.com`), limitada a **60 peticiones/hora por IP**. En redes
con IP compartida (NAT, p. ej. una universidad) esa cuota se agota entre varios
equipos y la comprobación fallaba con **HTTP 403**.

- **Fallback al feed atom público** (`github.com/<repo>/releases.atom`), que **no
  está sujeto** al límite de 60/h. Si la API devuelve 403 (rate-limit) o falla la
  red, `list_releases`/`latest_release` recurren al feed y la comprobación sigue
  funcionando. Los errores que no son de cuota (p. ej. 500) se propagan como antes.
- El feed no publica assets ni el flag de prerelease: el prerelease se deduce del
  sufijo del tag y la **descarga** se resuelve construyendo la URL canónica del
  workflow (`.../releases/download/<tag>/Fitbauer-<tag>.zip` y `sha256sums.txt`),
  de modo que descargar y verificar el SHA-256 también funcionan por esta vía.
- Tests nuevos (`tests/test_updater_atom_fallback.py`): 403→atom, canal con betas,
  URL canónica sin assets y que un error 500 no se traga.

## v4.14.0 — soporte de drive senoidal (estilo NORMOS)

Fitbauer ya admite datos medidos con drive **senoidal**, no solo de aceleración
constante (triangular). Antes había que pre-linealizarlos; ahora se ajustan de
forma nativa, siguiendo el criterio de NORMOS (`TRIANG=.FALSE.`, `FOLD=.FALSE.`,
`SIMULT=.TRUE.`): **no se doblan** y se ajusta el espectro completo asignando a
cada canal su velocidad real `v_i = vmax·sin(2π(i−c0)/N)`.

- Nuevo control **Forma de onda** (triangular/senoidal) en el panel de
  calibración, persistido en la sesión (junto al modelo de absorbente).
- En senoidal: la **fase** `c0` (canal de v=0) se autodetecta por simetría y es
  ajustable con el control *Centro*; con *Ajustar centro* entra como **parámetro
  libre** del ajuste (como permite NORMOS). *Ajustar Vmax* refina la amplitud.
- El motor de ajuste ya era agnóstico al orden de la velocidad; el eje senoidal
  (no monótono) se evalúa punto a punto. Guardas para el eje no monótono en el
  residuo (`propagate_calib`) y en el dibujo del residuo.
- Funciones nuevas en `core/folding.py`: `sine_velocity_axis`,
  `normalize_unfolded`, `symmetry_center_to_c0`, `find_sine_symmetry_center`.
  i18n en los 7 idiomas; nota en el manual (cap. 2).
- No soportado en v1: componente de relajación con drive senoidal.

## v4.13.2 — L-curve: elegir α pinchando la figura

La detección automática de la esquina de la L-curve (curvatura de Menger) no
siempre acierta. Ahora el diálogo de la L-curve es **interactivo**:

- **Clic para elegir α** sobre cualquiera de las dos figuras (la L
  `rugosidad↔residuo` o `α↔RMS`). Se ajusta al valor de α escaneado más cercano
  (distancia log-log en la L, o en `log10 α` en la otra) y se resalta en ambas.
- La esquina automática pasa a ser una **sugerencia** (marcador verde) y el botón
  **«Usar α=…»** aplica el valor **elegido** (arranca en la sugerencia).
- Lógica de selección extraída a `_lcurve_pick_index` (testeable); nuevos tests.

## v4.13.1 — adelgazamiento: se retira Plotly + QtWebEngine

Se elimina la dependencia de **Plotly** y **QtWebEngine** (Chromium embebido).
El objetivo es un ejecutable mucho más ligero y de arranque más rápido, sin los
*segfaults* de cierre de WebEngine. Se conserva el editor de mínimos, reimplementado
sobre Matplotlib.

- **Gráfico único Matplotlib.** Se retira la pestaña «Plotly interactivo», la vista
  web, el prototipo de arrastre de BHF, la exportación a HTML interactivo y los
  puentes WebChannel (`MinimaBridge`/`ModelDragBridge`).
- **Editor de mínimos en Matplotlib** (`gui/minima_editor.py`, nuevo): clic sobre el
  canvas para añadir/alternar mínimos (eventos `mpl_connect`), panel lateral en un
  splitter junto al gráfico. Reutiliza intacta la lógica de detección y de propuesta
  de componentes (*Inicializar/Autoajustar desde mínimos*).
- **Dependencias y empaquetado.** Se quita `plotly` de `requirements.txt` y
  `plotly*`/`PySide6.QtWebEngine*` de `Fitbauer.spec`. Se elimina el *workaround*
  anti-*segfault* de los tests.
- **Documentación.** `docs/plotly.md` conserva la referencia completa de la
  integración anterior y una **guía de restauración** por si se quiere reintroducir.

Sustituido: `gui/plotly_tools.py` → `gui/minima_editor.py`. Retirados los menús
«Exportar gráfico interactivo HTML» y «Mostrar pestaña Plotly interactiva».

## v4.13.0 — calibración fija reutilizable + manual de usuario

**Calibración fija.** La calibración deja de reajustarse en cada carga y se
convierte en un estado persistente que se **aplica** de forma coherente:

- Al definir una calibración (**Usar fichero actual como calibración**) o cargar
  una calibración web, su `Vmax` (e IS de referencia) quedan **fijados** y se
  marcan como «fija» en la etiqueta.
- Cargar un fichero **sin calibración propia** (cuentas en bruto `.ws5`/`.adt`)
  **usa la calibración fijada** para construir el eje de velocidad; la
  calibración no varía. Antes no había un concepto explícito de calibración fija.
- Cargar un fichero **con calibración propia** (velocidad `.csv/.txt/.dat/.exp`)
  **sustituye** la calibración y lo **avisa** en la barra de estado.
- Nueva acción **Liberar calibración fijada** en el menú contextual del cuadro de
  fichero. i18n ES/EN/FR.

Implementado en `gui/calibration_actions.py` (`_apply_calibration_on_load`,
`_fixed_calibration_vmax`, `_release_calibration`) y aplicado en las dos rutas de
carga de `gui/model_workflow.py`. Cubierto por tests en `tests/test_qt_app.py`.

**Manual de usuario.** Nuevo manual LaTeX extenso en `docs/manual/` (capítulos:
introducción, calibración, carga de datos, simular/ajustar y distribuciones), con
figuras de física auto-generadas desde `core/` (`scripts/make_figures.py`) y
huecos para capturas de la interfaz.

## v4.12.3 — área de cada gaussiana en VBF multi-componente

Con forma **VBF** y más de una gaussiana, ahora se informa el **área de cada
componente** y su **porcentaje relativo** (población de cada entorno):

- No requiere reajuste: en `fit_vbf_hyperfine_distribution` cada gaussiana aporta
  `A_k · gauss_weights(μ_k, σ_k)` y `gauss_weights` está normalizada a área unidad, así
  que el `A_k` ya almacenado en `vbf_components` **es exactamente el área** sobre la malla;
  el % relativo es `100·A_k/ΣA`.
- **Panel de estado:** el resumen del ajuste muestra `(A=…[NN%], μ=…, σ=…)` por gaussiana.
- **Informe** (markdown → PDF/ODT): la tabla de componentes VBF pasa a
  `| # | A (área) | Área % | μ (T) | σ (T) |`.

## v4.12.2 — α de distribución adimensional (regularización con escala física)

**Problema:** en el ajuste de distribución, mover el slider de log α apenas cambiaba
la P(BHF) obtenida. Causa: el objetivo es `‖(y−XP)/σ‖² + α·‖L·P‖²`; el término de datos
es un χ² ~ N, pero el penalizador iba en unidades de absorción y **sin normalizar**, de
modo que el α «útil» dependía de N, del ruido (σ) y de la profundidad de absorción. Con
un rango/default fijos, toda la mitad inferior del slider caía en zona muerta y el punto
activo se desplazaba de un espectro a otro (de 10⁰ a 10² según el ruido).

**Solución — α adimensional:**

- `fit_hyperfine_distribution` y `fit_bhf_quad_distribution` escalan el penalizador por
  `λ_ref = ‖A_dist‖²_F / ‖L_scaled‖²_F` (operadores blanqueados) y una constante de
  calibración `ALPHA_REF_SCALE`, de forma que α queda adimensional y **log α ≈ 0 es el
  balance natural datos/suavidad** para cualquier espectro. Aplica a los tres reguladores
  (`tikhonov`, `tv`, `maxent`) y a ambos ejes del 2D.
- El codo de la L-curve queda **estable frente a N, ruido y profundidad de absorción**
  (antes derivaba varias décadas). La dependencia residual con `nbins`/Γ (elecciones de
  modelado que el usuario fija) mantiene el codo dentro de ~[−2, +2].
- La dof efectiva y las σ de los pesos usan el α físico efectivo (`alpha_eff`), coherente
  con la penalización realmente aplicada.

**GUI / parámetros:**

- Slider `log α` (y `log α_q` del 2D): default **0.0** (antes −2.0) y rango **[−6, +6]**
  (antes [−8, +4]), centrado en la zona activa.
- Escaneo de la L-curve por defecto **[−4, +4]** (antes [−6, +2]), para bracketear el codo.
- Ayuda (ES/EN/FR) actualizada: α adimensional, valor típico −1…+2.

**Compatibilidad:** el valor numérico de α cambia de significado (ahora adimensional). Las
sesiones antiguas cargan con el nuevo default; los α guardados se reinterpretan en la nueva
escala. El comportamiento cualitativo (α→0 sin regularizar, α↑ más suave) se conserva.

## v4.12.1 — Persistencia e informes de los metadatos de distribución

Los parámetros del ajuste de distribución añadidos en v4.12.0 (forma, regularizador y
las pendientes de correlación κδ/κq) se calculaban pero **no se guardaban** en ningún
sitio salvo el propio widget: no aparecían en el panel de estado, ni en los informes, ni
en la sesión ni en el export TSV. Esta versión cierra esos huecos.

### Núcleo (`mossbauer_distribution.py`, `core/result_views.py`)

- `BhfDistributionFit` y `BhfQuadDistribution2DFit` almacenan ahora `shape`, `reg_mode`,
  `delta_slope`, `quad_slope` y `vbf_n_components`; cada función de ajuste los escribe en
  su resultado (`fit_hyperfine_distribution`, `fit_vbf_*`, gaussiana, binomial, fija, 2D).
  `as_dict()` los serializa. Con esto el resultado es la **fuente única** de los κδ/κq
  refinados (antes solo sobrevivían en el control del panel).
- `DistributionResultView`: `metrics()` expone `shape`/`reg_mode`/`vbf_n_components` (y
  omite valores `None`); `parameters()` incluye `delta_slope`/`quad_slope` (solo si ≠ 0).

### GUI (`gui/distribution_fit.py`, `gui/reports.py`, `gui/file_actions.py`)

- **Panel de estado**: tras un ajuste de distribución muestra `baseline`, `slope`, `α` y
  las pendientes κδ/κq cuando se usaron; la barra de estado añade forma y regularizador.
  Antes el panel no listaba ningún parámetro (`free_keys` iba vacío).
- **Informes** (completo, reducido y sus PDF/ODT): nuevo bloque **«Ajuste de distribución»**
  con forma, regularizador, α, línea base, RMS, grados efectivos, ⟨x⟩/σ de la distribución,
  κδ/κq, componentes VBF (A/μ/σ) y componentes nítidos. Antes los informes eran 100 %
  del ajuste discreto e ignoraban la distribución.
- **Export TSV** (`Guardar ajuste`): cabecera `# Distribution:` con forma/regularizador/α/
  κδ/κq y un bloque final `# --- Distribution P(x) ---` con la curva P(BHF)/P(ΔEQ) (marginal
  en 2D). Antes solo se exportaban `model`/`residual`.

### Sesión (`gui/state.py`, `gui/session_io.py`)

- La sesión serializa y restaura los ajustes numéricos del panel de distribución que antes
  se perdían: `delta_slope`, `quad_slope`, `vbf_n_components`, `log_alpha`, `nbins`,
  `bmin`/`bmax`, δ, ΔEQ, Γ, `fixed_bhf` y el mapa de fijados. Sesiones antiguas cargan con
  los valores por defecto (retrocompatible).
- Corrección: la restauración de `reg_mode` ignoraba `maxent` (solo aceptaba
  `tikhonov`/`tv`); ahora se restaura correctamente.

## v4.12.0 — P(BHF): correlación δ(H)/ΔEQ(H), VBF multi-gaussiano y MaxEnt

### Núcleo (`mossbauer_distribution.py`, `core/physics.py`)

- **Correlación lineal δ(H)/ΔEQ(H)** (Le Caër–Dubois 1979, Wivel–Mørup 1981):
  `build_bhf_kernel` y `build_hyperfine_distribution_kernel` aceptan `delta_slope`,
  `quad_slope`, `h_ref`; cada sextete de la malla usa `δⱼ = δ + κδ·(Hⱼ − Href)` y
  `ΔEQⱼ = ΔEQ + κq·(Hⱼ − Href)`. El modelo sigue siendo **lineal en los pesos P**
  (solo cambia cada columna del kernel). Propagado a `fit_hyperfine_distribution`.
  Con pendientes = 0 reproduce el kernel clásico (opt-in, retrocompatible).
- **Regularización de Máxima Entropía** (`reg_mode="maxent"`): minimiza
  `½‖(y−Xz)/σ‖² − α·S(P)` con `S = −Σ Pⱼ log(Pⱼ/mⱼ)` mediante L-BFGS-B con gradiente
  analítico y cotas P≥0; grados de libertad efectivos por el Hessiano MaxEnt. Positiva
  por construcción y sin oscilaciones espurias. Junto a `tikhonov`/`tv`.
- **VBF multi-gaussiano** (Rancourt–Ping 1991): `fit_vbf_hyperfine_distribution`
  ajusta P como suma de N gaussianas sobre kernel Voigt; guarda los parámetros físicos
  (A, μ, σ) por componente en `BhfDistributionFit.vbf_components` (ordenados por μ).

### GUI

- Panel de distribución: nueva forma **"VBF"** (con selector de nº de componentes),
  modo de regularización **"maxent"** y controles de pendientes de correlación
  **κδ**/**κq** (fijas por defecto; desmarcar «Fijo» las refina en la capa externa).
  Despacho en `run_fit`, threading de pendientes por el lazo de refinado externo, y
  validación (`core/params`, `core/validation`) ampliada a VBF/maxent.
- Ayuda «P(BHF): método» ampliada (ES/EN/FR) con los tres métodos.

### Tests

- `tests/test_distribution_advanced.py` (correlación κ=0≡clásico y desplazamiento de
  centroides; VBF recupera μ/σ/A; MaxEnt positivo, ∫P=1 y pico correcto) y dos tests
  GUI en `tests/test_qt_app.py` (forma VBF y reg_mode maxent).

## v4.11.4 — Refinado de σ (Voigt) por casilla y reapertura del gráfico P(BHF)

### Ajuste discreto (cristalino)

- **Refinar σ de Voigt con la casilla "Fijo" de σ** (`gui/panels.py`): el control de σ
  gaussiana pasa a tener la misma casilla libre/fijo que baseline/slope. Con perfil Voigt,
  **desmarcar "Fijo" refina σ** en el ajuste; marcarla lo deja fijo. Antes el refinado
  dependía de una casilla separada "Ajustar σ" accesible solo por clic derecho (poco
  descubrible), y marcar σ como "libre" no hacía nada. La casilla "Ajustar σ" se conserva
  como espejo interno oculto (sincronizado) por compatibilidad de sesión/motor; el motor de
  ajuste no cambia. Fuera de Voigt, σ queda fija (no se refina). Tooltip explicativo.
- **La barra de σ solo es manipulable con perfil Voigt** (`gui/panels.py`): con Lorentziana el
  control de σ (slider + spinbox + casilla) se deshabilita por completo, no solo el spinbox.
- **La previsualización en vivo refleja el perfil de línea y σ del panel** (`core/physics.py`,
  `core/reconstruction.py`, `gui/model_workflow.py`): antes, mover el slider de σ no cambiaba la
  figura porque la ruta de simulación no fijaba las globales `LINE_PROFILE_KIND`/`VOIGT_SIGMA`
  (solo las escribía el motor de ajuste). Ahora `reconstruct_discrete_model` acepta
  `line_profile_kind`/`voigt_sigma` y fija el perfil de forma determinista con un gestor de
  contexto `line_profile()` que **restaura** el estado global al salir (sin contaminar entre
  operaciones). El gestor, antes duplicado en `mossbauer_distribution.py`, se centraliza en
  `core.physics` y se reutiliza (DRY).

### Modo distribución P(BHF) / P(ΔEQ)

- **Reabrir el gráfico de la distribución tras cerrarlo** (`gui/distribution_fit.py`,
  `gui/menu_builder.py`): antes solo el mapa 2D podía reabrirse. Ahora, tras cualquier ajuste
  de distribución (1D P(BHF)/P(ΔEQ) o 2D), el botón del panel queda visible ("Ver
  distribución…" en 1D, "Ver mapa 2D…" en 2D) y hay una acción de menú equivalente en
  "P(BHF) extras". Reabre desde el resultado ya guardado en memoria
  (`runtime_results.distribution_result`), sin re-ejecutar el ajuste.

### Tests

- `tests/test_gui_panel_snapshots.py`: la casilla "Fijo" de σ controla el refinado solo con
  Voigt. `tests/test_qt_app.py`: reapertura del gráfico P(BHF) 1D desde el resultado persistido.

## v4.11.3 — L-curve (esquina automática · zoom acoplado), perfil Voigt y ayuda ampliada

### Modo distribución P(BHF) / P(ΔEQ)

- **Selección de α por la esquina real de la L-curve** (`gui/distribution_fit.py`): el botón
  «Usar α» del diálogo de L-curve ya no sugiere el α de mínimo RMS (que tendía a
  infra-regularizar, escogiendo casi siempre el α más pequeño del barrido). Ahora detecta el
  **codo de la L-curve por máxima curvatura de Menger** (`_lcurve_corner_index`), es decir el
  mejor compromiso entre fidelidad al espectro y suavidad de la distribución. La esquina se
  resalta visualmente: círculo verde en la L-curve y línea vertical en la gráfica RMS vs α.
- **Zoom en el diálogo de L-curve, acoplado por α** (`_couple_lcurve_zoom`): las dos figuras
  incorporan barra de herramientas Matplotlib (zoom/pan/reset). Al hacer zoom en una, la otra
  se limita al mismo rango de α (selección por pertenencia de puntos, robusta aunque la
  rugosidad no sea monótona en α; cerrojo de reentrada para evitar el bucle entre callbacks).
- **α y L-curve deshabilitados donde no aplican** (`gui/distribution_panel.py`,
  `gui/distribution_fit.py`): las formas **Gaussiana** y **Binomial** son ajustes paramétricos
  (la suavidad la impone la forma funcional) y no usan α, así que el botón de L-curve, el slider
  `log α` y los presets Fina/Media/Suave se desactivan al seleccionarlas (también en Fija). El
  slider de α permanece activo en 2D, que sí regulariza con α_BHF/α_ΔEQ. La L-curve solo está
  implementada para el Histograma 1D.

### Perfil Voigt en el ajuste de distribución

- **Perfil de línea explícito en las distribuciones P(BHF)/P(ΔEQ) y P(BHF, ΔEQ)**
  (`mossbauer_distribution.py`): `fit_hyperfine_distribution` y
  `fit_bhf_quad_distribution` aceptan ahora `profile` (`"Lorentziana"`/`"Voigt"`) y
  `voigt_sigma`. El kernel se construye con la forma de línea elegida, igual que el
  ajuste discreto. La GUI pasa el selector de perfil compartido
  (`calib_state.line_profile` / `voigt_sigma`) en el ajuste Histograma y en el escáner
  de α (L-curve) (`gui/distribution_fit.py`).
- **Corrección de acoplamiento global latente**: la forma de línea vive en variables de
  módulo de `core.physics` (`LINE_PROFILE_KIND`/`VOIGT_SIGMA`) que `lorentzian` lee y que
  el ajuste discreto muta sin restaurar. Antes la distribución heredaba de forma no
  determinista el perfil dejado por el último discreto. El nuevo gestor `line_profile`
  fija y **restaura** ese estado alrededor de la construcción del kernel, dejando la
  distribución con perfil explícito y sin efectos colaterales.
- Tests nuevos en `tests/test_distribution_2d.py`: el perfil Voigt produce un kernel
  distinto y el estado global se restaura aunque estuviera "contaminado" por un discreto
  previo.

### Ayuda

- **Capítulo «P(BHF): método» ampliado** (`locales/{es,en,fr}/help.json`): se añade el encuadre
  como *problema inverso mal condicionado* y una sección dedicada a la **L-curve** (qué mide, la
  forma de «L», cómo leer el codo, su sentido físico y la aclaración de que α/L-curve solo
  aplican a la forma Histograma). Traducido a ES/EN/FR.

### Tests

- `tests/test_lcurve_corner.py` y `tests/test_lcurve_zoom_coupling.py`: cobertura de la
  detección del codo (curvatura de Menger, casos degenerados) y del zoom acoplado por α.

## v4.11.2 — Relleno de subespectros conmutable

### Mejoras en la GUI

- **Opción para mostrar u ocultar el área de los componentes** (`Vista → Mostrar área de
  componentes`): el relleno semitransparente bajo cada subespectro introducido en v4.11.1 es
  ahora opcional. Está activado por defecto (comportamiento previo), pero puede desactivarse
  desde el menú para quien prefiera ver solo las líneas de los componentes.
  - El nuevo flag `show_component_fill` viaja por `PlotViewState` (`gui/state.py`), el snapshot
    de acciones (`UiActionState`) y ambas rutas de render (`gui/canvas.py`, modo completo y
    `_update_fast`), de forma análoga a `show_legend`/`show_residual`.
  - Se persiste con la sesión: al guardar/cargar un proyecto se conserva la preferencia
    (`gui/session_io.py`).
  - Cadenas i18n añadidas en ES/EN/FR (`options.show_component_fill`).

## v4.11.1 — Relleno semitransparente en subespectros

### Mejoras en la GUI

- **Relleno semitransparente bajo cada subespectro** (`gui/canvas.py`): al representar
  componentes (singlete, doblete, sextete o envolvente de distribución), se añade un área
  `fill_between` con el color de la línea correspondiente y opacidad configurable
  (`component_fill_alpha`, por defecto 0.12). Las líneas de componente pasan de trazo
  discontinuo (`--`) a continuo (`-`) para coherencia visual con el relleno.
  - En el modo de actualización rápida (`_update_fast`, usado durante el arrastre de
    sliders) el relleno se elimina y recrea en cada fotograma, igual que el relleno de
    residuos, porque `fill_between` no admite `set_data()`.
  - El estilo es análogo a las figuras publicadas con Matplotlib: cada subespectro queda
    identificado de forma inequívoca incluso cuando los componentes se superponen.

### Documentación

- Guía `docs/normos_dosbox_guide.md` para ejecutar NORMOS con DOSBox en sistemas
  modernos (Linux/Mac/Windows).

## v4.11.0 — Suite de validación sintética (6 niveles)

Versión centrada en **calidad interna del motor de ajuste**: añade una suite de tests
sistemática que cubre desde la autoconsistencia matemática hasta la calibración
estadística de incertidumbres, con datos reales y casos físicamente exigentes.

### Nueva funcionalidad: `tests/test_synthetic_validation.py`

Suite de **34 tests** (31 rápidos + 3 Monte Carlo marcados `@pytest.mark.slow`)
organizada en seis niveles de verificación:

#### Nivel 1 — Autoconsistencia (generador independiente)

- Implementación directa de referencia (`ref_sextet`, `ref_doublet`, `ref_singlet`,
  `ref_sextet_thick`) que **no llama a `core.physics`**: usa matemáticas puras y las
  constantes físicas publicadas de α-Fe.
- Test de cierre: espectro sintético sin ruido → ajuste → **χ²_reducido < 1×10⁻⁶**
  para sextete, doblete y singlete. Si este test falla, hay un bug estructural en el
  modelo o el optimizador que invalida todo lo demás.
- Verificación explícita de que el generador de referencia es numéricamente idéntico a
  `physics.sextet_absorption` (discrepancia < 1×10⁻¹⁰).

#### Nivel 2 — Jacobiano de la función residuo

- Validación analítica de ∂L/∂c y ∂L/∂Γ (Lorentziana) contra diferencias finitas
  (`approx_fprime`), error relativo < 1×10⁻⁴.
- Consistencia del jacobiano del residuo entre dos tamaños de paso independientes
  (eps=10⁻⁵ y 10⁻⁶): error relativo < 5 %.
- Ausencia de NaN/Inf en el jacobiano para sextete y doblete.

#### Nivel 3 — Monte Carlo con pull statistics (`@pytest.mark.slow`)

- **200 réplicas** de un sextete con ruido Poisson realista (8 000 cuentas/canal).
  Semilla fija (`SEEDS_MC["sextet_pull"] = 42042`) para reproducibilidad de fallos.
- Valida tres propiedades estadísticas:
  - **Sesgo**: `|media(pull)| < 3.5·SEM + 0.05` (estimador sin sesgo significativo).
  - **Calibración de σ**: `0.5 < std(pull) < 2.0` (incertidumbres reportadas coherentes
    con la dispersión real de Monte Carlo; std(pull) > 2 indica σ muy subestimado).
  - **Cobertura 1σ**: 48 %–88 % de las réplicas caen dentro de ±1σ reportado
    (teórico 68 %).

#### Nivel 4 — Casos físicos difíciles

- **Solapamiento creciente de dobletes**: sweep de ΔEQ ∈ {2.0, 1.0, 0.60} mm/s;
  verifica recuperación de ΔEQ cuando separación > 2Γ, y que las barras de error
  crecen al aproximarse a la resolución.
- **Sextete con líneas internas no resueltas** (Γ = 0.60 mm/s): ajuste converge.
- **Absorbente grueso** (`sat_scale`):
  - Recuperación de `sat_scale` verdadero (error < 20 %).
  - Degeneración al modelo fino cuando `sat_scale → ∞` (diferencia < 10⁻⁴ relativa).
  - Efecto de saturación: el modelo grueso tiene valles menos profundos que el fino.

#### Nivel 5 — Restricciones físicas y convenciones

- Ratios 3:2:1 del sextete para polvo aleatorio (`<sin²θ> = 2/3`).
- `texture_to_intensities` para orientaciones canónicas (perpendicular 3:4:1,
  paralela 3:0:1, polvo aleatorio 3:2:1).
- Convención ΔEQ: los mínimos del doblete están en `δ ± ΔEQ/2`.
- Signo de δ: campo desplaza el espectro en la dirección correcta.
- Campo hiperfino: posiciones externas escalan linealmente con BHF.
- Cuadrupolo magnético: rompe la simetría del sextete.
- Línea base plana sin componentes de absorción.
- Calibración de la malla de velocidades.

#### Nivel 6 — Datos reales (α-Fe, referencia publicada 33.0 T)

- BHF ajustado: 33.0 ± 0.5 T.
- δ ajustado: ISO_REF (−0.1092) ± 0.05 mm/s.
- Γ ajustada: rango físico 0.15–0.50 mm/s.
- χ²_reducido < 5.0 (ajuste aceptable con datos experimentales).

### `pytest.ini`

- Registrado el marcador `slow` para excluir Monte Carlo en CI:
  `pytest -m "not slow"` (208 tests, ~2 s) vs. `pytest` completo (211 tests, ~48 s).

---

## v4.10.1 — Sugeridor de fases, historial de ajustes y base de datos de referencia

Versión centrada en **identificación de fases**, **historial de ajustes persistente**
y una **ampliación importante de la documentación** (matemática bilingüe ES/EN).

### Nueva funcionalidad: sugeridor de fases (`core/phase_id.py`, `gui/phase_id_actions.py`)

- **Identificación bidireccional** de fases a partir de los parámetros hiperfinos
  (δ, ΔEQ, B_hf) de cada componente, comparando contra una base de datos de referencia:
  - **Al inicio**: tras *Inicializar desde mínimos*, propone las fases compatibles y
    permite, opcionalmente, **sembrar el ajuste** con sus valores de referencia.
  - **Tras el ajuste**: *Ajuste → Preparación → Identificar fases…* lista las fases
    compatibles con los valores ajustados, con su cita bibliográfica.
- **Interruptor maestro** *«Predicción de fases»* (**desactivado por defecto**): controla
  tanto la sugerencia automática al inicializar como la disponibilidad del identificador.
- Matching con distancia normalizada por dimensión, *gating* magnético/paramagnético por
  tipo de componente, inferencia de tipo y desempate suave por temperatura.

### Nueva funcionalidad: historial de ajustes (`gui/fit_history.py`)

- Cada ajuste terminado (discreto o distribución) se guarda con hora, fichero, modo,
  χ²/χ²ᵣ, resumen de componentes y un snapshot completo restaurable.
- **Persistente** (en memoria y en disco, `fit_history.json` junto a los settings):
  sobrevive al reinicio.
- **Tope configurable** desde el propio diálogo (*Máximo de entradas*, **50 por defecto**,
  rango 1–500). Restaurar reutiliza la maquinaria probada de cargar sesión.

### Nuevos datos (`data_sample/reference/`)

- **Base de datos de parámetros Mössbauer de referencia** (δ, ΔEQ, B_hf) para fases de
  hierro, con su procedencia bibliográfica (JSON + TSV + parser reproducible). Base del
  sugeridor de fases.

### Documentación

- **Documentos matemáticos corregidos y ampliados** y **traducidos al inglés** (manual
  principal, ajuste, distribuciones 1D/2D/IS, corrección de espesor, relajación magnética).
- **Nuevos documentos**: plegado (folding), ajuste en serie (batch), calibración α-Fe 33 T,
  comparación de espectros, formato de sesión JSON, detección de mínimos (CWT) y perfil de
  verosimilitud — todos en ES y EN.
- Corregida la documentación de relajación (NeelSize y ajuste multi-temperatura ya están
  implementados; el texto afirmaba lo contrario).

## v4.10.0 — Comparación de espectros, correcciones y documentación ampliada

Versión con **nueva funcionalidad de superposición visual de espectros**, **correcciones
de bugs** en la detección CWT y el diálogo Néel, y **documentación de ayuda ampliada**
a 30 capítulos en los tres idiomas (ES/EN/FR).

### Nueva funcionalidad: comparación de espectros (`gui/file_actions.py`, `gui/canvas.py`, `gui/plotly_tools.py`)

- **Archivo → Comparar espectro…**: carga hasta 6 espectros adicionales (`.ws5`, `.adt`,
  `.csv`, `.dat`) para superponerlos al espectro principal como líneas finas de colores
  distintos (naranja, teal, rosa, lima, violeta, azul cielo).
- **Archivo → Limpiar comparación**: elimina todos los espectros de comparación; la acción
  se habilita/deshabilita automáticamente.
- Los espectros de comparación aparecen también en la figura Plotly exportable (HTML interactivo).
- Los ADT/WS5 se doblan automáticamente usando el centro óptimo; los CSV se cargan directamente.
- Nuevo dataclass `ComparisonSpectrum(path, velocity, y_data, label)` en `gui/state.py`.

### Corrección de bugs

- **CWT kernel overflow** (`gui/minima_analysis.py`): el kernel Ricker se clampea a
  `(n−1)//2` para que nunca supere el tamaño del signal. Evitaba el ValueError
  `could not broadcast input array from shape (261,) into shape (254,)`.
- **Qt.ItemFlag** (`gui/dialogs.py`): `QTableWidgetItem.ItemFlag` no existe en PySide6;
  corregido a `Qt.ItemFlag.ItemIsEditable` (importando `Qt` de `PySide6.QtCore`).
- **fold_and_normalize** (`gui/file_actions.py`): la función devuelve 4 valores
  `(folded, sigma, y, norm)`; corregido el desempaquetado que esperaba 3.

### Documentación de ayuda (`locales/es,en,fr/help.json`)

- **28 → 30 capítulos** en los tres idiomas:
  - Nuevo capítulo **«Comparación de espectros»** / "Spectrum comparison" / "Comparaison de spectres"
    (grupo: ficheros): carga, normalización, paleta de colores, límite de 6 espectros, uso típico.
  - Nuevo capítulo **«Ajuste global Néel-Arrhenius»** / "Global Néel-Arrhenius fit" /
    "Ajustement global Néel-Arrhenius" (grupo: ajuste): diálogo de ajuste τ(T) = τ₀·exp(Eₐ/kT)
    sobre series de temperatura.
  - Capítulo «Archivo y web»: añadida sección sobre el formato CSV con columna de velocidad.
  - Capítulo «Novedades»: añadida entrada v4.9.0 y v4.10.0.

---

## v4.9.0 — Detección híbrida CWT, early-stop multistart y biblioteca de espectros de referencia

Versión con **mejoras en el motor de ajuste**, **nueva detección automática de mínimos
multi-escala** y una **biblioteca de 10 espectros sintéticos de referencia** para minerales
de hierro comunes. Incluye soporte de espectros pre-doblados en CSV y el diálogo de ajuste
global Néel-Arrhenius.

### Motor de ajuste (`core/fit_engine.py`)

- **Early-stop en multistart**: se detiene si el coste no mejora más de 1 ppm
  en 4 arranques consecutivos (`stagnation_patience=4`, `rel_tol=1e-6`), reduciendo
  tiempo de cómputo sin pérdida de calidad.

### Detección de mínimos (`gui/minima_analysis.py`)

- **CWT multi-escala con ondícula Ricker** (sustituye la convolución simple):
  detecta picos solapados en el rango físico Mössbauer (0.12–2.0 mm/s) con
  robustez frente a líneas anchas y sextetes.
- **Estrategia híbrida CWT + absorción directa**: la cresta CWT cubre líneas
  anchas/sextetes; el canal directo rescata dobletes estrechos que el CWT puede
  fusionar. Ambas listas se fusionan antes del filtrado final.
- **Corrección de desbordamiento CWT**: el kernel Ricker se clampea a
  `(n−1)//2` para que nunca supere el tamaño del signal (`np.convolve mode="same"`
  devuelve `max(M,N)`, no `M`).
- **Parámetros físicos ajustados** en `core/params.py`:
  - `init_gamma_min`: 0.08 → 0.10 mm/s (por encima del FWHM natural de Fe-57, ~0.097 mm/s)
  - `min_separation`: 0.12 → 0.15 mm/s

### Nuevos datos (`data_sample/public/`)

- **10 espectros sintéticos** de referencia con ruido Poisson realista (5 × 10⁶ cuentas):
  goetita, ferridrita, pirita, troilita, wüstita, ilmenita, jarosita, lepidocrocita,
  maghemita y pirrotita. Cada uno acompañado de su plantilla JSON de ajuste.
- **Script generador** `_generar_publicos.py` para reproducir o modificar los datos.
- **Espectro experimental real** de α-Fe calibración del ESRF
  (`alphaFe_calibracion_ESRF.dat`).

### Soporte de formatos (`core/data_io.py`)

- **Espectros pre-doblados en CSV/velocidad**: nuevos archivos `.dat` con columnas
  `velocidad, cuentas` se cargan directamente sin folding (útil para datos del ESRF
  y otros sincrotrones).

### Nuevas funcionalidades GUI

- **Diálogo GlobalNeelFitDialog** (`gui/`): ajuste global Néel-Arrhenius sobre
  múltiples espectros a distintas temperaturas, con exportación de parámetros.
- **Centralización de modos de intensidad y tratamiento cuadrupolar** en
  `core/params.py` (`INTENSITY_MODES`, `QUAD_TREATMENTS`) — fuente única para
  GUI y CLI.

### Tests (`tests/`)

- **Golden tests ampliados** (`test_headless_golden.py`): casos jarosita y siderita
  añadidos a los existentes (alphaFe, hematita). Los 4 casos son deterministas
  (semilla 12345) y protegen la física de regresiones numéricas.
- **Invarianza de signo para ΔEQ en dobletes** (`sign_invariant`): para un doblete
  puro sin BHF, `+ΔEQ` y `−ΔEQ` producen espectros idénticos; el test verifica
  `|s1_quad|` para evitar falsos negativos por diferencias de precisión numérica
  entre Python 3.11 y 3.12 / distintos BLAS.
- Correcciones en 3 tests sensibles al idioma (`test_qt_app.py`) y en el test
  de exportación TSV (`test_save_fit_writes_tsv`).

---

## v4.8.2 — Ayuda completa en tres idiomas y árbol de ayuda por grupo

Versión de **pulido de documentación interna**: sin cambios en el núcleo de
física ni en el motor de ajuste.

### Ayuda integrada (ES / EN / FR)

- **Paridad de capítulos**: inglés y francés pasan de 19 a **28 capítulos**,
  igualando la versión española. Se añaden 9 capítulos nuevos por idioma:
  - Menú Archivo / File menu / Menu Fichier
  - Menú Ajuste / Fit menu / Menu Ajustement
  - Perfil de línea (Voigt) / Line profile / Profil de raie
  - P(BHF): método / P(BHF): method / P(BHF) : méthode
  - P(BHF): parámetros / P(BHF): parameters / P(BHF) : paramètres
  - P(BHF): componentes nítidas / P(BHF): sharp components / P(BHF) : composantes nettes
  - Menú Vista / View menu / Menu Affichage
  - Menú Ayuda / Help menu / Menu Aide
  - Atajos y flujo rápido / Shortcuts and quick workflow / Raccourcis et flux rapide
- **Árbol de ayuda agrupado por campo `group`**: el árbol lateral de la ventana
  de Ayuda ahora agrupa los capítulos por su campo `group` (overview, files,
  fitting, distributions, results, tools) en lugar de usar índices fijos, lo que
  lo hace robusto ante reordenaciones o ampliaciones del JSON.

---

## v4.8.1 — Internacionalización completa, idioma por defecto inglés e informe reducido

Versión centrada en **pulido de la interfaz**: barrido exhaustivo de
internacionalización, cambio del idioma por defecto a inglés, un nuevo informe
reducido en PDF, y varias correcciones en sesiones, ajustes persistentes y
exportación de datos. No toca el núcleo de física/ajuste.

### Internacionalización (ES/EN/FR)

- **Barrido exhaustivo de cadenas hardcodeadas**: se han eliminado prácticamente
  todas las cadenas en español que estaban incrustadas en el código de la GUI y
  no pasaban por el sistema `tr()`. Afecta a barras de estado, títulos de diálogo,
  cabeceras de tabla, etiquetas de formulario y botones.
  - **Diálogos traducidos por completo**: límites de parámetros (70+ etiquetas
    científicas por idioma), configuración de layout (nombres de paneles y de
    presets predeterminados: Estándar/Tres columnas/Análisis/Compacto), API web
    (login, buscador, cabeceras de tabla, descarga), resumen para IA/LLM, y
    presets físicos de restricciones.
  - **Formulario de calibración local** (Sample / Vmax / IS), mensajes de barra
    de estado («Centro detectado», «Ajuste guardado», «Datos re-doblados»,
    «Ajuste base», verosimilitud perfilada) y el menú **Vista → Límites de
    parámetros…** ahora se traducen.
  - **Paridad de catálogos**: los tres idiomas mantienen exactamente el mismo
    conjunto de claves (744 cada uno).
- **Idioma por defecto cambiado de español a inglés** (`DEFAULT_LANGUAGE = "en"`).
- **«Ajuste con sextetes» → «Ajuste cristalino»** (EN: *Discrete fit*; FR:
  *Ajustement cristallin*), pues el modo admite singletes y dobletes, no solo
  sextetes.
- En inglés, la casilla de parámetro fijo pasa de «fixed» a **«fix»** para evitar
  que el texto se solape con los controles de subir/bajar valor.

### Informe reducido (Archivo → Exportar informe reducido MD/PDF…)

- Nuevo **informe condensado** en Markdown y PDF, complementario al informe largo
  (que se mantiene). Incluye solo los parámetros de cada componente, el análisis
  de áreas y la figura del espectro al final.
- **Renderer PDF propio y compacto**: cabecera y tablas reducidas, sin portada ni
  tarjeta de metadatos, para ocupar las menos páginas posibles.

### Exportación del ajuste (Archivo → Guardar ajuste…)

- El fichero TSV guarda ahora **los subespectros de cada componente**, no solo el
  modelo total.
- **Cabecera informativa** que indica fichero, fecha, modo (discreto/distribución)
  y el tipo de cada componente.
- Los nombres de tipo de componente se escriben **en inglés** (Sextet, Doublet,
  Singlet…) de forma consistente en todo el fichero de datos.

### Correcciones

- **Sesiones**: al cargar una sesión de ajuste discreto (p. ej. dos dobletes) ya
  no se salta erróneamente al modo distribución P(BHF). Se guarda el índice de
  modo explícito (`mode_combo_idx`), con compatibilidad hacia atrás para sesiones
  antiguas.
- **Arranques múltiples** (`multistart_n`): ahora se persiste en `settings.json` y
  se restaura entre arranques de la aplicación; también se restaura al cargar
  sesión, sin el límite máximo hardcodeado anterior.
- **Informes**: las tablas muestran solo los parámetros y magnitudes derivadas
  relevantes para cada tipo de componente (singlete/doblete/sextete), en lugar de
  todos los parámetros aunque no se hubieran ajustado.

### Créditos

- Se añade a **Nieves Menéndez González** como coautora.

## v4.8.0 — Editor de límites de parámetros y consolidación de constantes

### Diálogo de límites de parámetros (Vista → Límites de parámetros…)

- Nuevo diálogo accesible desde el menú **Vista** que permite editar todos los
  rangos y valores por defecto de los controles de la GUI sin tocar el código.
- Los cambios se guardan en `~/.config/mossbauer_fe33_gui/param_limits.json` y
  se aplican al reiniciar; `core/params.py` permanece como fuente de solo lectura.
- **Cinco pestañas**: Componentes (20 parámetros), Calibración (6), Distribución (16,
  incluyendo los nuevos IS mín/máx y ΔEQ mín/máx), Inicialización del ajuste (17)
  y Detección de picos (avanzado) (14).
- Cada pestaña incluye un botón «Restablecer a valores predeterminados».

### Nuevos parámetros configurables de distribución

- **IS mín / IS máx** (`is_lo` / `is_hi`): controlan el rango exterior de los
  sliders `bmin`/`bmax` cuando la distribución opera en modo IS (δ).
- **ΔEQ mín / ΔEQ máx** (`quad_lo` / `quad_hi`): ídem para modo ΔEQ distribuido.
- Antes estos límites eran fijos (±2.5 mm/s y 0–7 mm/s respectivamente).

### Consolidación de constantes en `core/params.py`

- `FIT_INIT_SPECS`: 17 parámetros de inicialización automática del modelo
  (límites BHF de detección, clips de Γ/δ/profundidad, rango L-curve, bootstrap,
  multistart) que antes eran literales dispersos en `gui/minima_analysis.py`,
  `gui/distribution_fit.py`, `gui/discrete_fit.py` y `gui/menu_builder.py`.
- `PEAK_DETECTION_SPECS`: 14 umbrales de detección y clasificación de picos
  (factores de altura/prominencia/distancia, tolerancias de match, ratios
  singlete/doblete, tolerancia de marcadores Plotly).
- `SEXTET_WEIGHTS = (3, 2, 1, 1, 2, 3)`: constante exportada que sustituye el
  literal repetido en la detección de sextetes.
- Los rangos del diálogo de calibración detallada y del spinner de arranques
  múltiples usan ahora los specs efectivos en lugar de valores hardcodeados.

### Corrección de bug: gamma/2 en `two_state_exchange_profile`

- `mossbauer_distribution.py` tenía una copia local de `two_state_exchange_profile`
  con un bug en el guard de gamma (usaba FWHM en lugar de semianchura). Corregido
  eliminando las funciones duplicadas e importando directamente desde `core.physics`,
  que tiene la implementación correcta.

## v4.7.5 — Mapas topográficos 2D y editor de atajos

Primera versión **estable** que consolida todo lo introducido en la pre-release
v4.7.4 (convención FWHM, deshacer ajuste, previsualización en vivo, intensidades
de doblete/singlete) y añade visualización 2D y atajos configurables.

### Mapas topográficos para distribuciones 2D

- Los ajustes **P(BHF, ΔEQ)**, **P(IS, ΔEQ)** y **P(BHF, IS)** muestran ahora la
  imagen topográfica del resultado P(x, y), que antes se calculaba pero no se
  dibujaba en ninguna parte.
  - **Canvas Matplotlib**: panel inferior con `pcolormesh` + contornos del mapa.
  - **Diálogo emergente**: heatmap principal con marginales P(x)/P(y) en
    disposición *corner-plot* y anotación de medias, sigmas y correlación.
  - **Plotly**: `go.Heatmap` interactivo con `go.Contour` superpuesto y hover
    con los valores exactos de x, y y P.
- El mapa persiste en los re-dibujos y se limpia al cambiar a un modo no-2D,
  lanzar un ajuste discreto o cargar otro fichero.
- Corrección: el ajuste 2D fallaba con `AttributeError` porque el resultado
  expone `alpha_bhf`/`alpha_quad` en vez de un único `alpha`.

### Editor de atajos de teclado

- **Ayuda → Atajos de teclado…**: cuadro para ver, asignar y restablecer los
  atajos de **32 acciones** de los menús Archivo/Ajuste/Vista/Ayuda (traigan o
  no atajo de fábrica). Los cambios se guardan en las preferencias y se aplican
  a los menús al instante; detección de conflictos sobre todos los atajos
  efectivos.
- Corrección: pulsar **Ctrl+Z** (Deshacer ajuste) tras un ajuste discreto
  saltaba indebidamente al modo Distribución P(BHF); ahora deshacer conserva el
  modo activo.

## v4.7.4 — Mejoras de interfaz y convención FWHM *(pre-release)*

### Cambio de convención: Γ pasa a ser FWHM

- **Anchura de línea en FWHM** en toda la aplicación. Hasta ahora Γ representaba
  el semianchura a media altura (HWHM); ahora es la anchura completa (FWHM = 2·HWHM),
  que es la convención habitual en espectroscopía Mössbauer y en los programas de
  referencia (NORMOS, MossWinn).
- La física es idéntica: `lorentzian()` divide γ/2 internamente. Los valores
  visibles en la GUI son el doble de los anteriores (p. ej. α-Fe: 0.28 mm/s en
  vez de 0.14 mm/s).
- Importación Normos (.RES): WID ya se guardaba en FWHM; se elimina la división
  por 2 que existía en `core/folding.py`, `core/data_io.py` y `mossbauer_ws5.py`.
- Todos los valores por defecto, límites, plantillas JSON de `data_sample/`,
  documentación ES/EN/FR y tests actualizados.

### Render en vivo durante el ajuste discreto

- La figura se actualiza en tiempo real mientras corre el optimizador (~4 fps,
  limitado por el throttle de 0,25 s ya existente en el callback de progreso).
- Sin impacto en velocidad: el canvas se repinta con `reconstruct_discrete_model`
  usando los parámetros libres actuales sin tocar los widgets.

### Deshacer ajuste (Ctrl+Z)

- **Ajuste → Deshacer ajuste** (Ctrl+Z): recupera todos los parámetros al estado
  previo al último ajuste (discreto o distribución).
- La acción se habilita al completar el primer ajuste y se deshabilita tras
  deshacer (un solo nivel de undo).

### Corrección: widgets enlazados no se actualizaban visualmente

- Al modificar un parámetro fuente (p. ej. δ del componente 1 enlazado al δ del
  componente 2), el spinbox del parámetro objetivo no mostraba el valor actualizado
  aunque la figura sí se redibujaba correctamente. Corregido en
  `_sync_constraint_targets()` llamado desde `_on_model_param_changed`.

### Arranques múltiples configurables

- **Ajuste → Opciones avanzadas → Arranques múltiples (0–10)**: permite elegir
  cuántas perturbaciones aleatorias se lanzan en el multistart (por defecto 8).
  `0` = un único arranque desde los valores iniciales (ajuste más rápido).
  El valor se guarda en la sesión.

### Intensidades de doblete y singlete

- En **doblete** se oculta `I13` (redundante con la profundidad) y la intensidad
  restante (`I23` → etiqueta «I rel (L2/L1)») pasa a representar la relación entre
  las dos ramas, con valor inicial 1.0 (ramas simétricas) fijo por defecto.
- En **singlete** se ocultan ambas intensidades (`I13`/`I23`): la profundidad ya
  fija el área de la única línea.

### Etiquetas de anchura: global vs relativa

- Γ1 se etiqueta como anchura **absoluta (global, mm/s)** y Γ2/Γ3 como **ratios**
  relativos a ella (`Γ 2,5 / Γ₁`, `Γ 3,4 / Γ₁`), dejando explícito que
  Γ_real = Γ1·Γ2. Las etiquetas se adaptan al tipo de componente (los números de
  línea 1,6 / 2,5 solo aplican al sextete; doblete y singlete usan variantes propias).

## v4.7.3 — Reorganización de menús y ayuda alineada

### Interfaz

- **Menú «Opciones» eliminado.** Duplicaba entradas de Ajuste y Vista
  compartiendo los mismos `QActionGroup` exclusivos, por lo que sus radios y
  checkmarks no podían reflejar el estado real (mismo defecto que el «Tema
  visual» duplicado retirado en v4.7.1). Desaparecen también las lambdas de
  sincronización entre menús.
- **Menú Ajuste reagrupado**: «Modo de ajuste» (radios con los **7 modos** del
  combo lateral, antes solo 2, con sincronización en ambos sentidos también
  para P(ΔEQ)/P(IS)/2D), submenús «Preparación» (centro, mínimos, IA) y
  «Análisis de errores» (bootstrap, verosimilitud perfilada y L-curve, antes
  desubicada al final del menú), bloque de parámetros y Opciones avanzadas.
- **Archivo**: «Open Recent» traducido (clave `file.open_recent` ES/EN/FR) y
  «Usar como calibración» junto a Cargar/Recientes.
- `fit_mode_labels()` en `gui/main_layout.py` como fuente única de las
  etiquetas de modo (combo lateral + menú).

### Ayuda integrada

- ES: eliminado el capítulo «Menú Opciones»; «Menú Ajuste» reescrito y
  reordenado según el menú real, con entrada nueva para «Editar mínimos
  (semi-manual)» (existía en el menú pero no estaba documentada); «Abrir
  recientes» en Menú Archivo.
- Rutas «menú → ítem» actualizadas en los tres idiomas (Buscar centro,
  Bootstrap, Verosimilitud perfilada y L-curve apuntan a sus submenús nuevos);
  verificado con un inventario automático sin referencias obsoletas.

---

## v4.7.2 — Revisión de fallos latentes, batch coherente e i18n de actualizaciones

### Bugs corregidos

- **Cargar P fija lanzaba `NameError`.** `gui/distribution_fit.py` usaba `Path`
  y `ROOT` sin importarlos/definirlos; la acción «Cargar P fija» fallaba siempre.
- **Diálogos web siempre en español.** El patrón `tr(...) if hasattr(tr, "_d")
  else "literal"` de `gui/web_api.py` era siempre falso, así que se ignoraban
  las traducciones EN/FR existentes. Sustituido por `tr(clave, default=...)`.
- **Duplicados divergentes en `core/data_io.py`.** Tenía copias antiguas de las
  funciones de lectura/folding que habían divergido de `core/folding.py` (sin la
  heurística ≥400 del folding point Normos; `weight_sum` 4 vs 12 al estimar
  `depth` desde ARE). Ahora reexporta las canónicas de `core.folding`.
- **Desalineación latente en `core/fit_engine.py`.** Los globales
  `vmax`/`center`/`voigt_sigma` se añadían a `x0` solo si la clave existía en
  `values`, pero el residuo y el desempaquetado final solo miraban el flag;
  un flag activo sin clave desalineaba el vector de parámetros. Condiciones
  unificadas en las tres rutas.
- **El batch doblaba distinto que el flujo principal.** El diálogo de lote
  (`gui/dialogs.py`) ahora usa `fold_and_normalize` (recorte de borde) y
  `velocity_axis`, igual que la GUI e `HeadlessSession`, y el `FitState` recibe
  `counts`/`norm_factor`/`center` del fichero del batch (antes conservaba los
  del espectro cargado, afectando al re-folding de `fit_center` y la σ Poisson).
  Los resultados de batch pueden variar ligeramente respecto a series antiguas
  (se excluyen los dos canales de borde); batch e individual ahora coinciden.

### Internacionalización

- **Diálogos de actualización traducidos** (`gui/updates.py`): 31 claves nuevas
  `updates.*` en los catálogos ES/EN/FR; antes todo el flujo de actualizaciones
  aparecía en español también con la interfaz en inglés o francés.

### Robustez y limpieza

- `mossbauer_updater.py`: si una descarga falla a medias se borra el fichero
  parcial en lugar de dejarlo en Descargas.
- `gui/dialogs.py`: eliminada una línea muerta del batch y protegido el flag
  `_building` del warm-start con `try/finally`.
- Comentario de `LINE_POS_33T` en `mossbauer_distribution.py` corregido
  (contradecía la convención del patrón publicado de α-Fe; ver v4.0.2/v4.0.3).
- Docstrings que aludían a la GUI Tk eliminada e imports redundantes.

---

## v4.7.1 — Revisión completa de ayuda y corrección de menú

### Documentación y ayuda integrada (ES/EN/FR)

- **Referencias bibliográficas** añadidas en todos los idiomas: Hesse & Rübartsch
  (1974) para P(BHF), Hansen (1992) para L-curve/GCV, Blume & Tjon (1968) para
  relajación dinámica de dos estados, Néel (1949) y Brown (1963) para NeelSize,
  Margulies & Ehrman (1961) para absorbente grueso, Kündig (1967) para tratamiento
  cuadrupolar Hamiltoniano completo.
- **FR P(ΔEQ)** expandido desde 280 a ~2200 chars: modelo, parámetros BHF fijo/
  rangos/δ global, usos típicos y precauciones sobre correlaciones.
- **FR L-curve** expandida: descripción de GCV (validación cruzada generalizada)
  y referencia Hansen (1992).
- **FR Contraintes** expandida: ejemplos con sintaxis real y sección de presets
  físicos con los cuatro botones disponibles.
- **ES capítulo 27** («Acceso a opciones y novedades») convertido en índice corto
  que apunta a los capítulos temáticos propios; conserva las tres funciones sin
  capítulo propio (comportamiento simulación, calibración por clic derecho, δ
  corregido). Elimina duplicación con Menú Ajuste, P(BHF): método/parámetros y
  Restricciones.
- **ES capítulo 29** («Novedades desde v0.2») reducido de 12 804 a ~4 800 chars:
  elimina la entrada v0.2.0 (referenciaba GUI obsoleta), condensa v0.2.1–v0.2.6
  en lista de bullets con punteros, mantiene los how-to de bootstrap y presets,
  resume v0.4.2–v0.4.11 en una línea por versión.
- **EN P(ΔEQ)** ya expandido en PR anterior; **EN absorbente grueso** y **Kündig**
  descritos con fórmula y referencia en «Accessing options».

### Corrección de menú

- **Bug: Tema visual duplicado en Opciones.** El submenú `Opciones → Tema visual`
  creaba acciones sin `QActionGroup` y sin sincronización con `Vista → Tema visual`
  (que sí usa grupo exclusivo). El checkmark de Opciones nunca reflejaba el tema
  activo. Se elimina el submenú de Opciones; el tema sigue operativo en
  **Vista → Tema visual**.
- **Separador en menú Ajuste** entre herramientas pre-ajuste (Buscar centro,
  Inicializar, IA Ollama) y post-ajuste (Bootstrap, Verosimilitud, Lote).

---

## v4.7 — Reconciliación arquitectónica y mejoras de interfaz

> **Contexto histórico.** La v4.5 (refactorización modular de `gui/`) se
> publicó y tuvo que revertirse porque la v4.6 (física nueva: relajación,
> distribuciones 2D/IS) se había desarrollado en paralelo sobre la
> arquitectura anterior. Esta versión fusiona definitivamente ambas líneas:
> toda la física de la 4.6 sobre la arquitectura modular de la 4.5, más
> los cambios descritos a continuación.

### Reconciliación v4.5 + v4.6

- **Arquitectura modular `gui/`** (originada en v4.5) integrada con toda la
  física de la v4.6: los módulos `gui/discrete_fit.py`, `gui/distribution_fit.py`,
  `gui/model_workflow.py`, `gui/fit_workflow.py`, etc. son la base definitiva.
- **Corrección de tipos desconocidos.** `core/validation.py` y `core/session.py`
  ahora usan `COMPONENT_KINDS` y `DISTRIBUTION_SHAPES` de `core/params.py` como
  fuente única, eliminando los errores «tipo desconocido 'Relajacion'» y «tipo
  desconocido '2D'» que aparecían en la versión reconciliada anterior.
- **Restauración de sesión completa.** `gui/session_io.py` acepta todos los tipos
  de componente (`Relajacion`, `BlumeTjon`, `NeelSize`) y todas las formas de
  distribución (`2D`) al cargar una sesión guardada.

### Mejoras de interfaz (panel de componentes)

- **Reflow dinámico del panel de componentes.** Los parámetros aparecen y
  desaparecen sin huecos al cambiar el tipo; solo se muestran los relevantes
  para cada tipo según `USED_BY` de `core/params.py`.
- **Columnas equilibradas automáticamente.** Si una columna supera a la otra
  en más de dos filas, el exceso se redistribuye, evitando columnas muy cargadas
  junto a columnas casi vacías (especialmente visible en NeelSize y Relajacion).
- **Altura fija de controles.** `ParamControl` y `ComponentPanel` tienen política
  de tamaño `Fixed` vertical: los campos nunca se comprimen aunque haya muchos
  parámetros; el `QScrollArea` del panel izquierdo se encarga del desplazamiento.
- **Conmutación apilado↔pestañas por altura real.** El umbral que decide cuándo
  pasar de componentes apilados a pestañas usa `sizeHint()` de cada panel en
  lugar de una constante fija, de modo que tipos con muchos parámetros (NeelSize)
  activan el cambio al tamaño correcto y sin oscilaciones. La comprobación también
  se dispara al cambiar el tipo en el combo, no solo al redimensionar la ventana.

### Mejoras del diálogo de progreso de ajuste

- **Diálogo detallado restaurado.** Durante el ajuste se muestran fase, número
  de evaluaciones, RMS actual y mejor, y tabla de parámetros libres con sus
  valores en curso — información que se había perdido en la reconciliación.
- **Botón Cancelar.** Un botón en el diálogo de progreso permite abortar el
  ajuste en cualquier momento de forma limpia (`FitCancelledError`), sin
  mensajes de error espurios.

### Calidad y tests

- **Whitelists centralizadas.** `COMPONENT_KINDS` y `DISTRIBUTION_SHAPES` en
  `core/params.py` son ahora la fuente única para validación, sesión y GUI;
  añadir un nuevo tipo o forma ya no requiere buscar todas las listas dispersas.
- **Tests de regresión.** Nuevos tests en `tests/test_qt_app.py` y
  `tests/test_validation.py` cubren: tipos nuevos en validación, restauración
  de sesión con `Relajacion`/`2D`, cancelación del ajuste, reflow sin huecos
  por columnas y ningún campo fuera del grid.

### Pendiente / trabajo en curso

- **TODO (punto 3):** Centralizar las listas de `intensity_mode`
  (`"free"`, `"texture"`) y `quad_treatment` (`"1st_order"`, `"kundig_fixed"`,
  `"kundig_powder"`) en `core/params.py`, igual que se hizo con
  `COMPONENT_KINDS`/`DISTRIBUTION_SHAPES`, para que añadir nuevos modos no
  sea un bug silencioso (ver `gui/session_io.py`).
- **TODO (punto 4):** Evaluar reconstrucción de nítidos con `build_sharp_kernel`
  (SHA `a7c803b`) como alternativa más fiel cuando el ajuste refina δ/Γ globales
  (ver `gui/distribution_fit.py`).
- **Multi-ajuste con temperaturas** (Néel-Arrhenius global sobre series de
  espectros a distintas temperaturas): pendiente de implementación.

## v4.6 — Distribuciones generalizadas y relajación magnética

- Distribuciones 2D: backend `mossbauer_distribution.fit_bhf_quad_distribution()` generalizado para pares `BHF`, `ΔEQ/QS` e `IS`; integración en la GUI como modos **P(BHF, ΔEQ) 2D**, **P(IS, ΔEQ) 2D**, **P(BHF, IS) 2D** y distribución 1D **P(IS)**, con mapa de calor, marginales, heatmap Plotly, exportación TSV, L-surface `αx/αy`, componentes nítidos simultáneos, diagnósticos (medias, sigmas, correlación aparente, dof efectivo) e informe PDF con mapa 2D; advertencias de sobreajuste/identificabilidad en ayuda y documentación matemática. Nuevo documento `docs/distribuciones_is_mossbauer.pdf` para `P(IS)` y `P(IS, ΔEQ)`.
- Relajación magnética: implementación completa desde el modelo fenomenológico y dinámico (Blume-Tjon) hasta la distribución de tamaños Néel-Arrhenius y ajuste global multi-temperatura.
- En distribuciones `P(BHF)`, `δ`, `ΔEQ` y `Γ` se refinan directamente si su casilla **fijo** está desmarcada; se elimina el interruptor extra “refinar δ y Γ globales”. En `P(ΔEQ)`, `ΔEQ` sigue siendo la variable distribuida y no se refina como parámetro global.
- Las sesiones guardan y restauran los parámetros propios del panel de distribución y sus estados fijo/libre.
- La ventana de progreso del ajuste muestra ahora fase, evaluaciones, RMS actual/mejor y tabla de parámetros libres durante el refinamiento de distribuciones.
- El parámetro `β` del sextete se oculta salvo en el tratamiento cuadrupolar **Kündig fijo** y se renombra a `β Kündig (BHF↔Vzz, °)` para evitar confundirlo con versiones beta.

## v4.5 — Arquitectura Qt modular, estado formal y core más puro

- **Refactorización completa de la GUI Qt.** `mossbauer_qt.py` queda como punto de entrada fino y la lógica se organiza en módulos `gui/` especializados: layout, menús, sesiones, ajustes, distribución, Plotly, informes, actualización, API web y compatibilidad.
- **Snapshots de estado GUI.** Se introducen `ComponentViewState`, `CalibrationViewState`, `DistributionViewState`, `UiActionState`, `ProjectState` y otros estados para reducir el acoplamiento widget→lógica.
- **Flujo común de ajuste.** Los modos discreto y distribución comparten progreso, manejo de errores, render y `GuiFitResult` mediante `gui.fit_workflow` y `RuntimeResultState`.
- **Reconstrucción física fuera de la GUI.** `core.reconstruction` centraliza reconstrucción de modelos, residuos, curvas densas, áreas, porcentajes y subespectros de distribuciones con componentes nítidas.
- **Validación de parámetros en core.** `core.validation` comprueba límites, finitud, rangos de distribución, tamaños de arrays y coherencia antes de lanzar ajustes.
- **API interna de resultados.** `core.result_views` proporciona vistas de solo lectura para estadísticas, parámetros, errores, curvas de distribución y métricas, usadas por informes, Plotly y paneles.
- **Compatibilidad histórica centralizada.** `gui.compat` agrupa los puentes para símbolos parcheables de `mossbauer_qt.py` y propiedades legacy.
- **Documentación y tests.** Nuevos documentos `docs/architecture.md` y `docs/user-flows.md`; más tests específicos para snapshots, flujo de ajuste, reconstrucción, validación, vistas de resultado y compatibilidad.

## v4.1.0 — Interfaz única Qt y ajuste headless en core

- **Se elimina por completo la interfaz Tk.** La aplicación tiene ahora una sola interfaz gráfica, la Qt (`mossbauer_qt.py`). Se retiran el monolito `mossbauer_fe33_gui_v2IA.py`, `mossbauer_app.py`, el paquete `panels/`, el gestor/configurador Tk de `layout/`, el diálogo Tk de actualizaciones (`mossbauer_updater_ui.py`), `Fitbauer-Tk.spec` y la dependencia `sv_ttk`.
- **Capa de ajuste headless en `core/session.py`.** La orquestación cargar → doblar → ajustar → sesión que antes vivía en la app Tk se extrae a `core.session` (`ModelState` + `HeadlessSession`), sin dependencia de ninguna GUI y reusando `core.fit_engine`/`core.folding`. El CLI `mossbauer_fit_cli.py` ya no necesita display ni Tk.
- **Lanzador simplificado.** `fitbauer.py` arranca directamente la interfaz Qt (sin opciones `--tk`/`--qt` ni respaldo Tk).
- **Funciones de actualización sin GUI** (`load/save_update_settings`, `check_requirements_if_needed`, refresco de dependencias pip) trasladadas de `mossbauer_updater_ui.py` a `mossbauer_updater.py`.

## v4.0.4 — Nítidos fijos y subespectros en distribuciones

- **Profundidad fija real en componentes nítidos.** En los ajustes `P(BHF)` / `P(ΔEQ)` con nítidos, si `depth` está marcada como fija, el backend la trata como contribución de absorción conocida y no como amplitud ajustable. Los nítidos libres conservan amplitud `>= 0` ajustable.
- **Backend consistente en todas las formas de distribución.** La corrección cubre histograma/Tikhonov, gaussiana, binomial y distribución fija.
- **Subespectros visibles.** Al ajustar distribución + nítidos se muestran la contribución de la distribución sola, cada nítido por separado y el ajuste total, facilitando diagnosticar el reparto de absorción.

## v4.0.3 — Corrige el BHF de calibración (regresión de v4.0.2)

- La **v4.0.2** publicada derivaba las posiciones del sextete de los momentos nucleares de libro, lo que daba un desdoblamiento ~0,4 % menor (línea externa 5.309 vs 5.328 mm/s a 33 T) y **sesgaba el BHF ~0,1 T hacia arriba** (un α-Fe leía 33.12 T en vez de 33.0).
- Se vuelve al **patrón de velocidad publicado de α-Fe** (`±0.839 / ±3.084 / ±5.329 mm/s` a 33 T): un α-Fe ajusta a **33.0 T exacto, igual que NORMOS**. Documentado en el código para no reintroducir el sesgo.

## v4.0.2 — Calibración del campo a 33.0 T

- **Elimina la constante interna `32.95 T`**: la calibración de velocidad/campo (Tk, Qt, modelo discreto y distribución) usa el campo de referencia **33.0 T (330 kOe)**.
- **Fuente única.** `mossbauer_distribution.py` toma `LINE_POS_33T` de `core.constants`, eliminando una tercera copia duplicada de las posiciones.
- Incluyó un cálculo de las posiciones desde los momentos nucleares que resultó **sesgar el BHF ~0,1 T** (corregido en v4.0.3).
- Limpieza: se elimina el parámetro muerto `max_nfev` de `profile_likelihood()`.

## v4.0.1 — Logo en la interfaz

- El logo de Fitbauer se muestra ahora dentro del programa: tarjeta de cabecera, pantalla de inicio (splash) y diálogo «Acerca de», tanto en la interfaz Qt como en la Tk.
- Carga robusta del logo: si la imagen no está disponible se conserva el comportamiento anterior (texto / dibujo vectorial).

## v4.0 — Fitbauer

Cambio de marca y preparación para producción.

### Identidad

- La aplicación pasa a llamarse **Fitbauer** — *Software for Mössbauer spectrum fitting and analysis*.
- Nuevo logo/icono (`assets/fitbauer_icon.*`, fuente vectorial `assets/fitbauer_logo.svg` generada por `assets/make_logo.py`): firma de un sextete Mössbauer con su curva de ajuste sobre insignia azul→cian.

### Arranque unificado

- Nuevo punto de entrada único `fitbauer.py` (y lanzadores `fitbauer` / `fitbauer.bat`): abre la interfaz Qt por defecto y cae automáticamente a la Tk si PySide6 no está disponible o falla. Opciones `--tk` / `--qt`.
- Los ejecutables PyInstaller pasan a `Fitbauer.spec` (Qt, principal) y `Fitbauer-Tk.spec` (Tk, respaldo).

### Limpieza del repositorio

- `layout.json` deja de versionarse (es estado de runtime) y se añade a `.gitignore`.
- Eliminado `download_and_fit_calibrations.py` (roto e inutilizado: importaba un módulo inexistente).
- Retiradas notas de versión sueltas (`RELEASE_NOTES_v*.md`, `RELEASES.md`) — el historial vive en este `CHANGELOG.md` — y documentos internos de roadmap (`PROPUESTAS_*.md`, `NORMOS_comparison_improvements.md`).
- Capturas movidas a `docs/img/`.

## v3.7 — Informe completo, ayuda jerárquica y textura interpretada

Release estable. Foco en el informe Markdown/PDF y en el diálogo de Ayuda.

### Plotly en Qt

- El gráfico Plotly ocupa todo el alto del tab (flex `100%`) en lugar de un `72vh` fijo.
- Eliminado el *debounce* de 300 ms en las actualizaciones: ahora el gráfico se refresca de forma inmediata al mover sliders o cambiar parámetros (`QTimer` a 0 ms).

### Sextete: textura interpretada

- Para sextetes en modo de intensidades por **textura** (`I₂/I₃ = 4t/(2-t)`), se calculan y se muestran tres magnitudes físicas derivadas de `t = sin²θ`:
  - **θ** = `arcsin(√t)`: ángulo entre el campo hiperfino y el rayo γ (54.7° = ángulo "mágico" para muestra random).
  - **R₂₃** = I₂/I₃: razón de intensidades.
  - **S** = ⟨P₂(cos θ)⟩ = 1 − 3t/2: orden tipo Hermans (+1 alineado a γ, 0 isótropo, −½ perpendicular).
- Cada magnitud trae su σ propagada a partir de σ(t) cuando t es libre en el ajuste.
- Aparecen en el cuadro "Estado y parámetros" tras cada ajuste / cambio.

### Informe (Markdown + PDF) completo

- El informe ahora reproduce **toda** la información del panel "Estado y parámetros" como tablas estructuradas:
  - Espectro y plegado (canales, folding centro y Normos, pares doblados, normalización, perfil de línea).
  - Calibración y escala de velocidades (Vmax, baseline, slope, fit_velocity, calibración, δ ref, σ).
  - Bondad y diagnóstico (χ², χ²ᵣ, dof, AIC, BIC, nº params, RMS, multistart, diagnóstico residual lag-1 / runs z / antisymmetric corr con umbrales, correlación máxima y pares muy correlacionados).
  - **Análisis de áreas** por componente con % + σ + área absoluta (la σ estaba ausente).
  - Por componente, nuevo subbloque "Magnitudes físicas derivadas" con Γ HWHM reales, FWHM equiv., Γ relativas, profundidad, I₁/I₂/I₃ reales, BHF, δ, ΔEQ y δ corregido destacado.
  - Bloque "🧭 Magnitudes derivadas de la textura" con su tabla y un callout explicando el significado físico.
  - **δ corregidos por calibración**: tabla resumen δ ajustado vs. δ corregido.
  - **Parámetros fijados** y **Restricciones** como bloques dedicados.
  - **📖 Glosario de parámetros** al final del informe (δ, ΔEQ, BHF, Γ, depth, intensidades, textura, β, voigt_sigma, sat_scale, baseline, slope, Vmax).

### PDF rediseñado

- Portada con banner azul, título, fichero, fecha y cuadros con χ²ᵣ, χ², AIC, BIC, nº de componentes y nº de parámetros libres.
- Cuerpo parseado en bloques tipados (h3, párrafo, callout, código y **tablas reales**) en vez del volcado monoespaciado anterior. Las tablas tienen encabezado a color, filas zebra y anchos proporcionales con truncado por elipsis. Los callouts llevan barra lateral de color. Los emojis se filtran (DejaVu no los renderiza).

### Diálogo de Ayuda

- Barra lateral en **árbol jerárquico** que refleja la estructura real de menús del programa (Archivo, Ajuste, Opciones, Vista, Ayuda) + grupos temáticos de Conceptos físicos y Distribuciones P(BHF) / P(ΔEQ). Las cabeceras de grupo no son seleccionables y, al pulsarlas, saltan al primer capítulo del grupo.
- **Buscador** en la cabecera que filtra el árbol y resalta los aciertos en el panel de contenido con `<mark>`; cuenta los capítulos coincidentes.
- **HTML enriquecido**: el texto plano de cada capítulo se convierte a HTML con subtítulos h4, listas con viñetas y numeración, **negrita**, *cursiva* y `código` inline.
- **Negrita automática para las etiquetas de menú**: se construye un regex case-sensitive con todos los valores de `menu.*`, `file.*`, `fit.*`, `options.*` y `view.*` del catálogo activo (más un subconjunto de `help.*`), ordenados por longitud para que las etiquetas largas ganen prioridad. Variantes sin elipsis para etiquetas multi-palabra.
- Tipografía mejorada (h2/h3 con jerarquía visual, padding generoso, h3 subrayado), splitter 340/840 y diálogo 1180×760.

### Versión

- La versión local de la aplicación pasa a `3.7`.

## v3.6 — Plotly Qt corregido y listado web mejorado

Release estable con los cambios posteriores a v3.5.

### Plotly en Qt

- Corregida la vista Plotly en Qt cuando aparecía en blanco, sin datos ni ejes, cargando el HTML desde fichero local en vez de `setHtml()`.
- Eliminado de nuevo el bloque de metadatos bajo el gráfico Plotly para dejar solo la figura interactiva.
- Restaurada y mejorada la edición semi-manual de mínimos: botón visible en la pestaña Plotly, clic en el espectro para añadir mínimos y clic sobre/cerca de un marcador para activarlo o desactivarlo.

### Descarga web

- Corregida la consulta de medidas/calibraciones desde la GUI Qt aceptando `limit` en el cliente API.
- Listado web más legible: fichero abreviado a 13 caracteres, muestra con más espacio, fecha, temperatura, velocidad display (`velocity_input`) e id de calibración asociada.

### Versión

- La versión local de la aplicación pasa a `3.6`.

## v3.5 — integración Plotly y edición semi-manual de mínimos

Agrupa todos los cambios incorporados desde v3.0.

### Interfaz Qt/Plotly

- Integración de un gráfico **Plotly interactivo** en la GUI Qt para explorar espectros, ajustes, componentes y residuos con zoom/pan más fluido.
- Refresco incremental del gráfico para reducir redibujados completos y mejorar la respuesta durante simulación y ajuste.
- Curva de ajuste densa para una visualización más suave del modelo.
- Uso de trazas WebGL cuando conviene para mejorar el rendimiento con muchos puntos.

### Edición y ayuda

- Nuevo editor **semi-manual de mínimos** en la interfaz Plotly/Qt para revisar, añadir y ajustar mínimos detectados antes de inicializar componentes.
- Ayuda de los menús Qt ampliada y documentada en español.

### Empaquetado y versión

- La versión local de la aplicación pasa a `3.5`.
- Se mantiene compatibilidad con sesiones, plantillas y datos de v3.0.

## v3.0 — interfaz Qt y núcleo de cálculo unificado

Release mayor. Incorpora una segunda interfaz gráfica (Qt/PySide6) y, sobre todo,
unifica todo el cálculo en `core/`, compartido por la GUI Tk, la GUI Qt, el CLI y
el ajuste en serie.

### Interfaces y empaquetado

- Nueva **GUI Qt (PySide6)** junto a la GUI Tk clásica; ambas sobre el mismo núcleo.
- **Dos ejecutables**: Tk (`MossbauerFeFit.spec`, lanzadores `mossbauer`/`mossbauer.bat`)
  y Qt (`MossbauerFeFit-Qt.spec`, lanzadores `mossbauer-qt`/`mossbauer-qt.bat`).
- Informe (Qt) con tabla de parámetros valor ± σ, origen de la incertidumbre
  (covarianza o bootstrap), bondad (χ²ᵣ/χ²/AIC/BIC) y correlaciones altas.

### Núcleo de cálculo (`core/`) unificado

- Física del modelo única en `core.physics` (el Tk la reutiliza).
- Motor de ajuste único en `core.fit_engine`, usado por Tk, Qt, CLI y batch:
  multistart + optimización global + pérdida robusta + covarianza, re-folding del
  centro, σ de calibración (escala Vmax) y σ Poisson correcta, modo textura y
  restricciones encadenadas, bootstrap (Poisson) y verosimilitud perfilada como
  funciones puras. Eliminada la duplicación del optimizador en el Tk.
- CI ejecuta la suite completa (GUIs Tk/Qt, CLI y batch) headless con Xvfb/offscreen.

## v2.3-beta1 — prerelease no estable

Versión beta para validar cambios posteriores a v2.2 antes de una release estable.

- Vmax con signo conservado en GUI, CLI y calibraciones web.
- Corrección del eje de velocidades al recortar el primer y último punto doblado: se recorta el eje original en vez de reconstruirlo a ±Vmax con menos canales, evitando sesgo sistemático en BHF.
- Convención NORMOS para intensidades de sextete: int3 oculto/fijo a 1, int1≈D13, int2≈D23 y DEP/profundidad como escala global.
- Profundidad por defecto 0.02, Γ por defecto 0.15 mm/s y barra de profundidad 0–0.07 con límite interno de ajuste más amplio.
- Menú contextual en σ para alternar Lorentziana/Voigt.
- Icono de aplicación para gestor de ventanas/Alt-Tab.
- Padding reducido en botones del diálogo de actualización.
- Ayuda/README ampliados e informe de ejemplo Fe3O4 en Markdown/PDF.

## v2.2 — ajuste en serie, CLI y compatibilidad NORMOS

Agrupa todos los cambios incorporados desde v2.1 y prepara la nueva release.

### Ajuste y física

- Ajuste en serie desde la GUI con warm-start secuencial para procesar lotes de espectros relacionados.
- CLI de ajuste por fichero a partir de una plantilla JSON y un espectro, con salida JSON reproducible.
- Errores asimétricos opcionales por verosimilitud perfilada.
- Ajuste opcional de `σ` en perfiles Voigt y control visible desde el menú contextual del slider de `σ`.
- Selector de perfil Lorentziana/Voigt desde el clic derecho del control `σ`.
- Límites ampliados de `BHF` hasta 60 T y soporte para `ΔEQ` negativo.
- Modelo experimental opt-in de absorbente grueso/saturación, disponible tanto en ajuste discreto como en distribución, con refinamiento VARPRO de `(b, s, C)`.

### Datos, CLI y documentación

- Nuevos espectros sintéticos de compuestos de hierro y espectros sintéticos adicionales con ruido reducido.
- Plantillas CLI listas para magnetita, hematita, siderita y α-Fe.
- Capítulo de ayuda sobre el CLI en español, inglés y francés.
- Documento técnico sobre la corrección por espesor en `docs/correccion_espesor.*`.
- Ayuda ampliada sobre `VMAX`, signo del eje de velocidades y criterios de calibración.

### Interfaz y trazabilidad

- Menú de estilos de gráficos: clásico, moderno, publicación y oscuro.
- Corrección de la detección del punto de plegado (`PFP`) y mejor alineación con la convención NORMOS.
- Ajustes de GUI/calibración para reproducir mejor flujos NORMOS, incluido `Vmax` con signo.
- Eliminación de la caja de cabecera de presets para simplificar la interfaz.
- Ventana **Acerca de** cerrable con clic.

### Calidad

- Suite inicial de `pytest` y workflow de CI en GitHub Actions.
- Corrección del cableado del checkbox modular para ajustar `σ`.

## v2.1 — motor de ajuste ampliado y usabilidad

Incorpora las mejoras desarrolladas tras el manual matemático del motor de
ajuste (`docs/manual_mossbauer.pdf`).

### Motor de ajuste

- Verosimilitud seleccionable Gauss / Poisson (IRLS sobre σ del modelo).
- Pérdida robusta opcional (Soft L1 / Huber) frente a canales con picos espurios.
- Propagación de la incertidumbre de calibración (σ de vmax) a los pesos.
- Optimización global opcional (evolución diferencial) antes del pulido TRF.
- Tratamiento de Kündig del cuadrupolo (Hamiltoniano axial, β libre) y promedio policristalino, además del 1er orden.
- Parámetro de textura por sextete (t = sin²θ → 3 : 4t/(2−t) : 1).
- Normalización analítica del perfil Voigt (independiente del muestreo).

### Distribución P(BHF) / P(ΔEQ)

- Regularización por Variación Total (bordes afilados) además de Tikhonov.
- Selección automática de α por GCV (junto a curva L y compromiso).
- Grados de libertad efectivos en el χ² reducido.
- Barras de error 1σ de P(BHF) por covarianza linealizada.
- Preacondicionamiento de la matriz núcleo para BHF pequeño.

### Usabilidad

- Submenú "Ajuste → Opciones avanzadas de ajuste" para descongestionar el menú.
- Menús contextuales (clic derecho) en los sliders para elegir modo de intensidades y tratamiento del cuadrupolo.
- Agrisado de los parámetros no usados según tipo de componente y modo.
- No se simula nada al cargar datos hasta tocar un parámetro o ajustar.
- Previsualización en vivo de los sextetes en modo distribución antes de ajustar.
- "Inicializar desde mínimos" activa los componentes detectados y escala las profundidades para no pasarse de los datos.
- Clic derecho en la caja de muestra: usarla como calibración tomando vmax e iso actuales.
- Desplazamiento isomérico corregido (δ − iso de calibración) en el cuadro de resultados y el informe.
- Ayuda integrada ampliada (capítulo de acceso a opciones y novedades) en es/en/fr.

### Documentación

- Manual matemático extenso del motor de ajuste en `docs/` (LaTeX + PDF).

## v2.0 — release estable

Versión estable que consolida el desarrollo anterior y sustituye al historial fragmentado de releases 0.x y 1.x.

### Interfaz y flujo de trabajo

- Arquitectura modular con `core/`, `layout/` y `panels/`.
- Interfaz multilingüe español/inglés/francés y ayuda integrada ampliada.
- Layout configurable, tema claro/oscuro y paneles reorganizados.
- Guardado/carga de sesiones JSON, exportación de ajuste y generación de informes Markdown/PDF.
- Empaquetado de release con ZIP, checksums SHA-256, datos de ejemplo y lanzadores.

### Ajuste discreto

- Ajuste de singletes, dobletes y sextetes con pesos Poisson.
- Autoarranques deterministas, bootstrap MC, métricas χ²/AIC/BIC y diagnóstico de residuos.
- Áreas integradas, errores 1σ cuando están disponibles y resumen de correlaciones.
- Presets físicos de restricciones e imposición de relaciones entre parámetros.
- Ajuste opcional de Vmax y folding point.
- Detección automática mejorada de mínimos y propuesta inicial para uno o dos sextetes.

### Distribuciones hiperfinas

- Distribuciones `P(BHF)` y `P(ΔEQ)` con regularización tipo Hesse-Rübartsch.
- Escaneo L-curve, regularización por variación total, GCV/dof efectivo y acondicionamiento del kernel.
- Componentes nítidos simultáneos con la distribución.
- Barras de error 1σ en distribuciones y comparación de modelos.
- Corrección de la conversión de intensidades entre sextetes nítidos de la GUI y el motor de distribución.

### Física y perfiles

- Perfil Lorentziano y Voigt con normalización consistente.
- Tratamiento cuadrupolar de primer orden, Kündig fijo y Kündig polvo.
- Parámetro de textura para intensidades de sextete.
- Menús contextuales para modo de intensidades y tratamiento cuadrupolar desde `β` y `ΔEQ/AEQ`.

### Calibración y web

- Descarga de medidas y calibraciones desde la API web del laboratorio.
- Uso del fichero cargado como calibración local.
- Persistencia de la calibración entre ficheros y sesiones.
- Inclusión de metadatos e incertidumbre de calibración en estado e informes cuando está disponible.

### Limpieza de release

- Ramas antiguas incorporadas en `main` y eliminadas cuando ya no contenían cambios únicos.
- Release notes anteriores sustituidas por `RELEASE_NOTES_v2.0.md`.
