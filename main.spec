# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None

# Collect dynamic dependencies for Playwright and pywinauto
playwright_datas, playwright_binaries, playwright_hidden = collect_all('playwright')
pywinauto_datas, pywinauto_binaries, pywinauto_hidden = collect_all('pywinauto')

automation_subs = collect_submodules('automation') + collect_submodules('app.automation')
database_subs = collect_submodules('database') + collect_submodules('app.database')
services_subs = collect_submodules('services') + collect_submodules('app.services')

hidden_imports = list(set([
    'config',
    'openpyxl',
    'pdfplumber',
    'pandas',
    'dotenv',
    'sqlite3',
    'asyncio',
    'logging',
    'logging.handlers',
    'typing',
    'datetime',
    'psutil',
    'win32gui',
    'win32con',
    'win32process',
    'win32api',
    'comtypes',
    'comtypes.stream',
    'pywinauto',
    'pywinauto.controls.uiawrapper',
    'pywinauto.controls.uia_controls',
    'email',
    'email.message',
    'email.mime',
    'email.mime.text',
    'email.mime.multipart',
    'email.mime.base',
    'email.mime.application',
    'smtplib',
    'mimetypes',
    'app',
    'app.main',
    'app.automation',
    'app.database',
    'app.services',
    'app.services.dashboard_service',
    'app.services.email_service',
    'app.services.violation_detector',
    'app.services.ignore_filter',
] + playwright_hidden + pywinauto_hidden + automation_subs + database_subs + services_subs))

datas = [
    ('config.py', '.'),
    ('app', 'app'),
] + playwright_datas + pywinauto_datas

binaries = playwright_binaries + pywinauto_binaries

a = Analysis(
    ['main.py'],
    pathex=['.', 'app'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'torch', 'torchvision', 'torchaudio',
        'tensorflow', 'tensorboard', 'keras', 'tf2onnx',
        'jax', 'jaxlib',
        'scipy', 'matplotlib', 'seaborn', 'bokeh',
        'numba', 'sklearn', 'scikit-learn', 'statsmodels',
        'botocore', 'boto3',
        'docutils', 'sphinx', 'pygments',
        'PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'tkinter',
        'IPython', 'notebook', 'jupyter', 'ipykernel',
        'dask', 'xarray', 'h5py', 'sympy', 'pytest',
        'tornado', 'twisted', 'cython', 'pylint', 'mypy',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='main',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='main',
)
