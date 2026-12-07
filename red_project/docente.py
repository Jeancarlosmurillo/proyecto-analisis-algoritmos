"""Ejecución reproducible del caso docente de quince nodos."""

from __future__ import annotations

import csv
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .allocation import (AllocationStep, greedy_allocate_traced,
                         utility_from_marginals)
from .case_io import CaseInstance, load_case
from .selection import (SelectionStep, brute_force_select,
                        greedy_budgeted_select, greedy_select_traced,
                        maximum_coverage_utility)
from .variants import ScenarioResult, run_scenario

EXACT_LIMIT = 200_000
CASO_NODE_COUNT = 15
SELECTION_BOUND = 1.0 - 1.0 / math.e


@dataclass(frozen=True)
class CaseRunResult:
    output_dir: Path
    verified: bool
    summary: dict[str, Any]
    verification: tuple[str, ...]


def run_case(input_path: Path, output_dir: Path,
             expected_n: int | None = CASO_NODE_COUNT) -> CaseRunResult:
    """Ejecuta el caso, escribe sus artefactos y verifica el resultado."""
    instance = load_case(Path(input_path))
    if expected_n is not None and instance.node_count != expected_n:
        raise ValueError(
            f"se esperaban {expected_n} nodos y la entrada tiene "
            f"{instance.node_count}"
        )
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    utility = maximum_coverage_utility(instance.coverage)
    selection_seconds, (selection, selection_steps) = _timed(
        lambda: greedy_select_traced(instance.node_count, instance.k, utility)
    )

    exact = None
    exact_seconds: float | None = None
    combination_count = math.comb(instance.node_count, instance.k)
    if combination_count <= EXACT_LIMIT:
        exact_seconds, exact = _timed(
            lambda: brute_force_select(instance.node_count, instance.k, utility)
        )

    budgeted_seconds, budgeted = _timed(
        lambda: greedy_budgeted_select(
            instance.coverage, instance.costs, instance.cost_budget
        )
    )

    selected_marginals = [instance.marginals[node] for node in selection.selected]
    allocation_seconds, (allocation, allocation_steps) = _timed(
        lambda: greedy_allocate_traced(selected_marginals, instance.budget)
    )

    scenario: ScenarioResult | None = None
    scenario_seconds: float | None = None
    if instance.rounds > 0:
        scenario_seconds, scenario = _timed(
            lambda: run_scenario(
                instance.node_count,
                instance.k,
                instance.rounds,
                instance.coverage,
                instance.marginals,
                instance.budget,
                instance.failure_probability,
                instance.seed,
            )
        )

    ratio = (
        selection.utility / exact.utility
        if exact is not None and exact.utility > 0
        else 1.0
    )
    budgeted_cost = sum(instance.costs[node] for node in budgeted.selected)
    allocation_units = sum(allocation.amounts)
    selected_coverage: set[int] = set()
    for node in selection.selected:
        selected_coverage.update(instance.coverage[node])

    summary = {
        "input": instance.name,
        "file": Path(input_path).name,
        "n": instance.node_count,
        "k": instance.k,
        "budget": instance.budget,
        "cost_budget": instance.cost_budget,
        "rounds": instance.rounds,
        "failure_probability": instance.failure_probability,
        "seed": instance.seed,
        "universe_size": instance.universe_size,
        "selected_count": len(selection.selected),
        "selected_nodes": " ".join(map(str, selection.selected)),
        "greedy_utility": selection.utility,
        "exact_utility": exact.utility if exact is not None else None,
        "approximation_ratio": ratio,
        "budgeted_selected": " ".join(map(str, budgeted.selected)),
        "budgeted_utility": budgeted.utility,
        "budgeted_cost": budgeted_cost,
        "allocation_units": allocation_units,
        "allocation_utility": allocation.utility,
        "allocation_budget_used": allocation_units,
        "selection_seconds": selection_seconds,
        "exact_seconds": exact_seconds,
        "budgeted_seconds": budgeted_seconds,
        "allocation_seconds": allocation_seconds,
        "scenario_seconds": scenario_seconds,
        "scenario_total_utility": (
            scenario.total_utility if scenario is not None else None
        ),
    }

    _write_summary(output_dir / "resumen.csv", summary)
    _write_times(output_dir / "tiempo.csv", instance, summary)
    _write_selection_trace(output_dir / "seleccion_traza.csv", selection_steps)
    _write_marginal_trace(output_dir / "ganancias_marginales.csv",
                          selection_steps)
    _write_allocation_trace(output_dir / "reparto_traza.csv",
                            allocation_steps, selection.selected)
    if scenario is not None:
        _write_scenario(output_dir / "escenario.csv", scenario)

    checks = _verify(
        instance, selection, selection_steps, exact, ratio, budgeted,
        budgeted_cost, allocation, allocation_steps, selected_marginals,
        selected_coverage, scenario,
    )
    verified = all(passed for _, passed, _ in checks)
    verification = _write_verification(
        output_dir / "verificacion.txt", input_path, instance, summary, checks,
        verified,
    )
    _write_verification_csv(output_dir / "verificacion.csv", checks)
    return CaseRunResult(output_dir, verified, summary, verification)


