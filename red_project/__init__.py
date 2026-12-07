"""Algoritmos del proyecto de optimización de la Red."""

from .allocation import (AllocationResult, AllocationStep, greedy_allocate,
                         greedy_allocate_traced)
from .case_io import (CaseInstance, load_case, parse_case_json,
                      parse_case_text)
from .docente import CaseRunResult, run_case
from .g2_cases import run_g2_variants
from .selection import (SelectionResult, SelectionStep, brute_force_select,
                        greedy_budgeted_select, greedy_budgeted_select_traced,
                        greedy_select, greedy_select_traced)
from .variants import (ScenarioResult, additive_neighbor_marginals,
                       compare_round_strategies, competitive_bruteforce,
                       competitive_greedy, competitive_heuristic1,
                       competitive_total_gain_greedy,
                       competitive_total_utility, neighborhood_marginals,
                       round_strategy_trace, run_scenario)

__all__ = [
    "AllocationResult",
    "AllocationStep",
    "CaseInstance",
    "CaseRunResult",
    "ScenarioResult",
    "SelectionResult",
    "SelectionStep",
    "additive_neighbor_marginals",
    "brute_force_select",
    "compare_round_strategies",
    "competitive_bruteforce",
    "competitive_greedy",
    "competitive_heuristic1",
    "competitive_total_gain_greedy",
    "competitive_total_utility",
    "greedy_allocate",
    "greedy_allocate_traced",
    "greedy_budgeted_select",
    "greedy_budgeted_select_traced",
    "greedy_select",
    "greedy_select_traced",
    "load_case",
    "neighborhood_marginals",
    "parse_case_json",
    "parse_case_text",
    "round_strategy_trace",
    "run_case",
    "run_g2_variants",
    "run_scenario",
]
