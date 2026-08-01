"""Modern F/IC setup helper and calibration-profile editor."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from fi6_importer import FI6ImportError, inspect_fi6, merge_fi6_import
from map_schemas import (
    CalibrationConfig, MapSchema, compare_configs, convert_pressure_axis,
    interpolate_curve, parse_axis, validate_setup,
)


LOAD_SOURCES = ("MAP", "MAF", "TPS", "O2 Bank 1", "O2 Bank 2", "Analog A", "Analog B")
LOAD_UNITS = ("PSIA", "kPa abs", "V", "%")
MODES = ("Percent", "Voltage", "Offset", "Fixed", "Retard")
CHANNELS = (
    ("torque.rpm", "Torque engine RPM"), ("torque.ltft", "Torque long-term fuel trim"),
    ("torque.stft", "Torque short-term fuel trim"), ("torque.timing_deg", "Torque ECU timing advance"),
    ("torque.knock_retard_deg", "Torque knock retard/feedback"),
    ("torque.knock_feedback_counts", "Torque knock feedback (raw counts)"),
    ("torque.knock_sensor_v", "Torque knock-sensor voltage"),
    ("torque.coolant_c", "Torque coolant temperature"),
    ("torque.coolant_f", "Torque coolant temperature (Fahrenheit header)"),
    ("torque.intake_temp_c", "Torque intake-air temperature"),
    ("torque.intake_temp_f", "Torque intake-air temperature (Fahrenheit header)"),
    ("torque.fuel_rail_pressure_psi", "Torque fuel-rail pressure (psi header)"),
    ("torque.fuel_rail_pressure_kpa", "Torque fuel-rail pressure (kPa header)"),
    ("torque.torque_map_abs_psi", "Torque manifold absolute pressure (psi header)"),
    ("torque.torque_map_abs_kpa", "Torque manifold absolute pressure (kPa header)"),
    ("torque.o2_bank1_sensor1_v", "Torque O2 Bank 1 Sensor 1 voltage"),
    ("torque.ecu_wideband_lambda", "Torque ECU wide-range O2 lambda"),
    ("torque.commanded_lambda", "Torque commanded equivalence ratio"),
    ("torque.engine_load_pct", "Torque calculated engine load"),
    ("torque.absolute_load_pct", "Torque absolute load"),
    ("fic.rpm", "F/IC engine RPM"), ("fic.map_psia", "F/IC Engine Load / MAP PSIA"),
    ("fic.ignition_trim", "F/IC ignition trim"), ("fic.afr", "F/IC auxiliary AFR"),
    ("fic.maf_in", "F/IC MAF input"), ("fic.maf_out", "F/IC MAF output"),
    ("fic.analog_a", "F/IC Analog A"), ("fic.analog_b", "F/IC Analog B"),
)


class SetupHelper(ttk.Frame):
    def __init__(self, parent, config: CalibrationConfig, on_save=None):
        super().__init__(parent)
        self.config = CalibrationConfig.from_dict(config.to_dict())
        self.on_save = on_save
        self._build()
        self.load_config(self.config)

    def _build(self):
        top = ttk.Frame(self, style="Panel.TFrame", padding=10)
        top.pack(fill="x", pady=(6, 6))
        ttk.Label(top, text="F/IC SETUP HELPER", style="PanelSection.TLabel").pack(side="left")
        self.name_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.name_var, width=34).pack(side="left", padx=12)
        ttk.Button(top, text="Import JSON", command=self.import_json).pack(side="right")
        self.fi6_import_button = ttk.Button(
            top, text="Import .fi6", command=self.import_fi6
        )
        self.fi6_import_button.pack(side="right", padx=5)
        ttk.Button(top, text="Export JSON", command=self.export_json).pack(side="right", padx=5)
        ttk.Button(top, text="Save configuration", style="Accent.TButton", command=self.save).pack(side="right")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.readiness_tab = ttk.Frame(self.tabs)
        self.maps_tab = ttk.Frame(self.tabs)
        self.core_tab = ttk.Frame(self.tabs)
        self.signals_tab = ttk.Frame(self.tabs)
        self.logger_tab = ttk.Frame(self.tabs)
        self.aux_tab = ttk.Frame(self.tabs)
        self.channels_tab = ttk.Frame(self.tabs)
        self.compare_tab = ttk.Frame(self.tabs)
        for frame, label in (
            (self.readiness_tab, "Readiness"), (self.maps_tab, "Map definitions"),
            (self.core_tab, "Fuel + ignition"), (self.signals_tab, "MAF + O2 + analog"),
            (self.logger_tab, "Logger + output"), (self.aux_tab, "Aux gauge"),
            (self.channels_tab, "Log channels"), (self.compare_tab, "Compare settings"),
        ):
            self.tabs.add(frame, text=label)
        self._build_readiness()
        self._build_maps()
        self._build_core()
        self._build_signals()
        self._build_logger()
        self._build_aux()
        self._build_channels()
        self._build_compare()

    def _build_readiness(self):
        bar = ttk.Frame(self.readiness_tab)
        bar.pack(fill="x", pady=8)
        ttk.Label(
            bar,
            text="This report checks configuration completeness. It cannot certify safe ignition timing.",
            style="Muted.TLabel",
        ).pack(side="left")
        ttk.Button(bar, text="Refresh report", command=self.refresh_readiness).pack(side="right")
        ttk.Button(bar, text="Export report", command=self.export_readiness).pack(side="right", padx=5)
        self.readiness_text = scrolledtext.ScrolledText(self.readiness_tab, wrap="word")
        self.readiness_text.pack(fill="both", expand=True, pady=(0, 8))

    def _build_maps(self):
        top = ttk.Frame(self.maps_tab)
        top.pack(fill="x", pady=8)
        ttk.Label(
            top,
            text="Each map owns 17 load and 21 RPM breakpoints. Never reuse axes merely because dimensions match.",
            style="Muted.TLabel",
        ).pack(side="left")
        ttk.Button(top, text="Edit selected map", command=self.edit_selected_schema).pack(side="right")
        columns = ("source", "units", "mode", "load", "rpm", "configured")
        self.schema_tree = ttk.Treeview(self.maps_tab, columns=columns, show="tree headings")
        self.schema_tree.heading("#0", text="Map")
        self.schema_tree.column("#0", width=190)
        for column, label, width in (
            ("source", "Load source", 95), ("units", "Load units", 90),
            ("mode", "Mode", 90), ("load", "Load breakpoints", 380),
            ("rpm", "RPM range", 130), ("configured", "Ready", 65),
        ):
            self.schema_tree.heading(column, text=label)
            self.schema_tree.column(column, width=width, anchor="w")
        self.schema_tree.pack(fill="both", expand=True, pady=(0, 8))
        self.schema_tree.bind("<Double-Button-1>", lambda _: self.edit_selected_schema())

    def _build_core(self):
        body = ttk.Frame(self.core_tab)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        general = ttk.LabelFrame(body, text="Calibration prerequisites", padding=10)
        fuel = ttk.LabelFrame(body, text="Fuel settings", padding=10)
        ignition = ttk.LabelFrame(body, text="Ignition settings and safety gate", padding=10)
        general.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        fuel.grid(row=0, column=1, sticky="nsew", padx=6)
        ignition.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        for column in range(3):
            body.columnconfigure(column, weight=1)

        self.general_vars = {
            "load_display_units": tk.StringVar(), "atmospheric_psia": tk.StringVar(),
            "user_switch": tk.StringVar(), "rpm_calibrated": tk.BooleanVar(),
            "tps_calibrated": tk.BooleanVar(), "baseline_saved": tk.BooleanVar(),
        }
        self._combo_row(general, 0, "Load display units", self.general_vars["load_display_units"], ("PSIA", "kPa abs"))
        self._entry_row(general, 1, "Atmospheric PSIA", self.general_vars["atmospheric_psia"])
        self._combo_row(general, 2, "User switch", self.general_vars["user_switch"], ("Logger trigger", "Dual Calibration"))
        ttk.Checkbutton(general, text="Named baseline saved", variable=self.general_vars["baseline_saved"]).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(general, text="RPM calibration verified", variable=self.general_vars["rpm_calibrated"]).grid(row=4, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(general, text="TPS calibration verified", variable=self.general_vars["tps_calibrated"]).grid(row=5, column=0, columnspan=2, sticky="w", pady=4)

        self.fuel_vars = {
            key: tk.StringVar() for key in (
                "injector_response_us", "load_input", "accel_sensitivity_pct",
                "accel_fuel_pct", "accel_limit_pct", "accel_duration_ms",
            )
        }
        self._entry_row(fuel, 0, "Injector response µs", self.fuel_vars["injector_response_us"])
        self._combo_row(fuel, 1, "Fuel load input", self.fuel_vars["load_input"], ("MAP", "MAF", "TPS"))
        self._entry_row(fuel, 2, "Accel sensitivity %", self.fuel_vars["accel_sensitivity_pct"])
        self._entry_row(fuel, 3, "Accel fuel %", self.fuel_vars["accel_fuel_pct"])
        self._entry_row(fuel, 4, "Accel limit %", self.fuel_vars["accel_limit_pct"])
        self._entry_row(fuel, 5, "Accel duration ms", self.fuel_vars["accel_duration_ms"])

        self.ignition_vars = {
            "load_input": tk.StringVar(), "slew_deg_per_5ms": tk.StringVar(),
            "max_retard_attention_deg": tk.StringVar(),
            "crank_cam_wiring_verified": tk.BooleanVar(),
            "knock_monitoring": tk.BooleanVar(), "fuel_pressure_monitoring": tk.BooleanVar(),
        }
        self._combo_row(ignition, 0, "Load input", self.ignition_vars["load_input"], ("MAP", "MAF", "TPS"))
        self._entry_row(ignition, 1, "Slew ° / 5 ms", self.ignition_vars["slew_deg_per_5ms"])
        self._entry_row(ignition, 2, "Max-retard attention °", self.ignition_vars["max_retard_attention_deg"])
        ttk.Checkbutton(ignition, text="Crank/cam wiring verified", variable=self.ignition_vars["crank_cam_wiring_verified"]).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(ignition, text="Appropriate knock monitoring", variable=self.ignition_vars["knock_monitoring"]).grid(row=4, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(ignition, text="Fuel pressure verified under load", variable=self.ignition_vars["fuel_pressure_monitoring"]).grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(
            ignition,
            text="F/IC ignition cells are negative retard only. Removing retard adds effective timing. "
                 "Excessive retard can also raise exhaust heat and cause misfire.",
            wraplength=310, style="Muted.TLabel",
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))

    def _build_signals(self):
        body = ttk.Frame(self.signals_tab)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        self.maf_vars = {"load_input": tk.StringVar(), "mode": tk.StringVar(), "max_voltage_clamp": tk.StringVar()}
        self.o2_vars = {
            "load_input": tk.StringVar(), "mode": tk.StringVar(), "period_ms": tk.StringVar(),
            "start_delay_s": tk.StringVar(), "bank1_hi_v": tk.StringVar(), "bank1_lo_v": tk.StringVar(),
            "bank2_hi_v": tk.StringVar(), "bank2_lo_v": tk.StringVar(),
            "high_level_drive": tk.BooleanVar(), "view_as_afr": tk.BooleanVar(),
        }
        self.analog_a_vars = {"load_input": tk.StringVar(), "mode": tk.StringVar()}
        self.analog_b_vars = {"load_input": tk.StringVar(), "mode": tk.StringVar()}
        frames = [
            ttk.LabelFrame(body, text="MAF", padding=10),
            ttk.LabelFrame(body, text="O2", padding=10),
            ttk.LabelFrame(body, text="Analog A / B", padding=10),
        ]
        for col, frame in enumerate(frames):
            frame.grid(row=0, column=col, sticky="nsew", padx=5)
            body.columnconfigure(col, weight=1)
        self._combo_row(frames[0], 0, "Load input", self.maf_vars["load_input"], ("MAP", "MAF", "TPS"))
        self._combo_row(frames[0], 1, "Mode", self.maf_vars["mode"], ("Percent", "Voltage"))
        self._entry_row(frames[0], 2, "Max voltage clamp", self.maf_vars["max_voltage_clamp"])
        self._combo_row(frames[1], 0, "Load input", self.o2_vars["load_input"], LOAD_SOURCES)
        self._combo_row(frames[1], 1, "Mode", self.o2_vars["mode"], ("Fixed", "Percent", "Offset", "Voltage"))
        for row, (label, key) in enumerate((
            ("Period ms", "period_ms"), ("Start delay s", "start_delay_s"),
            ("Bank 1 high V", "bank1_hi_v"), ("Bank 1 low V", "bank1_lo_v"),
            ("Bank 2 high V", "bank2_hi_v"), ("Bank 2 low V", "bank2_lo_v"),
        ), start=2):
            self._entry_row(frames[1], row, label, self.o2_vars[key])
        ttk.Checkbutton(frames[1], text="High-level drive", variable=self.o2_vars["high_level_drive"]).grid(row=8, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(frames[1], text="View map as AFR", variable=self.o2_vars["view_as_afr"]).grid(row=9, column=0, columnspan=2, sticky="w")
        self._combo_row(frames[2], 0, "Analog A load", self.analog_a_vars["load_input"], LOAD_SOURCES)
        self._combo_row(frames[2], 1, "Analog A mode", self.analog_a_vars["mode"], ("Percent", "Offset", "Voltage"))
        self._combo_row(frames[2], 2, "Analog B load", self.analog_b_vars["load_input"], LOAD_SOURCES)
        self._combo_row(frames[2], 3, "Analog B mode", self.analog_b_vars["mode"], ("Percent", "Offset", "Voltage"))

    def _build_logger(self):
        body = ttk.Frame(self.logger_tab)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        logger = ttk.LabelFrame(body, text="F/IC logger", padding=10)
        output = ttk.LabelFrame(body, text="Switched 12 V output", padding=10)
        logger.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        output.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        self.logger_vars = {key: tk.StringVar() for key in (
            "load_above", "tps_above_pct", "rpm_above", "sample_rate_ms", "mode",
        )}
        self._combo_row(logger, 0, "Logging mode", self.logger_vars["mode"], ("PC", "Internal"))
        for row, (label, key) in enumerate((
            ("Load above", "load_above"), ("TPS above %", "tps_above_pct"),
            ("RPM above", "rpm_above"), ("Sample rate ms", "sample_rate_ms"),
        ), start=1):
            self._entry_row(logger, row, label, self.logger_vars[key])
        ttk.Label(
            logger,
            text="Internal logging requires every trip condition and the trigger behavior described by the selected user-switch mode.",
            wraplength=420, style="Muted.TLabel",
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.switched_vars = {key: tk.StringVar() for key in (
            "on_load_above", "on_tps_above", "on_rpm_above",
            "off_load_below", "off_tps_below", "off_rpm_below",
        )}
        for row, (label, key) in enumerate((
            ("On: load above", "on_load_above"), ("On: TPS above", "on_tps_above"),
            ("On: RPM above", "on_rpm_above"), ("Off: load below", "off_load_below"),
            ("Off: TPS below", "off_tps_below"), ("Off: RPM below", "off_rpm_below"),
        )):
            self._entry_row(output, row, label, self.switched_vars[key])

    def _build_aux(self):
        body = ttk.Frame(self.aux_tab)
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.LabelFrame(body, text="Gauge appearance", padding=10)
        right = ttk.LabelFrame(body, text="10-point voltage conversion", padding=10)
        left.pack(side="left", fill="y", padx=(0, 6))
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.aux_vars = {key: tk.StringVar() for key in (
            "face_name", "units", "digit_dp", "scale_dp", "scale_min", "scale_max",
            "major_ticks", "minor_ticks", "yellow_start", "red_start", "alarm",
        )}
        for row, (label, key) in enumerate((
            ("Face name", "face_name"), ("Units", "units"), ("Digit decimals", "digit_dp"),
            ("Scale decimals", "scale_dp"), ("Scale minimum", "scale_min"),
            ("Scale maximum", "scale_max"), ("Major ticks", "major_ticks"),
            ("Minor ticks", "minor_ticks"), ("Yellow starts", "yellow_start"),
            ("Red starts", "red_start"), ("Alarm", "alarm"),
        )):
            self._entry_row(left, row, label, self.aux_vars[key])
        ttk.Label(right, text="Volts in").grid(row=0, column=0, sticky="w")
        ttk.Label(right, text="Meter value").grid(row=0, column=1, sticky="w")
        self.aux_curve_vars = []
        for row in range(10):
            voltage, meter = tk.StringVar(), tk.StringVar()
            ttk.Entry(right, textvariable=voltage, width=12).grid(row=row + 1, column=0, sticky="ew", padx=(0, 5), pady=2)
            ttk.Entry(right, textvariable=meter, width=12).grid(row=row + 1, column=1, sticky="ew", pady=2)
            self.aux_curve_vars.append((voltage, meter))
        self.aux_test_v = tk.StringVar(value="2.5")
        self.aux_test_result = tk.StringVar(value="—")
        ttk.Entry(right, textvariable=self.aux_test_v, width=10).grid(row=12, column=0, sticky="w", pady=(10, 0))
        ttk.Button(right, text="Convert voltage", command=self.test_aux_curve).grid(row=12, column=1, sticky="w", pady=(10, 0))
        ttk.Label(right, textvariable=self.aux_test_result).grid(row=13, column=0, columnspan=2, sticky="w", pady=4)

    def _build_channels(self):
        ttk.Label(
            self.channels_tab,
            text="Optional exact CSV/TXT headers override automatic aliases. Leave blank to auto-detect.",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=8)
        frame = ttk.Frame(self.channels_tab)
        frame.pack(fill="both", expand=True)
        self.channel_vars = {}
        for row, (key, label) in enumerate(CHANNELS):
            variable = tk.StringVar()
            self.channel_vars[key] = variable
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(4, 10), pady=2)
            ttk.Entry(frame, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=2)
        frame.columnconfigure(1, weight=1)

    def _build_compare(self):
        top = ttk.Frame(self.compare_tab)
        top.pack(fill="x", pady=8)
        self.compare_a_var, self.compare_b_var = tk.StringVar(), tk.StringVar()
        for row, (label, variable) in enumerate((
            ("Earlier configuration", self.compare_a_var),
            ("Later configuration", self.compare_b_var),
        )):
            ttk.Label(top, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            ttk.Entry(top, textvariable=variable).grid(row=row, column=1, sticky="ew")
            ttk.Button(top, text="Browse", command=lambda v=variable: self._browse_json(v)).grid(row=row, column=2, padx=5)
        ttk.Button(top, text="Compare", command=self.compare_files).grid(row=0, column=3, rowspan=2)
        top.columnconfigure(1, weight=1)
        self.compare_text = scrolledtext.ScrolledText(self.compare_tab, wrap="none")
        self.compare_text.pack(fill="both", expand=True, pady=(0, 8))

    @staticmethod
    def _entry_row(parent, row, label, variable):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(parent, textvariable=variable, width=16).grid(row=row, column=1, sticky="ew", pady=3)
        parent.columnconfigure(1, weight=1)

    @staticmethod
    def _combo_row(parent, row, label, variable, values):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Combobox(parent, textvariable=variable, values=values, state="readonly", width=15).grid(row=row, column=1, sticky="ew", pady=3)
        parent.columnconfigure(1, weight=1)

    def load_config(self, config):
        self.config = CalibrationConfig.from_dict(config.to_dict())
        self.name_var.set(self.config.name)
        self._set_group(self.general_vars, self.config.setup["general"])
        self._set_group(self.fuel_vars, self.config.setup["fuel"])
        self._set_group(self.ignition_vars, self.config.setup["ignition"])
        self._set_group(self.maf_vars, self.config.setup["maf"])
        self._set_group(self.o2_vars, self.config.setup["o2"])
        self._set_group(self.analog_a_vars, self.config.setup["analog_a"])
        self._set_group(self.analog_b_vars, self.config.setup["analog_b"])
        self._set_group(self.logger_vars, self.config.setup["logger"])
        self._set_group(self.switched_vars, self.config.setup["switched_12v"])
        self._set_group(self.aux_vars, self.config.setup["aux_gauge"])
        curve = self.config.setup["aux_gauge"].get("curve", [])
        for index, (voltage, meter) in enumerate(self.aux_curve_vars):
            voltage.set(curve[index][0] if index < len(curve) else "")
            meter.set(curve[index][1] if index < len(curve) else "")
        for key, variable in self.channel_vars.items():
            variable.set(self.config.channel_aliases.get(key, ""))
        self.refresh_schema_tree()
        self.refresh_readiness()

    @staticmethod
    def _set_group(variables, values):
        for key, variable in variables.items():
            variable.set(values.get(key, ""))

    def collect(self):
        config = CalibrationConfig.from_dict(self.config.to_dict())
        config.name = self.name_var.get().strip() or "Unnamed calibration"
        self._collect_group(config.setup["general"], self.general_vars)
        self._collect_group(config.setup["fuel"], self.fuel_vars)
        self._collect_group(config.setup["ignition"], self.ignition_vars)
        self._collect_group(config.setup["maf"], self.maf_vars)
        self._collect_group(config.setup["o2"], self.o2_vars)
        self._collect_group(config.setup["analog_a"], self.analog_a_vars)
        self._collect_group(config.setup["analog_b"], self.analog_b_vars)
        self._collect_group(config.setup["logger"], self.logger_vars)
        self._collect_group(config.setup["switched_12v"], self.switched_vars)
        self._collect_group(config.setup["aux_gauge"], self.aux_vars)
        curve = []
        for voltage, meter in self.aux_curve_vars:
            if not voltage.get().strip() and not meter.get().strip():
                continue
            curve.append([float(voltage.get()), float(meter.get())])
        config.setup["aux_gauge"]["curve"] = curve
        config.channel_aliases = {
            key: variable.get().strip() for key, variable in self.channel_vars.items()
            if variable.get().strip()
        }
        return config

    @staticmethod
    def _collect_group(target, variables):
        for key, variable in variables.items():
            if isinstance(variable, tk.BooleanVar):
                target[key] = bool(variable.get())
                continue
            value = variable.get().strip()
            original = target.get(key)
            if isinstance(original, (int, float)) and value:
                parsed = float(value)
                target[key] = int(parsed) if isinstance(original, int) else parsed
            else:
                target[key] = value

    def save(self):
        try:
            config = self.collect()
            self.config = config
            if self.on_save:
                self.on_save(CalibrationConfig.from_dict(config.to_dict()))
            self.refresh_readiness()
            messagebox.showinfo("F/IC Setup Helper", "Configuration saved. Re-run analysis after changing axes or load sources.")
        except Exception as exc:
            messagebox.showerror("F/IC Setup Helper", str(exc))

    def refresh_schema_tree(self):
        self.schema_tree.delete(*self.schema_tree.get_children())
        for map_id, schema in self.config.schemas.items():
            loads = ", ".join(f"{value:g}" for value in schema.displayed_load_axis())
            rpms = sorted(schema.rpm_axis)
            self.schema_tree.insert(
                "", "end", iid=map_id, text=schema.name,
                values=(schema.load_source, schema.load_units, schema.mode, loads,
                        f"{rpms[0]:g}–{rpms[-1]:g} · {len(rpms)}", "yes" if schema.configured else "no"),
            )

    def edit_selected_schema(self):
        selection = self.schema_tree.selection()
        if not selection:
            messagebox.showinfo("Map definitions", "Select a map first.")
            return
        map_id = selection[0]
        schema = deepcopy(self.config.schemas[map_id])
        dialog = tk.Toplevel(self)
        dialog.title(f"Edit {schema.name}")
        dialog.transient(self)
        panel = ttk.Frame(dialog, padding=14)
        panel.pack(fill="both", expand=True)
        variables = {
            "name": tk.StringVar(value=schema.name),
            "source": tk.StringVar(value=schema.load_source),
            "units": tk.StringVar(value=schema.load_units),
            "mode": tk.StringVar(value=schema.mode),
            "cell_units": tk.StringVar(value=schema.cell_units),
            "configured": tk.BooleanVar(value=schema.configured),
            "load": tk.StringVar(value=", ".join(f"{value:g}" for value in schema.displayed_load_axis())),
            "rpm": tk.StringVar(value=", ".join(f"{value:g}" for value in sorted(schema.rpm_axis))),
        }
        self._entry_row(panel, 0, "Map name", variables["name"])
        self._combo_row(panel, 1, "Load source", variables["source"], LOAD_SOURCES)
        self._combo_row(panel, 2, "Load units", variables["units"], LOAD_UNITS)
        self._combo_row(panel, 3, "Mode", variables["mode"], MODES)
        self._entry_row(panel, 4, "Cell units", variables["cell_units"])
        ttk.Label(panel, text="17 load breakpoints").grid(row=5, column=0, sticky="nw", pady=3)
        ttk.Entry(panel, textvariable=variables["load"], width=90).grid(row=5, column=1, sticky="ew", pady=3)
        ttk.Label(panel, text="21 RPM breakpoints").grid(row=6, column=0, sticky="nw", pady=3)
        ttk.Entry(panel, textvariable=variables["rpm"], width=90).grid(row=6, column=1, sticky="ew", pady=3)
        ttk.Checkbutton(panel, text="Map is configured and available", variable=variables["configured"]).grid(row=7, column=0, columnspan=2, sticky="w", pady=5)

        def convert_units():
            old, new = schema.load_units, variables["units"].get()
            if old == new:
                return
            try:
                axis = parse_axis(variables["load"].get(), 17, "Load")
                converted = convert_pressure_axis(axis, old, new)
                variables["load"].set(", ".join(f"{value:.3f}" for value in converted))
                schema.load_units = new
            except ValueError as exc:
                messagebox.showerror("Map definitions", str(exc), parent=dialog)

        ttk.Button(panel, text="Convert PSIA ↔ kPa", command=convert_units).grid(row=8, column=0, sticky="w", pady=(8, 0))

        def apply():
            try:
                loads = parse_axis(variables["load"].get(), 17, "Load")
                rpms = parse_axis(variables["rpm"].get(), 21, "RPM")
                edited = MapSchema(
                    map_id, variables["name"].get().strip(), sorted(loads), sorted(rpms),
                    variables["source"].get(), variables["units"].get(),
                    variables["mode"].get(), variables["cell_units"].get().strip(),
                    load_descending=loads[0] > loads[-1], configured=variables["configured"].get(),
                )
                issues = edited.validate()
                if issues:
                    raise ValueError(" ".join(issues))
                self.config.schemas[map_id] = edited
                self.refresh_schema_tree()
                dialog.destroy()
            except ValueError as exc:
                messagebox.showerror("Map definitions", str(exc), parent=dialog)

        actions = ttk.Frame(panel)
        actions.grid(row=8, column=1, sticky="e", pady=(8, 0))
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="left")
        ttk.Button(actions, text="Apply", style="Accent.TButton", command=apply).pack(side="left", padx=5)
        dialog.grab_set()

    def refresh_readiness(self):
        try:
            config = self.collect()
            issues = validate_setup(config)
        except Exception as exc:
            issues = []
            text = f"STOP · Setup values could not be parsed\n\n{exc}"
        else:
            order = {"stop": 0, "review": 1, "info": 2}
            issues.sort(key=lambda issue: order.get(issue.severity, 9))
            lines = [
                f"READINESS REPORT · {config.name}",
                f"Generated {datetime.now():%Y-%m-%d %H:%M}",
                "",
                "IGNITION SAFETY BOUNDARY",
                "This helper validates configuration and evidence. It does not calculate optimal timing, certify knock margin, or authorize removing retard.",
                "",
            ]
            if not issues:
                lines.append("No configuration issues detected. Mechanical and tuning verification is still required.")
            for issue in issues:
                lines += [f"{issue.severity.upper()} · {issue.section}", issue.message, ""]
            text = "\n".join(lines)
        self.readiness_text.delete("1.0", tk.END)
        self.readiness_text.insert(tk.END, text)

    def export_readiness(self):
        value = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text report", "*.txt")])
        if value:
            Path(value).write_text(self.readiness_text.get("1.0", tk.END), encoding="utf-8")

    def export_json(self):
        try:
            config = self.collect()
        except Exception as exc:
            messagebox.showerror("Export configuration", str(exc))
            return
        value = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Calibration configuration", "*.json")])
        if value:
            Path(value).write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")

    def import_json(self):
        value = filedialog.askopenfilename(filetypes=[("Calibration configuration", "*.json")])
        if not value:
            return
        try:
            config = CalibrationConfig.from_dict(json.loads(Path(value).read_text(encoding="utf-8")))
            self.load_config(config)
        except Exception as exc:
            messagebox.showerror("Import configuration", str(exc))

    def import_fi6(self):
        value = filedialog.askopenfilename(
            title="Inspect an AEM F/IC 6 calibration",
            filetypes=[
                ("AEM F/IC 6 calibration", "*.fi6"),
                ("All files", "*.*"),
            ],
        )
        if not value:
            return
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            imported = inspect_fi6(value)
        except FI6ImportError as exc:
            messagebox.showerror("Read-only FI6 importer", str(exc), parent=self)
            return
        except Exception as exc:
            messagebox.showerror(
                "Read-only FI6 importer",
                f"The calibration could not be inspected.\n\n{exc}",
                parent=self,
            )
            return
        finally:
            self.configure(cursor="")
        self._show_fi6_preview(imported)

    def _show_fi6_preview(self, imported):
        dialog = tk.Toplevel(self)
        dialog.title(f"Read-only FI6 preview · {imported.source_path.name}")
        dialog.geometry("1050x740")
        dialog.minsize(820, 560)
        dialog.transient(self.winfo_toplevel())

        outer = ttk.Frame(dialog, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer,
            text="READ-ONLY F/IC CALIBRATION PREVIEW",
            style="PanelSection.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text=(
                "The source was opened read-only. Select exactly what to stage in "
                "Studio; the .fi6 file will never be edited or written back."
            ),
            style="Muted.TLabel",
            wraplength=990,
        ).pack(anchor="w", pady=(3, 10))

        identity = ttk.LabelFrame(outer, text="Source identity", padding=10)
        identity.pack(fill="x")
        identity.columnconfigure(1, weight=1)
        identity_rows = (
            ("File", str(imported.source_path)),
            (
                "Database",
                f"AEM FI6 {imported.database_version} · "
                f"active snapshot {imported.snapshot_id} of {imported.snapshot_count}",
            ),
            ("SHA-256", imported.source_sha256),
        )
        for row, (label, value) in enumerate(identity_rows):
            ttk.Label(identity, text=label, style="Muted.TLabel").grid(
                row=row, column=0, sticky="nw", padx=(0, 10), pady=2
            )
            ttk.Label(identity, text=value, wraplength=860).grid(
                row=row, column=1, sticky="w", pady=2
            )

        split = ttk.PanedWindow(outer, orient="vertical")
        split.pack(fill="both", expand=True, pady=10)
        map_panel = ttk.LabelFrame(split, text="Map blocks · choose what to import", padding=9)
        detail_panel = ttk.LabelFrame(split, text="Evidence, scope, and limitations", padding=9)
        split.add(map_panel, weight=3)
        split.add(detail_panel, weight=2)

        headers = ("Import", "Map", "Routing", "Cells", "Range", "Confidence")
        widths = (8, 28, 24, 14, 22, 12)
        for column, (header, width) in enumerate(zip(headers, widths)):
            ttk.Label(map_panel, text=header, style="Muted.TLabel", width=width).grid(
                row=0, column=column, sticky="w", padx=3, pady=(0, 5)
            )
        map_panel.columnconfigure(1, weight=1)
        selected = {}
        for row, (map_id, item) in enumerate(imported.maps.items(), start=1):
            default_selected = item.confidence == "high" and item.nonzero_cells > 0
            selected[map_id] = tk.BooleanVar(value=default_selected)
            ttk.Checkbutton(map_panel, variable=selected[map_id]).grid(
                row=row, column=0, sticky="w", padx=3, pady=2
            )
            ttk.Label(map_panel, text=item.name).grid(
                row=row, column=1, sticky="w", padx=3, pady=2
            )
            ttk.Label(
                map_panel,
                text=f"{item.load_source} · {item.load_units} · {item.mode}",
            ).grid(row=row, column=2, sticky="w", padx=3, pady=2)
            ttk.Label(
                map_panel,
                text=f"{item.nonzero_cells}/357 nonzero",
            ).grid(row=row, column=3, sticky="w", padx=3, pady=2)
            ttk.Label(
                map_panel,
                text=f"{item.minimum:g} to {item.maximum:g} {item.cell_units}",
            ).grid(row=row, column=4, sticky="w", padx=3, pady=2)
            ttk.Label(map_panel, text=item.confidence.title()).grid(
                row=row, column=5, sticky="w", padx=3, pady=2
            )

        option_bar = ttk.Frame(map_panel)
        option_bar.grid(
            row=len(imported.maps) + 1, column=0, columnspan=6,
            sticky="ew", pady=(10, 0)
        )
        import_axes = tk.BooleanVar(value=True)
        import_values = tk.BooleanVar(value=True)
        import_general = tk.BooleanVar(value=True)
        import_aux = tk.BooleanVar(value=True)
        import_hints = tk.BooleanVar(value=True)
        for label, variable in (
            ("Axes/routing", import_axes),
            ("Map values", import_values),
            ("Safe general settings", import_general),
            ("AFR gauge curve", import_aux),
            ("Validated mode hints", import_hints),
        ):
            ttk.Checkbutton(option_bar, text=label, variable=variable).pack(
                side="left", padx=(0, 14)
            )

        details = scrolledtext.ScrolledText(
            detail_panel, wrap="word", height=10, padx=7, pady=7
        )
        details.pack(fill="both", expand=True)
        detail_lines = [
            "WHAT IS IMPORTED",
            (
                "Selected map values and their own 17 load × 21 RPM breakpoints; "
                f"load display units ({imported.safe_general.get('load_display_units', 'unknown')}); "
                "the named AFR gauge and ten-point voltage curve; and mode hints "
                "that were independently checked in this database version."
            ),
            "",
            "WHAT IS DELIBERATELY PRESERVED",
            (
                "Injector response, acceleration enrichment, ignition slew, MAF "
                "clamp, O2 switching voltages, logger triggers, switched-output "
                "thresholds, wiring status, and safety acknowledgements remain at "
                "their current Studio values. FI6 stores several of these in "
                "hardware-scaled fields that are not yet independently validated."
            ),
            "",
            "FILE METADATA",
        ]
        detail_lines.extend(
            f"  {key.replace('_', ' ')}: {value}"
            for key, value in imported.metadata.items()
        )
        detail_lines += ["", "WARNINGS"]
        detail_lines.extend(f"  • {warning}" for warning in imported.warnings)
        detail_lines += ["", "MAP NOTES"]
        for item in imported.maps.values():
            if item.note:
                detail_lines.append(f"  • {item.name}: {item.note}")
        details.insert("1.0", "\n".join(detail_lines))
        details.configure(state="disabled")

        status = tk.StringVar(
            value="Defaults select only validated, non-zero, high-confidence maps."
        )
        ttk.Label(outer, textvariable=status, style="Muted.TLabel").pack(
            anchor="w", pady=(0, 5)
        )
        actions = ttk.Frame(outer)
        actions.pack(fill="x")
        ttk.Button(actions, text="Cancel", command=dialog.destroy).pack(side="right")

        def apply_selected():
            chosen = {key for key, variable in selected.items() if variable.get()}
            if not chosen and not (import_general.get() or import_aux.get()):
                status.set("Select at least one map or a settings group to import.")
                return
            if chosen and not (import_axes.get() or import_values.get()):
                status.set("Enable Axes/routing, Map values, or both.")
                return
            try:
                current = self.collect()
                merged = merge_fi6_import(
                    current,
                    imported,
                    chosen,
                    import_axes=import_axes.get(),
                    import_values=import_values.get(),
                    import_general=import_general.get(),
                    import_aux=import_aux.get(),
                    import_mode_hints=import_hints.get(),
                )
                self.load_config(merged)
            except Exception as exc:
                messagebox.showerror(
                    "Read-only FI6 importer", str(exc), parent=dialog
                )
                return
            dialog.destroy()
            map_names = ", ".join(imported.maps[key].name for key in sorted(chosen))
            messagebox.showinfo(
                "Read-only FI6 importer",
                (
                    "The selected calibration data is staged in Setup Helper.\n\n"
                    f"Maps: {map_names or 'none'}\n\n"
                    "Review the map definitions and readiness report, then click "
                    "Save configuration to make the staged data active in Studio. "
                    "The source .fi6 file was not changed."
                ),
                parent=self,
            )

        ttk.Button(
            actions,
            text="Stage selected import",
            style="Accent.TButton",
            command=apply_selected,
        ).pack(side="right", padx=6)
        dialog.grab_set()

    def test_aux_curve(self):
        try:
            curve = [
                [float(voltage.get()), float(meter.get())]
                for voltage, meter in self.aux_curve_vars
                if voltage.get().strip() or meter.get().strip()
            ]
            result = interpolate_curve(curve, float(self.aux_test_v.get()))
            self.aux_test_result.set(f"{self.aux_test_v.get()} V → {result:.3f} {self.aux_vars['units'].get()}")
        except Exception as exc:
            self.aux_test_result.set(str(exc))

    @staticmethod
    def _browse_json(variable):
        value = filedialog.askopenfilename(filetypes=[("Calibration configuration", "*.json")])
        if value:
            variable.set(value)

    def compare_files(self):
        try:
            left = CalibrationConfig.from_dict(json.loads(Path(self.compare_a_var.get()).read_text(encoding="utf-8")))
            right = CalibrationConfig.from_dict(json.loads(Path(self.compare_b_var.get()).read_text(encoding="utf-8")))
            differences = compare_configs(left, right)
            lines = [f"{left.name} → {right.name}", "", f"{len(differences)} difference(s)", ""]
            for row in differences:
                lines.append(f"{row['setting']}\n  {row['earlier']}  →  {row['later']}\n")
            self.compare_text.delete("1.0", tk.END)
            self.compare_text.insert(tk.END, "\n".join(lines))
        except Exception as exc:
            messagebox.showerror("Compare configurations", str(exc))
