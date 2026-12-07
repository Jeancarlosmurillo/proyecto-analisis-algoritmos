# Manual técnico de Proyecto Red

## 1. Requisitos

- Python 3.10 o superior.
- `matplotlib` no se requiere para ejecutar los algoritmos ni las pruebas de su lógica. La prueba que genera un PNG y la campaña G2 completa sí requieren esta biblioteca.
- No se requieren dependencias adicionales para ejecutar los algoritmos ni las pruebas que no generan gráficas.

## 2. Estructura del código

| Ruta | Responsabilidad |
|---|---|
| `red_project/allocation.py` | Reparto óptimo de presupuesto con marginales cóncavas |
| `red_project/selection.py` | Fuerza bruta, Greedy y cobertura con presupuesto |
| `red_project/variants.py` | Fallos por rondas, externalidades de vecindad y escenario integrado |
| `red_project/case_io.py` | Parser y validación del archivo externo del caso docente |
| `red_project/docente.py` | Ejecución del caso, trazas, tiempos y verificación |
| `red_project/experiments.py` | Instancias, mediciones, estadísticas, contraste medido vs. teórico y coordinador de la campaña G2 |
| `red_project/g2_cases.py` | Lectura, validación, ejecución y exportación de los tres casos JSON G2 |
| `red_project/cli.py` | Interfaz de línea de comandos |
| `data/entrada_G2.txt` | Instancia de 15 nodos en el formato del caso docente |
| `tests/test_project.py` | Pruebas automatizadas |
| `tests/test_g2_cases.py` | Pruebas de integración de los tres JSON G2 |
| `scripts/probar_variantes_g2.ps1` | Secuencia de pruebas desde Windows PowerShell 5.1 |
| `docs/` | Fuentes Markdown del informe y del manual |
| `docs/build_pdfs.py` | Generación de los PDF a partir de las fuentes Markdown |

## 3. Instalación opcional

Desde la carpeta raíz del proyecto:

```powershell
python -m pip install matplotlib
```

La instalación de Matplotlib puede omitirse para ejecutar los algoritmos, obtener resultados de consola o CSV y correr pruebas que no generen gráficas. La suite completa incluye una prueba de generación PNG y la campaña G2 genera gráficas, por lo que ambas requieren Matplotlib. Para regenerar los PDF, el script `docs/build_pdfs.py` requiere además `reportlab`, que puede instalarse con:

```powershell
python -m pip install reportlab
```

ReportLab no es necesario para ejecutar los algoritmos, las pruebas ni los experimentos.

## 4. Ejecución

### 4.1 Demostración

```powershell
python -m red_project.cli demo
```

Ejecuta un reparto de presupuesto, una selección voraz, la selección exacta, la variante con costos y un reparto con externalidades de vecindad. La salida incluye asignaciones, utilidades y nodos seleccionados.

### 4.2 Escenario por rondas

```powershell
python -m red_project.cli scenario
```

Integra selección y reparto durante varias rondas con fallos. Muestra, por ronda, los nodos seleccionados, los montos asignados, la utilidad de cobertura y la utilidad del reparto.

### 4.3 Experimentos

```powershell
python -m red_project.cli experiment --output results --repetitions 20
```

Parámetros:

- `--output`: carpeta de salida; por defecto `results`.
- `--repetitions`: número de repeticiones por tamaño; por defecto 20.

Las semillas se calculan de forma determinista a partir del tamaño y del número de repetición. Esto permite repetir la medición. La ejecución produce los archivos descritos en la sección 7.

#### 4.3.1 Campaña oficial G2

La campaña G2 se ejecuta con el subcomando `experiment-g2`, que la CLI conecta con la función coordinadora `run_g2_experiment_v2` de `red_project/experiments.py`. El comando usado para la campaña oficial fue:

```powershell
python -m red_project.cli experiment-g2 --output results/g2_experimentos_oficial_v2 --repetitions 10
```

