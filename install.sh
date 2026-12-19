#!/bin/sh
# Leadwood – installer.
#
# Double-click this file in your file manager and choose "Run" / "Execute",
# or run it in a terminal:  sh install.sh
# It installs two small system packages if they're missing (your desktop asks
# for your password), copies the app into your home folder and adds it to
# your application menu. Running it again updates or repairs the install.
set -e
cd "$(dirname "$0")"

APP_DIR="$HOME/.local/share/leadwood"
DESKTOP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
# The menu entry's and icon's name (the same as DESKTOP_ID in the app).
DESKTOP_ID="io.github.jannielombardsa.Leadwood"
TITLE="Leadwood installer"

# Show a message in a window if we can, and in the terminal as well.
say() {
    echo "$1"
    if command -v kdialog >/dev/null 2>&1; then kdialog --title "$TITLE" --msgbox "$1" 2>/dev/null || true
    elif command -v zenity >/dev/null 2>&1; then zenity --info --title="$TITLE" --text="$1" 2>/dev/null || true
    fi
}
fail() {
    echo "ERROR: $1"
    if command -v kdialog >/dev/null 2>&1; then kdialog --title "$TITLE" --error "$1" 2>/dev/null || true
    elif command -v zenity >/dev/null 2>&1; then zenity --error --title="$TITLE" --text="$1" 2>/dev/null || true
    fi
    exit 1
}
ask() {
    if command -v kdialog >/dev/null 2>&1; then kdialog --title "$TITLE" --yesno "$1" 2>/dev/null
    elif command -v zenity >/dev/null 2>&1; then zenity --question --title="$TITLE" --text="$1" 2>/dev/null
    else return 1
    fi
}

[ -f leadwood/__main__.py ] || fail "Run this from inside the unzipped leadwood folder."
command -v python3 >/dev/null 2>&1 || fail "Python 3 is missing. Install it with your system's software centre first."

# ---- 1. System packages (only if something is missing) ----
NEED=""
python3 -c "import PyQt6.QtWidgets" >/dev/null 2>&1 || NEED="pyqt"
command -v lspci >/dev/null 2>&1 || NEED="$NEED pciutils"
IS_UBUNTU=no
grep -qiE '^(ID|ID_LIKE)=.*ubuntu' /etc/os-release 2>/dev/null && IS_UBUNTU=yes
if [ "$IS_UBUNTU" = yes ] && ! command -v ubuntu-drivers >/dev/null 2>&1; then
    NEED="$NEED ubuntu-drivers"
fi

if [ -n "$NEED" ]; then
    if command -v apt-get >/dev/null 2>&1; then
        PKGS="python3-pyqt6 pciutils"
        [ "$IS_UBUNTU" = yes ] && PKGS="$PKGS ubuntu-drivers-common"
        CMD="apt-get install -y $PKGS"
    elif command -v dnf >/dev/null 2>&1; then
        CMD="dnf install -y python3-pyqt6 pciutils"
    elif command -v pacman >/dev/null 2>&1; then
        CMD="pacman -S --needed --noconfirm python-pyqt6 pciutils"
    else
        fail "Couldn't recognise your package manager. Install PyQt6 for Python 3 and pciutils, then run this again."
    fi
    echo "Installing: $CMD"
    if [ -t 0 ]; then
        sudo sh -c "$CMD" || fail "Installing the required packages failed."
    else
        # Started by double-click: pkexec shows the desktop's password window.
        pkexec sh -c "$CMD" || fail "Installing the required packages failed or was cancelled."
    fi
fi

# ---- 2. The app itself (in your home folder, no password needed) ----
mkdir -p "$APP_DIR" "$DESKTOP_DIR" "$ICON_DIR"
rm -rf "$APP_DIR/leadwood"
cp -r leadwood "$APP_DIR/"
find "$APP_DIR" -name __pycache__ -prune -exec rm -rf {} +
touch "$APP_DIR/.leadwood-install"      # lets the app update itself later
cp leadwood/resources/leadwood.svg "$ICON_DIR/$DESKTOP_ID.svg"
# The app was called GPU Dashboard until 0.5.0. Its old menu entry and
# icon go; the app moves the old settings over when it first starts.
rm -f "$DESKTOP_DIR/gpu-dashboard.desktop" "$ICON_DIR/gpu-dashboard.svg"

cat > "$DESKTOP_DIR/$DESKTOP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Leadwood
GenericName=Graphics card and system monitor
Comment=See your graphics card's and processor's temperature, load and details, and keep the graphics driver up to date
Exec=env PYTHONPATH=$APP_DIR python3 -m leadwood
Icon=$DESKTOP_ID
Terminal=false
Categories=System;Monitor;HardwareSettings;
Keywords=nvidia;amd;intel;radeon;gpu;graphics;driver;mesa;temperature;cpu;processor;ram;memory;system;monitor;gpu dashboard;
StartupWMClass=$DESKTOP_ID
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true

echo "Installed to $APP_DIR"
if ask "Leadwood is installed. You'll find it in your application menu.

Open it now?"; then
    env PYTHONPATH="$APP_DIR" python3 -m leadwood >/dev/null 2>&1 &
elif ! command -v kdialog >/dev/null 2>&1 && ! command -v zenity >/dev/null 2>&1; then
    echo "Done. Search your application menu for: Leadwood"
fi
