# TimeTracker — Guía para Agentes de Código

> **Estado del proyecto:** Implementación completa.  
> **Última actualización:** 2026-04-23  
> **Idioma principal:** Español (documentación y UI). Código en inglés con type hints opcionales.

---

## 1. Visión General

TimeTracker es una aplicación de escritorio para Ubuntu (GNOME) que ayuda a desarrolladores de software a recordar imputar horas de trabajo. Funciona mediante notificaciones persistentes cada hora en punto, permitiendo anotar qué se hizo en cada franja horaria y generando un resumen al final del día para copiar a herramientas de time tracking (Jira, Redmine, etc.).

**Características clave:**
- Notificaciones nativas de GNOME persistentes (no se cierran solas).
- Ventana principal en GTK4 con lista de entradas horarias.
- Persistencia local en SQLite3.
- Timer systemd para lanzar recordatorios.
- Sin servidores externos, 100 % datos locales.
- Configuración editable vía UI: horario laboral, días de trabajo, intervalo de notificaciones.

---

## 2. Stack Tecnológico

| Capa | Tecnología |
|------|-----------|
| Lenguaje | Python 3.10+ |
| GUI | GTK3 (`gi.repository.Gtk`, `Gdk`) |
| Notificaciones | libnotify (`gi.repository.Notify`) |
| Base de datos | SQLite3 (stdlib) |
| Sistema objetivo | Ubuntu 22.04+ con GNOME |
| Integración systemd | Timer y servicio de usuario |

**Dependencias del sistema (a instalar vía `apt`):**
```
python3-gi gir1.2-gtk-3.0 gir1.2-notify-0.7 libnotify-bin sqlite3 gir1.2-appindicator3-0.1
```

---

## 3. Estructura de Archivos

```
time-tracker/
├── src/
│   ├── db.py                   # Módulo SQLite (Database, Entry)
│   ├── config.py               # Configuración JSON (Config, load_config, save_config)
│   ├── timetracker.py          # App GTK4 principal
│   └── timetracker_notify.py   # Script de notificación (llamado por systemd)
├── systemd/
│   ├── timetracker.service     # Servicio systemd user
│   └── timetracker.timer       # Timer cada hora en punto
├── tests/
│   ├── test_db.py              # Tests de base de datos
│   ├── test_config.py          # Tests de configuración
│   └── test_notify.py          # Tests de lógica de notificación
├── timetracker.desktop         # Desktop entry para menú de apps
├── install.sh                  # Script de instalación automática
├── README.md                   # Documentación de usuario
├── REQUIREMENTS.md             # Especificación funcional completa
└── AGENTS.md                   # Este archivo
```

---

## 4. Arquitectura y Organización del Código

### 4.1 Módulos principales

| Archivo | Responsabilidad |
|---------|----------------|
| `src/db.py` | Abstracción de SQLite3: CRUD de entradas, índices, transacciones. |
| `src/config.py` | Carga/guardado de `~/.config/timetracker/config.json`. Dataclass `Config` con validación por defecto. |
| `src/timetracker.py` | Aplicación GTK4 completa: ventana principal, diálogos, lista de entradas, configuración. |
| `src/timetracker_notify.py` | Script standalone invocado por systemd. Calcula intervalo anterior, crea entrada vacía en BBDD si no existe, y muestra notificación persistente con acción "Anotar ahora". |

### 4.2 Base de datos (SQLite3)

**Ubicación:** `~/.config/timetracker/entries.db`

**Esquema:**
```sql
CREATE TABLE entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,           -- YYYY-MM-DD
    hour_start TEXT NOT NULL,     -- HH:MM
    hour_end TEXT NOT NULL,       -- HH:MM
    note TEXT,                    -- Descripción libre
    imputed INTEGER DEFAULT 0,    -- 0=no, 1=sí
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_entries_date_hours ON entries(date, hour_start, hour_end);
```

### 4.3 Configuración (JSON)

**Ubicación:** `~/.config/timetracker/config.json`

```json
{
  "interval_minutes": 60,
  "notification_timeout_seconds": 0,
  "sound_enabled": true,
  "workday_start": "08:00",
  "workday_end": "18:00",
  "skip_weekends": true,
  "work_days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
  "minimize_to_tray": true
}
```

- `interval_minutes`: Cada cuántos minutos salta la notificación (15-240, pasos de 15).
- `workday_start` / `workday_end`: Horario laboral. Fuera de ese rango NO se muestran notificaciones.
- `skip_weekends`: Si `true`, sábados y domingos no hay notificaciones (legacy, `work_days` tiene prioridad).
- `work_days`: Lista de días laborables en inglés minúsculas. Permite cualquier combinación (ej. solo lunes, miércoles y viernes).
- `sound_enabled`: Reproducir sonido junto con la notificación.
- `minimize_to_tray`: Si `true`, al pulsar la X la ventana se minimiza al icono de la bandeja en lugar de cerrar la app.

