# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, copy_metadata

datas = [
    ("autoplc_mcp/data", "autoplc_mcp/data"),
    (
        "autoplc_mcp/models/bge-small-en-v1.5",
        "autoplc_mcp/models/bge-small-en-v1.5",
    ),
]
binaries = []
hiddenimports = [
    "autoplc_mcp.server",
    "autoplc_mcp.service",
    "autoplc_mcp.config",
    "autoplc_mcp.models",
    "autoplc_mcp.retrieval",
    "autoplc_mcp.recommendation",
    "autoplc_mcp.api_data",
    "autoplc_mcp.llm",
]

datas += copy_metadata("fastmcp-slim")
datas += copy_metadata("mcp")
datas += copy_metadata("mcp-types")
datas += copy_metadata("certifi")
datas += copy_metadata("openai")

for package in ("certifi", "jieba", "rank_bm25", "numpy"):
    tmp_ret = collect_all(package)
    datas += tmp_ret[0]
    binaries += tmp_ret[1]
    hiddenimports += tmp_ret[2]

a = Analysis(
    [r"D:\fast-agent-main\fast-agent-main1111\fast-agent-main\autoplc_mcp\autoplc_mcp_entry.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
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
    [],
    exclude_binaries=True,
    name="autoplc-mcp",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="autoplc-mcp",
)
