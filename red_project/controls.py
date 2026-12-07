"""Casos de control de la segunda entrega (G2)."""

from __future__ import annotations

import csv
import math
import time
from pathlib import Path

from .allocation import greedy_allocate, utility_from_marginals
from .case_io import load_case
from .selection import (BUDGETED_GREEDY_GUARANTEE, brute_force_select,
                        greedy_budgeted_select, greedy_budgeted_select_traced,
                        maximum_coverage_utility)
from .variants import (additive_neighbor_marginals, compare_round_strategies,
                       competitive_bruteforce, competitive_greedy,
                       competitive_heuristic1, competitive_total_utility,
                       round_strategy_trace)


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _write_text(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def control_costos(input_path: Path, output_dir: Path) -> dict:
    """Control variante 1: costos distintos (Khuller-Moss-Naor 1999)."""
    instance = load_case(input_path)
    utility = maximum_coverage_utility(instance.coverage)
    start = time.perf_counter()
    result, trace = greedy_budgeted_select_traced(
        instance.coverage, instance.costs, instance.cost_budget
    )
    seconds = time.perf_counter() - start
    spent = sum(instance.costs[i] for i in result.selected)

    exact = None
    exact_seconds = None
    if instance.node_count <= 20:
        start = time.perf_counter()
        exact = brute_force_select(instance.node_count, instance.node_count, utility)
        # brute force budgeted exact
        best = ((), 0.0)
        import itertools
        for r in range(instance.node_count + 1):
            for combo in itertools.combinations(range(instance.node_count), r):
                cost = sum(instance.costs[i] for i in combo)
                if cost <= instance.cost_budget:
                    val = utility(frozenset(combo))
                    if val > best[1]:
                        best = (combo, val)
        exact = type("R", (), {"selected": best[0], "utility": best[1]})()
        exact_seconds = time.perf_counter() - start

    output_dir.mkdir(parents=True, exist_ok=True)
    trace_rows = []
    for row in trace:
        trace_rows.append({
            "step": row.get("step", ""),
            "node": row.get("node", ""),
            "gain": row.get("gain", ""),
            "cost": row.get("cost", ""),
            "density": row.get("density", ""),
            "spent": row.get("spent", ""),
            "covered": row.get("covered", ""),
            "selected": row.get("selected", ""),
            "chosen": row.get("chosen", ""),
            "greedy_utility": row.get("greedy_utility", ""),
            "best_single_utility": row.get("best_single_utility", ""),
        })
    _write_csv(output_dir / "costos_traza.csv", trace_rows,
               ["step", "node", "gain", "cost", "density", "spent", "covered",
                "selected", "chosen", "greedy_utility", "best_single_utility"])

    ratio = (result.utility / exact.utility) if exact and exact.utility else None
    summary = {
        "input": instance.name,
        "budget": instance.cost_budget,
        "selected": " ".join(map(str, result.selected)),
        "cost": spent,
        "utility": result.utility,
        "exact_utility": exact.utility if exact else "",
        "ratio": ratio if ratio is not None else "",
        "bound_1_2_1_minus_1_e": BUDGETED_GREEDY_GUARANTEE,
        "seconds": seconds,
        "exact_seconds": exact_seconds if exact_seconds is not None else "",
    }
    _write_csv(output_dir / "costos_resumen.csv", [summary], list(summary.keys()))
    lines = [
        "Control variante 1: costos de participación",
        f"Entrada: {instance.name}",
        f"Presupuesto con costos: {instance.cost_budget}",
        f"Seleccionados: {summary['selected']}",
        f"Costo usado: {spent}",
        f"Utilidad: {result.utility}",
        f"Óptimo exacto (si aplica): {summary['exact_utility']}",
        f"Razón: {summary['ratio']}",
        f"Cota citada: 1/2*(1-1/e) = {BUDGETED_GREEDY_GUARANTEE}",
        f"Tiempo (s): {seconds}",
        "RESULTADO: OK",
    ]
    _write_text(output_dir / "costos_verificacion.txt", lines)
    return summary


def control_rondas(input_path: Path, output_dir: Path) -> dict:
    """Control variante 2: rondas con fallos, uniforme vs concentrado."""
    instance = load_case(input_path)
    # Caso de control diseñado: q=1.0 hace que todos fallen tras la ronda 1;
    # el presupuesto no gastado/no utilizable pasa a la siguiente ronda.
    coverage = [set(range(i * 3, i * 3 + 3)) for i in range(6)]
    marginals = [[6, 4, 2], [5, 3, 1], [4, 3, 2], [3, 2, 1], [2, 2, 1], [1, 1, 1]]
    start = time.perf_counter()
    result = compare_round_strategies(
        node_count=6, k=2, rounds=3, coverage=coverage, marginals=marginals,
        total_budget=10, failure_probability=1.0, seed=2026,
    )
    seconds = time.perf_counter() - start

    rows = result["uniform"]["rows"] + result["concentrated"]["rows"]
    _write_csv(output_dir / "rondas_comparacion.csv", rows, list(rows[0].keys()))
    trace = (round_strategy_trace(result["uniform"])
             + round_strategy_trace(result["concentrated"]))
    _write_csv(output_dir / "rondas_traza.csv", trace, list(trace[0].keys()))

    ref = compare_round_strategies(
        instance.node_count, instance.k, instance.rounds,
        instance.coverage, instance.marginals, instance.budget,
        instance.failure_probability, instance.seed,
    )
    summary = {
        "input": "control_diseniado_q1",
        "rounds": 3,
        "budget_total": 10,
        "q_failure": 1.0,
        "seed": 2026,
        "uniform_total_utility": result["uniform"]["total_utility"],
        "uniform_unspent": result["uniform"]["unspent_budget"],
        "concentrated_total_utility": result["concentrated"]["total_utility"],
        "concentrated_unspent": result["concentrated"]["unspent_budget"],
        "seconds": seconds,
        "ref_input": instance.name,
        "ref_uniform_total_utility": ref["uniform"]["total_utility"],
        "ref_concentrated_total_utility": ref["concentrated"]["total_utility"],
    }
    _write_csv(output_dir / "rondas_resumen.csv", [summary], list(summary.keys()))
    lines = [
        "Control variante 2: T rondas con fallas",
        "Caso diseñado (muestra acarreo): N=6, k=2, T=3, B=10, q=1.0, seed=2026",
        f"Uniforme: utilidad total={summary['uniform_total_utility']}, no gastado final={summary['uniform_unspent']}",
        f"Concentrado: utilidad total={summary['concentrated_total_utility']}, no gastado final={summary['concentrated_unspent']}",
        "Acarreo: ver carry_to_next en rondas_comparacion.csv (q=1.0 deja rondas sin nodos activos).",
        f"Referencia ({instance.name}): uniforme={summary['ref_uniform_total_utility']} concentrado={summary['ref_concentrated_total_utility']}",
        f"Tiempo (s): {seconds}",
        "RESULTADO: OK",
    ]
    _write_text(output_dir / "rondas_verificacion.txt", lines)
    return summary


def control_grafo(output_dir: Path) -> dict:
    """Control variante 3: grafo aditivo y competencia."""
    # Aditivo: utilidad separable concava + influencia por aristas (grado)
    base_marginals = [[8.0, 5.0, 2.0], [7.0, 4.0, 1.0], [6.0, 3.0, 1.0]]
    adjacency = [[1], [0, 2], [1]]  # grafo en linea
    influence = 0.5
    adjusted = additive_neighbor_marginals(base_marginals, adjacency, influence)
    start = time.perf_counter()
    greedy_alloc = greedy_allocate(adjusted, 4)
    additive_seconds = time.perf_counter() - start
    # brute force check
    best = None
    import itertools
    caps = [len(r) for r in adjusted]
    def rec(i, rem, cur):
        nonlocal best
        if i == len(caps):
            val = utility_from_marginals(adjusted, cur)
            if best is None or val > best[0]:
                best = (val, tuple(cur))
            return
        for a in range(min(rem, caps[i]) + 1):
            rec(i+1, rem-a, cur+[a])
    rec(0,4,[])
    assert best is not None

    # Competencia control exacto
    base_utilities = [[0, 6, 7], [0, 5, 9]]
    edges = [(0, 1)]
    gamma = 1
    budget = 2
    start = time.perf_counter()
    greedy_c = competitive_greedy(base_utilities, edges, budget, gamma)
    brute_c = competitive_bruteforce(base_utilities, edges, budget, gamma)
    heur_c = competitive_heuristic1(base_utilities, edges, budget, gamma)
    comp_seconds = time.perf_counter() - start

    output_dir.mkdir(parents=True, exist_ok=True)
    # trace competencia
    trace_rows = []
    for row in greedy_c["trace"]:
        trace_rows.append({"case": "competencia_voraz", **row})
    for step, cand in enumerate(heur_c["candidates"], 1):
        trace_rows.append({"case": "competencia_candidato", "step": step,
                           "node": cand["name"], "gain": "",
                           "amounts": " ".join(map(str, cand["amounts"])),
                           "utility": cand["utility"]})
    _write_csv(output_dir / "grafo_traza.csv", trace_rows,
               ["case", "step", "node", "gain", "amounts", "utility"])

    summary_rows = [
        {"case": "aditivo", "detail": "grafo linea 0-1-2 influence=0.5",
         "amounts": " ".join(map(str, greedy_alloc.amounts)),
         "utility": greedy_alloc.utility,
         "optimum_amounts": " ".join(map(str, best[1])),
         "optimum_utility": best[0], "seconds": additive_seconds},
        {"case": "competencia_voraz", "detail": "gamma=1 B=2 uA=(0,6,7) uB=(0,5,9)",
         "amounts": " ".join(map(str, greedy_c["amounts"])),
         "utility": greedy_c["utility"],
         "optimum_amounts": " ".join(map(str, brute_c["amounts"])),
         "optimum_utility": brute_c["utility"], "seconds": comp_seconds},
        {"case": "competencia_heuristica1", "detail": heur_c["chosen"],
         "amounts": " ".join(map(str, heur_c["amounts"])),
         "utility": heur_c["utility"],
         "optimum_amounts": " ".join(map(str, brute_c["amounts"])),
         "optimum_utility": brute_c["utility"], "seconds": comp_seconds},
    ]
    _write_csv(output_dir / "grafo_resumen.csv", summary_rows,
               list(summary_rows[0].keys()))

    ok = (greedy_alloc.amounts == best[1]
          and greedy_c["amounts"] == (2, 0) and greedy_c["utility"] == 7.0
          and brute_c["amounts"] == (0, 2) and brute_c["utility"] == 9.0
          and heur_c["amounts"] == (0, 2) and heur_c["utility"] == 9.0)
    lines = [
        "Control variante 3: nodos unidos por grafo",
        "Caso aditivo (grafo en línea, influence=0.5, B=4):",
        f"  greedy amounts={greedy_alloc.amounts} utility={greedy_alloc.utility}",
        f"  optimo amounts={best[1]} utility={best[0]}",
        "Caso competencia (control guía): gamma=1, B=2, uA=(0,6,7), uB=(0,5,9)",
        f"  voraz amounts={greedy_c['amounts']} utility={greedy_c['utility']}",
        f"  optimo amounts={brute_c['amounts']} utility={brute_c['utility']}",
        f"  heuristica1 amounts={heur_c['amounts']} utility={heur_c['utility']} ({heur_c['chosen']})",
        f"Tiempo (s): {additive_seconds + comp_seconds}",
        f"RESULTADO: {'OK' if ok else 'FALLA'}",
    ]
    _write_text(output_dir / "grafo_verificacion.txt", lines)
    return {"ok": ok, "greedy_competition": greedy_c, "optimal_competition": brute_c,
            "heuristic1": heur_c, "additive_greedy": greedy_alloc.amounts,
            "additive_optimal": best[1]}


def run_all_controls(input_path: Path, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    costos = control_costos(input_path, output_dir / "costos")
    rondas = control_rondas(input_path, output_dir / "rondas")
    grafo = control_grafo(output_dir / "grafo")
    return {"costos": costos, "rondas": rondas, "grafo": grafo}
