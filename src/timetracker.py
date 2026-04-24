#!/usr/bin/env python3
"""Main GTK3 application for TimeTracker with system tray support."""

import os
import sys
from datetime import datetime
from typing import Optional

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Notify", "0.7")
from gi.repository import Gtk, Gdk, GLib, Notify

from db import Database, Entry, DatabaseError
from config import load_config, save_config, Config

# YouTrack integration (optional)
YouTrackClient = None
YouTrackError = None
parse_duration = None
try:
    from youtrack_client import YouTrackClient, YouTrackError, parse_duration, format_duration
except ImportError:
    pass

# Try to import AppIndicator, fallback gracefully if not available
AppIndicator3 = None
HAS_APPINDICATOR = False
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
    HAS_APPINDICATOR = True
except (ValueError, ImportError):
    try:
        gi.require_version("AppIndicator3", "0.1")
        from gi.repository import AppIndicator3
        HAS_APPINDICATOR = True
    except (ValueError, ImportError):
        HAS_APPINDICATOR = False


class Debouncer:
    def __init__(self, callback, delay_ms=500):
        self.callback = callback
        self.delay_ms = delay_ms
        self._source_id = None

    def call(self, *args, **kwargs):
        self.cancel()
        self._source_id = GLib.timeout_add(self.delay_ms, self._run, args, kwargs)

    def cancel(self):
        if self._source_id is not None:
            GLib.source_remove(self._source_id)
            self._source_id = None

    def _run(self, args, kwargs):
        self._source_id = None
        self.callback(*args, **kwargs)
        return False


def _add_timestamp_to_note(note: str) -> str:
    """Add current timestamp to each line of a note.
    
    If a line already starts with a timestamp [HH:MM], it's preserved.
    Only adds timestamp to lines that don't have one.
    """
    if not note.strip():
        return note
    
    now = datetime.now()
    timestamp = now.strftime("%H:%M")
    lines = note.split("\n")
    result_lines = []
    
    for line in lines:
        stripped = line.strip()
        if not stripped:
            result_lines.append(line)
            continue
        # Check if line already starts with [HH:MM] pattern
        if stripped.startswith("[") and len(stripped) > 6 and stripped[6] == "]":
            result_lines.append(line)
        else:
            result_lines.append(f"[{timestamp}] {stripped}")
    
    return "\n".join(result_lines)


def _format_summary(entries: list[Entry]) -> str:
    """Format entries into a human-readable summary string."""
    today = datetime.now().strftime("%Y-%m-%d")
    lines = [
        "📊 RESUMEN DEL DÍA — TimeTracker",
        f"Fecha: {today}",
        "-" * 40,
        "",
    ]
    for e in entries:
        status = "[✅ Imputado]" if e.imputed else "[⏳ Pendiente]"
        note = (e.note or "(sin nota)").strip()
        lines.append(f"🕐 {e.hour_start} – {e.hour_end} {status}")
        for note_line in note.split("\n"):
            lines.append(note_line)
        lines.append("")
    return "\n".join(lines)


class QuickNoteDialog(Gtk.Dialog):
    def __init__(self, parent, hour_start: str, hour_end: str, existing_note: str = ""):
        super().__init__(title="Anotar entrada", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(400, 200)

        self.hour_start = hour_start
        self.hour_end = hour_end
        self.saved = False
        self.imputed = False

        content = self.get_content_area()
        content.set_spacing(12)
        content.set_border_width(12)

        label = Gtk.Label(label=f"<b>{hour_start} – {hour_end}</b>", use_markup=True)
        label.set_halign(Gtk.Align.START)
        content.pack_start(label, False, False, 0)

        self.text_view = Gtk.TextView()
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD)
        self.text_view.get_buffer().set_text(existing_note)
        scrolled = Gtk.ScrolledWindow()
        scrolled.add(self.text_view)
        scrolled.set_vexpand(True)
        content.pack_start(scrolled, True, True, 0)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_halign(Gtk.Align.END)

        btn_close = Gtk.Button(label="Cerrar")
        btn_close.connect("clicked", lambda _: self.close())
        box.pack_start(btn_close, False, False, 0)

        btn_save = Gtk.Button(label="💾 Guardar")
        btn_save.connect("clicked", lambda _: self._save(imputed=False))
        box.pack_start(btn_save, False, False, 0)

        btn_save_imputed = Gtk.Button(label="✅ Guardar + Imputado")
        btn_save_imputed.get_style_context().add_class("suggested-action")
        btn_save_imputed.connect("clicked", lambda _: self._save(imputed=True))
        box.pack_start(btn_save_imputed, False, False, 0)

        content.pack_start(box, False, False, 0)
        content.show_all()

    def get_text(self) -> str:
        buffer = self.text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        return buffer.get_text(start, end, False)

    def _save(self, imputed: bool):
        self.saved = True
        self.imputed = imputed
        # Add timestamps to note lines
        buffer = self.text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        current_text = buffer.get_text(start, end, False)
        new_text = _add_timestamp_to_note(current_text)
        buffer.set_text(new_text)
        self.close()


