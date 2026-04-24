# 📋 ESPECIFICACIÓN COMPLETA: TimeTracker
## Recordatorio de Imputación Horaria para Ubuntu Desktop

**Versión:** 1.0  
**Fecha:** 2026-04-23  
**Autor:** Kimi Claw (AI Assistant) para Bitmachin  
**Destinatario:** Equipo de desarrollo / IA especializada en software

---

## 1. CONTEXTO Y PROBLEMA

### 1.1 Usuario objetivo
- **Perfil:** Desarrollador de software que trabaja en proyectos donde debe imputar horas (time tracking)
- **Problema principal:** Se olvida de imputar horas porque le interrumpen con reuniones, llamadas, o se distrae
- **Síntomas:** Al final del día no sabe qué hizo en cada franja horaria; tiene que reconstruirlo de memoria
- **Necesidad:** Un sistema que le "acuse" cada hora para que anote lo que hizo, y que le permita generar un resumen al final del día

### 1.2 Entorno
- **SO:** Ubuntu Desktop (GNOME)
- **Sesión gráfica:** Sí, ambiente de escritorio completo
- **Uso típico:** Múltiples monitores, IDE abierto, navegador, terminal. Las notificaciones deben ser visibles y persistentes.

---

## 2. REQUISITOS FUNCIONALES

### RF-01: Recordatorios horarios automáticos
- **Descripción:** El sistema debe mostrar una notificación nativa de Ubuntu cada X minutos (configurable, default 60)
- **Persistencia:** La notificación NO debe cerrarse sola. Debe permanecer en pantalla hasta que el usuario interactúe con ella o la cierre manualmente
- **Acciones en notificación:**
  - Botón "Anotar ahora" → Abre la ventana principal de la app
  - Cerrar notificación → Se registra como "no respondida" (para estadísticas futuras)
- **Sonido:** Opcional, configurable. Sonido de alerta suave pero audible

### RF-02: Ventana principal (GTK4)
- **Título:** "TimeTracker"
- **Tamaño default:** 600x500 píxeles
- **Secciones:**
  1. **Header:** Fecha actual formateada en español (ej: "jueves 23 de abril")
  2. **Lista de entradas del día:** Scrollable, una fila por cada intervalo horario
  3. **Resumen:** Contador de entradas totales, imputadas y pendientes
  4. **Botones de acción:**
     - "Añadir entrada manual" (por si se olvidó de una hora)
     - "Copiar resumen del día" (copia al portapapeles texto plano)
     - "Configuración" (abre diálogo de settings)

### RF-03: Fila de entrada (por cada hora)
Cada fila debe mostrar:
- **Rango horario:** "14:00 – 15:00" (formato fijo)
- **Campo de texto:** Input para describir qué se hizo en esa hora. Placeholder: "¿Qué hiciste esta hora?"
- **Checkbox:** "✓ Imputado" — marcable/desmarcable
- **Botón eliminar:** 🗑️ para borrar esa entrada (con confirmación opcional)
- **Persistencia automática:** Al escribir en el campo de texto, se guarda en la BBDD automáticamente (sin botón de guardar explícito para el texto)

### RF-04: Diálogo de anotación rápida
- **Trigger:** Al pulsar "Anotar ahora" en la notificación, o al pulsar "Añadir entrada manual"
- **Contenido:**
  - Label con rango horario (ej: "14:00 – 15:00")
  - Campo de texto multiline o single-line (preferiblemente expandable)
  - Botón "💾 Guardar" → Guarda nota, deja como NO imputado
  - Botón "✅ Guardar + Imputado" → Guarda nota y marca como imputado
  - Botón "Cerrar" → Cierra sin guardar cambios
- **Smart detect:** Si ya existe una entrada para ese rango horario, precarga el texto existente

### RF-05: Exportar resumen del día
- **Formato:** Texto plano, copiado al portapapeles del sistema
- **Contenido:**
  ```
  📊 RESUMEN DEL DÍA — TimeTracker
  Fecha: 2026-04-23
  ----------------------------------------
  
  🕐 08:00 – 09:00 [✅ Imputado]
     Revisión de PRs del equipo backend
  
  🕐 09:00 – 10:00 [⏳ Pendiente]
     Reunión de planificación sprint
  
  🕐 10:00 – 11:00 [✅ Imputado]
     Implementación del endpoint /api/v2/users
  ```
