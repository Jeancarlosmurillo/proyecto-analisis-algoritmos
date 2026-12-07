"""Variantes G2: costos, rondas con fallos/acarreo y grafo (aditivo/competencia)."""

from dataclasses import dataclass
import math
import random
from typing import Sequence

from .allocation import greedy_allocate
from .selection import (SelectionResult, SetUtility, greedy_select,
                        maximum_coverage_utility)


@dataclass(frozen=True)
class RoundResult:
    rounds: tuple[SelectionResult, ...]
    total_utility: float


def select_over_rounds(node_count: int, k: int, rounds: int,
                       utility: SetUtility, failure_probability: float,
                       seed: int = 0) -> RoundResult:
    """Selecciona en cada ronda, retirando nodos que fallan entre rondas."""
    if (not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 0
            or not math.isfinite(failure_probability)
            or not 0 <= failure_probability <= 1):
        raise ValueError("rondas y probabilidad de fallo no son válidas")
    rng = random.Random(seed)
    active = set(range(node_count))
    results: list[SelectionResult] = []
    for _ in range(rounds):
        available = sorted(active)
        local_utility = lambda chosen, available=available: utility(
            frozenset(available[index] for index in chosen)
        )
        local = greedy_select(len(available), min(k, len(available)),
                              local_utility)
        selected = tuple(available[index] for index in local.selected)
        result = SelectionResult(selected, utility(frozenset(selected)))
        results.append(result)
        active.difference_update(
            node for node in tuple(active) if rng.random() < failure_probability
        )
    return RoundResult(tuple(results), sum(item.utility for item in results))


def neighborhood_utility(base_utility: SetUtility,
                         neighbors: Sequence[set[int]],
                         influence: float) -> SetUtility:
    """Añade una influencia aditiva por vecinos de los seleccionados."""
    if (len(neighbors) == 0 or any(
            node < 0 or node >= len(neighbors)
            for adjacency in neighbors for node in adjacency
    ) or not math.isfinite(influence) or influence < 0):
        raise ValueError("vecindario e influencia no son válidos")

    def utility(selected: frozenset[int]) -> float:
        value = base_utility(selected)
        affected = {neighbor for node in selected for neighbor in neighbors[node]}
        return value + influence * len(affected)
    return utility


def neighborhood_marginals(marginals: Sequence[Sequence[float]],
                           neighbors: Sequence[set[int]],
                           influence: float) -> list[tuple[float, ...]]:
    """Marginales efectivas por vecindad/grafo aditivo (conserva concavidad)."""
    if len(marginals) != len(neighbors):
        raise ValueError("marginals y neighbors deben tener el mismo tamaño")
    if not math.isfinite(influence) or influence < 0:
        raise ValueError("influence debe ser finita y no negativa")
    for adjacency in neighbors:
        for node in adjacency:
            if node < 0 or node >= len(marginals):
                raise ValueError("índice de vecindario fuera de rango")
    return [
        tuple(value + influence * len(neighbors[node]) for value in row)
        for node, row in enumerate(marginals)
    ]


@dataclass(frozen=True)
class ScenarioRound:
    round_index: int
    selected: tuple[int, ...]
    amounts: tuple[int, ...]
    selection_utility: float
    allocation_utility: float


@dataclass(frozen=True)
class ScenarioResult:
    rounds: tuple[ScenarioRound, ...]
    total_utility: float


def run_scenario(node_count: int, k: int, rounds: int,
                 coverage: Sequence[set[int]],
                 marginals: Sequence[Sequence[float]],
                 round_budget: int, failure_probability: float,
                 seed: int = 0) -> ScenarioResult:
    """Integra selección y reparto en T rondas con fallos entre rondas."""
    if (not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 0
            or not isinstance(round_budget, int)
            or isinstance(round_budget, bool) or round_budget < 0):
        raise ValueError("rondas y presupuesto por ronda no son válidos")
    if (not math.isfinite(failure_probability)
            or not 0 <= failure_probability <= 1):
        raise ValueError("la probabilidad de fallo no es válida")
    if node_count < 0 or not 0 <= k <= node_count:
        raise ValueError("se requiere 0 <= k <= node_count")
    if len(coverage) != node_count or len(marginals) != node_count:
        raise ValueError("coverage y marginals deben tener una entrada por nodo")
    rng = random.Random(seed)
    active = set(range(node_count))
    results: list[ScenarioRound] = []
    for round_index in range(rounds):
        available = sorted(active)
        selected: tuple[int, ...] = ()
        amounts: tuple[int, ...] = ()
        selection_utility = 0.0
        allocation_utility = 0.0
        if available and k > 0:
            local_utility = maximum_coverage_utility(
                [coverage[node] for node in available]
            )
            local = greedy_select(len(available), min(k, len(available)),
                                  local_utility)
            selected = tuple(available[index] for index in local.selected)
            selection_utility = local.utility
            allocation = greedy_allocate(
                [marginals[node] for node in selected], round_budget
            )
            amounts = allocation.amounts
            allocation_utility = allocation.utility
        results.append(ScenarioRound(
            round_index, selected, amounts, selection_utility,
            allocation_utility,
        ))
        active.difference_update(
            node for node in tuple(active) if rng.random() < failure_probability
        )
    total = sum(item.selection_utility + item.allocation_utility
                for item in results)
    return ScenarioResult(tuple(results), total)


