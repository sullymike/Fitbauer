# Fitbauer v6.1.0

*[🇬🇧 English notes](https://github.com/sullymike/Fitbauer/blob/main/RELEASE_NOTES_v6.1.0.md)*

Fitbauer 6.1 permite **construir el modelo con el ratón** (dibujar, mover y
borrar componentes sobre el espectro), guarda una **biblioteca de compuestos
propia**, deja **excluir rangos de velocidad del ajuste** y **exporta todo de
una vez**. Las distribuciones ganan **varios bloques con su propio δ** y
ajustes que ya no dependen de dónde arrancan. Muchos de estos cambios los
pidieron los usuarios.

**Lo que ya tienes sigue abriéndose.** Sesiones, plantillas, calibraciones y
equipos de la v6.0.0 se cargan como antes. Algunos resultados de
distribuciones pueden cambiar al reajustarlos; mira
[Qué cambia al actualizar](#qué-cambia-al-actualizar).

---

## Descarga

No hace falta Python. Elige el fichero de tu sistema en la lista **Assets** al
final de esta página:

| Sistema | Fichero | Qué es |
|---|---|---|
| **Windows** | `Fitbauer-v6.1.0-windows-x64-setup.exe` | Instalador: entrada en el menú Inicio y desinstalador, **sin permisos de administrador** |
| | `Fitbauer-v6.1.0-windows-x64.exe` | Portátil: un solo fichero, doble clic para abrirlo |
| **Linux** | `Fitbauer-v6.1.0-linux-x86_64.AppImage` | Un solo fichero: `chmod +x` y a ejecutar |
| | `Fitbauer-v6.1.0-linux-amd64.deb` | Paquete para Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-v6.1.0-macos-arm64.dmg` | Apple Silicon (M1 y posteriores) |
| | `Fitbauer-v6.1.0-macos-x86_64.dmg` | Mac con Intel |
| **Código** | `Fitbauer-v6.1.0.zip` | Código Python |

Cada paquete lleva al lado su suma `.sha256`.

- **Desde la v6.0.0:** *Ayuda › Buscar actualizaciones…* descarga el paquete
  que corresponde a tu instalación y reinicia el programa.
- **Desde la 6.1.0-rc1 o rc2:** esas versiones de prueba se identifican como
  6.1.0 y no ofrecerán esta actualización. Instala una vez un paquete de esta
  página.
- **Desde la v5.3.0 o anteriores:** instala una vez un paquete de esta página.
  A partir de ahí, las actualizaciones son automáticas.
- **Paquetes sin firmar:** la primera vez, en Windows SmartScreen pide *Más
  información › Ejecutar de todas formas*, y en macOS hay que hacer clic
  derecho › *Abrir*.

---

## Construir el modelo con el ratón

En el editor de mínimos (*Modelo › Editar mínimos (semi-manual)…*, Ctrl+E):

- **Dibujar:** elige el tipo y pulsa *Dibujar*. Un singlete es un clic en el
  mínimo. Un doblete, arrastrar de una línea a la otra (δ = punto medio,
  ΔEQ = separación). Un sextete, arrastrar de la línea 1 a la 6 (δ y BHF) y
  luego un clic en una línea interior para el desplazamiento cuadrupolar. Los
  valores que se ven al dibujar son los que recibe la componente.
- **Mover:** cada componente activa enseña tiradores de su color. El rombo
  mueve δ; una línea del doblete cambia ΔEQ con la otra quieta; una línea
  exterior del sextete cambia BHF con la opuesta quieta.
- **Borrar:** el botón **×** junto a cada componente la borra y sube las
  siguientes un puesto (valores, candados, cotas, color y ligaduras). Antes de
  hacerlo dice qué va a cambiar.
- **Añadir mínimo…** añade un mínimo por su velocidad, para cuando un clic no
  es lo bastante preciso.

Vídeo: *Dibujar, mover y borrar componentes* en la
[página de Fitbauer](https://matelec.qfa.uam.es/es/fitbauer/).

## Biblioteca de compuestos propia

Cada componente tiene un botón de biblioteca. *Guardar en la biblioteca…*
guarda su tipo, todos sus parámetros (con los errores del ajuste) y las
condiciones de medida (temperatura, campo aplicado, medio, disolvente,
referencia de δ, notas). Un compuesto puede tener varias entradas, una por
condición, y una entrada puede tener **varios sitios** (guardados desde varias
componentes, con su % de área).

- *Cargar de la biblioteca…* rellena una componente, o todos los sitios a la
  vez.
- *Editar entrada…* (o doble clic) corrige una entrada guardada. El medio puede
  ser sólido, disolución congelada u *otro* (se escribe).
- La identificación de fases busca también en tu biblioteca. Corrige δ por el
  desplazamiento Doppler de segundo orden cuando las temperaturas son
  distintas y penaliza otro medio.
- **Exportar e importar** como fichero para compartirla con colegas. Los
  choques (misma medida, valores distintos) se enseñan para quedarte con los
  tuyos, los otros o ambos, y cada entrada guarda de dónde vino.

## Dejar partes del espectro fuera del ajuste

*Ajuste › Marcar máscara (excluir rangos)*: arrastrar sobre el gráfico excluye
un rango de velocidad (un pico espurio, una zona dañada); el clic derecho lo
quita. Los canales excluidos salen sombreados y no cuentan en el χ²; el
resultado da también el χ² con todos los canales. La máscara funciona en el
ajuste discreto, las distribuciones, el bootstrap, el perfil de verosimilitud,
la detección de mínimos y el ajuste en serie (la misma para toda la serie), se
guarda con la sesión y la CLI la admite con `--mask`.

## Exportar todo de una vez

*Archivo › Exportar todo…* (Ctrl+Mayús+E) escribe de una vez, con un mismo
nombre base, lo que marques: sesión, datos y ajuste, figura PNG, informes
reducido y completo (Markdown y PDF) y la distribución. *Exportar como la
última vez* lo repite con el espectro actual, tras enseñar la lista de ficheros
para confirmarla. Lo mismo vale en la ventana del ajuste en serie.

- Los nombres propuestos llevan siempre las mismas terminaciones en inglés
  (`_session.json`, `_fit.dat`, `_report.pdf`…), sea cual sea el idioma del
  programa.
- Los diálogos de fichero se abren en la carpeta del último fichero abierto o
  guardado.
- **La sesión guarda ahora los resultados del ajuste:** valores con errores,
  covarianza, χ²/AIC/BIC, diagnóstico y, en distribuciones, P(x) y los
  subespectros. Al recargar una sesión, el ajuste aparece como estaba.

## Distribuciones

- **Varios bloques de distribución.** La tabla *Bloques adicionales* añade
  otras distribuciones de la misma variable, cada una con su δ, Γ y malla (y
  número de gaussianas con VBF); δ y Γ se pueden refinar. Caso típico: un
  vidrio con Fe³⁺ y Fe²⁺ en P(ΔEQ), que no comparten δ. Cada bloque tiene su
  subespectro en el gráfico, su P en la ventana de la distribución y su media
  y anchura con errores y su % de área. Vídeo: *Dos distribuciones en un
  espectro* en la [página de Fitbauer](https://matelec.qfa.uam.es/es/fitbauer/).
- **Barrido del δ de arranque.** Con δ libre, antes de refinar se ajusta P con
  21 valores de δ alrededor del del panel y el refinado parte del mejor
  (y también del del panel, quedándose con el menor χ²). Un δ de arranque lejos
  del bueno ya no deja el ajuste en un mínimo falso. Activado por defecto; una
  casilla lo desactiva.
- **VBF y Gaussiana con δ, ΔEQ, Γ o D23 libres:** las gaussianas y esos
  parámetros se ajustan ahora juntos al final, desde varios arranques. Antes
  el resultado podía depender del valor de arranque hasta en su última cifra.
- **Razón de líneas D23 del kernel**, ajustable y refinable (textura), en
  histograma, Gaussiana y VBF.
- **Máxima entropía** con la misma escala de α que Tikhonov y su propia
  L-curve; la elección automática de α se recalibró con un banco de
  distribuciones conocidas.
- La **integración por canal** (*Opciones avanzadas de ajuste*) también
  integra el kernel de la distribución.
- **Histogramas 2D:** α se mide y se elige como en 1D.
- La CLI de distribuciones hace todo lo que hace la ventana: pondera con σ,
  refina los globales, elige α automáticamente, ajusta varios bloques y
  dobletes o singletes nítidos, da errores de la media y la anchura de P, y lee
  espectros sin doblar y CSV de velocidad y cuentas.

## Ajuste

- **El ajuste para cuando el χ² deja de mejorar** (menos de 0,01 en 50
  iteraciones) en vez de arrastrarse miles de iteraciones con un modelo
  degenerado. El diagnóstico lo dice.
- **El parámetro que acaba en su cota se marca en su panel** tras el ajuste
  (borde naranja y ⚠; el globo dice qué cota) hasta que lo cambies.
- **Γ2 y Γ3 son cocientes respecto a Γ1**, no anchuras: su globo da ahora la
  anchura en mm/s, y *Límites de parámetros* los llama cocientes.
- **Una componente nueva empieza con los valores por defecto de su tipo**
  (sextete, doblete o singlete), no con lo que quedara en su panel oculto.
- **Área con su error** en cada componente, en su cabecera y en la salida de
  la CLI. *Vista › Mostrar la intensidad de las componentes como área (mm/s)*
  enseña la profundidad como área.
- **Diez colores por estilo de gráfico** (antes tres en ciclo), comprobados
  para distinguirse también con daltonismo; y un color a elegir por
  componente.
- **Cotas blandas opcionales** (*Opciones avanzadas de ajuste › Búsqueda del
  mínimo*, `--no-soft-bounds`), y ahora se sueltan en cada arranque, no solo
  en el ganador.
- Los ejes de velocidad no uniformes (drive seno, ficheros con su propio eje
  como los `.fld` de Moessfit) se integran correctamente.
- CLI: `--strategy local|explore`, un modo servidor (`--serve`) para muchos
  ajustes sin reiniciar, y se respeta el convenio de intensidades de la
  plantilla.

## Equipos y calibraciones

- **Preguntar equipo y calibración al abrir.** Con algún equipo dado de alta,
  *Cargar*, arrastrar y recientes preguntan con qué equipo y calibración,
  proponen el que reconoce el fichero y enseñan la forma de onda, el plegado y
  el sentido que se aplicarán. Se desactiva en la propia ventana o en
  *Datos › Preguntar equipo y calibración al abrir*.
- **Calibración guiada con α-Fe** (*Datos › Calibración guiada (α-Fe)…*, también
  desde el modo guiado): una pestaña a la izquierda la hace paso a paso.
  Comprueba que el espectro es el sextete del α-Fe, propone una Vmax nominal y
  enseña la cuenta, ajusta el sextete con B = 33.0 T, ΔEQ = 0 e intensidades
  3:2:1 fijos, luego libera intensidades y anchuras, después ajusta Vmax y al
  final guarda la calibración en el equipo reconocido. Cada paso usa los
  paneles de siempre: se ve qué se fija y qué se ajusta.
- *Editar calibración…* (o doble clic) corrige una calibración guardada.
- *Exportar equipos…* / *Importar equipos…* llevan los equipos con sus
  calibraciones a otro ordenador en un `.zip`; *Abrir la carpeta* enseña dónde
  están.
- *Eliminar equipo…* en el gestor de equipos lleva el equipo entero a una
  papelera en vez de borrarlo.
- Una calibración fijada recuerda si el eje estaba invertido, y la
  calibración de un equipo lleva el sentido del equipo: un eje invertido se
  aplica con ella. *Aplicar al espectro actual* aplica también la forma de
  onda, el plegado y el sentido.
- *Abrir con equipo* e *Importar…* muestran la calibración que se usará
  (muestra, fecha de validez, Vmax e IS con errores, notas) y por qué se
  eligió.
- **Quitar calibración** (menú *Datos* y clic derecho en el cuadro de
  fichero) deja el espectro sin calibrar, y las cargas siguientes no la
  recuperan.
- **Datos procesados** (ficheros con eje de velocidad propio): nunca reciben
  la calibración; la etiqueta lo dice, la forma de onda, el plegado y el
  sentido se desactivan, y si se conserva el δ(α-Fe) de la calibración
  anterior, la etiqueta dice de dónde sale.

## Actualizaciones

- Con una versión de prueba (beta) instalada y sin canal elegido, *Buscar
  actualizaciones…* ofrece también la beta siguiente, no solo la final.
- Con una beta más nueva que lo último de tu canal, lo dice en vez de «al
  día»: nunca vuelve atrás, y llegará la próxima versión final.

## Mantente informado

*Ayuda › Lista de anuncios (correo)…* te apunta a
[fitbauer-l@uam.es](https://listas-correo.uam.es/sympa/info/fitbauer-l): unos
pocos correos al año con versiones nuevas, arreglos importantes y vídeos
nuevos.

---

## Qué cambia al actualizar

Los ajustes discretos dan los mismos resultados que en la v6.0.0. Algunos
resultados de **distribuciones** pueden cambiar al reajustarlos:

- **α:** una sesión nueva arranca en log α = 3 (antes 0), y los atajos Fino /
  Medio / Suave valen 1 / 3 / 5. Las sesiones guardadas conservan su α, pero
  puede quedarse corto: repásalo con la L-curve.
- **Máxima entropía:** con el mismo α regulariza mucho menos que antes, así
  que una sesión guardada da una P más detallada. Vuelve a elegir α con la
  L-curve.
- **Nítidos junto a una distribución:** un `int2` sin candado se refina ahora
  (antes se ignoraba). Fíjalo para el comportamiento anterior.
- **Formas paramétricas con globales libres** (Gaussiana, VBF, Binomial,
  Czjzek…) convergen donde antes se paraban; δ, ΔEQ y Γ pueden salir algo
  distintos, y mejor ajustados.
- **CLI de distribuciones:** con los mismos argumentos ahora pondera con σ,
  elige α automáticamente y barre el δ de arranque si δ es libre. `--alpha
  0.01 --unweighted --no-delta-scan` reproduce el comportamiento anterior. El
  resumen JSON tiene claves nuevas.
- El **historial de ajustes** se guarda en forma compacta. Volver a una versión
  anterior con un historial ya compactado no es seguro.

## Arreglos

- Todos los parámetros del panel de distribución tienen globo de ayuda, y el
  clic derecho abre su capítulo de la ayuda (antes, solo D23 y los límites σ).
- CLI de distribuciones: un doblete nítido junto a un histograma con D23
  distinta de 2 se ajustaba con las dos líneas desiguales. Ahora es 1:1 salvo
  que des o refines su propia razón. La ventana no estaba afectada.
- Cargar una sesión ya no depende de cómo estuviera la ventana. Algunos
  ajustes se perdían o se heredaban: σ de Voigt libre, los candados del BHF con
  *Ajustar Vmax*, los nítidos desactivados junto a una distribución, la fuente
  polarizada y los valores fuera del rango de su control.
- *Importar…* ya no se atasca cuando el equipo del espectro anterior no puede
  leer el fichero nuevo: pasa a detección automática y lo dice.
- Borrar la última componente ya no anuncia renumeraciones que no ocurren.
- Cambiar los límites de parámetros en *Vista* ya no quita la cota blanda, así
  que la ventana y la CLI ajustan igual la misma sesión.
- Una cota blanda soltada tras el ajuste ya no cuenta como un arranque más.
- Se ven los errores de un δ o un Γ libres de un bloque adicional de
  distribución.
- La ayuda, los manuales y el diagnóstico aconsejaban mal sobre el punto de
  doblado: con espectros doblados, usa la búsqueda automática y deja *Ajustar
  punto de doblado dentro del ajuste* sin marcar (como viene por defecto).

## Documentación

- Los manuales de usuario (inglés y español) y la ayuda del programa (ocho
  idiomas) describen todas las funciones nuevas.
- Dos vídeos nuevos de la 6.1 en la
  [página de Fitbauer](https://matelec.qfa.uam.es/es/fitbauer/).

---

Batería completa: **1265 tests en verde**. Lista completa de cambios en
[`CHANGELOG.md`](https://github.com/sullymike/Fitbauer/blob/main/CHANGELOG.md).
