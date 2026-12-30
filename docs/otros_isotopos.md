# Otros isótopos Mössbauer (aparcado)

Estado: **en curso en la rama `isotopos`** (desde 2026-12-15; no entra en la
6.1.0). Proyecto para ampliar Fitbauer más allá del ⁵⁷Fe. Lo hecho está en §5;
lo demás es diseño.

## 1. Qué ya vale para cualquier isótopo

Lectura e importación, plegado y eje de velocidad, máscaras, serie, CLI y
`--serve`, χ²/verosimilitud, bootstrap, perfil de verosimilitud, diagnóstico,
espesor (integral de transmisión), comparación de espectros, exportaciones.

La **calibración de velocidad no vale entre isótopos**. Una calibración con
α-Fe y fuente de ⁵⁷Co no sirve para medir ¹¹⁹Sn: la energía del γ es otra
(ventana del detector, geometría) y, sobre todo, cambiar la fuente obliga a
parar el transductor y volver a encenderlo, así que hace falta una calibración
nueva hecha con la fuente de Sn montada. Cada isótopo se calibra con su propia
referencia (§3.1), y una calibración guardada solo se ofrece para espectros de
su isótopo. El mecanismo (Vmax, registros por equipo, prioridad al cargar) sí
es común.

## 2. Qué depende del isótopo (inventario)

| Qué | Dónde | Cómo depende |
|---|---|---|
| Energía del γ | `core/constants.E_GAMMA` → `core/physics._RELAX_RATE_PER_MM_S` | conversión mm/s ↔ frecuencia en la relajación |
| Patrón del sextete | `active_sextet_pattern` (constants), `core/hamiltonian._omegas_33t`, kernel de distribución, Blume-Tjon | posiciones a 33 T y ω_e/ω_g |
| Signo de los momentos | `core/hamiltonian._assign_me_labels` (supone ω_e > 0) | en ¹¹⁹Sn μ_g < 0: el orden de las líneas se invierte |
| Masa del núcleo | `core/phase_id._KB_OVER_MC` (56,935 u) | Doppler de 2.º orden (corrección de δ por T) |
| Anchura natural | `NATURAL_WIDTH` (fuente), defectos de Γ en `core/params.py` | 0,097 mm/s en Fe; 0,323 en Sn |
| Rangos y defectos | `core/params.py` (BHF 0–60 T, Γ 0,3, δ y ΔEQ), `DIST_BHF_RANGE` | rangos típicos muy distintos |
| Heurísticas | `core/component_detection.py` (23 usos de `LINE_POS_33T`), `core/component_drawing.py` | separaciones de líneas del Fe |
| Referencia de δ | etiquetas, `core/compound_library.py` (α-Fe o fuente), `core/phase_id.py` | α-Fe ↔ SnO₂ |
| Fases de referencia | `core/phase_id.py`, biblioteca de compuestos | base solo de Fe |
| Textos | locales, ayuda, manuales, informes | «⁵⁷Fe», «α-Fe», «33 T» |

Además, para espines distintos de 1/2 → 3/2 (no es el caso del Sn):
matrices de espín y Clebsch-Gordan de `core/hamiltonian.py`, los parámetros por
pares de líneas (`int1–3`, `gamma1–3`) y el tipo «Sextete».

## 3. Diseño

### 3.1 Núcleo

- **Isótopo activo** con el mismo mecanismo que el patrón del sextete:
  `with isotope("Sn119"):` fija energía, masa, patrón y factores g para todo el
  núcleo, y `fit_discrete` lo impone desde el `FitState` (como hoy
  `sextet_pattern`). El patrón pasa a ser `(isótopo, convenio)`: el ⁵⁷Fe
  conserva `normos`/`legacy`; los demás, uno derivado de sus datos nucleares
  con `zeeman_lines_half_to_three_halves`, ordenado por velocidad.
- **Calibración por isótopo.** El patrón de calibración es el del isótopo
  de la medida: α-Fe a 33 T para el ⁵⁷Fe y, para el ¹¹⁹Sn, **SnO₂** medido con
  la misma fuente y el transductor en el mismo estado (decisión del autor,
  2026-12-15). El SnO₂ fija muy bien el **cero** (en una simulación con los
  datos habituales, δ con ±0,0003 mm/s) pero no la **escala**: la Vmax saldría
  de su ΔEQ, que está sin resolver y se conoce con ~10 % de error (0,49 ± 0,06
  mm/s), y ese error pasaría entero a la velocidad. Por eso la Vmax del Sn se
  introduce a mano (interferómetro o la del equipo). Un segundo absorbente con
  δ conocido (p. ej. β-Sn) permitiría sacar la escala de la separación entre
  los dos: posible ampliación.
  Cada `CalibrationRecord` guarda su isótopo y `choose_calibration` filtra por
  él: nunca se aplica una calibración de Fe a un espectro de Sn.
