#!/bin/sh
# One-time installer for GPU Dashboard for NVIDIA.
# Installs the few system packages it needs and adds it to your application menu.
# Nothing is installed system-wide apart from those packages.
set -e
cd "$(dirname "$0")"

APP_DIR="$HOME/.local/share/gpu-dashboard"
DESKTOP_DIR="$HOME/.local/share/applications"

echo "Installing what GPU Dashboard needs (you may be asked for your password)..."
if command -v apt-get >/dev/null 2>&1; then
    PKGS="python3-pyqt6 pciutils"
    # ubuntu-drivers only exists on Ubuntu and its family
    if grep -qiE '^(ID|ID_LIKE)=.*ubuntu' /etc/os-release; then
        PKGS="$PKGS ubuntu-drivers-common"
    fi
    sudo apt-get install -y $PKGS
elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3-pyqt6 pciutils
elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -S --needed --noconfirm python-pyqt6 pciutils
else
    echo "Couldn't recognise your package manager."
    echo "Install PyQt6 for Python 3 and pciutils yourself, then run this again."
    exit 1
fi

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR" "$DESKTOP_DIR"
cp -r gpu_dashboard "$APP_DIR/"

cat > "$DESKTOP_DIR/gpu-dashboard.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=GPU Dashboard for NVIDIA
Comment=See your NVIDIA card's details and update its driver
Exec=env PYTHONPATH=$APP_DIR python3 -m gpu_dashboard
Icon=preferences-desktop-display
Terminal=false
Categories=System;Settings;HardwareSettings;
Keywords=nvidia;gpu;graphics;driver;
EOF

echo ""
echo "Done. Open your application menu and search for: GPU Dashboard"
