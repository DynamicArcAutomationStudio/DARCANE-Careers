#!/bin/sh
# Installs or updates DArcane Careers for the current user on macOS or Linux. No sudo needed.
#
#   Needs Python 3.11 or newer.
#   Program:     macOS ~/Library/Application Support/DarcaneCareers   Linux ~/.local/share/darcane-careers
#   Your files:  ~/DarcaneCareers   (never touched by updates or uninstall)
#   Command:     ~/.local/bin/darcane
#   Launchers:   macOS ~/Applications/DArcane Careers (double-click)   Linux: your applications menu
#
# Usage:  sh install.sh [--source DIR_OR_ARCHIVE] [--version vX.Y.Z] [--no-setup]
# Run it again at any time to update to the newest version.
set -eu

REPO="DynamicArcAutomationStudio/DArcane-Careers"
VERSION="latest"
SOURCE=""
RUN_SETUP=1
while [ $# -gt 0 ]; do
    case "$1" in
        --source) SOURCE="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --no-setup) RUN_SETUP=0; shift ;;
        -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1"; exit 2 ;;
    esac
done

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }
fail() { printf '\nDArcane Careers was not installed.\n%s\nThe user guide'"'"'s Troubleshooting section explains the common messages.\n' "$*" >&2; exit 1; }

case "$(uname -s)" in
    Darwin) OS=mac; APP_ROOT="$HOME/Library/Application Support/DarcaneCareers" ;;
    *)      OS=linux; APP_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/darcane-careers" ;;
esac
APP_DIR="$APP_ROOT/app"
VENV="$APP_ROOT/venv"
DATA_DIR="$HOME/DarcaneCareers"
BIN_DIR="$HOME/.local/bin"

# --------------------------------------------------------------------------- 1. Python
step "Checking for Python 3.11 or newer"
PY=""
for cand in python3.15 python3.14 python3.13 python3.12 python3.11 python3; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
        PY="$(command -v "$cand")"; break
    fi
done
if [ -z "$PY" ]; then
    if [ "$OS" = mac ]; then
        fail "Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run this again."
    else
        fail "Python 3.11 or newer was not found. Install it with your package manager (for example: sudo apt install python3 python3-venv) and run this again."
    fi
fi
say "Using $PY ($("$PY" -c 'import platform; print(platform.python_version())'))"

# --------------------------------------------------------------------------- 2. Program files
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fetch() { # url dest
    if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then wget -q "$1" -O "$2"
    else fail "Neither curl nor wget is available to download DArcane Careers."; fi
}
unpack() { # archive -> prints the folder holding app/jobhunt.py
    mkdir -p "$TMP/x"
    case "$1" in
        *.zip) (cd "$TMP/x" && "$PY" -m zipfile -e "$1" .) ;;
        *) tar -xzf "$1" -C "$TMP/x" ;;
    esac
    found="$(find "$TMP/x" -path '*/app/jobhunt.py' | head -n 1)"
    [ -n "$found" ] || fail "The download does not contain DArcane Careers (no app/jobhunt.py inside)."
    dirname "$(dirname "$found")"
}

step "Getting the DArcane Careers program files"
if [ -n "$SOURCE" ]; then
    if [ -d "$SOURCE" ]; then SRC="$(cd "$SOURCE" && pwd)"; else SRC="$(unpack "$(cd "$(dirname "$SOURCE")" && pwd)/$(basename "$SOURCE")")"; fi
elif [ -f "$(dirname "$0")/../app/jobhunt.py" ]; then
    SRC="$(cd "$(dirname "$0")/.." && pwd)"   # running from a downloaded copy
else
    case "$REPO" in __*) fail "This copy of the installer has no GitHub address. Use --source with a downloaded copy." ;; esac
    if [ "$VERSION" = latest ]; then
        TAG="$("$PY" - "$REPO" <<'PYEOF' || true
import json, sys, urllib.request
req = urllib.request.Request(f"https://api.github.com/repos/{sys.argv[1]}/releases/latest", headers={"User-Agent": "darcane-careers-installer"})
try:
    print(json.load(urllib.request.urlopen(req, timeout=20))["tag_name"])
except Exception:
    pass
PYEOF
)"
    else
        TAG="$VERSION"
    fi
    if [ -n "$TAG" ]; then URL="https://github.com/$REPO/archive/refs/tags/$TAG.tar.gz"; say "Newest version: $TAG"
    else URL="https://github.com/$REPO/archive/refs/heads/main.tar.gz"; say "No published release found; using the newest code from the main branch."; fi
    say "Downloading $URL"
    fetch "$URL" "$TMP/darcane-careers.tar.gz" || fail "The download failed. Check your internet connection, or download the code yourself and use --source."
    SRC="$(unpack "$TMP/darcane-careers.tar.gz")"