def _timed(call: Callable[[], Any]) -> tuple[float, Any]:
    start = time.perf_counter()
    result = call()
    return time.perf_counter() - start, result


def _write_summary(path: Path, summary: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary))
        writer.writeheader()
        writer.writerow({key: _csv_value(value) for key, value in summary.items()})


def _write_times(path: Path, instance: CaseInstance,
                 summary: dict[str, Any]) -> None:
    rows = [
        {
            "input": instance.name,
            "algorithm": "selection_greedy",
            "n": instance.node_count,
            "k": instance.k,
            "budget": instance.budget,
            "seconds": summary["selection_seconds"],
            "utility": summary["greedy_utility"],
        },
        {
            "input": instance.name,
            "algorithm": "selection_budgeted",
            "n": instance.node_count,
            "k": instance.k,
            "budget": instance.cost_budget,
            "seconds": summary["budgeted_seconds"],
            "utility": summary["budgeted_utility"],
        },
        {
            "input": instance.name,
            "algorithm": "allocation",
            "n": instance.node_count,
            "k": instance.k,
            "budget": instance.budget,
            "seconds": summary["allocation_seconds"],
            "utility": summary["allocation_utility"],
        },
    ]
    if summary["exact_seconds"] is not None:
        rows.append({
            "input": instance.name,
            "algorithm": "selection_exact",
            "n": instance.node_count,
            "k": instance.k,
            "budget": instance.budget,
            "seconds": summary["exact_seconds"],
            "utility": summary["exact_utility"],
        })
    if summary["scenario_seconds"] is not None:
        rows.append({
            "input": instance.name,
            "algorithm": "scenario",
            "n": instance.node_count,
            "k": instance.k,
            "budget": instance.budget,
            "seconds": summary["scenario_seconds"],
            "utility": summary["scenario_total_utility"],
        })
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _write_selection_trace(path: Path, steps: tuple[SelectionStep, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "step", "selected_node", "marginal_gain",
                "cumulative_utility", "selected_nodes",
            ],
        )
        writer.writeheader()
        for step in steps:
            writer.writerow({
                "step": step.step,
                "selected_node": step.selected_node,
                "marginal_gain": step.marginal_gain,
                "cumulative_utility": step.cumulative_utility,
                "selected_nodes": " ".join(map(str, step.selected)),
            })


def _write_marginal_trace(path: Path,
                          steps: tuple[SelectionStep, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["step", "candidate_node", "marginal_gain", "chosen"],
        )
        writer.writeheader()
        for step in steps:
            for node, gain in step.candidate_gains:
                writer.writerow({
                    "step": step.step,
                    "candidate_node": node,
                    "marginal_gain": gain,
                    "chosen": int(node == step.selected_node),
                })


def _write_allocation_trace(path: Path, steps: tuple[AllocationStep, ...],
                            selected_nodes: tuple[int, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "step", "node", "unit", "marginal_gain",
                "cumulative_utility", "remaining_budget",
            ],
        )
        writer.writeheader()
        for step in steps:
            node = (selected_nodes[step.node]
                    if 0 <= step.node < len(selected_nodes) else step.node)
            writer.writerow({
                "step": step.step,
                "node": node,
                "unit": step.unit,
                "marginal_gain": step.marginal_gain,
                "cumulative_utility": step.cumulative_utility,
                "remaining_budget": step.remaining_budget,
            })


def _write_scenario(path: Path, scenario: ScenarioResult) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "round", "selected_nodes", "amounts",
                "selection_utility", "allocation_utility",
            ],
        )
        writer.writeheader()
        for item in scenario.rounds:
            writer.writerow({
                "round": item.round_index + 1,
                "selected_nodes": " ".join(map(str, item.selected)),
                "amounts": " ".join(map(str, item.amounts)),
                "selection_utility": item.selection_utility,
                "allocation_utility": item.allocation_utility,
            })