def compare_round_strategies(node_count: int, k: int, rounds: int,
                             coverage: Sequence[set[int]],
                             marginals: Sequence[Sequence[float]],
                             total_budget: int, failure_probability: float,
                             seed: int = 0) -> dict:
    """Compara gasto uniforme y concentrado al inicio, con acarreo.

    Uniforme: ``floor(B/T)`` y el residuo se reparte a las primeras rondas.
    Concentrado: presupuesto proporcional a ``T-t+1`` (t desde 1).
    El presupuesto no gastado en una ronda pasa a la siguiente.
    """
    if (not isinstance(rounds, int) or isinstance(rounds, bool) or rounds <= 0
            or not isinstance(total_budget, int)
            or isinstance(total_budget, bool) or total_budget < 0):
        raise ValueError("rondas y presupuesto total no son válidos")
    if (not math.isfinite(failure_probability)
            or not 0 <= failure_probability <= 1):
        raise ValueError("la probabilidad de fallo no es válida")
    if node_count < 0 or not 0 <= k <= node_count:
        raise ValueError("se requiere 0 <= k <= node_count")
    if len(coverage) != node_count or len(marginals) != node_count:
        raise ValueError("coverage y marginals deben tener una entrada por nodo")

    def planned(strategy: str) -> list[int]:
        if strategy == "uniform":
            base_budget = total_budget // rounds
            extra = total_budget - base_budget * rounds
            return [base_budget + (1 if index < extra else 0)
                    for index in range(rounds)]
        weights = [rounds - index for index in range(rounds)]
        total_weight = sum(weights)
        raw = [total_budget * weight / total_weight for weight in weights]
        amounts = [int(math.floor(value)) for value in raw]
        remainder = total_budget - sum(amounts)
        order = sorted(range(rounds),
                       key=lambda i: (-(raw[i] - amounts[i]), i))
        for index in order[:remainder]:
            amounts[index] += 1
        return amounts

    def run(strategy: str) -> dict:
        rng = random.Random(seed)
        active = set(range(node_count))
        carry = 0
        rows = []
        total = 0.0
        for round_index, planned_budget in enumerate(planned(strategy)):
            available_budget = planned_budget + carry
            available = sorted(active)
            selected: tuple[int, ...] = ()
            amounts: tuple[int, ...] = ()
            selection_utility = 0.0
            allocation_utility = 0.0
            if available and k > 0 and available_budget > 0:
                local_utility = maximum_coverage_utility(
                    [coverage[node] for node in available]
                )
                local = greedy_select(len(available), min(k, len(available)),
                                      local_utility)
                selected = tuple(available[index] for index in local.selected)
                selection_utility = local.utility
                allocation = greedy_allocate(
                    [marginals[node] for node in selected], available_budget
                )
                amounts = allocation.amounts
                allocation_utility = allocation.utility
            spent = sum(amounts)
            carry = available_budget - spent
            total += selection_utility + allocation_utility
            rows.append({
                "strategy": strategy,
                "round": round_index + 1,
                "planned_budget": planned_budget,
                "available_budget": available_budget,
                "spent_budget": spent,
                "carry_to_next": carry,
                "selected_nodes": " ".join(map(str, selected)),
                "amounts": " ".join(map(str, amounts)),
                "selection_utility": selection_utility,
                "allocation_utility": allocation_utility,
                "round_utility": selection_utility + allocation_utility,
            })
            active.difference_update(
                node for node in tuple(active)
                if rng.random() < failure_probability
            )
        return {"strategy": strategy, "total_utility": total, "rows": rows,
                "unspent_budget": carry}

    return {"uniform": run("uniform"), "concentrated": run("concentrated")}