- **Uso:** El usuario pega esto directamente en su herramienta de imputación (Jira, Redmine, etc.)

### RF-06: Configuración
Archivo JSON en `~/.config/timetracker/config.json`:

```json
{
  "interval_minutes": 60,
  "notification_timeout_seconds": 0,
  "sound_enabled": true,
  "workday_start": "08:00",
  "workday_end": "18:00",
  "skip_weekends": true
}
```

- **interval_minutes:** Cada cuántos minutos salta la notificación (15-240, en pasos de 15)
- **workday_start/end:** Horario laboral. Fuera de ese rango NO se muestran notificaciones
- **skip_weekends:** Si true, sábados y domingos no hay notificaciones
- **sound_enabled:** Reproducir sonido junto con la notificación

### RF-07: Base de datos local
- **Motor:** SQLite3
- **Ubicación:** `~/.config/timetracker/entries.db`
- **Esquema:**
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
  ```
- **Índices:** Índice compuesto en (date, hour_start, hour_end) para búsquedas rápidas

### RF-08: Registro automático de intervalos
- Al llegar la hora (ej: 14:00), el sistema debe:
  1. Calcular el intervalo anterior: 13:00 – 14:00
  2. Crear una entrada vacía en la BBDD para ese intervalo si no existe
  3. Mostrar la notificación persistente
- Esto asegura que al final del día haya una fila por cada hora trabajada, aunque el usuario no haya respondido la notificación

---

## 3. REQUISITOS NO FUNCIONALES

### RNF-01: Tecnologías
- **Lenguaje:** Python 3.10+
- **GUI:** GTK4 (gi.repository.Gtk, Gdk)
- **Notificaciones:** libnotify (gi.repository.Notify)
- **BBDD:** SQLite3 (stdlib)
- **Sistema:** Ubuntu 22.04+ con GNOME

### RNF-02: Integración con sistema
- **Notificaciones nativas:** Usar el sistema de notificaciones de GNOME (no custom widgets flotantes)
- **Icono:** Usar icono del tema del sistema ("appointment-soon" o similar)
- **Systemd timer:** Debe funcionar como timer de usuario systemd para los recordatorios
- **Autostart opcional:** Desktop entry para que aparezca en el menú de aplicaciones

### RNF-03: Rendimiento
- La app debe abrirse en < 2 segundos
- Las operaciones de BBDD deben ser < 100ms
- No consumir recursos en background (el timer es externo, la app solo corre cuando el usuario la abre o cuando el timer lanza notify)

### RNF-04: Privacidad
- Todos los datos locales. Sin servidores externos, sin sincronización cloud
- El usuario debe poder leer la BBDD con cualquier viewer de SQLite

---

## 4. FLUJOS DE USUARIO

### Flujo A: Imputar cada hora (ideal)
1. 14:00 → Notificación persistente: "⏰ Imputa la hora — 13:00 a 14:00"
2. Usuario pulsa "Anotar ahora"
3. Se abre diálogo con campo de texto
4. Escribe: "Revisión de PRs del equipo backend"
5. Pulsa "✅ Guardar + Imputado"
6. Entrada guardada, marcada como imputada
7. 15:00 → Repite proceso

### Flujo B: Acumular y revisar al final
1. 14:00 → Notificación aparece
2. Usuario la ignora (o cierra)
3. 15:00 → Otra notificación
4. Al final del día (18:00), abre la app manualmente
5. Ve todas las horas del día, algunas vacías
6. Rellena las notas de las que recuerda
7. Marca como imputadas las que correspondan
8. Pulsa "📋 Copiar resumen" → pega en su herramienta de imputación

### Flujo C: Entrada manual (por olvido)
1. Usuario se da cuenta a las 16:30 que olvidó anotar 15:00-16:00
2. Abre la app
3. Pulsa "➕ Añadir entrada manual"
4. Especifica rango horario (o se auto-detecta la última hora sin entrada)
5. Completa nota y guarda

---

## 5. ESTRUCTURA DE ARCHIVOS (entregable)

```
time-tracker/
├── src/
│   ├── timetracker.py          # App GTK4 principal
│   └── timetracker-notify.py   # Script de notificación (llamado por systemd)
├── systemd/
│   ├── timetracker.service     # Servicio systemd user
│   └── timetracker.timer       # Timer cada hora en punto
├── timetracker.desktop         # Desktop entry para menú de apps
├── install.sh                  # Script de instalación automática
└── README.md                   # Documentación de usuario
```

### Instalación (install.sh debe hacer):
1. Instalar dependencias: `python3-gi gir1.2-gtk-4.0 gir1.2-notify-0.7 libnotify-bin sqlite3`
2. Crear `/usr/local/lib/timetracker/` y copiar scripts
3. Crear symlinks en `/usr/local/bin/timetracker` y `/usr/local/bin/timetracker-notify`
4. Copiar `.desktop` a `/usr/share/applications/`
5. Copiar systemd user units a `~/.config/systemd/user/`
6. Habilitar y arrancar el timer: `systemctl --user enable --now timetracker.timer`
7. Inicializar BBDD SQLite en `~/.config/timetracker/entries.db`

---

## 6. DETALLES DE IMPLEMENTACIÓN REFERENCIA

### 6.1 Notificación persistente (código de referencia)
```python
import gi
gi.require_version('Notify', '0.7')
from gi.repository import Notify

