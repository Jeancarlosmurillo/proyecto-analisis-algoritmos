"""Instancias sintéticas y validación experimental medida frente a la teoría.

Cada experimento mide tiempos reales para tamaños crecientes y los contrasta
con la función de eficiencia T(n) deducida en el informe:

* selección exacta: ``T(n) = C(n, k)``;
* selección voraz: ``T(n) = n * k`` (k fijo);
* reparto de presupuesto: ``T(n, B) = n + B * log2(n)``.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import platform
import random
import shlex
import statistics
import subprocess
import sys
import time
from pathlib import Path

from .allocation import greedy_allocate
from .selection import (brute_force_select, greedy_budgeted_select, greedy_select,
                        maximum_coverage_utility)
from .variants import additive_neighbor_marginals, compare_round_strategies

EXACT_SIZES = [12, 14, 16, 18, 20]
EXACT_K = 5
EXACT_UNIVERSE = 40
EXACT_ELEMENTS_PER_NODE = 10
GREEDY_SIZES = [100, 200, 400, 800, 1600]
GREEDY_K = 10
GREEDY_ELEMENTS_PER_NODE = 5
GREEDY_UNIVERSE = 1000
ALLOCATION_SIZES = [100, 200, 400, 800, 1600]
ALLOCATION_BUDGET = 20000
ALLOCATION_FIXED_N = 200
ALLOCATION_BUDGETS = [10000, 20000, 40000, 80000, 160000]
G2_GRAPH_ADDITIVE_REPETITIONS = 30
G2_GRAPH_ADDITIVE_BUDGETS = [5000, 10000, 20000, 40000, 80000]

FIELDNAMES = [
    "experiment", "n", "k", "b", "repetition", "seed", "seconds",
    "theory", "greedy_utility", "exact_utility", "ratio",
]


def make_coverage(node_count: int, universe_size: int,
                  seed: int, density: float = 0.2) -> list[set[int]]:
    """Cobertura densa: cada elemento entra en cada nodo con probabilidad dada."""
    rng = random.Random(seed)
    return [
        {element for element in range(universe_size) if rng.random() < density}
        for _ in range(node_count)
    ]


def make_sparse_coverage(node_count: int, universe_size: int,
                         elements_per_node: int, seed: int) -> list[set[int]]:
    """Cobertura dispersa con un número fijo de elementos por nodo.

    Mantiene acotado el costo de evaluar la utilidad, de modo que el tiempo
    del voraz refleje su dependencia en ``n`` y ``k``.
    """
    if elements_per_node < 0 or elements_per_node > universe_size:
        raise ValueError("elements_per_node debe caber en el universo")
    rng = random.Random(seed)
    universe = list(range(universe_size))
    return [set(rng.sample(universe, elements_per_node))
            for _ in range(node_count)]


def make_concave_marginals(node_count: int, units_per_node: int,
                           seed: int) -> list[list[float]]:
    """Genera marginales estrictamente decrecientes (cóncavas) por nodo."""
    if units_per_node < 0:
        raise ValueError("units_per_node debe ser no negativo")
    rng = random.Random(seed)
    marginals: list[list[float]] = []
    for _ in range(node_count):
        value = rng.uniform(1.0, 10.0)
        decay = rng.uniform(0.5, 0.95)
        row = []
        for _ in range(units_per_node):
            row.append(value)
            value *= decay
        marginals.append(row)
    return marginals


def measure(node_count: int, k: int, seed: int = 0) -> dict[str, float | int]:
    """Medición puntual de la selección exacta y voraz (compatibilidad)."""
    coverage = make_coverage(node_count, node_count * 2, seed)
    utility = maximum_coverage_utility(coverage)
    start = time.perf_counter()
    greedy = greedy_select(node_count, k, utility)
    greedy_seconds = time.perf_counter() - start
    start = time.perf_counter()
    exact = brute_force_select(node_count, k, utility)
    exact_seconds = time.perf_counter() - start
    ratio = greedy.utility / exact.utility if exact.utility else 1.0
    return {
        "n": node_count, "k": k, "greedy_seconds": greedy_seconds,
        "exact_seconds": exact_seconds, "greedy_utility": greedy.utility,
        "exact_utility": exact.utility, "approximation_ratio": ratio,
        "seed": seed,
    }


def _timed(call):
    start = time.perf_counter()
    result = call()
    return time.perf_counter() - start, result


def _row(experiment: str, n: int, k: int | None, b: int | None,
         repetition: int, seed: int, seconds: float, theory: float,
         greedy_utility: float | None = None,
         exact_utility: float | None = None,
         ratio: float | None = None) -> dict:
    return {
        "experiment": experiment,
        "n": n,
        "k": k,
        "b": b,
        "repetition": repetition,
        "seed": seed,
        "seconds": seconds,
        "theory": theory,
        "greedy_utility": greedy_utility,
        "exact_utility": exact_utility,
        "ratio": ratio,
    }


def _collect_selection_exact(repetitions: int) -> list[dict]:
    rows = []
    for n in EXACT_SIZES:
        for repetition in range(repetitions):
            seed = n * 1000 + repetition
            coverage = make_sparse_coverage(
                n, EXACT_UNIVERSE, EXACT_ELEMENTS_PER_NODE, seed
            )
            utility = maximum_coverage_utility(coverage)
            seconds, exact = _timed(
                lambda: brute_force_select(n, EXACT_K, utility)
            )
            _, greedy = _timed(lambda: greedy_select(n, EXACT_K, utility))
            ratio = greedy.utility / exact.utility if exact.utility else 1.0
            rows.append(_row(
                "selection_exact", n, EXACT_K, None, repetition, seed,
                seconds, math.comb(n, EXACT_K),
                greedy_utility=greedy.utility, exact_utility=exact.utility,
                ratio=ratio,
            ))
    return rows


def _collect_selection_greedy(repetitions: int) -> list[dict]:
    rows = []
    for n in GREEDY_SIZES:
        for repetition in range(repetitions):
            seed = n * 1000 + repetition
            coverage = make_sparse_coverage(
                n, GREEDY_UNIVERSE, GREEDY_ELEMENTS_PER_NODE, seed
            )
            utility = maximum_coverage_utility(coverage)
            seconds, greedy = _timed(lambda: greedy_select(n, GREEDY_K, utility))
            rows.append(_row(
                "selection_greedy", n, GREEDY_K, None, repetition, seed,
                seconds, n * GREEDY_K, greedy_utility=greedy.utility,
            ))
    return rows


def _allocation_units(budget: int, node_count: int) -> int:
    return max(10, budget // max(node_count, 1) + 10)


def _collect_allocation_n(repetitions: int) -> list[dict]:
    rows = []
    for n in ALLOCATION_SIZES:
        units = _allocation_units(ALLOCATION_BUDGET, n)
        theory = n + ALLOCATION_BUDGET * math.log2(max(n, 2))
        for repetition in range(repetitions):
            seed = n * 1000 + repetition
            marginals = make_concave_marginals(n, units, seed)
            seconds, result = _timed(
                lambda: greedy_allocate(marginals, ALLOCATION_BUDGET)
            )
            rows.append(_row(
                "allocation_n", n, None, ALLOCATION_BUDGET, repetition,
                seed, seconds, theory, greedy_utility=result.utility,
            ))
    return rows


def _collect_allocation_b(repetitions: int) -> list[dict]:
    rows = []
    n = ALLOCATION_FIXED_N
    for budget in ALLOCATION_BUDGETS:
        units = _allocation_units(budget, n)
        theory = n + budget * math.log2(max(n, 2))
        for repetition in range(repetitions):
            seed = budget + repetition
            marginals = make_concave_marginals(n, units, seed)
            seconds, result = _timed(
                lambda: greedy_allocate(marginals, budget)
            )
            rows.append(_row(
                "allocation_b", n, None, budget, repetition, seed,
                seconds, theory, greedy_utility=result.utility,
            ))
    return rows


def _summarize(rows: list[dict]) -> tuple[list[dict], dict[str, float]]:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (row["experiment"], row["n"], row["k"], row["b"])
        groups.setdefault(key, []).append(row)

    summary = []
    for key in sorted(groups, key=lambda item: (item[0], item[2] or 0,
                                                item[3] or 0, item[1])):
        group = groups[key]
        seconds = [row["seconds"] for row in group]
        ratios = [row["ratio"] for row in group if row["ratio"] is not None]
        summary.append({
            "experiment": key[0],
            "n": key[1],
            "k": key[2],
            "b": key[3],
            "repetitions": len(group),
            "seconds_mean": statistics.mean(seconds),
            "seconds_std": statistics.stdev(seconds) if len(seconds) > 1 else 0.0,
            "theory": group[0]["theory"],
            "ratio_mean": statistics.mean(ratios) if ratios else None,
            "ratio_std": (statistics.stdev(ratios) if len(ratios) > 1 else 0.0)
            if ratios else None,
        })

    scales: dict[str, float] = {}
    for experiment in sorted({row["experiment"] for row in summary}):
        subset = [row for row in summary if row["experiment"] == experiment]
        numerator = sum(row["theory"] * row["seconds_mean"] for row in subset)
        denominator = sum(row["theory"] ** 2 for row in subset)
        scales[experiment] = numerator / denominator if denominator else 1.0

    for row in summary:
        row["predicted"] = scales[row["experiment"]] * row["theory"]
        row["relative_error"] = (
            row["seconds_mean"] / row["predicted"] - 1.0
            if row["predicted"] else 0.0
        )
    return summary, scales


def _loglog_slope(points: list[tuple[float, float]]) -> float | None:
    usable = [(x, y) for x, y in points if x > 0 and y > 0]
    if len(usable) < 2:
        return None
    xs = [math.log(x) for x, _ in usable]
    ys = [math.log(y) for _, y in usable]
    mean_x = statistics.mean(xs)
    mean_y = statistics.mean(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    denominator = sum((x - mean_x) ** 2 for x in xs)
    return numerator / denominator if denominator else None


def _r_squared(measured: list[float], predicted: list[float]) -> float:
    mean = statistics.mean(measured)
    total = sum((value - mean) ** 2 for value in measured)
    residual = sum((m - p) ** 2 for m, p in zip(measured, predicted))
    return 1.0 - residual / total if total else 1.0


def _growth_fit(summary: list[dict]) -> list[dict]:
    x_keys = {
        "selection_exact": "n",
        "selection_greedy": "n",
        "allocation_n": "n",
        "allocation_b": "b",
        "g2_costos": "n",
        "g2_rondas": "n",
        "g2_grafo_aditivo": "b",
    }
    x_labels = {experiment: key for experiment, key in x_keys.items()}
    x_labels["g2_rondas"] = "T"
    theoretical_slopes = {
        "selection_exact": float(EXACT_K),
        "selection_greedy": 1.0,
        "allocation_n": None,
        "allocation_b": 1.0,
        "g2_costos": 2.0,
        "g2_rondas": 1.0,
        "g2_grafo_aditivo": 1.0,
    }
    fit = []
    for experiment in sorted(x_keys):
        subset = sorted(
            [row for row in summary if row["experiment"] == experiment],
            key=lambda row: row[x_keys[experiment]],
        )
        if not subset:
            continue
        measured = [row["seconds_mean"] for row in subset]
        predicted = [row["predicted"] for row in subset]
        empirical = (
            _loglog_slope([
                (float(row[x_keys[experiment]]), row["seconds_mean"])
                for row in subset
            ])
            if theoretical_slopes[experiment] is not None
            else None
        )
        fit.append({
            "experiment": experiment,
            "x_variable": x_labels[experiment],
            "empirical_slope": empirical,
            "theoretical_slope": theoretical_slopes[experiment],
            "r_squared": _r_squared(measured, predicted),
        })
    return fit


def run_experiment(output: Path, repetitions: int = 10) -> Path:
    """Ejecuta la validación completa y guarda CSV y gráficas en ``output``."""
    if repetitions < 1:
        raise ValueError("repetitions debe ser positivo")
    output.mkdir(parents=True, exist_ok=True)

    rows = (
        _collect_selection_exact(repetitions)
        + _collect_selection_greedy(repetitions)
        + _collect_allocation_n(repetitions)
        + _collect_allocation_b(repetitions)
    )

    times_path = output / "times.csv"
    with times_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    summary, scales = _summarize(rows)
    summary_fields = [
        "experiment", "n", "k", "b", "repetitions", "seconds_mean",
        "seconds_std", "theory", "predicted", "relative_error",
        "ratio_mean", "ratio_std",
    ]
    summary_path = output / "summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary)

    fit = _growth_fit(summary)
    fit_path = output / "growth_fit.csv"
    with fit_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["experiment", "x_variable", "empirical_slope",
                        "theoretical_slope", "r_squared"],
        )
        writer.writeheader()
        writer.writerows(fit)

    _plot_measurements(
        summary,
        [("selection_exact", "n", "Selección exacta: medido vs C(n,k)"),
         ("selection_greedy", "n", "Selección voraz: medido vs n*k")],
        output / "times.png",
    )
    _plot_measurements(
        summary,
        [("allocation_n", "n", "Reparto: medido vs n + B*log2(n)"),
         ("allocation_b", "b", "Reparto: medido vs n + B*log2(n)")],
        output / "allocation_times.png",
    )
    _plot_approximation(summary, output / "approximation.png")
    return times_path


def _plot_measurements(summary: list[dict],
                       panels: list[tuple[str, str, str]],
                       path: Path) -> None:
    try:
        plt = _get_pyplot()
    except ImportError:
        return
    figure, axes = plt.subplots(1, len(panels), figsize=(6.2 * len(panels), 4.6))
    if len(panels) == 1:
        axes = [axes]
    for axis, (experiment, x_key, title) in zip(axes, panels):
        subset = sorted(
            [row for row in summary if row["experiment"] == experiment],
            key=lambda row: row[x_key],
        )
        x = [row[x_key] for row in subset]
        measured = [row["seconds_mean"] for row in subset]
        deviation = [row["seconds_std"] for row in subset]
        predicted = [row["predicted"] for row in subset]
        axis.errorbar(x, measured, yerr=deviation, fmt="o-", label="Medido")
        axis.plot(x, predicted, "s--", label="Teoría escalada")
        axis.set_xscale("log")
        axis.set_yscale("log")
        axis.set_xlabel(x_key.upper())
        axis.set_ylabel("Tiempo promedio (s)")
        axis.set_title(title)
        axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)


def _plot_approximation(summary: list[dict], path: Path) -> None:
    try:
        plt = _get_pyplot()
    except ImportError:
        return
    subset = sorted(
        [row for row in summary
         if row["experiment"] == "selection_exact" and row["ratio_mean"] is not None],
        key=lambda row: row["n"],
    )
    if not subset:
        return
    x = [row["n"] for row in subset]
    ratios = [row["ratio_mean"] for row in subset]
    deviation = [row["ratio_std"] or 0.0 for row in subset]
    plt.errorbar(x, ratios, yerr=deviation, fmt="o-", label="Greedy / óptimo")
    plt.axhline(1.0 - 1.0 / math.e, color="tab:red", linestyle="--",
                label="Cota 1 - 1/e ≈ 0.632")
    plt.xlabel("N (número de nodos)")
    plt.ylabel("Razón greedy / óptimo")
    plt.title("Calidad de la aproximación frente a la cota teórica")
    plt.ylim(0.0, 1.05)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def _collect_g2_costs(repetitions: int) -> list[dict]:
    rows = []
    sizes = [100, 200, 400, 800, 1600]
    for n in sizes:
        for repetition in range(repetitions):
            seed = n * 1000 + repetition
            rng = random.Random(seed)
            universe = list(range(max(20, n // 2)))
            coverage = [set(rng.sample(universe, min(len(universe), 10))) for _ in range(n)]
            costs = [rng.randint(1, 10) for _ in range(n)]
            budget = max(5, n // 10)
            seconds, result = _timed(lambda: greedy_budgeted_select(coverage, costs, budget))
            theory = n * n  # T(N)=O(N^2 * c_f), c_f acotado
            rows.append(_row("g2_costos", n, None, budget, repetition, seed,
                             seconds, theory, greedy_utility=result.utility))
    return rows


def _collect_g2_rounds(repetitions: int) -> list[dict]:
    rows = []
    n, k, b_total, q = 200, 10, 4000, 0.0
    for t_rounds in [10, 20, 40, 80, 160]:
        for repetition in range(repetitions):
            seed = t_rounds * 1000 + repetition
            marginals = make_concave_marginals(n, 40, seed)
            rng = random.Random(seed)
            universe = list(range(400))
            coverage = [set(rng.sample(universe, 10)) for _ in range(n)]
            seconds, result = _timed(lambda: compare_round_strategies(
                n, k, t_rounds, coverage, marginals, b_total, q, seed))
            # T(n)=O(T*(N*k*tau + N + B*log N)), tau=c_f constante en este montaje
            theory = t_rounds * (n * k + n + b_total * math.log2(max(n, 2)))
            total = (result["uniform"]["total_utility"]
                     + result["concentrated"]["total_utility"])
            rows.append(_row("g2_rondas", t_rounds, k, b_total, repetition, seed,
                             seconds, theory, greedy_utility=total))
    return rows


def _collect_g2_graph_additive(repetitions: int) -> list[dict]:
    rows = []
    n = 200
    sizes = [5000, 10000, 20000, 40000, 80000]
    for budget in sizes:
        for repetition in range(repetitions):
            seed = budget + repetition
            marginals = make_concave_marginals(n, 1200, seed)
            adjacency = [[(i + 1) % n, (i - 1) % n] for i in range(n)]
            seconds, result = _timed(lambda: greedy_allocate(
                additive_neighbor_marginals(marginals, adjacency, 0.2), budget))
            theory = n + budget * math.log2(max(n, 2))
            rows.append(_row("g2_grafo_aditivo", n, None, budget, repetition, seed,
                             seconds, theory, greedy_utility=result.utility))
    return rows


def _run_g2_graph_additive(marginals: list[list[float]],
                           adjacency: list[list[int]],
                           budget: int):
    """Ejecuta la transformación vecinal y el reparto para un presupuesto."""
    adjusted = additive_neighbor_marginals(marginals, adjacency, 0.2)
    return greedy_allocate(adjusted, budget)


def _collect_g2_graph_additive_v2(
    repetitions: int = G2_GRAPH_ADDITIVE_REPETITIONS,
    budgets: list[int] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Mide el flujo completo con datos emparejados y línea base B=0.

    Cada repetición genera una única instancia, reutilizada para todos los
    presupuestos. La línea base llama al mismo flujo (ajuste vecinal y
    ``greedy_allocate``), por lo que incluye preparación, validación y
    construcción del heap, pero no asignaciones. Se aleatoriza el orden de
    presupuestos con una semilla fija para reducir sesgos de orden reproducibles.
    """
    if repetitions < 1:
        raise ValueError("repetitions debe ser positivo")
    budgets = list(G2_GRAPH_ADDITIVE_BUDGETS if budgets is None else budgets)
    if (not budgets or any(not isinstance(budget, int)
                           or isinstance(budget, bool) or budget <= 0
                           for budget in budgets)
            or len(set(budgets)) != len(budgets)):
        raise ValueError("budgets debe contener enteros positivos sin duplicados")

    rows: list[dict] = []
    baselines: list[dict] = []
    n = 200
    units_per_node = 1200
    marginal_count = n * units_per_node
    adjacency = [[(i + 1) % n, (i - 1) % n] for i in range(n)]
    for repetition in range(repetitions):
        seed = 5000 + repetition
        marginals = make_concave_marginals(n, units_per_node, seed)

        baseline_seconds, baseline_result = _timed(
            lambda: _run_g2_graph_additive(marginals, adjacency, 0)
        )
        baselines.append({
            "experiment": "g2_grafo_aditivo",
            "n": n,
            "marginal_count": marginal_count,
            "repetition": repetition,
            "seed": seed,
            "seconds_baseline": baseline_seconds,
            "baseline_utility": baseline_result.utility,
            "baseline_allocated_units": sum(baseline_result.amounts),
        })

        ordered_budgets = list(budgets)
        random.Random(2026 + repetition).shuffle(ordered_budgets)
        for budget in ordered_budgets:
            seconds, result = _timed(
                lambda budget=budget: _run_g2_graph_additive(
                    marginals, adjacency, budget
                )
            )
            rows.append({
                "experiment": "g2_grafo_aditivo",
                "n": n,
                "marginal_count": marginal_count,
                "budget": budget,
                "repetition": repetition,
                "seed": seed,
                "seconds_observed": seconds,
                "seconds_baseline": baseline_seconds,
                "seconds_incremental": seconds - baseline_seconds,
                "budget_log2_n": budget * math.log2(n),
                "utility": result.utility,
                "allocated_units": sum(result.amounts),
            })
    return rows, baselines


