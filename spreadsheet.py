"""Canvas-based spreadsheet widget with fixed headers and configurable colors."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

import pandas as pd

from map_tools import MapGrid, format_number, parse_grid


COLOR_PRESETS = {
    "Studio dark": {
        "header_bg": "#17263a", "header_fg": "#f4f8fc", "grid": "#30445a",
        "neutral": "#101a28", "low": "#087f8c", "high": "#e76f51",
        "selection": "#43d9c0", "text": "#10202d",
    },
    "Studio light": {
        "header_bg": "#dce8f2", "header_fg": "#17212b", "grid": "#aebfce",
        "neutral": "#f8fbfd", "low": "#3aa7b8", "high": "#ef8354",
        "selection": "#087f8c", "text": "#17212b",
    },
    "Blue / red": {
        "header_bg": "#263a5a", "header_fg": "#ffffff", "grid": "#526170",
        "neutral": "#f4f5f7", "low": "#3b82f6", "high": "#ef4444",
        "selection": "#fbbf24", "text": "#111827",
    },
    "Green / red": {
        "header_bg": "#24352c", "header_fg": "#ffffff", "grid": "#59655e",
        "neutral": "#f4f5f7", "low": "#22c55e", "high": "#ef4444",
        "selection": "#f59e0b", "text": "#111827",
    },
    "Purple / gold": {
        "header_bg": "#342653", "header_fg": "#ffffff", "grid": "#665a78",
        "neutral": "#f7f5fa", "low": "#8b5cf6", "high": "#f59e0b",
        "selection": "#22d3ee", "text": "#111827",
    },
    "Monochrome": {
        "header_bg": "#333333", "header_fg": "#ffffff", "grid": "#888888",
        "neutral": "#f5f5f5", "low": "#d4d4d4", "high": "#525252",
        "selection": "#0ea5e9", "text": "#111111",
    },
}


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[index:index + 2], 16) for index in (0, 2, 4))


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{max(0, min(255, channel)):02x}" for channel in rgb)


def blend(start: str, end: str, amount: float) -> str:
    amount = max(0.0, min(1.0, amount))
    a, b = _rgb(start), _rgb(end)
    return _hex(tuple(round(left + (right - left) * amount) for left, right in zip(a, b)))


def contrast_text(background: str, preferred: str) -> str:
    red, green, blue = _rgb(background)
    luminance = (0.299 * red + 0.587 * green + 0.114 * blue) / 255
    return "#ffffff" if luminance < 0.45 else preferred


class SpreadsheetGrid(ttk.Frame):
    """A small-data spreadsheet with fixed headers, selection, sorting, and editing."""

    def __init__(
        self,
        parent,
        *,
        colors: dict | None = None,
        editable: bool = False,
        heatmap: bool = True,
        corner_label: str = "#",
        stretch_columns: bool = True,
    ):
        super().__init__(parent)
        self.colors = dict(COLOR_PRESETS["Studio dark"])
        if colors:
            self.colors.update(colors)
        self.editable = editable
        self.heatmap = heatmap
        self.stretch_columns = stretch_columns
        self.corner_label = corner_label
        self.touch_mode = False
        self.font_size = 9
        self.mono_font_size = 9
        self.headers: list[str] = []
        self.row_headers: list[str] = []
        self.values: list[list[object]] = []
        self.column_widths: list[int] = []
        self.base_column_widths: list[int] = []
        self.row_height = 27
        self.header_height = 31
        self.row_header_width = 88
        self.selection_start: tuple[int, int] | None = None
        self.selection_end: tuple[int, int] | None = None
        self.sort_column: int | None = None
        self.sort_reverse = False
        self._editor = None

        self.corner = tk.Canvas(self, height=self.header_height, width=self.row_header_width, highlightthickness=0)
        self.column_header = tk.Canvas(self, height=self.header_height, highlightthickness=0)
        self.row_header = tk.Canvas(self, width=self.row_header_width, highlightthickness=0)
        self.body = tk.Canvas(self, highlightthickness=0)
        self.x_scroll = ttk.Scrollbar(self, orient="horizontal", command=self._xview)
        self.y_scroll = ttk.Scrollbar(self, orient="vertical", command=self._yview)

        self.corner.grid(row=0, column=0, sticky="nsew")
        self.column_header.grid(row=0, column=1, sticky="nsew")
        self.row_header.grid(row=1, column=0, sticky="nsew")
        self.body.grid(row=1, column=1, sticky="nsew")
        self.y_scroll.grid(row=1, column=2, sticky="ns")
        self.x_scroll.grid(row=2, column=1, sticky="ew")
        self.rowconfigure(1, weight=1)
        self.columnconfigure(1, weight=1)
        self.body.configure(xscrollcommand=self.x_scroll.set, yscrollcommand=self.y_scroll.set)

        self.column_header.bind("<Button-1>", self._header_clicked)
        self.body.bind("<Button-1>", self._selection_begin)
        self.body.bind("<B1-Motion>", self._selection_drag)
        self.body.bind("<Double-Button-1>", self._begin_edit)
        self.body.bind("<Control-c>", lambda _event: self.copy_selection())
        self.body.bind("<Control-C>", lambda _event: self.copy_selection())
        self.body.bind("<Control-a>", lambda _event: self.select_all())
        self.body.bind("<Control-A>", lambda _event: self.select_all())
        self.body.bind("<Control-v>", self._paste)
        self.body.bind("<Control-V>", self._paste)
        self.body.bind("<MouseWheel>", self._mousewheel)
        self.body.bind("<Configure>", self._body_configured)
        self.row_header.bind("<MouseWheel>", self._mousewheel)
        self.body.configure(takefocus=True)
        self.redraw()

    def set_colors(self, colors: dict):
        self.colors = dict(colors)
        self.redraw()

    def set_heatmap(self, enabled: bool):
        self.heatmap = bool(enabled)
        self.redraw()

    def set_touch_mode(self, enabled: bool):
        """Increase cell targets and type without applying a global DPI multiplier."""
        enabled = bool(enabled)
        self.touch_mode = enabled
        self.font_size = 11 if enabled else 9
        self.mono_font_size = 11 if enabled else 9
        self.row_height = 36 if enabled else 27
        self.header_height = 40 if enabled else 31
        self.corner.configure(height=self.header_height)
        self.column_header.configure(height=self.header_height)
        self._calculate_widths()
        self.redraw()

    def set_dataframe(self, frame: pd.DataFrame, *, row_headers=None, corner_label="#"):
        display = frame.copy()
        self.headers = [self._friendly_header(column) for column in display.columns]
        self.values = display.astype(object).where(pd.notna(display), "").values.tolist()
        self.row_headers = (
            [str(value) for value in row_headers]
            if row_headers is not None
            else [str(index + 1) for index in range(len(self.values))]
        )
        self.corner_label = corner_label
        self.selection_start = self.selection_end = None
        self._calculate_widths()
        self.redraw()

    def set_matrix(self, values, *, headers=None, row_headers=None, corner_label="#"):
        self.values = [list(row) for row in values]
        width = max((len(row) for row in self.values), default=0)
        self.headers = [str(value) for value in (headers or range(1, width + 1))]
        self.row_headers = [
            str(value) for value in (row_headers or range(1, len(self.values) + 1))
        ]
        self.corner_label = corner_label
        self.selection_start = self.selection_end = None
        self._calculate_widths()
        self.redraw()

    def clear(self, message: str = "No table loaded"):
        self.headers = []
        self.row_headers = []
        self.values = []
        self.column_widths = []
        self.base_column_widths = []
        self.selection_start = self.selection_end = None
        self.redraw()
        self.body.create_text(
            20, 20, anchor="nw", text=message, fill=self.colors["grid"],
            font=("Segoe UI", self.font_size),
        )

    def _calculate_widths(self):
        widths = []
        for column, header in enumerate(self.headers):
            samples = [str(row[column]) for row in self.values[:200] if column < len(row)]
            longest = max([len(str(header)), *(len(sample) for sample in samples)], default=8)
            minimum, maximum, character = ((92, 250, 8) if self.touch_mode else (76, 210, 7))
            widths.append(max(minimum, min(maximum, 14 + longest * character)))
        self.column_widths = widths
        self.base_column_widths = widths[:]
        self._fit_columns()
        row_longest = max([len(self.corner_label), *(len(value) for value in self.row_headers[:200])], default=4)
        if self.touch_mode:
            self.row_header_width = max(88, min(180, 22 + row_longest * 8))
        else:
            self.row_header_width = max(72, min(150, 18 + row_longest * 7))
        self.corner.configure(width=self.row_header_width)
        self.row_header.configure(width=self.row_header_width)

    def _column_stats(self):
        stats = []
        for column in range(len(self.headers)):
            numeric = []
            for row in self.values:
                if column >= len(row):
                    continue
                try:
                    value = float(row[column])
                    if math.isfinite(value):
                        numeric.append(value)
                except (TypeError, ValueError):
                    continue
            if not numeric:
                stats.append(None)
            else:
                low, high = min(numeric), max(numeric)
                center = 0.0 if low < 0 < high else low
                stats.append((low, center, high))
        return stats

    @staticmethod
    def _friendly_header(value) -> str:
        replacements = {
            "map_cell_psia": "MAP cell · PSIA",
            "map_cell_rpm": "RPM cell",
            "fic_samples": "FIC samples",
            "native_samples": "Native samples",
            "median_afr": "Median AFR",
            "afr_p10": "AFR P10 · rich tail",
            "afr_p90": "AFR P90 · lean tail",
            "ecu_timing_p10": "ECU timing P10 · retarded tail",
            "ecu_timing_p90": "ECU timing P90 · advanced tail",
            "estimated_timing_p10_deg": "Estimated timing P10 · retarded tail",
            "estimated_timing_p90_deg": "Estimated timing P90 · advanced tail",
            "mean_map_psia": "Mean MAP · PSIA",
            "knock_feedback_counts": "Knock feedback · counts",
            "median_knock_feedback_counts": "Median knock feedback · counts",
            "knock_feedback_p10": "Knock feedback P10 · lower tail",
            "knock_feedback_p90": "Knock feedback P90 · upper tail",
            "maximum_knock_sensor_v": "Maximum knock-sensor voltage · V",
            "median_iat_c": "Median intake-air temperature · °C",
            "maximum_iat_c": "Maximum intake-air temperature · °C",
            "fuel_rail_pressure_psi": "Fuel-rail pressure · psi",
            "median_fuel_rail_pressure_psi": "Median fuel-rail pressure · psi",
            "minimum_fuel_rail_pressure_psi": "Minimum fuel-rail pressure · psi",
            "mean_rpm": "Mean RPM",
            "median_ltft": "Median LTFT",
            "median_stft": "Median STFT",
            "median_total_trim": "Median total trim",
            "suggested_maf_delta_points": "Suggested MAF Δ",
            "suggested_fuel_delta_percent": "Suggested fuel Δ %",
            "peak_boost_psig": "Peak boost · PSIG",
            "duration_s": "Duration · s",
            "start_time": "Start time",
            "end_time": "End time",
            "injector_duty_pct": "Injector duty · %",
            "peak_injector_duty_pct": "Peak injector duty · %",
        }
        key = str(value)
        if key in replacements:
            return replacements[key]
        words = key.replace("_pct", " %").replace("_s", " · s").replace("_", " ").split()
        acronyms = {"afr", "rpm", "maf", "map", "ltft", "stft", "ecu", "fic", "o2", "psia", "psig"}
        return " ".join(word.upper() if word.lower() in acronyms else word.capitalize() for word in words)

    def _fit_columns(self):
        if not self.stretch_columns or not self.base_column_widths:
            self.column_widths = self.base_column_widths[:]
            return
        available = max(0, self.body.winfo_width() - 2)
        base_total = sum(self.base_column_widths)
        if available <= base_total:
            self.column_widths = self.base_column_widths[:]
            return
        extra = (available - base_total) // len(self.base_column_widths)
        self.column_widths = [min(260, width + extra) for width in self.base_column_widths]

    def _body_configured(self, _event=None):
        previous = self.column_widths[:]
        self._fit_columns()
        if self.column_widths != previous:
            self.redraw()

    def _cell_background(self, row: int, column: int, stats) -> str:
        neutral = self.colors["neutral"]
        if not self.heatmap or column >= len(stats) or stats[column] is None:
            return blend(neutral, self.colors["grid"], 0.06 if row % 2 else 0.0)
        try:
            value = float(self.values[row][column])
            if not math.isfinite(value):
                return neutral
        except (TypeError, ValueError, IndexError):
            return neutral
        low, center, high = stats[column]
        if high == low:
            return neutral
        if value < center:
            amount = (center - value) / max(1e-9, center - low)
            return blend(neutral, self.colors["low"], amount * 0.82)
        amount = (value - center) / max(1e-9, high - center)
        return blend(neutral, self.colors["high"], amount * 0.82)

    def redraw(self):
        for canvas in (self.corner, self.column_header, self.row_header, self.body):
            canvas.delete("all")
            canvas.configure(bg=self.colors["neutral"])
        total_width = sum(self.column_widths)
        total_height = len(self.values) * self.row_height
        self.column_header.configure(scrollregion=(0, 0, total_width, self.header_height))
        self.row_header.configure(scrollregion=(0, 0, self.row_header_width, total_height))
        self.body.configure(scrollregion=(0, 0, total_width, total_height))

        header_bg, header_fg, grid = (
            self.colors["header_bg"], self.colors["header_fg"], self.colors["grid"]
        )
        self.corner.create_rectangle(0, 0, self.row_header_width, self.header_height, fill=header_bg, outline=grid)
        self.corner.create_text(
            self.row_header_width / 2, self.header_height / 2,
            text=self.corner_label, fill=header_fg,
            font=("Segoe UI Semibold", self.font_size),
        )
        x = 0
        for column, header in enumerate(self.headers):
            width = self.column_widths[column]
            label = str(header)
            if self.sort_column == column:
                label += "  " + ("▼" if self.sort_reverse else "▲")
            self.column_header.create_rectangle(x, 0, x + width, self.header_height, fill=header_bg, outline=grid)
            self.column_header.create_text(
                x + 7, self.header_height / 2, anchor="w", text=label,
                fill=header_fg, font=("Segoe UI Semibold", self.font_size),
            )
            x += width

        stats = self._column_stats()
        for row, values in enumerate(self.values):
            y = row * self.row_height
            self.row_header.create_rectangle(
                0, y, self.row_header_width, y + self.row_height, fill=header_bg, outline=grid
            )
            label = self.row_headers[row] if row < len(self.row_headers) else str(row + 1)
            self.row_header.create_text(
                self.row_header_width - 7, y + self.row_height / 2,
                anchor="e", text=label, fill=header_fg,
                font=("Segoe UI", self.font_size),
            )
            x = 0
            for column in range(len(self.headers)):
                width = self.column_widths[column]
                background = self._cell_background(row, column, stats)
                selected = self._is_selected(row, column)
                outline = self.colors["selection"] if selected else grid
                line_width = 2 if selected else 1
                self.body.create_rectangle(
                    x, y, x + width, y + self.row_height,
                    fill=background, outline=outline, width=line_width,
                )
                value = values[column] if column < len(values) else ""
                rendered = self._render_value(value)
                self.body.create_text(
                    x + width - 7, y + self.row_height / 2, anchor="e",
                    text=rendered, fill=contrast_text(background, self.colors["text"]),
                    font=("Consolas", self.mono_font_size),
                )
                x += width

    @staticmethod
    def _render_value(value) -> str:
        if value == "" or value is None:
            return ""
        if isinstance(value, float):
            return format_number(value, 3)
        return str(value)

    def _xview(self, *args):
        self.body.xview(*args)
        self.column_header.xview(*args)

    def _yview(self, *args):
        self.body.yview(*args)
        self.row_header.yview(*args)

    def _mousewheel(self, event):
        self._yview("scroll", int(-event.delta / 120), "units")
        return "break"

    def _event_cell(self, event) -> tuple[int, int] | None:
        x, y = self.body.canvasx(event.x), self.body.canvasy(event.y)
        if y < 0:
            return None
        row = int(y // self.row_height)
        if not (0 <= row < len(self.values)):
            return None
        running = 0
        for column, width in enumerate(self.column_widths):
            if running <= x < running + width:
                return row, column
            running += width
        return None

    def _selection_begin(self, event):
        self.body.focus_set()
        cell = self._event_cell(event)
        if cell:
            self.selection_start = self.selection_end = cell
            self.redraw()

    def _selection_drag(self, event):
        cell = self._event_cell(event)
        if cell and self.selection_start:
            self.selection_end = cell
            self.redraw()

    def _is_selected(self, row, column):
        if not self.selection_start or not self.selection_end:
            return False
        row_min, row_max = sorted((self.selection_start[0], self.selection_end[0]))
        col_min, col_max = sorted((self.selection_start[1], self.selection_end[1]))
        return row_min <= row <= row_max and col_min <= column <= col_max

    def select_all(self):
        if self.values and self.headers:
            self.selection_start = (0, 0)
            self.selection_end = (len(self.values) - 1, len(self.headers) - 1)
            self.redraw()
        return "break"

    def selected_tsv(self):
        if not self.selection_start or not self.selection_end:
            return ""
        row_min, row_max = sorted((self.selection_start[0], self.selection_end[0]))
        col_min, col_max = sorted((self.selection_start[1], self.selection_end[1]))
        return "\n".join(
            "\t".join(self._render_value(self.values[row][column]) for column in range(col_min, col_max + 1))
            for row in range(row_min, row_max + 1)
        )

    def all_tsv(self, include_headers=False):
        rows = []
        if include_headers:
            rows.append("\t".join(self.headers))
        rows.extend(
            "\t".join(self._render_value(value) for value in row)
            for row in self.values
        )
        return "\n".join(rows)

    def copy_selection(self):
        text = self.selected_tsv() or self.all_tsv()
        self.clipboard_clear()
        self.clipboard_append(text)
        return "break"

    def copy_all(self, include_headers=False):
        self.clipboard_clear()
        self.clipboard_append(self.all_tsv(include_headers))

    def _header_clicked(self, event):
        if self.editable:
            return
        x = self.column_header.canvasx(event.x)
        running = 0
        for column, width in enumerate(self.column_widths):
            if running <= x < running + width:
                self._sort(column)
                break
            running += width

    def _sort(self, column: int):
        self.sort_reverse = not self.sort_reverse if self.sort_column == column else False
        self.sort_column = column
        combined = list(zip(self.values, self.row_headers))

        def key(item):
            value = item[0][column] if column < len(item[0]) else ""
            try:
                return 0, float(value)
            except (TypeError, ValueError):
                return 1, str(value).lower()

        combined.sort(key=key, reverse=self.sort_reverse)
        self.values = [item[0] for item in combined]
        self.row_headers = [item[1] for item in combined]
        self.redraw()

    def _begin_edit(self, event):
        if not self.editable:
            return
        cell = self._event_cell(event)
        if not cell:
            return
        row, column = cell
        x = sum(self.column_widths[:column])
        y = row * self.row_height
        width = self.column_widths[column]
        entry = tk.Entry(
            self.body, font=("Consolas", self.mono_font_size), justify="right"
        )
        entry.insert(0, self._render_value(self.values[row][column]))
        entry.select_range(0, tk.END)
        window = self.body.create_window(
            x + 1, y + 1, width=width - 2, height=self.row_height - 2,
            anchor="nw", window=entry,
        )
        self._editor = (entry, window, row, column)
        entry.focus_set()
        entry.bind("<Return>", self._commit_edit)
        entry.bind("<Escape>", self._cancel_edit)
        entry.bind("<FocusOut>", self._commit_edit)

    def _commit_edit(self, _event=None):
        if not self._editor:
            return
        entry, window, row, column = self._editor
        raw = entry.get().strip()
        try:
            value = float(raw)
        except ValueError:
            value = raw
        self.values[row][column] = value
        self.body.delete(window)
        entry.destroy()
        self._editor = None
        self.redraw()

    def _cancel_edit(self, _event=None):
        if self._editor:
            entry, window, _, _ = self._editor
            self.body.delete(window)
            entry.destroy()
            self._editor = None
            self.redraw()

    def _paste(self, _event=None):
        if not self.editable:
            return "break"
        try:
            grid = parse_grid(self.clipboard_get())
        except (tk.TclError, ValueError):
            return "break"
        self.set_matrix(grid.values)
        return "break"

    def as_map_grid(self) -> MapGrid:
        parsed = []
        for row_number, row in enumerate(self.values, start=1):
            try:
                parsed.append([float(value) for value in row])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Map row {row_number} contains a non-numeric value.") from exc
        return MapGrid(parsed)
