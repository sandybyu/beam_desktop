from beam_app import BeamAnalyzer, STEEL, WOOD
import unittest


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


if __name__ == "__main__":
    unittest.main()