def _summarize_g2_graph_additive_v2(
    rows: list[dict], baselines: list[dict]
) -> tuple[list[dict], dict]:
    """Ajusta ``t(B) = t0 + c B log2(n)`` con t0 medido en B=0.

    El coeficiente c se estima por mínimos cuadrados sobre los incrementos
    emparejados respecto de su línea base. No se restringe el signo de c ni
    se fuerza un valor mínimo de R².
    """
    if not rows or not baselines:
        raise ValueError("se requieren mediciones y líneas base")
    baseline_by_repetition = {
        row["repetition"]: row["seconds_baseline"] for row in baselines
    }
    if len(baseline_by_repetition) != len(baselines):
        raise ValueError("hay repeticiones de línea base duplicadas")
    if any(row["repetition"] not in baseline_by_repetition for row in rows):
        raise ValueError("falta la línea base de alguna repetición")

    baseline_values = list(baseline_by_repetition.values())
    t0 = statistics.mean(baseline_values)
    t0_std = statistics.stdev(baseline_values) if len(baseline_values) > 1 else 0.0
    numerator = sum(
        row["budget_log2_n"] *
        (row["seconds_observed"] - baseline_by_repetition[row["repetition"]])
        for row in rows
    )
    denominator = sum(row["budget_log2_n"] ** 2 for row in rows)
    if denominator == 0:
        raise ValueError("no se puede estimar c con presupuesto cero")
    coefficient = numerator / denominator

    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["budget"], []).append(row)
    summary: list[dict] = []
    for budget in sorted(grouped):
        group = grouped[budget]
        observed = [row["seconds_observed"] for row in group]
        increments = [row["seconds_incremental"] for row in group]
        x = budget * math.log2(group[0]["n"])
        predicted = t0 + coefficient * x
        summary.append({
            "experiment": "g2_grafo_aditivo",
            "n": group[0]["n"],
            "marginal_count": group[0]["marginal_count"],
            "budget": budget,
            "budget_log2_n": x,
            "repetitions": len(group),
            "t0_seconds_mean": t0,
            "t0_seconds_std": t0_std,
            "seconds_observed_mean": statistics.mean(observed),
            "seconds_observed_std": statistics.stdev(observed) if len(observed) > 1 else 0.0,
            "seconds_incremental_mean": statistics.mean(increments),
            "seconds_incremental_std": statistics.stdev(increments) if len(increments) > 1 else 0.0,
            "seconds_predicted": predicted,
            "residual_seconds": statistics.mean(observed) - predicted,
        })

    for row in rows:
        row["seconds_predicted"] = t0 + coefficient * row["budget_log2_n"]
        row["residual_seconds"] = row["seconds_observed"] - row["seconds_predicted"]
    r_squared = _r_squared(
        [row["seconds_observed_mean"] for row in summary],
        [row["seconds_predicted"] for row in summary],
    )
    fit = {
        "experiment": "g2_grafo_aditivo",
        "n": rows[0]["n"],
        "marginal_count": rows[0]["marginal_count"],
        "repetitions_per_budget": min(row["repetitions"] for row in summary),
        "x_variable": "B_log2_n",
        "model": "t(B) = t0 + c * B * log2(n)",
        "t0_seconds_mean": t0,
        "t0_seconds_std": t0_std,
        "c_seconds_per_B_log2_n": coefficient,
        "r_squared": r_squared,
    }
    return summary, fit


