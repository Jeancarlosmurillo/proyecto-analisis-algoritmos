# Proyecto Red: reparto de presupuesto y selección de participantes

Implementación reproducible del proyecto de Análisis y Diseño de Algoritmos.
El código usa la biblioteca estándar de Python para los algoritmos; `matplotlib`
es opcional y solo se necesita para generar las gráficas.

## Requisitos

- Python 3.10 o superior.
- Opcional: `pip install matplotlib`.
- Opcional para regenerar los PDF: `pip install reportlab`.

## Ejecución

Desde esta carpeta:

```powershell
python -m red_project.cli demo
python -m red_project.cli scenario
python -m red_project.cli case --input data/entrada_G2.txt --output results/caso_docente
python -m red_project.cli experiment --output results --repetitions 20
python -m red_project.cli experiment-g2 --output results/g2_experimentos_oficial --repetitions 10
python -m unittest discover -s tests -v
```

- `demo`: reparto de presupuesto, selección exacta y voraz, variante con costos
  y reparto con externalidades de vecindad.
- `scenario`: integra selección y reparto en varias rondas con fallos.
- `case`: ejecuta el caso docente de 15 nodos, genera trazas, tiempos y un
  bloque de verificación.
- `experiment`: validación experimental completa y regeneración de `results/`.
- `experiment-g2`: ejecuta costos y rondas con sus colectores actuales y el
  experimento corregido de grafo aditivo. La carpeta de salida debe estar vacía;
  el comando se detiene si detecta resultados anteriores.

La salida predeterminada de `experiment-g2` es `results/g2_experimentos_v2/`;
el ejemplo de campaña nueva usa `results/g2_experimentos_oficial/` para no
reutilizar una carpeta que ya tenga datos. Los CSV y la gráfica agregada de
costos y rondas quedan en la carpeta indicada; los resultados corregidos del
grafo aditivo, con 30 repeticiones, quedan en su subcarpeta
`g2_grafo_aditivo_v2/`. `--repetitions` conserva su
efecto sobre costos y rondas; el número de repeticiones del grafo aditivo es 30.
La carpeta existente `results/g2_experimentos/` contiene la campaña anterior:
su ajuste de grafo aditivo es histórico y no debe interpretarse como el resultado
corregido. `results/g2_grafo_aditivo_v2/` también es un resultado existente e
independiente; el comando nuevo no lo modifica. `results/g2_experimentos_v2/`
contiene una campaña anterior sin trazabilidad de origen; consérvala y usa una
carpeta vacía para una campaña oficial nueva.

La campaña oficial escribe `manifest.json` en la carpeta de salida. Registra
el estado `running`, `completed` o `failed`, tiempos UTC, comando y argumentos,
versiones de Python y Matplotlib, plataforma, estado inicial de Git, hashes de
`experiments.py` y `cli.py`, parámetros, y los artefactos generados con tamaños
y SHA-256. El hash del propio manifiesto no se incluye. Si falla un colector,
una gráfica o una escritura, se intenta registrar el error y los artefactos
parciales. La campaña requiere Matplotlib para no terminar sin las gráficas.
En `g2_growth_fit.csv`, la variable de rondas se etiqueta como `T`; el valor
medido y el cálculo del ajuste no cambian.

## Validación experimental: medido frente a teoría

El experimento mide tiempos reales para tamaños crecientes y los contrasta con
la función de eficiencia deducida en el informe:

| Experimento | Tamaños | `T(n)` teórica |
|---|---|---|
| `selection_exact` | `n = 12,14,16,18,20`, `k = 5` | `C(n, k)` |
| `selection_greedy` | `n = 100,200,400,800,1600`, `k = 10` | `n * k` |
| `allocation_n` | `n = 100,200,400,800,1600`, `B = 20000` | `n + B * log2(n)` |
| `allocation_b` | `B = 10000..160000`, `n = 200` | `n + B * log2(n)` |

Cada serie usa semillas deterministas y varias repeticiones. La teoría se
escala por un factor constante ajustado por mínimos cuadrados y se compara con
la medición; `growth_fit.csv` reporta la pendiente empírica (en escala
log-log), la pendiente teórica y el coeficiente `R^2`.

El experimento genera:

- `results/times.csv`: una fila por medición, con semilla, tiempo, valor
  teórico y utilidades cuando aplican.
- `results/summary.csv`: promedio, desviación estándar, predicción escalada y
  error relativo por tamaño.
- `results/growth_fit.csv`: pendiente empírica vs. teórica y `R^2`.
- `results/times.png`: selección exacta y voraz, medido vs. teoría.
- `results/allocation_times.png`: reparto variando `n` y variando `B`.
- `results/approximation.png`: razón Greedy/óptimo frente a la cota `1 - 1/e`.

