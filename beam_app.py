import csv
import json
import math
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk
from reportlab.platypus.doctemplate import LayoutError

from calculation_sheet import write_calculation_sheet


STEEL = {
    "label": "Steel W-shapes",
    "E": 29000.0,
    "Fb": 30.0,
    "sections": [
        {"name": "W8x10", "I": 30.8, "S": 7.81, "weight": 10.0},
        {"name": "W10x12", "I": 53.8, "S": 10.9, "weight": 12.0},
        {"name": "W12x26", "I": 204.0, "S": 33.4, "weight": 26.0},
        {"name": "W14x22", "I": 199.0, "S": 29.0, "weight": 22.0},
        {"name": "W16x26", "I": 301.0, "S": 38.4, "weight": 26.0},
        {"name": "W18x35", "I": 510.0, "S": 57.6, "weight": 35.0},
        {"name": "W21x44", "I": 843.0, "S": 81.6, "weight": 44.0},
        {"name": "W24x55", "I": 1350.0, "S": 114.0, "weight": 55.0},
    ],
}

WOOD = {
    "label": "Douglas Fir-Larch No. 2",
    "E": 1600.0,
    "Fb": 0.900,
    "sections": [
        {"name": "2x8", "I": 47.63, "S": 13.14},
        {"name": "2x10", "I": 98.93, "S": 21.39},
        {"name": "2x12", "I": 177.98, "S": 31.64},
    ],
}


def clamp(value, low, high):
    return max(low, min(high, value))


def unique_sorted(values, tolerance=1e-9):
    result = []
    for value in sorted(set(values)):
        if not result or abs(value - result[-1]) > tolerance:
            result.append(value)
    return result


