"""FIC6 grid parsing, safe patching, and clipboard-ready TSV output."""

from __future__ import annotations

from dataclasses import dataclass
import csv
import io
import math


@dataclass
class MapGrid:
    values: list[list[float]]

    @property
    def rows(self) -> int:
        return len(self.values)

    @property
    def columns(self) -> int:
        return len(self.values[0]) if self.values else 0


def _delimiter(text: str) -> str:
    first = next((line for line in text.splitlines() if line.strip()), "")
    if "\t" in first:
        return "\t"
    if "," in first:
        return ","
    return " "


def parse_grid(text: str) -> MapGrid:
    """Parse a rectangular numeric FIC table copied as TSV, CSV, or spaces."""
    text = text.strip()
    if not text:
        raise ValueError("Paste a numeric map first.")
    delimiter = _delimiter(text)
    if delimiter == " ":
        rows = [line.split() for line in text.splitlines() if line.strip()]
    else:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    cleaned: list[list[float]] = []
    for row_number, row in enumerate(rows, start=1):
        if not row or all(not cell.strip() for cell in row):
            continue
        try:
            cleaned.append([float(cell.strip()) for cell in row if cell.strip() != ""])
        except ValueError as exc:
            raise ValueError(f"Row {row_number} contains a non-numeric value.") from exc
    if not cleaned or not cleaned[0]:
        raise ValueError("No numeric map values were found.")
    width = len(cleaned[0])
    if any(len(row) != width for row in cleaned):
        raise ValueError("The pasted map is not rectangular.")
    return MapGrid(cleaned)


def apply_cell_deltas(
    grid: MapGrid,
    deltas: dict[tuple[int, int], float],
    *,
    minimum: float = -100.0,
    maximum: float = 100.0,
) -> MapGrid:
    """Add percentage-point deltas without touching unobserved cells."""
    result = [row[:] for row in grid.values]
    for (row, column), delta in deltas.items():
        if not (0 <= row < grid.rows and 0 <= column < grid.columns):
            raise IndexError(f"Cell ({row}, {column}) is outside the {grid.rows}x{grid.columns} map.")
        result[row][column] = min(maximum, max(minimum, result[row][column] + delta))
    return MapGrid(result)


def format_number(value: float, decimals: int = 1) -> str:
    if not math.isfinite(value):
        return ""
    rendered = f"{value:.{decimals}f}"
    return rendered.rstrip("0").rstrip(".") if "." in rendered else rendered


def to_tsv(grid: MapGrid, decimals: int = 1) -> str:
    return "\n".join("\t".join(format_number(value, decimals) for value in row) for row in grid.values)
