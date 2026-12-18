#!/bin/sh
# Removes GPU Dashboard for NVIDIA. Your NVIDIA driver is NOT touched.
rm -rf "$HOME/.local/share/gpu-dashboard"
rm -f "$HOME/.local/share/applications/gpu-dashboard.desktop"
echo "GPU Dashboard removed. (PyQt6 and pciutils were left installed.)"