class SettingsDialog(Gtk.Dialog):
    def __init__(self, parent, config: Config):
        super().__init__(title="Configuración", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(400, 450)
        self.config = config

        content = self.get_content_area()
        content.set_spacing(12)
        content.set_border_width(12)

        grid = Gtk.Grid()
        grid.set_row_spacing(8)
        grid.set_column_spacing(12)
        grid.set_column_homogeneous(False)

        row = 0
        for label_text, widget in [
            ("Intervalo (min):", self._spin("interval_minutes", 15, 240, 15)),
            ("Inicio jornada:", self._entry("workday_start")),
            ("Fin jornada:", self._entry("workday_end")),
            ("Sonido:", self._switch("sound_enabled")),
            ("Omitir fines de semana:", self._switch("skip_weekends")),
            ("Minimizar a bandeja:", self._switch("minimize_to_tray")),
            ("YouTrack URL:", self._entry("youtrack_url")),
            ("YouTrack Token:", self._entry("youtrack_token")),
        ]:
            label = Gtk.Label(label=label_text)
            label.set_halign(Gtk.Align.END)
            grid.attach(label, 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
            row += 1

        # Work days checkboxes
        days_label = Gtk.Label(label="Días laborables:")
        days_label.set_halign(Gtk.Align.END)
        days_label.set_valign(Gtk.Align.START)
        grid.attach(days_label, 0, row, 1, 1)

        self.day_checks = {}
        days_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        all_days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
        day_names = {
            "monday": "Lunes",
            "tuesday": "Martes",
            "wednesday": "Miércoles",
            "thursday": "Jueves",
            "friday": "Viernes",
            "saturday": "Sábado",
            "sunday": "Domingo",
        }
        for day in all_days:
            chk = Gtk.CheckButton(label=day_names[day])
            chk.set_active(day in self.config.work_days)
            self.day_checks[day] = chk
            days_box.pack_start(chk, False, False, 0)
        grid.attach(days_box, 1, row, 1, 1)
        row += 1

        content.pack_start(grid, True, True, 0)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)
        btn_save = Gtk.Button(label="Guardar")
        btn_save.get_style_context().add_class("suggested-action")
        btn_save.connect("clicked", self.on_save)
        btn_box.pack_start(btn_save, False, False, 0)
        content.pack_start(btn_box, False, False, 0)
        content.show_all()

    def _spin(self, attr: str, min_v: int, max_v: int, step: int):
        adj = Gtk.Adjustment(value=getattr(self.config, attr), lower=min_v, upper=max_v, step_increment=step)
        spin = Gtk.SpinButton(adjustment=adj, climb_rate=1, digits=0)
        spin.connect("value-changed", lambda s: setattr(self.config, attr, int(s.get_value())))
        return spin

    def _entry(self, attr: str):
        entry = Gtk.Entry(text=getattr(self.config, attr))
        entry.connect("changed", lambda e: setattr(self.config, attr, e.get_text()))
        return entry

    def _switch(self, attr: str):
        switch = Gtk.Switch(active=getattr(self.config, attr))
        switch.set_halign(Gtk.Align.START)
        switch.connect("state-set", lambda _s, state: setattr(self.config, attr, state) or False)
        return switch

    def on_save(self, _):
        self.config.work_days = [d for d, chk in self.day_checks.items() if chk.get_active()]
        save_config(self.config)
        self.close()


class YouTrackLinkDialog(Gtk.Dialog):
    """Dialog to link an entry to a YouTrack issue with live search and filters."""

    def __init__(self, parent, client: YouTrackClient, current_issue_id: Optional[str] = None):
        super().__init__(title="🔗 Vincular con YouTrack", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(600, 500)
        self.selected_issue = None
        self.client = client
        self.current_issue_id = current_issue_id
        self._search_debounce_id = None

        content = self.get_content_area()
        content.set_spacing(12)
        content.set_border_width(12)

        # Search entry
        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        search_label = Gtk.Label(label="🔍 Buscar:")
        search_box.pack_start(search_label, False, False, 0)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Escribe ID, proyecto o descripción y pulsa Enter...")
        self.search_entry.connect("activate", self._on_search_activated)
        search_box.pack_start(self.search_entry, True, True, 0)

        btn_search = Gtk.Button(label="Buscar")
        btn_search.connect("clicked", self._on_search_activated)
        search_box.pack_start(btn_search, False, False, 0)
        content.pack_start(search_box, False, False, 0)

        # Filter options
        filters_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        
        # Search mode
        mode_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mode_label = Gtk.Label(label="Modo:")
        mode_box.pack_start(mode_label, False, False, 0)
        self.mode_combo = Gtk.ComboBoxText()
        self.mode_combo.append_text("Solo mis tareas pendientes")
        self.mode_combo.append_text("También tareas generales")
        self.mode_combo.set_active(0)
        self.mode_combo.connect("changed", self._on_search_activated)
        mode_box.pack_start(self.mode_combo, False, False, 0)
        filters_box.pack_start(mode_box, False, False, 0)

        # Include resolved checkbox
        self.chk_resolved = Gtk.CheckButton(label="Incluir completadas")
        self.chk_resolved.connect("toggled", self._on_search_activated)
        filters_box.pack_start(self.chk_resolved, False, False, 0)

        content.pack_start(filters_box, False, False, 0)

        # Results label
        self.results_label = Gtk.Label(label="<i>Cargando tareas...</i>", use_markup=True)
        self.results_label.set_halign(Gtk.Align.START)
        content.pack_start(self.results_label, False, False, 0)

        # List
        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.add(self.list_box)
        content.pack_start(scrolled, True, True, 0)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        btn_cancel = Gtk.Button(label="Cancelar")
        btn_cancel.connect("clicked", lambda _: self.close())
        btn_box.pack_start(btn_cancel, False, False, 0)

        btn_link = Gtk.Button(label="🔗 Vincular")
        btn_link.get_style_context().add_class("suggested-action")
        btn_link.connect("clicked", self._on_link)
        btn_box.pack_start(btn_link, False, False, 0)

        content.pack_start(btn_box, False, False, 0)
        content.show_all()

        # Load initial data
        self._perform_search("")

    def _on_search_activated(self, _widget=None):
        text = self.search_entry.get_text().strip()
        self._perform_search(text)

    def _perform_search(self, text: str):
        """Execute search against YouTrack API."""
        try:
            mode = self.mode_combo.get_active()
            include_resolved = self.chk_resolved.get_active()

            if mode == 0:
                # Solo mis tareas
                issues = self.client.search_my_open_tasks(text)
            else:
                # Global (también tareas generales)
                issues = self.client.search_global_open_tasks(text)

            # Filter out resolved unless checkbox is active
            if not include_resolved:
                issues = [i for i in issues if not i.is_resolved]

            self.results_label.set_text(f"<i>{len(issues)} tarea(s) encontrada(s)</i>")
            self.results_label.set_use_markup(True)
            self._clear_and_populate(issues)
        except YouTrackError as e:
            self.results_label.set_text(f"<span color='red'>Error: {e}</span>")
            self.results_label.set_use_markup(True)
            self._clear_and_populate([])
        except Exception as e:
            self.results_label.set_text(f"<span color='red'>Error inesperado: {e}</span>")
            self.results_label.set_use_markup(True)
            self._clear_and_populate([])

    def _clear_and_populate(self, issues: list):
        for child in self.list_box.get_children():
            self.list_box.remove(child)
        self._populate_issues(issues)
        self.list_box.show_all()

    def _populate_issues(self, issues: list):
        for issue in issues:
            row = Gtk.ListBoxRow()
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            vbox.set_border_width(6)

            # Main line: ID + summary
            lbl_main = Gtk.Label()
            lbl_main.set_markup(f"<b>{GLib.markup_escape_text(issue.id_readable)}</b>  {GLib.markup_escape_text(issue.summary)}")
            lbl_main.set_halign(Gtk.Align.START)
            lbl_main.set_xalign(0)
            lbl_main.set_line_wrap(True)
            lbl_main.set_line_wrap_mode(Gtk.WrapMode.WORD)
            vbox.pack_start(lbl_main, False, False, 0)

            # Details line: state, assignee, project
            details_parts = []
            if issue.state_name:
                details_parts.append(f"Estado: {issue.state_name}")
            if issue.assignee_name:
                details_parts.append(f"Asignado: {issue.assignee_name}")
            if issue.project_short_name:
                details_parts.append(f"Proyecto: {issue.project_short_name}")
            if details_parts:
                lbl_details = Gtk.Label()
                lbl_details.set_markup(f"<small>{GLib.markup_escape_text(' | '.join(details_parts))}</small>")
                lbl_details.set_halign(Gtk.Align.START)
                lbl_details.set_xalign(0)
                lbl_details.set_line_wrap(True)
                lbl_details.set_line_wrap_mode(Gtk.WrapMode.WORD)
                vbox.pack_start(lbl_details, False, False, 0)

            row.add(vbox)
            row.issue = issue
            self.list_box.add(row)
            if issue.id == self.current_issue_id:
                self.list_box.select_row(row)

    def _on_link(self, _):
        row = self.list_box.get_selected_row()
        if row:
            self.selected_issue = row.issue
        self.close()


class YouTrackWorkItemDialog(Gtk.Dialog):
    """Dialog to log time to YouTrack."""

    def __init__(self, parent, issue_id_readable: str, default_duration: str, default_description: str):
        super().__init__(title="⏱️ Imputar a YouTrack", transient_for=parent, flags=Gtk.DialogFlags.MODAL)
        self.set_default_size(400, 250)
        self.submitted = False

        content = self.get_content_area()
        content.set_spacing(12)
        content.set_border_width(12)

        issue_label = Gtk.Label(label=f"<b>Issue:</b> {issue_id_readable}", use_markup=True)
        issue_label.set_halign(Gtk.Align.START)
        content.pack_start(issue_label, False, False, 0)

        # Duration
        dur_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        dur_label = Gtk.Label(label="Duración:")
        dur_box.pack_start(dur_label, False, False, 0)
        self.dur_entry = Gtk.Entry(text=default_duration)
        self.dur_entry.set_placeholder_text("ej: 1h 30m")
        dur_box.pack_start(self.dur_entry, True, True, 0)
        content.pack_start(dur_box, False, False, 0)

        # Description
        desc_label = Gtk.Label(label="Descripción:")
        desc_label.set_halign(Gtk.Align.START)
        content.pack_start(desc_label, False, False, 0)
        self.desc_entry = Gtk.Entry(text=default_description)
        self.desc_entry.set_placeholder_text("Descripción del trabajo realizado")
        content.pack_start(self.desc_entry, True, True, 0)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        btn_cancel = Gtk.Button(label="Cancelar")
        btn_cancel.connect("clicked", lambda _: self.close())
        btn_box.pack_start(btn_cancel, False, False, 0)

        btn_submit = Gtk.Button(label="⏱️ Imputar")
        btn_submit.get_style_context().add_class("suggested-action")
        btn_submit.connect("clicked", self._on_submit)
        btn_box.pack_start(btn_submit, False, False, 0)

        content.pack_start(btn_box, False, False, 0)
        content.show_all()

    def _on_submit(self, _):
        self.submitted = True
        self.close()

    def get_duration_text(self) -> str:
        return self.dur_entry.get_text()

    def get_description(self) -> str:
        return self.desc_entry.get_text()


class TimeTrackerWindow(Gtk.ApplicationWindow):
    """Main application window."""

    def __init__(self, app):
        super().__init__(application=app, title="TimeTracker")
        self.app = app
        self.set_default_size(700, 600)

        # Connect close button to hide instead of destroy
        self.connect("delete-event", self._on_delete_event)

        self._build_ui()
        self.load_entries()

    def _on_delete_event(self, widget, event):
        """Hide window instead of destroying it."""
        if getattr(self.app.config, "minimize_to_tray", True) and HAS_APPINDICATOR:
            self.hide()
            return True  # Stop propagation, don't destroy
        return False  # Allow destroy

    def _build_ui(self):
        """Build the user interface."""
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        vbox.set_border_width(12)

        self._build_header(vbox)
        self._build_summary(vbox)
        self._build_entries_list(vbox)
        self._build_buttons(vbox)

        self.add(vbox)
        self.show_all()

    def _build_header(self, parent):
        """Build the date header."""
        today = datetime.now()
        days = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        months = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
        date_str = f"{days[today.weekday()]} {today.day} de {months[today.month - 1]}"
        header = Gtk.Label(label=f"<big><b>📅 {date_str}</b></big>", use_markup=True)
        header.set_halign(Gtk.Align.START)
        parent.pack_start(header, False, False, 0)

    def _build_summary(self, parent):
        """Build the summary label with show-imputed checkbox."""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        
        self.summary_label = Gtk.Label(label="")
        self.summary_label.set_halign(Gtk.Align.START)
        box.pack_start(self.summary_label, True, True, 0)
        
        # Checkbox to show/hide fully imputed entries
        self.chk_show_imputed = Gtk.CheckButton(label="Mostrar imputadas")
        self.chk_show_imputed.set_active(False)
        self.chk_show_imputed.connect("toggled", lambda _: self.load_entries())
        box.pack_start(self.chk_show_imputed, False, False, 0)
        
        parent.pack_start(box, False, False, 0)

    def _build_entries_list(self, parent):
        """Build the scrollable entries list."""
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.add(self.list_box)
        parent.pack_start(scrolled, True, True, 0)

    def _build_buttons(self, parent):
        """Build the action buttons."""
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_box.set_halign(Gtk.Align.END)

        btn_add = Gtk.Button(label="➕ Añadir entrada manual")
        btn_add.connect("clicked", self._on_add_manual)
        btn_box.pack_start(btn_add, False, False, 0)

        btn_copy = Gtk.Button(label="📋 Copiar resumen")
        btn_copy.connect("clicked", self._on_copy_summary)
        btn_box.pack_start(btn_copy, False, False, 0)

        btn_settings = Gtk.Button(label="⚙️ Configuración")
        btn_settings.connect("clicked", self._on_settings)
        btn_box.pack_start(btn_settings, False, False, 0)

        parent.pack_start(btn_box, False, False, 0)

    def _is_entry_fully_imputed(self, entry: Entry) -> bool:
        """Check if all annotations in an entry are imputed (or entry itself if no annotations)."""
        if entry.annotations:
            return all(a.imputed for a in entry.annotations)
        return entry.imputed

    def load_entries(self):
        """Load and display entries for today."""
        today = datetime.now().strftime("%Y-%m-%d")
        try:
            self.app.entries = self.app.db.get_entries_for_date(today)
        except DatabaseError as e:
            print(f"Failed to load entries: {e}", file=sys.stderr)
            self.app.entries = []

        # Clear existing rows and cancel pending debouncers
        for child in self.list_box.get_children():
            self.list_box.remove(child)
        self.app.entry_rows.clear()
        for debouncer in self.app.debouncers.values():
            debouncer.cancel()
        self.app.debouncers.clear()

        # Filter: hide fully imputed entries unless checkbox is active
        show_imputed = getattr(self, 'chk_show_imputed', None) and self.chk_show_imputed.get_active()
        
        for entry in self.app.entries:
            if not show_imputed and self._is_entry_fully_imputed(entry):
                continue
            row = self._create_entry_row(entry)
            self.list_box.pack_start(row, False, False, 0)

        self.list_box.show_all()
        self._update_summary()

    def _create_entry_row(self, entry: Entry) -> Gtk.Box:
        """Create a clean, modern row widget for a single entry with annotations."""
        frame = Gtk.Frame()
        frame.set_shadow_type(Gtk.ShadowType.ETCHED_IN)

        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        frame.add(main_box)

        # Calculate total duration from annotations (not interval)
        total_duration = self._calculate_entry_duration(entry)
        duration_text = format_duration(total_duration) if format_duration else f"{total_duration}m"

        # === HEADER ===
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.set_margin_top(8)
        header.set_margin_bottom(6)
        header.set_margin_start(12)
        header.set_margin_end(12)

        # Time label + duration entry (compact, together)
        time_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        
        time_label = Gtk.Label(
            label=f"<span font_weight='bold' size='large'>{entry.hour_start} – {entry.hour_end}</span>",
            use_markup=True
        )
        time_label.set_halign(Gtk.Align.START)
        time_box.pack_start(time_label, False, False, 0)

        # Duration entry next to time label
        dur_entry = Gtk.Entry()
        dur_entry.set_width_chars(6)
        dur_entry.set_placeholder_text("30m")
        dur_entry.set_tooltip_text("Duración total de anotaciones")
        dur_entry.set_text(duration_text)
        dur_entry.set_editable(False)
        dur_entry.set_can_focus(False)
        dur_entry.set_has_frame(False)
        time_box.pack_start(dur_entry, False, False, 0)

        # Imputed status icon (non-editable)
        all_imputed = all(a.imputed for a in entry.annotations) if entry.annotations else entry.imputed
        if all_imputed:
            imputed_icon = Gtk.Label(label="✅")
            imputed_icon.set_tooltip_text("Imputado en YouTrack")
        else:
            imputed_icon = Gtk.Label(label="⏳")
            imputed_icon.set_tooltip_text("Pendiente de imputar")
        time_box.pack_start(imputed_icon, False, False, 0)

        header.pack_start(time_box, False, False, 0)

        # Spacer
        header.pack_start(Gtk.Label(label=""), True, True, 0)

        # YouTrack bulk impute button (if applicable)
        has_yt = YouTrackClient is not None
        if has_yt and self.app.config.youtrack_url and self.app.config.youtrack_token:
            annotations_to_impute = [a for a in entry.annotations if a.youtrack_issue_id and not a.imputed and a.duration_minutes > 0]
            if annotations_to_impute:
                btn_bulk = Gtk.Button.new_from_icon_name("document-send", Gtk.IconSize.SMALL_TOOLBAR)
                btn_bulk.set_tooltip_text(f"Imputar {len(annotations_to_impute)} anotación(es) a YouTrack")
                btn_bulk.connect("clicked", lambda _b, eid=entry.id: self._on_youtrack_bulk_impute(eid))
                header.pack_start(btn_bulk, False, False, 0)

        main_box.pack_start(header, False, False, 0)

        # === ANNOTATIONS ===
        annotations_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        annotations_box.set_margin_start(16)
        annotations_box.set_margin_end(12)
        annotations_box.set_margin_bottom(8)

        if entry.annotations:
            for annotation in entry.annotations:
                annot_widget = self._create_annotation_row_compact(entry, annotation)
                annotations_box.pack_start(annot_widget, False, False, 0)
        elif entry.note:
            annot_widget = self._create_annotation_row_compact(entry, None, legacy_note=entry.note)
            annotations_box.pack_start(annot_widget, False, False, 0)
        else:
            empty_label = Gtk.Label(label="<i>Sin anotaciones</i>", use_markup=True)
            empty_label.set_halign(Gtk.Align.START)
            annotations_box.pack_start(empty_label, False, False, 0)

        main_box.pack_start(annotations_box, False, False, 0)

        self.app.entry_rows[entry.id] = main_box
        return frame

    def _calculate_entry_duration(self, entry: Entry) -> int:
        """Calculate total duration in minutes from all annotations."""
        if entry.annotations:
            return sum(a.duration_minutes for a in entry.annotations)
        # Fallback: calculate from interval
        try:
            sh, sm = map(int, entry.hour_start.split(":"))
            eh, em = map(int, entry.hour_end.split(":"))
            duration = (eh * 60 + em) - (sh * 60 + sm)
            if duration <= 0:
                duration += 24 * 60
            return duration
        except (ValueError, AttributeError):
            return 60

    def _create_annotation_row_compact(self, entry: Entry, annotation, legacy_note: str = None) -> Gtk.Widget:
        """Create a compact horizontal row for a single annotation."""
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.set_margin_top(3)
        row.set_margin_bottom(3)

        note_text = annotation.note if annotation else legacy_note or ""

        # Editable text (takes most space)
        text_view = Gtk.TextView()
        text_view.set_wrap_mode(Gtk.WrapMode.WORD)
        text_view.get_buffer().set_text(note_text)
        text_view.set_hexpand(True)
        text_view.set_vexpand(False)
        text_view.set_property("height-request", 36)

        if annotation:
            debouncer = Debouncer(
                lambda aid=annotation.id, tv=text_view: self._save_annotation_note(aid, tv)
            )
            text_view.get_buffer().connect("changed", lambda _b, d=debouncer: d.call())

        row.pack_start(text_view, True, True, 0)

        # Controls box (compact, right-aligned)
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)

        # Duration entry (editable per annotation)
        dur_entry = Gtk.Entry()
        dur_entry.set_width_chars(5)
        dur_entry.set_placeholder_text("30m")
        dur_entry.set_tooltip_text("Duración (ej: 30m, 1h, 1h30m)")
        if annotation and annotation.duration_minutes > 0:
            dur_entry.set_text(format_duration(annotation.duration_minutes) if format_duration else f"{annotation.duration_minutes}m")
        if annotation:
            dur_entry.connect("changed", lambda e, aid=annotation.id: self._on_duration_changed(aid, e.get_text()))
        controls.pack_start(dur_entry, False, False, 0)

        # YouTrack button
        has_yt = YouTrackClient is not None
        if has_yt and self.app.config.youtrack_url and self.app.config.youtrack_token:
            yt_id = annotation.youtrack_issue_id if annotation else entry.youtrack_issue_id
            if yt_id:
                btn_yt = Gtk.Button.new_from_icon_name("document-send", Gtk.IconSize.MENU)
                btn_yt.set_tooltip_text(f"Imputar a {yt_id}")
                if annotation:
                    btn_yt.connect("clicked", lambda _b, aid=annotation.id: self._on_annotation_youtrack_log(aid))
                else:
                    btn_yt.connect("clicked", lambda _b, eid=entry.id: self._on_youtrack_log_time(eid))
            else:
                btn_yt = Gtk.Button.new_from_icon_name("insert-link", Gtk.IconSize.MENU)
                btn_yt.set_tooltip_text("Vincular con YouTrack")
                if annotation:
                    btn_yt.connect("clicked", lambda _b, aid=annotation.id: self._on_annotation_youtrack_link(aid))
                else:
                    btn_yt.connect("clicked", lambda _b, eid=entry.id: self._on_youtrack_link(eid))
            controls.pack_start(btn_yt, False, False, 0)

        # Imputed status icon (non-editable, informative only)
        if annotation:
            if annotation.imputed:
                imputed_label = Gtk.Label(label="✅")
                imputed_label.set_tooltip_text("Imputado en YouTrack")
            else:
                imputed_label = Gtk.Label(label="⏳")
                imputed_label.set_tooltip_text("Pendiente de imputar")
            controls.pack_start(imputed_label, False, False, 0)

        # Delete annotation button (per annotation)
        if annotation:
            btn_del = Gtk.Button.new_from_icon_name("window-close", Gtk.IconSize.MENU)
            btn_del.set_relief(Gtk.ReliefStyle.NONE)
            btn_del.set_tooltip_text("Eliminar anotación")
            btn_del.connect("clicked", lambda _b, aid=annotation.id: self._confirm_delete_annotation(aid))
            controls.pack_start(btn_del, False, False, 0)

        row.pack_start(controls, False, False, 0)

        return row

    def _on_add_annotation(self, entry_id: int):
        """Add a new annotation to an entry."""
        try:
            annot_id = self.app.db.create_annotation(entry_id)
            self.load_entries()
        except DatabaseError as e:
            print(f"Failed to add annotation: {e}", file=sys.stderr)

    def _save_annotation_note(self, annotation_id: int, text_view: Gtk.TextView):
        """Save annotation note."""
        buffer = text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        text = buffer.get_text(start, end, False)
        try:
            self.app.db.update_annotation_note(annotation_id, text)
        except DatabaseError as e:
            print(f"Failed to save annotation note: {e}", file=sys.stderr)

    def _on_duration_changed(self, annotation_id: int, text: str):
        """Update annotation duration."""
        try:
            minutes = parse_duration(text) if parse_duration else int(text or 0)
            self.app.db.update_annotation_duration(annotation_id, minutes)
        except (ValueError, TypeError) as e:
            print(f"Invalid duration: {e}", file=sys.stderr)

    def _on_annotation_imputed(self, annotation_id: int, imputed: bool):
        """Toggle annotation imputed status."""
        try:
            self.app.db.update_annotation_imputed(annotation_id, imputed)
        except DatabaseError as e:
            print(f"Failed to update annotation imputed: {e}", file=sys.stderr)

    def _confirm_delete_annotation(self, annotation_id: int):
        """Delete an annotation."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="¿Eliminar esta anotación?",
        )
        response = dialog.run()
        dialog.destroy()

        if response == Gtk.ResponseType.YES:
            try:
                self.app.db.delete_annotation(annotation_id)
                self.load_entries()
            except DatabaseError as e:
                print(f"Failed to delete annotation: {e}", file=sys.stderr)

    def _on_annotation_youtrack_link(self, annotation_id: int):
        """Link annotation to YouTrack issue."""
        if YouTrackClient is None:
            self._show_error_dialog("Integración con YouTrack no disponible.")
            return
        if not self.app.config.youtrack_url or not self.app.config.youtrack_token:
            self._show_error_dialog("Configura YouTrack URL y Token en Configuración primero.")
            return

        try:
            client = YouTrackClient(self.app.config.youtrack_url, self.app.config.youtrack_token)
        except Exception as e:
            self._show_error_dialog(f"Error al crear cliente YouTrack: {e}")
            return

        annotation = self.app.db.get_annotation(annotation_id)
        current_issue_id = annotation.youtrack_issue_id if annotation else None

        dialog = YouTrackLinkDialog(self, client, current_issue_id)
        dialog.run()
        if dialog.selected_issue:
            try:
                self.app.db.update_annotation_youtrack_issue(annotation_id, dialog.selected_issue.id)
                self.load_entries()
            except DatabaseError as e:
                print(f"Failed to link annotation: {e}", file=sys.stderr)
        dialog.destroy()

    def _on_annotation_youtrack_log(self, annotation_id: int):
        """Log time for annotation to YouTrack."""
        annotation = self.app.db.get_annotation(annotation_id)
        if not annotation or not annotation.youtrack_issue_id:
            return

        # Default duration from annotation
        default_duration = format_duration(annotation.duration_minutes) if (format_duration and annotation.duration_minutes > 0) else "1h"
        default_desc = annotation.note or ""

        dialog = YouTrackWorkItemDialog(
            self, annotation.youtrack_issue_id, default_duration, default_desc
        )
        dialog.run()
        if dialog.submitted:
            try:
                minutes = parse_duration(dialog.get_duration_text())
            except ValueError as e:
                self._show_error_dialog(f"Duración inválida: {e}")
                dialog.destroy()
                return

            try:
                client = YouTrackClient(self.app.config.youtrack_url, self.app.config.youtrack_token)
                client.add_work_item(
                    annotation.youtrack_issue_id,
                    minutes=minutes,
                    description=dialog.get_description(),
                )
                self.app.db.update_annotation_imputed(annotation_id, True)
                self.load_entries()
            except YouTrackError as e:
                self._show_error_dialog(f"Error al imputar: {e}")
            except DatabaseError as e:
                print(f"Failed to update annotation: {e}", file=sys.stderr)
        dialog.destroy()

    def _on_youtrack_bulk_impute(self, entry_id: int):
        """Impute all annotations of an entry to YouTrack."""
        entry = next((e for e in self.app.entries if e.id == entry_id), None)
        if not entry:
            return

        annotations_to_impute = [a for a in entry.annotations if a.youtrack_issue_id and not a.imputed and a.duration_minutes > 0]
        if not annotations_to_impute:
            self._show_error_dialog("No hay anotaciones con issue vinculada y duración para imputar.")
            return

        try:
            client = YouTrackClient(self.app.config.youtrack_url, self.app.config.youtrack_token)
        except Exception as e:
            self._show_error_dialog(f"Error: {e}")
            return

        errors = []
        for annotation in annotations_to_impute:
            try:
                client.add_work_item(
                    annotation.youtrack_issue_id,
                    minutes=annotation.duration_minutes,
                    description=annotation.note or "",
                )
                self.app.db.update_annotation_imputed(annotation.id, True)
            except YouTrackError as e:
                errors.append(f"{annotation.youtrack_issue_id}: {e}")

        if errors:
            self._show_error_dialog(f"Errores en imputación:\n" + "\n".join(errors))
        else:
            self._show_info_dialog(f"✅ Imputadas {len(annotations_to_impute)} anotaciones a YouTrack")
        self.load_entries()

    def _show_info_dialog(self, message: str):
        """Show an info dialog."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text=message,
        )
        dialog.run()
        dialog.destroy()

    def _get_text_view_text(self, text_view: Gtk.TextView) -> str:
        """Extract text from a Gtk.TextView."""
        buffer = text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        return buffer.get_text(start, end, False)

    def _on_textview_key_press(self, event, entry_id: int, debouncer: Debouncer) -> bool:
        """Handle Ctrl+Enter to force immediate save."""
        # Check for Ctrl+Enter (Return or KP_Enter)
        is_enter = event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter)
        # Check for Control key - mask out other modifier bits
        is_ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if is_enter and is_ctrl:
            print(f"Ctrl+Enter detected for entry {entry_id}", file=sys.stderr)
            # Cancel pending debounce and save immediately
            debouncer.cancel()
            # Find the text_view for this entry
            text_view = None
            for child in self.app.entry_rows[entry_id].get_children():
                if isinstance(child, Gtk.TextView):
                    text_view = child
                    break
            if text_view:
                self._save_note_from_textview(entry_id, text_view)
            return True  # Stop propagation
        return False  # Let other handlers process

    def _save_note_from_textview(self, entry_id: int, text_view: Gtk.TextView):
        """Save note from TextView to database without rewriting the widget."""
        buffer = text_view.get_buffer()
        start = buffer.get_start_iter()
        end = buffer.get_end_iter()
        current_text = buffer.get_text(start, end, False)
        
        # Add timestamps to new lines that don't have them
        note_with_timestamps = _add_timestamp_to_note(current_text)
        
        # Save to database (do NOT rewrite the TextView to preserve cursor position)
        try:
            self.app.db.update_note(entry_id, note_with_timestamps)
        except DatabaseError as e:
            print(f"Failed to save note: {e}", file=sys.stderr)
            return
        
        for e in self.app.entries:
            if e.id == entry_id:
                e.note = note_with_timestamps
                break
        self._update_summary()

    def _confirm_delete(self, entry_id: int):
        """Show confirmation dialog before deleting."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="¿Eliminar esta entrada?",
        )
        response = dialog.run()
        dialog.destroy()

        if response == Gtk.ResponseType.YES:
            try:
                self.app.db.delete_entry(entry_id)
                self.load_entries()
            except DatabaseError as e:
                print(f"Failed to delete entry: {e}", file=sys.stderr)

    def _update_summary(self):
        """Update summary label counting entries and annotations."""
        total_entries = len(self.app.entries)
        total_annotations = sum(len(e.annotations) for e in self.app.entries)
        imputed_annotations = sum(
            sum(1 for a in e.annotations if a.imputed)
            for e in self.app.entries
        )
        pending_annotations = total_annotations - imputed_annotations
        self.summary_label.set_text(
            f"Entradas: {total_entries} | Anotaciones: {total_annotations} | "
            f"✅ Imputadas: {imputed_annotations} | ⏳ Pendientes: {pending_annotations}"
        )

    def _on_imputed_toggled(self, entry_id: int, imputed: bool):
        """Handle imputed checkbox toggle."""
        try:
            self.app.db.update_imputed(entry_id, imputed)
        except DatabaseError as e:
            print(f"Failed to update imputed status: {e}", file=sys.stderr)
            return
        for e in self.app.entries:
            if e.id == entry_id:
                e.imputed = imputed
                break
        self._update_summary()

    def _on_add_manual(self, _button):
        """Handle add manual entry button - adds a new annotation."""
        now = datetime.now()
        hour = now.hour
        hour_start = f"{hour:02d}:00"
        hour_end = f"{(hour + 1) % 24:02d}:00"

        today = now.strftime("%Y-%m-%d")
        try:
            existing = self.app.db.get_entry_for_interval(today, hour_start, hour_end)
        except DatabaseError as e:
            print(f"Failed to get entry: {e}", file=sys.stderr)
            existing = None

        # Always create a new annotation - don't show existing notes
        dialog = QuickNoteDialog(self, hour_start, hour_end, "")
        dialog.run()
        if dialog.saved:
            text = dialog.get_text()
            try:
                if existing:
                    # Add annotation to existing entry
                    self.app.db.create_annotation(
                        existing.id,
                        note=text,
                        imputed=dialog.imputed
                    )
                else:
                    # Create entry and first annotation
                    entry_id = self.app.db.create_entry(today, hour_start, hour_end)
                    self.app.db.create_annotation(
                        entry_id,
                        note=text,
                        imputed=dialog.imputed
                    )
                self.load_entries()
            except DatabaseError as e:
                print(f"Failed to save manual entry: {e}", file=sys.stderr)
        dialog.destroy()

    def _on_copy_summary(self, _button):
        """Copy daily summary to clipboard."""
        today = datetime.now().strftime("%Y-%m-%d")
        try:
            entries = self.app.db.get_entries_for_date(today)
        except DatabaseError as e:
            print(f"Failed to get entries for summary: {e}", file=sys.stderr)
            return
        
        summary = _format_summary(entries)
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(summary, -1)

        self.summary_label.set_text(f"{self.summary_label.get_text()}  |  📋 Resumen copiado!")
        GLib.timeout_add(2000, self._update_summary)

    def _on_settings(self, _button):
        """Open settings dialog."""
        dialog = SettingsDialog(self, self.app.config)
        dialog.run()
        dialog.destroy()

    def _on_youtrack_link(self, entry_id: int):
        """Open dialog to link entry to a YouTrack issue."""
        if YouTrackClient is None:
            self._show_error_dialog("Integración con YouTrack no disponible.")
            return
        
        if not self.app.config.youtrack_url or not self.app.config.youtrack_token:
            self._show_error_dialog("Configura YouTrack URL y Token en Configuración primero.")
            return

        try:
            client = YouTrackClient(self.app.config.youtrack_url, self.app.config.youtrack_token)
        except Exception as e:
            self._show_error_dialog(f"Error al crear cliente YouTrack: {e}")
            return

        entry = next((e for e in self.app.entries if e.id == entry_id), None)
        current_issue_id = entry.youtrack_issue_id if entry else None

        dialog = YouTrackLinkDialog(self, client, current_issue_id)
        dialog.run()
        if dialog.selected_issue:
            try:
                self.app.db.update_youtrack_issue(entry_id, dialog.selected_issue.id)
                self.load_entries()
            except DatabaseError as e:
                print(f"Failed to link issue: {e}", file=sys.stderr)
        dialog.destroy()

    def _on_youtrack_log_time(self, entry_id: int):
        """Open dialog to log time to YouTrack."""
        entry = next((e for e in self.app.entries if e.id == entry_id), None)
        if not entry or not entry.youtrack_issue_id:
            return

        # Calculate default duration from interval
        try:
            start_h, start_m = map(int, entry.hour_start.split(":"))
            end_h, end_m = map(int, entry.hour_end.split(":"))
            duration_min = (end_h * 60 + end_m) - (start_h * 60 + start_m)
            if duration_min <= 0:
                duration_min += 24 * 60
            default_duration = format_duration(duration_min) if format_duration else f"{duration_min}m"
        except (ValueError, AttributeError):
            default_duration = "1h"

        default_desc = entry.note or ""
        # Strip timestamps from description
        lines = [line.split("] ", 1)[-1] if "] " in line else line for line in default_desc.split("\n")]
        default_desc = " ".join(lines).strip()[:100]

        dialog = YouTrackWorkItemDialog(self, entry.youtrack_issue_id, default_duration, default_desc)
        dialog.run()
        if dialog.submitted:
            try:
                minutes = parse_duration(dialog.get_duration_text())
            except ValueError as e:
                self._show_error_dialog(f"Duración inválida: {e}")
                dialog.destroy()
                return

            try:
                client = YouTrackClient(self.app.config.youtrack_url, self.app.config.youtrack_token)
                client.add_work_item(
                    entry.youtrack_issue_id,
                    minutes=minutes,
                    description=dialog.get_description(),
                )
                # Mark as imputed locally
                self.app.db.update_imputed(entry_id, True)
                self.load_entries()
            except YouTrackError as e:
                self._show_error_dialog(f"Error al imputar: {e}")
            except DatabaseError as e:
                print(f"Failed to update imputed status: {e}", file=sys.stderr)
        dialog.destroy()

    def _show_error_dialog(self, message: str):
        """Show a simple error dialog."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=message,
        )
        dialog.run()
        dialog.destroy()