def round_strategy_trace(result: dict) -> list[dict]:
    trace = []
    for row in result["rows"]:
        nodes = ([int(x) for x in row["selected_nodes"].split()]
                 if row["selected_nodes"] else [])
        amounts = ([int(x) for x in row["amounts"].split()]
                   if row["amounts"] else [])
        if nodes:
            for node, amount in zip(nodes, amounts):
                trace.append({
                    "strategy": row["strategy"], "round": row["round"],
                    "node": node, "amount": amount,
                    "planned_budget": row["planned_budget"],
                    "available_budget": row["available_budget"],
                    "spent_budget": row["spent_budget"],
                    "carry_to_next": row["carry_to_next"],
                })
        else:
            trace.append({
                "strategy": row["strategy"], "round": row["round"],
                "node": "", "amount": 0,
                "planned_budget": row["planned_budget"],
                "available_budget": row["available_budget"],
                "spent_budget": row["spent_budget"],
                "carry_to_next": row["carry_to_next"],
            })
    return trace


def additive_neighbor_marginals(base_marginals: Sequence[Sequence[float]],
                                adjacency: Sequence[Sequence[int]],
                                influence: float) -> list[tuple[float, ...]]:
    """Marginales efectivas para utilidad aditiva sobre un grafo."""
    if len(base_marginals) != len(adjacency):
        raise ValueError("marginals y adjacency deben tener el mismo tamaño")
    if not math.isfinite(influence) or influence < 0:
        raise ValueError("influence debe ser finita y no negativa")
    for node, neighbors in enumerate(adjacency):
        seen: set[int] = set()
        for neighbor in neighbors:
            if (neighbor < 0 or neighbor >= len(adjacency)
                    or neighbor == node or neighbor in seen):
                raise ValueError("adyacencia inválida")
            seen.add(neighbor)
    adjusted = []
    for node, row in enumerate(base_marginals):
        bonus = influence * len(adjacency[node])
        adjusted.append(tuple(value + bonus for value in row))
    return adjusted


def competitive_total_utility(base_utilities: Sequence[Sequence[float]],
                              amounts: Sequence[int], gamma: float,
                              edges: Sequence[tuple[int, int]] = ()) -> float:
    """Utilidad con competencia.

    ``base_utilities[i][x]`` es la utilidad base del nodo i al asignarle x
    unidades. Penalización por interacción: ``gamma * 4 * x_i * x_j`` por
    cada arista (i, j).
    """
    if len(base_utilities) != len(amounts):
        raise ValueError("amounts debe tener una entrada por nodo")
    if not math.isfinite(gamma) or gamma < 0:
        raise ValueError("gamma debe ser finita y no negativa")
    total = 0.0
    for row, amount in zip(base_utilities, amounts):
        if (not isinstance(amount, int) or isinstance(amount, bool)
                or amount < 0 or amount >= len(row)):
            raise ValueError("cantidad asignada fuera del rango")
        total += float(row[amount])
    n = len(amounts)
    for edge in edges:
        u, v = edge
        if u < 0 or v < 0 or u >= n or v >= n or u == v:
            raise ValueError("arista inválida")
        total -= gamma * 4 * amounts[u] * amounts[v]
    return float(total)