def run_g2_graph_additive_experiment(
    output: Path,
    repetitions: int = G2_GRAPH_ADDITIVE_REPETITIONS,
) -> Path:
    """Genera la versión corregida solo del experimento de grafo aditivo.

    Los archivos se escriben exclusivamente en ``output``. Si la carpeta ya
    contiene archivos, se detiene para evitar sobrescribir resultados previos.
    """
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"la carpeta de salida no está vacía: {output}")
    output.mkdir(parents=True, exist_ok=True)

    rows, baselines = _collect_g2_graph_additive_v2(repetitions)
    summary, fit = _summarize_g2_graph_additive_v2(rows, baselines)
    output_files = {
        "g2_grafo_aditivo_baseline.csv": (
            baselines,
            ["experiment", "n", "marginal_count", "repetition", "seed",
             "seconds_baseline", "baseline_utility", "baseline_allocated_units"],
        ),
        "g2_grafo_aditivo_times.csv": (
            rows,
            ["experiment", "n", "marginal_count", "budget", "repetition",
             "seed", "seconds_observed", "seconds_baseline",
             "seconds_incremental", "budget_log2_n", "seconds_predicted",
             "residual_seconds", "utility", "allocated_units"],
        ),
        "g2_grafo_aditivo_summary.csv": (
            summary,
            ["experiment", "n", "marginal_count", "budget", "budget_log2_n",
             "repetitions", "t0_seconds_mean", "t0_seconds_std",
             "seconds_observed_mean", "seconds_observed_std",
             "seconds_incremental_mean", "seconds_incremental_std",
             "seconds_predicted", "residual_seconds"],
        ),
        "g2_grafo_aditivo_fit.csv": (
            [fit],
            ["experiment", "n", "marginal_count", "repetitions_per_budget",
             "x_variable", "model", "t0_seconds_mean", "t0_seconds_std",
             "c_seconds_per_B_log2_n", "r_squared"],
        ),
    }
    for filename, (data, fieldnames) in output_files.items():
        with (output / filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data)

    try:
        plt = _get_pyplot()
    except ModuleNotFoundError:
        return output / "g2_grafo_aditivo_times.csv"
    figure, axis = plt.subplots(figsize=(7.2, 4.8))
    axis.errorbar(
        [row["budget"] for row in summary],
        [row["seconds_observed_mean"] for row in summary],
        yerr=[row["seconds_observed_std"] for row in summary],
        fmt="o-", capsize=4, label="Medido (media ± desviación estándar)",
    )
    axis.plot(
        [row["budget"] for row in summary],
        [row["seconds_predicted"] for row in summary],
        "s--", label="Modelo t₀ + c B log₂(n)",
    )
    axis.set_xlabel("Presupuesto B (n fijo = 200)")
    axis.set_ylabel("Tiempo total medido (s)")
    axis.set_title("Grafo aditivo: medición emparejada y modelo con línea base")
    axis.legend()
    figure.tight_layout()
    figure.savefig(output / "g2_grafo_aditivo.png", dpi=160)
    plt.close(figure)
    return output / "g2_grafo_aditivo_times.csv"