fi
mkdir -p "$APP_ROOT"
rm -rf "$APP_DIR"
cp -R "$SRC/app" "$APP_DIR"
cp "$SRC/requirements.txt" "$SRC/LICENSE" "$SRC/installer/uninstall.sh" "$APP_ROOT/"
chmod +x "$APP_ROOT/uninstall.sh"
say "Program files are in $APP_DIR"

# --------------------------------------------------------------------------- 3. Libraries
step "Installing the libraries DArcane Careers uses (first time: a minute or two)"
if [ ! -x "$VENV/bin/python" ]; then
    "$PY" -m venv "$VENV" 2>"$TMP/venv.err" || {
        cat "$TMP/venv.err" >&2
        fail "Could not create a Python environment. On Debian or Ubuntu install it with: sudo apt install python3-venv"
    }
fi
"$VENV/bin/python" -m pip install --disable-pip-version-check --upgrade -r "$APP_ROOT/requirements.txt" \
    || fail "Installing the libraries failed. The messages above say why (often no internet or a proxy)."

# --------------------------------------------------------------------------- 4. Command and launchers
step "Adding the darcane command and launchers"
mkdir -p "$BIN_DIR" "$DATA_DIR"
cat > "$BIN_DIR/darcane" <<EOF
#!/bin/sh
exec "$VENV/bin/python" "$APP_DIR/jobhunt.py" "\$@"
EOF
chmod +x "$BIN_DIR/darcane"

# The Setup window uses Tk, which some Pythons leave out. Without it, Setup asks its questions in the terminal.
HAS_TK=0
if "$VENV/bin/python" -c 'import tkinter' 2>/dev/null; then HAS_TK=1
elif [ "$OS" = mac ]; then say "Note: this Python has no Tk, so Setup will use the terminal. For the Setup window: brew install python-tk"
else say "Note: this Python has no Tk, so Setup will use the terminal. For the Setup window: sudo apt install python3-tk (or your system's python3-tkinter package)"
fi

if [ "$OS" = mac ]; then
    LAUNCH="$HOME/Applications/DArcane Careers"
    mkdir -p "$LAUNCH"
    for pair in "DArcane Careers Setup:setup" "DArcane Careers Run now:run"; do
        name="${pair%%:*}"; cmd="${pair#*:}"
        printf '#!/bin/sh\n"%s" --pause %s\n' "$BIN_DIR/darcane" "$cmd" > "$LAUNCH/$name.command"
        chmod +x "$LAUNCH/$name.command"
    done
    ln -sfn "$DATA_DIR" "$LAUNCH/My DArcane Careers files"
    say "Launchers: open the DarcaneCareers folder in your Applications folder (Finder > Go > Home > Applications)."
else
    APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$APPS"
    for pair in "DArcane Careers Setup:setup:Change what DArcane Careers looks for" "DArcane Careers Run now:run:Check all career sites now"; do
        name="${pair%%:*}"; rest="${pair#*:}"; cmd="${rest%%:*}"; desc="${rest#*:}"
        file="$APPS/darcane-careers-$cmd.desktop"
        if [ "$cmd" = setup ] && [ "$HAS_TK" = 1 ]; then   # the Setup window needs no terminal
            printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec="%s" setup\nIcon=%s\nTerminal=false\nCategories=Office;\n' \
                "$name" "$desc" "$BIN_DIR/darcane" "$APP_DIR/assets/darcane.png" > "$file"
        else
            printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec="%s" --pause %s\nIcon=%s\nTerminal=true\nCategories=Office;\n' \
                "$name" "$desc" "$BIN_DIR/darcane" "$cmd" "$APP_DIR/assets/darcane.png" > "$file"
        fi
    done
    say "Launchers: look for 'DArcane Careers Setup' and 'DArcane Careers Run now' in your applications menu."
fi
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) say "Note: $BIN_DIR is not on your PATH, so type the full path: $BIN_DIR/darcane" ;; esac

# --------------------------------------------------------------------------- 5. Done
step "$("$BIN_DIR/darcane" --version) is installed"
say "Your files: $DATA_DIR"
if [ "$RUN_SETUP" = 1 ]; then
    say ""
    say "Starting DArcane Careers Setup..."
    if [ -t 0 ]; then "$BIN_DIR/darcane" setup
    elif [ -r /dev/tty ]; then "$BIN_DIR/darcane" setup </dev/tty   # installer was piped from curl
    else say "Run 'darcane setup' to finish."; fi
fi
