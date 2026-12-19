#!/bin/sh
# Removes GPU Dashboard. Your graphics drivers and system packages are NOT touched.
WIDGET=io.github.jannielombardsa.gpudashboard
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
    SETUP="$HOME/.local/share/gpu-dashboard/gpu_dashboard/resources/power/power-setup"
    [ -x "$SETUP" ] || SETUP="$(dirname "$0")/gpu_dashboard/resources/power/power-setup"
    pkexec "$SETUP" remove || echo "The power reader was left in place (password not given)."
fi
rm -rf "$HOME/.local/share/gpu-dashboard"
rm -f "$HOME/.local/share/applications/gpu-dashboard.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/gpu-dashboard.svg"
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/gpu-dashboard.desktop"
MSG="GPU Dashboard has been removed. (PyQt6 and pciutils were left installed. Your settings stay in ~/.config/gpu-dashboard; delete that folder too if you want.)"
echo "$MSG"
command -v kdialog >/dev/null 2>&1 && kdialog --title "GPU Dashboard" --msgbox "$MSG" 2>/dev/null || true