def competitive_greedy(base_utilities: Sequence[Sequence[float]],
                       edges: Sequence[tuple[int, int]], budget: int,
                       gamma: float, rule: int = 1) -> dict:
    """Asigna unidades bajo competencia aplicando una de las tres reglas G2.

    Regla 1: parte del voraz marginal y acepta transferencias de una unidad
    entre vecinos únicamente cuando aumentan estrictamente la utilidad total.
    Regla 2: búsqueda en haz de anchura dos; conserva las dos mejores
    asignaciones parciales después de cada unidad y devuelve la mejor final.
    Regla 3: divide los nodos en dos mitades contiguas, ejecuta el voraz en
    cada mitad con el presupuesto completo y devuelve la mejor asignación.
    """
    n = len(base_utilities)
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        raise ValueError("budget debe ser un entero no negativo")
    if not isinstance(rule, int) or isinstance(rule, bool) or rule not in (1, 2, 3):
        raise ValueError("rule debe ser 1, 2 o 3")
    if any(not row for row in base_utilities):
        raise ValueError("cada nodo debe tener una tabla de utilidad no vacía")

    amounts_zero = [0] * n
    initial_utility = competitive_total_utility(
        base_utilities, amounts_zero, gamma, edges
    )

    neighbors = [set() for _ in range(n)]
    for u, v in edges:
        neighbors[u].add(v)
        neighbors[v].add(u)

    def score(amounts: Sequence[int]) -> float:
        return competitive_total_utility(base_utilities, amounts, gamma, edges)

    def greedy_for_nodes(allowed_nodes: Sequence[int]) -> dict:
        amounts = [0] * n
        utility = initial_utility
        trace = []
        for step in range(1, budget + 1):
            best_node = None
            best_gain = 0.0
            best_amounts = None
            best_utility = utility
            for node in allowed_nodes:
                if amounts[node] + 1 >= len(base_utilities[node]):
                    continue
                candidate = list(amounts)
                candidate[node] += 1
                candidate_utility = score(candidate)
                gain = candidate_utility - utility
                if (gain > best_gain + 1e-12
                        or (gain > 1e-12
                            and abs(gain - best_gain) <= 1e-12
                            and (best_node is None or node < best_node))):
                    best_node = node
                    best_gain = gain
                    best_amounts = candidate
                    best_utility = candidate_utility
            if best_node is None:
                break
            amounts = best_amounts
            utility = best_utility
            trace.append({
                "step": step,
                "node": best_node,
                "gain": best_gain,
                "amounts": " ".join(map(str, amounts)),
                "utility": utility,
            })
        return {"amounts": tuple(amounts), "utility": utility, "trace": trace}

    if rule == 1:
        # La primera fase conserva el voraz marginal original.
        result = greedy_for_nodes(tuple(range(n)))
        amounts = list(result["amounts"])
        utility = result["utility"]
        trace = list(result["trace"])

        # Búsqueda local: mover una unidad desde un nodo hacia un vecino.
        # Solo se acepta el mejor movimiento que mejore estrictamente F(x).
        while True:
            best_move = None
            best_utility = utility
            for source in range(n):
                if amounts[source] <= 0:
                    continue
                for target in sorted(neighbors[source]):
                    if amounts[target] + 1 >= len(base_utilities[target]):
                        continue
                    candidate = list(amounts)
                    candidate[source] -= 1
                    candidate[target] += 1
                    candidate_utility = score(candidate)
                    if candidate_utility > best_utility + 1e-12:
                        best_move = (source, target, candidate)
                        best_utility = candidate_utility
                    elif (best_move is not None
                          and abs(candidate_utility - best_utility) <= 1e-12
                          and (source, target) < best_move[:2]):
                        best_move = (source, target, candidate)
            if best_move is None:
                break
            source, target, amounts = best_move
            previous_utility = utility
            utility = best_utility
            trace.append({
                "step": len(trace) + 1,
                "node": target,
                "gain": utility - previous_utility,
                "amounts": " ".join(map(str, amounts)),
                "utility": utility,
            })
        return {
            "amounts": tuple(amounts),
            "utility": utility,
            "trace": trace,
            "rule": rule,
        }

    if rule == 2:
        # Cada alternativa parcial calcula las ganancias de sus nodos factibles.
        # Se ramifica por los dos nodos con mayor ganancia marginal, incluso
        # si una de ellas es negativa: las dos asignaciones se comparan por
        # utilidad total al completar el presupuesto.
        beam = [(tuple(amounts_zero), initial_utility, [])]
        for step in range(1, budget + 1):
            expanded = {}
            for state_amounts, state_utility, state_trace in beam:
                candidates = []
                for node in range(n):
                    if state_amounts[node] + 1 >= len(base_utilities[node]):
                        continue
                    candidate = list(state_amounts)
                    candidate[node] += 1
                    candidate_utility = score(candidate)
                    gain = candidate_utility - state_utility
                    candidates.append((
                        -gain, node, tuple(candidate), candidate_utility, gain
                    ))

                # Como máximo dos decisiones por estado: mayor ganancia,
                # desempate determinista por índice de nodo.
                candidates.sort(key=lambda item: (item[0], item[1]))
                for _, node, candidate_key, candidate_utility, gain in candidates[:2]:
                    candidate_trace = state_trace + [{
                        "step": step,
                        "node": node,
                        "gain": gain,
                        "amounts": " ".join(map(str, candidate_key)),
                        "utility": candidate_utility,
                    }]
                    previous = expanded.get(candidate_key)
                    if (previous is None
                            or candidate_utility > previous[1] + 1e-12):
                        expanded[candidate_key] = (
                            candidate_key, candidate_utility, candidate_trace
                        )
            if not expanded:
                break
            beam = sorted(
                expanded.values(),
                key=lambda item: (-item[1], item[0]),
            )[:2]

        best = sorted(beam, key=lambda item: (-item[1], item[0]))[0]
        return {
            "amounts": best[0],
            "utility": best[1],
            "trace": best[2],
            "rule": rule,
            "beam_width": 2,
        }

    # Regla 3: dos mitades contiguas, ambas con el presupuesto completo.
    middle = (n + 1) // 2
    partitions = (tuple(range(middle)), tuple(range(middle, n)))
    candidates = [
        greedy_for_nodes(partition) for partition in partitions
    ]
    best_index = max(
        range(2),
        key=lambda index: (candidates[index]["utility"], -index),
    )
    best = candidates[best_index]
    return {
        "amounts": best["amounts"],
        "utility": best["utility"],
        "trace": best["trace"],
        "rule": rule,
        "partition": partitions,
        "selected_partition": best_index,
    }