`--output` indica la carpeta de la campaña; si se omite, la CLI usa `results/g2_experimentos_v2`. `--repetitions` establece las repeticiones de las variantes de costos y rondas; su valor predeterminado es 10. El experimento de grafo aditivo mantiene 30 repeticiones por presupuesto y 30 mediciones de línea base con `B = 0`, independientemente de ese argumento. El coordinador ejecuta costos, rondas y grafo aditivo en una sola campaña.

En `g2_growth_fit.csv`, la columna `x_variable` identifica `n` para costos y `T` para rondas, de acuerdo con la variable que se incrementa en cada experimento.

La campaña completa requiere Matplotlib. Las funciones de graficación seleccionan el backend no interactivo `Agg` antes de importar `matplotlib.pyplot`; así generan PNG sin depender de Tk ni de una interfaz gráfica.

Antes de medir, el coordinador comprueba que la carpeta de salida y la subcarpeta reservada para el grafo aditivo no contengan resultados. Si encuentra archivos, rechaza la ejecución para evitar sobrescrituras. No se deben limpiar ni reutilizar carpetas con una campaña anterior o parcial.

Cada campaña crea `manifest.json` con estado inicial `running` y, al terminar correctamente, lo actualiza a `completed`. Si falla un colector o la escritura de un artefacto, intenta registrar `failed`, el error y los artefactos parciales. El manifiesto documenta el comando, las fechas UTC, Python, plataforma, Matplotlib, estado de Git, parámetros, hashes SHA-256 del código fuente y lista de artefactos con tamaños y hashes. Los hashes de archivos generados no incluyen el propio manifiesto.

Si una campaña falla, conserva intacta la carpeta parcial y revisa primero su `manifest.json`. Para un nuevo intento autorizado, utiliza una carpeta nueva y vacía; el coordinador no reanuda ni sobrescribe la ejecución fallida.

### 4.4 Pruebas

```powershell
python -m unittest discover -s tests -v
```

Las pruebas cubren optimalidad y validaciones del reparto, coincidencia de Greedy y exacto, monotonía y submodularidad, factibilidad y cota de la variante con costos, cardinalidad cero, reproducibilidad de fallos, externalidades de vecindad, modelo de reparto con vecindad, escenario integrado, parser de texto y JSON del caso docente, trazas, utilidades de ajuste experimental e integración y trazabilidad de la campaña G2. También se prueba la generación de una gráfica PNG con backend Agg sin importar Tk. El listado nominal está en el apéndice del informe.

### 4.5 Caso docente

```powershell
python -m red_project.cli case --input data/entrada_G2.txt --output results/caso_docente
```

Ejecuta el caso de 15 nodos, valida la instancia, mide selección exacta, selección voraz, selección con costos, reparto y escenario, y escribe resumen, tiempos, trazas y verificación. Si la verificación falla, el comando termina con código de salida distinto de cero.


### 4.6 Variantes G2 desde archivos JSON

Los casos `data/g2/variante_1.json`, `variante_2.json` y `variante_3.json`
se ejecutan juntos con:

```powershell
python -m red_project.cli g2-variants --input-dir data/g2 --output results/g2_variantes
```

El comando genera CSV de resumen y trazas por variante, archivos TXT de
verificación y `verificacion_global.json`. No modifica la campaña
`results/g2_experimentos_oficial_v2/`. La semántica aplicada y los resultados
esperados están en `docs/G2_Variantes_JSON.md`.

En Windows PowerShell 5.1 se puede ejecutar la secuencia completa con:

```powershell
.\scripts\probar_variantes_g2.ps1
```

## 5. Formatos, contratos y flujo de ejecución

### `greedy_allocate(marginals, budget)`