---

## 5. Flujo de Funcionamiento

1. **Timer systemd** (`timetracker.timer`) se dispara cada hora en punto (`OnCalendar=*:00`).
2. El timer activa el **servicio** (`timetracker.service`), que ejecuta `timetracker-notify.py`.
3. El script de notificación:
   - Lee la configuración JSON.
   - Comprueba si el día actual está en `work_days` y si la hora está dentro de `workday_start`–`workday_end`.
   - Calcula el intervalo anterior (ej: si son las 14:00, el intervalo es 13:00–14:00).
   - Crea una entrada vacía en SQLite si no existe.
   - Muestra notificación persistente con botón "Anotar ahora".
4. Si el usuario pulsa "Anotar ahora", se abre `timetracker.py` (ventana principal).
5. En la ventana principal el usuario puede:
   - Ver y editar entradas del día.
   - Marcar entradas como imputadas.
   - Añadir entradas manualmente.
   - Copiar resumen del día al portapapeles.
   - Abrir diálogo de configuración (horario, días laborables, intervalo, sonido).

---

## 6. Convenciones de Desarrollo

### 6.1 Estilo de código
- Python 3 type hints **opcionales pero recomendadas**.
- GTK4 signals conectados vía `connect()`.
- Manejo de errores **silencioso**: la app no debe crashear por errores de BBDD; loggear a `stderr`.
- Código en inglés, UI y documentación en español.

### 6.2 Guardado automático
- El campo de texto en cada fila tiene un signal `changed` con debounce de ~500 ms (`Debouncer` en `timetracker.py`).
- Al cambiar, ejecuta `UPDATE entries SET note=? WHERE id=?`.
- Sin botón "Guardar" explícito para el texto (solo para el estado imputado / diálogo modal).

### 6.3 Notificaciones persistentes
- `n.set_timeout(0)` para que NO se cierren solas.
- Urgencia `CRITICAL` para visibilidad.
- Icono del sistema: `"appointment-soon"`.

---

## 7. Instalación y Despliegue

El script `install.sh` realiza:

1. Instalar dependencias del sistema.
2. Crear `/usr/local/lib/timetracker/` y copiar scripts.
3. Crear symlinks en `/usr/local/bin/timetracker` y `/usr/local/bin/timetracker-notify`.
4. Copiar `.desktop` a `/usr/share/applications/`.
5. Copiar systemd user units a `~/.config/systemd/user/`.
6. Habilitar y arrancar el timer: `systemctl --user enable --now timetracker.timer`.
7. Inicializar BBDD SQLite en `~/.config/timetracker/entries.db`.

---

## 8. Testing

### Suite automatizada
```bash
python3 -m unittest discover -s tests -v
```

Archivos de test:
- `tests/test_db.py` — CRUD, ordenamiento, get_or_create.
- `tests/test_config.py` — Defaults, carga/guardado, roundtrip dict.
- `tests/test_notify.py` — Cálculo de intervalos, lógica de `should_notify` (horario, días laborables, fines de semana).

### Testing manual
1. Instalar en Ubuntu limpio.
2. Esperar a la siguiente hora en punto → verificar notificación.
3. Ignorar notificación → verificar que se crea entrada vacía.
4. Rellenar entrada → verificar persistencia tras cerrar y reabrir.
5. Probar "Copiar resumen" → pegar en editor de texto.
6. Cambiar configuración (días, horario) → verificar que el timer respeta nueva configuración.

---

## 9. Seguridad y Privacidad

- **Todos los datos son locales**: sin servidores externos, sin sincronización cloud.
- El usuario debe poder leer la BBDD con cualquier viewer de SQLite.
- No se manejan credenciales ni datos sensibles.

---

## 10. Criterios de Aceptación

- [x] Al instalar y arrancar, aparece en el menú de aplicaciones de GNOME.
- [x] El timer systemd lanza una notificación cada hora en punto dentro del horario laboral.
- [x] La notificación NO desaparece sola (queda en el panel de notificaciones).
- [x] Al pulsar "Anotar ahora" se abre la ventana principal.
- [x] Se pueden añadir notas a cada hora y marcarlas como imputadas.
- [x] El botón "Copiar resumen" genera texto formateado en el portapapeles.
- [x] Los datos persisten entre reinicios (SQLite).
- [x] Fuera del horario laboral no hay notificaciones.
- [x] Los fines de semana se respetan si `skip_weekends=true`.
- [x] La configuración es editable vía UI y se guarda en JSON.
- [x] Los días laborables son configurables (`work_days`).
- [x] Suite de tests automatizados (`tests/`).
- [x] Icono en bandeja del sistema (AppIndicator) con minimizar al cerrar.

---

## 11. Referencias

- `REQUIREMENTS.md` — Especificación funcional completa (español).
- `README.md` — Documentación de usuario.