def _plot_g2_results(summary: list[dict], output: Path) -> None:
    try:
        plt = _get_pyplot()
    except ModuleNotFoundError:
        return
    specs = [
        ("g2_costos", "n", "Costos: medido vs N^2 (c_f fijo)", "n"),
        ("g2_rondas", "n", "Rondas: medido vs T*(N*k+N+B log N)", "T"),
        ("g2_grafo_aditivo", "b", "Grafo aditivo: medido vs N+B log N", "B (N fijo)"),
    ]
    specs = [
        spec for spec in specs
        if any(row["experiment"] == spec[0] for row in summary)
    ]
    if not specs:
        return
    figsize = (14, 4) if len(specs) == 3 else (10, 4)
    fig, axes = plt.subplots(1, len(specs), figsize=figsize, squeeze=False)
    for axis, (experiment, x_key, title, xlabel) in zip(axes[0], specs):
        subset = [row for row in summary if row["experiment"] == experiment]
        subset.sort(key=lambda row: row[x_key])
        xs = [row[x_key] for row in subset]
        measured = [row["seconds_mean"] for row in subset]
        predicted = [row["predicted"] for row in subset]
        axis.plot(xs, measured, "o-", label="Medido")
        axis.plot(xs, predicted, "--", label="Teoría escalada")
        axis.set_title(title)
        axis.set_xlabel(xlabel)
        axis.set_ylabel("segundos")
        axis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output / "g2_times.png", dpi=160)
    plt.close(fig)