- `Isotope` añade: `mass_u`, `quadrupole_excited_b`, rangos y defectos
  (`ParamSpec` por isótopo: BHF máximo, Γ inicial, ventana de δ y ΔEQ, rango
  de velocidad típico), referencia de δ y su nombre corto para etiquetas.
- `core/hamiltonian.py`: etiquetado de autoestados válido para ambos signos
  de ω_e (hoy el respaldo supone ω_e > 0).
- `core/phase_id.py`: masa del isótopo en el Doppler de 2.º orden y base de
  fases por isótopo.

### 3.2 Dónde vive el isótopo

- **Equipo** (`InstrumentProfile.isotope`): la fuente es del equipo; un
  espectro reconocido por un equipo de ¹¹⁹Sn abre con ¹¹⁹Sn y con sus
  calibraciones de Sn. Si un mismo espectrómetro alterna fuentes, conviene un
  perfil de equipo por fuente: cada cambio de fuente reinicia el transductor
  y abre una serie nueva de calibraciones.
- **Sesión y plantilla**: clave `"isotope"`; si falta, `"Fe57"` (todas las
  sesiones existentes siguen igual).
- **CLI y `--serve`**: `--isotope` / `"isotope"`, con la prioridad de siempre
  (bandera > equipo > plantilla).
- **Serie**: un solo isótopo para toda la serie (lo fija la plantilla).
- **Biblioteca de compuestos**: cada entrada lleva su isótopo; la sugerencia
  de fases solo compara con las del isótopo activo.

### 3.3 Interfaz

- Selector de isótopo en el panel de calibración/modelo (o lo pone el equipo),
  visible en la barra de estado y en los informes.
- Etiquetas: «δ (SnO₂)», rango de BHF, unidades iguales (mm/s, T).
- Se ocultan, para isótopos distintos del Fe, las opciones que solo tienen
  sentido en Fe (patrón `legacy`, importar `.JOB` de NORMOS si no aplica).
- Textos en los 8 idiomas.

### 3.4 Validación

- Los tests actuales (golden incluido) intactos: el ⁵⁷Fe no cambia.
- Patrón del ¹¹⁹Sn comprobado contra un cálculo independiente (Hamiltoniano
  completo con BHF y ΔEQ, que ya existe) y contra valores publicados de Sn en
  matrices magnéticas (campos transferidos de pocos T).
- Banco sintético de ¹¹⁹Sn (singletes, dobletes de SnO/SnO₂, sextetes de campo
  bajo) con recuperación de parámetros, como el de ⁵⁷Fe.
- Espectros medidos si hay alguno disponible (no es imprescindible).

## 4. ¹¹⁹Sn: datos y estimación

Datos nucleares: ENSDF (evaluación de 2008 para A = 119), leídos de la base
LiveChart del OIEA (nds.iaea.org/relnsd) el 2026-12-15:

| Dato | Valor |
|---|---|
| E_γ | 23,871(8) keV |
| Espines | fundamental 1/2⁺, excitado 3/2⁺ (M1) |
| μ_g | −1,0459(5) μN |
| μ_e | +0,633(3) μN |
| Q_e | −0,132(1) b |
| T½ del excitado | 18,03 ns |
| Γ natural | 0,318 mm/s (ħ·ln2/T½; mínima observada 2Γ ≈ 0,64) |
| Masa | 118,903311 u |
| Referencia de δ | SnO₂ (decisión del autor; la fuente habitual es Ca¹¹⁹ᵐSnO₃) |

La razón g_e/g_g es −0,202. Como el momento del fundamental es ~11 veces el
del Fe, el sextete del Sn es **~4 veces más ancho** que el del Fe para el
mismo campo: a 10 T las líneas exteriores caen en ±6,6 mm/s (Sn en α-Fe,
8,1 T: ±5,4 mm/s). Con μ_g < 0 el orden de los subniveles se invierte, pero,
ordenadas por velocidad, las líneas siguen siendo 3:2:1:1:2:3 y las
exteriores tienen |m_e| = 3/2: el mismo patrón cuadrupolar y las mismas
intensidades valen para los dos isótopos, y el Hamiltoniano completo
(ω_e > 0 > ω_g) también, porque invertir el sentido del campo no cambia el
espectro.

Estimación, en días de trabajo con revisión:

