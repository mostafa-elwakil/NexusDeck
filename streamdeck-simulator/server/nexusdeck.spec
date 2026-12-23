# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the NexusDeck companion server.

Builds a standalone executable with the web simulator UI bundled inside:
    cd streamdeck-simulator/server
    pyinstaller streamdeck.spec

Output: dist/NexusDeckCompanion(.exe)
"""
import os
import sys

# SPECPATH (directory containing this spec file) is provided by PyInstaller.
SIMULATOR_DIR = os.path.abspath(os.path.join(SPECPATH, '..'))

block_cipher = None

a = Analysis(
    [os.path.join(SPECPATH, 'server.py')],
    pathex=[SPECPATH],
    binaries=[],
    datas=[
        (os.path.join(SIMULATOR_DIR, 'index.html'), '.'),
        (os.path.join(SIMULATOR_DIR, 'css'), 'css'),
        (os.path.join(SIMULATOR_DIR, 'js'), 'js'),
        (os.path.join(SIMULATOR_DIR, 'presets'), 'presets'),
        (os.path.join(SPECPATH, 'assets'), 'assets'),
    ],
    hiddenimports=[
        'cryptography',
        'cryptography.x509',
        'flask',
        'flask_cors',
        'psutil',
        'requests',
        'obsws_python',
        'websocket',
        # Bluetooth LE tunnel (optional at runtime: a missing stack only
        # disables the BT transport, the WiFi one keeps working).
        'bleak',
        'winrt',
        'winrt.windows.foundation',
        'winrt.windows.devices.bluetooth',
        'winrt.windows.devices.bluetooth.advertisement',
        'winrt.windows.devices.bluetooth.genericattributeprofile',
        'winrt.windows.devices.enumeration',
        'winrt.windows.devices.radios',
        'winrt.windows.storage.streams',
    ] + ([
        # Windows Core Audio volume/mute/output control (pycaw + comtypes).
        # Kept conditional so Linux builds don't try to bundle Windows-only
        # packages.
        'pycaw',
        'pycaw.pycaw',
        'pycaw.constants',
        'comtypes',
        'comtypes.client',
        'comtypes.gen',
        # Native desktop window (pywebview + WebView2 via pythonnet).
        'webview',
        'webview.platforms.winforms',
        'webview.platforms.edgechromium',
        'webview.platforms.win32',
        'pythonnet',
        'clr_loader',
    ] if sys.platform == 'win32' else []),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='NexusDeckCompanion',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    # Windowed (no console window): server logs go to companion.log
    # in the shared per-user state dir. See server.py __main__ redirect.
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(SPECPATH, 'assets', 'nexusdeck.ico'),
    version=os.path.join(SPECPATH, 'version_info.txt'),
)
