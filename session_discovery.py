"""Automatic FIC6/Torque log discovery and timestamp-based pairing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import re

import pandas as pd

from analyzer import canonical_torque


FIC_NAME = re.compile(
    r"log\s+(?P<month>\d{1,2})_(?P<day>\d{1,2})_(?P<year>\d{4})\s+"
    r"(?P<hour>\d{1,2})_(?P<minute>\d{1,2})_(?P<second>\d{1,2})",
    re.IGNORECASE,
)


@dataclass
class LogWindow:
    path: Path
    start: datetime
    end: datetime


@dataclass
class SessionPair:
    fic_path: Path
    torque_path: Path
    fic_start: datetime
    fic_end: datetime
    torque_start: datetime
    torque_end: datetime
    overlap_s: float
    confidence: str

    @property
    def label(self) -> str:
        return f"{self.fic_start:%Y-%m-%d %H:%M:%S} — {self.fic_path.name}"


def _fic_duration(path: Path) -> float:
    frame = pd.read_csv(path, sep="\t", usecols=[0], engine="python")
    values = pd.to_numeric(frame.iloc[:, 0], errors="coerce").dropna()
    if values.empty:
        raise ValueError("No elapsed-time values")
    return float(values.max() - values.min())


def fic_window(path: Path) -> LogWindow:
    match = FIC_NAME.search(path.stem)
    if not match:
        raise ValueError("FIC6 filename does not contain its stop timestamp")
    end = datetime(**{key: int(value) for key, value in match.groupdict().items()})
    duration = _fic_duration(path)
    return LogWindow(path, end - timedelta(seconds=duration), end)


def torque_window(path: Path) -> LogWindow:
    torque = canonical_torque(path)
    return LogWindow(path, torque["time"].iloc[0].to_pydatetime(), torque["time"].iloc[-1].to_pydatetime())


def _looks_like(path: Path, needles: tuple[str, ...]) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:4096].lower()
    except OSError:
        return False
    return all(needle in head for needle in needles)


def discover_logs(folder: str | Path, recursive: bool = True) -> tuple[list[Path], list[Path]]:
    root = Path(folder)
    iterator = root.rglob if recursive else root.glob
    fic = [p for p in iterator("*.txt") if _looks_like(p, ("engine speed", "fuel trim"))]
    torque = [
        p for p in iterator("*.csv")
        if _looks_like(p, ("engine rpm",)) and ("tracklog" in p.name.lower() or _looks_like(p, ("device time",)))
    ]
    return sorted(fic), sorted(torque)


def pair_sessions(folder: str | Path, recursive: bool = True) -> tuple[list[SessionPair], list[str]]:
    fic_paths, torque_paths = discover_logs(folder, recursive)
    warnings: list[str] = []
    fic_windows: list[LogWindow] = []
    torque_windows: list[LogWindow] = []
    for path in fic_paths:
        try:
            fic_windows.append(fic_window(path))
        except Exception as exc:
            warnings.append(f"Skipped {path.name}: {exc}")
    for path in torque_paths:
        try:
            torque_windows.append(torque_window(path))
        except Exception as exc:
            warnings.append(f"Skipped {path.name}: {exc}")

    pairs: list[SessionPair] = []
    for fic in fic_windows:
        candidates = []
        for torque in torque_windows:
            overlap = max(0.0, (min(fic.end, torque.end) - max(fic.start, torque.start)).total_seconds())
            gap = max(0.0, (max(fic.start, torque.start) - min(fic.end, torque.end)).total_seconds())
            candidates.append((overlap, -gap, torque))
        if not candidates:
            warnings.append(f"No Torque log found for {fic.path.name}.")
            continue
        overlap, negative_gap, torque = max(candidates, key=lambda item: (item[0], item[1]))
        duration = max(1.0, (fic.end - fic.start).total_seconds())
        ratio = overlap / duration
        gap = -negative_gap
        confidence = "high" if ratio >= 0.70 else ("medium" if overlap > 10 or gap <= 30 else "low")
        if confidence == "low":
            warnings.append(f"Low-confidence timestamp match for {fic.path.name}.")
        slice_start = max(torque.start, fic.start - timedelta(seconds=15))
        slice_end = min(torque.end, fic.end + timedelta(seconds=15))
        pairs.append(SessionPair(
            fic.path, torque.path, fic.start, fic.end, slice_start, slice_end, overlap, confidence
        ))
    return sorted(pairs, key=lambda pair: pair.fic_start), warnings
