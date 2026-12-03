# Installation

Since v6.0.0 Fitbauer installs like any other desktop application, without
Python. If you prefer to run it from source, see the second part.

*Español: [INSTALL.md](INSTALL.md).*

## Ready-to-use packages (recommended)

Download the file for your system from the **Assets** list of the
[latest release](https://github.com/sullymike/Fitbauer/releases/latest):

| System | File | What it is |
|---|---|---|
| **Windows** | `Fitbauer-<version>-windows-x64-setup.exe` | Installer: Start-menu entry and uninstaller, **no admin rights needed** |
| | `Fitbauer-<version>-windows-x64.exe` | Portable: a single file, double-click to run |
| **Linux** | `Fitbauer-<version>-linux-x86_64.AppImage` | A single file: `chmod +x` it and run it |
| | `Fitbauer-<version>-linux-amd64.deb` | Package for Debian/Ubuntu: `sudo apt install ./Fitbauer-…deb` |
| **macOS** | `Fitbauer-<version>-macos-arm64.dmg` | Apple Silicon (M1 and later) |
| | `Fitbauer-<version>-macos-x86_64.dmg` | Intel Macs |
| **Source** | `Fitbauer-<version>.zip` | Python source (see below) |

Each package has a `.sha256` checksum next to it.

- **Unsigned packages.** They are not code-signed yet: on first run, Windows
  SmartScreen needs *More info › Run anyway*, and macOS needs right-click ›
  *Open*.
- **Updating.** *Help › Check for updates…* recognises how Fitbauer was
  installed, downloads the matching package and restarts the program.
- **Coming from v5.3.0 or older:** install a package from the release once;
  after that, updates are automatic.

---

# Installation from Python source

Python 3.11 or newer is required.

## Linux

```bash
python3 install.py
./fitbauer
```

If `python3` does not exist, install Python 3 with your distribution's package manager.

## Windows

1. Install Python 3 from https://www.python.org/downloads/.
2. During installation, tick **Add Python to PATH**.
3. Download the release ZIP (or the repository) and unzip it.
4. Open a terminal inside the unzipped folder.
5. Run:

```bat
py install.py
fitbauer.bat
```

If `py` does not work, try:

```bat
python install.py
fitbauer.bat
```

## Manual install (any system)

```bash
git clone https://github.com/sullymike/Fitbauer.git
cd Fitbauer
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python fitbauer.py
```

## What `install.py` does

- Creates a local virtual environment `.venv`.
- Installs the dependencies from `requirements.txt`.
- Creates launchers:
  - Linux/macOS: `fitbauer`
  - Windows: `fitbauer.bat`
- **Registers Fitbauer in the system application menus** (per user, no
  administrator rights), so it can be opened from the menu with its icon:
  - Linux: `~/.local/share/applications/fitbauer.desktop` (*Education*
    category, plus the icon under `hicolor`).
  - Windows: a shortcut in a *Fitbauer* Start Menu folder
    (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Fitbauer\Fitbauer.lnk`).

### Options

```bash
python install.py               # full install + register in the menus
python install.py --menu-only   # only register the app in the menus
python install.py --no-menu     # install without touching the menus
python install.py --uninstall   # remove the menu entry
```

## Updating (source install)

*Help › Check for updates…* works here too. By hand: download a new release,
unzip it and run again:

```bash
python3 install.py
```

The installer reuses `.venv` if it exists and updates the dependencies.

## Troubleshooting

If the program does not start from source, check that the virtual environment
is active and the dependencies are installed:

```bash
source .venv/bin/activate
pip install -r requirements.txt
python fitbauer.py
```

If PDF report generation fails, the Markdown report is still saved; PDF export
may need optional rendering libraries depending on the system.
