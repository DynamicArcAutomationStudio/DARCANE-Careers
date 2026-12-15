"""Where DArcane Careers keeps things.

The program and your data live in separate folders, so installing a new version
never touches your profile, sites list, database or tracker.

  data folder   profile.yaml, sites.xlsx, jobhunt.db, jobs.xlsx, logs/
                default: ~/DarcaneCareers  (Windows: C:\\Users\\<you>\\DarcaneCareers)
                override: set the DARCANE_HOME environment variable
  app folder    the program itself, plus presets and the starter sites list
"""
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
# PyInstaller unpacks bundled files to sys._MEIPASS; from source they sit next to this file.
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", SCRIPT_DIR))


def frozen():
    """True when running as the packaged Windows app rather than from Python source."""
    return bool(getattr(sys, "frozen", False))


def data_dir():
    env = os.environ.get("DARCANE_HOME", "").strip()
    if env:
        return Path(env).expanduser()
    # Older installs kept profile.yaml next to the scripts. Keep working for them.
    if not frozen() and (SCRIPT_DIR / "profile.yaml").exists():
        return SCRIPT_DIR
    return Path.home() / "DarcaneCareers"


def default_profile():
    return data_dir() / "profile.yaml"


def browsers_dir():
    """Where the browser engine (Chromium, about 150 MB) is kept: Playwright's usual folder for this user.
    It sits outside the program folder, so it survives upgrades and is shared with other Playwright tools."""
    if sys.platform.startswith("win"):
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ms-playwright"


def use_shared_browsers():
    """In the packaged app, Playwright looks for the browser engine inside the program folder, while
    'browser-install' downloads it to the usual folder. Point both at the usual folder."""
    if frozen() and not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir())


def setup_app():
    """True in the windowed DarcaneCareersSetup.exe that the Windows installer adds."""
    return frozen() and Path(sys.executable).stem.lower().endswith("setup")


def no_window():
    """subprocess flags that stop a console window flashing up when the windowed Setup starts a command."""
    return {"creationflags": 0x08000000} if sys.platform.startswith("win") else {}  # CREATE_NO_WINDOW


def resource(*parts):
    return RESOURCE_DIR.joinpath(*parts)


def self_command(*args):
    """The command line that starts DArcane Careers itself. Used by the daily schedule and shortcuts."""
    if frozen():
        exe = Path(sys.executable)
        if exe.stem.lower().endswith("setup"):  # the windowed Setup app: run commands with the console app beside it
            exe = exe.with_name("DarcaneCareers" + exe.suffix)
        return [str(exe), *args]
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":  # a console is needed to show progress
        exe = exe.with_name("python.exe")
    return [str(exe), str(SCRIPT_DIR / "jobhunt.py"), *args]
