# Instalación

Desde la v6.0.0 Fitbauer se instala como cualquier programa de escritorio, sin
Python. Si prefieres ejecutarlo desde el código, sigue la segunda parte.

*English: [INSTALL_EN.md](INSTALL_EN.md).*

## Paquetes listos para usar (recomendado)

Descarga el fichero de tu sistema de la lista **Assets** de la
[última versión](https://github.com/sullymike/Fitbauer/releases/latest):

| Sistema | Fichero | Qué es |
|---|---|---|
| **Windows** | `Fitbauer-<versión>-windows-x64-setup.exe` | Instalador: entrada en el menú Inicio y desinstalador, **sin permisos de administrador** |
| | `Fitbauer-<versión>-windows-x64.exe` | Portable: un solo fichero, doble clic para abrirlo |
| **Linux** | `Fitbauer-<versión>-linux-x86_64.AppImage` | Un solo fichero: `chmod +x` y ejecutarlo |
| | `Fitbauer-<versión>-linux-amd64.deb` | Paquete Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-<versión>-macos-arm64.dmg` | Apple Silicon (M1 y posteriores) |
| | `Fitbauer-<versión>-macos-x86_64.dmg` | Mac con Intel |
| **Código** | `Fitbauer-<versión>.zip` | Código Python (ver más abajo) |

Junto a cada paquete hay un `.sha256` para comprobarlo.

- **Paquetes sin firmar.** Todavía no llevan firma de código: la primera vez,
  Windows SmartScreen pide *Más información › Ejecutar de todas formas*, y macOS,
  clic derecho › *Abrir*.
- **Actualizar.** *Ayuda › Buscar actualizaciones…* reconoce cómo se instaló
  Fitbauer, descarga el paquete que corresponde y reinicia el programa.
- **Desde la v5.3.0 o anteriores:** instala una vez un paquete de la release;
  después las actualizaciones son automáticas.

---

# Instalación desde código Python

Hace falta Python 3.11 o posterior.

## Linux

```bash
python3 install.py
./fitbauer
```

Si `python3` no existe, instala Python 3 con el gestor de paquetes de tu distribución.

## Windows

1. Instalar Python 3 desde https://www.python.org/downloads/.
2. Durante la instalación, marcar **Add Python to PATH**.
3. Descargar el ZIP de la release o del repositorio y descomprimirlo.
4. Abrir una terminal dentro de la carpeta descomprimida.
5. Ejecutar:

```bat
py install.py
fitbauer.bat
```

Si `py` no funciona, probar:

```bat
python install.py
fitbauer.bat
```

## Instalación manual (cualquier sistema)

```bash
git clone https://github.com/sullymike/Fitbauer.git
cd Fitbauer
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python fitbauer.py
```

## Qué hace `install.py`

- Crea un entorno virtual local `.venv`.
- Instala dependencias desde `requirements.txt`.
- Crea lanzadores:
  - Linux/macOS: `fitbauer`
  - Windows: `fitbauer.bat`
- **Registra Fitbauer en los menús de aplicaciones del sistema** (por-usuario, sin
  permisos de administrador), para poder abrirlo desde el menú con su icono:
  - Linux: fichero `~/.local/share/applications/fitbauer.desktop` (categoría
    *Education*, + icono en `hicolor`).
  - Windows: acceso directo en una carpeta *Fitbauer* del menú Inicio
    (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Fitbauer\Fitbauer.lnk`).

### Opciones

```bash
python install.py               # instalación completa + registro en menús
python install.py --menu-only   # solo registra la app en los menús
python install.py --no-menu     # instala sin tocar los menús
python install.py --uninstall   # elimina la entrada de menú
```

## Actualizar (instalación desde código)

*Ayuda › Buscar actualizaciones…* también funciona aquí. A mano: descarga una nueva release, descomprímela y ejecuta otra vez:

```bash
python3 install.py
```

El instalador reutiliza `.venv` si ya existe y actualiza las dependencias.
