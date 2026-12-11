# -*- mode: python ; coding: utf-8 -*-
# Ejecutable de la GUI Qt (PySide6), entrada mossbauer_qt.py.
# Construir con:  pyinstaller Fitbauer.spec
#   - por defecto: carpeta dist/Fitbauer/ (base del instalador de Windows, el
#     AppImage y el .deb); en macOS además dist/Fitbauer.app (base del .dmg).
#   - FITBAUER_ONEFILE=1: un único dist/Fitbauer(.exe) (el .exe portable).
# El icono de macOS se convierte desde el PNG (requiere Pillow).
# Lo usa .github/workflows/build_executables.yml; ver docs/ejecutables.md.

import os
import re
import sys

ONEFILE = os.environ.get('FITBAUER_ONEFILE') == '1'

if sys.platform == 'win32':
    ICON = 'assets/fitbauer_icon.ico'
elif sys.platform == 'darwin':
    ICON = 'assets/fitbauer_icon.png'
else:
    ICON = None

# Leído como texto: el .spec no tiene garantizado el repo en sys.path.
with open('core/constants.py', encoding='utf-8') as fh:
    APP_VERSION = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)', fh.read(), re.M).group(1)


def _datas():
    # Los ficheros de licencia viajan con el ejecutable: la LGPLv3 de Qt/PySide6
    # obliga a entregar su texto junto a los binarios (ver THIRD-PARTY-LICENSES.md).
    items = [
        ('locales', 'locales'),
        ('assets', 'assets'),
        ('licenses', 'licenses'),
        ('LICENSE', '.'),
        ('NOTICE', '.'),
        ('THIRD-PARTY-LICENSES.md', '.'),
    ]
    # Leídos en tiempo de ejecución: «Novedades» (CHANGELOG), la base de fases
    # de referencia (data_sample/reference) y los ejemplos de Archivo → Cargar.
    # _build_info.json: tag y commit exactos (lo escribe el workflow).
    for name in ('README.md', 'CHANGELOG.md', '_build_info.json'):
        if os.path.exists(name):
            items.append((name, '.'))
    if os.path.isdir('data_sample'):
        items.append(('data_sample', 'data_sample'))
    return items


a = Analysis(
    ['mossbauer_qt.py'],
    pathex=[],
    binaries=[],
    datas=_datas(),
    hiddenimports=[
        'core', 'core.constants', 'core.physics', 'core.data_io',
        'core.folding', 'core.fit_engine', 'core.plot_styles', 'core.batch_fit',
        'core.session', 'layout.presets',
        'mossbauer_i18n', 'mossbauer_help', 'mossbauer_distribution',
        'mossbauer_updater',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

_exe_options = dict(
    name='Fitbauer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
              runtime_tmpdir=None, **_exe_options)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **_exe_options)
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name='Fitbauer',
    )

    if sys.platform == 'darwin':
        app = BUNDLE(
            coll,
            name='Fitbauer.app',
            icon=ICON,
            bundle_identifier='es.uam.fitbauer',
            version=APP_VERSION,
            info_plist={
                'NSHighResolutionCapable': True,
                'CFBundleShortVersionString': APP_VERSION,
            },
        )