def _verify(
    instance: CaseInstance,
    selection: Any,
    selection_steps: tuple[SelectionStep, ...],
    exact: Any,
    ratio: float,
    budgeted: Any,
    budgeted_cost: float,
    allocation: Any,
    allocation_steps: tuple[AllocationStep, ...],
    selected_marginals: list[tuple[float, ...]],
    selected_coverage: set[int],
    scenario: ScenarioResult | None,
) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append((name, bool(passed), detail))

    add("n = 15", instance.node_count == CASO_NODE_COUNT,
        f"n={instance.node_count}")
    add("0 <= k <= n", 0 <= instance.k <= instance.node_count,
        f"k={instance.k}")
    add("cardinalidad de la selección", len(selection.selected) <= instance.k,
        f"|S|={len(selection.selected)} <= k={instance.k}")
    add("cobertura recalculada", len(selected_coverage) == selection.utility,
        f"unión={len(selected_coverage)} utilidad={selection.utility}")
    add("presupuesto del reparto", sum(allocation.amounts) <= instance.budget,
        f"unidades={sum(allocation.amounts)} <= B={instance.budget}")
    caps_ok = all(
        amount <= len(selected_marginals[index])
        for index, amount in enumerate(allocation.amounts)
    )
    add("topes por nodo", caps_ok, "cada cantidad respeta su número de unidades")
    recomputed_allocation = utility_from_marginals(
        selected_marginals, allocation.amounts
    )
    add("utilidad del reparto recalculada",
        math.isclose(recomputed_allocation, allocation.utility, abs_tol=1e-9),
        f"recalculada={recomputed_allocation} reportada={allocation.utility}")
    add("longitud de la traza de selección",
        len(selection_steps) == len(selection.selected),
        f"pasos={len(selection_steps)} seleccionados={len(selection.selected)}")
    selection_trace_utility = sum(step.marginal_gain for step in selection_steps)
    add("suma de marginales de selección",
        math.isclose(selection_trace_utility, selection.utility, abs_tol=1e-9),
        f"traza={selection_trace_utility} utilidad={selection.utility}")
    add("longitud de la traza de reparto",
        len(allocation_steps) == sum(allocation.amounts),
        f"pasos={len(allocation_steps)} unidades={sum(allocation.amounts)}")
    allocation_trace_utility = sum(step.marginal_gain for step in allocation_steps)
    add("suma de marginales de reparto",
        math.isclose(allocation_trace_utility, allocation.utility, abs_tol=1e-9),
        f"traza={allocation_trace_utility} utilidad={allocation.utility}")
    add("presupuesto con costos", budgeted_cost <= instance.cost_budget + 1e-9,
        f"costo={budgeted_cost} <= C={instance.cost_budget}")
    if exact is not None:
        add("greedy no supera al exacto",
            selection.utility <= exact.utility + 1e-9,
            f"greedy={selection.utility} exacto={exact.utility}")
        add("cota 1 - 1/e", ratio >= SELECTION_BOUND - 1e-9,
            f"razón={ratio:.6f} >= {SELECTION_BOUND:.6f}")
    else:
        add("cota 1 - 1/e", True, "omitida: el exacto excede el límite")
    if scenario is not None:
        round_total = sum(
            item.selection_utility + item.allocation_utility
            for item in scenario.rounds
        )
        add("utilidad del escenario",
            math.isclose(round_total, scenario.total_utility, abs_tol=1e-9),
            f"suma={round_total} total={scenario.total_utility}")
        add("factibilidad del escenario",
            all(len(item.selected) <= instance.k
                and sum(item.amounts) <= instance.budget
                for item in scenario.rounds),
            "cada ronda respeta k y el presupuesto")
    else:
        add("escenario", True, "omitido: rounds=0")
    numeric_values = [
        selection.utility, allocation.utility, budgeted.utility, ratio,
        budgeted_cost,
    ]
    add("valores finitos",
        all(math.isfinite(value) for value in numeric_values),
        "utilidades, razón y costo finitos")
    return checks


def _write_verification(
    path: Path,
    input_path: Path,
    instance: CaseInstance,
    summary: dict[str, Any],
    checks: list[tuple[str, bool, str]],
    verified: bool,
) -> tuple[str, ...]:
    lines = [
        "Verificación del caso docente",
        f"Archivo: {Path(input_path)}",
        f"Entrada: {instance.name}",
        f"N: {instance.node_count}",
        f"k: {instance.k}",
        f"B: {instance.budget}",
        f"Presupuesto con costos: {instance.cost_budget}",
        f"Rondas: {instance.rounds}",
        f"Semilla: {instance.seed}",
        "",
        "Chequeos:",
    ]
    for name, passed, detail in checks:
        lines.append(f"[{'OK' if passed else 'FALLA'}] {name}: {detail}")
    lines.extend([
        "",
        f"Selección: {summary['selected_nodes'] or '(vacía)'}",
        f"Utilidad de selección: {summary['greedy_utility']}",
        f"Utilidad exacta: {summary['exact_utility']}",
        f"Razón de aproximación: {summary['approximation_ratio']}",
        f"Selección con costos: {summary['budgeted_selected'] or '(vacía)'}",
        f"Utilidad con costos: {summary['budgeted_utility']}",
        f"Unidades repartidas: {summary['allocation_units']}",
        f"Utilidad del reparto: {summary['allocation_utility']}",
        f"Tiempo de selección: {summary['selection_seconds']:.9f} s",
        f"Tiempo de reparto: {summary['allocation_seconds']:.9f} s",
        f"RESULTADO: {'OK' if verified else 'FALLÓ'}",
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return tuple(lines)


def _write_verification_csv(path: Path,
                            checks: list[tuple[str, bool, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["check", "passed", "detail"]
        )
        writer.writeheader()
        for name, passed, detail in checks:
            writer.writerow({
                "check": name,
                "passed": int(passed),
                "detail": detail,
            })


def _csv_value(value: Any) -> Any:
    return "" if value is None else value