`marginals` es una lista de listas; `marginals[i][j]` es la ganancia de entregar la unidad `j+1` al nodo `i`. Devuelve `AllocationResult` con `amounts` (tupla con unidades por nodo) y `utility` (utilidad total). Antes de construir el heap, la función verifica todas las marginales y la concavidad discreta; esto cuesta `O(M)`, donde `M = Σ_i m_i`. La inicialización del heap cuesta `O(N)` y cada asignación, `O(log N)`. En conjunto, el costo es `O(M + N + min(B, M) log(max(N, 2)))`; el espacio auxiliar es `O(N)`, además de una traza opcional.

### `utility_from_marginals(marginals, amounts)`

Calcula la utilidad de una asignación y valida que cada cantidad esté dentro de `[0, m_i]`.

### `brute_force_select(node_count, k, utility)`

Enumera todas las combinaciones de `k` nodos y devuelve `SelectionResult`. Costo `O(C(N, k) · c_f)`. Para `k = 0` devuelve el conjunto vacío.

### `greedy_select(node_count, k, utility)`

Greedy por ganancia marginal. Devuelve `SelectionResult` con `selected` (tupla ordenada) y `utility`. Costo `O(N · k · c_f)`.

### `maximum_coverage_utility(coverage)`

`coverage[i]` es el conjunto de elementos cubiertos por el nodo `i`. Devuelve una utilidad compatible con `greedy_select` y `brute_force_select`.

### `greedy_budgeted_select(coverage, costs, budget)`

Cobertura con costos positivos y presupuesto real. Elige por densidad marginal y compara con el mejor nodo individual factible. Devuelve `SelectionResult`. Cota `1/2 · (1 - 1/e)`.

### `select_over_rounds(node_count, k, rounds, utility, failure_probability, seed)`

Selección voraz por ronda con fallos entre rondas. Devuelve `RoundResult` con las rondas y la utilidad total.

### `neighborhood_utility(base_utility, neighbors, influence)`

Añade a la utilidad base una influencia por los vecinos alcanzados desde los nodos seleccionados. El término vecinal es monótono y submodular si `influence ≥ 0`; la suma conserva estas propiedades cuando también las cumple `base_utility`. La función no verifica las propiedades de la utilidad base.

### `neighborhood_marginals(marginals, neighbors, influence)`

Ajusta cada marginal del nodo `i` en `influence · grado(i)`. Si las marginales originales son no crecientes, sumar una constante por fila conserva la concavidad y permite usar el reparto óptimo. Para `M = Σ_i m_i` marginales y `E` incidencias de vecindad, el ajuste y su validación cuestan `O(M + E)`; el reparto posterior incluye la validación de marginales y cuesta `O(M + N + B log(max(N, 2)))`.

### `run_scenario(node_count, k, rounds, coverage, marginals, round_budget, failure_probability, seed)`

Integra selección y reparto en `T` rondas con fallos. Devuelve `ScenarioResult` con las rondas y la utilidad total. Una cota superior es `O(T · (N log(max(N, 2)) + N · k · c_f + M + B log(max(N, 2))))`, donde `M` es el total de marginales de entrada; incluye el ordenamiento de nodos activos y la validación que realiza `greedy_allocate` sobre las filas seleccionadas.

### 5.10 Funciones del caso docente

#### `load_case(path)`

Lee un archivo UTF-8, detecta si es texto o JSON y devuelve un `CaseInstance`. Lanza `ValueError` si el contrato no se cumple.

#### `parse_case_text(text)`

Interpreta la cabecera `clave valor` y las líneas `node <id> | cost <c> | coverage <lista> | marginals <lista>`. Admite comentarios que empiezan con `#`, valores separados por comas o espacios y las claves `name`, `n`, `k`, `budget`, `cost_budget`, `rounds`, `failure_probability` y `seed`.

#### `parse_case_json(text)`

Interpreta la representación JSON equivalente: un objeto con las mismas claves y una lista `nodes` de objetos con `id`, `cost`, `coverage` y `marginals`.

#### `run_case(input_path, output_dir, expected_n=15)`

