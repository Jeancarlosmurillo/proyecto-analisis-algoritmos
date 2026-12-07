import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import shlex
import subprocess
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from red_project.allocation import (greedy_allocate, greedy_allocate_traced,
                                    utility_from_marginals)
from red_project.case_io import parse_case_json, parse_case_text
from red_project.docente import run_case
from red_project.experiments import (
    G2_GRAPH_ADDITIVE_REPETITIONS,
    _collect_g2_graph_additive_v2,
    _capture_git_state,
    _loglog_slope,
    _plot_g2_results,
    _r_squared,
    _run_g2_graph_additive,
    _summarize_g2_graph_additive_v2,
    _growth_fit,
    run_g2_graph_additive_experiment,
    run_g2_experiment_v2,
)
from red_project.cli import main as cli_main
from red_project.selection import (BUDGETED_GREEDY_GUARANTEE,
                                    brute_force_select, greedy_budgeted_select,
                                    greedy_select, greedy_select_traced,
                                    maximum_coverage_utility)
from red_project.controls import (control_grafo, control_costos,
                                  control_rondas)
from red_project.variants import (additive_neighbor_marginals,
                                  compare_round_strategies,
                                  competitive_greedy, competitive_heuristic1,
                                  competitive_bruteforce,
                                  neighborhood_marginals, neighborhood_utility,
                                  run_scenario, select_over_rounds)


def brute_force_allocation(marginals, budget):
    best_amounts = ()
    best_utility = float("-inf")
    for amounts in itertools.product(*[range(len(row) + 1) for row in marginals]):
        if sum(amounts) > budget:
            continue
        value = utility_from_marginals(marginals, amounts)
        if value > best_utility:
            best_amounts, best_utility = amounts, value
    return best_amounts, best_utility


