"""Selección exacta y aproximada de participantes."""

from dataclasses import dataclass
from itertools import combinations
import math
from typing import Callable, Sequence

SetUtility = Callable[[frozenset[int]], float]

#: Cota del greedy modificado para cobertura con presupuesto
#: (Khuller, Moss y Naor, 1999): 1/2 * (1 - 1/e) ≈ 0.316.
BUDGETED_GREEDY_GUARANTEE = 0.5 * (1.0 - 1.0 / math.e)


@dataclass(frozen=True)
class SelectionResult:
    selected: tuple[int, ...]
    utility: float


@dataclass(frozen=True)
class SelectionStep:
    step: int
    selected_node: int
    marginal_gain: float
    cumulative_utility: float
    selected: tuple[int, ...]
    candidate_gains: tuple[tuple[int, float], ...]


def _validate_nodes(node_count: int, k: int) -> None:
    if node_count < 0 or not 0 <= k <= node_count:
        raise ValueError("se requiere 0 <= k <= node_count")


def brute_force_select(node_count: int, k: int,
                       utility: SetUtility) -> SelectionResult:
    """Encuentra el óptimo enumerando todos los subconjuntos de tamaño k."""
    _validate_nodes(node_count, k)
    best = SelectionResult((), float("-inf"))
    for candidate in combinations(range(node_count), k):
        value = utility(frozenset(candidate))
        if value > best.utility:
            best = SelectionResult(candidate, value)
    return best


def greedy_select(node_count: int, k: int, utility: SetUtility,
                  trace: list[SelectionStep] | None = None) -> SelectionResult:
    """Greedy por ganancia marginal; O(N*k) evaluaciones de la función."""
    _validate_nodes(node_count, k)
    selected: set[int] = set()
    current = utility(frozenset())
    step = 0
    for _ in range(k):
        best_node: int | None = None
        best_value = float("-inf")
        candidate_gains = [] if trace is not None else None
        for node in range(node_count):
            if node in selected:
                continue
            value = utility(frozenset(selected | {node}))
            gain = value - current
            if candidate_gains is not None:
                candidate_gains.append((node, gain))
            if gain > best_value:
                best_node, best_value = node, gain
        if best_node is None:
            break
        selected.add(best_node)
        current += best_value
        step += 1
        if trace is not None:
            trace.append(SelectionStep(
                step=step,
                selected_node=best_node,
                marginal_gain=best_value,
                cumulative_utility=current,
                selected=tuple(sorted(selected)),
                candidate_gains=tuple(candidate_gains or ()),
            ))
    return SelectionResult(tuple(sorted(selected)), current)


def greedy_select_traced(
    node_count: int, k: int, utility: SetUtility
) -> tuple[SelectionResult, tuple[SelectionStep, ...]]:
    """Ejecuta ``greedy_select`` y devuelve también su traza paso a paso."""
    trace: list[SelectionStep] = []
    result = greedy_select(node_count, k, utility, trace=trace)
    return result, tuple(trace)


def maximum_coverage_utility(coverage: Sequence[set[int]]) -> SetUtility:
    """Construye la función submodular |unión de coberturas|."""
    def utility(selected: frozenset[int]) -> float:
        covered: set[int] = set()
        for node in selected:
            covered.update(coverage[node])
        return float(len(covered))
    return utility




def greedy_budgeted_select(coverage: Sequence[set[int]],
                           costs: Sequence[float],
                           budget: float) -> SelectionResult:
    """Greedy modificado para cobertura con presupuesto.

    Se elige por densidad de ganancia marginal y se compara el resultado con
    el mejor nodo individual factible. Cota: 1/2 * (1 - 1/e) (Khuller et al.).
    """
    result, _ = greedy_budgeted_select_traced(coverage, costs, budget)
    return result


def greedy_budgeted_select_traced(
    coverage: Sequence[set[int]],
    costs: Sequence[float],
    budget: float,
) -> tuple[SelectionResult, list[dict]]:
    """Versión con traza del greedy por densidad + mejor nodo individual."""
    if (len(coverage) != len(costs) or not math.isfinite(budget)
            or budget < 0):
        raise ValueError("cobertura, costos y presupuesto son incompatibles")
    if any(not math.isfinite(cost) or cost <= 0 for cost in costs):
        raise ValueError("cada costo debe ser finito y positivo")
    selected: set[int] = set()
    covered: set[int] = set()
    spent = 0.0
    trace: list[dict] = []
    step = 0
    while True:
        candidates = [
            node for node in range(len(coverage))
            if node not in selected and spent + costs[node] <= budget
        ]
        if not candidates:
            break
        node = max(
            candidates,
            key=lambda item: (len(coverage[item] - covered) / costs[item],
                              -item),
        )
        gain = len(coverage[node] - covered)
        if gain == 0:
            break
        selected.add(node)
        covered.update(coverage[node])
        spent += costs[node]
        step += 1
        trace.append({
            "step": step,
            "node": node,
            "gain": gain,
            "cost": costs[node],
            "density": gain / costs[node],
            "spent": spent,
            "covered": len(covered),
            "selected": " ".join(map(str, sorted(selected))),
            "chosen": "greedy",
        })

    greedy = SelectionResult(tuple(sorted(selected)), float(len(covered)))
    singles = [
        SelectionResult((node,), float(len(coverage[node])))
        for node in range(len(coverage)) if costs[node] <= budget
    ]
    best_single = max(singles, key=lambda result: result.utility,
                      default=SelectionResult((), 0.0))
    chosen = max([greedy, best_single], key=lambda result: result.utility)
    trace.append({
        "step": step + 1,
        "node": "" if not best_single.selected else best_single.selected[0],
        "gain": best_single.utility,
        "cost": "",
        "density": "",
        "spent": spent,
        "covered": len(covered),
        "selected": " ".join(map(str, chosen.selected)),
        "chosen": "final",
        "greedy_utility": greedy.utility,
        "best_single_utility": best_single.utility,
    })
    return chosen, trace