Carga la instancia, ejecuta selección voraz, exacta y con costos, reparto y escenario, escribe los artefactos y devuelve `CaseRunResult` con `output_dir`, `verified`, `summary` y `verification`. Si `expected_n` no coincide con `n`, lanza `ValueError`.

### 5.11 Contrato del archivo externo

Formato de texto:

```text
# comentario opcional
name entrada_G2
n 15
k 4
budget 20
cost_budget 12
rounds 3
failure_probability 0.15
seed 2026
node 0 | cost 2 | coverage 0,1,2,3,4 | marginals 10,7,5,3,1.5
```

Reglas de validación:

- `n` es positivo y hay exactamente `n` nodos con identificadores `0..n-1`.
- `0 <= k <= n`; `budget` es entero no negativo; `cost_budget` es finito y no negativo.
- `rounds` es entero no negativo; `failure_probability` está en `[0,1]`.
- Cada costo es finito y positivo.
- Cada cobertura es no vacía, sin duplicados y con elementos no negativos.
- Cada lista de marginales es no vacía, finita, no negativa y no creciente.
- `seed` es entero y se usa para reproducir los fallos del escenario.

Formato JSON equivalente:

```json
{
  "name": "entrada_G2",
  "n": 15,
  "k": 4,
  "budget": 20,
  "cost_budget": 12,
  "rounds": 3,
  "failure_probability": 0.15,
  "seed": 2026,
  "nodes": [
    {"id": 0, "cost": 2, "coverage": [0, 1, 2, 3, 4],
     "marginals": [10, 7, 5, 3, 1.5]}
  ]
}
```

### 5.12 Flujo de ejecución

1. `load_case` valida la entrada y construye `CaseInstance`.
2. `maximum_coverage_utility` construye `f(S) = |⋃_{i∈S} C_i|`.
3. `greedy_select_traced` ejecuta el voraz y registra la traza de selección.
4. `brute_force_select` calcula la referencia exacta si `C(n,k) <= 200000`.
5. `greedy_budgeted_select` resuelve la variante con costos.
6. `greedy_allocate_traced` reparte el presupuesto entre los nodos seleccionados.
7. `run_scenario` integra selección, reparto y fallos cuando `rounds > 0`.
8. `_verify` comprueba restricciones y consistencia; `_write_*` escribe los CSV.

### 5.13 Estructuras de datos

- `CaseInstance`: parámetros de la instancia, costos, coberturas y marginales inmutables.
- `SelectionResult`: nodos seleccionados y utilidad.
- `SelectionStep`: paso, nodo elegido, ganancia marginal, utilidad acumulada, selección parcial y ganancias de todos los candidatos.
- `AllocationResult`: unidades asignadas por nodo y utilidad.
- `AllocationStep`: paso, nodo, unidad, marginal, utilidad acumulada y presupuesto restante.
- `ScenarioRound` y `ScenarioResult`: selección, montos y utilidades por ronda.
- El montículo guarda `(-marginal, node, position)`; la cobertura se representa con `frozenset[int]` y los vecindarios con `set[int]`.

### `run_g2_variants(input_dir, output_dir)`

Carga los tres JSON de G2, valida identificadores, presupuestos, tablas de utilidad y grafos, ejecuta las variantes y escribe resúmenes, trazas y verificaciones. La competencia se contrasta con enumeración exacta y no fuerza que una heurística pierda si la instancia no lo muestra.

### `competitive_total_gain_greedy(base_utilities, edges, budget, gamma)`

Baseline que concentra el presupuesto factible en un solo nodo y elige la mejor utilidad total. Se usa como contraste, sin garantía general de optimalidad.

### 5.14 Mapa de algoritmos

