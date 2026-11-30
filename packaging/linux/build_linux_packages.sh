#!/usr/bin/env bash
# AppImage y .deb de Linux a partir de la carpeta de PyInstaller.
#   build_linux_packages.sh <tag> <dist/Fitbauer> <icono.png> <salida>
# Genera <salida>/Fitbauer-<tag>-linux-x86_64.AppImage y
#         <salida>/Fitbauer-<tag>-linux-amd64.deb
# Lo usa build_executables.yml. Necesita dpkg-deb y red para appimagetool.
set -euo pipefail

TAG="$1"; DIST="$(readlink -f "$2")"; ICON="$(readlink -f "$3")"; OUT="$(readlink -f "$4")"
HERE="$(dirname "$(readlink -f "$0")")"
VERSION="${TAG#v}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT"

# ── AppImage ────────────────────────────────────────────────────────────────
APPDIR="$WORK/Fitbauer.AppDir"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -a "$DIST" "$APPDIR/usr/lib/fitbauer"
install -m 755 "$HERE/AppRun" "$APPDIR/AppRun"
install -m 644 "$HERE/fitbauer.desktop" "$APPDIR/fitbauer.desktop"
install -m 644 "$HERE/fitbauer.desktop" "$APPDIR/usr/share/applications/fitbauer.desktop"
install -m 644 "$ICON" "$APPDIR/fitbauer.png"
install -m 644 "$ICON" "$APPDIR/usr/share/icons/hicolor/256x256/apps/fitbauer.png"
ln -s fitbauer.png "$APPDIR/.DirIcon"

TOOL="${APPIMAGETOOL:-$WORK/appimagetool}"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
APPIMAGE_OUT="$OUT/Fitbauer-${TAG}-linux-x86_64.AppImage"
# Sin FUSE en CI: la herramienta se ejecuta extrayéndose.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$APPIMAGE_OUT"
chmod +x "$APPIMAGE_OUT"

# ── .deb ────────────────────────────────────────────────────────────────────
# Versión Debian: los sufijos de prerelease ordenan antes que la final (~).
DEB_VERSION="$(printf '%s' "$VERSION" | sed -E 's/-(alpha|beta|rc|pre|dev)/~\1/')"
PKG="$WORK/deb"
mkdir -p "$PKG/DEBIAN" "$PKG/opt" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/usr/share/icons/hicolor/256x256/apps"
cp -a "$DIST" "$PKG/opt/fitbauer"
# Marca que el actualizador usa para reconocer esta instalación.
echo "deb" > "$PKG/opt/fitbauer/fitbauer-package-deb"
ln -s /opt/fitbauer/Fitbauer "$PKG/usr/bin/fitbauer"
install -m 644 "$HERE/fitbauer.desktop" "$PKG/usr/share/applications/fitbauer.desktop"
install -m 644 "$ICON" "$PKG/usr/share/icons/hicolor/256x256/apps/fitbauer.png"
SIZE_KB="$(du -sk "$PKG/opt" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<CONTROL
Package: fitbauer
Version: ${DEB_VERSION}
Section: science
Priority: optional
Architecture: amd64
Installed-Size: ${SIZE_KB}
Depends: libc6 (>= 2.35), libegl1, libgl1, libfontconfig1, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3
Maintainer: Jorge Sanchez Marcos <noreply@github.com>
Homepage: https://github.com/sullymike/Fitbauer
Description: Mossbauer spectrum fitting and analysis
 Fitbauer loads, folds, simulates and fits Fe-57 Mossbauer spectra
 (discrete components and hyperfine-field distributions).
CONTROL
find "$PKG" -type d -exec chmod 755 {} +
dpkg-deb --root-owner-group --build "$PKG" "$OUT/Fitbauer-${TAG}-linux-amd64.deb"

ls -l "$OUT"
