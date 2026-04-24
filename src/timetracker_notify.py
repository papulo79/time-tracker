#!/usr/bin/env python3
"""Notification script for TimeTracker — invoked by systemd timer."""

import os
import sys
import subprocess
from datetime import datetime, timedelta

# Ensure src is importable when run standalone
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from db import Database
from config import load_config


def get_previous_interval(now: datetime, interval_minutes: int) -> tuple:
    """Return (hour_start, hour_end) for the previous interval."""
    current_minutes = now.hour * 60 + now.minute
    previous_interval_end = (current_minutes // interval_minutes) * interval_minutes
    previous_interval_start = previous_interval_end - interval_minutes

    start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=previous_interval_start)
    end_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=previous_interval_end)

    hour_start = start_dt.strftime("%H:%M")
    hour_end = end_dt.strftime("%H:%M")
    return hour_start, hour_end


def should_notify(now: datetime, config) -> bool:
    """Check if current time is within work hours and work days."""
    # Check work days
    day_name = now.strftime("%A").lower()
    if day_name not in config.work_days:
        return False

    # Legacy skip_weekends support
    if config.skip_weekends and day_name in ("saturday", "sunday"):
        return False

    # Check work hours
    current_time = now.strftime("%H:%M")
    if current_time < config.workday_start or current_time > config.workday_end:
        return False

    return True


def is_workday_end(now: datetime, config) -> bool:
    """Check if current time is exactly at workday_end."""
    current_time = now.strftime("%H:%M")
    return current_time == config.workday_end


def is_notification_time(now: datetime, interval_minutes: int) -> bool:
    """Check if current minute aligns with the notification interval.
    
    For example, with interval_minutes=60, returns True only at :00.
    With interval_minutes=30, returns True at :00 and :30.
    """
    current_minutes = now.hour * 60 + now.minute
    return current_minutes % interval_minutes == 0


def show_notification(hour_start: str, hour_end: str, timeout: int = 0, is_end_of_day: bool = False) -> None:
    """Show a persistent GNOME notification using libnotify."""
    try:
        import gi
        gi.require_version("Notify", "0.7")
        from gi.repository import Notify
    except ImportError:
        print("libnotify not available", file=sys.stderr)
        return

    Notify.init("TimeTracker")
    
    if is_end_of_day:
        summary = f"🏁 Fin de jornada — {hour_start} a {hour_end}"
        message = "¡Se acabó el día! Imputa la última franja antes de irte."
    else:
        summary = f"⏰ Imputa la hora — {hour_start} a {hour_end}"
        message = "¿Qué has hecho en la última hora?"
    
    n = Notify.Notification.new(
        summary,
        message,
        "appointment-soon",
    )
    n.set_urgency(Notify.Urgency.CRITICAL)
    n.set_timeout(timeout)
    n.add_action("open", "Anotar ahora", lambda *_: open_main_app(), None)
    n.show()


def open_main_app() -> None:
    """Launch the main TimeTracker application."""
    main_script = os.path.join(SCRIPT_DIR, "timetracker.py")
    subprocess.Popen([sys.executable, main_script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> None:
    config = load_config()
    now = datetime.now()

    if not should_notify(now, config):
        print("Outside work hours or non-working day. Skipping notification.")
        return

    # Check if this is the end of the workday
    end_of_day = is_workday_end(now, config)
    
    # Only notify at regular intervals or at end of day
    if not end_of_day and not is_notification_time(now, config.interval_minutes):
        print("Not a notification interval. Skipping.")
        return
    
    if end_of_day:
        # For end of day, use the last partial interval
        # workday_end might be 16:20, so the interval is from the previous
        # aligned interval start to workday_end
        current_minutes = now.hour * 60 + now.minute
        previous_interval_start = (current_minutes // config.interval_minutes) * config.interval_minutes
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=previous_interval_start)
        hour_start = start_dt.strftime("%H:%M")
        hour_end = now.strftime("%H:%M")
    else:
        hour_start, hour_end = get_previous_interval(now, config.interval_minutes)
    
    today = now.strftime("%Y-%m-%d")

    db = Database()
    db.get_or_create_entry_for_interval(today, hour_start, hour_end)

    show_notification(hour_start, hour_end, timeout=config.notification_timeout_seconds * 1000, is_end_of_day=end_of_day)
    
    # Always open the main app so it's visible even if minimized to tray
    open_main_app()


if __name__ == "__main__":
    main()