class TimeTrackerApp(Gtk.Application):
    """Main application class."""

    def __init__(self):
        super().__init__(application_id="com.bitmachin.timetracker")
        self.db = Database()
        self.config = load_config()
        self.entries: list[Entry] = []
        self.entry_rows: dict[int, Gtk.Box] = {}
        self.debouncers: dict[int, Debouncer] = {}
        self.indicator = None
        self._window = None

    def do_startup(self):
        """Called once at application startup."""
        Gtk.Application.do_startup(self)
        Notify.init("TimeTracker")
        self._setup_indicator()

    def do_activate(self):
        """Called when the application is activated."""
        if self._window is None:
            self._window = TimeTrackerWindow(self)
        else:
            # Window exists, just reload entries and show it
            self._window.load_entries()

        # Force window to front even if hidden/minimized
        self._window.present()
        self._window.show()
        self._window.deiconify()
        self._window.grab_focus()

    def _setup_indicator(self):
        """Create system tray icon using AppIndicator."""
        if not HAS_APPINDICATOR:
            return

        self.indicator = AppIndicator3.Indicator.new(
            "timetracker",
            "appointment-soon",
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_title("TimeTracker")

        menu = self._build_tray_menu()
        self.indicator.set_menu(menu)

    def _build_tray_menu(self):
        """Build the tray icon context menu."""
        menu = Gtk.Menu()

        item_open = Gtk.MenuItem(label="Abrir TimeTracker")
        item_open.connect("activate", lambda _item: self.do_activate())
        menu.append(item_open)

        item_copy = Gtk.MenuItem(label="📋 Copiar resumen del día")
        item_copy.connect("activate", self._on_tray_copy)
        menu.append(item_copy)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Salir")
        item_quit.connect("activate", lambda _item: self.quit())
        menu.append(item_quit)

        menu.show_all()
        return menu

    def _on_tray_copy(self, _item):
        """Copy summary from tray menu."""
        today = datetime.now().strftime("%Y-%m-%d")
        try:
            entries = self.db.get_entries_for_date(today)
        except DatabaseError as e:
            print(f"Failed to get entries for tray summary: {e}", file=sys.stderr)
            return
        
        summary = _format_summary(entries)
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(summary, -1)


def main():
    app = TimeTrackerApp()
    app.run(sys.argv)


if __name__ == "__main__":
    main()
