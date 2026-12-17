# PyInstaller spec for the LAS-TRX desktop app. Build with:
#   uv run --group freeze pyinstaller packaging/las-trx.spec --noconfirm
import os
import sys
from importlib.metadata import version

from PyInstaller.utils.hooks import copy_metadata

RESOURCES = os.path.join(SPECPATH, "..", "src", "las_trx", "resources")
ICON = os.path.join(RESOURCES, "las-trx.ico")

# las_trx.utils.resource_path looks these up under "resources" in the bundle
datas = [(ICON, "resources"), (os.path.join(RESOURCES, "mainwindow.ui"), "resources")]
# las_trx.__version__ is read from the package metadata at runtime
datas += copy_metadata("las-trx")

a = Analysis(
    [os.path.join(SPECPATH, "las_trx_gui.py")],
    datas=datas,
    excludes=["tkinter", "IPython", "matplotlib"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="LAS-TRX", console=False, upx=False, icon=ICON)
coll = COLLECT(exe, a.binaries, a.datas, name="las-trx", upx=False)

if sys.platform == "darwin":
    app_version = version("las-trx")
    BUNDLE(
        coll,
        name="LAS-TRX.app",
        icon=ICON,  # converted to .icns by Pillow
        bundle_identifier="org.hakai.las-trx",
        version=app_version,
        info_plist={
            "CFBundleShortVersionString": app_version,
            "NSHighResolutionCapable": True,
        },
    )
