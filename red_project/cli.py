"""Interfaz de ejecución para demostraciones y experimentos."""

import argparse
from pathlib import Path
import sys

from .allocation import greedy_allocate
from .controls import run_all_controls, control_costos, control_rondas, control_grafo
from .docente import run_case
from .experiments import run_experiment, run_g2_experiment_v2
from .g2_cases import run_g2_variants
from .selection import (brute_force_select, greedy_budgeted_select,
                        greedy_select, maximum_coverage_utility)
from .variants import (competitive_bruteforce, competitive_greedy,
                       competitive_heuristic1, neighborhood_marginals,
                       run_scenario)


def _demo() -> None:
    allocation = greedy_allocate(
        [[8, 6, 3], [7, 5, 1], [4, 4, 2]], budget=5
    )
    coverage = [{0, 1, 2}, {2, 3}, {1, 3, 4}, {0, 4}]
    utility = maximum_coverage_utility(coverage)
    print("Asignación:", allocation)
    print("Selección greedy:", greedy_select(4, 2, utility))
    print("Óptimo exacto:", brute_force_select(4, 2, utility))
    budgeted_coverage = [{0, 1}, {2, 3, 4}, {0, 4}]
    print("Selección con presupuesto:",
          greedy_budgeted_select(budgeted_coverage, [1, 3, 2], 3))
    adjusted = neighborhood_marginals(
        [[5, 4, 1], [4, 3, 1], [6, 2, 1], [3, 2, 1]],
        [{1}, {0}, {3}, {2}], influence=0.5,
    )
    print("Reparto con vecindad:", greedy_allocate(adjusted, 4))


def _scenario() -> None:
    coverage = [{0, 1}, {1, 2}, {2, 3}, {3, 4}, {0, 4}]
    marginals = [[9, 6, 3, 1], [8, 5, 2, 1], [7, 4, 2, 1],
                 [6, 3, 2, 1], [5, 3, 2, 1]]
    result = run_scenario(5, 2, 3, coverage, marginals, round_budget=4,
                          failure_probability=0.2, seed=7)
    for item in result.rounds:
        print(f"Ronda {item.round_index + 1}: seleccionados={item.selected} "
              f"montos={item.amounts} cobertura={item.selection_utility} "
              f"reparto={item.allocation_utility}")
    print("Utilidad total:", result.total_utility)


def _control_grafo() -> None:
    base = [[0, 6, 7], [0, 5, 9]]
    edges = [(0, 1)]
    g = competitive_greedy(base, edges, 2, 1)
    o = competitive_bruteforce(base, edges, 2, 1)
    h = competitive_heuristic1(base, edges, 2, 1)
    print(f"Voraz: {g['amounts']} utilidad={g['utility']}")
    print(f"Óptimo: {o['amounts']} utilidad={o['utility']}")
    print(f"Heurística 1: {h['amounts']} utilidad={h['utility']} ({h['chosen']})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Proyecto Red")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("demo")
    subparsers.add_parser("scenario")
    case = subparsers.add_parser("case")
    case.add_argument("--input", type=Path, default=Path("data/entrada_G2.txt"))
    case.add_argument("--output", type=Path,
                      default=Path("results/caso_docente"))
    case.add_argument("--expected-n", type=int, default=15)
    experiment = subparsers.add_parser("experiment")
    experiment.add_argument("--output", type=Path, default=Path("results"))
    experiment.add_argument("--repetitions", type=int, default=20)
    for name in ("control-costos", "control-rondas", "control-grafo", "controls-g2"):
        p = subparsers.add_parser(name)
        p.add_argument("--input", type=Path, default=Path("data/entrada_G2.txt"))
        p.add_argument("--output", type=Path, default=Path("results/g2_controles"))
    g2exp = subparsers.add_parser(
        "experiment-g2",
        help="ejecuta G2 con la campaña corregida de grafo aditivo",
    )
    g2exp.add_argument(
        "--output", type=Path, default=Path("results/g2_experimentos_v2")
    )
    g2exp.add_argument("--repetitions", type=int, default=10)
    g2cases = subparsers.add_parser(
        "g2-variants", help="ejecuta los tres archivos JSON de variantes G2"
    )
    g2cases.add_argument("--input-dir", type=Path, default=Path("data/g2"))
    g2cases.add_argument("--output", type=Path, default=Path("results/g2_variantes"))
    args = parser.parse_args()
    if args.command == "demo":
        _demo()
    elif args.command == "scenario":
        _scenario()
    elif args.command == "case":
        result = run_case(args.input, args.output, expected_n=args.expected_n)
        print(f"Caso {args.input.name}: selección={result.summary['selected_nodes']} "
              f"cobertura={result.summary['greedy_utility']} "
              f"reparto={result.summary['allocation_utility']}")
        print("Verificación:", "OK" if result.verified else "FALLÓ")
        print(f"Resultados escritos en {result.output_dir}")
        if not result.verified:
            for line in result.verification:
                if line.startswith("[FALLA]"):
                    print(line)
            raise SystemExit(1)
    elif args.command == "control-costos":
        summary = control_costos(args.input, args.output)
        print(f"Control costos: seleccion={summary['selected']} utilidad={summary['utility']} costo={summary['cost']}")
        print(f"Resultados escritos en {args.output}")
    elif args.command == "control-rondas":
        summary = control_rondas(args.input, args.output)
        print(f"Control rondas: uniforme={summary['uniform_total_utility']} concentrado={summary['concentrated_total_utility']}")
        print(f"Resultados escritos en {args.output}")
    elif args.command == "control-grafo":
        result = control_grafo(args.output)
        print(f"Control grafo: voraz={result['greedy_competition']['amounts']} optimo={result['optimal_competition']['amounts']} heuristica1={result['heuristic1']['amounts']}")
        print("Verificación:", "OK" if result["ok"] else "FALLA")
        print(f"Resultados escritos en {args.output}")
        if not result["ok"]:
            raise SystemExit(1)
    elif args.command == "controls-g2":
        result = run_all_controls(args.input, args.output)
        print("Controles G2 ejecutados.")
        print(f"  Costos: {result['costos']['selected']} utilidad={result['costos']['utility']}")
        print(f"  Rondas: uniforme={result['rondas']['uniform_total_utility']} concentrado={result['rondas']['concentrated_total_utility']}")
        print(f"  Grafo: {'OK' if result['grafo']['ok'] else 'FALLA'}")
        print(f"Resultados escritos en {args.output}")
    elif args.command == "experiment-g2":
        command_argv = ["python", "-m", "red_project.cli", *sys.argv[1:]]
        result = run_g2_experiment_v2(
            args.output,
            repetitions=args.repetitions,
            command_argv=command_argv,
        )
        print(f"Resultados escritos en {result}")
    elif args.command == "g2-variants":
        result = run_g2_variants(args.input_dir, args.output)
        for name, passed in result["checks"].items():
            print(f"{name}: {'OK' if passed else 'FALLA'}")
        print(result["competition_observation"])
        print(f"Resultados escritos en {args.output}")
        if not result["all_passed"]:
            raise SystemExit(1)
    else:
        print(f"Resultados escritos en "
              f"{run_experiment(args.output, repetitions=args.repetitions)}")


if __name__ == "__main__":
    main()
