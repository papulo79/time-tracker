# Diseño: Integración con API de YouTrack

## Fecha: 2026-04-24

---

## 1. Objetivo

Integrar TimeTracker con la API REST de YouTrack para permitir:
1. Recuperar la lista de tareas abiertas asignadas al usuario
2. Imputar el tiempo dedicado a cada tarea directamente desde TimeTracker

## 2. Alcance

### Incluido
- Módulo cliente para API de YouTrack
- Configuración de URL y token de YouTrack
- UI para vincular entradas con issues de YouTrack
- UI para imputar tiempo a YouTrack con formato `2h 45m`
- Tests unitarios para el cliente API

### Excluido
- Sincronización bidireccional automática
- Soporte para múltiples instancias de YouTrack
- Gestión de tipos de trabajo (work item types)

## 3. Arquitectura

### Nuevos archivos

| Archivo | Responsabilidad |
|---------|----------------|
| `src/youtrack_client.py` | Cliente REST para YouTrack. Maneja autenticación, requests, parsing de respuestas |

### Archivos modificados

| Archivo | Cambios |
|---------|---------|
| `src/config.py` | Añadir `youtrack_url` y `youtrack_token` a Config |
| `src/timetracker.py` | Añadir diálogo de vinculación de issues, botón de imputar a YouTrack |

## 4. API de YouTrack - Endpoints utilizados

### Obtener issues abiertas
```
GET /api/issues?query=for:%20me%20%23Unresolved&fields=id,idReadable,summary,project(name)
Authorization: Bearer <token>
```

### Imputar tiempo
```
POST /api/issues/{issueID}/timeTracking/workItems?fields=id,duration(minutes,presentation)
Authorization: Bearer <token>
Content-Type: application/json

{
  "duration": { "minutes": 165 },
  "date": 1713984000000,
  "text": "Descripción del trabajo"
}
```

## 5. Formato de tiempo

El usuario introducirá el tiempo en formato `2h 45m`. El sistema debe:
1. Parsear `2h 45m` → `165` minutos
2. Validar formato (aceptar: `2h`, `45m`, `2h 45m`, `2h45m`)
3. Convertir a entero para la API

### Parser de duración
```python
def parse_duration(text: str) -> int:
    """Parse '2h 45m' -> 165 minutes."""
    # Regex: (\d+)h\s*(\d+)m? or (\d+)m
```

## 6. Flujo de usuario

### Vincular entrada con issue
1. Usuario escribe nota en una entrada
2. Pulsa botón "🔗 Vincular con YouTrack"
3. Se abre diálogo con lista de issues abiertas (cargadas de YouTrack)
4. Usuario selecciona issue y pulsa "Vincular"
5. La entrada se asocia al `issue_id` (guardado en BBDD local)

### Imputar tiempo
1. Usuario pulsa "⏱️ Imputar a YouTrack" en una entrada vinculada
2. Se muestra diálogo con:
   - Issue seleccionado (no editable)
   - Campo duración con placeholder del intervalo (ej: "1h")
   - Campo descripción (precargado con la nota de la entrada)
3. Usuario introduce duración en formato `2h 45m`
4. Pulsa "Imputar" → Se envía a YouTrack via API
5. Si éxito: marca entrada como imputada y muestra confirmación

## 7. Modelo de datos

### Cambios en tabla `entries`
```sql
ALTER TABLE entries ADD COLUMN youtrack_issue_id TEXT;
```

## 8. Configuración

Nuevos campos en `config.json`:
```json
{
  "youtrack_url": "https://zhintek.youtrack.cloud",
  "youtrack_token": "perm:xxx..."
}
```

### Seguridad
- El token se almacena en texto plano en `config.json` (mismo nivel de seguridad que otros datos locales)
- No se loguea ni expone el token en errores

## 9. Manejo de errores

| Escenario | Comportamiento |
|-----------|---------------|
| Sin conexión a internet | Mostrar error amigable, no bloquear UI |
| Token inválido | Mensaje de error con instrucciones para regenerar |
| Issue no existe | Mostrar error, permitir desvincular |
| Error 403 (sin permisos) | Informar que faltan permisos en YouTrack |
| Timeout | Reintentar 1 vez, luego mostrar error |

## 10. Testing

### Tests unitarios (`tests/test_youtrack_client.py`)
- Mock de requests HTTP
- Test de parseo de duración
- Test de autenticación
- Test de manejo de errores HTTP

### Tests de integración (manual)
1. Configurar token válido
2. Listar issues → verificar que aparecen
3. Imputar tiempo → verificar en YouTrack UI

## 11. Dependencias

Sin nuevas dependencias de Python. Se usa `urllib.request` de la stdlib para evitar añadir `requests` como dependencia externa.