| Bloque | Días |
|---|---|
| Isótopo activo en el núcleo, patrón por isótopo, signo de ω_e, masa y energía | 3–4 |
| Calibración del Sn: referencia y su ajuste, Vmax externa, registros con isótopo y filtro al elegir | 2–3 |
| Sesión, plantilla, equipo, CLI, `--serve`, serie; compatibilidad con lo guardado; tests | 2–3 |
| Rangos y defectos por isótopo; detección de mínimos, dibujo, distribución | 3–4 |
| Interfaz: selector, etiquetas, 8 idiomas | 2–3 |
| Fases de referencia del Sn y biblioteca de compuestos con isótopo | 2 |
| Validación (banco sintético de Sn, comprobaciones independientes) | 3–5 |
| Documentación: manuales ES/EN, ayuda, vídeo si procede | 2 |
| **Total** | **≈ 19–26 días (4–5 semanas)** |

La primera estimación (1–2 semanas) contaba solo el núcleo; la calibración
propia del Sn, los rangos por isótopo y la validación son lo que la amplía.
La calibración depende de qué referencia de Sn se adopte: si es solo una Vmax
externa, el bloque se queda en ~1 día.

## 5. Hecho

- **2026-12-15 (rama `isotopos`):** ¹¹⁹Sn registrado (`SN119`) con datos de
  ENSDF; isótopo activo (`core.constants.isotope`, `set_isotope`,
  `active_isotope`) que fija el patrón del sextete (y con él el Hamiltoniano,
  la distribución y Blume-Tjon), la energía del γ de la relajación y la masa
  del Doppler de 2.º orden. `FitState.isotope` / `ModelState.isotope`: el
  ajuste lo impone como el patrón; la sesión lo guarda solo si no es ⁵⁷Fe, y
  el CLI (`--isotope`) y `--serve` lo aceptan. Lo que evalúa el modelo fuera
  del ajuste (áreas, bootstrap, perfil, serie) usa el isótopo del modelo
  (`uses_model_isotope`). El ⁵⁷Fe no cambia en nada.
- **2026-12-15 (rama `isotopos`):** isótopo en el equipo y en cada calibración
  (§3.2); solo se eligen y aplican las del mismo isótopo (ventana aún no: la
  GUI sigue en ⁵⁷Fe).
- **2026-12-15 (rama `isotopos`):** rangos, valores de partida y umbrales del Sn
  (`ISOTOPE_SPECS`), detección de mínimos con las líneas del isótopo activo,
  biblioteca de compuestos y fases por isótopo, y SnO₂ como referencia de δ.
- **2026-12-15 (rama `isotopos`):** interfaz (§3.3): `gui/isotope_ui.py`
  (selector, rótulos, avisos), isótopo en *Equipos y calibraciones*, sesión,
  serie e informes.
- **2026-12-15 (rama `isotopos`):** validación sintética (§3.4) y siete fases de
  Sn en la base (SnO₂ y haluros). **Falta:** más fases con fuente comprobada
  (β-Sn, SnO, SnS–SnTe, intermetálicos y magnéticos), comparar con espectros
  medidos, y manuales y ayuda.
- **2026-12-06:** `core/isotopes.py` con `Isotope`, `FE57` y la fórmula Zeeman
  1/2 → 3/2 (`zeeman_lines_half_to_three_halves`); `core/constants.py` y
  `core/params.py` toman de ahí energía, factores g, anchura natural, campo de
  calibración y el patrón «normos», idénticos bit a bit.

## 6. Más adelante (solo con demanda)

| Isótopos | Espines | Qué supone | Esfuerzo |
|---|---|---|---|
| ¹²⁵Te | 1/2 → 3/2 | como el Sn, con sus datos | días, una vez hecho el Sn |
| ¹⁹⁷Au, ¹⁹³Ir | fundamental 3/2, excitado 1/2 | cuadrupolo en el fundamental; ¹⁹³Ir con mezcla M1/E2 | medio (Hamiltoniano generalizado) |
| ¹⁵¹Eu, ¹²¹Sb, ¹²⁹I, ⁶¹Ni, ¹⁶¹Dy | 5/2 ↔ 7/2, etc. | cuadrupolo en los dos estados (8 líneas cuadrupolares, hasta 18 magnéticas), Q_e/Q_g, η ≠ 0 | alto (meses): Hamiltoniano general de espín I, CG por multipolaridad, parámetros por componente en vez de por línea |

## 7. Fuera de alcance

- OMBD es solo de ⁵⁷Fe; ampliarlo a otros isótopos sería otro proyecto.
- Otras matrices de fuente de ⁵⁷Co (Rh, Pd, Cr) no son otro isótopo: solo
  cambian la referencia de δ.
