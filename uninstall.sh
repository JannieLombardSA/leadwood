#!/bin/sh
# Removes GPU Dashboard for NVIDIA. Your NVIDIA driver and settings are NOT touched.
rm -rf "$HOME/.local/share/gpu-dashboard"
rm -f "$HOME/.local/share/applications/gpu-dashboard.desktop"
rm -f "$HOME/.local/share/icons/hicolor/scalable/apps/gpu-dashboard.svg"
MSG="GPU Dashboard has been removed. (PyQt6 and pciutils were left installed.)"
echo "$MSG"
command -v kdialog >/dev/null 2>&1 && kdialog --title "GPU Dashboard" --msgbox "$MSG" 2>/dev/null || true
