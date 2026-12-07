"""Lectura y validación de instancias externas en el formato del caso docente.

Se aceptan dos representaciones equivalentes:

* texto plano con cabecera ``clave valor`` y una línea ``node`` por nodo;
* JSON con las mismas claves y una lista ``nodes``.

El formato de texto se documenta en ``data/entrada_G2.txt`` y en el manual
técnico. La validación es estricta: cualquier instancia que no cumpla el
contrato lanza ``ValueError`` con el número de línea cuando es posible.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CaseInstance:
    name: str
    node_count: int
    k: int
    budget: int
    cost_budget: float
    rounds: int
    failure_probability: float
    seed: int
    costs: tuple[float, ...]
    coverage: tuple[frozenset[int], ...]
    marginals: tuple[tuple[float, ...], ...]

    @property
    def universe_size(self) -> int:
        return len({element for group in self.coverage for element in group})


def load_case(path: Path) -> CaseInstance:
    """Carga una instancia desde un archivo de texto o JSON."""
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("{"):
        return parse_case_json(text, source=str(path))
    return parse_case_text(text, source=str(path))


def parse_case_text(text: str, source: str = "<texto>") -> CaseInstance:
    """Interpreta el formato de texto documentado."""
    metadata: dict[str, str] = {}
    nodes: dict[int, tuple[float, tuple[int, ...], tuple[float, ...]]] = {}
    for line_number, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        lowered = line.lower()
        if lowered.startswith("node ") or lowered.startswith("nodo "):
            node_id, node = _parse_node_line(line, source, line_number)
            if node_id in nodes:
                raise ValueError(
                    f"{source}:{line_number}: nodo {node_id} repetido"
                )
            nodes[node_id] = node
            continue
        key, value = _split_key_value(line, source, line_number)
        metadata[key] = value

    return _build_instance(metadata, nodes, source)


def parse_case_json(text: str, source: str = "<json>") -> CaseInstance:
    """Interpreta la representación JSON equivalente."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{source}: JSON inválido: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{source}: la raíz del JSON debe ser un objeto")

    metadata = {
        key: str(value)
        for key, value in data.items()
        if key != "nodes"
    }
    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, list):
        raise ValueError(f"{source}: falta la lista 'nodes'")
    nodes: dict[int, tuple[float, tuple[int, ...], tuple[float, ...]]] = {}
    for index, item in enumerate(raw_nodes):
        if not isinstance(item, dict):
            raise ValueError(f"{source}: nodes[{index}] debe ser un objeto")
        try:
            node_id = _as_int(item["id"], "id", source, index + 1)
            cost = _as_float(item["cost"], "cost", source, index + 1)
            coverage = tuple(
                _as_int(element, "coverage", source, index + 1)
                for element in item["coverage"]
            )
            marginals = tuple(
                _as_float(value, "marginals", source, index + 1)
                for value in item["marginals"]
            )
        except KeyError as error:
            raise ValueError(
                f"{source}: nodes[{index}] carece de '{error.args[0]}'"
            ) from error
        if node_id in nodes:
            raise ValueError(f"{source}: nodo {node_id} repetido")
        nodes[node_id] = (cost, coverage, marginals)

    return _build_instance(metadata, nodes, source)


def _parse_node_line(
    line: str, source: str, line_number: int
) -> tuple[int, tuple[float, tuple[int, ...], tuple[float, ...]]]:
    parts = [part.strip() for part in line.split("|")]
    header = parts[0].split()
    if len(header) != 2:
        raise ValueError(
            f"{source}:{line_number}: se esperaba 'node <id> | ...'"
        )
    node_id = _as_int(header[1], "id", source, line_number)
    fields: dict[str, str] = {}
    for part in parts[1:]:
        if not part:
            continue
        key, value = _split_key_value(part, source, line_number)
        fields[key] = value
    for required in ("cost", "coverage", "marginals"):
        if required not in fields:
            raise ValueError(
                f"{source}:{line_number}: falta '{required}' en el nodo {node_id}"
            )
    cost = _as_float(fields["cost"], "cost", source, line_number)
    coverage = tuple(
        _as_int(value, "coverage", source, line_number)
        for value in _parse_list(fields["coverage"], source, line_number)
    )
    marginals = tuple(
        _as_float(value, "marginals", source, line_number)
        for value in _parse_list(fields["marginals"], source, line_number)
    )
    return node_id, (cost, coverage, marginals)


def _split_key_value(line: str, source: str, line_number: int) -> tuple[str, str]:
    if "=" in line:
        key, value = line.split("=", 1)
    elif ":" in line:
        key, value = line.split(":", 1)
    else:
        pieces = line.split(None, 1)
        if len(pieces) != 2:
            raise ValueError(f"{source}:{line_number}: línea sin valor")
        key, value = pieces
    key = key.strip().lower()
    value = value.strip()
    if not key or not value:
        raise ValueError(f"{source}:{line_number}: clave o valor vacío")
    return key, value


def _parse_list(value: str, source: str, line_number: int) -> list[str]:
    normalized = value.replace(",", " ")
    items = normalized.split()
    if not items:
        raise ValueError(f"{source}:{line_number}: lista vacía")
    return items


