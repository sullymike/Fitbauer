# Fitbauer v6.0.0

*[🇬🇧 English release notes](https://github.com/sullymike/Fitbauer/blob/main/RELEASE_NOTES_v6.0.0.md)*

Fitbauer 6.0 es la actualización más grande desde que empezó el programa. Ahora
se instala como cualquier aplicación de escritorio y se actualiza sola. Puede
**guiar un ajuste paso a paso** y **dice si un ajuste es fiable**. Propone el
modelo de partida comparando alternativas en lugar de aplicar reglas fijas.
Además estrena una ventana de **ajuste en serie** completamente nueva, que
también sirve para distribuciones.

**Lo que ya tenías sigue abriéndose.** Las sesiones, plantillas, calibraciones
y equipos guardados se cargan como en la v5.3.0. Hay dos cambios que afectan a
la costumbre, no a los resultados:

- **Los menús se han reorganizado** (ver la tabla [más abajo](#dónde-está-ahora)).
- **La estrategia de ajuste por defecto en la ventana es ahora *Local*,** que
  parte de los valores actuales. La *Exploración* con varios arranques queda a
  un clic. Las sesiones guardadas con exploración la conservan, y la línea de
  órdenes sigue usando exploración por defecto.

---

## Descarga

No hace falta Python. Elige el fichero de tu sistema en la lista **Assets**, al
final de esta página:

| Sistema | Fichero | Qué es |
|---|---|---|
| **Windows** | `Fitbauer-v6.0.0-windows-x64-setup.exe` | Instalador: entrada en el menú Inicio y desinstalador, **sin permisos de administrador** |
| | `Fitbauer-v6.0.0-windows-x64.exe` | Portable: un solo fichero, doble clic y listo |
| **Linux** | `Fitbauer-v6.0.0-linux-x86_64.AppImage` | Un solo fichero: dale permiso de ejecución (`chmod +x`) y ábrelo |
| | `Fitbauer-v6.0.0-linux-amd64.deb` | Paquete para Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-v6.0.0-macos-arm64.dmg` | Apple Silicon (M1 y posteriores) |
| | `Fitbauer-v6.0.0-macos-x86_64.dmg` | Mac con Intel |
| **Código** | `Fitbauer-v6.0.0.zip` | Código Python, como en versiones anteriores |

Cada paquete lleva al lado su suma de comprobación `.sha256`.

- **Actualizar:** desde ahora, *Ayuda › Buscar actualizaciones…* reconoce cómo
  se instaló Fitbauer, descarga el paquete equivalente y reinicia el programa.
- **Si vienes de la v5.3.0 o anterior:** instala una vez un paquete de esta
  página. A partir de ahí las actualizaciones son automáticas.
- **Paquetes sin firmar:** todavía no tienen firma de código. La primera vez,
  en Windows hay que pulsar en SmartScreen *Más información › Ejecutar de todas
  formas*, y en macOS hay que abrirlo con clic derecho › *Abrir*.

---

## Modo guiado

*Vista › Modo guiado* abre una pestaña en la columna izquierda que acompaña un
ajuste discreto en seis pasos:

1. **Calibración**
2. **Espectro**
3. **Componentes:** detección desde los mínimos de absorción, con la fase de
   referencia más parecida.
4. **Ajustar**, y después *Buscar lo que falta*.
5. **¿Es fiable?:** el diagnóstico en lenguaje llano, con un botón de arreglo
   por cada aviso.
6. **Resultado:** δ, ΔEQ, BHF y área con sus errores, la fase probable, un
   informe PDF y guardar la sesión.

Cada paso cuenta qué hizo y por qué: cómo agrupó los mínimos, qué propuesta
ganó y por cuánto, y qué parámetros se movieron más. No hay nada oculto. El
resto de la ventana sigue funcionando, y lo que se cambie allí se ve en la guía.

<p align="center">
  <img src="https://raw.githubusercontent.com/sullymike/Fitbauer/main/docs/manual/img/gui_guided_mode.png" alt="Modo guiado" width="360">
</p>

## ¿Es fiable el ajuste? Diagnóstico del ajuste

Un **indicador fijo ✓ / ⚠ / ✗** abajo a la izquierda abre *Resultados ›
Diagnóstico del ajuste…*. Muestra una fila por comprobación, con su valor, su
umbral, qué significa y qué hacer. Las comprobaciones son:

- convergencia;
- χ² reducido alto, o bajo (σ sobrestimada);
- estructura en el residuo;
- parámetros pegados a una cota;
- correlaciones ≥ 0.95;
- errores que faltan;
- otros arranques que dan soluciones distintas con un χ² equivalente;
- dos componentes del mismo tipo intercambiadas.

Los ajustes de distribución tienen sus propias comprobaciones:

- P amontonada en el borde de la malla;
- un paso de malla demasiado grueso para la anchura de línea;
- gaussianas sobrantes o en su límite;
- componentes nítidas casi sin área;
- regularización que apenas actúa.

El diagnóstico va también a los informes, a la sesión sin interfaz y a la línea
de órdenes.

## Mejores modelos de partida

- **La detección de componentes compara alternativas.** *Inicializar desde
  mínimos* construye varias interpretaciones de los mismos mínimos, las ajusta
  y se queda con la de menor BIC. Un modelo con más componentes tiene que bajar
  el BIC al menos 6. Después simplifica la ganadora y mira en el residuo si
  queda algo por explicar. Una ventana enseña todas las propuestas con su χ²
  reducido y su ΔBIC. En 21 espectros de ejemplo con respuesta conocida acierta
  los tipos de componente en los 21 (las reglas antiguas, en 17).
- **Autoajustar el residuo** (*Buscar lo que falta*) busca en el residuo la
  absorción que el modelo no explica y añade componentes ahí. Solo las conserva
  si el BIC baja al menos 6; si no, restaura el modelo anterior.
- Los espectros como el de la magnetita, con dos sextetes que comparten líneas,
  se inicializan ahora bien.

## Más control al ajustar

- **Estrategia de ajuste: Local o Exploración.**
  - *Local* ajusta desde los valores actuales, con un paso máximo por
    iteración opcional.
  - *Exploración* es el multiarranque de siempre.
  - La gráfica en directo sigue tu arranque, no los perturbados.
- **Candados.**
  - Cada componente tiene un candado que fija o libera todos sus parámetros
    de un clic.
  - Un segundo clic vuelve a como estaba, y se respeta lo que hubieras fijado
    a mano.
  - Un candado global junto a *Ajustar* hace lo mismo con todo. Sirve para
    ajustar por partes, por ejemplo fijar el sitio A del Fe₃O₄ mientras se
    ajusta el B.
- **Cotas de ajuste por componente.**
  - Se ponen con clic derecho sobre un parámetro (*Cotas de ajuste…*) o se
    editan todas en una tabla (*Modelo › Cotas por componente…*).
  - Se guardan en sesiones y plantillas y valen también para la serie y la
    línea de órdenes.
- **Los límites de parámetros ahora también acotan el ajuste,** y se aplican
  al momento, sin reiniciar.
- **Panel de componente en dos niveles.** Los parámetros secundarios fijos
  (anchuras relativas, intensidades, textura, ángulos…) se pliegan tras
  *Más ▸*. Los libres se ven siempre.
- **Opciones avanzadas en una sola ventana** (*Ajuste › Opciones avanzadas de
  ajuste*), con pestañas y una línea de explicación por opción. Sustituye a
  seis submenús.
- **Historial de ajustes en árbol** (*Ajuste › Historial de ajustes*).
  - Volver a un ajuste anterior y reajustar abre una rama nueva; no se pierde
    nada.
  - Cada entrada admite una nota y muestra su Δχ² y qué cambió respecto a su
    padre.

## δ respecto al α-Fe, con errores

- *Vista › Mostrar δ respecto al α-Fe* muestra y edita el desplazamiento
  isomérico en la referencia del α-Fe, para compararlo directamente con las
  tablas. El rótulo dice siempre qué referencia se usa. Por dentro no cambia
  nada: sesiones y ajustes siguen referidos a la fuente.
- **Las calibraciones guardan σ(Vmax) y σ(IS).** El δ corregido lleva su error
  propagado (ajuste + calibración + Vmax).
- **La identificación de fases compara δ respecto al α-Fe.** Por ejemplo, el
  sitio B de la magnetita sale ahora como magnetita y no como lepidocrocita.

## Ajuste en serie, rehecho

*Herramientas › Ajuste en serie…* abre una ventana nueva, no modal.

<p align="center">
  <img src="https://raw.githubusercontent.com/sullymike/Fitbauer/main/docs/manual/img/gui_series_evolution.png" alt="Ventana de ajuste en serie, pestaña Evolución" width="900">
</p>

**Preparar la serie**
- Añade ficheros o una carpeta, ordénalos y toma el metadato (temperatura,
  campo, fecha…) del nombre o de la fecha de medida, o escríbelo a mano.

**Ajustar**
- Ajusta **paso a paso** (aceptar, retocar en la ventana principal o
  descartar cada uno) o **todo seguido**.
- La ventana ya no se congela mientras ajusta. *Parar* corta el ajuste en
  marcha.

**Revisar los resultados**
- Cada fichero muestra su gráfico, χ² reducido, diagnóstico y una tabla de δ,
  ΔEQ, BHF, Γ y áreas relativas con error.
- La pestaña **Todos** muestra una cuadrícula o una cascada con todos los
  espectros.
- La pestaña **Evolución** representa cualquier parámetro, con barras de
  error, frente al metadato.

**Cuando la muestra cambia a lo largo de la serie**
- La ventana avisa si una componente desaparece, un campo hiperfino se hunde o
  el χ² se dispara.
- Se puede empezar una plantilla nueva desde cualquier fichero.

**Guardar el trabajo**
- Guarda y reabre la serie completa.
- Exporta la tabla (TSV) y las figuras.
- Genera un **informe PDF** completo.

**Distribuciones**
- **Los ajustes de distribución** (1D, con o sin nítidos) se pueden hacer ya
  en serie.

**Línea de órdenes**
- La línea de órdenes sigue el mismo camino, con opciones nuevas: `--chain`,
  `--stop-on-bad`, `--meta-regex`, `--series` y `--table`.

## Otros programas: NORMOS, WMOSS y WinNormos

**Archivo › Otros programas** reúne todo lo que se relaciona con otros
programas:

- **NORMOS:** importar y exportar ficheros `.JOB`, como antes (antes estaba en
  *Archivo › NORMOS (.JOB)*).
- **WMOSS (nuevo):** importar modelos (`.po`), con dobletes, anchuras, áreas
  relativas, ligaduras y cotas.
- **WinNormos (nuevo):** importar ajustes (`.pxp`, experimentos de Igor).
- También vale arrastrar cualquiera de estos ficheros a la ventana.
- Lo que no se puede trasladar aparece en los avisos.
- Exportar a `.JOB` escribe ahora bien un drive senoidal. Antes se exportaba
  siempre como triangular.

## Distribuciones

- **α en directo:** tras un primer ajuste con histograma, cambiar log₁₀ α
  reajusta sobre la marcha.
- El barrido por defecto de la **curva L** llega ahora hasta el codo.
- Con componentes nítidas, el informe da el **reparto del área** entre la
  distribución y cada nítido.

## Números más exactos

- **Los porcentajes de área** integran ahora las colas lorentzianas completas
  y evalúan cada componente exactamente como en el ajuste. Antes, las
  componentes anchas cerca del borde del rango de velocidad podían perder buena
  parte de su área.
- **Errores en todas partes:**
  - Vmax, línea base y pendiente llevan su error.
  - Γ₂/Γ₃ reales y las intensidades reales llevan un error propagado con la
    covarianza completa.
  - El panel de estado muestra siempre un ± (o dice por qué no puede).
- *Ajustar Vmax* se desmarca solo cuando hay una calibración fijada, así que el
  ajuste de una muestra ya no puede sobrescribir la calibración.

## Correcciones

- Ya no se rechaza una Vmax negativa.
- Antes de ajustar solo se validan las componentes activas y los parámetros que
  usa su tipo.
- Los tipos de componente y las formas de distribución salen traducidos en
  todos los idiomas.
- La leyenda del gráfico se actualiza cuando una componente cambia de tipo.
- El rótulo de calibración enseña el nombre del fichero en vez de códigos
  internos.

## Documentación

- La ayuda del programa (8 idiomas) tiene ahora un capítulo por menú, y
  capítulos nuevos sobre el modo guiado y el ajuste en serie.
- Los manuales de usuario (español e inglés) siguen los menús nuevos, con
  capturas.

## ¿Dónde está ahora?

La barra de menús se organiza ahora por los pasos del trabajo:
**Archivo · Datos · Modelo · Ajuste · Resultados · Herramientas · Vista · Ayuda**.

| Qué | Ahora en |
|---|---|
| Equipos y calibraciones, buscar centro, comparar espectro | **Datos** |
| Inicializar desde mínimos, autoajustar el residuo, fases, fijar/liberar, restricciones, límites de parámetros, cotas por componente | **Modelo** |
| Ajustar, deshacer ajuste, historial de ajustes, modo de ajuste, opciones avanzadas de ajuste | **Ajuste** |
| Diagnóstico del ajuste, ver distribución, errores, exportar, informes | **Resultados** |
| Ajuste en serie, ajuste global Néel, IA local (Ollama) | **Herramientas** |
| `.JOB` de NORMOS, `.po` de WMOSS, `.pxp` de WinNormos | **Archivo › Otros programas** |
| Modo guiado, δ respecto al α-Fe | **Vista** |

Los atajos de teclado no cambian.

## Agradecimientos

Gracias al Dr Benedek Stadler (Neidig group, University of Oxford) por sus
comentarios y sugerencias. La ventana *Acerca de* recoge ahora a todas las
personas que ayudan probando el programa, informando de errores y proponiendo
mejoras.

---

Suite completa: **1061 tests correctos**. Lista completa de cambios en el
[`CHANGELOG.md`](https://github.com/sullymike/Fitbauer/blob/main/CHANGELOG.md).
