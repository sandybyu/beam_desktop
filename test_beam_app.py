import csv
import io
import json
import os
import tempfile
import unittest

from calculation_sheet import _diagram_y, write_calculation_sheet
from beam_app import (
    BeamAnalyzer,
    BeamDesignerApp,
    STEEL,
    WOOD,
    analysis_csv_rows,
    create_design_document,
    parse_design_document,
    write_analysis_csv,
)


class BeamValidationTest(unittest.TestCase):
    def analyze(self, span, support, load, material, section_index):
        catalog = STEEL if material == "steel" else WOOD
        section = catalog["sections"][section_index]
        result = BeamAnalyzer(
            span, support, [load], section, catalog["E"], catalog["Fb"]
        ).analyze()
        bending_stress = abs(result["max_moment"]["value"]) * 12.0 / section["S"]
        allowable_deflection = span * 12.0 / 360.0
        deflection = abs(result["max_deflection"]["value"])
        return result, bending_stress, allowable_deflection, deflection

    def test_uniform_load_validation_example(self):
        load = {"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}
        result, bending_stress, allowable_deflection, deflection = self.analyze(
            20.0, "simple", load, "steel", 2
        )
        self.assertLess(abs(result["max_moment"]["value"] - 50.0), 0.01)
        self.assertLess(abs(result["max_shear"]["value"] - 10.0), 0.01)
        self.assertLess(abs(result["min_shear"]["value"] + 10.0), 0.01)
        self.assertLess(abs(result["reaction_left"] - 10.0), 0.01)
        self.assertLess(abs(result["reaction_right"] - 10.0), 0.01)
        self.assertLess(abs(deflection - 0.609), 0.02)
        self.assertLess(bending_stress, STEEL["Fb"])
        self.assertLess(deflection, allowable_deflection)

    def test_simply_supported_point_load_validation(self):
        load = {"id": 1, "type": "point", "magnitude": 10.0, "position": 5.0}
        result, bending_stress, allowable_deflection, deflection = self.analyze(
            20.0, "simple", load, "steel", 2
        )
        self.assertAlmostEqual(result["reaction_left"], 7.5, places=2)
        self.assertAlmostEqual(result["reaction_right"], 2.5, places=2)
        self.assertAlmostEqual(result["max_moment"]["value"], 37.5, places=2)
        self.assertAlmostEqual(result["max_moment"]["x"], 5.0, places=2)
        self.assertAlmostEqual(bending_stress, 13.47, places=2)
        self.assertAlmostEqual(deflection, 0.340, places=2)
        self.assertAlmostEqual(result["max_deflection"]["x"], 8.82, delta=0.02)
        self.assertLess(bending_stress, STEEL["Fb"])
        self.assertLess(deflection, allowable_deflection)

    def test_cantilever_free_end_point_load_validation(self):
        load = {"id": 1, "type": "point", "magnitude": 5.0, "position": 10.0}
        result, bending_stress, allowable_deflection, deflection = self.analyze(
            10.0, "cantilever", load, "steel", 2
        )
        self.assertAlmostEqual(result["reaction_left"], 5.0, places=2)
        self.assertAlmostEqual(result["fixed_moment"], 50.0, places=2)
        self.assertAlmostEqual(deflection, 0.487, places=2)
        self.assertAlmostEqual(result["max_deflection"]["x"], 10.0, places=2)
        self.assertAlmostEqual(allowable_deflection, 0.333, places=2)
        self.assertLess(bending_stress, STEEL["Fb"])
        self.assertGreater(deflection, allowable_deflection)

    def test_wood_uniform_load_validation(self):
        load = {"id": 1, "type": "uniform", "magnitude": 0.05, "start": 0.0, "end": 12.0}
        result, bending_stress, allowable_deflection, deflection = self.analyze(
            12.0, "simple", load, "wood", 1
        )
        self.assertAlmostEqual(result["max_moment"]["value"], 0.90, places=2)
        self.assertAlmostEqual(bending_stress, 0.505, places=2)
        self.assertAlmostEqual(deflection, 0.147, places=2)
        self.assertLess(bending_stress, WOOD["Fb"])
        self.assertLess(deflection, allowable_deflection)


class DesignFileTest(unittest.TestCase):
    def test_catalog_design_roundtrips_all_requested_state(self):
        loads = [
            {"id": 4, "type": "point", "magnitude": 3.5, "position": 7.25},
            {"id": 9, "type": "uniform", "magnitude": 0.2, "start": 2.0, "end": 11.0},
        ]
        document = create_design_document(
            "cantilever", 16.5, "steel", 5, None, 240, loads
        )
        loaded = parse_design_document(json.loads(json.dumps(document)))
        self.assertEqual(loaded["support"], "cantilever")
        self.assertEqual(loaded["span"], 16.5)
        self.assertEqual(loaded["material_key"], "steel")
        self.assertEqual(loaded["section_index"], 5)
        self.assertEqual(loaded["deflection_limit"], 240)
        self.assertEqual(
            loaded["loads"],
            [
                {"id": 1, "type": "point", "magnitude": 3.5, "position": 7.25},
                {"id": 2, "type": "uniform", "magnitude": 0.2, "start": 2.0, "end": 11.0},
            ],
        )

    def test_custom_section_design_roundtrips_custom_properties(self):
        custom_section = {
            "name": "Custom timber",
            "I": 120.5,
            "S": 24.1,
            "E": 1700.0,
            "Fb": 1.2,
            "weight": None,
        }
        document = create_design_document(
            "simple", 12.0, "wood", -1, custom_section, 360, []
        )
        loaded = parse_design_document(json.loads(json.dumps(document)))
        self.assertEqual(loaded["section_index"], -1)
        self.assertEqual(loaded["custom_section"], custom_section)

    def test_invalid_design_document_is_rejected(self):
        document = create_design_document(
            "simple", 20.0, "steel", 2, None, 360, []
        )
        document["span"] = 41.0
        with self.assertRaisesRegex(ValueError, "Span"):
            parse_design_document(document)

    def test_open_restores_span_control_before_saved_loads(self):
        saved = create_design_document(
            "simple",
            20.0,
            "steel",
            2,
            None,
            360,
            [{"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}],
        )
        loaded = parse_design_document(json.loads(json.dumps(saved)))
        events = []

        class Control:
            def set(self, value):
                self.value = value

            def delete(self, start, end):
                self.value = ""

            def insert(self, index, value):
                self.value = value

        class SpanControl(Control):
            def set(self, value):
                events.append("span_control")
                self.value = value

        class AppState:
            def __init__(self):
                self.span = 10.0
                self.support_combo = Control()
                self.span_entry = Control()
                self.span_scale = SpanControl()
                self.material_combo = Control()
                self.limit_combo = Control()
                self._loads = [
                    {"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 10.0}
                ]

            @property
            def loads(self):
                return self._loads

            @loads.setter
            def loads(self, value):
                events.append("loads")
                self._loads = value

            def refresh_all(self):
                pass

        app_state = AppState()
        BeamDesignerApp._restore_design_state(app_state, loaded)

        self.assertLess(events.index("span_control"), events.index("loads"))
        self.assertEqual(app_state.span, 20.0)
        self.assertEqual(app_state.loads[0]["end"], 20.0)


class CsvExportTest(unittest.TestCase):
    def test_csv_has_unit_headers_and_regular_beam_stations(self):
        result = BeamAnalyzer(
            20.0,
            "simple",
            [{"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}],
            STEEL["sections"][2],
            STEEL["E"],
            STEEL["Fb"],
        ).analyze()
        output = io.StringIO(newline="")
        write_analysis_csv(output, result)
        rows = list(csv.reader(io.StringIO(output.getvalue(), newline="")))

        self.assertEqual(rows[0], ["x (ft)", "V (kips)", "M (kip-ft)", "Deflection (in)"])
        self.assertEqual(len(rows) - 1, 81)
        self.assertEqual(rows[1], ["0.0", "10.0", "0.0", "0.0"])
        self.assertEqual(rows[-1][0], "20.0")
        self.assertTrue(all(len(row) == 4 for row in rows))

    def test_csv_includes_exact_load_positions_and_boundaries(self):
        result = BeamAnalyzer(
            6.0,
            "simple",
            [
                {"id": 1, "type": "point", "magnitude": 2.0, "position": 1.13},
                {"id": 2, "type": "uniform", "magnitude": 0.5, "start": 0.4, "end": 5.7},
            ],
            STEEL["sections"][2],
            STEEL["E"],
            STEEL["Fb"],
        ).analyze()
        x_values = {row[0] for row in analysis_csv_rows(result)}
        self.assertTrue({0.4, 1.13, 5.7}.issubset(x_values))


class CalculationSheetTest(unittest.TestCase):
    def test_pdf_diagram_axes_match_app_orientation(self):
        baseline = 50.0
        amplitude = 20.0
        self.assertGreater(_diagram_y(10.0, 10.0, baseline, amplitude, "shear"), baseline)
        self.assertLess(_diagram_y(-10.0, 10.0, baseline, amplitude, "shear"), baseline)
        self.assertGreater(_diagram_y(50.0, 50.0, baseline, amplitude, "moment"), baseline)
        self.assertLess(_diagram_y(0.6, 0.6, baseline, amplitude, "deflection"), baseline)

    def test_pdf_calculation_sheet_is_created_with_beam_results(self):
        load = {"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}
        section = STEEL["sections"][2]
        result = BeamAnalyzer(20.0, "simple", [load], section, STEEL["E"], STEEL["Fb"]).analyze()
        state = {
            "support": "simple",
            "support_label": "Simply supported",
            "span": 20.0,
            "material": STEEL["label"],
            "section": section,
            "E": STEEL["E"],
            "Fb": STEEL["Fb"],
            "deflection_limit": 360,
            "loads": [load],
        }

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "calculation-sheet.pdf")
            write_calculation_sheet(path, state, result)
            with open(path, "rb") as pdf_file:
                contents = pdf_file.read()
            self.assertTrue(contents.startswith(b"%PDF-"))
            self.assertGreater(len(contents), 1000)


if __name__ == "__main__":
    unittest.main()
