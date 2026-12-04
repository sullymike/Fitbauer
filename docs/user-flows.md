# Flujos de usuario

Los recorridos habituales por la ventana de Fitbauer (v6). La barra de menús
sigue los pasos del trabajo: **Archivo · Datos · Modelo · Ajuste · Resultados ·
Herramientas · Vista · Ayuda**. El tratamiento completo, con capturas, está en el
[manual de usuario](https://github.com/sullymike/Fitbauer/blob/main/docs/manual/main.pdf).

*English: [user-flows_en.md](user-flows_en.md).*

## 1. Ajuste guiado (la primera vez)

**Vista › Modo guiado** abre una pestaña en la columna izquierda que recorre un
ajuste discreto en seis pasos:

1. **Calibración:** el espectro de α-Fe del mismo equipo fija la Vmax y el
   origen de δ. Con el equipo registrado se elige sola.
2. **Espectro:** abrir el fichero medido.
3. **Componentes:** detección desde los mínimos de absorción, con la fase de
   referencia más cercana.
4. **Ajuste**, y después *Buscar lo que falta* (autoajustar el residuo).
5. **¿Es fiable?:** el diagnóstico en lenguaje llano, con un botón de arreglo
   para cada aviso.
6. **Resultado:** δ, ΔEQ, BHF y área con sus errores, la fase probable, un
   informe PDF y guardar la sesión.

Cada paso dice qué hizo y por qué. El resto de la ventana sigue funcionando, y
lo que se cambia allí aparece en la guía.

## 2. Abrir un espectro

- **Archivo › Cargar…** lee `.ws5`, `.adt`, ficheros de Normos y espectros en
  texto; también arrastrar y soltar y *Abrir recientes*.
- **Archivo › Importar…** lee un espectro en texto de cualquier equipo: muestra
  cabecera, bloque de datos y pie, lo que dedujo el lector (columnas,
  intensidad, σ) y una vista previa, y permite corregirlo y guardarlo como
  equipo.
- Espectros sin doblar: el modo de plegado (doblar, un solo barrido, dos ramas)
  y el sentido del barrido son parte del perfil del equipo.

## 3. Equipos y calibraciones

- **Datos › Equipos y calibraciones…** guarda un perfil por equipo (pistas de
  importación, forma de onda, plegado, sentido) y sus calibraciones.
- Cada calibración guarda Vmax, δ(α-Fe) y sus errores. Al cargar un espectro se
  aplica la calibración del equipo para su fecha de medida (o la última), y el
  programa dice cuál.
- **Exportar equipos…** / **Importar equipos…** en esa ventana llevan equipos y
  calibraciones a otro ordenador en un `.zip` (también se abre arrastrándolo a la
  ventana); **Carpeta** abre o copia dónde se guardan.
- **Datos › Usar fichero actual como calibración…** convierte un α-Fe ajustado
  en calibración; **Archivo › Web › Calibraciones web…** descarga las del
  laboratorio.
- **Vista › Mostrar δ respecto al α-Fe** muestra δ en la referencia del α-Fe,
  con el error de la calibración propagado.

## 4. Ajuste discreto

1. Elegir el número de componentes (hasta diez) y el tipo de cada una:
   singlete, doblete, sextete o un modelo de relajación.
2. Valores de partida: **Modelo › Inicializar desde mínimos** compara varias
   interpretaciones de los mínimos y se queda con la de menor BIC (una ventana
   lista todas las propuestas). **Modelo › Editar mínimos (semi-manual)…**
   permite añadir o alternar mínimos con el ratón. El botón de biblioteca de
   cada componente la guarda en **tu biblioteca de compuestos** (con
   temperatura, campo, medio, disolvente y un color) o carga una entrada
   guardada; la identificación de fases también busca ahí (**Modelo ›
   Biblioteca de compuestos…** para gestionarla, añadir valores de la
   bibliografía a mano, exportarla e importarla).
3. Fijar parámetros con sus candados (uno por componente y uno global), añadir
   restricciones (**Modelo › Restricciones entre parámetros…**) y cotas por
   componente (**Modelo › Cotas por componente…**).
4. **Ajuste › Ajustar.** El selector *Estrategia* de al lado está en *Local*
   por defecto (desde los valores actuales); la *Exploración* prueba varios
   arranques, que se ajustan en **Ajuste › Opciones avanzadas de ajuste…**.
5. **Modelo › Autoajustar el residuo** busca absorción sin explicar y solo
   conserva componentes nuevas si el BIC baja al menos 6.
6. **Ajuste › Historial de ajustes** guarda cada ajuste en árbol: volver atrás y
   reajustar abre una rama.

## 5. ¿Es fiable el ajuste?

El indicador ✓ / ⚠ / ✗ de abajo a la izquierda abre **Resultados › Diagnóstico
del ajuste…**: convergencia, χ² reducido, estructura en el residuo, parámetros
en una cota, correlaciones fuertes, errores que faltan, soluciones alternativas
equivalentes y componentes intercambiadas; y, en distribuciones, P acumulada en
el borde, malla gruesa, gaussianas sobrantes, etc. Cada fila da su valor, su
umbral y qué hacer.

Errores: por covarianza por defecto; **Resultados › Bootstrap errores (MC)…** y
**Resultados › Errores por verosimilitud perfilada…** para intervalos realistas
y asimétricos.

## 6. Distribuciones

1. **Ajuste › Modo de ajuste**: `P(BHF)`, `P(ΔEQ)`, `P(IS)` o una de las parejas
   2D.
2. En el panel de distribución, elegir rango, número de bins, forma
   (histograma, gaussiana, VBF, binomial, Czjzek…), regularizador (Tikhonov, TV,
   máxima entropía), δ, Γ, la razón de líneas D23 y las correlaciones
   δ(H)/ΔEQ(H); quitar un candado refina ese global.
3. **Resultados › L-curve α** sugiere α y dice qué regla decidió.
4. Opcional: añadir **componentes nítidas** (sitios cristalinos) ajustadas a la
   vez; el gráfico muestra cada una y la envolvente de la distribución, y el
   informe da el reparto de áreas.
5. **Ajuste › Ajustar**; **Resultados › Ver distribución…** y **Resultados ›
   Exportar distribución**.

Ver [Distribuciones](../BHF_DISTRIBUTION.md).

## 7. Series

**Herramientas › Ajuste en serie…** abre una ventana no modal: añadir ficheros o
una carpeta, sacar metadatos (temperatura, campo, fecha…) del nombre o de la
fecha de medida, ajustar paso a paso o todo seguido, revisar cada fichero con su
diagnóstico y representar cualquier parámetro frente a los metadatos en la
pestaña *Evolución*. Sirve también para distribuciones y guarda, exporta e
informa de la serie entera. Ver [Ajuste en serie](ajuste_batch.md).

## 8. Guardar y exportar

- **Archivo › Guardar sesión…** / **Cargar sesión…**: datos, modelo, fijados,
  restricciones, cotas, opciones de ajuste, distribución y calibración, en
  JSON, y los resultados del último ajuste (errores, χ², diagnóstico, P(x)),
  que vuelven sin reajustar. Las sesiones antiguas siguen abriéndose.
- **Resultados › Guardar ajuste…**: velocidad, datos, modelo y residuo en texto.
- **Archivo › Exportar todo…** (Ctrl+Mayús+E): sesión, datos y ajuste, figura,
  informes y distribución a la vez, con el mismo nombre base y una terminación
  por tipo; enseña los nombres y lo que se sobrescribe. **Exportar como la
  última vez** (Ctrl+Alt+E) lo repite con el espectro actual tras confirmar.
  La serie tiene los mismos botones.
- **Resultados › Exportar informe Markdown/PDF…** (y el informe reducido):
  trazabilidad, calibración, parámetros con errores, áreas, métricas,
  correlaciones y el diagnóstico.
- **Archivo › Otros programas**: importar y exportar `.JOB` de NORMOS, modelos
  de WMOSS (`.po`) y ajustes de WinNormos (`.pxp`). Ver
  [NORMOS (.JOB)](normos_job.md).

## 9. Sin la ventana

Las herramientas de línea de comandos usan los mismos motores: ver
[Línea de comandos](https://github.com/sullymike/Fitbauer/wiki/ES-Linea-de-comandos)
y, para muchos ajustes desde otro programa, [el CLI como servidor](servidor_cli.md).