| Algoritmo | Función | Archivo | Complejidad | Garantía |
|---|---|---|---|---|
| Reparto exacto | `greedy_allocate` | `allocation.py` | `O(M + N + min(B,M) log(max(N,2)))` | Óptimo bajo concavidad |
| Selección exacta | `brute_force_select` | `selection.py` | `O(C(N,k)·c_f)` | Óptimo |
| Greedy cardinalidad | `greedy_select` | `selection.py` | `O(N·k·c_f)` | `1 - 1/e` si `f` es no negativa, monótona y submodular |
| Greedy con costos | `greedy_budgeted_select` | `selection.py` | `O(N²·(1+c_f))` | `1/2·(1 - 1/e)` para cobertura con costos positivos |
| Fallos por rondas | `select_over_rounds` | `variants.py` | `O(T·(N log(max(N,2)) + (N·k+1)·c_f))` | Sin garantía general |
| Vecindad en selección | `neighborhood_utility` | `variants.py` | Según la estructura | Hereda monotonicidad/submodularidad si la utilidad base las cumple |
| Reparto con vecindad | `neighborhood_marginals` + `greedy_allocate` | `variants.py`, `allocation.py` | `O(M + E + N + min(B,M) log(max(N,2)))` | Óptimo si las marginales base son cóncavas |
| Escenario integrado | `run_scenario` | `variants.py` | `O(T·(N log(max(N,2)) + N·k·c_f + M + B log(max(N,2))))` | Integración; no implica optimalidad global |
| Caso docente | `run_case` | `docente.py` | Dominado por los algoritmos anteriores | Verificación automática |

## 6. Errores y validaciones

Las funciones lanzan `ValueError` cuando reciben parámetros incompatibles:

- presupuestos negativos o no enteros donde corresponde;
- marginales infinitas, negativas o crecientes;
- `k` fuera de `0 ≤ k ≤ N`;
- costos no positivos o no finitos;
- probabilidades fuera de `[0, 1]`;
- vecindarios con índices inexistentes;
- coberturas y costos de distinta longitud;
- escenarios con `k` inválido o presupuesto negativo.

No se deben ocultar estas excepciones: indican que la instancia no cumple el contrato de entrada.

## 7. Experimentos y archivos generados

| Archivo | Contenido |
|---|---|
| `results/times.csv` | Una fila por medición: experimento, tamaño, semilla, tiempo, valor teórico y utilidades |
| `results/summary.csv` | Promedio, desviación, predicción escalada, error relativo y razón de aproximación |
| `results/growth_fit.csv` | Pendiente empírica, pendiente teórica y `R^2` por experimento |
| `results/times.png` | Selección exacta y voraz: medido vs. teoría |
| `results/allocation_times.png` | Reparto variando `n` y variando `B`: medido vs. teoría |
| `results/approximation.png` | Razón Greedy/óptimo frente a la cota `1 - 1/e` |
| `results/g2_experimentos_oficial_v2/g2_times.csv` | Mediciones individuales de las variantes G2 de costos y rondas |
| `results/g2_experimentos_oficial_v2/g2_summary.csv` | Medias, desviaciones, predicciones y errores relativos de costos y rondas |
| `results/g2_experimentos_oficial_v2/g2_growth_fit.csv` | Pendientes empíricas y teóricas y `R^2` de costos y rondas |
| `results/g2_experimentos_oficial_v2/g2_times.png` | Gráficas de medición y ajuste de costos y rondas |
| `results/g2_experimentos_oficial_v2/manifest.json` | Estado, comando, entorno, Git, parámetros y hashes de la campaña |
| `results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo_baseline.csv` | Las 30 mediciones de línea base con `B = 0` |
| `results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo_times.csv` | Mediciones individuales, incrementos, predicciones y residuos del grafo aditivo |
| `results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo_summary.csv` | Resumen por presupuesto, con medias y desviaciones estándar |
| `results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo_fit.csv` | Parámetros `t₀` y `c` y `R^2` del modelo del grafo aditivo |
| `results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo.png` | Tiempos observados y ajuste `t(B) = t₀ + cB log₂(n)` |
| `results/caso_docente/resumen.csv` | Parámetros, selección, utilidades, costo y tiempos del caso |
| `results/caso_docente/tiempo.csv` | Tiempos con `input = entrada_G2` |
| `results/caso_docente/seleccion_traza.csv` | Traza de selección paso a paso |
| `results/caso_docente/ganancias_marginales.csv` | Ganancia de cada candidato en cada paso |
| `results/caso_docente/reparto_traza.csv` | Traza de reparto paso a paso |
| `results/caso_docente/escenario.csv` | Selección y reparto por ronda |
| `results/caso_docente/verificacion.txt` | Bloque de verificación legible |
| `results/caso_docente/verificacion.csv` | Verificación en formato CSV |

