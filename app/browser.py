"""The browser engine (Chromium, through Playwright) that reads career sites built
entirely in JavaScript. Only sites with Type = playwright need it. About 150 MB, downloaded once.
"""
import os
import sys
from pathlib import Path


def available():
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def installed():
    if not available():
        return False
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:
        return False


def downloaded():
    """Quick check, without starting Playwright: is a Chromium build in Playwright's download folder?"""
    custom = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if custom and custom != "0":
        folder = Path(custom)
    elif sys.platform.startswith("win"):
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ms-playwright"
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Caches" / "ms-playwright"
    else:
        folder = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "ms-playwright"
    return folder.is_dir() and any(folder.glob("chromium*"))


def install():
    """Download Chromium with Playwright's own installer. Works from source and from the packaged app."""
    from playwright.__main__ import main as playwright_main
    saved = sys.argv
    sys.argv = ["playwright", "install", "chromium"]
    try:
        playwright_main()
        return 0
    except SystemExit as e:
        return int(e.code or 0)
    finally:
        sys.argv = saved


def interactive(io):
    io.say("\nBrowser engine for JavaScript-only sites")
    if not available():
        io.say("  Playwright is not installed, so sites with Type = playwright are skipped.\n"
               "  Install it with:  python -m pip install playwright")
        return
    if installed():
        io.say("  Already installed.")
        return
    io.say("  Some career sites only show jobs after JavaScript runs. Reading them needs a\n"
           "  browser engine (about 150 MB, downloaded once by Playwright).")
    if io.yes("  Download it now?", default=True):
        code = install()
        io.say("  Installed." if code == 0 else f"  The download did not finish (code {code}). Try again later.")