def safe_float(value, default=0.0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def number_text(value, digits):
    if not math.isfinite(value) or abs(value) < 0.5 * 10 ** (-digits):
        value = 0.0
    return f"{value:.{digits}f}"


def compact(value):
    if not math.isfinite(value):
        return "0"
    return str(round(value, 2)).rstrip("0").rstrip(".") if round(value, 2) != 0 else "0"


def create_design_document(support, span, material_key, section_index,
                           custom_section, deflection_limit, loads):
    if section_index == -1:
        section = {
            "type": "custom",
            "properties": {
                key: custom_section[key]
                for key in ("name", "I", "S", "E", "Fb", "weight")
            },
        }
    else:
        catalog = STEEL if material_key == "steel" else WOOD
        section = {
            "type": "catalog",
            "name": catalog["sections"][section_index]["name"],
        }

    saved_loads = []
    for load in loads:
        fields = ("type", "magnitude", "position") if load["type"] == "point" else (
            "type", "magnitude", "start", "end"
        )
        saved_loads.append({field: load[field] for field in fields})

    return {
        "format_version": 1,
        "support": support,
        "span": span,
        "material": material_key,
        "section": section,
        "deflection_limit": deflection_limit,
        "loads": saved_loads,
    }


def parse_design_document(document):
    def require_number(value, name, minimum=None, maximum=None):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a number.")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} must be finite.")
        if minimum is not None and number < minimum:
            raise ValueError(f"{name} must be at least {minimum}.")
        if maximum is not None and number > maximum:
            raise ValueError(f"{name} must be at most {maximum}.")
        return number

    if not isinstance(document, dict):
        raise ValueError("The file must contain a JSON object.")
    format_version = document.get("format_version")
    if isinstance(format_version, bool) or format_version != 1:
        raise ValueError("Unsupported design file version.")

    support = document.get("support")
    if support not in ("simple", "cantilever"):
        raise ValueError("Support must be 'simple' or 'cantilever'.")
    span = require_number(document.get("span"), "Span", 4.0, 40.0)
    material_key = document.get("material")
    if material_key not in ("steel", "wood"):
        raise ValueError("Material must be 'steel' or 'wood'.")
    deflection_limit = document.get("deflection_limit")
    if isinstance(deflection_limit, bool) or deflection_limit not in (240, 360):
        raise ValueError("Deflection limit must be 240 or 360.")

    section_data = document.get("section")
    if not isinstance(section_data, dict):
        raise ValueError("Section data is missing.")
    section_index = None
    custom_section = None
    if section_data.get("type") == "catalog":
        name = section_data.get("name")
        sections = (STEEL if material_key == "steel" else WOOD)["sections"]
        section_index = next(
            (index for index, item in enumerate(sections) if item["name"] == name),
            None,
        )
        if section_index is None:
            raise ValueError(f"Unknown {material_key} section: {name!r}.")
    elif section_data.get("type") == "custom":
        properties = section_data.get("properties")
        if not isinstance(properties, dict):
            raise ValueError("Custom section properties are missing.")
        name = properties.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > 24:
            raise ValueError("Custom section name must contain 1 to 24 characters.")
        custom_section = {"name": name.strip()}
        for field in ("I", "S", "E", "Fb"):
            custom_section[field] = require_number(properties.get(field), field, 0.000001)
        weight = properties.get("weight")
        custom_section["weight"] = (
            None if weight is None else require_number(weight, "Weight", 0.0)
        )
        section_index = -1
    else:
        raise ValueError("Section type must be 'catalog' or 'custom'.")

    load_data = document.get("loads")
    if not isinstance(load_data, list):
        raise ValueError("Loads must be a JSON array.")
    loads = []
    for index, item in enumerate(load_data, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Load {index} must be a JSON object.")
        load_type = item.get("type")
        if load_type not in ("point", "uniform"):
            raise ValueError(f"Load {index} type must be 'point' or 'uniform'.")
        load = {
            "id": index,
            "type": load_type,
            "magnitude": require_number(item.get("magnitude"), f"Load {index} magnitude", 0.0),
        }
        position_fields = ("position",) if load_type == "point" else ("start", "end")
        for field in position_fields:
            load[field] = require_number(item.get(field), f"Load {index} {field}", 0.0, 40.0)
        loads.append(load)

    return {
        "support": support,
        "span": span,
        "material_key": material_key,
        "section_index": section_index,
        "custom_section": custom_section,
        "deflection_limit": int(deflection_limit),
        "loads": loads,
    }


def analysis_csv_rows(result):
    span = result["L"]
    sample_count = int(math.ceil(span / 0.25))
    x_values = [min(index * 0.25, span) for index in range(sample_count + 1)]
    x_values.extend(load["x"] for load in result["points"])
    for load in result["uniforms"]:
        x_values.extend((load["start"], load["end"]))

    return [
        (
            round(x, 6),
            round(result["shear_at"](x), 6),
            round(result["moment_at"](x), 6),
            round(result["deflection_at"](x), 6),
        )
        for x in unique_sorted(x_values)
    ]


def write_analysis_csv(file_object, result):
    writer = csv.writer(file_object)
    writer.writerow(("x (ft)", "V (kips)", "M (kip-ft)", "Deflection (in)"))
    writer.writerows(analysis_csv_rows(result))


class BeamAnalyzer:
    def __init__(self, span, support, loads, section, E, Fb):
        self.span = span
        self.support = support
        self.loads = loads
        self.section = section
        self.E = E
        self.Fb = Fb

    def effective_loads(self):
        points = []
        uniforms = []
        for load in self.loads:
            magnitude = max(0.0, safe_float(load["magnitude"]))
            if load["type"] == "point":
                points.append({"id": load["id"], "magnitude": magnitude,
                               "x": clamp(safe_float(load["position"]), 0.0, self.span)})
            else:
                start = clamp(min(safe_float(load["start"]), safe_float(load["end"])), 0.0, self.span)
                end = clamp(max(safe_float(load["start"]), safe_float(load["end"])), 0.0, self.span)
                if end > start:
                    uniforms.append({"id": load["id"], "magnitude": magnitude, "start": start, "end": end})
        return points, uniforms

    def analyze(self):
        L = self.span
        points, uniforms = self.effective_loads()
        total_load = sum(load["magnitude"] for load in points)
        first_moment = sum(load["magnitude"] * load["x"] for load in points)
        for load in uniforms:
            length = load["end"] - load["start"]
            total_load += load["magnitude"] * length
            first_moment += load["magnitude"] * (
                load["end"] ** 2 - load["start"] ** 2
            ) / 2.0

        reaction_left = total_load - first_moment / L if self.support == "simple" else total_load
        reaction_right = first_moment / L if self.support == "simple" else 0.0
        fixed_moment = first_moment if self.support == "cantilever" else 0.0

        def shear_at(x, right=True):
            value = reaction_left
            for load in points:
                if x > load["x"] or (right and math.isclose(x, load["x"], abs_tol=1e-9)):
                    value -= load["magnitude"]
            for load in uniforms:
                if x > load["start"]:
                    value -= load["magnitude"] * max(0.0, min(x, load["end"]) - load["start"])
            return value

        def moment_at(x, right=True):
            value = -fixed_moment if self.support == "cantilever" else 0.0
            value += reaction_left * x
            for load in points:
                if x > load["x"] or (right and math.isclose(x, load["x"], abs_tol=1e-9)):
                    value -= load["magnitude"] * (x - load["x"])
            for load in uniforms:
                a = max(0.0, x - load["start"])
                b = max(0.0, x - load["end"])
                value -= load["magnitude"] * (a * a - b * b) / 2.0
            return value

        x_values = [L * i / max(800, int(math.ceil(L / 0.02))) for i in range(max(800, int(math.ceil(L / 0.02))) + 1)]
        x_values.extend(load["x"] for load in points)
        for load in uniforms:
            x_values.extend([load["start"], load["end"]])
        xs = unique_sorted([clamp(x, 0.0, L) for x in x_values])

        curvature = [-moment_at(x) * 12.0 / (self.E * self.section["I"]) for x in xs]
        slope_integral = [0.0] * len(xs)
        zero_slope_deflection = [0.0] * len(xs)
        for i in range(1, len(xs)):
            dx = (xs[i] - xs[i - 1]) * 12.0
            slope_integral[i] = slope_integral[i - 1] + (curvature[i - 1] + curvature[i]) * dx / 2.0
            zero_slope_deflection[i] = zero_slope_deflection[i - 1] + (
                slope_integral[i - 1] + slope_integral[i]
            ) * dx / 2.0

        start_slope = -zero_slope_deflection[-1] / (L * 12.0) if self.support == "simple" else 0.0
        deflections = [zero_slope_deflection[i] + start_slope * xs[i] * 12.0
                       for i in range(len(xs))]

        shear_candidates = [{"x": x, "value": shear_at(x)} for x in xs]
        moment_candidates = [{"x": x, "value": moment_at(x)} for x in xs]
        deflection_candidates = [{"x": x, "value": y} for x, y in zip(xs, deflections)]
        epsilon = min(1e-5, L / 100000.0)
        for load in points:
            if 0.0 <= load["x"] - epsilon:
                shear_candidates.append({"x": load["x"] - epsilon, "value": shear_at(load["x"], False)})
            if load["x"] + epsilon <= L:
                shear_candidates.append({"x": load["x"] + epsilon, "value": shear_at(load["x"], True)})

        def greatest(candidates):
            return max(candidates, key=lambda item: abs(item["value"]), default={"x": 0.0, "value": 0.0})

        def interpolate(x):
            if x <= xs[0]:
                return deflections[0]
            if x >= xs[-1]:
                return deflections[-1]
            low = 0
            high = len(xs) - 1
            while high - low > 1:
                middle = (low + high) // 2
                if xs[middle] <= x:
                    low = middle
                else:
                    high = middle
            span = xs[high] - xs[low]
            ratio = (x - xs[low]) / span if span else 0.0
            return deflections[low] + ratio * (deflections[high] - deflections[low])

        plot_xs = [L * i / max(240, int(math.ceil(L / 0.05))) for i in range(max(240, int(math.ceil(L / 0.05))) + 1)]
        plot_xs.extend(load["x"] for load in points)
        for load in uniforms:
            plot_xs.extend([load["start"], load["end"]])
        plot_xs = unique_sorted([clamp(x, 0.0, L) for x in plot_xs])
        shear_plot = []
        for x in plot_xs:
            at_point = any(math.isclose(load["x"], x, abs_tol=1e-7) for load in points)
            if at_point and x > 0:
                shear_plot.append({"x": x, "value": shear_at(x, False)})
            shear_plot.append({"x": x, "value": shear_at(x, True)})

        return {
            "L": L,
            "points": points,
            "uniforms": uniforms,
            "total_load": total_load,
            "reaction_left": reaction_left,
            "reaction_right": reaction_right,
            "fixed_moment": fixed_moment,
            "shear_at": shear_at,
            "moment_at": moment_at,
            "deflection_at": interpolate,
            "shear_plot": shear_plot,
            "moment_plot": [{"x": x, "value": moment_at(x)} for x in plot_xs],
            "deflection_plot": [{"x": x, "value": interpolate(x)} for x in plot_xs],
            "max_shear": greatest(shear_candidates),
            "min_shear": min(shear_candidates, key=lambda item: item["value"],
                             default={"x": 0.0, "value": 0.0}),
            "max_moment": greatest(moment_candidates),
            "max_deflection": greatest(deflection_candidates),
            "no_loads": total_load == 0.0,
        }


class BeamDesignerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Beam Designer")
        self.geometry("1280x820")
        self.minsize(760, 600)
        self.configure(bg="#f3f6f9")

        self.span = 20.0
        self.support = "simple"
        self.material_key = "steel"
        self.section_index = 2
        self.deflection_limit = 360
        self.custom_section = None
        self.next_load_id = 2
        self.loads = [{"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}]
        self.dragging_load_id = None
        self.current_result = None

        self._configure_style()
        self._build_ui()
        self.refresh_all()

    def _configure_style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background="#ffffff", font=("Segoe UI", 10))
        style.configure("Card.TFrame", background="#ffffff", relief="flat")
        style.configure("Header.TLabel", background="#ffffff", foreground="#172b3b",
                        font=("Segoe UI", 11, "bold"))
        style.configure("Muted.TLabel", background="#ffffff", foreground="#6f8090",
                        font=("Segoe UI", 9))
        style.configure("Section.TLabelframe", background="#ffffff",
                        foreground="#172b3b", bordercolor="#e4eaf0")
        style.configure("Section.TLabelframe.Label", background="#ffffff",
                        foreground="#172b3b", font=("Segoe UI", 11, "bold"))

    def current_material(self):
        return STEEL if self.material_key == "steel" else WOOD

    def current_section(self):
        if self.section_index == -1 and self.custom_section:
            return self.custom_section
        return self.current_material()["sections"][self.section_index]

    def current_e(self):
        return self.custom_section["E"] if self.section_index == -1 else self.current_material()["E"]

    def current_fb(self):
        return self.custom_section["Fb"] if self.section_index == -1 else self.current_material()["Fb"]

    def save_design(self):
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Save beam design",
            defaultextension=".json",
            filetypes=[("Beam Designer JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return

        document = create_design_document(
            self.support,
            self.span,
            self.material_key,
            self.section_index,
            self.custom_section,
            self.deflection_limit,
            self.loads,
        )
        try:
            with open(path, "w", encoding="utf-8") as design_file:
                json.dump(document, design_file, indent=2)
                design_file.write("\n")
        except OSError as error:
            messagebox.showerror("Save failed", f"Could not save the design:\n{error}", parent=self)

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Export beam analysis",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return

        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as csv_file:
                write_analysis_csv(csv_file, self.current_result)
        except OSError as error:
            messagebox.showerror("Export failed", f"Could not export the analysis:\n{error}", parent=self)

    def export_calculation_sheet(self):
        path = filedialog.asksaveasfilename(
            parent=self,
            title="Save calculation sheet",
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if not path:
            return

        state = {
            "support": self.support,
            "support_label": (
                "Simply supported" if self.support == "simple" else "Cantilever (fixed at left)"
            ),
            "span": self.span,
            "material": self.current_material()["label"],
            "section": self.current_section(),
            "E": self.current_e(),
            "Fb": self.current_fb(),
            "deflection_limit": self.deflection_limit,
            "loads": self.loads,
        }
        try:
            write_calculation_sheet(path, state, self.current_result)
        except (OSError, ValueError, LayoutError) as error:
            messagebox.showerror(
                "Calculation sheet failed",
                f"Could not create the calculation sheet:\n{error}",
                parent=self,
            )

    def open_design(self):
        path = filedialog.askopenfilename(
            parent=self,
            title="Open beam design",
            filetypes=[("Beam Designer JSON", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as design_file:
                loaded = parse_design_document(json.load(design_file))
        except (OSError, UnicodeError, ValueError) as error:
            messagebox.showerror("Open failed", f"Could not open the design:\n{error}", parent=self)
            return

        self._restore_design_state(loaded)

    def _restore_design_state(self, loaded):
        self.support = loaded["support"]
        self.span = loaded["span"]
        self.material_key = loaded["material_key"]
        self.section_index = loaded["section_index"]
        self.custom_section = loaded["custom_section"]
        self.deflection_limit = loaded["deflection_limit"]

        self.support_combo.set(
            "Simply supported" if self.support == "simple" else "Cantilever (fixed at left)"
        )
        self.span_entry.delete(0, "end")
        self.span_entry.insert(0, compact(self.span))
        self.span_scale.set(self.span)
        self.material_combo.set(
            "Steel W-shapes" if self.material_key == "steel" else "Douglas Fir-Larch No. 2"
        )
        self.limit_combo.set(f"L/{self.deflection_limit}" + (
            " (default)" if self.deflection_limit == 360 else ""
        ))

        self.loads = loaded["loads"]
        self.next_load_id = len(self.loads) + 1
        self.refresh_all()

    def _build_ui(self):
        menu_bar = tk.Menu(self)
        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(label="Open...", command=self.open_design, accelerator="Ctrl+O")
        file_menu.add_command(label="Save...", command=self.save_design, accelerator="Ctrl+S")
        menu_bar.add_cascade(label="File", menu=file_menu)
        self.configure(menu=menu_bar)
        self.bind_all("<Control-o>", lambda event: self.open_design())
        self.bind_all("<Control-s>", lambda event: self.save_design())

        top = tk.Frame(self, bg="#ffffff", height=68)
        top.pack(fill="x")
        top.pack_propagate(False)
        brand = tk.Frame(top, bg="#ffffff")
        brand.pack(side="left", padx=24, pady=12)
        mark = tk.Label(brand, text="BD", width=4, height=2, bg="#1768ac", fg="white",
                        font=("Segoe UI", 11, "bold"))
        mark.pack(side="left")
        title = tk.Frame(brand, bg="#ffffff")
        title.pack(side="left", padx=10)
        tk.Label(title, text="Beam Designer", bg="#ffffff", fg="#172b3b",
                 font=("Segoe UI", 12, "bold")).pack(anchor="w")
        tk.Label(title, text="STRUCTURAL ANALYSIS", bg="#ffffff", fg="#6f8090",
                 font=("Segoe UI", 8, "bold")).pack(anchor="w")
        tk.Label(top, text="Educational screening tool", bg="#e9f3fb", fg="#1768ac",
                 font=("Segoe UI", 9, "bold"), padx=10, pady=4).pack(side="right", padx=24)

        viewport = tk.Frame(self, bg="#f3f6f9")
        viewport.pack(fill="both", expand=True)
        self.page_canvas = tk.Canvas(viewport, bg="#f3f6f9", highlightthickness=0)
        scrollbar = ttk.Scrollbar(viewport, orient="vertical", command=self.page_canvas.yview)
        self.page_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.page_canvas.pack(side="left", fill="both", expand=True)
        self.page_frame = tk.Frame(self.page_canvas, bg="#f3f6f9")
        self.page_window = self.page_canvas.create_window(
            (0, 0), window=self.page_frame, anchor="nw"
        )
        self.page_frame.bind("<Configure>", self.update_scroll_region)
        self.page_canvas.bind("<Configure>", self.resize_scroll_frame)
        self.page_canvas.bind_all("<MouseWheel>", self.scroll_page)

        shell = tk.Frame(self.page_frame, bg="#f3f6f9")
        shell.pack(fill="both", expand=True, padx=18, pady=14)
        heading = tk.Frame(shell, bg="#f3f6f9")
        heading.pack(fill="x", pady=(0, 10))
        tk.Label(heading, text="Beam analysis", bg="#f3f6f9", fg="#172b3b",
                 font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(heading, text="Set up a beam, apply loads, and review its strength and deflection.",
                 bg="#f3f6f9", fg="#6f8090", font=("Segoe UI", 9)).pack(side="left", padx=12, pady=(8, 0))

        notice = tk.Label(shell,
                          text="ⓘ  Simplified checks: built-in sections use professor reference values; custom sections use properties you enter.",
                          bg="#f5faff", fg="#546b7e", font=("Segoe UI", 9),
                          anchor="w", padx=10, pady=7)
        notice.pack(fill="x", pady=(0, 10))

        workspace = tk.Frame(shell, bg="#f3f6f9")
        workspace.pack(fill="both", expand=True)
        workspace.columnconfigure(1, weight=1)
        workspace.rowconfigure(0, weight=1)

        left = tk.Frame(workspace, bg="#f3f6f9", width=330)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.grid_propagate(False)
        self._build_setup_card(left)
        self._build_load_card(left)

        right = tk.Frame(workspace, bg="#f3f6f9")
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)

        beam_card = self._card(right)
        beam_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        beam_header = self._card_header(beam_card, "Beam and reactions")
        ttk.Button(beam_header, text="Export CSV", command=self.export_csv).pack(
            side="right", padx=12
        )
        ttk.Button(beam_header, text="Calculation sheet", command=self.export_calculation_sheet).pack(
            side="right", padx=8
        )
        self.beam_span_label = tk.Label(beam_card, text="20 FT SPAN", bg="white", fg="#82909d",
                                        font=("Segoe UI", 8, "bold"))
        self.beam_canvas = tk.Canvas(beam_card, width=850, height=164, bg="white",
                                     highlightthickness=0)
        self.beam_canvas.pack(fill="x", padx=10)
        self.reaction_label = tk.Label(beam_card, text="", bg="white", fg="#506477",
                                       font=("Segoe UI", 9), anchor="w")
        self.reaction_label.pack(fill="x", padx=14, pady=(4, 8))

        diagrams_card = self._card(right)
        diagrams_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self._card_header(diagrams_card, "Diagrams")
        self.shear_canvas = self._diagram_canvas(diagrams_card)
        self.moment_canvas = self._diagram_canvas(diagrams_card)
        self.deflection_canvas = self._diagram_canvas(diagrams_card)
        self.hover_label = tk.Label(diagrams_card,
                                    text="Move the pointer over a diagram to inspect x, V, M, and y.",
                                    bg="white", fg="#657889", font=("Segoe UI", 9), anchor="w")
        self.hover_label.pack(fill="x", padx=14, pady=(2, 8))

        checks = tk.Frame(right, bg="#f3f6f9")
        checks.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        checks.columnconfigure(0, weight=1)
        checks.columnconfigure(1, weight=1)
        self.bending_card = self._check_card(checks, "Bending")
        self.bending_card.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self.deflection_card = self._check_card(checks, "Deflection")
        self.deflection_card.grid(row=0, column=1, sticky="nsew", padx=(5, 0))

        self.suggestion_card = self._card(right)
        self.suggestion_card.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.suggestion_label = tk.Label(self.suggestion_card, text="", bg="white", fg="#172b3b",
                                         font=("Segoe UI", 9), anchor="w")
        self.suggestion_label.pack(side="left", padx=14, pady=12)
        self.use_suggestion = ttk.Button(self.suggestion_card, text="Use section",
                                         command=self.use_recommended_section)
        self.use_suggestion.pack(side="right", padx=14, pady=10)

        for canvas in (self.shear_canvas, self.moment_canvas, self.deflection_canvas):
            canvas.bind("<Motion>", self.show_hover)
            canvas.bind("<Leave>", self.hide_hover)

    def update_scroll_region(self, event=None):
        self.page_canvas.configure(scrollregion=self.page_canvas.bbox("all"))

    def resize_scroll_frame(self, event):
        self.page_canvas.itemconfigure(self.page_window, width=event.width)

    def scroll_page(self, event):
        if event.delta:
            self.page_canvas.yview_scroll(int(-event.delta / 120), "units")

    def _card(self, parent):
        card = tk.Frame(parent, bg="white", highlightbackground="#e4eaf0",
                         highlightthickness=1)
        return card

    def _card_header(self, card, title):
        header = tk.Frame(card, bg="white", height=43)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Frame(header, bg="#edf1f4", height=1).pack(side="bottom", fill="x")
        tk.Label(header, text=title, bg="white", fg="#172b3b",
                 font=("Segoe UI", 10, "bold")).pack(side="left", padx=14)
        return header

    def _build_setup_card(self, parent):
        card = self._card(parent)
        card.pack(fill="x", pady=(0, 10))
        self._card_header(card, "Beam setup")
        body = tk.Frame(card, bg="white")
        body.pack(fill="x", padx=14, pady=10)

        tk.Label(body, text="Support type", bg="white", fg="#526576",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.support_combo = ttk.Combobox(body, state="readonly",
                                          values=["Simply supported", "Cantilever (fixed at left)"])
        self.support_combo.set("Simply supported")
        self.support_combo.pack(fill="x", pady=(4, 10))
        self.support_combo.bind("<<ComboboxSelected>>", self.change_support)

        tk.Label(body, text="Span", bg="white", fg="#526576",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        span_row = tk.Frame(body, bg="white")
        span_row.pack(fill="x", pady=(4, 10))
        self.span_scale = tk.Scale(span_row, from_=4, to=40, resolution=0.25,
                                   orient="horizontal", bg="white", fg="#526576",
                                   highlightthickness=0, troughcolor="#dfe7ed",
                                   command=self.change_span_scale)
        self.span_scale.set(20)
        self.span_scale.pack(side="left", fill="x", expand=True)
        self.span_entry = ttk.Entry(span_row, width=7)
        self.span_entry.insert(0, "20")
        self.span_entry.pack(side="right", padx=(8, 0))
        self.span_entry.bind("<Return>", self.change_span_entry)
        self.span_entry.bind("<FocusOut>", self.change_span_entry)

        tk.Label(body, text="Material", bg="white", fg="#526576",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.material_combo = ttk.Combobox(body, state="readonly",
                                           values=["Steel W-shapes", "Douglas Fir-Larch No. 2"])
        self.material_combo.set("Steel W-shapes")
        self.material_combo.pack(fill="x", pady=(4, 10))
        self.material_combo.bind("<<ComboboxSelected>>", self.change_material)

        tk.Label(body, text="Section", bg="white", fg="#526576",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.section_combo = ttk.Combobox(body, state="readonly")
        self.section_combo.pack(fill="x", pady=(4, 4))
        self.section_combo.bind("<<ComboboxSelected>>", self.change_section)
        self.section_properties = tk.Label(body, text="", bg="white", fg="#6f8090",
                                           font=("Segoe UI", 8), justify="left", wraplength=290)
        self.section_properties.pack(fill="x", pady=(0, 10))

        tk.Label(body, text="Deflection limit", bg="white", fg="#526576",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.limit_combo = ttk.Combobox(body, state="readonly",
                                        values=["L/360 (default)", "L/240"])
        self.limit_combo.set("L/360 (default)")
        self.limit_combo.pack(fill="x", pady=(4, 0))
        self.limit_combo.bind("<<ComboboxSelected>>", self.change_limit)

    def _build_load_card(self, parent):
        card = self._card(parent)
        card.pack(fill="both", expand=True)
        self._card_header(card, "Loads")
        body = tk.Frame(card, bg="white")
        body.pack(fill="both", expand=True, padx=14, pady=10)
        self.load_container = tk.Frame(body, bg="white")
        self.load_container.pack(fill="both", expand=True)
        buttons = tk.Frame(body, bg="white")
        buttons.pack(fill="x", pady=(8, 4))
        ttk.Button(buttons, text="+ Point load", command=self.add_point_load).pack(side="left")
        ttk.Button(buttons, text="+ Uniform load", command=self.add_uniform_load).pack(side="left", padx=(6, 0))
        tk.Label(body, text="Downward loads are positive. Uniform loads can cover part or all of the span.",
                 bg="white", fg="#6f8090", font=("Segoe UI", 8), justify="left",
                 wraplength=290).pack(fill="x")

    def _diagram_canvas(self, parent):
        frame = tk.Frame(parent, bg="white")
        frame.pack(fill="x", padx=10)
        header = tk.Frame(frame, bg="white")
        header.pack(fill="x")
        canvas = tk.Canvas(frame, width=850, height=158, bg="white", highlightthickness=0)
        canvas.pack(fill="x")
        return canvas

    def _check_card(self, parent, title):
        card = self._card(parent)
        card.configure(padx=12, pady=10)
        tk.Label(card, text=title, bg="white", fg="#172b3b",
                 font=("Segoe UI", 10, "bold")).pack(side="left", anchor="n")
        status = tk.Label(card, text="PASS", bg="#eaf6ef", fg="#23845c",
                          font=("Segoe UI", 8, "bold"), padx=6, pady=2)
        status.pack(side="right", anchor="n")
        value = tk.Label(card, text="0.00", bg="white", fg="#172b3b",
                         font=("Segoe UI", 16, "bold"))
        value.pack(anchor="w", pady=(22, 0))
        ratio = tk.Label(card, text="", bg="white", fg="#82909d", font=("Segoe UI", 8))
        ratio.pack(anchor="w", pady=(2, 0))
        card.status = status
        card.value = value
        card.ratio = ratio
        return card

    def populate_sections(self):
        material = self.current_material()
        names = [section["name"] for section in material["sections"]] + ["Custom properties..."]
        self.section_combo.configure(values=names)
        if self.section_index == -1:
            self.section_combo.set("Custom properties...")
        else:
            self.section_combo.set(material["sections"][self.section_index]["name"])

        if self.section_index == -1:
            section = self.custom_section
            self.section_properties.configure(
                text=f"Custom: Ix {compact(section['I'])} in4 · Sx {compact(section['S'])} in3\n"
                     f"E {compact(section['E'])} ksi · Fb {compact(section['Fb'])} ksi"
            )
        else:
            section = material["sections"][self.section_index]
            text = f"Ix {compact(section['I'])} in4 · Sx {compact(section['S'])} in3"
            if "weight" in section:
                text += f" · {compact(section['weight'])} lb/ft"
            text += f"\nE {compact(material['E'])} ksi · Fb {compact(material['Fb'])} ksi"
            self.section_properties.configure(text=text)

    def render_load_editors(self):
        for widget in self.load_container.winfo_children():
            widget.destroy()
        if not self.loads:
            tk.Label(self.load_container, text="No loads yet. Add a point or uniform load.",
                     bg="white", fg="#6f8090", font=("Segoe UI", 9)).pack(pady=12)
            return
        for index, load in enumerate(self.loads, start=1):
            item = tk.Frame(self.load_container, bg="#f8fafc", highlightbackground="#e8edf2",
                            highlightthickness=1)
            item.pack(fill="x", pady=(0, 7), padx=1)
            heading = tk.Frame(item, bg="#f8fafc")
            heading.pack(fill="x", padx=8, pady=(6, 4))
            kind = "Point" if load["type"] == "point" else "Uniform"
            tk.Label(heading, text=f"{kind} load {index}", bg="#f8fafc", fg="#172b3b",
                     font=("Segoe UI", 9, "bold")).pack(side="left")
            ttk.Button(heading, text="×", width=2,
                       command=lambda load_id=load["id"]: self.remove_load(load_id)).pack(side="right")
            fields = tk.Frame(item, bg="#f8fafc")
            fields.pack(fill="x", padx=8, pady=(0, 8))
            if load["type"] == "point":
                self._load_field(fields, "Magnitude · kips", "magnitude", load)
                self._load_field(fields, "Position · ft", "position", load)
            else:
                self._load_field(fields, "Magnitude · kips/ft", "magnitude", load)
                self._load_field(fields, "Start · ft", "start", load)
                self._load_field(fields, "End · ft", "end", load)

    def _load_field(self, parent, label, field, load):
        box = tk.Frame(parent, bg="#f8fafc")
        box.pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Label(box, text=label, bg="#f8fafc", fg="#718191",
                 font=("Segoe UI", 8)).pack(anchor="w")
        entry = ttk.Entry(box)
        entry.insert(0, compact(safe_float(load[field])))
        entry.pack(fill="x")
        entry.bind("<FocusOut>", lambda event, load_id=load["id"], key=field:
                   self.update_load(load_id, key, entry))
        entry.bind("<Return>", lambda event, load_id=load["id"], key=field:
                   self.update_load(load_id, key, entry))

    def change_support(self, event=None):
        self.support = "simple" if self.support_combo.get().startswith("Simply") else "cantilever"
        self.refresh_all()

    def change_span_scale(self, value):
        self.span = clamp(safe_float(value), 4.0, 40.0)
        self.span_entry.delete(0, "end")
        self.span_entry.insert(0, compact(self.span))
        self.refresh_outputs()

    def change_span_entry(self, event=None):
        value = clamp(safe_float(self.span_entry.get(), self.span), 4.0, 40.0)
        self.span = value
        self.span_entry.delete(0, "end")
        self.span_entry.insert(0, compact(value))
        self.span_scale.set(value)
        self.refresh_outputs()

    def change_material(self, event=None):
        self.material_key = "steel" if self.material_combo.get().startswith("Steel") else "wood"
        self.section_index = 0
        self.custom_section = None
        self.refresh_all()

    def change_section(self, event=None):
        material = self.current_material()
        name = self.section_combo.get()
        if name == "Custom properties...":
            previous = material["sections"][0] if self.section_index == -1 else self.current_section()
            self.custom_section = {
                "name": "Custom section",
                "I": safe_float(previous["I"]),
                "S": safe_float(previous["S"]),
                "E": material["E"],
                "Fb": material["Fb"],
                "weight": safe_float(previous.get("weight", 0.0)),
            }
            self.section_index = -1
            self.ask_custom_properties()
        else:
            self.section_index = next(i for i, section in enumerate(material["sections"]) if section["name"] == name)
            self.custom_section = None
        self.populate_sections()
        self.refresh_outputs()

    def ask_custom_properties(self):
        dialog = tk.Toplevel(self)
        dialog.title("Custom section properties")
        dialog.transient(self)
        dialog.grab_set()
        fields = {}
        for field, label in [
            ("I", "Ix (in4)"), ("S", "Sx (in3)"), ("E", "E (ksi)"),
            ("Fb", "Fb (ksi)"), ("weight", "Weight (lb/ft)")
        ]:
            row = tk.Frame(dialog)
            row.pack(fill="x", padx=12, pady=5)
            tk.Label(row, text=label, width=18, anchor="w").pack(side="left")
            entry = ttk.Entry(row)
            entry.insert(0, compact(safe_float(self.custom_section[field])))
            entry.pack(side="left")
            fields[field] = entry

        def apply_custom():
            for field, entry in fields.items():
                value = safe_float(entry.get(), -1.0)
                if field == "weight":
                    self.custom_section[field] = max(0.0, value)
                elif value > 0:
                    self.custom_section[field] = value
            dialog.destroy()
            self.populate_sections()
            self.refresh_outputs()

        ttk.Button(dialog, text="Apply", command=apply_custom).pack(pady=10)

    def change_limit(self, event=None):
        self.deflection_limit = 240 if self.limit_combo.get().startswith("L/240") else 360
        self.refresh_outputs()

    def add_point_load(self):
        position = self.span if self.support == "cantilever" else self.span / 2.0
        self.loads.append({"id": self.next_load_id, "type": "point",
                           "magnitude": 1.0, "position": position})
        self.next_load_id += 1
        self.render_load_editors()
        self.refresh_outputs()

    def add_uniform_load(self):
        self.loads.append({"id": self.next_load_id, "type": "uniform",
                           "magnitude": 0.05, "start": 0.0, "end": self.span})
        self.next_load_id += 1
        self.render_load_editors()
        self.refresh_outputs()

    def remove_load(self, load_id):
        self.loads = [load for load in self.loads if load["id"] != load_id]
        self.render_load_editors()
        self.refresh_outputs()

    def update_load(self, load_id, field, entry):
        load = next((item for item in self.loads if item["id"] == load_id), None)
        if not load:
            return
        value = safe_float(entry.get())
        if field == "magnitude":
            load[field] = max(0.0, value)
        else:
            load[field] = clamp(value, 0.0, 40.0)
            entry.delete(0, "end")
            entry.insert(0, compact(load[field]))
        self.refresh_outputs()

    def refresh_all(self):
        self.populate_sections()
        self.render_load_editors()
        self.refresh_outputs()

    def refresh_outputs(self):
        section = self.current_section()
        result = BeamAnalyzer(self.span, self.support, self.loads, section,
                              self.current_e(), self.current_fb()).analyze()
        self.current_result = result
        allowable_deflection = self.span * 12.0 / self.deflection_limit
        bending_stress = abs(result["max_moment"]["value"]) * 12.0 / section["S"]
        bending_allowable = self.current_fb()
        deflection_actual = abs(result["max_deflection"]["value"])

        self.set_check(self.bending_card, bending_stress, bending_allowable,
                       f"{number_text(bending_stress, 3)} ksi", f"{number_text(bending_allowable, 3)} ksi",
                       bending_stress / bending_allowable)
        self.set_check(self.deflection_card, deflection_actual, allowable_deflection,
                       f"{number_text(deflection_actual, 3)} in",
                       f"{number_text(allowable_deflection, 3)} in",
                       deflection_actual / allowable_deflection)

        self.render_beam(result)
        self.render_diagram(self.shear_canvas, result, result["shear_plot"], "shear")
        self.render_diagram(self.moment_canvas, result, result["moment_plot"], "moment")
        self.render_diagram(self.deflection_canvas, result, result["deflection_plot"], "deflection")
        self.update_suggestion(result, allowable_deflection)

    def set_check(self, card, actual, allowable, actual_text, allowable_text, ratio):
        pass_check = actual <= allowable
        card.status.configure(text="PASS" if pass_check else "FAIL",
                              bg="#eaf6ef" if pass_check else "#fff0ef",
                              fg="#23845c" if pass_check else "#bd4d4d")
        card.value.configure(text=actual_text)
        card.ratio.configure(text=f"{number_text(ratio * 100.0, 0)}% of " +
                            ("reference Fb" if card == self.bending_card else "limit"))

    def render_beam(self, result):
        canvas = self.beam_canvas
        canvas.delete("all")
        left, right, beam_y = 92, 820, 76
        scale_x = lambda x: left + (right - left) * x / result["L"]

        canvas.create_line(left - 25, 119, right + 25, 119, fill="#a9b8c5")
        canvas.create_line(left, 115, left, 123, fill="#a9b8c5")
        canvas.create_line(right, 115, right, 123, fill="#a9b8c5")
        canvas.create_text((left + right) / 2, 132, text=f"{compact(result['L'])} ft",
                           fill="#728493", font=("Segoe UI", 8))

        if self.support == "simple":
            canvas.create_polygon(left - 14, 111, left, 81, left + 14, 111,
                                  fill="#dce5ec", outline="#647d90")
            canvas.create_polygon(right - 14, 111, right, 81, right + 14, 111,
                                  fill="#dce5ec", outline="#647d90")
        else:
            canvas.create_rectangle(left - 19, 48, left - 7, 105,
                                    fill="#dce5ec", outline="#647d90")
            for y in range(50, 101, 9):
                canvas.create_line(left - 19, y, left - 29, y + 8, fill="#8193a1")

        canvas.create_line(left, beam_y, right, beam_y, fill="#314d63", width=5)

        for load in result["uniforms"]:
            start_x = scale_x(load["start"])
            end_x = scale_x(load["end"])
            canvas.create_line(start_x, 26, end_x, 26, fill="#4387b8", width=2)
            count = max(2, min(28, int((end_x - start_x) / 28)))
            for i in range(count + 1):
                x = start_x + (end_x - start_x) * i / count
                canvas.create_line(x, 29, x, 63, fill="#4387b8", width=2,
                                   arrow="last", arrowshape=(8, 10, 4))
            canvas.create_text((start_x + end_x) / 2, 18,
                               text=f"{compact(load['magnitude'])} kip/ft",
                               fill="#426d8e", font=("Segoe UI", 8))

        for load in result["points"]:
            x = scale_x(load["x"])
            canvas.create_line(x, 24, x, 62, fill="#4387b8", width=2,
                               arrow="last", arrowshape=(8, 10, 4),
                               tags=("point_load", str(load["id"])))
            canvas.create_oval(x - 6, beam_y - 6, x + 6, beam_y + 6,
                               fill="white", outline="#1768ac", width=2,
                               tags=("point_load", str(load["id"])))
            canvas.create_text(x, 16, text=f"{compact(load['magnitude'])} k",
                               fill="#426d8e", font=("Segoe UI", 8),
                               tags=("point_load", str(load["id"])))

        canvas.tag_bind("point_load", "<ButtonPress-1>", self.start_point_drag)
        canvas.tag_bind("point_load", "<B1-Motion>", self.drag_point)

        if self.support == "simple":
            left_text = f"R1 {number_text(result['reaction_left'], 2)} k"
            right_text = f"R2 {number_text(result['reaction_right'], 2)} k"
            canvas.create_text(left, 151, text=left_text, fill="#438060", font=("Segoe UI", 8))
            canvas.create_text(right, 151, text=right_text, fill="#438060", font=("Segoe UI", 8))
            self.reaction_label.configure(
                text=f"Left reaction {number_text(result['reaction_left'], 2)} k   ·   "
                     f"Right reaction {number_text(result['reaction_right'], 2)} k   ·   "
                     f"Max |V| {number_text(abs(result['max_shear']['value']), 2)} k")
        else:
            canvas.create_text(left, 151,
                               text=f"R {number_text(result['reaction_left'], 2)} k · "
                                    f"M {number_text(result['fixed_moment'], 2)} kip-ft",
                               fill="#438060", font=("Segoe UI", 8))
            self.reaction_label.configure(
                text=f"Fixed reaction {number_text(result['reaction_left'], 2)} k   ·   "
                     f"Fixed-end moment {number_text(result['fixed_moment'], 2)} kip-ft")

    def start_point_drag(self, event):
        canvas = self.beam_canvas
        tags = canvas.gettags("current")
        if tags:
            for tag in tags:
                if tag.isdigit():
                    self.dragging_load_id = int(tag)
                    break

    def drag_point(self, event):
        if self.dragging_load_id is None:
            return
        left, right = 92, 820
        position = (event.x - left) / (right - left) * self.span
        position = round(clamp(position, 0.0, self.span) * 4.0) / 4.0
        load = next((item for item in self.loads if item["id"] == self.dragging_load_id), None)
        if load:
            load["position"] = position
            self.render_load_editors()
            self.refresh_outputs()

    def render_diagram(self, canvas, result, series, kind):
        canvas.delete("all")
        left, right = 92, 820
        top, bottom = 12, 138
        base = 27 if kind == "deflection" else 78
        amplitude = 84 if kind == "deflection" else 55
        max_abs = max(1e-9, *(abs(point["value"]) for point in series))
        scale_x = lambda x: left + (right - left) * x / result["L"]
        scale_y = lambda value: base + (1 if kind == "deflection" else -1) * (
            value / max_abs * amplitude
        )
        canvas.create_line(left, base, right, base, fill="#cbd6df")
        canvas.create_line(left, base - amplitude, right, base - amplitude,
                           fill="#edf1f4", dash=(3, 4))
        canvas.create_line(left, base + amplitude, right, base + amplitude,
                           fill="#edf1f4", dash=(3, 4))

        if series:
            coordinates = []
            for point in series:
                coordinates.extend([scale_x(point["x"]), scale_y(point["value"])])
            canvas.create_line(coordinates, fill="#1768ac", width=2, smooth=False)
            fill_coordinates = [scale_x(series[0]["x"]), base] + coordinates + [
                scale_x(series[-1]["x"]), base
            ]
            canvas.create_polygon(fill_coordinates, fill="#dcecf8", outline="")
            canvas.create_line(coordinates, fill="#1768ac", width=2)

        if kind == "shear":
            peak = result["max_shear"]
            unit = "k"
        elif kind == "moment":
            peak = result["max_moment"]
            unit = "kip-ft"
        else:
            peak = result["max_deflection"]
            unit = "in"
        peak_x = scale_x(peak["x"])
        peak_y = scale_y(peak["value"])
        canvas.create_oval(peak_x - 3, peak_y - 3, peak_x + 3, peak_y + 3, fill="#1768ac")
        peak_text = (
            f"{number_text(abs(peak['value']) if kind == 'deflection' else peak['value'], 3 if kind == 'deflection' else 2)} {unit}"
        )
        self.draw_diagram_value(canvas, peak_x, peak_y, peak_text, left, right, top)

        if kind == "shear":
            minimum = result["min_shear"]
            minimum_x = scale_x(minimum["x"])
            minimum_y = scale_y(minimum["value"])
            canvas.create_oval(minimum_x - 3, minimum_y - 3, minimum_x + 3,
                               minimum_y + 3, fill="#1768ac")
            self.draw_diagram_value(
                canvas, minimum_x, minimum_y,
                f"{number_text(minimum['value'], 2)} k", left, right, top
            )
        canvas.create_text(left, 151, text="0 ft", fill="#7a8a98", font=("Segoe UI", 8), anchor="w")
        canvas.create_text((left + right) / 2, 151,
                           text=f"{compact(result['L'] / 2)} ft",
                           fill="#7a8a98", font=("Segoe UI", 8), anchor="center")
        canvas.create_text(right, 151, text=f"{compact(result['L'])} ft",
                           fill="#7a8a98", font=("Segoe UI", 8), anchor="e")

    @staticmethod
    def draw_diagram_value(canvas, x, y, text, left, right, top):
        font = ("Segoe UI", 8, "bold")
        text_width = tkfont.Font(font=font).measure(text) + 8
        label_x = clamp(x, left + text_width / 2, right - text_width / 2)
        label_bottom = max(10, y - 6)
        canvas.create_rectangle(
            label_x - text_width / 2, label_bottom - 13,
            label_x + text_width / 2, label_bottom + 1,
            fill="white", outline=""
        )
        canvas.create_text(label_x, label_bottom, text=text, fill="#2e526d",
                           font=font, anchor="s")

    def update_suggestion(self, result, allowable_deflection):
        material = self.current_material()
        if result["no_loads"]:
            self.suggestion_label.configure(text="Add a load to compare sections")
            self.use_suggestion.configure(state="disabled")
            self.recommended_index = None
            return

        passing = []
        for index, section in enumerate(material["sections"]):
            bending = abs(result["max_moment"]["value"]) * 12.0 / section["S"]
            deflection = abs(result["max_deflection"]["value"]) * (
                self.current_e() * self.current_section()["I"]
                / (material["E"] * section["I"])
            )
            if bending <= material["Fb"] and deflection <= allowable_deflection:
                passing.append((index, section))

        if self.material_key == "steel":
            passing.sort(key=lambda item: (item[1]["weight"], -item[1]["I"]))
        recommendation = passing[0] if passing else None
        if recommendation:
            index, section = recommendation
            weight = f" · {compact(section['weight'])} lb/ft" if "weight" in section else ""
            name = "Lightest passing steel section" if self.material_key == "steel" else "First passing lumber size"
            self.suggestion_label.configure(text=f"{name}: {section['name']}{weight} · passes both checks")
            self.use_suggestion.configure(state="normal")
            self.recommended_index = index
        else:
            self.suggestion_label.configure(text="No listed section passes both checks")
            self.use_suggestion.configure(state="disabled")
            self.recommended_index = None

    def use_recommended_section(self):
        if getattr(self, "recommended_index", None) is None:
            return
        self.section_index = self.recommended_index
        self.custom_section = None
        self.populate_sections()
        self.refresh_outputs()

    def show_hover(self, event):
        if not self.current_result:
            return
        canvas = event.widget
        left, right = 92, 820
        x = clamp((event.x - left) / (right - left) * self.span, 0.0, self.span)
        shear = self.current_result["shear_at"](x)
        moment = self.current_result["moment_at"](x)
        deflection = self.current_result["deflection_at"](x)
        self.hover_label.configure(
            text=f"x {number_text(x, 2)} ft  ·  V {number_text(shear, 2)} k  ·  "
                 f"M {number_text(moment, 2)} kip-ft  ·  y {number_text(deflection, 3)} in"
        )

    def hide_hover(self, event=None):
        self.hover_label.configure(
            text="Move the pointer over a diagram to inspect x, V, M, and y."
        )


if __name__ == "__main__":
    app = BeamDesignerApp()
    app.mainloop()