## Caso docente `entrada_G2`

El archivo original de la profesora no estaba disponible, así que se incluye
`data/entrada_G2.txt` como instancia documentada de 15 nodos. Si se obtiene el
archivo original, se reemplaza y se ejecuta el mismo comando.

El formato de texto acepta una cabecera `clave valor` y una línea por nodo:

```text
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

También se acepta la representación JSON equivalente. La ejecución escribe en
`results/caso_docente/`:

- `resumen.csv`: parámetros, selección, utilidades, costo y tiempos.
- `tiempo.csv`: tiempos identificados con `input = entrada_G2`.
- `seleccion_traza.csv`: paso, nodo elegido, ganancia marginal y acumulado.
- `ganancias_marginales.csv`: ganancia de cada candidato en cada paso.
- `reparto_traza.csv`: paso, nodo, unidad, marginal y presupuesto restante.
- `escenario.csv`: selección y reparto por ronda con fallos.
- `verificacion.txt` y `verificacion.csv`: chequeos y resultado final.

## Organización

- [`red_project/allocation.py`](red_project/allocation.py): reparto cóncavo
  óptimo mediante cola de prioridad.
- [`red_project/selection.py`](red_project/selection.py): fuerza bruta,
  Greedy submodular y Greedy con presupuesto.
- [`red_project/variants.py`](red_project/variants.py): fallos por rondas,
  externalidades de vecindad, presupuesto con vecindad y escenario integrado.
- [`red_project/experiments.py`](red_project/experiments.py): generación,
  medición repetida, estadística y contraste medido vs. teórico.
- [`red_project/case_io.py`](red_project/case_io.py): parser y validación del
  formato externo del caso docente.
- [`red_project/docente.py`](red_project/docente.py): ejecución del caso,
  trazas, tiempos y verificación.
- [`red_project/cli.py`](red_project/cli.py): interfaz de línea de comandos.
- [`data/entrada_G2.txt`](data/entrada_G2.txt): instancia de 15 nodos del caso
  docente en el formato documentado.
- [`Informe.pdf`](Informe.pdf): informe único con formalización, pruebas,
  complejidad, reducción polinomial, garantías y validación experimental.
- [`Manual Técnico.pdf`](Manual%20T%C3%A9cnico.pdf): estructura del código,
  contratos, formatos de entrada/salida e instrucciones de ejecución.
- [`docs/`](docs): fuentes Markdown de ambos documentos, guion de sustentación
  y script de generación de PDF.

La fuerza bruta se reserva para tamaños pequeños, porque su complejidad es
`O(C(N,k) * c_f)` y sirve como referencia óptima para medir la aproximación.

## Garantías y variantes

- La garantía `1 - 1/e` se afirma únicamente para selección submodular monótona
  con restricción de cardinalidad (Nemhauser, Wolsey y Fisher, 1978).
- La variante con costos implementa el greedy modificado de Khuller, Moss y
  Naor (1999): densidad marginal más el mejor nodo individual. Su cota es
  `1/2 * (1 - 1/e) ≈ 0.316`, no `1 - 1/e`.
- La variante de vecindarios se reporta por separado y no recibe
  automáticamente la cota submodular. El modelo de reparto con vecindad suma
  `influence * grado(i)` a cada marginal del nodo `i`, preservando la
  concavidad y la optimalidad del reparto.
- Las instancias se generan con semillas deterministas para que los resultados
  sean reproducibles.

## Documentos y PDF

Los PDF de la raíz se generan desde `docs/Informe.md` y
`docs/Manual_Tecnico.md` con:

```powershell
python docs/build_pdfs.py
```

El script respalda los PDF originales en `docs/originales/` antes de
reemplazarlos. El guion de sustentación está en
[`docs/Guion_Sustentacion.md`](docs/Guion_Sustentacion.md).


## Variantes G2 entregadas en JSON

Los tres casos JSON se encuentran en `data/g2/`. Para ejecutarlos y generar
resúmenes, trazas y verificaciones:

```powershell
python -m red_project.cli g2-variants --input-dir data/g2 --output results/g2_variantes
```

Para validar en Windows PowerShell 5.1 también está disponible
`.\scripts\probar_variantes_g2.ps1`. La semántica aplicada y los resultados
están documentados en [`docs/G2_Variantes_JSON.md`](docs/G2_Variantes_JSON.md).

En competencia se distinguen dos estrategias: el voraz marginal obtiene 19,
igual que el óptimo exacto; la política que concentra todo el presupuesto en
un solo nodo obtiene 18. No se presenta la primera como un fallo del voraz
marginal.
