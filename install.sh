#!/bin/bash
set -e

echo "=== TimeTracker Installer ==="

# 1. Dependencies
echo "[1/7] Instalando dependencias del sistema..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3-gi gir1.2-gtk-3.0 gir1.2-notify-0.7 gir1.2-ayatanaappindicator3-0.1 libnotify-bin sqlite3

# 2. Copy scripts
INSTALL_DIR="/usr/local/lib/timetracker"
echo "[2/7] Copiando scripts a $INSTALL_DIR..."
sudo mkdir -p "$INSTALL_DIR"
sudo cp src/*.py "$INSTALL_DIR/"
sudo chmod +x "$INSTALL_DIR/timetracker.py"
sudo chmod +x "$INSTALL_DIR/timetracker_notify.py"

# 3. Symlinks
echo "[3/7] Creando symlinks..."
sudo ln -sf "$INSTALL_DIR/timetracker.py" /usr/local/bin/timetracker
sudo ln -sf "$INSTALL_DIR/timetracker_notify.py" /usr/local/bin/timetracker-notify

# 4. Desktop entry
echo "[4/7] Instalando desktop entry..."
sudo cp timetracker.desktop /usr/share/applications/

# 5. Systemd user units
echo "[5/7] Instalando systemd user units..."
mkdir -p ~/.config/systemd/user/
cp systemd/timetracker.service ~/.config/systemd/user/
cp systemd/timetracker.timer ~/.config/systemd/user/

# 6. Enable timer
echo "[6/7] Habilitando timer..."
systemctl --user daemon-reload
systemctl --user enable --now timetracker.timer

# 7. Initialize DB
echo "[7/7] Inicializando base de datos..."
python3 -c "
import sys
sys.path.insert(0, '$INSTALL_DIR')
from db import Database
Database()
"

echo ""
echo "✅ TimeTracker instalado correctamente."
echo "   - App: timetracker"
echo "   - Timer: systemctl --user status timetracker.timer"