Notify.init("TimeTracker")
n = Notify.Notification.new(
    summary="⏰ Imputa la hora — 13:00 a 14:00",
    message="¿Qué has hecho en la última hora?",
    icon="appointment-soon"
)
n.set_urgency(Notify.Urgency.CRITICAL)
n.set_timeout(0)  # 0 = PERSISTENTE, no se cierra sola
n.add_action("open", "Anotar ahora", callback_func, user_data)
n.show()
```

### 6.2 Timer systemd (referencia)
```ini
# timetracker.timer
[Unit]
Description=TimeTracker recordatorio horario

[Timer]
OnCalendar=*:00
Persistent=true

[Install]
WantedBy=timers.target
```

### 6.3 Patrón de guardado automático
- El campo de texto en cada fila debe tener un signal `changed` con debounce de ~500ms
- Al cambiar, ejecutar `UPDATE entries SET note=? WHERE id=?`
- Sin botón "Guardar" explícito para el texto (solo para el estado imputado/diálogo modal)

---

## 7. CRITERIOS DE ACEPTACIÓN

- [ ] Al instalar y arrancar, aparece en el menú de aplicaciones de GNOME
- [ ] El timer systemd lanza una notificación cada hora en punto dentro del horario laboral
- [ ] La notificación NO desaparece sola (queda en el panel de notificaciones)
- [ ] Al pulsar "Anotar ahora" se abre la ventana principal
- [ ] Se pueden añadir notas a cada hora y marcarlas como imputadas
- [ ] El botón "Copiar resumen" genera texto formateado en el portapapeles
- [ ] Los datos persisten entre reinicios (SQLite)
- [ ] Fuera del horario laboral no hay notificaciones
- [ ] Los fines de semana se respetan si skip_weekends=true
- [ ] La configuración es editable vía UI y se guarda en JSON

---

## 8. POSIBLES MEJORAS FUTURAS (fuera de scope v1)

- [ ] Integración con APIs de imputación (Jira, Clockify, Toggl)
- [ ] Estadísticas semanales/mensuales (gráficas)
- [ ] Detección automática de actividad (qué aplicación estaba en foco)
- [ ] Sincronización entre dispositivos
- [ ] Modo Pomodoro integrado
- [ ] Tags/categorías por proyecto
- [ ] Backup automático de la BBDD

---

## 9. NOTAS PARA EL DESARROLLADOR

### Estilo de código
- Python 3 type hints opcionales pero recomendadas
- GTK4 signals conectados vía `connect()`
- Manejo de errores silencioso (la app no debe crashear por un error de BBDD; loggear a stderr)

### Testing manual
1. Instalar en Ubuntu limpio
2. Esperar a la siguiente hora en punto → verificar notificación
3. Ignorar notificación → verificar que se crea entrada vacía
4. Rellenar entrada → verificar persistencia tras cerrar y reabrir
5. Probar "Copiar resumen" → pegar en editor de texto
6. Cambiar configuración → verificar que el timer respeta nuevo intervalo

---

**End of specification**
