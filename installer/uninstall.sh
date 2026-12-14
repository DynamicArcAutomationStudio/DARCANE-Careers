#!/bin/sh
# Removes DArcane Careers that was installed with install.sh. Your files in ~/DarcaneCareers are kept.
set -u
case "$(uname -s)" in
    Darwin) APP_ROOT="$HOME/Library/Application Support/DarcaneCareers" ;;
    *)      APP_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/darcane-careers" ;;
esac
printf 'This removes the DArcane Careers program, its launchers and its daily run.\n'
printf 'Your tracker, sites list and settings in %s are KEPT.\nContinue? (y/n) ' "$HOME/DarcaneCareers"
read -r answer
case "$answer" in y|Y|yes) ;; *) echo "Nothing was removed."; exit 0 ;; esac

if crontab -l >/dev/null 2>&1; then
    crontab -l | grep -v '# darcane-careers$' | crontab -
fi
rm -f "$HOME/.local/bin/darcane"
rm -rf "$HOME/Applications/DArcane Careers"
rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/darcane-careers-setup.desktop" \
      "${XDG_DATA_HOME:-$HOME/.local/share}/applications/darcane-careers-run.desktop"
rm -rf "$APP_ROOT"
echo "DArcane Careers has been removed. Your files are still in $HOME/DarcaneCareers; delete that folder yourself if you no longer need them."