def _get_pyplot():
    """Carga pyplot después de seleccionar el backend no interactivo Agg."""
    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    return plt


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _matplotlib_version() -> str:
    if importlib.util.find_spec("matplotlib") is None:
        raise RuntimeError(
            "Matplotlib es necesario para generar todas las gráficas G2"
        )
    try:
        return importlib.metadata.version("matplotlib")
    except importlib.metadata.PackageNotFoundError as error:
        raise RuntimeError(
            "Matplotlib no está disponible como dependencia instalada"
        ) from error


def _capture_git_state() -> dict:
    repo_root = Path(__file__).resolve().parents[1]
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "branch", "--show-current"], cwd=repo_root, check=True,
            capture_output=True, text=True,
        ).stdout.strip() or None
        status = subprocess.run(
            ["git", "status", "--porcelain=v1", "--untracked-files=all"],
            cwd=repo_root, check=True, capture_output=True, text=True,
        ).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError) as error:
        return {
            "available": False,
            "commit_sha": None,
            "branch": None,
            "clean": None,
            "modified_paths": [],
            "untracked_paths": [],
            "error": f"{type(error).__name__}: {error}",
        }

    modified_paths = []
    untracked_paths = []
    for line in status:
        if line.startswith("?? "):
            untracked_paths.append(line[3:])
        else:
            modified_paths.append({"status": line[:2], "path": line[3:]})
    return {
        "available": True,
        "commit_sha": commit or None,
        "branch": branch,
        "clean": not status,
        "modified_paths": modified_paths,
        "untracked_paths": untracked_paths,
    }


