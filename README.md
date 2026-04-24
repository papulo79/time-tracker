# ⏰ TimeTracker

Aplicación de escritorio para Ubuntu (GNOME) que ayuda a desarrolladores a recordar imputar horas de trabajo. Muestra notificaciones persistentes cada hora en punto, permite anotar qué se hizo en cada franja horaria y genera un resumen al final del día.

## Características

- 🔔 Notificaciones nativas de GNOME persistentes (no se cierran solas)
- 📝 Ventana principal GTK4 con lista de entradas horarias
- 💾 Persistencia local en SQLite3
- ⏱️ Timer systemd para lanzar recordatorios automáticamente
- 🔒 100 % datos locales, sin servidores externos
- ⚙️ Configurable: horario laboral, días de trabajo, intervalo de notificaciones
- 📌 Icono en la bandeja del sistema (system tray) — minimiza al cerrar

## Instalación

```bash
git clone <repo>
cd time-tracker
./install.sh
```

El script `install.sh`:
1. Instala las dependencias del sistema
2. Copia los scripts a `/usr/local/lib/timetracker/`
3. Crea los ejecutables en `/usr/local/bin/`
4. Instala el `.desktop` en el menú de aplicaciones
5. Configura y arranca el timer de systemd

## Uso

### Aplicación principal
```bash
timetracker
```
O búscala en el menú de aplicaciones de GNOME como **TimeTracker**.

### Timer systemd
```bash
# Ver estado del timer
systemctl --user status timetracker.timer

# Ver logs del servicio
journalctl --user -u timetracker.service

# Deshabilitar recordatorios
systemctl --user disable --now timetracker.timer

# Habilitar de nuevo
systemctl --user enable --now timetracker.timer
```

## Configuración

Edita `~/.config/timetracker/config.json` o usa el botón **⚙️ Configuración** en la app:

```json
{
  "interval_minutes": 60,
  "notification_timeout_seconds": 0,
  "sound_enabled": true,
  "workday_start": "08:00",
  "workday_end": "18:00",
  "skip_weekends": true,
  "work_days": ["monday", "tuesday", "wednesday", "thursday", "friday"]
}
```

| Campo | Descripción |
|-------|-------------|
| `interval_minutes` | Cada cuántos minutos salta la notificación (15-240) |
| `workday_start` / `workday_end` | Horario laboral. Fuera de este rango no hay notificaciones |
| `skip_weekends` | Si `true`, sábados y domingos no hay notificaciones |
| `work_days` | Lista de días laborables (en inglés, minúsculas) |
| `minimize_to_tray` | Si `true`, al cerrar la ventana se minimiza a la bandeja en lugar de salir |
| `sound_enabled` | Reproducir sonido junto con la notificación |

## Estructura del proyecto

```
time-tracker/
├── src/
│   ├── db.py                   # Módulo SQLite
│   ├── config.py               # Módulo de configuración JSON
│   ├── timetracker.py          # App GTK4 principal
│   └── timetracker_notify.py   # Script de notificación (systemd)
├── systemd/
│   ├── timetracker.service
│   └── timetracker.timer
├── tests/
│   ├── test_db.py
│   ├── test_config.py
│   └── test_notify.py
├── timetracker.desktop
├── install.sh
├── README.md
├── REQUIREMENTS.md
└── AGENTS.md
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Dependencias

- Python 3.10+
- `python3-gi`
- `gir1.2-gtk-3.0`
- `gir1.2-notify-0.7`
- `gir1.2-ayatanaappindicator3-0.1` (icono en bandeja)
- `libnotify-bin`
- `sqlite3`

> **Nota sobre la bandeja del sistema:** En GNOME moderno necesitas una extensión como **AppIndicator and KStatusNotifierItem Support** o **Tray Icons: Reloaded** para ver el icono. Instálala desde [extensions.gnome.org](https://extensions.gnome.org).

## Licencia

MIT
