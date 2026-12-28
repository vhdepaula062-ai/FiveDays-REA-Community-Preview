# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
hiddenimports += collect_submodules('uvicorn')
hiddenimports += collect_submodules('starlette')
hiddenimports += collect_submodules('PIL')
hiddenimports += collect_submodules('webview')
hiddenimports += ['tree_sitter','tree_sitter_python','tree_sitter_javascript','tree_sitter_typescript','tree_sitter_rust','tree_sitter_c','tree_sitter_cpp','tree_sitter_c_sharp','tree_sitter_java','tree_sitter_go','tree_sitter_html','tree_sitter_css']
hiddenimports += ['clr','webview.platforms.edgechromium','webview.platforms.winforms']
hiddenimports += ['security_arsenal','arsenal_asvs','pentest_providers','pentest_probes','pentest_engine','agents_opencode','localchat', 'pentest_advanced_probes','psutil']


a = Analysis(
    ['catalog_runner.py'],
    pathex=["vendor-python"],
    binaries=[],
    datas=[('static', 'static'), ('tool-data', 'tool-data'), ('tool-rules', 'tool-rules'), ('THIRD-PARTY-NOTICES.md', '.'), *[(str(x),'vendor-flaui') for x in __import__('pathlib').Path('vendor-flaui').iterdir() if x.suffix.lower()!='.nupkg'], ('catalog-registry.json', '.'), ('fivedays-hydra.ico', '.'), ('approved-models-20261224.json','.')],
    hiddenimports=hiddenimports,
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
    a.binaries,
    a.datas,
    [],
    name='FiveDays REA - R39 P0Day',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon="fivedays-hydra.ico",
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