def _source_sha256() -> dict[str, str]:
    repo_root = Path(__file__).resolve().parents[1]
    files = ("red_project/experiments.py", "red_project/cli.py")
    return {
        name: hashlib.sha256((repo_root / name).read_bytes()).hexdigest()
        for name in files
    }


def _campaign_artifacts(output: Path) -> list[dict]:
    artifacts = []
    manifest_path = (output / "manifest.json").resolve()
    for path in sorted(output.rglob("*")):
        if not path.is_file() or path.resolve() == manifest_path:
            continue
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        artifacts.append({
            "path": path.relative_to(output).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": digest.hexdigest(),
        })
    return artifacts


def _write_campaign_manifest(path: Path, manifest: dict) -> None:
    path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _campaign_parameters(repetitions: int) -> dict:
    return {
        "g2_costos": {
            "sizes_n": [100, 200, 400, 800, 1600],
            "repetitions_per_size": repetitions,
            "seed_formula": "n * 1000 + repetition",
            "universe_size": "max(20, n // 2)",
            "elements_per_node": 10,
            "node_cost_range_inclusive": [1, 10],
            "budget": "max(5, n // 10)",
            "theoretical_model": "n^2 (with bounded utility evaluation cost)",
        },
        "g2_rondas": {
            "round_counts_T": [10, 20, 40, 80, 160],
            "repetitions_per_T": repetitions,
            "node_count_N": 200,
            "cardinality_k": 10,
            "total_budget": 4000,
            "failure_probability": 0.0,
            "seed_formula": "T * 1000 + repetition",
            "theoretical_model": "T * (N*k + N + B*log2(N))",
        },
        "g2_grafo_aditivo": {
            "node_count_n": 200,
            "units_per_node": 1200,
            "marginal_count": 240000,
            "budgets": list(G2_GRAPH_ADDITIVE_BUDGETS),
            "repetitions_per_budget": G2_GRAPH_ADDITIVE_REPETITIONS,
            "baseline_budget": 0,
            "graph": "ring adjacency, degree 2",
            "neighbor_influence": 0.2,
            "seed_formula": "5000 + repetition",
            "theoretical_model": "t(B) = t0 + c * B * log2(n)",
        },
    }


