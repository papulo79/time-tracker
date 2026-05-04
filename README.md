# ⏰ TimeTracker

Aplicación de escritorio para Ubuntu (GNOME) que ayuda a desarrolladores a recordar imputar horas de trabajo. Muestra notificaciones persistentes cada hora en punto, permite anotar qué se hizo en cada franja horaria y genera un resumen al final del día para copiar a herramientas de time tracking (Jira, Redmine, YouTrack, etc.).

## Características

- 🔔 Notificaciones nativas de GNOME persistentes (no se cierran solas)
- 📝 Ventana principal GTK3 con lista de entradas horarias
- 🏷️ **Sistema de anotaciones**: múltiples tareas por franja horaria con timestamps automáticos
- 🔗 **Integración con YouTrack**: busca tickets, vincula entradas y exporta work items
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

## Funcionalidades

### Sistema de Anotaciones

Cada franja horaria puede contener múltiples anotaciones, permitiendo registrar varias tareas dentro del mismo intervalo:

- **Añadir anotación**: Pulsa el botón ➕ junto a cualquier entrada horaria
- **Timestamps automáticos**: Cada línea de la anotación se marca automáticamente con la hora actual `[HH:MM]`
- **Vincular con YouTrack**: Al crear o editar una anotación, puedes buscar y vincular un ticket de YouTrack

### Integración con YouTrack

TimeTracker se integra con [YouTrack](https://www.jetbrains.com/youtrack/) para facilitar la imputación de horas:

#### Configuración

1. Abre **Configuración** (⚙️) en la app
2. Rellena los campos:
   - **YouTrack URL**: La URL de tu instancia (ej: `https://mi-empresa.youtrack.cloud`)
   - **YouTrack Token**: Un [token de acceso permanente](https://www.jetbrains.com/help/youtrack/standalone/Manage-Permanent-Token.html) de YouTrack
3. Guarda la configuración

#### Funcionalidades

- **Buscar tickets**: Busca tus tickets abiertos o realiza búsquedas globales por ID, proyecto o descripción
- **Vincular entradas**: Asocia una anotación o entrada completa a un ticket específico
- **Exportar work items**: Al marcar una entrada como imputada, TimeTracker puede enviar automáticamente el tiempo a YouTrack como un work item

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
  "work_days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
  "minimize_to_tray": true,
  "youtrack_url": "",
  "youtrack_token": ""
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
| `youtrack_url` | URL base de tu instancia YouTrack |
| `youtrack_token` | Token de acceso permanente de YouTrack |

## Estructura del proyecto

```
time-tracker/
├── src/
│   ├── db.py                   # Módulo SQLite (entradas y anotaciones)
│   ├── config.py               # Módulo de configuración JSON
│   ├── timetracker.py          # App GTK3 principal
│   ├── timetracker_notify.py   # Script de notificación (systemd)
│   └── youtrack_client.py      # Cliente REST API de YouTrack
├── systemd/
│   ├── timetracker.service
│   └── timetracker.timer
├── tests/
│   ├── test_db.py              # Tests de base de datos
│   ├── test_config.py          # Tests de configuración
│   ├── test_notify.py          # Tests de lógica de notificación
│   └── test_youtrack_client.py # Tests del cliente YouTrack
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
