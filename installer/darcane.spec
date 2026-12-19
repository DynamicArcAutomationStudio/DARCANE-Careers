# PyInstaller build recipe for the packaged DArcane Careers app (used for the Windows installer).
# Build from the repository root:   pyinstaller installer/darcane.spec
import os

from PyInstaller.utils.hooks import collect_data_files

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # noqa: F821 - SPECPATH is set by PyInstaller
APP = os.path.join(ROOT, "app")

a = Analysis(
    [os.path.join(APP, "jobhunt.py")],
    pathex=[APP],
    datas=[
        (os.path.join(APP, "profiles"), "profiles"),
        (os.path.join(APP, "starter"), "starter"),
        (os.path.join(APP, "adecco_regions.json"), "."),  # Adecco country requests; adapters.py reads it from its own folder
        (os.path.join(APP, "assets"), "assets"),  # the badge icon for the Setup window
        (os.path.join(ROOT, "LICENSE"), "."),
        *collect_data_files("playwright"),  # Playwright's driver, needed to download and run the browser engine
    ],
    # modules DArcane Careers imports only when they are needed
    hiddenimports=["setup_wizard", "setup_gui", "sitetool", "scheduler", "browser", "diagnose", "discover", "geo", "ruamel.yaml"],
    # optional extras other packages try to load; DArcane Careers does not need them
    excludes=["sentence_transformers", "torch", "numpy", "pandas", "PIL", "matplotlib", "lxml", "cryptography"],
)
pyz = PYZ(a.pure)
# Two programs share one folder: DarcaneCareers.exe for commands and the daily run (shows a console window),
# and DarcaneCareersSetup.exe, which only opens the Setup window (no console window).
ICON = os.path.join(APP, "assets", "darcane.ico")  # the badge
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DarcaneCareers", console=True, icon=ICON)
setup_exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DarcaneCareersSetup", console=False, icon=ICON)
coll = COLLECT(exe, setup_exe, a.binaries, a.datas, name="DarcaneCareers")
