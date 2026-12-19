#!/bin/sh
# Removes Leadwood. Your graphics drivers and system packages are NOT touched.
# The panel widget kept its ID from when the app was called GPU Dashboard.
WIDGET=io.github.jannielombardsa.gpudashboard
DESKTOP_ID=io.github.jannielombardsa.Leadwood
if command -v kpackagetool6 >/dev/null 2>&1; then
    # Take the panel widget off every panel, then uninstall it.
    dbus-send --session --print-reply --dest=org.kde.plasmashell /PlasmaShell \
        org.kde.PlasmaShell.evaluateScript "string:panels().forEach(function (p) { p.widgets().forEach(function (w) { if (w.type == '$WIDGET') { w.remove(); } }); });" \
        >/dev/null 2>&1 || true
    kpackagetool6 -t Plasma/Applet -r "$WIDGET" >/dev/null 2>&1 || true
fi
# The processor power reader is the only part installed outside your home
# folder (it runs as root). If it was set up, remove it and its permission
# first; your desktop asks for your password.
if [ -e /usr/local/libexec/jannielombardsa/power-reader ]; then
    SETUP="$HOME/.local/share/leadwood/leadwood/resources/power/power-setup"
    [ -x "$SETUP" ] || SETUP="$(dirname "$0")/leadwood/resources/power/power-setup"
    pkexec "$SETUP" remove || echo "The power reader was left in place (password not given)."
fi
# The app's files, under its current name and its old name (GPU Dashboard).
for NAME in leadwood gpu-dashboard; do
    rm -rf "$HOME/.local/share/$NAME"
done
for ENTRY in "$DESKTOP_ID" gpu-dashboard; do
    rm -f "$HOME/.local/share/applications/$ENTRY.desktop"
    rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/$ENTRY.svg"
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$ENTRY.desktop"
done
MSG="Leadwood has been removed. (PyQt6 and pciutils were left installed. Your settings stay in ~/.config/leadwood; delete that folder too if you want.)"
echo "$MSG"
command -v kdialog >/dev/null 2>&1 && kdialog --title "Leadwood" --msgbox "$MSG" 2>/dev/null || true