def _set_manifest_artifacts(manifest: dict, output: Path) -> None:
    manifest["generated_files"] = _campaign_artifacts(output)


def run_g2_experiment_v2(
    output: Path,
    repetitions: int = 10,
    command_argv: list[str] | None = None,
) -> Path:
    """Ejecuta y documenta la campaña G2 oficial sin sobrescribir resultados."""
    if repetitions < 1:
        raise ValueError("repetitions debe ser positivo")
    output = Path(output)
    graph_output = output / "g2_grafo_aditivo_v2"
    destinations = (output, graph_output)
    occupied = [
        path for path in destinations
        if path.exists() and (not path.is_dir() or any(path.iterdir()))
    ]
    if occupied:
        paths = ", ".join(str(path) for path in occupied)
        raise FileExistsError(
            f"carpetas de salida con resultados existentes: {paths}"
        )

    # Validar la dependencia gráfica antes de iniciar o crear la campaña.
    matplotlib_version = _matplotlib_version()
    started_at = _utc_timestamp()
    if command_argv is None:
        command_argv = [
            "API", "run_g2_experiment_v2", "--output", str(output),
            "--repetitions", str(repetitions),
        ]
    command_argv = list(command_argv)
    manifest = {
        "schema_version": 1,
        "status": "running",
        "started_at_utc": started_at,
        "finished_at_utc": None,
        "command": {
            "argv": command_argv,
            "display": shlex.join(command_argv),
        },
        "python": {
            "version": sys.version,
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
        },
        "platform": platform.platform(),
        "dependencies": {"matplotlib": matplotlib_version},
        "git": _capture_git_state(),
        "source_sha256": _source_sha256(),
        "parameters": _campaign_parameters(repetitions),
        "manifest_file": "manifest.json",
        "generated_files": [],
    }
    manifest_path = output / "manifest.json"

    try:
        # The output folders were checked before this point and are empty.
        output.mkdir(parents=True, exist_ok=True)
        _write_campaign_manifest(manifest_path, manifest)

        rows = _collect_g2_costs(repetitions) + _collect_g2_rounds(repetitions)
        times_path = output / "g2_times.csv"
        with times_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: ("" if value is None else value)
                                 for key, value in row.items()})

        summary, _ = _summarize(rows)
        summary_fields = ["experiment", "n", "k", "b", "repetitions",
                          "seconds_mean", "seconds_std", "theory", "predicted",
                          "relative_error", "ratio_mean", "ratio_std"]
        with (output / "g2_summary.csv").open(
            "w", newline="", encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(file, fieldnames=summary_fields)
            writer.writeheader()
            writer.writerows(summary)

        fit = _growth_fit(summary)
        with (output / "g2_growth_fit.csv").open(
            "w", newline="", encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=["experiment", "x_variable", "empirical_slope",
                            "theoretical_slope", "r_squared"],
            )
            writer.writeheader()
            writer.writerows(fit)

        _plot_g2_results(summary, output)
        if not (output / "g2_times.png").is_file():
            raise RuntimeError("no se generó la gráfica agregada g2_times.png")
        run_g2_graph_additive_experiment(
            graph_output, repetitions=G2_GRAPH_ADDITIVE_REPETITIONS
        )
        if not (graph_output / "g2_grafo_aditivo.png").is_file():
            raise RuntimeError(
                "no se generó la gráfica g2_grafo_aditivo.png"
            )

        manifest["status"] = "completed"
        manifest["finished_at_utc"] = _utc_timestamp()
        _set_manifest_artifacts(manifest, output)
        _write_campaign_manifest(manifest_path, manifest)
        return times_path
    except BaseException as campaign_error:
        manifest["status"] = "failed"
        manifest["finished_at_utc"] = _utc_timestamp()
        manifest["error"] = {
            "type": type(campaign_error).__name__,
            "message": str(campaign_error),
        }
        try:
            _set_manifest_artifacts(manifest, output)
        except Exception as inventory_error:
            manifest["artifact_inventory_error"] = (
                f"{type(inventory_error).__name__}: {inventory_error}"
            )
        try:
            _write_campaign_manifest(manifest_path, manifest)
        except BaseException as manifest_error:
            raise RuntimeError(
                "Falló la campaña G2 y también falló la actualización de "
                f"manifest.json: {type(manifest_error).__name__}: "
                f"{manifest_error} (error original: "
                f"{type(campaign_error).__name__}: {campaign_error})"
            ) from campaign_error
        raise


def run_g2_experiment(output: Path, repetitions: int = 10) -> Path:
    """Medición G2: costos, rondas y grafo aditivo (5 tamaños cada una)."""
    if repetitions < 1:
        raise ValueError("repetitions debe ser positivo")
    output.mkdir(parents=True, exist_ok=True)
    rows = (_collect_g2_costs(repetitions)
            + _collect_g2_rounds(repetitions)
            + _collect_g2_graph_additive(repetitions))
    times_path = output / "g2_times.csv"
    with times_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("" if value is None else value)
                             for key, value in row.items()})
    summary, _ = _summarize(rows)
    summary_fields = ["experiment", "n", "k", "b", "repetitions", "seconds_mean",
        "seconds_std", "theory", "predicted", "relative_error", "ratio_mean", "ratio_std"]
    with (output / "g2_summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=summary_fields)
        writer.writeheader()
        for row in summary:
            writer.writerow({key: ("" if row.get(key) is None else row[key])
                             for key in summary_fields})
    fit_rows = []
    for experiment, x_var, x_key, theoretical in [
        ("g2_costos", "n", "n", 2.0),
        ("g2_rondas", "T", "n", 1.0),
        ("g2_grafo_aditivo", "n", "n", None),
    ]:
        subset = sorted([r for r in summary if r["experiment"] == experiment],
                        key=lambda r: r[x_key])
        if not subset:
            continue
        xs = [float(r[x_key]) for r in subset]
        ys = [r["seconds_mean"] for r in subset]
        preds = [r["predicted"] for r in subset]
        fit_rows.append({"experiment": experiment, "x_variable": x_var,
            "empirical_slope": _loglog_slope(list(zip(xs, ys))),
            "theoretical_slope": theoretical,
            "r_squared": _r_squared(ys, preds)})
    with (output / "g2_growth_fit.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["experiment", "x_variable",
            "empirical_slope", "theoretical_slope", "r_squared"])
        writer.writeheader()
        writer.writerows(fit_rows)
    _plot_g2_results(summary, output)
    return times_path