Experimentos incluidos:

- `selection_exact`: `n = 12, 14, 16, 18, 20`, `k = 5`, teoría `C(n, k)`.
- `selection_greedy`: `n = 100, 200, 400, 800, 1600`, `k = 10`, teoría `n · k`.
- `allocation_n`: `n = 100, 200, 400, 800, 1600`, `B = 20000`, teoría `n + B log2 n`.
- `allocation_b`: `B = 10000, 20000, 40000, 80000, 160000`, `n = 200`, teoría `n + B log2 n`.

La campaña G2 es independiente de esos experimentos generales y ejecuta tres variantes:

- **Costos:** `n = 100, 200, 400, 800, 1600`, 10 repeticiones por tamaño y presupuesto `max(5, n // 10)`.
- **Rondas:** `T = 10, 20, 40, 80, 160`, 10 repeticiones por valor, `N = 200`, `k = 10`, presupuesto total 4000 y probabilidad de fallo `p = 0`.
- **Grafo aditivo:** `n = 200`, 240 000 marginales, presupuestos `5000, 10000, 20000, 40000, 80000`, 30 repeticiones por presupuesto y 30 líneas base. El modelo guardado en los CSV es `t(B) = t₀ + cB log₂(n)`.

La carpeta de resultados documentada para la ejecución oficial es `results/g2_experimentos_oficial_v2/`. Los artefactos y el manifiesto se describen en la tabla de esta sección.

## 8. Generación de los PDF

```powershell
python docs/build_pdfs.py
```

El script lee `docs/Informe.md` y `docs/Manual_Tecnico.md`, guarda una copia de los PDF originales en `docs/originales/` si aún no existe y regenera `Informe.pdf` y `Manual Técnico.pdf`.

## 9. Supuestos, límites y garantías

| Elemento | Tipo | Alcance |
|---|---|---|
| Marginales finitas, no negativas y no crecientes | Supuesto | Habilita la optimalidad del reparto |
| Marginales representadas explícitamente | Modelo de entrada | `M` pertenece al tamaño de entrada; la cota implementada es polinómica en `M` y `N` |
| Cobertura no negativa, monótona y submodular | Supuesto | La cota `1 - 1/e` requiere cardinalidad |
| Costos positivos y presupuesto real | Supuesto | La cota aplicable es `1/2·(1 - 1/e)` |
| Fallos independientes con probabilidad `p` | Supuesto del escenario | No se demuestra optimalidad |
| Influencia aditiva de vecinos | Supuesto del modelo | La vecindad no hereda automáticamente la cota submodular |
| Instancias sintéticas y semillas fijas | Límite operativo | Los tiempos dependen del equipo y del intérprete |
| Fuerza bruta `O(C(N,k))` | Límite operativo | Solo para instancias pequeñas |
| Reparto con marginales cóncavas | Garantía demostrada | Óptimo por intercambio |
| Greedy con cardinalidad | Garantía citada | `1 - 1/e` (Nemhauser, Wolsey y Fisher) |
| Greedy con costos | Garantía citada | `1/2·(1 - 1/e)` (Khuller, Moss y Naor) |
| Vecindad y escenario | Observación experimental | Se verifican restricciones, no optimalidad |
