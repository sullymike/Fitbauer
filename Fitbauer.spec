# -*- mode: python ; coding: utf-8 -*-
# Ejecutable de la GUI Qt (PySide6), entrada mossbauer_qt.py.
# Construir con:  pyinstaller Fitbauer.spec
# Windows/Linux: carpeta dist/Fitbauer/; macOS: además dist/Fitbauer.app.
# El icono de macOS se convierte desde el PNG (requiere Pillow).

import sys

if sys.platform == 'win32':
    ICON = 'assets/fitbauer_icon.ico'
elif sys.platform == 'darwin':
    ICON = 'assets/fitbauer_icon.png'
else:
    ICON = None


a = Analysis(
    ['mossbauer_qt.py'],
    pathex=[],
    binaries=[],
    # Los ficheros de licencia viajan con el ejecutable: la LGPLv3 de Qt/PySide6
    # obliga a entregar su texto junto a los binarios (ver THIRD-PARTY-LICENSES.md).
    datas=[
        ('locales', 'locales'),
        ('assets', 'assets'),
        ('licenses', 'licenses'),
        ('LICENSE', '.'),
        ('NOTICE', '.'),
        ('THIRD-PARTY-LICENSES.md', '.'),
    ],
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

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Fitbauer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICON,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Fitbauer',
)

if sys.platform == 'darwin':
    import re

    # Leído como texto: el .spec no tiene garantizado el repo en sys.path.
    with open('core/constants.py', encoding='utf-8') as fh:
        APP_VERSION = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)', fh.read(), re.M).group(1)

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
