from beam_app import BeamAnalyzer, STEEL
import unittest


class BeamValidationTest(unittest.TestCase):
    def test_uniform_load_validation_example(self):
        section = STEEL["sections"][2]
        loads = [{"id": 1, "type": "uniform", "magnitude": 1.0, "start": 0.0, "end": 20.0}]
        result = BeamAnalyzer(20.0, "simple", loads, section, STEEL["E"], STEEL["Fb"]).analyze()
        self.assertLess(abs(result["max_moment"]["value"] - 50.0), 0.01)
        self.assertLess(abs(result["max_shear"]["value"] - 10.0), 0.01)
        self.assertLess(abs(result["min_shear"]["value"] + 10.0), 0.01)
        self.assertLess(abs(result["reaction_left"] - 10.0), 0.01)
        self.assertLess(abs(result["reaction_right"] - 10.0), 0.01)
        self.assertLess(abs(abs(result["max_deflection"]["value"]) - 0.609), 0.02)


if __name__ == "__main__":
    unittest.main()
