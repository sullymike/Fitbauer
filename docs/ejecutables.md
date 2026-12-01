# Ejecutables, instaladores y su actualización

Cada release lleva, además del ZIP de código (`release_assets.yml`), paquetes
que incluyen Python y todas las dependencias. Los construye
`.github/workflows/build_executables.yml` con PyInstaller (`Fitbauer.spec`).

## Qué se publica

| Paquete | Base | Tipo de instalación (`mossbauer_updater`) |
|---|---|---|
| `Fitbauer-<tag>-windows-x64-setup.exe` | carpeta de PyInstaller + Inno Setup (`packaging/windows/Fitbauer.iss`) | `windows-setup` |
| `Fitbauer-<tag>-windows-x64.exe` | un solo fichero (`FITBAUER_ONEFILE=1`) | `windows-portable` |
| `Fitbauer-<tag>-linux-x86_64.AppImage` | carpeta + `appimagetool` (`packaging/linux/`) | `linux-appimage` |
| `Fitbauer-<tag>-linux-amd64.deb` | carpeta en `/opt/fitbauer` + `dpkg-deb` | `linux-deb` |
| `Fitbauer-<tag>-macos-arm64.dmg`, `…-macos-x86_64.dmg` | `Fitbauer.app` (BUNDLE del `.spec`) | `macos-app` |

Cada uno con su `<nombre>.sha256`. **Los nombres son un contrato** con
`mossbauer_updater.update_asset_name`: si cambian en el workflow, cambian allí.

Cuándo se construyen: al empujar un tag `v*` (espera a que `release_assets.yml`
cree la release), al publicar una release a mano, o con *Run workflow* indicando
un tag que ya exista. El código es el del tag; el `.spec` y `packaging/` son los
de la rama del workflow, así que también se puede empaquetar una release antigua.

Cada job comprueba lo que construye antes de subirlo: el instalador de Windows se
instala y desinstala en silencio; el AppImage y el `.deb` (instalado con `apt`)
arrancan en Linux; el `.dmg` se monta y la app arranca desde él.

## Cómo se actualiza cada uno

*Ayuda ▸ Buscar actualizaciones* averigua el tipo de instalación
(`install_kind`) y descarga **el paquete equivalente** de la release nueva
(`choose_update_download`), verificando el SHA-256:

- **Código fuente** (`source`): como siempre, `Fitbauer-<tag>.zip` descomprimido
  sobre la carpeta y `pip install -r requirements.txt`.
- **Instalador de Windows** (se reconoce por `unins000.exe` junto al `.exe`): se
  cierra la ventana (con su «¿guardar?») y se lanza el instalador nuevo con
  `/SILENT`; al acabar vuelve a abrir Fitbauer (`[Run]` sin `skipifsilent`).
  Instala por usuario, sin pedir administrador, en
  `%LOCALAPPDATA%\Programs\Fitbauer`. El `AppId` del `.iss` no debe cambiar.
- **`.exe` portable** (PyInstaller descomprime fuera de su carpeta): Windows no
  deja sobrescribir un `.exe` abierto pero sí renombrarlo; el actual pasa a
  `Fitbauer.exe.old`, el nuevo ocupa su sitio y se relanza. El `.old` se borra
  en el siguiente arranque (`cleanup_previous_update`).
- **AppImage** (variable `APPIMAGE`): se sustituye el fichero (`os.replace`) y se
  relanza.
- **`.deb`** (marca `fitbauer-package-deb` en `/opt/fitbauer`): `pkexec apt-get
  install` pide la contraseña en una ventana; si no se puede, se muestra la
  orden `sudo apt install …`.
- **macOS** (`…/Fitbauer.app/Contents/MacOS/Fitbauer`): el `.app` del `.dmg` se
  copia junto al actual (`.Fitbauer-update.app`); un script espera a que
  Fitbauer se cierre, cambia uno por otro y lo abre. Descargado por el propio
  programa no lleva la marca de cuarentena, así que Gatekeeper no vuelve a
  preguntar.
- **Otros** (p. ej. la carpeta en ZIP que se publicó para la v5.3.0, o un Mac
  sin `.dmg` de su arquitectura): se abre la página de la release.

Al relanzar se limpia el entorno que dejan PyInstaller (`LD_LIBRARY_PATH`,
`PYINSTALLER_RESET_ENVIRONMENT=1`) y el AppImage (`relaunch_environment`).

## Pendiente

- **Firma de código.** Sin certificado, Windows SmartScreen pide confirmar
  («Más información ▸ Ejecutar de todas formas») y macOS pide abrir la primera
  vez con clic derecho ▸ Abrir. Con un certificado de Windows y una cuenta de
  Apple Developer, la firma y la notarización se añaden al workflow como
  secretos.
- **Linux ARM** no se construye.

## Construir en local

```bash
pip install -r requirements.txt pyinstaller pillow
pyinstaller --noconfirm Fitbauer.spec                    # dist/Fitbauer/ (y .app en macOS)
FITBAUER_ONEFILE=1 pyinstaller --noconfirm Fitbauer.spec # dist/Fitbauer(.exe)
bash packaging/linux/build_linux_packages.sh v0.0.0 dist/Fitbauer assets/fitbauer_icon.png out
```
