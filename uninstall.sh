#!/bin/sh
# Removes GPU Dashboard. Your graphics drivers and system packages are NOT touched.
WIDGET=io.github.jannielombardsa.gpudashboard
if command -v kpackagetool6 >/dev/null 2>&1; then
    # Take the panel widget off every panel, then uninstall it.
    dbus-send --session --type=method_call --dest=org.kde.plasmashell /PlasmaShell \
        org.kde.PlasmaShell.evaluateScript "string:panels().forEach(function (p) { p.widgets().forEach(function (w) { if (w.type == '$WIDGET') { w.remove(); } }); });" \
        >/dev/null 2>&1 || true
    kpackagetool6 -t Plasma/Applet -r "$WIDGET" >/dev/null 2>&1 || true
fi
rm -rf "$HOME/.local/share/gpu-dashboard"
rm -f "$HOME/.local/share/applications/gpu-dashboard.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/gpu-dashboard.svg"
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/gpu-dashboard.desktop"
MSG="GPU Dashboard has been removed. (PyQt6 and pciutils were left installed. Your settings stay in ~/.config/gpu-dashboard; delete that folder too if you want.)"
echo "$MSG"
command -v kdialog >/dev/null 2>&1 && kdialog --title "GPU Dashboard" --msgbox "$MSG" 2>/dev/null || true
