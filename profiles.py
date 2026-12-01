"""Vehicle profiles and persistent application settings."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path


VERSION = "4.8.0-dev"
APP_NAME = "FIC6 Log Studio 4"


@dataclass(frozen=True)
class VehicleProfile:
    profile_id: str
    name: str
    atmospheric_psia: float = 14.7
    boost_target_afr: float | None = None
    notes: str = ""


BUILT_IN_PROFILES = (
    VehicleProfile(
        "generic",
        "Generic FIC6 / Torque",
        notes="Neutral defaults. Enter a target AFR only when you have established one for the vehicle.",
    ),
    VehicleProfile(
        "turbo_scion_xa_example",
        "Turbo Scion xA example",
        boost_target_afr=11.8,
        notes=(
            "Bundled example based on the development vehicle. The 11.8 AFR value is "
            "an editable analysis target, not a universal safe target."
        ),
    ),
)


def config_dir() -> Path:
    base = os.environ.get("APPDATA")
    return (Path(base) / "FIC6LogStudio4") if base else (Path.home() / ".fic6_log_studio4")


def settings_path() -> Path:
    return config_dir() / "settings.json"


def profile_by_id(profile_id: str) -> VehicleProfile:
    return next((p for p in BUILT_IN_PROFILES if p.profile_id == profile_id), BUILT_IN_PROFILES[0])


def load_settings() -> dict:
    defaults = {
        "profile_id": "generic",
        "theme": "dark",
        "advanced_output": "",
        "table_preset": "Studio dark",
        "table_colors": {},
        "table_heatmap": True,
    }
    try:
        payload = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            payload.pop("last_folder", None)
            defaults.update(payload)
    except (OSError, ValueError):
        pass
    return defaults


def save_settings(settings: dict) -> None:
    target = settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def profiles_as_dicts() -> list[dict]:
    return [asdict(profile) for profile in BUILT_IN_PROFILES]
