"""Pruebas de integración para los archivos JSON de variantes G2."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from red_project.g2_cases import run_g2_variants
from red_project.variants import competitive_bruteforce, competitive_greedy


ROOT = Path(__file__).resolve().parents[1]
G2_INPUT = ROOT / "data" / "g2"


class G2VariantIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.output = Path(self.temp.name) / "salida"

    def tearDown(self):
        self.temp.cleanup()

    def test_three_json_variants_run_and_write_expected_artifacts(self):
        result = run_g2_variants(G2_INPUT, self.output)
        self.assertTrue(result["all_passed"])
        self.assertEqual(set(result["checks"].values()), {True})
        expected = [
            "variante_1_costos/costos_resumen.csv",
            "variante_1_costos/costos_traza.csv",
            "variante_1_costos/costos_verificacion.txt",
            "variante_2_rondas/rondas_comparacion.csv",
            "variante_2_rondas/rondas_resumen.csv",
            "variante_2_rondas/rondas_verificacion.txt",
            "variante_3_grafo/grafo_aditivo_resumen.csv",
            "variante_3_grafo/grafo_aditivo_traza.csv",
            "variante_3_grafo/grafo_aditivo_verificacion.txt",
            "variante_3_grafo/grafo_competencia_resumen.csv",
            "variante_3_grafo/grafo_competencia_traza.csv",
            "variante_3_grafo/grafo_competencia_ganancia_total.csv",
            "variante_3_grafo/grafo_competencia_verificacion.txt",
            "verificacion_global.json",
        ]
        for relative in expected:
            self.assertTrue((self.output / relative).is_file(), relative)

    def test_cost_variant_obeys_budget_and_matches_exact_for_supplied_data(self):
        result = run_g2_variants(G2_INPUT, self.output)
        summary = result["variant1"]
        self.assertLessEqual(summary["cost_spent"], 12)
        self.assertEqual(summary["covered_elements"], 12)
        self.assertEqual(summary["exact_covered"], 12)
        self.assertAlmostEqual(summary["approximation_ratio"], 1.0)

    def test_fixed_failure_rounds_carry_unused_budget(self):
        result = run_g2_variants(G2_INPUT, self.output)
        rows = {}
        path = self.output / "variante_2_rondas" / "rondas_comparacion.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                rows[(row["strategy"], int(row["round"]))] = row
        self.assertEqual(int(rows[("uniform", 1)]["spent_budget"]), 4)
        self.assertEqual(int(rows[("uniform", 1)]["carry_to_next"]), 1)
        self.assertEqual(int(rows[("concentrated", 1)]["spent_budget"]), 4)
        self.assertEqual(int(rows[("concentrated", 1)]["carry_to_next"]), 4)
        self.assertEqual(result["variant2"][0]["budget_conserved"], 15)
        self.assertEqual(result["variant2"][1]["budget_conserved"], 15)

    def test_additive_graph_uses_h_table_and_matches_exact_allocation(self):
        result = run_g2_variants(G2_INPUT, self.output)
        summary = result["additive"]
        self.assertEqual(summary["h"], "0.0 3.0 5.0 6.0")
        self.assertEqual(summary["budget_spent"], 8)
        self.assertEqual(summary["total_utility"], 118.0)
        self.assertEqual(summary["exact_utility"], 118.0)
        self.assertEqual(summary["selected_allocation"], summary["exact_allocation"])

    def test_competition_result_is_compared_with_exact_without_forcing_expected_gap(self):
        result = run_g2_variants(G2_INPUT, self.output)
        summary = result["competition"]
        self.assertEqual(summary["budget_B"], 2)
        self.assertEqual(summary["greedy_utility"], summary["exact_utility"])
        self.assertTrue(summary["marginal_greedy_is_exact_on_this_instance"])
        self.assertEqual(summary["total_gain_greedy_utility"], 18.0)
        self.assertEqual(summary["exact_utility"], 19.0)
        self.assertFalse(summary["total_gain_greedy_is_exact_on_this_instance"])
        self.assertIn("ganancia total concentrada", result["competition_observation"])

    def test_competitive_greedy_does_not_spend_on_negative_marginal_gain(self):
        utilities = [[0, 1], [0, 1]]
        edges = [(0, 1)]
        greedy = competitive_greedy(utilities, edges, budget=2, gamma=1)
        exact = competitive_bruteforce(utilities, edges, budget=2, gamma=1)
        self.assertEqual(sum(greedy["amounts"]), 1)
        self.assertEqual(greedy["utility"], 1.0)
        self.assertEqual(greedy["utility"], exact["utility"])


    def test_existing_output_directory_is_not_overwritten(self):
        self.output.mkdir(parents=True)
        sentinel = self.output / "keep.txt"
        sentinel.write_text("preserve", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            run_g2_variants(G2_INPUT, self.output)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

    def test_duplicate_graph_edge_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_dir = Path(temp)
            for source in G2_INPUT.glob("*.json"):
                (temp_dir / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            path = temp_dir / "variante_3.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["aditivo"]["grafo"].append(data["aditivo"]["grafo"][0])
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "arista duplicada"):
                run_g2_variants(temp_dir, self.output)


if __name__ == "__main__":
    unittest.main()