def _build_instance(
    metadata: dict[str, str],
    nodes: dict[int, tuple[float, tuple[int, ...], tuple[float, ...]]],
    source: str,
) -> CaseInstance:
    node_count = _metadata_int(metadata, ("n", "n_nodes", "nodos"), source)
    k = _metadata_int(metadata, ("k", "cupo"), source)
    budget = _metadata_int(metadata, ("budget", "b", "presupuesto"), source)
    cost_budget = _metadata_float(
        metadata, ("cost_budget", "presupuesto_costos"), source,
        default=float(budget),
    )
    rounds = _metadata_int(
        metadata, ("rounds", "rondas"), source, default=0
    )
    failure_probability = _metadata_float(
        metadata,
        ("failure_probability", "failure", "probabilidad_fallo"),
        source,
        default=0.0,
    )
    seed = _metadata_int(metadata, ("seed", "semilla"), source, default=0)
    name = metadata.get("name", metadata.get("nombre", "entrada_G2")).strip()
    if not name:
        raise ValueError(f"{source}: el nombre no puede estar vacío")

    if node_count <= 0:
        raise ValueError(f"{source}: n debe ser positivo")
    if not 0 <= k <= node_count:
        raise ValueError(f"{source}: se requiere 0 <= k <= n")
    if budget < 0:
        raise ValueError(f"{source}: el presupuesto debe ser no negativo")
    if cost_budget < 0 or not math.isfinite(cost_budget):
        raise ValueError(f"{source}: el presupuesto con costos no es válido")
    if rounds < 0:
        raise ValueError(f"{source}: las rondas deben ser no negativas")
    if not math.isfinite(failure_probability) or not 0 <= failure_probability <= 1:
        raise ValueError(f"{source}: la probabilidad de fallo debe estar en [0,1]")
    if len(nodes) != node_count:
        raise ValueError(
            f"{source}: se esperaban {node_count} nodos y hay {len(nodes)}"
        )
    missing = sorted(set(range(node_count)) - set(nodes))
    extra = sorted(set(nodes) - set(range(node_count)))
    if missing or extra:
        raise ValueError(
            f"{source}: identificadores inválidos; faltan {missing} y sobran {extra}"
        )

    costs: list[float] = []
    coverage: list[frozenset[int]] = []
    marginals: list[tuple[float, ...]] = []
    for node_id in range(node_count):
        cost, elements, gains = nodes[node_id]
        _validate_node(node_id, cost, elements, gains, source)
        costs.append(cost)
        coverage.append(frozenset(elements))
        marginals.append(gains)

    return CaseInstance(
        name=name,
        node_count=node_count,
        k=k,
        budget=budget,
        cost_budget=cost_budget,
        rounds=rounds,
        failure_probability=failure_probability,
        seed=seed,
        costs=tuple(costs),
        coverage=tuple(coverage),
        marginals=tuple(marginals),
    )


def _validate_node(
    node_id: int,
    cost: float,
    elements: tuple[int, ...],
    gains: tuple[float, ...],
    source: str,
) -> None:
    if not math.isfinite(cost) or cost <= 0:
        raise ValueError(f"{source}: el costo del nodo {node_id} debe ser positivo")
    if not elements:
        raise ValueError(f"{source}: el nodo {node_id} no tiene cobertura")
    if len(set(elements)) != len(elements):
        raise ValueError(f"{source}: la cobertura del nodo {node_id} tiene duplicados")
    if any(element < 0 for element in elements):
        raise ValueError(f"{source}: la cobertura del nodo {node_id} es negativa")
    if not gains:
        raise ValueError(f"{source}: el nodo {node_id} no tiene marginales")
    if any(not math.isfinite(value) or value < 0 for value in gains):
        raise ValueError(
            f"{source}: las marginales del nodo {node_id} deben ser finitas y no negativas"
        )
    if any(gains[index] < gains[index + 1] - 1e-12
           for index in range(len(gains) - 1)):
        raise ValueError(
            f"{source}: las marginales del nodo {node_id} no son no crecientes"
        )


def _metadata_int(
    metadata: dict[str, str],
    keys: tuple[str, ...],
    source: str,
    default: int | None = None,
) -> int:
    for key in keys:
        if key in metadata:
            return _as_int(metadata[key], key, source, 0)
    if default is None:
        raise ValueError(f"{source}: falta la clave '{keys[0]}'")
    return default


def _metadata_float(
    metadata: dict[str, str],
    keys: tuple[str, ...],
    source: str,
    default: float | None = None,
) -> float:
    for key in keys:
        if key in metadata:
            return _as_float(metadata[key], key, source, 0)
    if default is None:
        raise ValueError(f"{source}: falta la clave '{keys[0]}'")
    return default


def _as_int(value: Any, field: str, source: str, line_number: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{source}:{line_number}: '{field}' debe ser entero")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"{source}:{line_number}: '{field}' debe ser entero"
        ) from error
    if not math.isfinite(number) or not number.is_integer():
        raise ValueError(f"{source}:{line_number}: '{field}' debe ser entero")
    return int(number)


def _as_float(value: Any, field: str, source: str, line_number: int) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{source}:{line_number}: '{field}' debe ser numérico")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"{source}:{line_number}: '{field}' debe ser numérico"
        ) from error
    if not math.isfinite(number):
        raise ValueError(f"{source}:{line_number}: '{field}' debe ser finito")
    return number
