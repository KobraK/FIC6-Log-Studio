"""Tkinter desktop interface for FIC6 Log Studio 4."""

from __future__ import annotations

import os
from pathlib import Path
import queue
import threading
import traceback
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, scrolledtext, simpledialog, ttk
import webbrowser

import numpy as np
import pandas as pd

from analyzer import run
from library import ARTICLE_BY_ID, ARTICLES, CATEGORIES, search_articles
from map_tools import apply_cell_deltas, parse_grid
from map_schemas import (
    CalibrationConfig, build_retard_scaffold, default_config, parse_fic_table,
    retard_only_overlay, validate_ignition_map,
)
from profiles import APP_NAME, BUILT_IN_PROFILES, VERSION, VehicleProfile, config_dir, load_settings, save_settings
from recommendations import analyze_outputs, write_recommendation_outputs
from session_discovery import SessionPair, pair_sessions
from setup_helper import SetupHelper
from spreadsheet import COLOR_PRESETS, SpreadsheetGrid, contrast_text


DEMO_FOLDER = Path(__file__).resolve().parent / "demo"
DEMO_FIC = "demo log 1_1_2026 12_01_00.txt"
DEMO_TORQUE = "demo-torque.csv"


COLORS = {
    "dark": {
        "bg": "#0a111b", "header": "#0d1624", "panel": "#131f2e", "field": "#0d1725",
        "text": "#edf4fa", "muted": "#8da2b7", "accent": "#35d0ba", "accent_text": "#061512",
        "blue": "#4db9f5", "warn": "#ffb454", "danger": "#ff6675", "success": "#4bd69b",
        "grid": "#2b3b4e", "border": "#26374a", "hover": "#1d2d40",
    },
    "light": {
        "bg": "#eef3f7", "header": "#ffffff", "panel": "#ffffff", "field": "#f7fafc",
        "text": "#17212b", "muted": "#63778a", "accent": "#087f8c", "accent_text": "#ffffff",
        "blue": "#147ca8", "warn": "#b86b16", "danger": "#c94352", "success": "#16855b",
        "grid": "#c5d1dc", "border": "#d5dee6", "hover": "#e4edf3",
    },
}

CHART_SIGNALS = (
    ("rpm_fic", "Engine RPM", "RPM", 0, 8000, "#4db9f5"),
    ("afr", "Wideband AFR", "AFR", 8, 20, "#35d0ba"),
    ("map_psia", "MAP absolute", "PSIA", 0, 30, "#ffb454"),
    ("boost_psig", "Boost pressure", "PSIG", -15, 18, "#f08c46"),
    ("throttle", "F/IC throttle", "%", 0, 100, "#c084fc"),
    ("relative_tps", "ECU relative throttle", "%", 0, 100, "#a78bfa"),
    ("fic_fuel_trim", "F/IC fuel correction", "%", -50, 50, "#fb7185"),
    ("stft", "Short-term fuel trim", "%", -30, 30, "#f472b6"),
    ("ltft", "Long-term fuel trim", "%", -30, 30, "#e879f9"),
    ("total_trim", "STFT + LTFT", "%", -40, 40, "#d946ef"),
    ("maf_in", "F/IC MAF input", "V", 0, 5, "#60a5fa"),
    ("maf_out", "F/IC MAF output", "V", 0, 5, "#22d3ee"),
    ("maf_change_pct", "MAF signal change", "%", -35, 35, "#2dd4bf"),
    ("maf_gps", "ECU mass airflow", "g/s", 0, 180, "#34d399"),
    ("injector_duty_pct", "Injector duty", "%", 0, 100, "#facc15"),
    ("o2_bank1", "O2 Bank 1", "V", 0, 1, "#ff6675"),
    ("o2_bank2", "O2 Bank 2", "V", 0, 1, "#f43f5e"),
    ("timing_deg", "ECU timing advance", "°", -20, 60, "#f59e0b"),
    ("ignition_trim", "F/IC ignition retard", "°", -20, 2, "#ef4444"),
    ("estimated_timing_deg", "Estimated effective timing", "°", -30, 60, "#fb923c"),
    ("knock_retard_deg", "ECU knock retard", "°", 0, 20, "#dc2626"),
    ("knock_feedback_counts", "ECU knock feedback", "counts", -10, 20, "#f43f5e"),
    ("knock_sensor_v", "Knock-sensor voltage", "V", 0, 5, "#be123c"),
    ("commanded_lambda", "Commanded lambda", "λ", 0.65, 1.35, "#84cc16"),
    ("ecu_wideband_lambda", "ECU wide-range O2", "λ", 0.65, 1.35, "#65a30d"),
    ("coolant_c", "Coolant temperature", "°C", 0, 120, "#f97316"),
    ("intake_temp_c", "Intake-air temperature", "°C", -20, 100, "#06b6d4"),
    ("fuel_rail_pressure_psi", "Fuel-rail pressure", "psi", 0, 100, "#fbbf24"),
    ("torque_map_abs_psi", "ECU manifold pressure", "psi abs", 0, 45, "#fb923c"),
    ("battery_v", "Battery voltage", "V", 10, 16, "#eab308"),
    ("speed_mph", "Vehicle speed", "mph", 0, 120, "#10b981"),
    ("absolute_load_pct", "ECU absolute load", "%", 0, 180, "#8b5cf6"),
    ("engine_load_pct", "ECU calculated load", "%", 0, 180, "#7c3aed"),
    ("o2_bank1_sensor1_v", "ECU O2 B1S1", "V", 0, 1.2, "#e11d48"),
    ("analog_a", "Analog A", "V", 0, 5, "#38bdf8"),
    ("analog_b", "Analog B", "V", 0, 5, "#818cf8"),
)
CHART_SIGNAL_BY_COLUMN = {item[0]: item for item in CHART_SIGNALS}
CHART_PRESETS = {
    "Core drive": ("rpm_fic", "afr", "map_psia", "o2_bank1"),
    "Fuel trims": ("rpm_fic", "map_psia", "throttle", "stft", "ltft", "total_trim", "afr"),
    "Ignition": (
        "rpm_fic", "boost_psig", "throttle", "timing_deg", "ignition_trim",
        "estimated_timing_deg", "knock_retard_deg", "knock_feedback_counts",
        "knock_sensor_v", "intake_temp_c", "afr",
    ),
    "Airflow": (
        "rpm_fic", "map_psia", "throttle", "maf_in", "maf_out",
        "maf_change_pct", "maf_gps",
    ),
    "O2 behavior": (
        "rpm_fic", "afr", "map_psia", "throttle", "o2_bank1", "o2_bank2",
        "o2_bank1_sensor1_v", "ecu_wideband_lambda",
    ),
    "Temperatures": ("rpm_fic", "boost_psig", "coolant_c", "intake_temp_c", "afr"),
}


def clamp_time_view(full_start, full_end, start=None, end=None, min_span=0.05):
    """Return an ordered time viewport contained by the full recording."""
    full_start, full_end = float(full_start), float(full_end)
    if not np.isfinite([full_start, full_end]).all() or full_end <= full_start:
        return full_start, full_end
    start = full_start if start is None or not np.isfinite(start) else float(start)
    end = full_end if end is None or not np.isfinite(end) else float(end)
    if start > end:
        start, end = end, start
    minimum = min(max(float(min_span), 1e-6), full_end - full_start)
    center = (start + end) / 2.0
    span = max(minimum, min(end - start, full_end - full_start))
    start, end = center - span / 2.0, center + span / 2.0
    if start < full_start:
        end += full_start - start
        start = full_start
    if end > full_end:
        start -= end - full_end
        end = full_end
    return max(full_start, start), min(full_end, end)


def zoom_time_view(start, end, anchor, factor, full_start, full_end):
    """Zoom a viewport around an anchor; factor < 1 zooms in."""
    start, end = clamp_time_view(full_start, full_end, start, end)
    anchor = float(np.clip(anchor, start, end))
    factor = max(0.02, float(factor))
    left = (anchor - start) * factor
    right = (end - anchor) * factor
    return clamp_time_view(
        full_start, full_end, anchor - left, anchor + right
    )


def pan_time_view(start, end, fraction, full_start, full_end):
    """Pan a clamped viewport by a fraction of its visible width."""
    start, end = clamp_time_view(full_start, full_end, start, end)
    shift = (end - start) * float(fraction)
    span = end - start
    start += shift
    end += shift
    if start < full_start:
        start, end = float(full_start), float(full_start) + span
    if end > full_end:
        start, end = float(full_end) - span, float(full_end)
    return clamp_time_view(full_start, full_end, start, end)


def ui_metrics(tablet_mode=False):
    """Return explicit desktop/tablet sizing without changing OS DPI scaling."""
    if tablet_mode:
        return {
            "body_font": 11, "small_font": 10, "section_font": 12,
            "title_font": 18, "button_font": 11, "tab_font": 11,
            "button_padding": (14, 10), "accent_padding": (16, 11),
            "tab_padding": (17, 12), "tree_row_height": 36,
            "entry_padding": 8, "scrollbar_width": 20,
            "chart_legend_font": 10, "chart_axis_font": 10,
            "chart_message_font": 12, "chart_hover_font": 10,
            "chart_line_width": 2.2, "chart_legend_row": 25,
            "chart_legend_width": 285,
        }
    return {
        "body_font": 9, "small_font": 8, "section_font": 11,
        "title_font": 18, "button_font": 9, "tab_font": 9,
        "button_padding": (11, 7), "accent_padding": (14, 8),
        "tab_padding": (18, 9), "tree_row_height": 28,
        "entry_padding": 6, "scrollbar_width": 14,
        "chart_legend_font": 8, "chart_axis_font": 8,
        "chart_message_font": 10, "chart_hover_font": 8,
        "chart_line_width": 1.45, "chart_legend_row": 19,
        "chart_legend_width": 245,
    }


def crop_time_frame(frame, start, end):
    """Return rows inside an inclusive elapsed-time viewport."""
    if frame is None or frame.empty or "elapsed_s" not in frame:
        return pd.DataFrame(columns=getattr(frame, "columns", None))
    elapsed = pd.to_numeric(frame["elapsed_s"], errors="coerce")
    low, high = sorted((float(start), float(end)))
    return frame.loc[elapsed.between(low, high, inclusive="both")].copy()


def format_chart_value(column, value, unit=""):
    """Render hover values in human units without scientific notation."""
    if pd.isna(value):
        return "—"
    numeric = float(value)
    if column in {"rpm", "rpm_fic"} or unit == "RPM":
        return f"{numeric:,.0f}"
    if column == "afr":
        return f"{numeric:.2f}"
    if unit in {"V"}:
        return f"{numeric:.3f}"
    if unit in {"°", "°C", "mph", "g/s", "%"}:
        return f"{numeric:.1f}"
    if unit in {"PSIA", "PSIG"}:
        return f"{numeric:.2f}"
    if unit in {"psi", "psi abs"}:
        return f"{numeric:.2f}"
    if unit == "counts":
        return f"{numeric:.2f}"
    if unit == "λ":
        return f"{numeric:.3f}"
    return f"{numeric:.3f}".rstrip("0").rstrip(".")


class StudioApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = load_settings()
        self.profiles = list(BUILT_IN_PROFILES)
        for payload in self.settings.get("custom_profiles", []):
            try:
                self.profiles.append(VehicleProfile(**payload))
            except (TypeError, ValueError):
                pass
        self.theme = self.settings.get("theme", "dark")
        self.palette = COLORS[self.theme]
        self.work_queue: queue.Queue = queue.Queue()
        self.sessions: list[SessionPair] = []
        self.current_output: Path | None = None
        self.current_is_demo = False
        self.current_metrics: dict = {}
        self.current_recommendations = []
        saved_configs = self.settings.get("calibration_configs", {})
        self.calibration_configs = {
            "generic": default_config("Generic F/IC6"),
            "turbo_scion_xa_example": default_config("Turbo Scion xA example", scion=True),
        }
        for profile_id, payload in saved_configs.items():
            if isinstance(payload, dict):
                self.calibration_configs[profile_id] = CalibrationConfig.from_dict(payload)
        selected_id = self.settings.get("profile_id", "generic")
        self.calibration_config = self.calibration_configs.get(
            selected_id, self.calibration_configs["generic"]
        )
        self.table_preset = self.settings.get("table_preset", "Studio dark")
        self.table_colors = dict(COLOR_PRESETS.get(self.table_preset, COLOR_PRESETS["Studio dark"]))
        self.table_colors.update(self.settings.get("table_colors", {}))
        self.table_heatmap = bool(self.settings.get("table_heatmap", True))
        self.tablet_mode = bool(self.settings.get("tablet_mode", False))
        self.tablet_mode_var = tk.BooleanVar(master=root, value=self.tablet_mode)
        self.results_focus = False
        self.results_focus_text = tk.StringVar(master=root, value="Focus results")
        self.spreadsheets: list[SpreadsheetGrid] = []
        self.help_mode = False
        self.last_help_id = "start-here"
        self.help_bindings = []
        self.tooltip_window = None
        self.tooltip_after_id = None
        self.tooltip_hide_after_id = None
        default_chart = set(self.settings.get("chart_signals", CHART_PRESETS["Core drive"]))
        self.chart_signal_vars = {
            column: tk.BooleanVar(master=root, value=column in default_chart)
            for column, *_ in CHART_SIGNALS
        }
        self.chart_scale_var = tk.StringVar(
            master=root, value=self.settings.get("chart_scale", "Configured ranges")
        )
        self.chart_preset_var = tk.StringVar(master=root, value="Core drive")
        self.chart_signal_button_text = tk.StringVar(master=root)
        self.chart_start_var = tk.StringVar(master=root, value="")
        self.chart_end_var = tk.StringVar(master=root, value="")
        self.chart_range_text = tk.StringVar(master=root, value="Full drive")
        self.chart_view_start = None
        self.chart_view_end = None
        self.chart_data = None
        self.chart_data_path = None
        self.chart_canvases = []
        self.chart_popout = None
        self.chart_popout_canvas = None
        self.chart_signal_buttons = []
        self.chart_signal_control_pairs = []
        self.chart_hint_labels = []
        self.chart_gesture_labels = []
        self.chart_export_buttons = []
        self.chart_controls_popout = None
        self.popup_menus = []
        self.chart_redraw_after_id = None
        self._chart_bulk_change = False
        for variable in self.chart_signal_vars.values():
            variable.trace_add("write", self._chart_selection_changed)
        self.chart_scale_var.trace_add("write", self._chart_selection_changed)
        self.status_var = tk.StringVar(value="Ready · choose a folder to begin.")

        root.title(f"{APP_NAME} · {VERSION}")
        root.geometry("1360x900" if self.tablet_mode else "1280x860")
        root.minsize(900 if self.tablet_mode else 1020, 650 if self.tablet_mode else 700)
        self._configure_styles()
        self._build_header()
        self._build_footer()
        self._build_tabs()
        self._apply_layout_mode(initial=True)
        root.bind("<ButtonPress>", lambda _event: self._hide_tooltip(), add="+")
        self._profile_changed()
        self._apply_theme()
        self._poll_queue()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def _configure_styles(self):
        self.style = ttk.Style(self.root)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")

    def _apply_theme(self):
        p = self.palette = COLORS[self.theme]
        metrics = ui_metrics(self.tablet_mode)
        self.root.configure(bg=p["bg"])
        common = {"background": p["bg"], "foreground": p["text"]}
        self.style.configure(".", background=p["bg"], foreground=p["text"], fieldbackground=p["field"])
        self.style.configure("TFrame", background=p["bg"])
        self.style.configure("Panel.TFrame", background=p["panel"])
        self.style.configure("AccentStrip.TFrame", background=p["accent"])
        self.style.configure("Header.TFrame", background=p["header"])
        self.style.configure("Status.TFrame", background=p["header"])
        self.style.configure("TLabel", **common, font=("Segoe UI", metrics["body_font"]))
        self.style.configure(
            "Panel.TLabel", background=p["panel"], foreground=p["text"],
            font=("Segoe UI", metrics["body_font"]),
        )
        self.style.configure(
            "Header.TLabel", background=p["header"], foreground=p["text"],
            font=("Segoe UI", metrics["body_font"]),
        )
        self.style.configure("HeaderTitle.TLabel", background=p["header"], foreground=p["text"], font=("Segoe UI Semibold", metrics["title_font"]))
        self.style.configure("HeaderSubtitle.TLabel", background=p["header"], foreground=p["muted"], font=("Segoe UI", metrics["small_font"]))
        self.style.configure("Version.TLabel", background=p["hover"], foreground=p["blue"], font=("Segoe UI Semibold", metrics["small_font"]), padding=(7, 3))
        self.style.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"])
        self.style.configure("Title.TLabel", background=p["bg"], foreground=p["text"], font=("Segoe UI Semibold", metrics["title_font"]))
        self.style.configure("Section.TLabel", background=p["bg"], foreground=p["text"], font=("Segoe UI Semibold", metrics["section_font"]))
        self.style.configure("PanelSection.TLabel", background=p["panel"], foreground=p["text"], font=("Segoe UI Semibold", metrics["section_font"]))
        self.style.configure("CardValue.TLabel", background=p["panel"], foreground=p["blue"], font=("Segoe UI Semibold", metrics["title_font"]))
        self.style.configure("CardLabel.TLabel", background=p["panel"], foreground=p["muted"], font=("Segoe UI Semibold", metrics["small_font"]))
        self.style.configure(
            "TButton", background=p["panel"], foreground=p["text"], bordercolor=p["border"],
            lightcolor=p["panel"], darkcolor=p["panel"], relief="flat",
            padding=metrics["button_padding"], font=("Segoe UI Semibold", metrics["button_font"]),
        )
        self.style.map("TButton", background=[("active", p["hover"]), ("pressed", p["field"])], bordercolor=[("focus", p["blue"])])
        self.style.configure(
            "TMenubutton", background=p["panel"], foreground=p["text"],
            bordercolor=p["border"], padding=metrics["button_padding"],
            font=("Segoe UI Semibold", metrics["button_font"]),
        )
        self.style.configure(
            "TCheckbutton", background=p["bg"], foreground=p["text"],
            padding=(6, 5) if self.tablet_mode else (3, 2),
            font=("Segoe UI", metrics["body_font"]),
        )
        self.style.configure(
            "Accent.TButton", background=p["accent"], foreground=p["accent_text"], bordercolor=p["accent"],
            lightcolor=p["accent"], darkcolor=p["accent"], padding=metrics["accent_padding"],
            font=("Segoe UI Semibold", metrics["button_font"]),
        )
        self.style.map("Accent.TButton", background=[("active", p["blue"]), ("disabled", p["grid"])])
        self.style.configure(
            "TEntry", fieldbackground=p["field"], foreground=p["text"], insertcolor=p["text"],
            bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
            padding=metrics["entry_padding"], font=("Segoe UI", metrics["body_font"]),
        )
        self.style.map("TEntry", bordercolor=[("focus", p["blue"])])
        self.style.configure(
            "TCombobox", fieldbackground=p["field"], foreground=p["text"], background=p["panel"],
            bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
            padding=metrics["entry_padding"], font=("Segoe UI", metrics["body_font"]),
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", p["field"])],
            foreground=[("readonly", p["text"])],
            selectbackground=[("readonly", p["field"])],
            selectforeground=[("readonly", p["text"])],
        )
        self.style.configure(
            "Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["text"],
            rowheight=metrics["tree_row_height"], bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
            font=("Segoe UI", metrics["body_font"]),
        )
        self.style.configure(
            "Treeview.Heading", background=p["panel"], foreground=p["muted"],
            bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
            font=("Segoe UI Semibold", metrics["small_font"]),
        )
        self.style.map("Treeview", background=[("selected", p["blue"])], foreground=[("selected", "#07131c")])
        self.style.configure(
            "TNotebook", background=p["bg"], borderwidth=0,
            bordercolor=p["bg"], lightcolor=p["bg"], darkcolor=p["bg"],
        )
        self.style.configure(
            "TNotebook.Tab", padding=metrics["tab_padding"], background=p["bg"], foreground=p["muted"],
            borderwidth=0, font=("Segoe UI Semibold", metrics["tab_font"]),
        )
        self.style.map(
            "TNotebook.Tab", background=[("selected", p["panel"]), ("active", p["hover"])],
            foreground=[("selected", p["text"]), ("active", p["text"])],
        )
        self.style.configure(
            "Vertical.TScrollbar", background=p["panel"], troughcolor=p["field"], bordercolor=p["border"],
            arrowcolor=p["muted"], width=metrics["scrollbar_width"], arrowsize=metrics["scrollbar_width"],
        )
        self.style.configure(
            "Horizontal.TScrollbar", background=p["panel"], troughcolor=p["field"], bordercolor=p["border"],
            arrowcolor=p["muted"], width=metrics["scrollbar_width"], arrowsize=metrics["scrollbar_width"],
        )
        self.style.configure(
            "Touch.TCheckbutton", background=p["panel"], foreground=p["text"],
            padding=(10, 8) if self.tablet_mode else (6, 4),
            font=("Segoe UI", metrics["body_font"]),
        )
        self.style.map("Touch.TCheckbutton", background=[("active", p["hover"])])
        for widget in self.root.winfo_children():
            self._theme_listboxes(widget)
        self._theme_text_widgets(self.root)
        self._configure_tree_tags()
        for chart in getattr(self, "chart_canvases", []):
            if chart.winfo_exists():
                chart.configure(bg=p["field"])
        for menu in getattr(self, "popup_menus", []):
            try:
                menu.configure(
                    bg=p["panel"], fg=p["text"], activebackground=p["hover"],
                    activeforeground=p["text"], font=("Segoe UI", metrics["body_font"]),
                    borderwidth=1,
                )
            except tk.TclError:
                pass
        self._draw_brand_icon()
        self._draw_status()

    def _configure_tree_tags(self):
        p = self.palette
        if hasattr(self, "session_tree"):
            self.session_tree.tag_configure("high", foreground=p["success"])
            self.session_tree.tag_configure("medium", foreground=p["warn"])
            self.session_tree.tag_configure("low", foreground=p["danger"])
        if hasattr(self, "recommendation_tree"):
            self.recommendation_tree.tag_configure("stop", foreground=p["danger"])
            self.recommendation_tree.tag_configure("change", foreground=p["accent"])
            self.recommendation_tree.tag_configure("review", foreground=p["warn"])
            self.recommendation_tree.tag_configure("hold", foreground=p["muted"])
            self.recommendation_tree.tag_configure("info", foreground=p["blue"])

    def _theme_text_widgets(self, parent):
        for widget in parent.winfo_children():
            if isinstance(widget, (tk.Text, scrolledtext.ScrolledText)):
                widget.configure(
                    bg=self.palette["field"], fg=self.palette["text"],
                    insertbackground=self.palette["text"], selectbackground=self.palette["blue"],
                    relief="flat", font=("Segoe UI", ui_metrics(self.tablet_mode)["body_font"]),
                )
            self._theme_text_widgets(widget)

    def _theme_listboxes(self, parent):
        for widget in parent.winfo_children():
            if isinstance(widget, tk.Listbox):
                widget.configure(
                    bg=self.palette["field"], fg=self.palette["text"],
                    selectbackground=self.palette["blue"], selectforeground="#07131c",
                    relief="flat", highlightbackground=self.palette["border"],
                    font=("Segoe UI", ui_metrics(self.tablet_mode)["body_font"]),
                )
            self._theme_listboxes(widget)

    def _build_header(self):
        self.header = ttk.Frame(self.root, style="Header.TFrame", padding=(22, 12))
        self.header.pack(fill="x")
        self.brand_icon = tk.Canvas(self.header, width=42, height=42, highlightthickness=0)
        self.brand_icon.pack(side="left", padx=(0, 10))
        self.header_brand = ttk.Frame(self.header, style="Header.TFrame")
        self.header_brand.pack(side="left")
        title_row = ttk.Frame(self.header_brand, style="Header.TFrame")
        title_row.pack(anchor="w")
        ttk.Label(title_row, text=APP_NAME, style="HeaderTitle.TLabel").pack(side="left")
        ttk.Label(title_row, text=f"v{VERSION}", style="Version.TLabel").pack(side="left", padx=(9, 0))
        self.header_subtitle = ttk.Label(
            self.header_brand, text="LOG ALIGNMENT  •  FUELING  •  O2 DIAGNOSTICS  •  LEARNING",
            style="HeaderSubtitle.TLabel",
        )
        self.header_subtitle.pack(anchor="w", pady=(2, 0))

        self.profile_var = tk.StringVar()
        profile_names = [profile.name for profile in self.profiles]
        selected = next(
            (profile for profile in self.profiles
             if profile.profile_id == self.settings.get("profile_id", "generic")),
            self.profiles[0],
        )
        self.profile_var.set(selected.name)
        self.header_controls = ttk.Frame(self.header, style="Header.TFrame")
        self.header_controls.pack(side="right")
        ttk.Label(
            self.header_controls, text="PROFILE", style="HeaderSubtitle.TLabel"
        ).pack(side="left")
        self.profile_box = ttk.Combobox(
            self.header_controls, textvariable=self.profile_var, values=profile_names,
            state="readonly", width=27,
        )
        self.profile_box.pack(side="left", padx=(8, 12))

        self.desktop_header_actions = ttk.Frame(self.header_controls, style="Header.TFrame")
        self.desktop_header_actions.pack(side="left")
        ttk.Button(
            self.desktop_header_actions, text="Duplicate profile", command=self._duplicate_profile
        ).pack(side="left", padx=(0, 7))
        self.help_button = ttk.Button(
            self.desktop_header_actions, text="? Help", command=self._toggle_help_mode
        )
        self.help_button.pack(side="left")
        ttk.Button(
            self.desktop_header_actions, text="◐ Theme", command=self._toggle_theme
        ).pack(side="left", padx=7)
        ttk.Button(
            self.desktop_header_actions, text="Appearance", command=self._show_color_dialog
        ).pack(side="left")
        ttk.Checkbutton(
            self.desktop_header_actions, text="Tablet", variable=self.tablet_mode_var,
            command=self._tablet_mode_changed,
        ).pack(side="left", padx=(8, 0))

        self.tablet_header_actions = ttk.Frame(self.header_controls, style="Header.TFrame")
        self.header_tools_button = ttk.Menubutton(
            self.tablet_header_actions, text="☰  Tools"
        )
        header_menu = tk.Menu(self.header_tools_button, tearoff=False)
        header_menu.add_command(label="Help + click-to-explain", command=self._toggle_help_mode)
        header_menu.add_command(label="Appearance and table colors", command=self._show_color_dialog)
        header_menu.add_command(label="Switch light / dark theme", command=self._toggle_theme)
        header_menu.add_command(label="Duplicate current profile", command=self._duplicate_profile)
        header_menu.add_separator()
        header_menu.add_checkbutton(
            label="Tablet mode", variable=self.tablet_mode_var,
            command=self._tablet_mode_changed,
        )
        self.header_tools_button.configure(menu=header_menu)
        self.header_tools_button.pack(side="left")
        self.popup_menus.append(header_menu)
        self.profile_box.bind("<<ComboboxSelected>>", self._profile_changed)

    def _tablet_mode_changed(self):
        self.tablet_mode = bool(self.tablet_mode_var.get())
        self._apply_layout_mode()

    def _apply_layout_mode(self, initial=False):
        self.tablet_mode = bool(self.tablet_mode_var.get())
        if not hasattr(self, "header"):
            return
        if self.tablet_mode:
            self.desktop_header_actions.pack_forget()
            if not self.tablet_header_actions.winfo_manager():
                self.tablet_header_actions.pack(side="left")
            self.header_subtitle.pack_forget()
            self.header.configure(padding=(12, 8))
            self.profile_box.configure(width=22)
            self.root.minsize(900, 650)
            self.main_tabs.pack_configure(padx=8, pady=(0, 8))
            if hasattr(self, "footer_tagline"):
                self.footer_tagline.pack_forget()
            if hasattr(self, "results_focus_button") and not self.results_focus_button.winfo_manager():
                self.results_focus_button.pack(side="right", padx=(0, 8))
        else:
            if self.results_focus:
                self.results_focus = False
                self._apply_results_focus()
            self.tablet_header_actions.pack_forget()
            if not self.desktop_header_actions.winfo_manager():
                self.desktop_header_actions.pack(side="left")
            if not self.header_subtitle.winfo_manager():
                self.header_subtitle.pack(anchor="w", pady=(2, 0))
            self.header.configure(padding=(22, 12))
            self.profile_box.configure(width=27)
            self.root.minsize(1020, 700)
            self.main_tabs.pack_configure(padx=18, pady=(0, 16))
            if hasattr(self, "footer_tagline") and not self.footer_tagline.winfo_manager():
                self.footer_tagline.pack(side="right")
            if hasattr(self, "results_focus_button"):
                self.results_focus_button.pack_forget()
        self.chart_signal_control_pairs = [
            pair for pair in getattr(self, "chart_signal_control_pairs", [])
            if all(widget.winfo_exists() for widget in pair)
        ]
        for menu_button, picker_button in self.chart_signal_control_pairs:
            menu_button.pack_forget()
            picker_button.pack_forget()
            target = picker_button if self.tablet_mode else menu_button
            target.pack(fill="x", expand=True)
        self.chart_hint_labels = [
            widget for widget in getattr(self, "chart_hint_labels", [])
            if widget.winfo_exists()
        ]
        for label in self.chart_hint_labels:
            if self.tablet_mode:
                label.pack_forget()
            else:
                label.configure(text="Hover for raw synchronized values.")
                if not label.winfo_manager():
                    label.pack(side="left", padx=12)
        self.chart_gesture_labels = [
            widget for widget in getattr(self, "chart_gesture_labels", [])
            if widget.winfo_exists()
        ]
        for label in self.chart_gesture_labels:
            label.configure(
                text="Tap = inspect · drag = crop" if self.tablet_mode
                else "Wheel = zoom · drag = crop · right-click = reset"
            )
        self.chart_export_buttons = [
            widget for widget in getattr(self, "chart_export_buttons", [])
            if widget.winfo_exists()
        ]
        for button in self.chart_export_buttons:
            button.configure(text="Export CSV…" if self.tablet_mode else "Export visible CSV…")
        if hasattr(self, "chart"):
            self.chart.configure(height=430 if self.tablet_mode else 360)
        if hasattr(self, "chart_explanation_label"):
            self.chart_explanation_label.configure(
                text=(
                    "Each signal is normalized to its displayed range. Tap to pin exact "
                    "values; raw CSV remains authoritative."
                    if self.tablet_mode else
                    "Each selected signal is normalized to its displayed range. Hover for "
                    "exact values; raw CSV remains authoritative."
                )
            )
        for sheet in getattr(self, "spreadsheets", []):
            sheet.set_touch_mode(self.tablet_mode)
        self._apply_theme()
        self._schedule_chart_redraw()
        if not initial:
            self.status_var.set(
                "Tablet mode enabled · larger touch targets and chart labels."
                if self.tablet_mode else "Desktop layout restored."
            )

    def _draw_brand_icon(self):
        if not hasattr(self, "brand_icon"):
            return
        p = self.palette
        canvas = self.brand_icon
        canvas.delete("all")
        canvas.configure(bg=p["header"])
        canvas.create_oval(2, 2, 40, 40, fill=p["field"], outline=p["border"], width=1)
        canvas.create_line(9, 25, 14, 25, 17, 16, 21, 30, 25, 12, 28, 23, 34, 23,
                           fill=p["accent"], width=2.2, smooth=True)
        canvas.create_oval(31, 20, 35, 24, fill=p["blue"], outline="")

    def _build_footer(self):
        footer = ttk.Frame(self.root, style="Status.TFrame", padding=(22, 7))
        footer.pack(fill="x", side="bottom")
        self.status_dot = tk.Canvas(footer, width=10, height=10, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 7))
        ttk.Label(footer, textvariable=self.status_var, style="Header.TLabel").pack(side="left")
        self.footer_tagline = ttk.Label(
            footer, text="NATIVE-RATE FUSION   ·   PSIA LOAD MODEL",
            style="HeaderSubtitle.TLabel",
        )
        self.footer_tagline.pack(side="right")

    def _draw_status(self, busy=False):
        color = self.palette["warn"] if busy else self.palette["success"]
        if hasattr(self, "status_dot"):
            self.status_dot.delete("all")
            self.status_dot.configure(bg=self.palette["header"])
            self.status_dot.create_oval(2, 2, 8, 8, fill=color, outline="")
        if hasattr(self, "inline_status_dot"):
            self.inline_status_dot.delete("all")
            self.inline_status_dot.configure(bg=self.palette["bg"])
            self.inline_status_dot.create_oval(2, 2, 8, 8, fill=color, outline="")

    def _build_tabs(self):
        self.main_tabs = ttk.Notebook(self.root)
        self.main_tabs.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        self.easy_tab = ttk.Frame(self.main_tabs)
        self.advanced_tab = ttk.Frame(self.main_tabs)
        self.setup_tab = ttk.Frame(self.main_tabs)
        self.help_tab = ttk.Frame(self.main_tabs)
        self.main_tabs.add(self.easy_tab, text="EASY")
        self.main_tabs.add(self.advanced_tab, text="ADVANCED")
        self.main_tabs.add(self.setup_tab, text="SETUP HELPER")
        self.main_tabs.add(self.help_tab, text="?  HELP + LIBRARY")
        self._build_easy()
        self._build_advanced()
        self.setup_helper = SetupHelper(
            self.setup_tab, self.calibration_config, on_save=self._setup_saved
        )
        self.setup_helper.pack(fill="both", expand=True)
        self._build_help()
        self.main_tabs.bind("<<NotebookTabChanged>>", self._main_tab_changed)

    def _new_sheet(self, parent, *, editable=False, heatmap=None, corner_label="#", stretch_columns=True):
        sheet = SpreadsheetGrid(
            parent,
            colors=self.table_colors,
            editable=editable,
            heatmap=self.table_heatmap if heatmap is None else heatmap,
            corner_label=corner_label,
            stretch_columns=stretch_columns,
        )
        self.spreadsheets.append(sheet)
        return sheet

    def _build_easy(self):
        source = ttk.Frame(self.easy_tab, style="Panel.TFrame", padding=14)
        source.pack(fill="x", pady=(10, 10))
        self.easy_source = source
        ttk.Label(source, text="1  Choose a log folder", style="PanelSection.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            source, text="FIC6 TXT and Torque CSV files can be anywhere inside it.",
            style="Panel.TLabel",
        ).grid(row=0, column=1, columnspan=3, sticky="e")
        self.folder_var = tk.StringVar()
        self.folder_entry = ttk.Entry(source, textvariable=self.folder_var)
        self.folder_entry.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(source, text="Browse…", command=self._browse_log_folder).grid(row=1, column=1, padx=(8, 6), pady=(10, 0))
        self.scan_button = ttk.Button(source, text="Find sessions  →", command=self.scan_sessions)
        self.scan_button.grid(row=1, column=2, pady=(10, 0))
        self.demo_button = ttk.Button(source, text="Try demo session", command=self.analyze_demo)
        self.demo_button.grid(row=1, column=3, padx=(8, 0), pady=(10, 0))
        source.columnconfigure(0, weight=1)

        session_heading = ttk.Frame(self.easy_tab)
        session_heading.pack(fill="x", pady=(0, 6))
        self.easy_session_heading = session_heading
        ttk.Label(session_heading, text="2  Select a matched session", style="Section.TLabel").pack(side="left")
        ttk.Label(
            session_heading, text="RPM alignment verifies the timestamp match after analysis.",
            style="Muted.TLabel",
        ).pack(side="right")
        sessions_frame = ttk.Frame(self.easy_tab)
        sessions_frame.pack(fill="x", pady=(0, 8))
        self.easy_sessions_frame = sessions_frame
        columns = ("start", "fic", "torque", "overlap", "confidence")
        self.session_tree = ttk.Treeview(sessions_frame, columns=columns, show="headings", height=4)
        headings = {
            "start": "Session", "fic": "FIC6 log", "torque": "Torque log",
            "overlap": "Overlap", "confidence": "Match",
        }
        widths = {"start": 150, "fic": 270, "torque": 270, "overlap": 85, "confidence": 80}
        for name in columns:
            self.session_tree.heading(name, text=headings[name])
            self.session_tree.column(name, width=widths[name], anchor="w")
        self.session_tree.pack(side="left", fill="x", expand=True)
        scroll = ttk.Scrollbar(sessions_frame, orient="vertical", command=self.session_tree.yview)
        scroll.pack(side="right", fill="y")
        self.session_tree.configure(yscrollcommand=scroll.set)

        action = ttk.Frame(self.easy_tab)
        action.pack(fill="x", pady=(2, 10))
        self.easy_action = action
        self.easy_analyze_button = ttk.Button(
            action, text="Analyze selected session  →", style="Accent.TButton", command=self.analyze_selected
        )
        self.easy_analyze_button.pack(side="left")
        self.inline_status_dot = tk.Canvas(action, width=10, height=10, highlightthickness=0)
        self.inline_status_dot.pack(side="left", padx=(14, 6))
        ttk.Label(action, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")
        ttk.Button(action, text="Open result folder", command=self.open_results).pack(side="right")
        self.results_focus_button = ttk.Button(
            action, textvariable=self.results_focus_text, command=self._toggle_results_focus
        )
        self.results_focus_button.pack(side="right", padx=(0, 8))

        results = ttk.Notebook(self.easy_tab)
        results.pack(fill="both", expand=True)
        self.easy_results_tabs = results
        overview = ttk.Frame(results)
        recommendations = ttk.Frame(results)
        chart_frame = ttk.Frame(results)
        o2_frame = ttk.Frame(results)
        ignition_frame = ttk.Frame(results)
        exports = ttk.Frame(results)
        results.add(overview, text="Overview")
        results.add(recommendations, text="Recommendations")
        results.add(chart_frame, text="Drive chart")
        results.add(o2_frame, text="O2 diagnostics")
        results.add(ignition_frame, text="Ignition review")
        results.add(exports, text="Map exports")

        cards = ttk.Frame(overview)
        cards.pack(fill="x", pady=8)
        self.metric_vars = {}
        for col, (key, label) in enumerate([
            ("duration_s", "LOG LENGTH"), ("alignment_score_rpm", "ALIGNMENT"),
            ("closed_loop_cells", "TRIM CELLS"), ("boost_events", "BOOST EVENTS"),
            ("peak_boost_psig", "PEAK BOOST"), ("low_rpm_events", "LOW-RPM EVENTS"),
        ]):
            card = ttk.Frame(cards, style="Panel.TFrame")
            card.grid(row=0, column=col, sticky="nsew", padx=3)
            ttk.Frame(card, style="AccentStrip.TFrame", height=3).pack(fill="x")
            content = ttk.Frame(card, style="Panel.TFrame", padding=(14, 10))
            content.pack(fill="both", expand=True)
            var = tk.StringVar(value="—")
            self.metric_vars[key] = var
            ttk.Label(content, textvariable=var, style="CardValue.TLabel").pack(anchor="w")
            ttk.Label(content, text=label, style="CardLabel.TLabel").pack(anchor="w")
            cards.columnconfigure(col, weight=1)
        self.overview_text = scrolledtext.ScrolledText(overview, height=12, wrap="word")
        self.overview_text.pack(fill="both", expand=True, pady=(2, 8))
        self.overview_text.insert(
            tk.END,
            "Start with a matched log session.\n\n"
            "The dashboard will summarize alignment quality, stable trim coverage, boost events, "
            "and low-RPM behavior. Every recommendation remains tied to measured cells.",
        )

        self.recommendation_tree = ttk.Treeview(
            recommendations, columns=("priority", "confidence", "category", "title"), show="headings", height=8
        )
        for name, width in (("priority", 90), ("confidence", 100), ("category", 90), ("title", 650)):
            self.recommendation_tree.heading(name, text=name.title())
            self.recommendation_tree.column(name, width=width, anchor="w")
        self.recommendation_tree.pack(fill="x", pady=(8, 4))
        self.recommendation_tree.bind("<<TreeviewSelect>>", self._show_recommendation)
        self.recommendation_detail = scrolledtext.ScrolledText(recommendations, height=10, wrap="word")
        self.recommendation_detail.pack(fill="both", expand=True, pady=(4, 8))

        self._build_chart_toolbar(chart_frame, allow_popout=True)
        self.chart = tk.Canvas(chart_frame, height=360, highlightthickness=0)
        self.chart.pack(fill="both", expand=True, padx=4, pady=(2, 8))
        self._register_chart_canvas(self.chart)
        self.chart_explanation_label = ttk.Label(
            chart_frame,
            text="Each selected signal is normalized to its displayed range. Hover for exact values; raw CSV remains authoritative.",
            style="Muted.TLabel",
        )
        self.chart_explanation_label.pack(anchor="w", padx=8, pady=(0, 8))

        o2_cards = ttk.Frame(o2_frame)
        o2_cards.pack(fill="x", pady=(8, 4))
        self.o2_metric_vars = {}
        for col, (key, label) in enumerate([
            ("o2_switching_hz", "SWITCHES / SEC"),
            ("o2_hold_events", "ONE-SIDED HOLDS"),
            ("o2_wideband_lag_s", "WIDEBAND DELAY"),
            ("o2_latency_confidence", "DELAY CONFIDENCE"),
        ]):
            card = ttk.Frame(o2_cards, style="Panel.TFrame")
            card.grid(row=0, column=col, sticky="nsew", padx=3)
            ttk.Frame(card, style="AccentStrip.TFrame", height=3).pack(fill="x")
            content = ttk.Frame(card, style="Panel.TFrame", padding=(14, 9))
            content.pack(fill="both", expand=True)
            variable = tk.StringVar(value="—")
            self.o2_metric_vars[key] = variable
            ttk.Label(content, textvariable=variable, style="CardValue.TLabel").pack(anchor="w")
            ttk.Label(content, text=label, style="CardLabel.TLabel").pack(anchor="w")
            o2_cards.columnconfigure(col, weight=1)
        ttk.Label(
            o2_frame,
            text="Holds are operating-state events, not automatic sensor-failure calls. Review load, throttle, AFR, and temperature context.",
            style="Muted.TLabel",
        ).pack(anchor="w", padx=6, pady=(2, 5))
        o2_tables = ttk.Notebook(o2_frame)
        o2_tables.pack(fill="both", expand=True, pady=(0, 8))
        o2_cells_tab = ttk.Frame(o2_tables)
        o2_events_tab = ttk.Frame(o2_tables)
        o2_tables.add(o2_cells_tab, text="Observed O2 cells")
        o2_tables.add(o2_events_tab, text="Hold events")
        self.o2_cells_grid = self._new_sheet(o2_cells_tab, heatmap=True)
        self.o2_cells_grid.pack(fill="both", expand=True)
        self.o2_events_grid = self._new_sheet(o2_events_tab, heatmap=True)
        self.o2_events_grid.pack(fill="both", expand=True)

        ignition_cards = ttk.Frame(ignition_frame)
        ignition_cards.pack(fill="x", pady=(8, 4))
        self.ignition_metric_vars = {}
        for col, (key, label) in enumerate([
            ("ignition_cells", "OBSERVED CELLS"),
            ("ignition_coverage_pct", "MAP COVERAGE"),
            ("maximum_logged_retard_deg", "MAX F/IC RETARD"),
            ("knock_samples", "KNOCK RETARD PID"),
            ("knock_feedback_samples", "KNOCK FEEDBACK PID"),
            ("iat_samples", "IAT SAMPLES"),
            ("ignition_events", "BOOST EVENTS"),
        ]):
            card = ttk.Frame(ignition_cards, style="Panel.TFrame")
            card.grid(row=0, column=col, sticky="nsew", padx=3)
            ttk.Frame(card, style="AccentStrip.TFrame", height=3).pack(fill="x")
            content = ttk.Frame(card, style="Panel.TFrame", padding=(14, 9))
            content.pack(fill="both", expand=True)
            variable = tk.StringVar(value="—")
            self.ignition_metric_vars[key] = variable
            ttk.Label(content, textvariable=variable, style="CardValue.TLabel").pack(anchor="w")
            ttk.Label(content, text=label, style="CardLabel.TLabel").pack(anchor="w")
            ignition_cards.columnconfigure(col, weight=1)
        ttk.Label(
            ignition_frame,
            text="Timing Advance is an ECU diagnostic PID, not a cylinder-pressure measurement. "
                 "The Studio maps observed behavior and F/IC retard; it does not calculate MBT or authorize adding timing.",
            style="Muted.TLabel", wraplength=1100,
        ).pack(anchor="w", padx=6, pady=(2, 5))
        ignition_tables = ttk.Notebook(ignition_frame)
        ignition_tables.pack(fill="both", expand=True, pady=(0, 8))
        ignition_cells_tab = ttk.Frame(ignition_tables)
        ignition_events_tab = ttk.Frame(ignition_tables)
        ignition_coverage_tab = ttk.Frame(ignition_tables)
        ignition_tables.add(ignition_cells_tab, text="Observed ignition cells")
        ignition_tables.add(ignition_events_tab, text="Boost timing events")
        ignition_tables.add(ignition_coverage_tab, text="17 × 21 coverage map")
        self.ignition_cells_grid = self._new_sheet(ignition_cells_tab, heatmap=True)
        self.ignition_cells_grid.pack(fill="both", expand=True)
        self.ignition_events_grid = self._new_sheet(ignition_events_tab, heatmap=True)
        self.ignition_events_grid.pack(fill="both", expand=True)
        self.ignition_coverage_grid = self._new_sheet(
            ignition_coverage_tab, heatmap=True, corner_label="LOAD \\ RPM",
            stretch_columns=False,
        )
        self.ignition_coverage_grid.pack(fill="both", expand=True)

        ttk.Label(
            exports,
            text="These tables contain deltas only for observed cells. Blank or omitted cells must not overwrite your current map.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(8, 4))
        self.exports_grid = self._new_sheet(exports, heatmap=True)
        self.exports_grid.pack(fill="both", expand=True, pady=(4, 8))
        export_actions = ttk.Frame(exports)
        export_actions.pack(fill="x")
        ttk.Button(export_actions, text="Show MAF deltas", command=lambda: self._show_export("maf_measured_cell_deltas.tsv")).pack(side="left")
        ttk.Button(export_actions, text="Show fuel deltas", command=lambda: self._show_export("fuel_measured_cell_deltas.tsv")).pack(side="left", padx=6)
        ttk.Button(export_actions, text="Copy selected", command=self.exports_grid.copy_selection).pack(side="left")
        ttk.Button(export_actions, text="Copy table", command=lambda: self.exports_grid.copy_all(include_headers=True)).pack(side="left", padx=6)

    def _toggle_results_focus(self):
        self.results_focus = not self.results_focus
        self._apply_results_focus()

    def _apply_results_focus(self):
        sections = (
            self.easy_source, self.easy_session_heading, self.easy_sessions_frame
        )
        if self.results_focus:
            for section in sections:
                section.pack_forget()
            self.results_focus_text.set("Show workflow")
            self.status_var.set(
                "Results focus enabled · folder and session controls are temporarily collapsed."
            )
            return
        for section, options in (
            (self.easy_source, {"fill": "x", "pady": (10, 10)}),
            (self.easy_session_heading, {"fill": "x", "pady": (0, 6)}),
            (self.easy_sessions_frame, {"fill": "x", "pady": (0, 8)}),
        ):
            if not section.winfo_manager():
                section.pack(before=self.easy_action, **options)
        self.results_focus_text.set("Focus results")
        self.status_var.set("Folder and session workflow restored.")

    def _build_advanced(self):
        inputs = ttk.Frame(self.advanced_tab, style="Panel.TFrame", padding=12)
        inputs.pack(fill="x", pady=(4, 8))
        self.advanced_vars = {
            "fic": tk.StringVar(), "torque": tk.StringVar(),
            "output": tk.StringVar(value=self.settings.get("advanced_output", "")),
            "atm": tk.StringVar(value="14.7"), "target": tk.StringVar(),
            "torque_start": tk.StringVar(), "torque_end": tk.StringVar(),
        }
        rows = [
            ("FIC6 TXT", "fic", False, [("FIC6 log", "*.txt")]),
            ("Torque CSV", "torque", False, [("Torque log", "*.csv")]),
            ("Output folder", "output", True, None),
        ]
        for row, (label, key, directory, types) in enumerate(rows):
            ttk.Label(inputs, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            ttk.Entry(inputs, textvariable=self.advanced_vars[key]).grid(row=row, column=1, columnspan=4, sticky="ew", pady=3)
            ttk.Button(
                inputs, text="Browse",
                command=lambda k=key, d=directory, t=types: self._browse_advanced(k, d, t),
            ).grid(row=row, column=5, padx=(6, 0))
        ttk.Label(inputs, text="Atmospheric PSIA", style="Panel.TLabel").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(inputs, textvariable=self.advanced_vars["atm"], width=10).grid(row=3, column=1, sticky="w")
        ttk.Label(inputs, text="Boost target AFR", style="Panel.TLabel").grid(row=3, column=2, sticky="e", padx=(12, 6))
        ttk.Entry(inputs, textvariable=self.advanced_vars["target"], width=10).grid(row=3, column=3, sticky="w")
        ttk.Label(inputs, text="Torque start", style="Panel.TLabel").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(inputs, textvariable=self.advanced_vars["torque_start"]).grid(row=4, column=1, sticky="ew")
        ttk.Label(inputs, text="Torque end", style="Panel.TLabel").grid(row=4, column=2, sticky="e", padx=(12, 6))
        ttk.Entry(inputs, textvariable=self.advanced_vars["torque_end"]).grid(row=4, column=3, columnspan=2, sticky="ew")
        ttk.Button(inputs, text="Analyze exact files", style="Accent.TButton", command=self.analyze_advanced).grid(row=3, column=5, rowspan=2, padx=(8, 0))
        inputs.columnconfigure(1, weight=1)
        inputs.columnconfigure(4, weight=1)

        tools = ttk.Notebook(self.advanced_tab)
        tools.pack(fill="both", expand=True)
        raw = ttk.Frame(tools)
        workshop = ttk.Frame(tools)
        compare = ttk.Frame(tools)
        tools.add(raw, text="Raw outputs")
        tools.add(workshop, text="Map workshop")
        tools.add(compare, text="Compare analyses")

        raw_top = ttk.Frame(raw)
        raw_top.pack(fill="x", pady=8)
        self.raw_file_var = tk.StringVar(value="closed_loop_trim_cells.csv")
        raw_files = [
            "closed_loop_trim_cells.csv", "boost_afr_cells.csv", "boost_events.csv",
            "low_rpm_events.csv", "o2_summary.csv", "o2_cells.csv",
            "o2_events.csv", "ignition_summary.csv", "ignition_cells.csv",
            "ignition_events.csv", "recommendations.csv",
        ]
        self.raw_file_box = ttk.Combobox(raw_top, textvariable=self.raw_file_var, values=raw_files, state="readonly", width=34)
        self.raw_file_box.pack(side="left")
        ttk.Button(raw_top, text="Load table", command=self._load_raw).pack(side="left", padx=6)
        ttk.Button(raw_top, text="Copy selected", command=lambda: self.raw_grid.copy_selection()).pack(side="left")
        ttk.Label(raw_top, text="Click a column header to sort.", style="Muted.TLabel").pack(side="left", padx=10)
        self.raw_grid = self._new_sheet(raw, heatmap=True)
        self.raw_grid.pack(fill="both", expand=True, pady=(0, 8))

        workshop.columnconfigure(0, weight=1)
        workshop.columnconfigure(1, weight=1)
        workshop.rowconfigure(1, weight=1)
        ttk.Label(workshop, text="1. Paste the complete current FIC map").grid(row=0, column=0, sticky="w", padx=6, pady=(8, 3))
        ttk.Label(workshop, text="2. Result: unchanged cells preserved").grid(row=0, column=1, sticky="w", padx=6, pady=(8, 3))
        self.current_map_grid = self._new_sheet(
            workshop, editable=True, heatmap=True, corner_label="PSIA \\ RPM", stretch_columns=False
        )
        self.current_map_grid.grid(row=1, column=0, sticky="nsew", padx=6)
        self.result_map_grid = self._new_sheet(
            workshop, editable=False, heatmap=True, corner_label="PSIA \\ RPM", stretch_columns=False
        )
        self.result_map_grid.grid(row=1, column=1, sticky="nsew", padx=6)
        map_actions = ttk.Frame(workshop)
        map_actions.grid(row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=8)
        self.map_kind_var = tk.StringVar(value="MAF")
        self.map_kind_box = ttk.Combobox(
            map_actions, textvariable=self.map_kind_var,
            values=["MAF", "Fuel · MAP", "Fuel · MAF", "Ignition", "O2", "Analog A", "Analog B"],
            state="readonly", width=14,
        )
        self.map_kind_box.pack(side="left")
        self.orientation_var = tk.StringVar(value="Load rows / RPM columns")
        self.orientation_box = ttk.Combobox(
            map_actions, textvariable=self.orientation_var,
            values=["Load rows / RPM columns", "RPM rows / Load columns"], state="readonly", width=26,
        )
        self.orientation_box.pack(side="left", padx=6)
        self.orientation_var.trace_add("write", lambda *_: self._map_orientation_changed())
        self.map_kind_var.trace_add("write", lambda *_: self._map_kind_changed())
        self._reset_map_grids()
        ttk.Button(map_actions, text="Paste current map", command=self._paste_current_map).pack(side="left")
        self.map_action_button = ttk.Button(
            map_actions, text="Apply measured deltas", style="Accent.TButton", command=self.apply_map_deltas
        )
        self.map_action_button.pack(side="left")
        ttk.Button(map_actions, text="Copy result", command=self.result_map_grid.copy_all).pack(side="left", padx=6)
        ttk.Button(map_actions, text="Snapshot", command=self._snapshot_current_map).pack(side="left")
        self.map_history_var = tk.StringVar()
        self.map_history_box = ttk.Combobox(
            map_actions, textvariable=self.map_history_var, state="readonly", width=23
        )
        self.map_history_box.pack(side="left", padx=(6, 2))
        ttk.Button(map_actions, text="Restore", command=self._restore_map_snapshot).pack(side="left")
        self.map_axis_help_var = tk.StringVar(value="Expected axes: 18 load rows × 21 RPM columns, or the transpose.")
        ttk.Label(map_actions, textvariable=self.map_axis_help_var, style="Muted.TLabel").pack(side="left", padx=8)

        self.o2_controls = ttk.Frame(workshop, style="Panel.TFrame", padding=8)
        self.o2_controls.grid(row=3, column=0, columnspan=2, sticky="ew", padx=6, pady=(0, 8))
        self.o2_mode_var = tk.StringVar(value="Offset")
        self.o2_input_var = tk.StringVar(value="0.70")
        self.o2_cell_var = tk.StringVar(value="-0.25")
        self.o2_calc_var = tk.StringVar(value="Offset example: 0.70 V + −0.25 V = 0.45 V output")
        ttk.Label(self.o2_controls, text="O2 MODE", style="HeaderSubtitle.TLabel").pack(side="left")
        self.o2_mode_box = ttk.Combobox(
            self.o2_controls, textvariable=self.o2_mode_var,
            values=["Offset", "Percent", "Voltage", "Fixed"], state="readonly", width=10,
        )
        self.o2_mode_box.pack(side="left", padx=(6, 12))
        ttk.Label(self.o2_controls, text="Measured V / period").pack(side="left")
        ttk.Entry(self.o2_controls, textvariable=self.o2_input_var, width=8).pack(side="left", padx=5)
        ttk.Label(self.o2_controls, text="Cell value").pack(side="left")
        ttk.Entry(self.o2_controls, textvariable=self.o2_cell_var, width=8).pack(side="left", padx=5)
        ttk.Button(self.o2_controls, text="Calculate", command=self._calculate_o2_output).pack(side="left", padx=(2, 10))
        ttk.Label(self.o2_controls, textvariable=self.o2_calc_var, style="Panel.TLabel").pack(side="left")
        self.o2_controls.grid_remove()

        self.ignition_controls = ttk.Frame(workshop, style="Panel.TFrame", padding=8)
        self.ignition_controls.grid(row=4, column=0, columnspan=2, sticky="ew", padx=6, pady=(0, 8))
        self.ignition_vars = {
            "start": tk.StringVar(value="0"), "rate": tk.StringVar(value="0.5"),
            "cap": tk.StringVar(value="6"), "ramp_start": tk.StringVar(value="1800"),
            "ramp_full": tk.StringVar(value="3000"),
        }
        ttk.Label(
            self.ignition_controls, text="RETARD-ONLY SCAFFOLD", style="HeaderSubtitle.TLabel"
        ).pack(side="left")
        for label, key in (
            ("start psig", "start"), ("°/psi", "rate"), ("cap °", "cap"),
            ("ramp RPM", "ramp_start"), ("full RPM", "ramp_full"),
        ):
            ttk.Label(self.ignition_controls, text=label).pack(side="left", padx=(9, 3))
            ttk.Entry(
                self.ignition_controls, textvariable=self.ignition_vars[key], width=7
            ).pack(side="left")
        self.ignition_ack_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            self.ignition_controls,
            text="I understand this is a review scaffold, not an optimal timing map",
            variable=self.ignition_ack_var,
        ).pack(side="left", padx=10)
        ttk.Button(
            self.ignition_controls, text="Build safe overlay",
            command=self._build_ignition_overlay,
        ).pack(side="right")
        self.ignition_controls.grid_remove()

        compare_top = ttk.Frame(compare)
        compare_top.pack(fill="x", pady=8)
        self.compare_a = tk.StringVar()
        self.compare_b = tk.StringVar()
        for row, (label, var) in enumerate((("Earlier analysis", self.compare_a), ("Later analysis", self.compare_b))):
            ttk.Label(compare_top, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            ttk.Entry(compare_top, textvariable=var).grid(row=row, column=1, sticky="ew")
            ttk.Button(compare_top, text="Browse", command=lambda v=var: self._browse_var_dir(v)).grid(row=row, column=2, padx=6)
        ttk.Button(compare_top, text="Compare", command=self.compare_analyses).grid(row=0, column=3, rowspan=2)
        compare_top.columnconfigure(1, weight=1)
        self.compare_text = scrolledtext.ScrolledText(compare, wrap="word")
        self.compare_text.pack(fill="both", expand=True, pady=(0, 8))

    def _build_help(self):
        context = ttk.Frame(self.help_tab, style="Panel.TFrame", padding=(14, 10))
        context.pack(fill="x", pady=(8, 6))
        self.help_context_title = tk.StringVar(value="Context: Start here")
        self.help_context_summary = tk.StringVar(value=ARTICLE_BY_ID["start-here"].summary)
        ttk.Label(context, textvariable=self.help_context_title, style="PanelSection.TLabel").pack(anchor="w")
        ttk.Label(context, textvariable=self.help_context_summary, style="Panel.TLabel", wraplength=1050).pack(anchor="w", pady=(3, 0))
        self.help_mode_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            context, text="Click-to-explain mode", variable=self.help_mode_var,
            command=self._set_help_mode_from_var,
        ).pack(side="right")

        search_bar = ttk.Frame(self.help_tab)
        search_bar.pack(fill="x", pady=(2, 7))
        ttk.Label(search_bar, text=f"LEARNING LIBRARY · {len(ARTICLES)} ENTRIES", style="HeaderSubtitle.TLabel").pack(side="left")
        self.library_search_var = tk.StringVar()
        search_entry = ttk.Entry(search_bar, textvariable=self.library_search_var, width=42)
        search_entry.pack(side="left", padx=(14, 6))
        self.library_category_var = tk.StringVar(value="All categories")
        category_box = ttk.Combobox(
            search_bar, textvariable=self.library_category_var,
            values=CATEGORIES, state="readonly", width=25,
        )
        category_box.pack(side="left")
        ttk.Button(search_bar, text="Clear", command=self._clear_library_search).pack(side="left", padx=6)
        ttk.Label(
            search_bar, text="Search titles, concepts, symptoms, acronyms, and keywords.",
            style="Muted.TLabel",
        ).pack(side="right")

        split = ttk.PanedWindow(self.help_tab, orient="horizontal")
        split.pack(fill="both", expand=True, pady=(0, 8))
        list_panel = ttk.Frame(split, style="Panel.TFrame", padding=6)
        article_panel = ttk.Frame(split)
        split.add(list_panel, weight=1)
        split.add(article_panel, weight=3)

        self.library_tree = ttk.Treeview(
            list_panel, columns=("category", "level"), show="tree headings", height=20
        )
        self.library_tree.heading("#0", text="Article")
        self.library_tree.heading("category", text="Category")
        self.library_tree.heading("level", text="Level")
        self.library_tree.column("#0", width=245, anchor="w")
        self.library_tree.column("category", width=130, anchor="w")
        self.library_tree.column("level", width=95, anchor="w")
        self.library_tree.pack(side="left", fill="both", expand=True)
        library_scroll = ttk.Scrollbar(list_panel, orient="vertical", command=self.library_tree.yview)
        library_scroll.pack(side="right", fill="y")
        self.library_tree.configure(yscrollcommand=library_scroll.set)
        self.library_tree.bind("<<TreeviewSelect>>", self._library_selection_changed)

        self.library_title_var = tk.StringVar()
        self.library_meta_var = tk.StringVar()
        ttk.Label(article_panel, textvariable=self.library_title_var, style="Title.TLabel").pack(anchor="w", padx=10, pady=(4, 0))
        ttk.Label(article_panel, textvariable=self.library_meta_var, style="Muted.TLabel").pack(anchor="w", padx=10, pady=(1, 5))
        self.library_text = scrolledtext.ScrolledText(article_panel, wrap="word", height=16)
        self.library_text.pack(fill="both", expand=True, padx=10)
        lower = ttk.Frame(article_panel, style="Panel.TFrame", padding=8)
        lower.pack(fill="x", padx=10, pady=(6, 0))
        ttk.Label(lower, text="REFERENCES", style="HeaderSubtitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(lower, text="RELATED", style="HeaderSubtitle.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))
        self.reference_list = tk.Listbox(lower, height=4, activestyle="dotbox", exportselection=False)
        self.reference_list.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.related_list = tk.Listbox(lower, height=4, activestyle="dotbox", exportselection=False)
        self.related_list.grid(row=1, column=1, sticky="ew", padx=(12, 0), pady=(4, 0))
        self.reference_list.bind("<Double-Button-1>", self._open_selected_reference)
        self.related_list.bind("<Double-Button-1>", self._open_related_article)
        ttk.Button(lower, text="Open selected source", command=self._open_selected_reference).grid(row=2, column=0, sticky="w", pady=(5, 0))
        ttk.Button(lower, text="Open related article", command=self._open_related_article).grid(row=2, column=1, sticky="w", padx=(12, 0), pady=(5, 0))
        lower.columnconfigure(0, weight=1)
        lower.columnconfigure(1, weight=1)

        self.library_search_var.trace_add("write", lambda *_: self._refresh_library())
        self.library_category_var.trace_add("write", lambda *_: self._refresh_library())
        self._refresh_library()
        self._show_help_article("start-here", select_tab=False)
        self._wire_context_help()

    def _refresh_library(self):
        if not hasattr(self, "library_tree"):
            return
        selected = self.last_help_id
        self.library_results = search_articles(
            self.library_search_var.get(), self.library_category_var.get()
        )
        self.library_tree.delete(*self.library_tree.get_children())
        for article in self.library_results:
            self.library_tree.insert(
                "", "end", iid=article.article_id, text=article.title,
                values=(article.category, article.level),
            )
        if selected in {article.article_id for article in self.library_results}:
            self.library_tree.selection_set(selected)
            self.library_tree.see(selected)
        elif self.library_results:
            self.library_tree.selection_set(self.library_results[0].article_id)

    def _clear_library_search(self):
        self.library_search_var.set("")
        self.library_category_var.set("All categories")

    def _library_selection_changed(self, _event=None):
        selection = self.library_tree.selection()
        if selection:
            self._show_help_article(selection[0], select_tab=False)

    def _show_help_article(self, article_id, select_tab=True):
        self._hide_tooltip()
        article = ARTICLE_BY_ID.get(article_id, ARTICLE_BY_ID["start-here"])
        self.last_help_id = article.article_id
        self.help_context_title.set(f"Context: {article.title}")
        self.help_context_summary.set(article.summary)
        self.library_title_var.set(article.title)
        self.library_meta_var.set(f"{article.category} · {article.level} · keywords: {', '.join(article.keywords[:8])}")
        self.library_text.delete("1.0", tk.END)
        self.library_text.insert(tk.END, article.body)
        self.reference_list.delete(0, tk.END)
        self.current_references = list(article.references)
        for reference in article.references:
            self.reference_list.insert(tk.END, f"{reference.organization} — {reference.title}")
        if not article.references:
            self.reference_list.insert(tk.END, "No external source required for this software guide.")
        self.related_list.delete(0, tk.END)
        self.current_related_ids = [
            related_id for related_id in article.related_ids if related_id in ARTICLE_BY_ID
        ]
        for related_id in self.current_related_ids:
            self.related_list.insert(tk.END, ARTICLE_BY_ID[related_id].title)
        if not self.current_related_ids:
            self.related_list.insert(tk.END, "Use search to explore related concepts.")
        if select_tab:
            self.main_tabs.select(self.help_tab)
        if hasattr(self, "library_tree") and self.library_tree.exists(article.article_id):
            if self.library_tree.selection() != (article.article_id,):
                self.library_tree.selection_set(article.article_id)
            self.library_tree.see(article.article_id)

    def _open_selected_reference(self, _event=None):
        selection = self.reference_list.curselection()
        if selection and selection[0] < len(self.current_references):
            webbrowser.open(self.current_references[selection[0]].url)

    def _open_related_article(self, _event=None):
        selection = self.related_list.curselection()
        if selection and selection[0] < len(self.current_related_ids):
            self._show_help_article(self.current_related_ids[selection[0]])

    def _toggle_help_mode(self):
        self._hide_tooltip()
        self.help_mode = not self.help_mode
        self.help_mode_var.set(self.help_mode)
        self.help_button.configure(text="✓ Explain" if self.help_mode else "? Help")
        self.status_var.set(
            "Explain mode is on · hover for a summary or click a control to open its article."
            if self.help_mode else "Explain mode is off · hover help remains available."
        )
        self._show_help_article(self.last_help_id)

    def _set_help_mode_from_var(self):
        self.help_mode = self.help_mode_var.get()
        self.help_button.configure(text="✓ Explain" if self.help_mode else "? Help")

    def _main_tab_changed(self, _event=None):
        self._hide_tooltip()
        if self.main_tabs.select() == str(self.help_tab):
            self._show_help_article(self.last_help_id, select_tab=False)

    def register_help(self, widget, article_id):
        if article_id not in ARTICLE_BY_ID:
            return
        self.help_bindings.append(widget)
        widget.bind("<Enter>", lambda event, aid=article_id: self._help_enter(event, aid), add="+")
        widget.bind("<Leave>", self._help_leave, add="+")
        widget.bind("<Button-1>", lambda event, aid=article_id: self._help_click(event, aid), add="+")

    def _help_enter(self, event, article_id):
        article = ARTICLE_BY_ID[article_id]
        self.last_help_id = article_id
        self.help_context_title.set(f"Context: {article.title}")
        self.help_context_summary.set(article.summary)
        self._hide_tooltip()
        self.tooltip_after_id = self.root.after(
            550, lambda: self._show_tooltip(event.widget, article)
        )

    def _help_leave(self, _event=None):
        self._hide_tooltip()

    def _help_click(self, _event, article_id):
        self._hide_tooltip()
        self.last_help_id = article_id
        if self.help_mode:
            self._show_help_article(article_id)
            return "break"
        return None

    def _show_tooltip(self, widget, article):
        self.tooltip_after_id = None
        if not widget.winfo_exists():
            return
        pointer_x, pointer_y = widget.winfo_pointerxy()
        left, top = widget.winfo_rootx(), widget.winfo_rooty()
        if not (
            left <= pointer_x <= left + widget.winfo_width()
            and top <= pointer_y <= top + widget.winfo_height()
        ):
            return
        self._hide_tooltip()
        tip = tk.Toplevel(self.root)
        self.tooltip_window = tip
        try:
            tip.wm_overrideredirect(True)
            tip.transient(self.root)
            frame = tk.Frame(
                tip, bg=self.palette["panel"],
                highlightbackground=self.palette["blue"], highlightthickness=1,
            )
            frame.pack()
            tk.Label(
                frame, text=f"?  {article.title}", anchor="w",
                bg=self.palette["panel"], fg=self.palette["text"],
                font=("Segoe UI Semibold", 9), padx=10, pady=6,
            ).pack(fill="x")
            tk.Label(
                frame,
                text=article.summary
                     + "\n\nOpen ? Help for the full article and references.",
                justify="left", wraplength=380,
                bg=self.palette["panel"], fg=self.palette["muted"],
                font=("Segoe UI", 9), padx=10, pady=0,
            ).pack(pady=(0, 9))
        except tk.TclError:
            try:
                tip.destroy()
            except tk.TclError:
                pass
            self.tooltip_window = None
            return
        tip.update_idletasks()
        x = widget.winfo_rootx() + 14
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        width, height = tip.winfo_reqwidth(), tip.winfo_reqheight()
        screen_width, screen_height = tip.winfo_screenwidth(), tip.winfo_screenheight()
        x = max(4, min(x, screen_width - width - 4))
        if y + height > screen_height - 4:
            y = max(4, widget.winfo_rooty() - height - 6)
        tip.geometry(f"+{x}+{y}")
        tip.bind("<Enter>", lambda _event: self._hide_tooltip(), add="+")
        tip.bind("<ButtonPress>", lambda _event: self._hide_tooltip(), add="+")
        self.tooltip_hide_after_id = self.root.after(5000, self._hide_tooltip)

    def _hide_tooltip(self):
        if self.tooltip_after_id:
            try:
                self.root.after_cancel(self.tooltip_after_id)
            except tk.TclError:
                pass
            self.tooltip_after_id = None
        if self.tooltip_hide_after_id:
            try:
                self.root.after_cancel(self.tooltip_hide_after_id)
            except tk.TclError:
                pass
            self.tooltip_hide_after_id = None
        if self.tooltip_window is not None:
            try:
                self.tooltip_window.destroy()
            except tk.TclError:
                pass
            self.tooltip_window = None

    def _wire_context_help(self):
        bindings = (
            (self.profile_box, "start-here"),
            (self.folder_entry, "easy-workflow"),
            (self.scan_button, "session-pairing"),
            (self.session_tree, "session-pairing"),
            (self.easy_analyze_button, "easy-workflow"),
            (self.overview_text, "confidence"),
            (self.recommendation_tree, "confidence"),
            (self.chart_signal_buttons[0], "interactive-drive-chart"),
            (self.o2_cells_grid.body, "narrowband-switching"),
            (self.o2_events_grid.body, "o2-hold-events"),
            (self.ignition_cells_grid.body, "ignition-evidence"),
            (self.ignition_events_grid.body, "ignition-evidence"),
            (self.ignition_coverage_grid.body, "ignition-evidence"),
            (self.exports_grid.body, "map-exports"),
            (self.raw_grid.body, "sampling-rate"),
            (self.raw_file_box, "advanced-workflow"),
            (self.current_map_grid.body, "map-workshop"),
            (self.result_map_grid.body, "map-exports"),
            (self.map_kind_box, "map-workshop"),
            (self.orientation_box, "map-workshop"),
            (self.map_action_button, "o2-map-modes"),
            (self.o2_mode_box, "o2-map-modes"),
            (self.map_history_box, "one-change-rule"),
            (self.setup_helper.schema_tree, "fic-map-breakpoints"),
            (self.setup_helper.readiness_text, "setup-readiness"),
            (self.setup_helper.fi6_import_button, "fi6-read-only-import"),
            (self.setup_helper.channels_tab, "torque-channel-import"),
        )
        for widget, article_id in bindings:
            self.register_help(widget, article_id)

    def selected_profile(self):
        return next(
            (profile for profile in self.profiles if profile.name == self.profile_var.get()),
            self.profiles[0],
        )

    def _duplicate_profile(self):
        name = simpledialog.askstring(
            APP_NAME, "Name the custom profile:", parent=self.root
        )
        if not name:
            return
        name = name.strip()
        if any(profile.name.casefold() == name.casefold() for profile in self.profiles):
            messagebox.showerror(APP_NAME, "A profile with that name already exists.")
            return
        source = self.selected_profile()
        profile_id = f"custom_{pd.Timestamp.now():%Y%m%d_%H%M%S_%f}"
        profile = VehicleProfile(
            profile_id, name, source.atmospheric_psia, source.boost_target_afr,
            "User calibration profile. Targets remain vehicle-specific.",
        )
        config = (
            self.setup_helper.collect() if hasattr(self, "setup_helper")
            else CalibrationConfig.from_dict(self.calibration_config.to_dict())
        )
        config.name = name
        self.profiles.append(profile)
        self.calibration_configs[profile_id] = config
        self.profile_box.configure(values=[item.name for item in self.profiles])
        self.profile_var.set(name)
        self._profile_changed()
        self.status_var.set(f"Created custom profile: {name}.")

    def _profile_changed(self, _event=None):
        profile = self.selected_profile()
        self.calibration_config = self.calibration_configs.setdefault(
            profile.profile_id,
            default_config(profile.name, scion=profile.profile_id == "turbo_scion_xa_example"),
        )
        atmospheric = self.calibration_config.setup.get("general", {}).get(
            "atmospheric_psia", profile.atmospheric_psia
        )
        self.advanced_vars["atm"].set(str(atmospheric))
        self.advanced_vars["target"].set("" if profile.boost_target_afr is None else str(profile.boost_target_afr))
        self.settings["profile_id"] = profile.profile_id
        if hasattr(self, "setup_helper"):
            self.setup_helper.load_config(self.calibration_config)
        if hasattr(self, "current_map_grid"):
            self._reset_map_grids()
        self.chart_data = None
        self.chart_data_path = None
        self._schedule_chart_redraw()

    def _setup_saved(self, config):
        profile = self.selected_profile()
        self.calibration_config = CalibrationConfig.from_dict(config.to_dict())
        self.calibration_configs[profile.profile_id] = self.calibration_config
        atmospheric = self.calibration_config.setup.get("general", {}).get("atmospheric_psia")
        if atmospheric:
            self.advanced_vars["atm"].set(str(atmospheric))
        self.settings["calibration_configs"] = {
            key: value.to_dict() for key, value in self.calibration_configs.items()
        }
        self._reset_map_grids()
        self.chart_data = None
        self.chart_data_path = None
        self._schedule_chart_redraw()
        self.status_var.set("Setup saved · analysis and map tools now use this calibration.")

    def _toggle_theme(self):
        self.theme = "light" if self.theme == "dark" else "dark"
        self.settings["theme"] = self.theme
        if self.table_preset in {"Studio dark", "Studio light"}:
            self.table_preset = "Studio light" if self.theme == "light" else "Studio dark"
            self.table_colors = dict(COLOR_PRESETS[self.table_preset])
            for sheet in self.spreadsheets:
                sheet.set_colors(self.table_colors)
        self._apply_theme()
        self._draw_chart()

    def _show_color_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Spreadsheet colors")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)

        preset_var = tk.StringVar(value=self.table_preset)
        heatmap_var = tk.BooleanVar(value=self.table_heatmap)
        color_vars = {key: tk.StringVar(value=value) for key, value in self.table_colors.items()}
        swatches = {}

        ttk.Label(panel, text="Preset").grid(row=0, column=0, sticky="w", pady=(0, 8))
        preset_box = ttk.Combobox(
            panel, textvariable=preset_var, values=list(COLOR_PRESETS), state="readonly", width=22
        )
        preset_box.grid(row=0, column=1, sticky="ew", pady=(0, 8))
        ttk.Checkbutton(panel, text="Color numeric cells by value", variable=heatmap_var).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(0, 10)
        )

        labels = [
            ("header_bg", "Header background"), ("header_fg", "Header text"),
            ("neutral", "Neutral cells"), ("low", "Low / negative"),
            ("high", "High / positive"), ("grid", "Grid lines"),
            ("selection", "Selection"), ("text", "Cell text"),
        ]

        def choose(key):
            selected = colorchooser.askcolor(color_vars[key].get(), parent=dialog)[1]
            if selected:
                color_vars[key].set(selected)
                swatches[key].configure(
                    bg=selected, fg=contrast_text(selected, "#17212b"), activebackground=selected
                )
                preset_var.set("Custom")

        for row, (key, label) in enumerate(labels, start=2):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=3)
            button = tk.Button(
                panel, textvariable=color_vars[key], bg=color_vars[key].get(),
                fg=contrast_text(color_vars[key].get(), "#17212b"),
                width=14, command=lambda k=key: choose(k),
            )
            button.grid(row=row, column=1, sticky="ew", pady=3)
            swatches[key] = button

        def load_preset(_event=None):
            preset = COLOR_PRESETS.get(preset_var.get())
            if not preset:
                return
            for key, value in preset.items():
                color_vars[key].set(value)
                swatches[key].configure(
                    bg=value, fg=contrast_text(value, "#17212b"), activebackground=value
                )

        preset_box.bind("<<ComboboxSelected>>", load_preset)

        def apply():
            self.table_preset = preset_var.get()
            self.table_colors = {key: variable.get() for key, variable in color_vars.items()}
            self.table_heatmap = heatmap_var.get()
            for sheet in self.spreadsheets:
                sheet.set_colors(self.table_colors)
                sheet.set_heatmap(self.table_heatmap)
            self.settings.update({
                "table_preset": self.table_preset,
                "table_colors": self.table_colors,
                "table_heatmap": self.table_heatmap,
            })
            dialog.destroy()

        actions = ttk.Frame(panel)
        actions.grid(row=len(labels) + 2, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="left")
        ttk.Button(actions, text="Apply colors", style="Accent.TButton", command=apply).pack(side="left", padx=(6, 0))
        dialog.grab_set()

    def _map_id(self):
        return {
            "MAF": "maf", "Fuel · MAP": "fuel_map", "Fuel · MAF": "fuel_maf",
            "Ignition": "ignition", "O2": "o2", "Analog A": "analog_a",
            "Analog B": "analog_b",
        }.get(self.map_kind_var.get(), "maf")

    def _map_schema(self):
        return self.calibration_config.schemas[self._map_id()]

    def _map_axes(self):
        load_rows = self.orientation_var.get().startswith("Load")
        schema = self._map_schema()
        load_axis = schema.displayed_load_axis()
        rpm_axis = sorted(schema.rpm_axis)
        if load_rows:
            headers = [f"{value:g}" for value in rpm_axis]
            rows = [f"{value:g}" for value in load_axis]
            corner = f"{schema.load_units} \\ RPM"
        else:
            headers = [f"{value:g}" for value in load_axis]
            rows = [f"{value:g}" for value in rpm_axis]
            corner = f"RPM \\ {schema.load_units}"
        return load_rows, headers, rows, corner

    def _map_kind_changed(self):
        kind = self.map_kind_var.get()
        is_o2 = kind == "O2"
        is_ignition = kind == "Ignition"
        schema = self._map_schema()
        self.map_axis_help_var.set(
            f"{schema.name}: 17 load × 21 RPM · {schema.load_source} in "
            f"{schema.load_units} · {schema.mode}"
        )
        if is_o2:
            action = "Inspect O2 map"
        elif is_ignition:
            action = "Validate ignition map"
        elif kind.startswith("Analog"):
            action = "Inspect analog map"
        elif kind == "Fuel · MAF":
            action = "Inspect map"
        else:
            action = "Apply measured deltas"
        self.map_action_button.configure(text=action)
        if is_o2:
            self.o2_controls.grid()
        else:
            self.o2_controls.grid_remove()
        if is_ignition:
            self.ignition_controls.grid()
        else:
            self.ignition_controls.grid_remove()
        self._refresh_map_history()
        self._reset_map_grids()

    def _calculate_o2_output(self):
        try:
            input_value = float(self.o2_input_var.get())
            cell = float(self.o2_cell_var.get())
        except ValueError:
            self.o2_calc_var.set("Enter numeric values.")
            return
        mode = self.o2_mode_var.get()
        if mode == "Offset":
            output = input_value + cell
            text = f"{input_value:.3f} V + {cell:+.3f} V = {output:.3f} V output"
        elif mode == "Percent":
            output = input_value * (1 + cell / 100)
            text = f"{input_value:.3f} V × {100 + cell:.1f}% = {output:.3f} V output"
        elif mode == "Voltage":
            output = input_value if cell == 0 else cell
            text = (
                f"0 cell = pass-through ({input_value:.3f} V)"
                if cell == 0 else f"Nonzero cell commands {output:.3f} V"
            )
        else:
            if input_value <= 0:
                raise ValueError("Fixed-mode period must be greater than zero.")
            high_ms = min(max(cell, 0), input_value)
            text = (
                f"Period {input_value:.1f} ms: high {high_ms:.1f} ms, "
                f"low {input_value - high_ms:.1f} ms ({high_ms / input_value * 100:.1f}% high)"
            )
        self.o2_calc_var.set(text)

    def _inspect_o2_map(self):
        values = np.asarray(self._current_canonical_values(), dtype=float)
        if not np.isfinite(values).all():
            raise ValueError("The O2 map contains a non-numeric or non-finite value.")
        horizontal = np.abs(np.diff(values, axis=1)).max() if values.shape[1] > 1 else 0
        vertical = np.abs(np.diff(values, axis=0)).max() if values.shape[0] > 1 else 0
        _, headers, rows, corner = self._map_axes()
        shown = values.tolist()
        if not self.orientation_var.get().startswith("Load"):
            shown = [list(column) for column in zip(*shown)]
        self.result_map_grid.set_matrix(shown, headers=headers, row_headers=rows, corner_label=corner)
        nonzero = int(np.count_nonzero(np.abs(values) > 1e-12))
        messagebox.showinfo(
            APP_NAME,
            f"{self.o2_mode_var.get()} O2 map is dimensionally valid.\n\n"
            f"Cells: {values.size} · modified/nonzero: {nonzero}\n"
            f"Range: {values.min():g} to {values.max():g}\n"
            f"Largest adjacent step: {max(horizontal, vertical):g}\n\n"
            "The studio does not auto-write O2 corrections: ECU response is delayed and mode-specific. "
            "Use O2 diagnostics, trims, and repeated-state evidence to make bounded changes.",
        )

    def _reset_map_grids(self):
        _, headers, rows, corner = self._map_axes()
        values = self.calibration_config.maps.get(self._map_id())
        if values:
            shown = values if self.orientation_var.get().startswith("Load") else [
                list(column) for column in zip(*values)
            ]
        else:
            shown = [["" for _ in headers] for _ in rows]
        self.current_map_grid.set_matrix(shown, headers=headers, row_headers=rows, corner_label=corner)
        blank = [["" for _ in headers] for _ in rows]
        self.result_map_grid.set_matrix(blank, headers=headers, row_headers=rows, corner_label=corner)
        self.current_map_grid.body.bind("<Control-v>", lambda _event: self._paste_current_map())
        self.current_map_grid.body.bind("<Control-V>", lambda _event: self._paste_current_map())

    def _map_orientation_changed(self):
        _, headers, rows, corner = self._map_axes()
        values = self.current_map_grid.values
        if values and len(values) == len(headers) and len(values[0]) == len(rows):
            values = [list(column) for column in zip(*values)]
        elif not values or len(values) != len(rows) or len(values[0]) != len(headers):
            values = [["" for _ in headers] for _ in rows]
        self.current_map_grid.set_matrix(values, headers=headers, row_headers=rows, corner_label=corner)
        blank = [["" for _ in headers] for _ in rows]
        self.result_map_grid.set_matrix(blank, headers=headers, row_headers=rows, corner_label=corner)

    def _paste_current_map(self):
        try:
            imported = parse_fic_table(self.root.clipboard_get())
            canonical = imported.values if imported.load_rows else [
                list(column) for column in zip(*imported.values)
            ]
            schema = self._map_schema()
            if imported.included_axes:
                source_loads = list(imported.load_axis)
                source_rpms = list(imported.rpm_axis)
                if source_rpms[0] > source_rpms[-1]:
                    source_rpms.reverse()
                    canonical = [list(reversed(row)) for row in canonical]
                schema.load_axis = sorted(source_loads)
                schema.load_descending = imported.load_axis[0] > imported.load_axis[-1]
                schema.rpm_axis = sorted(source_rpms)
                schema.configured = True
            _, headers, rows, corner = self._map_axes()
            shown = canonical if self.orientation_var.get().startswith("Load") else [
                list(column) for column in zip(*canonical)
            ]
            self.current_map_grid.set_matrix(
                shown, headers=headers, row_headers=rows, corner_label=corner
            )
            self.calibration_config.maps[self._map_id()] = canonical
            self.status_var.set(
                f"Pasted a 17 × 21 {schema.name} map"
                + (" and adopted its headers." if imported.included_axes else ".")
            )
        except (tk.TclError, ValueError) as exc:
            messagebox.showerror(APP_NAME, str(exc))
        return "break"

    def _current_canonical_values(self):
        grid = self.current_map_grid.as_map_grid()
        expected = (17, 21)
        load_rows = self.orientation_var.get().startswith("Load")
        required = expected if load_rows else expected[::-1]
        if (grid.rows, grid.columns) != required:
            raise ValueError(
                f"This F/IC map requires {required[0]} rows × {required[1]} columns "
                f"in the selected orientation."
            )
        values = grid.values if load_rows else [list(column) for column in zip(*grid.values)]
        matrix = np.asarray(values, dtype=float)
        if not np.isfinite(matrix).all():
            raise ValueError("The map contains a non-numeric or non-finite cell.")
        return matrix.tolist()

    def _show_canonical_result(self, values):
        shown = values if self.orientation_var.get().startswith("Load") else [
            list(column) for column in zip(*values)
        ]
        _, headers, rows, corner = self._map_axes()
        self.result_map_grid.set_matrix(
            shown, headers=headers, row_headers=rows, corner_label=corner
        )

    def _snapshot_current_map(self):
        try:
            values = self._current_canonical_values()
            schema = self._map_schema()
            stamp = pd.Timestamp.now().isoformat(timespec="seconds")
            self.calibration_config.history.append({
                "timestamp": stamp, "map_id": self._map_id(), "values": values,
                "load_axis": list(schema.load_axis), "rpm_axis": list(schema.rpm_axis),
                "load_descending": schema.load_descending,
            })
            self.calibration_config.maps[self._map_id()] = values
            self._refresh_map_history()
            self.status_var.set(f"Saved {schema.name} snapshot at {stamp}.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _refresh_map_history(self):
        if not hasattr(self, "map_history_box"):
            return
        self._visible_history = [
            item for item in self.calibration_config.history
            if item.get("map_id") == self._map_id()
        ]
        labels = [
            f"{index + 1}: {item.get('timestamp', 'snapshot')}"
            for index, item in enumerate(self._visible_history)
        ]
        self.map_history_box.configure(values=labels)
        self.map_history_var.set(labels[-1] if labels else "")

    def _restore_map_snapshot(self):
        label = self.map_history_var.get()
        if not label:
            messagebox.showinfo(APP_NAME, "No snapshot exists for this map.")
            return
        try:
            index = int(label.split(":", 1)[0]) - 1
            item = self._visible_history[index]
            schema = self._map_schema()
            schema.load_axis = list(item["load_axis"])
            schema.rpm_axis = list(item["rpm_axis"])
            schema.load_descending = bool(item.get("load_descending", True))
            values = item["values"]
            self.calibration_config.maps[self._map_id()] = values
            self._reset_map_grids()
            shown = values if self.orientation_var.get().startswith("Load") else [
                list(column) for column in zip(*values)
            ]
            _, headers, rows, corner = self._map_axes()
            self.current_map_grid.set_matrix(
                shown, headers=headers, row_headers=rows, corner_label=corner
            )
            self.status_var.set(f"Restored {schema.name} snapshot {item.get('timestamp', '')}.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _inspect_generic_map(self):
        values = np.asarray(self._current_canonical_values(), dtype=float)
        self._show_canonical_result(values.tolist())
        adjacent = max(
            float(np.abs(np.diff(values, axis=0)).max()),
            float(np.abs(np.diff(values, axis=1)).max()),
        )
        messagebox.showinfo(
            APP_NAME,
            f"{self._map_schema().name} is dimensionally valid.\n\n"
            f"Range: {values.min():g} to {values.max():g}\n"
            f"Nonzero cells: {np.count_nonzero(values)} / {values.size}\n"
            f"Largest adjacent step: {adjacent:g}",
        )

    def _inspect_ignition_map(self):
        values = self._current_canonical_values()
        setup = self.calibration_config.setup
        issues, metrics = validate_ignition_map(
            values, self._map_schema(),
            float(setup["general"].get("atmospheric_psia", 14.7)),
            float(setup["ignition"].get("max_retard_attention_deg", 12)),
        )
        self._show_canonical_result(values)
        self.calibration_config.maps["ignition"] = values
        lines = [
            "Retard-only ignition validation",
            "",
            f"Range: {metrics['minimum_value']:.2f}° to {metrics['maximum_value']:.2f}°",
            f"Nonzero cells: {metrics['nonzero_cells']} / 357",
            f"Largest adjacent step: {metrics['largest_adjacent_step_deg']:.2f}°",
            "",
        ]
        if issues:
            for issue in issues:
                lines.append(f"{issue.severity.upper()} · {issue.message}")
        else:
            lines.append("No structural issues detected. This does not establish safe or optimal timing.")
        messagebox.showwarning(APP_NAME, "\n".join(lines))

    def _build_ignition_overlay(self):
        if not self.ignition_ack_var.get():
            messagebox.showerror(
                APP_NAME,
                "Acknowledge that the scaffold is not an optimal timing map before building it.",
            )
            return
        try:
            current = self._current_canonical_values()
            issues, _ = validate_ignition_map(current, self._map_schema())
            if any(issue.severity == "stop" for issue in issues):
                raise ValueError("Correct positive/invalid ignition cells before creating an overlay.")
            atmospheric = float(
                self.calibration_config.setup["general"].get("atmospheric_psia", 14.7)
            )
            scaffold = build_retard_scaffold(
                self._map_schema(), atmospheric,
                float(self.ignition_vars["start"].get()),
                float(self.ignition_vars["rate"].get()),
                float(self.ignition_vars["cap"].get()),
                float(self.ignition_vars["ramp_start"].get()),
                float(self.ignition_vars["ramp_full"].get()),
            )
            result = retard_only_overlay(current, scaffold)
            self._show_canonical_result(result)
            self.status_var.set(
                "Built a retard-only overlay: it can preserve/add retard but never remove existing retard."
            )
            messagebox.showwarning(
                APP_NAME,
                "The result never reduces existing retard. It is a conservative review scaffold only. "
                "Verify base ECU timing, fuel pressure, AFR, charge temperature, and knock margin before use.",
            )
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def _browse_log_folder(self):
        value = filedialog.askdirectory(initialdir=self.folder_var.get() or None)
        if value:
            self.folder_var.set(value)

    def _browse_advanced(self, key, directory, types):
        value = filedialog.askdirectory() if directory else filedialog.askopenfilename(filetypes=types)
        if value:
            self.advanced_vars[key].set(value)

    def _browse_var_dir(self, variable):
        value = filedialog.askdirectory()
        if value:
            variable.set(value)

    def _set_busy(self, busy: bool, message: str):
        state = "disabled" if busy else "normal"
        self.scan_button.configure(state=state)
        self.demo_button.configure(state=state)
        self.easy_analyze_button.configure(state=state)
        self.status_var.set(message)
        self._draw_status(busy)

    def _background(self, callable_, success):
        def worker():
            try:
                result = callable_()
                self.work_queue.put(("success", success, result))
            except Exception:
                self.work_queue.put(("error", traceback.format_exc(), None))
        threading.Thread(target=worker, daemon=True).start()

    def _poll_queue(self):
        try:
            while True:
                kind, callback, payload = self.work_queue.get_nowait()
                if kind == "success":
                    callback(payload)
                else:
                    self._set_busy(False, "Operation failed.")
                    messagebox.showerror(APP_NAME, callback)
        except queue.Empty:
            pass
        self.root.after(120, self._poll_queue)

    def scan_sessions(self):
        folder = self.folder_var.get().strip()
        if not folder:
            messagebox.showinfo(APP_NAME, "Choose a folder containing FIC6 and Torque logs.")
            return
        self._set_busy(True, "Scanning and pairing logs…")
        self._background(lambda: pair_sessions(folder, recursive=True), self._sessions_found)

    def _sessions_found(self, result):
        self.sessions, warnings = result
        for item in self.session_tree.get_children():
            self.session_tree.delete(item)
        for index, session in enumerate(self.sessions):
            self.session_tree.insert("", "end", iid=str(index), tags=(session.confidence,), values=(
                session.fic_start.strftime("%Y-%m-%d %H:%M:%S"),
                session.fic_path.name, session.torque_path.name,
                f"{session.overlap_s:.0f} s", session.confidence,
            ))
        if self.sessions:
            self.session_tree.selection_set(str(len(self.sessions) - 1))
            message = f"Found {len(self.sessions)} paired session(s)."
        else:
            message = "No paired sessions found."
        if warnings:
            message += f" {len(warnings)} file warning(s)."
        self._set_busy(False, message)

    def _easy_parameters(self):
        profile = self.selected_profile()
        atmospheric = self.calibration_config.setup.get("general", {}).get(
            "atmospheric_psia", profile.atmospheric_psia
        )
        return float(atmospheric), profile.boost_target_afr

    def analyze_demo(self):
        fic, torque = DEMO_FOLDER / DEMO_FIC, DEMO_FOLDER / DEMO_TORQUE
        if not fic.is_file() or not torque.is_file():
            messagebox.showerror(APP_NAME, "The bundled demo files are missing. Restore the demo folder or reinstall this build.")
            return
        output = config_dir() / "demo-results"
        self._set_busy(True, "Analyzing the synthetic demo session…")

        def task():
            run(fic, torque, output)
            metrics, recommendations = write_recommendation_outputs(output, None)
            return output, metrics, recommendations

        self._background(task, lambda result: self._analysis_complete(result, demo=True))

    def analyze_selected(self):
        selection = self.session_tree.selection()
        if not selection:
            messagebox.showinfo(APP_NAME, "Select a paired session first.")
            return
        session = self.sessions[int(selection[0])]
        output = session.fic_path.parent / f"{session.fic_path.stem}_studio4"
        atm, target = self._easy_parameters()
        self._set_busy(True, "Aligning and analyzing native-rate logs…")

        def task():
            run(
                session.fic_path, session.torque_path, output, atm, target,
                session.torque_start.isoformat(), session.torque_end.isoformat(),
                calibration_config=self.calibration_config,
            )
            metrics, recommendations = write_recommendation_outputs(output, target)
            return output, metrics, recommendations

        self._background(task, self._analysis_complete)

    def analyze_advanced(self):
        values = {key: variable.get().strip() for key, variable in self.advanced_vars.items()}
        if not values["fic"] or not values["torque"] or not values["output"]:
            messagebox.showinfo(APP_NAME, "Choose both log files and an output folder.")
            return
        try:
            atm = float(values["atm"])
            target = float(values["target"]) if values["target"] else None
        except ValueError:
            messagebox.showerror(APP_NAME, "Atmospheric PSIA and target AFR must be numbers.")
            return
        self._set_busy(True, "Running exact-file analysis…")

        def task():
            output = run(
                values["fic"], values["torque"], values["output"], atm, target,
                values["torque_start"] or None, values["torque_end"] or None,
                calibration_config=self.calibration_config,
            )
            metrics, recommendations = write_recommendation_outputs(output, target)
            return Path(output), metrics, recommendations

        self._background(task, self._analysis_complete)

    def _analysis_complete(self, result, *, demo=False):
        self.current_output, self.current_metrics, self.current_recommendations = result
        self.current_is_demo = demo
        self._update_results()
        label = "Synthetic demo complete" if demo else "Complete"
        self._set_busy(False, f"{label} · {self.current_output}")
        self.main_tabs.select(self.easy_tab)

    def _metric_display(self, key, value):
        if value is None or (isinstance(value, float) and not np.isfinite(value)):
            return "—"
        if key == "duration_s":
            return f"{value / 60:.1f} min"
        if key == "alignment_score_rpm":
            return f"{value:.0f} RPM"
        if key == "peak_boost_psig":
            return f"{value:.1f} psi"
        if key == "o2_switching_hz":
            return f"{value:.2f} Hz"
        if key == "o2_wideband_lag_s":
            return f"{value:.2f} s"
        if key == "ignition_coverage_pct":
            return f"{value:.1f}%"
        if key == "maximum_logged_retard_deg":
            return f"{value:.2f}°"
        return str(value)

    def _update_results(self):
        for key, variable in self.metric_vars.items():
            variable.set(self._metric_display(key, self.current_metrics.get(key)))
        for key, variable in self.o2_metric_vars.items():
            variable.set(self._metric_display(key, self.current_metrics.get(key)))
        for key, variable in self.ignition_metric_vars.items():
            variable.set(self._metric_display(key, self.current_metrics.get(key)))
        self.overview_text.delete("1.0", tk.END)
        profile = self.selected_profile()
        profile_details = (
            "Synthetic demo\nGenerated practice data using the default calibration schema. "
            "The measurements and suggested deltas are examples.\n\n"
            if self.current_is_demo else f"Profile\n{profile.name}\n\n{profile.notes}\n\n"
        )
        self.overview_text.insert(
            tk.END,
            f"Analysis folder\n{self.current_output}\n\n"
            f"{profile_details}"
            "Interpretation\n"
            "The analyzer aligns RPM signals, leaves Torque observations at their native rate, "
            "separates stable closed-loop candidates from boost, and summarizes continuous boost "
            "events. O2 diagnostics catalog switching and holds, then estimate wideband timing only "
            "when the signal patterns support it. Recommendations apply only to observed cells.\n",
        )
        for item in self.recommendation_tree.get_children():
            self.recommendation_tree.delete(item)
        for index, item in enumerate(self.current_recommendations):
            self.recommendation_tree.insert("", "end", iid=str(index), tags=(item.priority,), values=(
                item.priority, item.confidence, item.category, item.title,
            ))
        if self.current_recommendations:
            self.recommendation_tree.selection_set("0")
            self._show_recommendation()
        self._draw_chart()
        self._show_export("maf_measured_cell_deltas.tsv")
        self._load_result_grid(self.o2_cells_grid, "o2_cells.csv", "No valid running O2 cells were found.")
        self._load_result_grid(self.o2_events_grid, "o2_events.csv", "No O2 holds longer than 2 seconds were found.")
        self._load_result_grid(
            self.ignition_cells_grid, "ignition_cells.csv",
            "No native-rate ECU timing samples could be mapped.",
        )
        self._load_result_grid(
            self.ignition_events_grid, "ignition_events.csv",
            "No boosted ignition events were found.",
        )
        self._load_ignition_coverage()

    def _load_ignition_coverage(self):
        try:
            frame = pd.read_csv(self.current_output / "ignition_cells.csv")
            schema = self.calibration_config.schemas["ignition"]
            loads = schema.displayed_load_axis()
            rpms = sorted(schema.rpm_axis)
            matrix = [[0 for _ in rpms] for _ in loads]
            for _, row in frame.iterrows():
                load = float(row["map_cell_load"])
                rpm = float(row["map_cell_rpm"])
                load_index = int(np.abs(np.asarray(loads) - load).argmin())
                rpm_index = int(np.abs(np.asarray(rpms) - rpm).argmin())
                matrix[load_index][rpm_index] = int(row.get("samples", 0))
            self.ignition_coverage_grid.set_matrix(
                matrix,
                headers=[f"{value:g}" for value in rpms],
                row_headers=[f"{value:g}" for value in loads],
                corner_label=f"{schema.load_units} \\ RPM",
            )
        except (OSError, ValueError, KeyError, pd.errors.EmptyDataError):
            self.ignition_coverage_grid.clear("No ignition coverage map is available.")

    def _load_result_grid(self, grid, filename, empty_message):
        try:
            frame = pd.read_csv(self.current_output / filename)
            if frame.empty:
                grid.clear(empty_message)
            else:
                grid.set_dataframe(frame)
        except (OSError, pd.errors.EmptyDataError):
            grid.clear(empty_message)

    def _show_recommendation(self, _event=None):
        selection = self.recommendation_tree.selection()
        if not selection:
            return
        item = self.current_recommendations[int(selection[0])]
        self.recommendation_detail.delete("1.0", tk.END)
        self.recommendation_detail.insert(
            tk.END,
            f"{item.title}\n\nPriority: {item.priority.upper()} · Confidence: {item.confidence}\n\n"
            f"Evidence\n{item.evidence}\n\nSuggested next action\n{item.action}",
        )

    def _show_export(self, filename):
        if not self.current_output:
            self.exports_grid.clear("Analyze a session first.")
            return
        try:
            frame = pd.read_csv(self.current_output / filename, sep="\t")
            self.exports_grid.set_dataframe(frame)
        except (OSError, pd.errors.EmptyDataError):
            self.exports_grid.clear(f"No {filename} was generated for this session.")

    def _load_raw(self):
        if not self.current_output:
            self.raw_grid.clear("Analyze a session first.")
            return
        try:
            frame = pd.read_csv(self.current_output / self.raw_file_var.get())
            self.raw_grid.set_dataframe(frame)
        except (OSError, pd.errors.EmptyDataError) as exc:
            self.raw_grid.clear(str(exc))

    def _build_chart_toolbar(self, parent, allow_popout):
        toolbar = ttk.Frame(parent, style="Panel.TFrame", padding=(8, 6))
        toolbar.pack(fill="x", padx=4, pady=(7, 2))
        primary = ttk.Frame(toolbar, style="Panel.TFrame")
        primary.pack(fill="x")
        secondary = ttk.Frame(toolbar, style="Panel.TFrame")
        secondary.pack(fill="x", pady=(5, 0))
        navigation = ttk.Frame(toolbar, style="Panel.TFrame")
        navigation.pack(fill="x", pady=(5, 0))
        ttk.Label(primary, text="VIEW", style="HeaderSubtitle.TLabel").pack(side="left")
        preset = ttk.Combobox(
            primary, textvariable=self.chart_preset_var,
            values=list(CHART_PRESETS), state="readonly", width=17,
        )
        preset.pack(side="left", padx=(7, 5))
        preset.bind("<<ComboboxSelected>>", self._apply_chart_preset)
        signal_slot = ttk.Frame(primary, style="Panel.TFrame")
        signal_slot.pack(side="left", padx=5)
        signal_menu_button = ttk.Menubutton(
            signal_slot, textvariable=self.chart_signal_button_text, width=18
        )
        menu = tk.Menu(signal_menu_button, tearoff=False)
        for column, label, unit, _low, _high, _color in CHART_SIGNALS:
            menu.add_checkbutton(
                label=f"{label}  [{unit}]", variable=self.chart_signal_vars[column]
            )
        menu.add_separator()
        menu.add_command(label="Select all", command=lambda: self._set_chart_signals("all"))
        menu.add_command(label="Clear all", command=lambda: self._set_chart_signals("none"))
        menu.add_separator()
        menu.add_command(
            label="Open detachable controls…", command=self._open_chart_controls
        )
        signal_menu_button.configure(menu=menu)
        signal_picker_button = ttk.Button(
            signal_slot, textvariable=self.chart_signal_button_text,
            command=self._open_chart_controls,
        )
        if self.tablet_mode:
            signal_picker_button.pack(fill="x", expand=True)
        else:
            signal_menu_button.pack(fill="x", expand=True)
        self.popup_menus.append(menu)
        self.chart_signal_buttons.extend((signal_menu_button, signal_picker_button))
        self.chart_signal_control_pairs.append((signal_menu_button, signal_picker_button))
        self._update_chart_signal_button()
        ttk.Label(primary, text="Scale").pack(side="left", padx=(10, 4))
        ttk.Combobox(
            primary, textvariable=self.chart_scale_var,
            values=("Configured ranges", "Auto-fit each signal"),
            state="readonly", width=21,
        ).pack(side="left")
        hint = ttk.Label(
            primary, text="Hover for raw synchronized values.",
            style="Muted.TLabel",
        )
        hint.pack(side="left", padx=12)
        self.chart_hint_labels.append(hint)
        if allow_popout:
            ttk.Button(
                primary, text="Large chart", command=self._open_chart_popout
            ).pack(side="right")
        ttk.Button(
            primary, text="Learn", command=lambda: self._show_help_article(
                "interactive-drive-chart"
            )
        ).pack(side="right", padx=(4, 0))

        ttk.Label(
            secondary, text="TIME CROP", style="HeaderSubtitle.TLabel"
        ).pack(side="left")
        ttk.Label(secondary, text="Start s").pack(side="left", padx=(8, 3))
        start_entry = ttk.Entry(
            secondary, textvariable=self.chart_start_var, width=9
        )
        start_entry.pack(side="left")
        ttk.Label(secondary, text="End s").pack(side="left", padx=(7, 3))
        end_entry = ttk.Entry(
            secondary, textvariable=self.chart_end_var, width=9
        )
        end_entry.pack(side="left")
        start_entry.bind("<Return>", self._apply_chart_range)
        end_entry.bind("<Return>", self._apply_chart_range)
        ttk.Button(
            secondary, text="Apply", command=self._apply_chart_range
        ).pack(side="left", padx=(6, 3))
        ttk.Label(
            secondary, textvariable=self.chart_range_text, style="Muted.TLabel"
        ).pack(side="right", padx=10)

        ttk.Label(
            navigation, text="NAVIGATE", style="HeaderSubtitle.TLabel"
        ).pack(side="left")
        ttk.Button(
            navigation, text="◀", width=3,
            command=lambda: self._pan_chart_view(-0.5),
        ).pack(side="left", padx=(8, 2))
        ttk.Button(
            navigation, text="−", width=3,
            command=lambda: self._zoom_chart_view(1.6),
        ).pack(side="left", padx=2)
        ttk.Button(
            navigation, text="+", width=3,
            command=lambda: self._zoom_chart_view(0.625),
        ).pack(side="left", padx=2)
        ttk.Button(
            navigation, text="▶", width=3,
            command=lambda: self._pan_chart_view(0.5),
        ).pack(side="left", padx=2)
        ttk.Button(
            navigation, text="Reset", command=self._reset_chart_view
        ).pack(side="left", padx=(4, 8))
        export_button = ttk.Button(
            navigation, text="Export CSV…" if self.tablet_mode else "Export visible CSV…",
            command=self._export_visible_chart_data,
        )
        export_button.pack(side="left")
        self.chart_export_buttons.append(export_button)
        gesture = ttk.Label(
            navigation,
            text="Wheel = zoom · drag = crop · right-click = reset",
            style="Muted.TLabel",
        )
        gesture.pack(side="right")
        self.chart_gesture_labels.append(gesture)
        return toolbar

    def _register_chart_canvas(self, canvas):
        self.chart_canvases.append(canvas)
        canvas.bind("<Configure>", lambda _event: self._schedule_chart_redraw(), add="+")
        canvas.bind(
            "<Motion>", lambda event, target=canvas: self._chart_hover(target, event),
            add="+",
        )
        canvas.bind(
            "<Leave>", lambda _event, target=canvas: self._chart_leave(target),
            add="+",
        )
        canvas.bind(
            "<MouseWheel>",
            lambda event, target=canvas: self._chart_mousewheel(target, event),
            add="+",
        )
        canvas.bind(
            "<Button-4>",
            lambda event, target=canvas: self._chart_mousewheel(target, event, 120),
            add="+",
        )
        canvas.bind(
            "<Button-5>",
            lambda event, target=canvas: self._chart_mousewheel(target, event, -120),
            add="+",
        )
        canvas.bind(
            "<ButtonPress-1>",
            lambda event, target=canvas: self._chart_crop_start(target, event),
            add="+",
        )
        canvas.bind(
            "<B1-Motion>",
            lambda event, target=canvas: self._chart_crop_drag(target, event),
            add="+",
        )
        canvas.bind(
            "<ButtonRelease-1>",
            lambda event, target=canvas: self._chart_crop_end(target, event),
            add="+",
        )
        canvas.bind(
            "<Button-3>", lambda _event: self._reset_chart_view(), add="+"
        )

    def _full_chart_bounds(self):
        frame = self._load_chart_data()
        if frame is None or frame.empty or "elapsed_s" not in frame:
            return None
        elapsed = pd.to_numeric(frame["elapsed_s"], errors="coerce")
        if elapsed.notna().sum() < 2:
            return None
        return float(elapsed.min()), float(elapsed.max())

    def _set_chart_view(self, start=None, end=None, redraw=True):
        bounds = self._full_chart_bounds()
        if bounds is None:
            return
        start, end = clamp_time_view(
            *bounds, start=start, end=end
        )
        self.chart_view_start, self.chart_view_end = start, end
        self.chart_start_var.set(f"{start:.2f}")
        self.chart_end_var.set(f"{end:.2f}")
        full_span = max(1e-9, bounds[1] - bounds[0])
        visible_span = end - start
        percent = visible_span / full_span * 100.0
        self.chart_range_text.set(
            f"{visible_span:.2f} s visible · {percent:.1f}% of drive"
        )
        if redraw:
            self._draw_chart()

    def _apply_chart_range(self, _event=None):
        try:
            start = float(self.chart_start_var.get())
            end = float(self.chart_end_var.get())
        except ValueError:
            messagebox.showerror(
                "Invalid chart range",
                "Start and End must be elapsed seconds, for example 42.5 and 58.0.",
            )
            return
        if start == end:
            messagebox.showerror(
                "Invalid chart range", "Start and End must define a time interval."
            )
            return
        self._set_chart_view(start, end)

    def _reset_chart_view(self):
        bounds = self._full_chart_bounds()
        if bounds is None:
            return
        self._set_chart_view(*bounds)

    def _zoom_chart_view(self, factor, anchor=None):
        bounds = self._full_chart_bounds()
        if bounds is None:
            return
        start, end = clamp_time_view(
            *bounds, self.chart_view_start, self.chart_view_end
        )
        if anchor is None:
            anchor = (start + end) / 2.0
        start, end = zoom_time_view(
            start, end, anchor, factor, *bounds
        )
        self._set_chart_view(start, end)

    def _pan_chart_view(self, fraction):
        bounds = self._full_chart_bounds()
        if bounds is None:
            return
        start, end = clamp_time_view(
            *bounds, self.chart_view_start, self.chart_view_end
        )
        start, end = pan_time_view(start, end, fraction, *bounds)
        self._set_chart_view(start, end)

    def _chart_leave(self, canvas):
        if not self.tablet_mode:
            canvas.delete("chart_hover")

    def _chart_mousewheel(self, canvas, event, delta=None):
        plot = getattr(canvas, "_chart_plot", None)
        if not plot or not (plot["left"] <= event.x <= plot["right"]):
            return
        wheel_delta = getattr(event, "delta", 0) if delta is None else delta
        if wheel_delta == 0:
            return
        fraction = (event.x - plot["left"]) / max(
            1, plot["right"] - plot["left"]
        )
        anchor = plot["x_min"] + fraction * (
            plot["x_max"] - plot["x_min"]
        )
        self._zoom_chart_view(0.72 if wheel_delta > 0 else 1.38, anchor)

    def _chart_crop_start(self, canvas, event):
        plot = getattr(canvas, "_chart_plot", None)
        canvas.delete("chart_selection")
        if not plot or not (
            plot["left"] <= event.x <= plot["right"]
            and plot["top"] <= event.y <= plot["bottom"]
        ):
            canvas._chart_crop_x = None
            return
        canvas._chart_crop_x = int(event.x)

    def _chart_crop_drag(self, canvas, event):
        plot = getattr(canvas, "_chart_plot", None)
        start_x = getattr(canvas, "_chart_crop_x", None)
        if not plot or start_x is None:
            return
        current_x = int(np.clip(event.x, plot["left"], plot["right"]))
        canvas.delete("chart_selection")
        canvas.create_rectangle(
            start_x, plot["top"], current_x, plot["bottom"],
            fill=self.palette["blue"], stipple="gray25",
            outline=self.palette["accent"], width=2,
            tags="chart_selection",
        )
        low_x, high_x = sorted((start_x, current_x))
        low_t = plot["x_min"] + (
            (low_x - plot["left"]) / max(1, plot["right"] - plot["left"])
        ) * (plot["x_max"] - plot["x_min"])
        high_t = plot["x_min"] + (
            (high_x - plot["left"]) / max(1, plot["right"] - plot["left"])
        ) * (plot["x_max"] - plot["x_min"])
        canvas.create_text(
            (low_x + high_x) / 2, plot["top"] + (17 if self.tablet_mode else 13),
            text=f"Crop {low_t:.2f}–{high_t:.2f} s  ({high_t - low_t:.2f} s)",
            fill=self.palette["text"],
            font=("Segoe UI Semibold", ui_metrics(self.tablet_mode)["chart_axis_font"]),
            tags="chart_selection",
        )

    def _chart_crop_end(self, canvas, event):
        plot = getattr(canvas, "_chart_plot", None)
        start_x = getattr(canvas, "_chart_crop_x", None)
        canvas._chart_crop_x = None
        if not plot or start_x is None:
            return
        end_x = int(np.clip(event.x, plot["left"], plot["right"]))
        if abs(end_x - start_x) < (14 if self.tablet_mode else 8):
            canvas.delete("chart_selection")
            if self.tablet_mode:
                self._chart_hover(canvas, event)
            return
        low_x, high_x = sorted((start_x, end_x))
        start = plot["x_min"] + (
            (low_x - plot["left"]) / max(1, plot["right"] - plot["left"])
        ) * (plot["x_max"] - plot["x_min"])
        end = plot["x_min"] + (
            (high_x - plot["left"]) / max(1, plot["right"] - plot["left"])
        ) * (plot["x_max"] - plot["x_min"])
        canvas.delete("chart_selection")
        self._set_chart_view(start, end)

    def _export_visible_chart_data(self):
        bounds = self._full_chart_bounds()
        if bounds is None:
            messagebox.showinfo(
                "No chart data", "Analyze a session before exporting a chart range."
            )
            return
        start, end = clamp_time_view(
            *bounds, self.chart_view_start, self.chart_view_end
        )
        visible = crop_time_frame(self.chart_data, start, end)
        if visible.empty:
            messagebox.showinfo(
                "Empty chart range", "No rows fall inside the current time crop."
            )
            return
        range_name = f"{start:.2f}-{end:.2f}".replace(".", "_")
        initial = f"drive_crop_{range_name}s.csv"
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export visible Drive Chart data",
            defaultextension=".csv",
            initialfile=initial,
            filetypes=(("CSV files", "*.csv"), ("All files", "*.*")),
        )
        if not target:
            return
        visible.to_csv(target, index=False)
        self.status_var.set(
            f"Exported {len(visible):,} visible rows · {start:.2f}–{end:.2f} s"
        )

    def _selected_chart_columns(self):
        return [
            column for column, variable in self.chart_signal_vars.items()
            if variable.get()
        ]

    def _update_chart_signal_button(self):
        self.chart_signal_button_text.set(
            f"Signals ({len(self._selected_chart_columns())})"
        )
        self.chart_signal_buttons = [
            button for button in self.chart_signal_buttons if button.winfo_exists()
        ]

    def _chart_selection_changed(self, *_args):
        if self._chart_bulk_change:
            return
        if hasattr(self, "chart_signal_buttons"):
            self._update_chart_signal_button()
        self._schedule_chart_redraw()

    def _set_chart_signals(self, mode):
        self._chart_bulk_change = True
        try:
            enabled = mode == "all"
            for variable in self.chart_signal_vars.values():
                variable.set(enabled)
        finally:
            self._chart_bulk_change = False
        self._update_chart_signal_button()
        self._draw_chart()

    def _apply_chart_preset(self, _event=None):
        selected = set(CHART_PRESETS.get(self.chart_preset_var.get(), ()))
        self._chart_bulk_change = True
        try:
            for column, variable in self.chart_signal_vars.items():
                variable.set(column in selected)
        finally:
            self._chart_bulk_change = False
        self._update_chart_signal_button()
        self._draw_chart()

    def _schedule_chart_redraw(self):
        if not hasattr(self, "root"):
            return
        if self.chart_redraw_after_id:
            try:
                self.root.after_cancel(self.chart_redraw_after_id)
            except tk.TclError:
                pass
        self.chart_redraw_after_id = self.root.after(40, self._draw_chart)

    def _load_chart_data(self):
        if not self.current_output:
            self.chart_data = None
            self.chart_data_path = None
            return None
        source = Path(self.current_output) / "fused_native_rate.csv"
        if self.chart_data_path == source and self.chart_data is not None:
            return self.chart_data
        source_changed = self.chart_data_path != source
        try:
            frame = pd.read_csv(source)
        except (OSError, pd.errors.EmptyDataError):
            frame = pd.DataFrame()
        if not frame.empty:
            for column in frame.columns:
                if column not in {"time", "torque_sample_time", "fuel_system_status"}:
                    frame[column] = pd.to_numeric(frame[column], errors="coerce")
            atmospheric = float(
                self.calibration_config.setup.get("general", {}).get(
                    "atmospheric_psia", 14.7
                )
            )
            frame["boost_psig"] = frame.get("map_psia", np.nan) - atmospheric
            frame["total_trim"] = frame.get("stft", np.nan) + frame.get("ltft", np.nan)
            maf_in = frame.get("maf_in", pd.Series(np.nan, index=frame.index))
            maf_out = frame.get("maf_out", pd.Series(np.nan, index=frame.index))
            frame["maf_change_pct"] = np.where(
                maf_in.abs() > 0.05, (maf_out / maf_in - 1.0) * 100.0, np.nan
            )
            frame["estimated_timing_deg"] = (
                frame.get("timing_deg", np.nan) + frame.get("ignition_trim", np.nan)
            )
            frame["speed_mph"] = frame.get("speed_mps", np.nan) * 2.236936292
        if source_changed:
            self.chart_view_start = None
            self.chart_view_end = None
            self.chart_start_var.set("")
            self.chart_end_var.set("")
            self.chart_range_text.set("Full drive")
        self.chart_data = frame
        self.chart_data_path = source
        return frame

    def _open_chart_controls(self):
        if self.chart_controls_popout is not None and self.chart_controls_popout.winfo_exists():
            self.chart_controls_popout.deiconify()
            self.chart_controls_popout.lift()
            self.chart_controls_popout.focus_force()
            return
        window = tk.Toplevel(self.root)
        window.title(f"{APP_NAME} · Drive Chart Controls")
        window.geometry("920x720" if self.tablet_mode else "780x650")
        window.minsize(650, 520)
        window.resizable(True, True)
        self.chart_controls_popout = window

        outer = ttk.Frame(window, padding=10)
        outer.pack(fill="both", expand=True)
        heading = ttk.Frame(outer)
        heading.pack(fill="x", pady=(0, 8))
        ttk.Label(
            heading, text="Drive Chart controls", style="Title.TLabel"
        ).pack(side="left")
        ttk.Label(
            heading, textvariable=self.chart_signal_button_text, style="Muted.TLabel"
        ).pack(side="right")

        tabs = ttk.Notebook(outer)
        tabs.pack(fill="both", expand=True)
        signals_tab = ttk.Frame(tabs, padding=8)
        view_tab = ttk.Frame(tabs, padding=12)
        tabs.add(signals_tab, text="Signals")
        tabs.add(view_tab, text="View + time range")

        signal_top = ttk.Frame(signals_tab)
        signal_top.pack(fill="x", pady=(0, 8))
        ttk.Label(signal_top, text="Filter signals").pack(side="left")
        search_var = tk.StringVar(master=window)
        search = ttk.Entry(signal_top, textvariable=search_var)
        search.pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(
            signal_top, text="All", command=lambda: self._set_chart_signals("all")
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            signal_top, text="Clear", command=lambda: self._set_chart_signals("none")
        ).pack(side="left")

        signal_body = ttk.Frame(signals_tab)
        signal_body.pack(fill="both", expand=True)
        signal_canvas = tk.Canvas(
            signal_body, highlightthickness=0, bg=self.palette["field"]
        )
        signal_scroll = ttk.Scrollbar(
            signal_body, orient="vertical", command=signal_canvas.yview
        )
        signal_canvas.configure(yscrollcommand=signal_scroll.set)
        signal_canvas.pack(side="left", fill="both", expand=True)
        signal_scroll.pack(side="right", fill="y")
        signal_grid = ttk.Frame(signal_canvas, style="Panel.TFrame", padding=6)
        grid_window = signal_canvas.create_window((0, 0), window=signal_grid, anchor="nw")

        def resize_signal_grid(event):
            signal_canvas.itemconfigure(grid_window, width=event.width)

        def update_signal_scroll(_event=None):
            signal_canvas.configure(scrollregion=signal_canvas.bbox("all"))

        def scroll_signals(event):
            signal_canvas.yview_scroll(int(-event.delta / 120), "units")
            return "break"

        def rebuild_signals(*_args):
            for child in signal_grid.winfo_children():
                child.destroy()
            query = search_var.get().strip().casefold()
            visible = [
                item for item in CHART_SIGNALS
                if not query or query in " ".join(map(str, item[:3])).casefold()
            ]
            columns = 2 if self.tablet_mode else 2
            for index, (column, label, unit, _low, _high, color) in enumerate(visible):
                row, grid_column = divmod(index, columns)
                cell = ttk.Frame(signal_grid, style="Panel.TFrame")
                cell.grid(row=row, column=grid_column, sticky="ew", padx=3, pady=2)
                swatch = tk.Canvas(cell, width=14, height=14, highlightthickness=0)
                swatch.configure(bg=self.palette["panel"])
                swatch.create_oval(2, 2, 12, 12, fill=color, outline="")
                swatch.pack(side="left", padx=(5, 2))
                check = ttk.Checkbutton(
                    cell, text=f"{label}  [{unit}]",
                    variable=self.chart_signal_vars[column], style="Touch.TCheckbutton",
                )
                check.pack(side="left", fill="x", expand=True)
                check.bind("<MouseWheel>", scroll_signals, add="+")
            for grid_column in range(columns):
                signal_grid.columnconfigure(grid_column, weight=1, uniform="signals")
            if not visible:
                ttk.Label(
                    signal_grid, text="No signals match this filter.", style="Muted.TLabel"
                ).grid(row=0, column=0, columnspan=columns, pady=24)
            signal_grid.update_idletasks()
            update_signal_scroll()

        signal_canvas.bind("<Configure>", resize_signal_grid)
        signal_canvas.bind("<MouseWheel>", scroll_signals)
        signal_grid.bind("<Configure>", update_signal_scroll)
        search_var.trace_add("write", rebuild_signals)
        rebuild_signals()
        search.focus_set()

        ttk.Label(view_tab, text="Preset", style="Section.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 7)
        )
        picker_preset = ttk.Combobox(
            view_tab, textvariable=self.chart_preset_var, values=list(CHART_PRESETS),
            state="readonly", width=24,
        )
        picker_preset.grid(row=0, column=1, sticky="ew", pady=(0, 7))
        picker_preset.bind("<<ComboboxSelected>>", self._apply_chart_preset)
        ttk.Label(view_tab, text="Scale", style="Section.TLabel").grid(
            row=1, column=0, sticky="w", pady=7
        )
        ttk.Combobox(
            view_tab, textvariable=self.chart_scale_var,
            values=("Configured ranges", "Auto-fit each signal"),
            state="readonly", width=24,
        ).grid(row=1, column=1, sticky="ew", pady=7)

        ttk.Separator(view_tab).grid(row=2, column=0, columnspan=3, sticky="ew", pady=12)
        ttk.Label(view_tab, text="Visible time", style="Section.TLabel").grid(
            row=3, column=0, sticky="w"
        )
        range_frame = ttk.Frame(view_tab)
        range_frame.grid(row=3, column=1, sticky="ew")
        ttk.Label(range_frame, text="Start s").pack(side="left")
        ttk.Entry(range_frame, textvariable=self.chart_start_var, width=10).pack(
            side="left", padx=(5, 10)
        )
        ttk.Label(range_frame, text="End s").pack(side="left")
        ttk.Entry(range_frame, textvariable=self.chart_end_var, width=10).pack(
            side="left", padx=5
        )
        ttk.Button(
            view_tab, text="Apply", command=self._apply_chart_range
        ).grid(row=3, column=2, padx=(8, 0))
        ttk.Label(
            view_tab, textvariable=self.chart_range_text, style="Muted.TLabel"
        ).grid(row=4, column=1, sticky="w", pady=(5, 14))

        navigation = ttk.Frame(view_tab)
        navigation.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
        for text, command in (
            ("◀  Pan", lambda: self._pan_chart_view(-0.5)),
            ("−  Zoom out", lambda: self._zoom_chart_view(1.6)),
            ("+  Zoom in", lambda: self._zoom_chart_view(0.625)),
            ("Pan  ▶", lambda: self._pan_chart_view(0.5)),
            ("Reset", self._reset_chart_view),
        ):
            ttk.Button(navigation, text=text, command=command).pack(side="left", padx=3)
        ttk.Button(
            view_tab, text="Export visible CSV…", command=self._export_visible_chart_data
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Button(
            view_tab, text="Open large chart", command=self._open_chart_popout
        ).grid(row=6, column=2, sticky="e", pady=(12, 0))
        ttk.Label(
            view_tab,
            text=(
                "Tablet: tap the chart to pin synchronized values, drag to crop, "
                "and use the large buttons to pan or zoom."
            ),
            style="Muted.TLabel", wraplength=650, justify="left",
        ).grid(row=7, column=0, columnspan=3, sticky="w", pady=(18, 0))
        view_tab.columnconfigure(1, weight=1)

        def close_controls():
            self.chart_controls_popout = None
            window.destroy()

        footer = ttk.Frame(outer)
        footer.pack(fill="x", pady=(8, 0))
        ttk.Button(footer, text="Done", command=close_controls).pack(side="right")

        window.protocol("WM_DELETE_WINDOW", close_controls)

    def _open_chart_popout(self):
        if self.chart_popout is not None and self.chart_popout.winfo_exists():
            self.chart_popout.deiconify()
            self.chart_popout.lift()
            self.chart_popout.focus_force()
            return
        window = tk.Toplevel(self.root)
        window.title(f"{APP_NAME} · Drive Chart")
        window.geometry("1400x780")
        window.minsize(760, 420)
        window.resizable(True, True)
        self.chart_popout = window
        self._build_chart_toolbar(window, allow_popout=False)
        canvas = tk.Canvas(window, highlightthickness=0)
        canvas.pack(fill="both", expand=True, padx=8, pady=(2, 8))
        self.chart_popout_canvas = canvas
        self._register_chart_canvas(canvas)
        canvas.configure(bg=self.palette["field"])

        def close_popout():
            self.chart_canvases = [
                item for item in self.chart_canvases if item is not canvas
            ]
            self.chart_signal_buttons = [
                button for button in self.chart_signal_buttons
                if button.winfo_exists() and button.winfo_toplevel() is not window
            ]
            self.chart_signal_control_pairs = [
                pair for pair in self.chart_signal_control_pairs
                if all(widget.winfo_exists() for widget in pair)
                and pair[0].winfo_toplevel() is not window
            ]
            for attribute in (
                "chart_hint_labels", "chart_gesture_labels", "chart_export_buttons"
            ):
                setattr(
                    self, attribute,
                    [
                        widget for widget in getattr(self, attribute)
                        if widget.winfo_exists() and widget.winfo_toplevel() is not window
                    ],
                )
            self.chart_popout_canvas = None
            self.chart_popout = None
            window.destroy()

        window.protocol("WM_DELETE_WINDOW", close_popout)
        if self.tablet_mode:
            try:
                window.state("zoomed")
            except tk.TclError:
                pass
        self._draw_chart_canvas(canvas)

    def _draw_chart(self):
        self.chart_redraw_after_id = None
        self.chart_canvases = [
            canvas for canvas in self.chart_canvases if canvas.winfo_exists()
        ]
        for canvas in self.chart_canvases:
            self._draw_chart_canvas(canvas)

    def _draw_chart_canvas(self, canvas):
        canvas.delete("all")
        canvas._chart_plot = None
        width, height = max(300, canvas.winfo_width()), max(220, canvas.winfo_height())
        palette = self.palette
        metrics = ui_metrics(self.tablet_mode)
        canvas.configure(bg=palette["field"])
        selected = self._selected_chart_columns()
        legend_columns = max(1, (width - 80) // metrics["chart_legend_width"])
        legend_rows = max(1, int(np.ceil(max(1, len(selected)) / legend_columns)))
        left = 66 if self.tablet_mode else 54
        right = width - (24 if self.tablet_mode else 18)
        top = 18 + legend_rows * metrics["chart_legend_row"]
        bottom = height - (40 if self.tablet_mode else 32)
        if bottom <= top + 40:
            top = 46
        canvas.create_rectangle(
            left, top, right, bottom, fill=palette["field"], outline=palette["border"]
        )
        for fraction in (0.25, 0.5, 0.75):
            y_grid = bottom - fraction * (bottom - top)
            canvas.create_line(
                left, y_grid, right, y_grid, fill=palette["grid"], dash=(2, 5)
            )
            canvas.create_text(
                left - 7, y_grid, text=f"{fraction * 100:.0f}",
                anchor="e", fill=palette["muted"],
                font=("Segoe UI", metrics["chart_axis_font"]),
            )
        frame = self._load_chart_data()
        if frame is None or frame.empty:
            canvas.create_text(
                width / 2, height / 2,
                text="Your drive trace will appear here after analysis.",
                fill=palette["muted"],
                font=("Segoe UI", metrics["chart_message_font"]),
            )
            return
        if not selected:
            canvas.create_text(
                width / 2, height / 2,
                text="Choose one or more signals from the Signals menu.",
                fill=palette["muted"],
                font=("Segoe UI", metrics["chart_message_font"]),
            )
            return
        full_x = pd.to_numeric(frame["elapsed_s"], errors="coerce").to_numpy(float)
        if np.isfinite(full_x).sum() < 2:
            return
        full_min, full_max = float(np.nanmin(full_x)), float(np.nanmax(full_x))
        x_min, x_max = clamp_time_view(
            full_min, full_max, self.chart_view_start, self.chart_view_end
        )
        self.chart_view_start, self.chart_view_end = x_min, x_max
        self.chart_start_var.set(f"{x_min:.2f}")
        self.chart_end_var.set(f"{x_max:.2f}")
        full_span = max(1e-9, full_max - full_min)
        self.chart_range_text.set(
            f"{x_max - x_min:.2f} s visible · "
            f"{(x_max - x_min) / full_span * 100:.1f}% of drive"
        )
        visible = crop_time_frame(frame, x_min, x_max)
        if len(visible) < 2:
            canvas.create_text(
                width / 2, height / 2,
                text="This crop contains fewer than two samples. Widen the range.",
                fill=palette["danger"],
                font=("Segoe UI", metrics["chart_message_font"]),
            )
            return
        stride = max(1, len(visible) // 5000)
        plotted = visible.iloc[::stride]
        x = plotted["elapsed_s"].to_numpy(float)
        active_series, unavailable = [], []
        for series_index, column in enumerate(selected):
            _, label, unit, configured_low, configured_high, color = CHART_SIGNAL_BY_COLUMN[column]
            if column not in plotted:
                unavailable.append(label)
                continue
            y = plotted[column].to_numpy(float)
            valid = np.isfinite(x) & np.isfinite(y)
            if valid.sum() < 2:
                unavailable.append(label)
                continue
            if self.chart_scale_var.get() == "Auto-fit each signal":
                finite = y[valid]
                low, high = float(np.nanmin(finite)), float(np.nanmax(finite))
                if high <= low:
                    padding = max(1.0, abs(low) * 0.05)
                else:
                    padding = (high - low) * 0.04
                low, high = low - padding, high + padding
            else:
                low, high = float(configured_low), float(configured_high)
            legend_column = series_index % legend_columns
            legend_row = series_index // legend_columns
            legend_x = left + legend_column * metrics["chart_legend_width"]
            legend_y = 15 + legend_row * metrics["chart_legend_row"]
            marker_radius = 5 if self.tablet_mode else 4
            canvas.create_oval(
                legend_x, legend_y - marker_radius,
                legend_x + marker_radius * 2, legend_y + marker_radius,
                fill=color, outline="",
            )
            canvas.create_text(
                legend_x + (17 if self.tablet_mode else 14), legend_y,
                text=f"{label}  {low:g}…{high:g} {unit}",
                anchor="w", fill=palette["muted"],
                font=("Segoe UI Semibold", metrics["chart_legend_font"]),
            )
            px = left + (x[valid] - x_min) / max(1e-9, x_max - x_min) * (right - left)
            py = bottom - np.clip((y[valid] - low) / (high - low), 0, 1) * (bottom - top)
            coords = [coordinate for pair in zip(px, py) for coordinate in pair]
            canvas.create_line(*coords, fill=color, width=metrics["chart_line_width"])
            active_series.append((column, label, unit, color))
        for tick_index, tick_value in enumerate(np.linspace(x_min, x_max, 6)):
            tick_x = left + tick_index / 5 * (right - left)
            canvas.create_line(
                tick_x, top, tick_x, bottom, fill=palette["grid"],
                dash=(2, 7),
            )
            canvas.create_text(
                tick_x, height - 15, text=f"{tick_value:.2f}s",
                anchor="w" if tick_index == 0 else (
                    "e" if tick_index == 5 else "center"
                ),
                fill=palette["muted"],
                font=("Segoe UI", metrics["chart_axis_font"]),
            )
        canvas.create_text(
            left - 8, top, text="100", anchor="e",
            fill=palette["muted"], font=("Segoe UI", metrics["chart_axis_font"]),
        )
        canvas.create_text(
            left - 8, bottom, text="0", anchor="e",
            fill=palette["muted"], font=("Segoe UI", metrics["chart_axis_font"]),
        )
        if unavailable:
            canvas.create_text(
                right, bottom + 17,
                text=f"Unavailable: {', '.join(unavailable[:4])}"
                     + ("…" if len(unavailable) > 4 else ""),
                anchor="e", fill=palette["danger"],
                font=("Segoe UI", metrics["chart_axis_font"]),
            )
        canvas._chart_plot = {
            "frame": visible,
            "x": pd.to_numeric(
                visible["elapsed_s"], errors="coerce"
            ).to_numpy(float),
            "x_min": x_min, "x_max": x_max,
            "full_min": full_min, "full_max": full_max,
            "left": left, "right": right, "top": top, "bottom": bottom,
            "series": active_series,
        }

    def _chart_hover(self, canvas, event):
        plot = getattr(canvas, "_chart_plot", None)
        canvas.delete("chart_hover")
        if not plot or not (
            plot["left"] <= event.x <= plot["right"]
            and plot["top"] <= event.y <= plot["bottom"]
        ):
            return
        fraction = (event.x - plot["left"]) / max(1, plot["right"] - plot["left"])
        elapsed = plot["x_min"] + fraction * (plot["x_max"] - plot["x_min"])
        x = plot["x"]
        finite_indices = np.flatnonzero(np.isfinite(x))
        if not len(finite_indices):
            return
        finite_x = x[finite_indices]
        position = int(np.searchsorted(finite_x, elapsed))
        candidates = [
            max(0, min(len(finite_x) - 1, position - 1)),
            max(0, min(len(finite_x) - 1, position)),
        ]
        nearest = min(candidates, key=lambda index: abs(finite_x[index] - elapsed))
        row = plot["frame"].iloc[finite_indices[nearest]]
        px = plot["left"] + (
            (float(row["elapsed_s"]) - plot["x_min"])
            / max(1e-9, plot["x_max"] - plot["x_min"])
        ) * (plot["right"] - plot["left"])
        canvas.create_line(
            px, plot["top"], px, plot["bottom"],
            fill=self.palette["text"], dash=(3, 3), tags="chart_hover",
        )
        lines = [f"Time  {float(row['elapsed_s']):.2f} s"]
        for column, label, unit, _color in plot["series"][:12]:
            value = row.get(column, np.nan)
            rendered = format_chart_value(column, value, unit)
            lines.append(f"{label}: {rendered} {unit}")
        if len(plot["series"]) > 12:
            lines.append(f"+ {len(plot['series']) - 12} more selected")
        text = "\n".join(lines)
        metrics = ui_metrics(self.tablet_mode)
        line_height = 19 if self.tablet_mode else 15
        box_width = 330 if self.tablet_mode else 250
        box_width = min(box_width, max(210, plot["right"] - plot["left"] - 16))
        box_height = 17 + len(lines) * line_height
        box_x = (
            plot["left"] + 8
            if event.x > (plot["left"] + plot["right"]) / 2
            else plot["right"] - box_width - 8
        )
        box_y = plot["top"] + 8
        canvas.create_rectangle(
            box_x, box_y, box_x + box_width, box_y + box_height,
            fill=self.palette["panel"], outline=self.palette["blue"],
            tags="chart_hover",
        )
        canvas.create_text(
            box_x + 9, box_y + 7, text=text, anchor="nw",
            fill=self.palette["text"],
            font=("Consolas", metrics["chart_hover_font"]),
            tags="chart_hover",
        )

    def _draw_chart_legacy(self):
        if not hasattr(self, "chart"):
            return
        canvas = self.chart
        canvas.delete("all")
        width, height = max(300, canvas.winfo_width()), max(220, canvas.winfo_height())
        p = self.palette
        canvas.configure(bg=p["field"])
        left, right, top, bottom = 52, width - 18, 46, height - 32
        canvas.create_rectangle(left, top, right, bottom, fill=p["field"], outline=p["border"])
        for fraction in (0.25, 0.5, 0.75):
            y_grid = bottom - fraction * (bottom - top)
            canvas.create_line(left, y_grid, right, y_grid, fill=p["grid"], dash=(2, 5))
        if not self.current_output:
            canvas.create_text(
                width / 2, height / 2, text="Your drive trace will appear here after analysis.",
                fill=p["muted"], font=("Segoe UI", 10),
            )
            return
        try:
            frame = pd.read_csv(self.current_output / "fused_native_rate.csv")
        except (OSError, pd.errors.EmptyDataError):
            return
        if frame.empty:
            return
        if len(frame) > 2500:
            frame = frame.iloc[::max(1, len(frame) // 2500)]
        x = pd.to_numeric(frame["elapsed_s"], errors="coerce").to_numpy(float)
        series = (
            ("rpm_fic", "RPM  ·  0–7000", p["blue"], 0, 7000),
            ("afr", "AFR  ·  8–20", p["accent"], 8, 20),
            ("map_psia", "MAP  ·  0–26 PSIA", p["warn"], 0, 26),
            ("o2_bank1", "O2 B1  ·  0–1 V", p["danger"], 0, 1),
        )
        legend_x = left
        for column, label, color, low, high in series:
            canvas.create_oval(legend_x, 17, legend_x + 8, 25, fill=color, outline="")
            canvas.create_text(
                legend_x + 14, 21, text=label, anchor="w", fill=p["muted"],
                font=("Segoe UI Semibold", 8),
            )
            legend_x += 142
            if column not in frame:
                continue
            y = pd.to_numeric(frame[column], errors="coerce").to_numpy(float)
            valid = np.isfinite(x) & np.isfinite(y)
            if valid.sum() < 2:
                continue
            px = left + (x[valid] - np.nanmin(x)) / max(1e-9, np.nanmax(x) - np.nanmin(x)) * (right - left)
            py = bottom - np.clip((y[valid] - low) / (high - low), 0, 1) * (bottom - top)
            coords = [coordinate for pair in zip(px, py) for coordinate in pair]
            canvas.create_line(*coords, fill=color, width=1.6)
        canvas.create_text(left, height - 15, text=f"{x[0]:.0f}s", anchor="w", fill=p["muted"], font=("Segoe UI", 8))
        canvas.create_text(right, height - 15, text=f"{x[-1]:.0f}s", anchor="e", fill=p["muted"], font=("Segoe UI", 8))
        canvas.create_text(left - 8, top, text="100%", anchor="e", fill=p["muted"], font=("Segoe UI", 7))
        canvas.create_text(left - 8, bottom, text="0", anchor="e", fill=p["muted"], font=("Segoe UI", 7))

    def apply_map_deltas(self):
        kind = self.map_kind_var.get()
        if kind == "O2":
            try:
                self._inspect_o2_map()
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc))
            return
        if kind == "Ignition":
            try:
                self._inspect_ignition_map()
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc))
            return
        if kind.startswith("Analog") or kind == "Fuel · MAF":
            try:
                self._inspect_generic_map()
            except Exception as exc:
                messagebox.showerror(APP_NAME, str(exc))
            return
        if not self.current_output:
            messagebox.showinfo(APP_NAME, "Analyze a session first.")
            return
        if self.current_is_demo:
            messagebox.showinfo(APP_NAME, "Analyze your own logs before applying measured-cell deltas.")
            return
        try:
            grid = self.current_map_grid.as_map_grid()
            filename = "maf_measured_cell_deltas.tsv" if kind == "MAF" else "fuel_measured_cell_deltas.tsv"
            delta_column = "suggested_maf_delta_points" if kind == "MAF" else "suggested_fuel_delta_percent"
            deltas_frame = pd.read_csv(self.current_output / filename, sep="\t")
            schema = self._map_schema()
            load_axis = np.asarray(schema.displayed_load_axis(), dtype=float)
            rpm_axis = np.asarray(sorted(schema.rpm_axis), dtype=float)
            expected = (len(load_axis), len(rpm_axis))
            load_rows = self.orientation_var.get().startswith("Load")
            required_shape = expected if load_rows else expected[::-1]
            if (grid.rows, grid.columns) != required_shape:
                raise ValueError(
                    f"This orientation requires a {required_shape[0]}x{required_shape[1]} map; "
                    f"the pasted map is {grid.rows}x{grid.columns}."
                )
            deltas = {}
            for _, row in deltas_frame.dropna(subset=[delta_column]).iterrows():
                load_value = row.get("map_cell_load", row.get("map_cell_psia"))
                load_index = int(np.abs(load_axis - float(load_value)).argmin())
                rpm_index = int(np.abs(rpm_axis - float(row["map_cell_rpm"])).argmin())
                position = (load_index, rpm_index) if load_rows else (rpm_index, load_index)
                deltas[position] = float(row[delta_column])
            result = apply_cell_deltas(grid, deltas)
            _, headers, rows, corner = self._map_axes()
            self.result_map_grid.set_matrix(
                result.values, headers=headers, row_headers=rows, corner_label=corner
            )
            messagebox.showinfo(APP_NAME, f"Applied {len(deltas)} measured-cell delta(s). Unobserved cells were preserved.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))

    def compare_analyses(self):
        try:
            a, _ = analyze_outputs(self.compare_a.get())
            b, _ = analyze_outputs(self.compare_b.get())
        except Exception as exc:
            messagebox.showerror(APP_NAME, str(exc))
            return
        lines = ["Analysis comparison", ""]
        labels = {
            "alignment_score_rpm": "Alignment score (lower is better)",
            "closed_loop_cells": "Closed-loop cells",
            "high_confidence_cells": "High-confidence cells",
            "boost_events": "Boost events",
            "peak_boost_psig": "Peak boost (psig)",
            "median_boost_afr": "Median boost-event AFR",
            "low_rpm_events": "Low-RPM events",
            "o2_switching_hz": "O2 switching (Hz)",
            "o2_hold_events": "O2 one-sided holds",
            "o2_wideband_lag_s": "O2-to-wideband delay (s)",
        }
        for key, label in labels.items():
            left, right = a.get(key), b.get(key)
            if isinstance(left, (int, float)) and isinstance(right, (int, float)) and left is not None and right is not None:
                change = right - left
                lines.append(f"{label}: {left:.2f} → {right:.2f}  ({change:+.2f})")
            else:
                lines.append(f"{label}: {left} → {right}")
        lines += ["", "Different routes do not provide controlled A/B evidence; use this as a coverage and trend comparison."]
        self.compare_text.delete("1.0", tk.END)
        self.compare_text.insert(tk.END, "\n".join(lines))

    def _copy_text(self, widget):
        text = widget.get("1.0", tk.END).strip()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Copied to clipboard.")

    def open_results(self):
        if not self.current_output:
            messagebox.showinfo(APP_NAME, "Analyze a session first.")
            return
        if os.name == "nt":
            os.startfile(self.current_output)
        else:
            messagebox.showinfo(APP_NAME, str(self.current_output))

    def close(self):
        self._hide_tooltip()
        self.settings.update({
            "theme": self.theme,
            "profile_id": self.selected_profile().profile_id,
            "advanced_output": self.advanced_vars["output"].get(),
            "table_preset": self.table_preset,
            "table_colors": self.table_colors,
            "table_heatmap": self.table_heatmap,
            "tablet_mode": self.tablet_mode,
            "chart_signals": self._selected_chart_columns(),
            "chart_scale": self.chart_scale_var.get(),
            "calibration_configs": {
                key: value.to_dict() for key, value in self.calibration_configs.items()
            },
            "custom_profiles": [
                {
                    "profile_id": profile.profile_id, "name": profile.name,
                    "atmospheric_psia": profile.atmospheric_psia,
                    "boost_target_afr": profile.boost_target_afr, "notes": profile.notes,
                }
                for profile in self.profiles
                if profile.profile_id not in {item.profile_id for item in BUILT_IN_PROFILES}
            ],
        })
        try:
            save_settings(self.settings)
        except OSError:
            pass
        self.root.destroy()


def launch():
    root = tk.Tk()
    StudioApp(root)
    root.mainloop()