def competitive_total_gain_greedy(
    base_utilities: Sequence[Sequence[float]],
    edges: Sequence[tuple[int, int]], budget: int, gamma: float,
) -> dict:
    """Algoritmo de referencia por utilidad total concentrando el presupuesto.

    Evalúa, para cada nodo, la utilidad total de asignarle de una vez tantas
    unidades como permita el presupuesto (y su capacidad), y elige el mejor.
    Se incluye para contrastarlo con el voraz por ganancia marginal en la
    variante de competencia; no tiene garantía general de optimalidad.
    """
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        raise ValueError("budget debe ser un entero no negativo")
    candidates = []
    for node, row in enumerate(base_utilities):
        if not row:
            raise ValueError("cada nodo debe tener una tabla de utilidad")
        amount = min(budget, len(row) - 1)
        amounts = tuple(amount if i == node else 0
                        for i in range(len(base_utilities)))
        value = competitive_total_utility(base_utilities, amounts, gamma, edges)
        candidates.append({"node": node, "amounts": amounts, "utility": value})
    if not candidates:
        return {"amounts": (), "utility": 0.0, "chosen": "none", "candidates": []}
    best = max(candidates, key=lambda item: (item["utility"], -item["node"]))
    return {"amounts": best["amounts"], "utility": best["utility"],
            "chosen": best["node"], "candidates": candidates}


def competitive_bruteforce(base_utilities: Sequence[Sequence[float]],
                           edges: Sequence[tuple[int, int]], budget: int,
                           gamma: float) -> dict:
    """Óptimo por enumeración para controles pequeños."""
    n = len(base_utilities)
    best_amounts: tuple[int, ...] = tuple(0 for _ in range(n))
    best_utility = float("-inf")

    def rec(index: int, remaining: int, current: list[int]) -> None:
        nonlocal best_amounts, best_utility
        if index == n:
            utility = competitive_total_utility(base_utilities, current,
                                                gamma, edges)
            if utility > best_utility:
                best_amounts = tuple(current)
                best_utility = utility
            return
        cap = min(remaining, len(base_utilities[index]) - 1)
        for amount in range(cap + 1):
            current.append(amount)
            rec(index + 1, remaining - amount, current)
            current.pop()

    rec(0, budget, [])
    return {"amounts": best_amounts, "utility": best_utility}


def competitive_heuristic1(base_utilities: Sequence[Sequence[float]],
                           edges: Sequence[tuple[int, int]], budget: int,
                           gamma: float) -> dict:
    """Heurística 1: mejor entre greedy miope y concentración por nodo.

    Evalúa el greedy miope y la asignación que concentra todo el presupuesto
    factible en un único nodo; devuelve la mejor. Esto corrige el sesgo miope
    del greedy en presencia de competencia.
    """
    greedy = competitive_greedy(base_utilities, edges, budget, gamma)
    candidates = [{"name": "greedy_miope", "amounts": greedy["amounts"],
                   "utility": greedy["utility"]}]
    for node in range(len(base_utilities)):
        amount = min(budget, len(base_utilities[node]) - 1)
        amounts = tuple(amount if i == node else 0
                        for i in range(len(base_utilities)))
        candidates.append({
            "name": f"concentrar_nodo_{node}",
            "amounts": amounts,
            "utility": competitive_total_utility(base_utilities, amounts,
                                                 gamma, edges),
        })
    best = max(candidates, key=lambda item: item["utility"])
    return {"amounts": best["amounts"], "utility": best["utility"],
            "chosen": best["name"], "greedy": greedy, "candidates": candidates}