def brute_force_budgeted(coverage, costs, budget):
    best_selection = ()
    best_utility = 0.0
    for size in range(len(coverage) + 1):
        for subset in itertools.combinations(range(len(coverage)), size):
            if sum(costs[node] for node in subset) > budget:
                continue
            covered = set()
            for node in subset:
                covered.update(coverage[node])
            if len(covered) > best_utility:
                best_selection, best_utility = subset, float(len(covered))
    return best_selection, best_utility


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temporary.name)

    def tearDown(self):
        self._temporary.cleanup()

    def test_agg_plot_generation_does_not_require_tk(self):
        import sys

        output = self.tmp / "agg_plot"
        output.mkdir()
        summary = [
            {"experiment": "g2_costos", "n": 100,
             "seconds_mean": 0.01, "predicted": 0.011},
            {"experiment": "g2_costos", "n": 200,
             "seconds_mean": 0.02, "predicted": 0.019},
        ]

        # Bloquear Tkinter sin restaurar todo sys.modules.
        # patch.dict("sys.modules", ...) elimina al salir módulos cargados
        # durante la prueba, lo que puede dejar NumPy/Matplotlib en un estado
        # inconsistente para las pruebas siguientes.
        tkinter_was_loaded = "tkinter" in sys.modules
        previous_tkinter = sys.modules.get("tkinter")
        sys.modules["tkinter"] = None

        try:
            with patch.dict("os.environ", {
                "MPLBACKEND": "TkAgg",
                "MPLCONFIGDIR": str(output / "mplconfig"),
            }):
                _plot_g2_results(summary, output)

                import matplotlib
                self.assertEqual(matplotlib.get_backend().lower(), "agg")
        finally:
            if tkinter_was_loaded:
                sys.modules["tkinter"] = previous_tkinter
            else:
                sys.modules.pop("tkinter", None)

        png = output / "g2_times.png"
        self.assertTrue(png.is_file())
        self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_allocation_is_optimal(self):
        marginals = [[8, 6, 3], [7, 5, 1], [4, 4, 2]]
        result = greedy_allocate(marginals, 5)
        self.assertEqual(result.amounts, (2, 2, 1))
        self.assertEqual(result.utility, utility_from_marginals(
            marginals, result.amounts))

    def test_allocation_matches_brute_force_on_random_instances(self):
        rng = random.Random(2026)
        for _ in range(30):
            node_count = rng.randint(1, 4)
            marginals = []
            for _ in range(node_count):
                value = rng.uniform(1.0, 10.0)
                row = []
                for _ in range(rng.randint(1, 4)):
                    row.append(value)
                    value *= rng.uniform(0.4, 0.9)
                marginals.append(row)
            budget = rng.randint(0, 7)
            _, optimum = brute_force_allocation(marginals, budget)
            result = greedy_allocate(marginals, budget)
            self.assertAlmostEqual(result.utility, optimum)
            self.assertLessEqual(sum(result.amounts), budget)

    def test_allocation_boundary_and_validation(self):
        marginals = [[3, 2], [1]]
        self.assertEqual(greedy_allocate(marginals, 0).amounts, (0, 0))
        self.assertEqual(greedy_allocate(marginals, 10).amounts, (2, 1))
        with self.assertRaises(ValueError):
            greedy_allocate([[1, math.inf]], 1)
        with self.assertRaises(ValueError):
            greedy_allocate([[1, 2]], 1)
        with self.assertRaises(ValueError):
            greedy_allocate([[-1, -2]], 1)
        with self.assertRaises(ValueError):
            greedy_allocate([[1, 0]], -1)
        with self.assertRaises(ValueError):
            greedy_allocate([[1, 0]], 1.5)

    def test_greedy_matches_exact_on_small_coverage(self):
        coverage = [{0, 1, 2}, {2, 3}, {1, 3, 4}, {0, 4}]
        utility = maximum_coverage_utility(coverage)
        exact = brute_force_select(4, 2, utility)
        greedy = greedy_select(4, 2, utility)
        self.assertEqual(greedy.utility, exact.utility)

    def test_coverage_is_monotone_and_submodular(self):
        coverage = [{0, 1}, {1, 2}, {2, 3}, {0, 3}]
        utility = maximum_coverage_utility(coverage)
        node_count = len(coverage)
        subsets = [
            frozenset(candidate)
            for size in range(node_count + 1)
            for candidate in itertools.combinations(range(node_count), size)
        ]
        for small in subsets:
            for large in subsets:
                if small <= large:
                    self.assertLessEqual(utility(small), utility(large))
                    for node in range(node_count):
                        if node not in large:
                            self.assertGreaterEqual(
                                utility(small | {node}) - utility(small),
                                utility(large | {node}) - utility(large),
                            )

    def test_budgeted_selection_is_feasible(self):
        coverage = [{0, 1}, {2, 3, 4}, {0, 4}]
        result = greedy_budgeted_select(coverage, [1, 3, 2], 3)
        self.assertLessEqual(sum([1, 3, 2][i] for i in result.selected), 3)
        with self.assertRaises(ValueError):
            greedy_budgeted_select(coverage, [1, math.inf, 2], 3)
        with self.assertRaises(ValueError):
            greedy_budgeted_select(coverage, [1, 2, 3], math.inf)
        with self.assertRaises(ValueError):
            greedy_budgeted_select(coverage, [1, 0, 2], 3)
        with self.assertRaises(ValueError):
            greedy_budgeted_select(coverage, [1, 2], 3)

    def test_budgeted_greedy_respects_cited_bound(self):
        rng = random.Random(1234)
        for _ in range(40):
            node_count = rng.randint(2, 5)
            coverage = [
                set(rng.sample(range(8), rng.randint(1, 4)))
                for _ in range(node_count)
            ]
            costs = [rng.randint(1, 4) for _ in range(node_count)]
            budget = rng.randint(1, 8)
            _, optimum = brute_force_budgeted(coverage, costs, budget)
            result = greedy_budgeted_select(coverage, costs, budget)
            self.assertLessEqual(
                sum(costs[node] for node in result.selected), budget)
            if optimum > 0:
                self.assertGreaterEqual(
                    result.utility + 1e-9,
                    BUDGETED_GREEDY_GUARANTEE * optimum,
                )

    def test_zero_cardinality_selection(self):
        utility = maximum_coverage_utility([{0}, {1}])
        self.assertEqual(greedy_select(2, 0, utility).selected, ())
        self.assertEqual(brute_force_select(2, 0, utility).selected, ())
        with self.assertRaises(ValueError):
            greedy_select(2, 3, utility)
        with self.assertRaises(ValueError):
            brute_force_select(2, -1, utility)

    def test_round_failures_and_reproducibility(self):
        utility = maximum_coverage_utility([{0}, {1}, {2}])
        no_failures = select_over_rounds(3, 2, 2, utility, 0, seed=10)
        self.assertEqual(no_failures.rounds[0].selected,
                         no_failures.rounds[1].selected)
        all_failures = select_over_rounds(3, 2, 2, utility, 1, seed=10)
        self.assertEqual(all_failures.rounds[1].selected, ())
        first = select_over_rounds(3, 2, 3, utility, 0.4, seed=4)
        second = select_over_rounds(3, 2, 3, utility, 0.4, seed=4)
        self.assertEqual(first, second)
        with self.assertRaises(ValueError):
            select_over_rounds(3, 2, 2, utility, 1.5, seed=0)
        with self.assertRaises(ValueError):
            select_over_rounds(3, 2, -1, utility, 0.2, seed=0)

    def test_neighborhood_influence_includes_selected_neighbors(self):
        base = maximum_coverage_utility([{0}, {1}])
        utility = neighborhood_utility(base, [{1}, {0}], 2)
        self.assertEqual(utility(frozenset({0, 1})), 6.0)
        with self.assertRaises(ValueError):
            neighborhood_utility(base, [{2}, {0}], 2)
        with self.assertRaises(ValueError):
            neighborhood_utility(base, [{1}, {0}], -1)
        with self.assertRaises(ValueError):
            neighborhood_utility(base, [], 1)

    def test_neighborhood_marginals_preserve_concavity_and_optimality(self):
        marginals = [[5.0, 3.0, 1.0], [4.0, 2.0], [6.0, 4.0, 2.0]]
        neighbors = [{1, 2}, {0}, {0}]
        adjusted = neighborhood_marginals(marginals, neighbors, 0.5)
        self.assertAlmostEqual(adjusted[0][0], 6.0)
        self.assertAlmostEqual(adjusted[1][0], 4.5)
        for row in adjusted:
            self.assertTrue(all(row[index] >= row[index + 1]
                                for index in range(len(row) - 1)))
        _, optimum = brute_force_allocation(adjusted, 4)
        result = greedy_allocate(adjusted, 4)
        self.assertAlmostEqual(result.utility, optimum)
        with self.assertRaises(ValueError):
            neighborhood_marginals(marginals, neighbors[:2], 0.5)
        with self.assertRaises(ValueError):
            neighborhood_marginals(marginals, [{9}, {0}, {0}], 0.5)
        with self.assertRaises(ValueError):
            neighborhood_marginals(marginals, neighbors, -0.5)

    def test_scenario_integrates_selection_and_allocation(self):
        coverage = [{0, 1}, {1, 2}, {2, 3}, {3, 4}, {0, 4}]
        marginals = [[9, 6, 3, 1], [8, 5, 2, 1], [7, 4, 2, 1],
                     [6, 3, 2, 1], [5, 3, 2, 1]]
        result = run_scenario(5, 2, 3, coverage, marginals, 4, 0.0, seed=1)
        for item in result.rounds:
            self.assertEqual(len(item.amounts), len(item.selected))
            self.assertLessEqual(len(item.selected), 2)
            self.assertLessEqual(sum(item.amounts), 4)
        self.assertAlmostEqual(
            result.total_utility,
            sum(item.selection_utility + item.allocation_utility
                for item in result.rounds),
        )
        first = run_scenario(5, 2, 3, coverage, marginals, 4, 0.4, seed=3)
        second = run_scenario(5, 2, 3, coverage, marginals, 4, 0.4, seed=3)
        self.assertEqual(first, second)
        all_fail = run_scenario(5, 2, 3, coverage, marginals, 4, 1.0, seed=1)
        self.assertEqual(all_fail.rounds[1].selected, ())
        with self.assertRaises(ValueError):
            run_scenario(5, 6, 3, coverage, marginals, 4, 0.2, seed=1)
        with self.assertRaises(ValueError):
            run_scenario(5, 2, 3, coverage, marginals, -1, 0.2, seed=1)
        with self.assertRaises(ValueError):
            run_scenario(5, 2, 3, coverage[:2], marginals, 4, 0.2, seed=1)
        with self.assertRaises(ValueError):
            run_scenario(5, 2, 3, coverage, marginals, 4, 1.2, seed=1)

    def test_case_text_parser(self):
        text = textwrap.dedent("""
            name entrada_prueba
            n 2
            k 1
            budget 3
            cost_budget 2
            rounds 1
            failure_probability 0.1
            seed 7
            node 0 | cost 1 | coverage 0,1 | marginals 4,2
            node 1 | cost 2 | coverage 1,2 | marginals 3,1
        """)
        instance = parse_case_text(text)
        self.assertEqual(instance.name, "entrada_prueba")
        self.assertEqual(instance.node_count, 2)
        self.assertEqual(instance.k, 1)
        self.assertEqual(instance.budget, 3)
        self.assertEqual(instance.cost_budget, 2.0)
        self.assertEqual(instance.rounds, 1)
        self.assertEqual(instance.seed, 7)
        self.assertEqual(instance.coverage[0], frozenset({0, 1}))
        self.assertEqual(instance.marginals[1], (3.0, 1.0))
        self.assertEqual(instance.universe_size, 3)

        with self.assertRaises(ValueError):
            parse_case_text(text.replace("marginals 4,2", "marginals 2,4"))
        duplicate = text + "node 0 | cost 1 | coverage 3 | marginals 1\n"
        with self.assertRaises(ValueError):
            parse_case_text(duplicate)
        missing = "\n".join(
            line for line in text.splitlines()
            if not line.startswith("node 1")
        )
        with self.assertRaises(ValueError):
            parse_case_text(missing)

    def test_case_json_parser(self):
        text = (
            '{"name":"entrada_json","n":2,"k":1,"budget":3,'
            '"cost_budget":2,"rounds":1,"failure_probability":0.1,'
            '"seed":7,"nodes":['
            '{"id":0,"cost":1,"coverage":[0,1],"marginals":[4,2]},'
            '{"id":1,"cost":2,"coverage":[1,2],"marginals":[3,1]}]}'
        )
        instance = parse_case_json(text)
        self.assertEqual(instance.name, "entrada_json")
        self.assertEqual(instance.coverage[1], frozenset({1, 2}))
        self.assertEqual(instance.costs, (1.0, 2.0))

    def test_traces_match_algorithms(self):
        coverage = [{0, 1, 2}, {2, 3}, {1, 3, 4}, {0, 4}]
        utility = maximum_coverage_utility(coverage)
        greedy, steps = greedy_select_traced(4, 2, utility)
        self.assertEqual(greedy, greedy_select(4, 2, utility))
        self.assertEqual(len(steps), 2)
        self.assertAlmostEqual(
            sum(step.marginal_gain for step in steps), greedy.utility)
        self.assertEqual(steps[-1].selected, greedy.selected)

        marginals = [[8, 6, 3], [7, 5, 1], [4, 4, 2]]
        allocation, allocation_steps = greedy_allocate_traced(marginals, 5)
        self.assertEqual(allocation, greedy_allocate(marginals, 5))
        self.assertEqual(len(allocation_steps), sum(allocation.amounts))
        self.assertAlmostEqual(
            sum(step.marginal_gain for step in allocation_steps),
            allocation.utility,
        )
        self.assertEqual(allocation_steps[-1].remaining_budget, 0)

    def test_case_runner_generates_artifacts_and_verifies(self):
        input_path = (
            Path(__file__).resolve().parents[1] / "data" / "entrada_G2.txt"
        )
        with tempfile.TemporaryDirectory() as temporary:
            output_dir = Path(temporary) / "caso"
            result = run_case(input_path, output_dir, expected_n=15)
            self.assertTrue(result.verified)
            for name in (
                "resumen.csv", "tiempo.csv", "seleccion_traza.csv",
                "ganancias_marginales.csv", "reparto_traza.csv",
                "escenario.csv", "verificacion.txt", "verificacion.csv",
            ):
                self.assertTrue((output_dir / name).exists(), name)
            verification = (output_dir / "verificacion.txt").read_text(
                encoding="utf-8")
            self.assertIn("RESULTADO: OK", verification)
            with (output_dir / "tiempo.csv").open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(any(row["input"] == "entrada_G2" for row in rows))
            self.assertTrue(
                any(row["algorithm"] == "allocation" for row in rows))
            with self.assertRaises(ValueError):
                run_case(input_path, output_dir / "otro", expected_n=14)

    def test_growth_helpers(self):
        slope = _loglog_slope([(1.0, 2.0), (2.0, 8.0), (4.0, 32.0)])
        self.assertAlmostEqual(slope, 2.0, places=6)
        self.assertAlmostEqual(_r_squared([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), 1.0)

    def test_g2_budgeted_trace_and_control(self):
        output_dir = self.tmp / "g2_costos"
        control = control_costos(Path("data/entrada_G2.txt"), output_dir)
        self.assertEqual(control["selected"], "0 2 4 6 7 10 11")
        self.assertAlmostEqual(control["utility"], 28.0)
        self.assertAlmostEqual(control["exact_utility"], 30.0)
        self.assertAlmostEqual(control["cost"], 11.0)
        self.assertLessEqual(control["cost"], control["budget"])
        self.assertGreaterEqual(control["ratio"], BUDGETED_GREEDY_GUARANTEE)
        self.assertTrue((output_dir / "costos_traza.csv").exists())

    def test_g2_rounds_carryover_and_comparison(self):
        output_dir = self.tmp / "g2_rondas"
        result = control_rondas(Path("data/entrada_G2.txt"), output_dir)
        self.assertEqual(result["uniform_total_utility"], 24.0)
        self.assertEqual(result["uniform_unspent"], 6)
        self.assertEqual(result["concentrated_total_utility"], 26.0)
        self.assertEqual(result["concentrated_unspent"], 5)
        self.assertTrue((output_dir / "rondas_comparacion.csv").exists())
        self.assertTrue((output_dir / "rondas_traza.csv").exists())
        marginals = [[5, 4, 3], [4, 3, 2], [3, 2, 1]]
        coverage = [set(), set(), set()]
        cmp = compare_round_strategies(3, 2, 2, coverage, marginals, 4, 0.0, 7)
        self.assertEqual(cmp["uniform"]["total_utility"], cmp["concentrated"]["total_utility"])

    def test_g2_graph_additive_and_competition(self):
        output_dir = self.tmp / "g2_grafo"
        result = control_grafo(output_dir)
        self.assertTrue(result["ok"])
        self.assertEqual(result["additive_greedy"], result["additive_optimal"])
        self.assertEqual(result["greedy_competition"]["amounts"], (2, 0))
        self.assertAlmostEqual(result["greedy_competition"]["utility"], 7.0)
        self.assertEqual(result["optimal_competition"]["amounts"], (0, 2))
        self.assertAlmostEqual(result["optimal_competition"]["utility"], 9.0)
        self.assertEqual(result["heuristic1"]["amounts"], (0, 2))
        self.assertAlmostEqual(result["heuristic1"]["utility"], 9.0)
        self.assertTrue((output_dir / "grafo_traza.csv").exists())
        self.assertEqual(
            competitive_bruteforce([[0, 6, 7], [0, 5, 9]], [(0, 1)], 2, 1)["amounts"],
            (0, 2),
        )
        self.assertEqual(
            competitive_heuristic1([[0, 6, 7], [0, 5, 9]], [(0, 1)], 2, 1)["amounts"],
            (0, 2),
        )
        self.assertEqual(
            competitive_greedy([[0, 6, 7], [0, 5, 9]], [(0, 1)], 2, 1)["amounts"],
            (2, 0),
        )
        base = [[5, 4, 3, 2], [4, 3, 2, 1], [3, 2, 1, 0]]
        adapted = additive_neighbor_marginals(base, [[1, 2], [0, 2], [0, 1]], 0.1)
        self.assertGreater(adapted[0][0], base[0][0])
        self.assertGreaterEqual(adapted[0][0], adapted[0][1])

    def test_g2_graph_additive_zero_budget_baseline(self):
        marginals = [[5.0, 3.0, 1.0], [4.0, 2.0, 0.5]]
        adjacency = [[1], [0]]
        baseline = _run_g2_graph_additive(marginals, adjacency, 0)
        self.assertEqual(baseline.amounts, (0, 0))
        self.assertEqual(baseline.utility, 0.0)

    def test_g2_graph_additive_uses_paired_seeds_and_instances(self):
        rows, baselines = _collect_g2_graph_additive_v2(
            repetitions=2, budgets=[5, 10]
        )
        self.assertEqual(G2_GRAPH_ADDITIVE_REPETITIONS, 30)
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(baselines), 2)
        for repetition in range(2):
            matching_rows = [row for row in rows
                             if row["repetition"] == repetition]
            baseline = next(row for row in baselines
                             if row["repetition"] == repetition)
            self.assertEqual({row["seed"] for row in matching_rows},
                             {baseline["seed"]})
            self.assertEqual({row["budget"] for row in matching_rows},
                             {5, 10})
            self.assertTrue(all(row["marginal_count"] == 240_000
                                for row in matching_rows))
            self.assertEqual(baseline["baseline_allocated_units"], 0)
            self.assertEqual(baseline["baseline_utility"], 0.0)

    def test_g2_graph_additive_model_uses_measured_baseline(self):
        baselines = [
            {"repetition": 0, "seconds_baseline": 0.01},
            {"repetition": 1, "seconds_baseline": 0.02},
        ]
        rows = []
        for repetition, baseline in enumerate((0.01, 0.02)):
            for budget in (2, 4):
                x = float(budget)  # n=2, por tanto log2(n)=1
                rows.append({
                    "repetition": repetition,
                    "n": 2,
                    "marginal_count": 4,
                    "budget": budget,
                    "budget_log2_n": x,
                    "seconds_observed": baseline + 0.003 * x,
                    "seconds_baseline": baseline,
                    "seconds_incremental": 0.003 * x,
                })

        summary, fit = _summarize_g2_graph_additive_v2(rows, baselines)
        self.assertEqual(fit["x_variable"], "B_log2_n")
        self.assertAlmostEqual(fit["t0_seconds_mean"], 0.015)
        self.assertAlmostEqual(fit["c_seconds_per_B_log2_n"], 0.003)
        self.assertAlmostEqual(fit["r_squared"], 1.0)
        for row in summary:
            self.assertAlmostEqual(row["residual_seconds"], 0.0)
            self.assertAlmostEqual(row["seconds_observed_std"], 0.0070710678)

    def test_g2_graph_additive_runner_writes_versioned_outputs(self):
        output_dir = self.tmp / "g2_grafo_aditivo_v2"
        csv_path = run_g2_graph_additive_experiment(output_dir, repetitions=2)
        self.assertEqual(csv_path.name, "g2_grafo_aditivo_times.csv")
        for filename in (
            "g2_grafo_aditivo_baseline.csv",
            "g2_grafo_aditivo_times.csv",
            "g2_grafo_aditivo_summary.csv",
            "g2_grafo_aditivo_fit.csv",
        ):
            self.assertTrue((output_dir / filename).exists(), filename)
        with (output_dir / "g2_grafo_aditivo_times.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(row["seconds_baseline"] for row in rows))
        self.assertTrue(all(row["seconds_incremental"] for row in rows))
        self.assertTrue(all(row["seconds_predicted"] for row in rows))
        self.assertTrue(all("residual_seconds" in row for row in rows))
        self.assertTrue(all(int(row["seed"]) == 5000 + int(row["repetition"])
                            for row in rows))
        with self.assertRaises(FileExistsError):
            run_g2_graph_additive_experiment(output_dir, repetitions=2)

    def test_official_g2_runner_routes_graph_only_to_v2(self):
        output_dir = self.tmp / "g2_campaign"
        cost_row = {
            "experiment": "g2_costos", "n": 100, "k": None, "b": 10,
            "repetition": 0, "seed": 100000, "seconds": 0.01,
            "theory": 10000, "greedy_utility": 1.0,
            "exact_utility": None, "ratio": None,
        }
        round_row = {
            "experiment": "g2_rondas", "n": 10, "k": 10, "b": 4000,
            "repetition": 0, "seed": 10000, "seconds": 0.02,
            "theory": 10000, "greedy_utility": 2.0,
            "exact_utility": None, "ratio": None,
        }
        def fake_plot(summary, path):
            (path / "g2_times.png").write_bytes(b"aggregate plot")

        def fake_graph_runner(path, repetitions):
            path.mkdir(parents=True)
            (path / "g2_grafo_aditivo.png").write_bytes(b"graph plot")
            return path / "g2_grafo_aditivo_times.csv"

        git_state = {
            "available": True, "commit_sha": "a" * 40, "branch": "test",
            "clean": False, "modified_paths": [],
            "untracked_paths": ["results/new-campaign/"],
        }
        command_argv = [
            "python", "-m", "red_project.cli", "experiment-g2",
            "--output", str(output_dir), "--repetitions", "3",
        ]
        with (
            patch("red_project.experiments._collect_g2_costs",
                  return_value=[cost_row]) as collect_costs,
            patch("red_project.experiments._collect_g2_rounds",
                  return_value=[round_row]) as collect_rounds,
            patch("red_project.experiments._collect_g2_graph_additive",
                  side_effect=AssertionError("legacy graph collector called")) as legacy_graph,
            patch("red_project.experiments.run_g2_graph_additive_experiment",
                  side_effect=fake_graph_runner) as graph_v2,
            patch("red_project.experiments._plot_g2_results",
                  side_effect=fake_plot) as plot_results,
            patch("red_project.experiments._matplotlib_version",
                  return_value="3.11.test"),
            patch("red_project.experiments._capture_git_state",
                  return_value=git_state),
        ):
            times_path = run_g2_experiment_v2(
                output_dir, repetitions=3, command_argv=command_argv
            )

        self.assertEqual(times_path, output_dir / "g2_times.csv")
        collect_costs.assert_called_once_with(3)
        collect_rounds.assert_called_once_with(3)
        legacy_graph.assert_not_called()
        graph_v2.assert_called_once_with(
            output_dir / "g2_grafo_aditivo_v2",
            repetitions=G2_GRAPH_ADDITIVE_REPETITIONS,
        )
        plot_results.assert_called_once()
        self.assertTrue((output_dir / "g2_times.csv").exists())
        self.assertTrue((output_dir / "g2_summary.csv").exists())
        with (output_dir / "g2_growth_fit.csv").open(
            encoding="utf-8", newline=""
        ) as handle:
            fits = list(csv.DictReader(handle))
        self.assertEqual(
            {row["experiment"] for row in fits}, {"g2_costos", "g2_rondas"}
        )
        self.assertEqual(
            next(row["x_variable"] for row in fits
                 if row["experiment"] == "g2_rondas"),
            "T",
        )
        manifest = json.loads(
            (output_dir / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "completed")
        self.assertTrue(manifest["started_at_utc"].endswith("Z"))
        self.assertTrue(manifest["finished_at_utc"].endswith("Z"))
        self.assertEqual(manifest["command"]["argv"], command_argv)
        self.assertEqual(
            manifest["command"]["display"],
            shlex.join(command_argv),
        )
        self.assertEqual(manifest["git"], git_state)
        self.assertEqual(manifest["dependencies"]["matplotlib"], "3.11.test")
        self.assertTrue(manifest["python"]["version"])
        self.assertTrue(manifest["platform"])
        self.assertEqual(
            set(manifest["source_sha256"]),
            {"red_project/experiments.py", "red_project/cli.py"},
        )
        self.assertTrue(all(len(value) == 64
                            for value in manifest["source_sha256"].values()))
        self.assertEqual(manifest["parameters"]["g2_costos"]["repetitions_per_size"], 3)
        self.assertEqual(manifest["parameters"]["g2_rondas"]["repetitions_per_T"], 3)
        self.assertEqual(
            manifest["parameters"]["g2_grafo_aditivo"]["repetitions_per_budget"],
            G2_GRAPH_ADDITIVE_REPETITIONS,
        )
        self.assertEqual(manifest["manifest_file"], "manifest.json")
        artifacts = {item["path"]: item for item in manifest["generated_files"]}
        self.assertNotIn("manifest.json", artifacts)
        for relative, artifact in artifacts.items():
            path = output_dir / relative
            self.assertEqual(artifact["size_bytes"], path.stat().st_size)
            self.assertEqual(
                artifact["sha256"], hashlib.sha256(path.read_bytes()).hexdigest()
            )
        self.assertIn("g2_grafo_aditivo_v2/g2_grafo_aditivo.png", artifacts)

    def test_official_g2_runner_refuses_existing_outputs_before_collecting(self):
        output_dir = self.tmp / "g2_campaign_existing"
        graph_dir = output_dir / "g2_grafo_aditivo_v2"
        graph_dir.mkdir(parents=True)
        (graph_dir / "prior_result.csv").write_text("preserve", encoding="utf-8")
        with (
            patch("red_project.experiments._collect_g2_costs") as collect_costs,
            patch("red_project.experiments._collect_g2_rounds") as collect_rounds,
            patch("red_project.experiments.run_g2_graph_additive_experiment") as graph_v2,
            patch("red_project.experiments._matplotlib_version") as matplotlib_check,
        ):
            with self.assertRaisesRegex(FileExistsError, "resultados existentes"):
                run_g2_experiment_v2(output_dir, repetitions=1)
        collect_costs.assert_not_called()
        collect_rounds.assert_not_called()
        graph_v2.assert_not_called()
        matplotlib_check.assert_not_called()
        self.assertEqual(
            (graph_dir / "prior_result.csv").read_text(encoding="utf-8"),
            "preserve",
        )

    def test_experiment_g2_cli_keeps_output_and_repetitions_options(self):
        with patch("red_project.cli.run_g2_experiment_v2") as run_g2:
            with patch("sys.argv", ["red_project.cli", "experiment-g2"]):
                cli_main()
            run_g2.assert_called_once_with(
                Path("results/g2_experimentos_v2"), repetitions=10,
                command_argv=["python", "-m", "red_project.cli", "experiment-g2"],
            )

            run_g2.reset_mock()
            with patch("sys.argv", [
                "red_project.cli", "experiment-g2", "--output", "custom/g2",
                "--repetitions", "7",
            ]):
                cli_main()
            run_g2.assert_called_once_with(
                Path("custom/g2"), repetitions=7,
                command_argv=[
                    "python", "-m", "red_project.cli", "experiment-g2",
                    "--output", "custom/g2", "--repetitions", "7",
                ],
            )

    def test_growth_fit_labels_rounds_as_T_without_changing_fit(self):
        summary = [
            {"experiment": "g2_rondas", "n": n,
             "seconds_mean": seconds, "predicted": predicted}
            for n, seconds, predicted in ((10, 2.0, 1.5), (20, 4.0, 3.5),
                                          (40, 8.0, 7.5))
        ]
        fit = _growth_fit(summary)
        self.assertEqual(fit[0]["x_variable"], "T")
        self.assertAlmostEqual(
            fit[0]["empirical_slope"],
            _loglog_slope([(10, 2.0), (20, 4.0), (40, 8.0)]),
        )
        self.assertAlmostEqual(
            fit[0]["r_squared"], _r_squared([2.0, 4.0, 8.0], [1.5, 3.5, 7.5])
        )

    def test_git_snapshot_records_commit_branch_and_dirty_paths(self):
        responses = [
            subprocess.CompletedProcess([], 0, "abc123\n", ""),
            subprocess.CompletedProcess([], 0, "main\n", ""),
            subprocess.CompletedProcess(
                [], 0, " M README.md\nA  staged.py\n?? new file.csv\n", ""
            ),
        ]
        with patch("red_project.experiments.subprocess.run",
                   side_effect=responses) as run:
            snapshot = _capture_git_state()
        self.assertEqual(snapshot["commit_sha"], "abc123")
        self.assertEqual(snapshot["branch"], "main")
        self.assertFalse(snapshot["clean"])
        self.assertEqual(
            snapshot["modified_paths"],
            [{"status": " M", "path": "README.md"},
             {"status": "A ", "path": "staged.py"}],
        )
        self.assertEqual(snapshot["untracked_paths"], ["new file.csv"])
        self.assertEqual(run.call_count, 3)

    def test_g2_runner_marks_collector_failure_in_manifest(self):
        output_dir = self.tmp / "collector_failure"
        git_state = {"available": True, "commit_sha": "abc", "branch": "main",
                     "clean": True, "modified_paths": [], "untracked_paths": []}
        with (
            patch("red_project.experiments._matplotlib_version", return_value="test"),
            patch("red_project.experiments._capture_git_state", return_value=git_state),
            patch("red_project.experiments._collect_g2_costs",
                  side_effect=ValueError("collector broke")) as collect_costs,
            patch("red_project.experiments._collect_g2_rounds") as collect_rounds,
        ):
            with self.assertRaisesRegex(ValueError, "collector broke"):
                run_g2_experiment_v2(output_dir, repetitions=1)
        collect_costs.assert_called_once_with(1)
        collect_rounds.assert_not_called()
        manifest = json.loads(
            (output_dir / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(manifest["error"]["type"], "ValueError")
        self.assertEqual(manifest["error"]["message"], "collector broke")
        self.assertTrue(manifest["finished_at_utc"].endswith("Z"))
        self.assertEqual(manifest["generated_files"], [])

    def test_g2_runner_records_partial_artifacts_when_graph_fails(self):
        output_dir = self.tmp / "graph_failure"
        cost_row = {
            "experiment": "g2_costos", "n": 100, "k": None, "b": 10,
            "repetition": 0, "seed": 100000, "seconds": 0.01,
            "theory": 10000, "greedy_utility": 1.0,
            "exact_utility": None, "ratio": None,
        }
        round_row = {
            "experiment": "g2_rondas", "n": 10, "k": 10, "b": 4000,
            "repetition": 0, "seed": 10000, "seconds": 0.02,
            "theory": 10000, "greedy_utility": 2.0,
            "exact_utility": None, "ratio": None,
        }
        def fake_plot(summary, path):
            (path / "g2_times.png").write_bytes(b"aggregate plot")
        def failing_graph(path, repetitions):
            path.mkdir(parents=True)
            (path / "partial.csv").write_text("partial", encoding="utf-8")
            raise OSError("graph failed")
        with (
            patch("red_project.experiments._matplotlib_version", return_value="test"),
            patch("red_project.experiments._capture_git_state",
                  return_value={"available": False, "commit_sha": None,
                                "branch": None, "clean": None,
                                "modified_paths": [], "untracked_paths": []}),
            patch("red_project.experiments._collect_g2_costs",
                  return_value=[cost_row]),
            patch("red_project.experiments._collect_g2_rounds",
                  return_value=[round_row]),
            patch("red_project.experiments._plot_g2_results",
                  side_effect=fake_plot),
            patch("red_project.experiments.run_g2_graph_additive_experiment",
                  side_effect=failing_graph),
        ):
            with self.assertRaisesRegex(OSError, "graph failed"):
                run_g2_experiment_v2(output_dir, repetitions=1)
        manifest = json.loads(
            (output_dir / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(manifest["error"]["type"], "OSError")
        artifacts = {item["path"]: item for item in manifest["generated_files"]}
        self.assertIn("g2_times.csv", artifacts)
        self.assertIn("g2_grafo_aditivo_v2/partial.csv", artifacts)
        partial = output_dir / "g2_grafo_aditivo_v2" / "partial.csv"
        self.assertEqual(
            artifacts["g2_grafo_aditivo_v2/partial.csv"]["sha256"],
            hashlib.sha256(partial.read_bytes()).hexdigest(),
        )

    def test_g2_runner_reports_second_manifest_write_failure(self):
        output_dir = self.tmp / "manifest_failure"
        calls = 0
        def failing_manifest_write(path, manifest):
            nonlocal calls
            calls += 1
            if calls == 1:
                path.write_text(json.dumps(manifest), encoding="utf-8")
            else:
                raise OSError(f"manifest write {calls} failed")
        with (
            patch("red_project.experiments._matplotlib_version", return_value="test"),
            patch("red_project.experiments._capture_git_state",
                  return_value={"available": False, "commit_sha": None,
                                "branch": None, "clean": None,
                                "modified_paths": [], "untracked_paths": []}),
            patch("red_project.experiments._collect_g2_costs",
                  side_effect=ValueError("original collector failure")),
            patch("red_project.experiments._write_campaign_manifest",
                  side_effect=failing_manifest_write),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Falló la campaña G2 y también falló la actualización de manifest.json",
            ) as raised:
                run_g2_experiment_v2(output_dir, repetitions=1)
        self.assertIn("original collector failure", str(raised.exception))
        self.assertIn("manifest write 2 failed", str(raised.exception))

    def test_g2_runner_requires_matplotlib_before_creating_output(self):
        output_dir = self.tmp / "no_matplotlib"
        with (
            patch("red_project.experiments._matplotlib_version",
                  side_effect=RuntimeError("Matplotlib unavailable")),
            patch("red_project.experiments._collect_g2_costs") as collect_costs,
            patch("red_project.experiments._collect_g2_rounds") as collect_rounds,
        ):
            with self.assertRaisesRegex(RuntimeError, "Matplotlib unavailable"):
                run_g2_experiment_v2(output_dir, repetitions=1)
        self.assertFalse(output_dir.exists())
        collect_costs.assert_not_called()
        collect_rounds.assert_not_called()


if __name__ == "__main__":
    unittest.main()
