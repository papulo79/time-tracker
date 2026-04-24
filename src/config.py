"""Configuration module for TimeTracker."""

import json
import os
import re
import sys
from dataclasses import dataclass, asdict, field
from typing import List

DEFAULT_CONFIG_PATH = os.path.expanduser("~/.config/timetracker/config.json")

_VALID_DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


@dataclass
class Config:
    interval_minutes: int = 60
    notification_timeout_seconds: int = 0
    sound_enabled: bool = True
    workday_start: str = "08:00"
    workday_end: str = "18:00"
    skip_weekends: bool = True
    work_days: List[str] = field(default_factory=lambda: ["monday", "tuesday", "wednesday", "thursday", "friday"])
    minimize_to_tray: bool = True
    youtrack_url: str = ""
    youtrack_token: str = ""

    def __post_init__(self):
        # Validate and correct values
        if not (15 <= self.interval_minutes <= 240) or self.interval_minutes % 15 != 0:
            print(f"Invalid interval_minutes: {self.interval_minutes}, using default 60", file=sys.stderr)
            self.interval_minutes = 60
        
        for attr in ("workday_start", "workday_end"):
            value = getattr(self, attr)
            if not _TIME_RE.match(value):
                print(f"Invalid {attr}: {value}, using default", file=sys.stderr)
                setattr(self, attr, "08:00" if attr == "workday_start" else "18:00")
        
        # Ensure workday_start < workday_end
        if self.workday_start >= self.workday_end:
            print(f"workday_start ({self.workday_start}) must be before workday_end ({self.workday_end}), using defaults", file=sys.stderr)
            self.workday_start = "08:00"
            self.workday_end = "18:00"
        
        # Validate work_days
        valid_days = [d for d in self.work_days if d in _VALID_DAYS]
        if len(valid_days) != len(self.work_days):
            invalid = set(self.work_days) - _VALID_DAYS
            print(f"Invalid work_days: {invalid}, filtering", file=sys.stderr)
        if not valid_days:
            print("No valid work_days, using default", file=sys.stderr)
            valid_days = ["monday", "tuesday", "wednesday", "thursday", "friday"]
        self.work_days = valid_days

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        return cls(
            interval_minutes=data.get("interval_minutes", 60),
            notification_timeout_seconds=data.get("notification_timeout_seconds", 0),
            sound_enabled=data.get("sound_enabled", True),
            workday_start=data.get("workday_start", "08:00"),
            workday_end=data.get("workday_end", "18:00"),
            skip_weekends=data.get("skip_weekends", True),
            work_days=data.get("work_days", ["monday", "tuesday", "wednesday", "thursday", "friday"]),
            minimize_to_tray=data.get("minimize_to_tray", True),
            youtrack_url=data.get("youtrack_url", ""),
            youtrack_token=data.get("youtrack_token", ""),
        )


def load_config(config_path: str = DEFAULT_CONFIG_PATH) -> Config:
    if not os.path.exists(config_path):
        os.makedirs(os.path.dirname(config_path), exist_ok=True)
        config = Config()
        save_config(config, config_path)
        return config
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"Corrupted config file, creating default: {e}", file=sys.stderr)
        config = Config()
        save_config(config, config_path)
        return config
    except OSError as e:
        print(f"Cannot read config file: {e}", file=sys.stderr)
        return Config()
    return Config.from_dict(data)


def save_config(config: Config, config_path: str = DEFAULT_CONFIG_PATH) -> None:
    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config.to_dict(), f, indent=2, ensure_ascii=False)
