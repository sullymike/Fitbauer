# Otros isótopos Mössbauer (aparcado)

Estado: **aparcado** (decidido 2026-12-06). Estudio previo para ampliar
Fitbauer más allá del ⁵⁷Fe. Nada de esto está implementado.

## Qué ya vale para cualquier isótopo

Lectura e importación, plegado y eje de velocidad, equipos y calibraciones
(la velocidad se sigue calibrando con α-Fe aunque se mida otro isótopo),
máscaras, serie, CLI y `--serve`, χ²/verosimilitud, bootstrap, perfil de
verosimilitud, diagnóstico y espesor (integral de transmisión).

## Qué es propio del ⁵⁷Fe

1. **Constantes** (`core/constants.py`): energía del γ (14,4125 keV), factores
   g de los dos estados (`G_GROUND`, `G_EXCITED`), anchura natural, patrón del
   sextete (`active_sextet_pattern`, `LINE_POS_33T`; 8 ficheros lo usan).
2. **Estructura de espines 1/2 → 3/2** (`core/hamiltonian.py`): matrices 4×4
   del excitado, fundamental Zeeman puro, Clebsch-Gordan de transición M1
   pura. También la relajación (Blume-Tjon, `core/relaxation.py`) y el kernel
   de distribución (`mossbauer_distribution.py`).
3. **Parámetros por pares de líneas**: `int1–3` (20 ficheros), `gamma1–3`
   (16) y el tipo «Sextete» (28), con la detección de mínimos
   (`core/component_detection.py`), el dibujo de componentes
   (`core/component_drawing.py`), la biblioteca de fases (`core/phase_id.py`)
   y la interfaz.

## Por familias

| Isótopos | Espines | Qué supone | Esfuerzo |
|---|---|---|---|
| ¹¹⁹Sn, ¹²⁵Te | 1/2 → 3/2 (como el Fe) | Solo constantes: ¹¹⁹Sn E = 23,88 keV, Γ ≈ 0,65 mm/s, otra razón g. Singlete/doblete/sextete tal cual | Bajo (1–2 semanas con tests y validación) |
| ¹⁹⁷Au, ¹⁹³Ir | fundamental 3/2, excitado 1/2 | Cuadrupolo en el fundamental; ¹⁹³Ir con mezcla M1/E2 | Medio (Hamiltoniano generalizado) |
| ¹⁵¹Eu, ¹²¹Sb, ¹²⁹I, ⁶¹Ni, ¹⁶¹Dy | 5/2 ↔ 7/2, etc. | Cuadrupolo en los dos estados (8 líneas cuadrupolares, hasta 18 magnéticas), razón Q_e/Q_g, η ≠ 0 frecuente | Alto (meses) |

## Plan propuesto

1. **Abstraer el isótopo.** Un objeto `Isotope` (constantes, espines, razón
   g, Γ natural, referencias de δ) del que se derive el patrón, en vez de
   posiciones tabuladas. Fe-57 registrado con los valores actuales: el golden
   (`tests/test_headless_golden.py`) debe quedar idéntico. Isótopo en la
   sesión, la plantilla y la CLI.
   **Hecho (2026-12-06):** `core/isotopes.py` con `Isotope`, `FE57` y la
   fórmula Zeeman 1/2 → 3/2 (`zeeman_lines_half_to_three_halves`);
   `core/constants.py` y `core/params.py` toman de ahí energía, factores g,
   anchura natural, campo de calibración y el patrón «normos», bit a bit
   iguales. **Falta:** el isótopo activo en la sesión, la plantilla y la CLI.
2. **¹¹⁹Sn como primer caso real.** Referencias de δ (BaSnO₃/CaSnO₃),
   biblioteca de fases propia, validación con sintéticos y, si los hay,
   espectros medidos.
3. **Hamiltoniano general de espín arbitrario** solo con demanda real (Eu,
   Sb, Au): CG por multipolaridad, cuadrupolo en ambos estados y parámetros
   por componente en lugar de por línea. Toca relajación, distribución,
   detección, dibujo y la interfaz.

## Fuera de alcance

- OMBD es solo de ⁵⁷Fe; ampliarlo a otros isótopos sería otro proyecto.
- Otras matrices de fuente de ⁵⁷Co (Rh, Pd, Cr) no son otro isótopo: solo
  cambian la referencia de δ.

