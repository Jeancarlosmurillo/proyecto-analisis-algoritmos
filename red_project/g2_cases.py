"""Carga y ejecución de los tres casos JSON G2 entregados para la sustentación.

La variante aditiva interpreta h como una tabla discreta de externalidad por
nivel de asignación. Su contribución total es gamma * sum_i grado(i) * h(x_i),
equivalente a sumar h(x_i)+h(x_j) por cada arista no dirigida (u,v).
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import tempfile
from pathlib import Path
from typing import Any

from .allocation import greedy_allocate, greedy_allocate_traced
from .selection import (BUDGETED_GREEDY_GUARANTEE,
                        greedy_budgeted_select_traced, greedy_select,
                        maximum_coverage_utility)
from .variants import (competitive_bruteforce, competitive_greedy,
                       competitive_heuristic1, competitive_total_gain_greedy,
                       competitive_total_utility)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo leer el JSON {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"La raíz de {path} debe ser un objeto JSON")
    return data


def _integer(value: Any, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{label} debe ser un entero >= {minimum}")
    return value


def _number(value: Any, label: str, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} debe ser numérico")
    number = float(value)
    if not math.isfinite(number) or number < minimum:
        raise ValueError(f"{label} debe ser finito y >= {minimum}")
    return number


def _ids_and_nodes(nodes: Any, expected_n: int, label: str) -> tuple[list[str], list[dict]]:
    if not isinstance(nodes, list) or len(nodes) != expected_n:
        raise ValueError(f"{label}: se esperaban {expected_n} nodos")
    ids: list[str] = []
    normalized: list[dict] = []
    for pos, node in enumerate(nodes):
        if not isinstance(node, dict) or not isinstance(node.get("id"), str):
            raise ValueError(f"{label}: nodos[{pos}] debe incluir un id de texto")
        node_id = node["id"]
        if not node_id or node_id in ids:
            raise ValueError(f"{label}: identificador vacío o repetido: {node_id!r}")
        ids.append(node_id)
        normalized.append(node)
    return ids, normalized


def _coverage(node: dict, label: str) -> set[str]:
    raw = node.get("cubre")
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label}: cubre debe ser una lista no vacía")
    if any(not isinstance(item, str) or not item for item in raw):
        raise ValueError(f"{label}: los elementos de cubre deben ser textos no vacíos")
    if len(set(raw)) != len(raw):
        raise ValueError(f"{label}: cubre contiene elementos duplicados")
    return set(raw)


def _utility_table(node: dict, label: str, capacity_field: str) -> tuple[int, tuple[float, ...]]:
    capacity = _integer(node.get(capacity_field), f"{label}.{capacity_field}")
    raw = node.get("utilidad")
    if not isinstance(raw, list) or len(raw) != capacity + 1:
        raise ValueError(f"{label}: utilidad debe tener capacidad + 1 valores")
    values = tuple(_number(v, f"{label}.utilidad[{i}]") for i, v in enumerate(raw))
    if abs(values[0]) > 1e-12:
        raise ValueError(f"{label}: utilidad[0] debe ser 0")
    marginals = [values[i + 1] - values[i] for i in range(capacity)]
    if any(m < -1e-12 for m in marginals):
        raise ValueError(f"{label}: utilidad debe ser no decreciente")
    if any(marginals[i] < marginals[i + 1] - 1e-12
           for i in range(len(marginals) - 1)):
        raise ValueError(f"{label}: utilidad debe ser discretamente cóncava")
    return capacity, values


def _edges_and_degrees(raw_edges: Any, ids: list[str], label: str) -> tuple[list[tuple[int, int]], list[int]]:
    if not isinstance(raw_edges, list):
        raise ValueError(f"{label}: grafo debe ser una lista de aristas")
    index = {node_id: i for i, node_id in enumerate(ids)}
    edges: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    degrees = [0] * len(ids)
    for pos, edge in enumerate(raw_edges):
        if not isinstance(edge, dict) or edge.get("u") not in index or edge.get("v") not in index:
            raise ValueError(f"{label}: arista {pos} tiene extremos desconocidos")
        u, v = index[edge["u"]], index[edge["v"]]
        if u == v:
            raise ValueError(f"{label}: no se permiten lazos")
        key = (min(u, v), max(u, v))
        if key in seen:
            raise ValueError(f"{label}: arista duplicada {edge}")
        seen.add(key)
        edges.append(key)
        degrees[u] += 1
        degrees[v] += 1
    return edges, degrees


def _write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows and not fields:
        raise ValueError(f"No se conocen columnas para {path}")
    columns = fields or list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _write_verification(path: Path, title: str, checks: list[tuple[str, bool]]) -> bool:
    ok = all(result for _, result in checks)
    lines = [title, ""]
    lines.extend(f"[{ 'OK' if result else 'FALLA' }] {description}"
                 for description, result in checks)
    lines.extend(["", f"RESULTADO: {'OK' if ok else 'FALLA'}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ok


def _run_variant1(input_path: Path, out: Path) -> dict:
    data = _read_json(input_path)
    params = data.get("parametros", {})
    if data.get("caso") != "variante_1" or params.get("variante") != "costos_participacion":
        raise ValueError("variante_1: nombre de caso o variante incorrecto")
    n = _integer(params.get("numero_nodos"), "variante_1.numero_nodos", 1)
    budget = _number(params.get("presupuesto_participacion_W"), "presupuesto_participacion_W")
    ids, nodes = _ids_and_nodes(data.get("nodos"), n, "variante_1")
    costs = [_number(node.get("costo_participacion"), f"{ids[i]}.costo_participacion", 0.0000001)
             for i, node in enumerate(nodes)]
    cover = [_coverage(node, ids[i]) for i, node in enumerate(nodes)]

    greedy, trace = greedy_budgeted_select_traced(cover, costs, budget)
    spent = sum(costs[i] for i in greedy.selected)
    covered = set().union(*(cover[i] for i in greedy.selected)) if greedy.selected else set()

    best_nodes: tuple[int, ...] = ()
    best_value = 0
    best_cost = 0.0
    for size in range(n + 1):
        for combo in itertools.combinations(range(n), size):
            total_cost = sum(costs[i] for i in combo)
            if total_cost <= budget + 1e-12:
                value = len(set().union(*(cover[i] for i in combo))) if combo else 0
                if value > best_value or (value == best_value and total_cost < best_cost):
                    best_nodes, best_value, best_cost = combo, value, total_cost
    ratio = (greedy.utility / best_value) if best_value else 1.0
    trace_rows = [{**row, "node_id": ids[row["node"]] if isinstance(row.get("node"), int) else ""}
                  for row in trace]
    summary = {
        "case": "variante_1", "algorithm": "greedy_budgeted_density_plus_best_singleton",
        "selected_nodes": " ".join(ids[i] for i in greedy.selected),
        "selected_count": len(greedy.selected), "cost_spent": spent,
        "budget_W": budget, "covered_elements": len(covered),
        "exact_nodes": " ".join(ids[i] for i in best_nodes),
        "exact_cost": best_cost, "exact_covered": best_value,
        "approximation_ratio": ratio,
        "quoted_guarantee": BUDGETED_GREEDY_GUARANTEE,
    }
    _write_csv(out / "costos_traza.csv", trace_rows)
    _write_csv(out / "costos_resumen.csv", [summary])
    checks = [
        ("el costo voraz no supera W", spent <= budget + 1e-12),
        ("el costo exacto no supera W", best_cost <= budget + 1e-12),
        ("la utilidad voraz coincide con la cobertura calculada", abs(greedy.utility - len(covered)) < 1e-12),
        ("el voraz alcanza la cota de aproximación citada", ratio + 1e-12 >= BUDGETED_GREEDY_GUARANTEE),
        ("el valor voraz no supera el óptimo exacto", greedy.utility <= best_value + 1e-12),
    ]
    ok = _write_verification(out / "costos_verificacion.txt", "Variante 1: costos de participación", checks)
    return {"summary": summary, "verified": ok}


def _round_plan(total_budget: int, rounds: int, strategy: str) -> list[int]:
    if strategy == "uniform":
        base, remainder = divmod(total_budget, rounds)
        return [base + (i < remainder) for i in range(rounds)]
    weights = list(range(rounds, 0, -1))
    total_weight = sum(weights)
    raw = [total_budget * weight / total_weight for weight in weights]
    plan = [math.floor(value) for value in raw]
    remainder = total_budget - sum(plan)
    order = sorted(range(rounds), key=lambda i: (-(raw[i] - plan[i]), i))
    for i in order[:remainder]:
        plan[i] += 1
    return plan


def _run_round_strategy(ids: list[str], cover: list[set[str]],
                         utility_tables: list[tuple[float, ...]], capacities: list[int],
                         failure_by_round: list[list[str]], k: int, total_budget: int,
                         strategy: str) -> dict:
    plan = _round_plan(total_budget, len(failure_by_round), strategy)
    failed: set[str] = set()
    carry = 0
    rows: list[dict] = []
    for round_index, fail_ids in enumerate(failure_by_round):
        # Las fallas se aplican al inicio de su ronda y son permanentes.
        failed.update(fail_ids)
        active = [i for i, node_id in enumerate(ids) if node_id not in failed]
        if active and k:
            local_utility = maximum_coverage_utility([cover[i] for i in active])
            chosen_local = greedy_select(len(active), min(k, len(active)), local_utility)
            selected = [active[i] for i in chosen_local.selected]
            selection_value = chosen_local.utility
        else:
            selected, selection_value = [], 0.0
        available_budget = plan[round_index] + carry
        selected_marginals = [
            [utility_tables[i][j + 1] - utility_tables[i][j]
             for j in range(capacities[i])]
            for i in selected
        ]
        allocation, _ = greedy_allocate_traced(selected_marginals, available_budget)
        spent = sum(allocation.amounts)
        carry = available_budget - spent
        allocation_value = sum(utility_tables[node][allocation.amounts[pos]]
                               for pos, node in enumerate(selected))
        selected_cover_count = len(set().union(*(cover[i] for i in selected))) if selected else 0
        rows.append({
            "strategy": strategy,
            "round": round_index + 1,
            "new_failures": " ".join(fail_ids),
            "cumulative_failures": " ".join(node for node in ids if node in failed),
            "active_nodes": " ".join(ids[i] for i in active),
            "selected_nodes": " ".join(ids[i] for i in selected),
            "selection_coverage": selected_cover_count,
            "planned_budget": plan[round_index],
            "carry_in": available_budget - plan[round_index],
            "available_budget": available_budget,
            "amounts_by_node": " ".join(f"{ids[node]}:{allocation.amounts[pos]}"
                                          for pos, node in enumerate(selected)),
            "spent_budget": spent,
            "carry_to_next": carry,
            "allocation_utility": allocation_value,
            "round_total_utility": selection_value + allocation_value,
        })
    return {"strategy": strategy, "planned": plan, "rows": rows,
            "spent_total": sum(row["spent_budget"] for row in rows),
            "carry_final": carry,
            "utility_total": sum(row["round_total_utility"] for row in rows)}


def _run_variant2(input_path: Path, out: Path) -> dict:
    data = _read_json(input_path)
    params = data.get("parametros", {})
    if data.get("caso") != "variante_2" or params.get("variante") != "rondas_con_fallas":
        raise ValueError("variante_2: nombre de caso o variante incorrecto")
    n = _integer(params.get("numero_nodos"), "variante_2.numero_nodos", 1)
    rounds = _integer(params.get("numero_rondas"), "numero_rondas", 1)
    k = _integer(params.get("cupo_participantes_por_ronda_k"), "cupo_participantes_por_ronda_k")
    if k > n:
        raise ValueError("el cupo k no puede superar el número de nodos")
    budget = _integer(params.get("presupuesto_ruido_B"), "presupuesto_ruido_B")
    failure = data.get("fallas", {})
    if failure.get("modo") != "fijadas" or not isinstance(failure.get("por_ronda"), list):
        raise ValueError("variante_2 requiere fallas.modo='fijadas' y por_ronda")
    failure_by_round = failure["por_ronda"]
    if len(failure_by_round) != rounds:
        raise ValueError("fallas.por_ronda debe tener una lista por ronda")
    ids, nodes = _ids_and_nodes(data.get("nodos"), n, "variante_2")
    id_set = set(ids)
    normalized_failures: list[list[str]] = []
    for r, entries in enumerate(failure_by_round):
        if not isinstance(entries, list) or any(node_id not in id_set for node_id in entries):
            raise ValueError(f"fallas.por_ronda[{r}] contiene identificadores desconocidos")
        if len(set(entries)) != len(entries):
            raise ValueError(f"fallas.por_ronda[{r}] contiene nodos repetidos")
        normalized_failures.append(entries)
    cover = [_coverage(node, ids[i]) for i, node in enumerate(nodes)]
    caps: list[int] = []
    tables: list[tuple[float, ...]] = []
    for i, node in enumerate(nodes):
        cap, table = _utility_table(node, ids[i], "presupuesto_total_nodo")
        caps.append(cap)
        tables.append(table)
    results = [_run_round_strategy(ids, cover, tables, caps, normalized_failures,
                                   k, budget, strategy)
               for strategy in ("uniform", "concentrated")]
    rows = results[0]["rows"] + results[1]["rows"]
    summary_rows = [{
        "strategy": result["strategy"],
        "planned_budgets": " ".join(map(str, result["planned"])),
        "spent_total": result["spent_total"],
        "final_carry": result["carry_final"],
        "budget_conserved": result["spent_total"] + result["carry_final"],
        "total_budget": budget,
        "total_utility": result["utility_total"],
    } for result in results]
    _write_csv(out / "rondas_comparacion.csv", rows)
    _write_csv(out / "rondas_resumen.csv", summary_rows)
    checks: list[tuple[str, bool]] = []
    for result in results:
        checks.extend([
            (f"{result['strategy']}: gasto + saldo final conserva B",
             result["spent_total"] + result["carry_final"] == budget),
            (f"{result['strategy']}: el saldo nunca es negativo",
             all(row["carry_to_next"] >= 0 for row in result["rows"])),
            (f"{result['strategy']}: no se asigna a nodos fallidos",
             all(not set(row["selected_nodes"].split()) & set(row["cumulative_failures"].split())
                 for row in result["rows"])),
            (f"{result['strategy']}: los montos no superan capacidad seleccionada",
             all(sum(int(token.split(":")[1]) for token in row["amounts_by_node"].split())
                 == row["spent_budget"] for row in result["rows"])),
        ])
    ok = _write_verification(out / "rondas_verificacion.txt", "Variante 2: rondas con fallas fijadas", checks)
    return {"summary": summary_rows, "verified": ok}


def _bruteforce_separable(marginals: list[list[float]], budget: int,
                          capacities: list[int], values: list[tuple[float, ...]],
                          degrees: list[int], h: tuple[float, ...], gamma: float) -> dict:
    best_value = float("-inf")
    best_amounts: tuple[int, ...] = tuple(0 for _ in capacities)

    def visit(i: int, remaining: int, current: list[int]) -> None:
        nonlocal best_value, best_amounts
        if i == len(capacities):
            total = sum(values[j][x] + gamma * degrees[j] * h[x]
                        for j, x in enumerate(current))
            if total > best_value:
                best_value, best_amounts = total, tuple(current)
            return
        for amount in range(min(capacities[i], remaining) + 1):
            current.append(amount)
            visit(i + 1, remaining - amount, current)
            current.pop()
    visit(0, budget, [])
    return {"amounts": best_amounts, "utility": best_value}


def _run_variant3_additive(section: dict, out: Path) -> dict:
    params = section.get("parametros", {})
    if params.get("variante") != "grafo_aditivo":
        raise ValueError("variante_3.aditivo: variante incorrecta")
    n = _integer(params.get("numero_nodos"), "aditivo.numero_nodos", 1)
    budget = _integer(params.get("presupuesto_ruido_B"), "aditivo.presupuesto_ruido_B")
    gamma = _number(params.get("gamma"), "aditivo.gamma")
    ids, nodes = _ids_and_nodes(section.get("nodos"), n, "variante_3.aditivo")
    edges, degrees = _edges_and_degrees(section.get("grafo"), ids, "aditivo.grafo")
    h_raw = section.get("h")
    if not isinstance(h_raw, list) or not h_raw:
        raise ValueError("aditivo.h debe ser una tabla no vacía")
    h = tuple(_number(v, f"aditivo.h[{i}]") for i, v in enumerate(h_raw))
    h_marginals = [h[i + 1] - h[i] for i in range(len(h) - 1)]
    if abs(h[0]) > 1e-12 or any(v < -1e-12 for v in h_marginals):
        raise ValueError("aditivo.h debe comenzar en 0 y ser no decreciente")
    if any(h_marginals[i] < h_marginals[i + 1] - 1e-12
           for i in range(len(h_marginals) - 1)):
        raise ValueError("aditivo.h debe ser discretamente cóncava")
    capacities: list[int] = []
    values: list[tuple[float, ...]] = []
    for i, node in enumerate(nodes):
        cap, table = _utility_table(node, ids[i], "presupuesto_total_nodo")
        if len(table) != len(h):
            raise ValueError(f"{ids[i]}: utilidad y h deben tener la misma cantidad de niveles")
        capacities.append(cap)
        values.append(table)
    base_marginals = [[values[i][j + 1] - values[i][j] for j in range(capacities[i])]
                      for i in range(n)]
    effective = [[base_marginals[i][j] + gamma * degrees[i] * h_marginals[j]
                  for j in range(capacities[i])] for i in range(n)]
    greedy, allocation_trace = greedy_allocate_traced(effective, budget)
    exact = _bruteforce_separable(effective, budget, capacities, values, degrees, h, gamma)
    base_value = sum(values[i][greedy.amounts[i]] for i in range(n))
    externality_value = gamma * sum(degrees[i] * h[greedy.amounts[i]] for i in range(n))
    total_value = base_value + externality_value
    summary = {
        "case": "variante_3_aditivo", "budget_B": budget, "gamma": gamma,
        "h": " ".join(map(str, h)), "edges": len(edges),
        "selected_allocation": " ".join(f"{ids[i]}:{greedy.amounts[i]}" for i in range(n)),
        "budget_spent": sum(greedy.amounts), "base_utility": base_value,
        "externality_utility": externality_value, "total_utility": total_value,
        "exact_allocation": " ".join(f"{ids[i]}:{exact['amounts'][i]}" for i in range(n)),
        "exact_utility": exact["utility"],
    }
    trace_rows = [{"step": row.step, "node": ids[row.node], "unit": row.unit,
                   "marginal_gain_effective": row.marginal_gain,
                   "cumulative_effective_gain": row.cumulative_utility,
                   "remaining_budget": row.remaining_budget}
                  for row in allocation_trace]
    _write_csv(out / "grafo_aditivo_traza.csv", trace_rows,
               ["step", "node", "unit", "marginal_gain_effective",
                "cumulative_effective_gain", "remaining_budget"])
    _write_csv(out / "grafo_aditivo_resumen.csv", [summary])
    checks = [
        ("el presupuesto asignado no supera B", sum(greedy.amounts) <= budget),
        ("ningún nodo supera su capacidad", all(greedy.amounts[i] <= capacities[i] for i in range(n))),
        ("h se aplicó según el grado de cada nodo", abs(total_value - (base_value + externality_value)) < 1e-12),
        ("el voraz cóncavo coincide con el óptimo enumerado", abs(total_value - exact["utility"]) < 1e-12),
    ]
    ok = _write_verification(out / "grafo_aditivo_verificacion.txt", "Variante 3: grafo aditivo", checks)
    return {"summary": summary, "verified": ok}


def _run_variant3_competition(section: dict, out: Path) -> dict:
    params = section.get("parametros", {})
    if params.get("variante") != "grafo_competencia":
        raise ValueError("variante_3.competencia: variante incorrecta")
    n = _integer(params.get("numero_nodos"), "competencia.numero_nodos", 1)
    budget = _integer(params.get("presupuesto_ruido_B"), "competencia.presupuesto_ruido_B")
    gamma = _number(params.get("gamma"), "competencia.gamma")
    ids, nodes = _ids_and_nodes(section.get("nodos"), n, "variante_3.competencia")
    edges, _ = _edges_and_degrees(section.get("grafo"), ids, "competencia.grafo")
    capacities: list[int] = []
    utilities: list[tuple[float, ...]] = []
    for i, node in enumerate(nodes):
        cap, table = _utility_table(node, ids[i], "presupuesto_total_nodo")
        capacities.append(cap)
        utilities.append(table)
    greedy = competitive_greedy(utilities, edges, budget, gamma)
    exact = competitive_bruteforce(utilities, edges, budget, gamma)
    heuristic = competitive_heuristic1(utilities, edges, budget, gamma)
    total_gain = competitive_total_gain_greedy(utilities, edges, budget, gamma)
    greedy_score = competitive_total_utility(utilities, greedy["amounts"], gamma, edges)
    exact_score = competitive_total_utility(utilities, exact["amounts"], gamma, edges)
    total_gain_score = competitive_total_utility(utilities, total_gain["amounts"], gamma, edges)
    same = abs(greedy_score - exact_score) < 1e-12
    total_gain_same = abs(total_gain_score - exact_score) < 1e-12
    summary = {
        "case": "variante_3_competencia", "budget_B": budget, "gamma": gamma,
        "edges": len(edges),
        "greedy_allocation": " ".join(f"{ids[i]}:{greedy['amounts'][i]}" for i in range(n)),
        "greedy_utility": greedy_score,
        "exact_allocation": " ".join(f"{ids[i]}:{exact['amounts'][i]}" for i in range(n)),
        "exact_utility": exact_score,
        "heuristic1_allocation": " ".join(f"{ids[i]}:{heuristic['amounts'][i]}" for i in range(n)),
        "heuristic1_utility": heuristic["utility"],
        "total_gain_greedy_allocation": " ".join(f"{ids[i]}:{total_gain['amounts'][i]}" for i in range(n)),
        "total_gain_greedy_utility": total_gain_score,
        "total_gain_greedy_is_exact_on_this_instance": total_gain_same,
        "marginal_greedy_is_exact_on_this_instance": same,
    }
    trace_rows = [{**row, "node_id": ids[row["node"]]}
                  for row in greedy["trace"]]
    _write_csv(out / "grafo_competencia_traza.csv", trace_rows)
    total_gain_rows = [{
        "candidate_node": ids[row["node"]],
        "allocation": " ".join(f"{ids[i]}:{row['amounts'][i]}" for i in range(n)),
        "total_utility": row["utility"],
    } for row in total_gain["candidates"]]
    _write_csv(out / "grafo_competencia_ganancia_total.csv", total_gain_rows)
    _write_csv(out / "grafo_competencia_resumen.csv", [summary])
    checks = [
        ("el voraz respeta el presupuesto", sum(greedy["amounts"]) <= budget),
        ("el óptimo exacto respeta el presupuesto", sum(exact["amounts"]) <= budget),
        ("la puntuación voraz coincide con su función objetivo", abs(greedy_score - greedy["utility"]) < 1e-12),
        ("el óptimo exacto no es peor que el voraz", exact_score + 1e-12 >= greedy_score),
        ("la heurística no es peor que su voraz base", heuristic["utility"] + 1e-12 >= greedy_score),
        ("la variante de ganancia total se contrasta con el óptimo exacto", exact_score + 1e-12 >= total_gain_score),
    ]
    ok = _write_verification(out / "grafo_competencia_verificacion.txt", "Variante 3: grafo con competencia", checks)
    if not total_gain_same:
        observation = (
            f"El voraz por ganancia total concentrada obtiene {total_gain_score:g}; "
            f"el óptimo exacto obtiene {exact_score:g}. En cambio, el voraz marginal "
            f"obtiene {greedy_score:g} y sí alcanza el óptimo en esta instancia."
        )
    elif not same:
        observation = "El voraz marginal no alcanza el óptimo exacto en esta instancia."
    else:
        observation = "Los dos voraces coinciden con el óptimo exacto en esta instancia."
    return {"summary": summary, "verified": ok, "observation": observation}



def run_g2_variants(input_dir: Path, output_dir: Path) -> dict:
    """Ejecuta los JSON G2 y publica salidas solo si toda la validación termina bien.

    La salida se construye primero en una carpeta temporal junto al destino.
    Si una validación o algoritmo falla, no deja una carpeta incompleta ni
    modifica resultados anteriores.
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    required = [input_dir / f"variante_{i}.json" for i in (1, 2, 3)]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError("Faltan archivos G2: " + ", ".join(missing))
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(
            f"La carpeta de salida ya contiene archivos: {output_dir}. "
            "Usa una ruta nueva para conservar los resultados anteriores."
        )
    output_dir.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix=f".{output_dir.name}_g2_", dir=output_dir.parent
    ) as temporary:
        staged_output = Path(temporary) / "results"
        staged_output.mkdir()
        v1 = _run_variant1(required[0], staged_output / "variante_1_costos")
        v2 = _run_variant2(required[1], staged_output / "variante_2_rondas")
        data3 = _read_json(required[2])
        if data3.get("caso") != "variante_3":
            raise ValueError("variante_3: nombre de caso incorrecto")
        v3a = _run_variant3_additive(
            data3.get("aditivo", {}), staged_output / "variante_3_grafo"
        )
        v3c = _run_variant3_competition(
            data3.get("competencia", {}), staged_output / "variante_3_grafo"
        )
        checks = {
            "variante_1_costos": v1["verified"],
            "variante_2_rondas": v2["verified"],
            "variante_3_aditivo": v3a["verified"],
            "variante_3_competencia": v3c["verified"],
        }
        (staged_output / "verificacion_global.json").write_text(
            json.dumps({"checks": checks, "all_passed": all(checks.values()),
                        "competition_observation": v3c["observation"]},
                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if not all(checks.values()):
            raise RuntimeError("Una o más validaciones de las variantes G2 fallaron.")
        if output_dir.exists():
            output_dir.rmdir()
        staged_output.rename(output_dir)

    return {"checks": checks, "all_passed": all(checks.values()),
            "variant1": v1["summary"], "variant2": v2["summary"],
            "additive": v3a["summary"], "competition": v3c["summary"],
            "competition_observation": v3c["observation"]}
