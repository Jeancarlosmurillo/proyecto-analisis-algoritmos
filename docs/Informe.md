# Informe: reparto de presupuesto y selección de participantes en una red

## 1. Introducción

El proyecto estudia dos problemas de optimización sobre una red de `N` nodos:

1. **Reparto de presupuesto:** distribuir un presupuesto entero `B` entre los nodos con utilidades crecientes y cóncavas.
2. **Selección de participantes:** escoger un subconjunto de hasta `k` nodos para maximizar una utilidad de cobertura submodular.

El primer problema admite una solución exacta eficiente. El segundo contiene como caso particular a Maximum Coverage, por lo que su versión de optimización es NP-difícil. Para el segundo se implementan una referencia exacta por fuerza bruta y un algoritmo voraz con garantía de aproximación bajo las hipótesis adecuadas. También se implementan las tres variantes obligatorias: costos de participación, fallos entre rondas y externalidades de vecindad.

## 2. Formalización del problema

### 2.1 Parte I: reparto óptimo del presupuesto

**Tamaño de la entrada.** `n = N`, el número de nodos que participan en la ronda. Los parámetros son el presupuesto entero `B` y, para cada nodo `i`, el número de unidades disponibles `m_i`. Si `ℓ_i(j)` denota el número de bits de `Δ_i(j)` y `ℓ(B)` el de `B`, la representación ocupa `Θ(N + Σ_i m_i + Σ_{i,j} ℓ_i(j) + log(B + 1))`. En el modelo word-RAM se toma `ℓ_i(j) = O(1)` y la cota se simplifica a `Θ(N + Σ_i m_i + log(B + 1))`.

**Entrada.** Para cada nodo `i`, una secuencia de ganancias marginales `Δ_i(1), ..., Δ_i(m_i)`; un presupuesto entero `B ≥ 0`.

**Salida.** Una asignación `(x_1, ..., x_N)` y la utilidad total `Σ_i u_i(x_i)`.

**Objetivo.** Maximizar `Σ_i u_i(x_i)`, donde `u_i(x_i) = Σ_{j=1..x_i} Δ_i(j)`.

**Restricciones.** `0 ≤ x_i ≤ m_i`, `Σ_i x_i ≤ B`, `Δ_i(j+1) ≤ Δ_i(j)` (concavidad discreta) y `Δ_i(j)` finita y no negativa.

### 2.2 Parte II: selección de participantes

**Tamaño de la entrada.** `n = N`, el número total de nodos candidatos, y el cupo `k`, con `0 ≤ k < N`. Si cada elemento de `U` se codifica con `log |U|` bits, una representación explícita de las `N` listas ocupa `Θ(N + Σ_i |C_i| · log |U| + log(N + 1) + log(k + 1))` bits. En el modelo word-RAM, esto se expresa como `Θ(N + Σ_i |C_i| + log(k + 1))`. El enunciado considera `k < N`; la implementación acepta además `k = N` como extensión natural del caso de seleccionar todos los nodos.

**Entrada.** Un universo `U`, una colección de conjuntos `C_i ⊆ U` para `i = 1..N`, y un entero `k`.

**Salida.** Un subconjunto `S ⊆ {1, ..., N}` con `|S| ≤ k`.

**Objetivo.** Maximizar `f(S) = |⋃_{i ∈ S} C_i|`.

**Propiedades.** `f` es no negativa, monótona y submodular.

### 2.3 Escenario integrado por rondas

La red entrena durante `T` rondas. En cada ronda se selecciona un subconjunto de nodos activos y se reparte un presupuesto entre los seleccionados. Entre rondas, cada nodo puede fallar con probabilidad `p`. La utilidad total es la suma de la cobertura seleccionada y la utilidad del reparto en cada ronda.

## 3. Parte I: algoritmo exacto y análisis

### 3.1 Algoritmo voraz con cola de prioridad

Se inserta en un montículo la primera marginal disponible de cada nodo. En cada iteración se extrae la mayor marginal, se asigna esa unidad y se inserta la siguiente marginal del mismo nodo. El procedimiento termina al usar `B` unidades o cuando no quedan unidades disponibles. La implementación está en `red_project/allocation.py`, función `greedy_allocate`.

### 3.2 Corrección por intercambio

Considérese una solución factible que contiene una unidad con marginal `a`, mientras existe una unidad disponible con marginal `b ≥ a`. Intercambiar la unidad de marginal `a` por la de marginal `b` no disminuye la utilidad. Repitiendo el intercambio se obtiene una solución formada por las mayores marginales factibles.

La concavidad garantiza que las marginales de un nodo aparecen en orden no creciente. Por tanto, si una marginal posterior está disponible, todas sus predecesoras ya fueron elegidas. La cola de prioridad representa exactamente la siguiente elección factible de cada nodo. Cada extracción es segura y el algoritmo termina con una solución óptima.

La cobertura de las pruebas se describe en el Manual técnico, sección 4.4; el apéndice A de este informe presenta sus nombres y objetivos. Las pruebas comprueban propiedades de la implementación, pero no forman parte de la demostración por intercambio.

### 3.3 Deducción de `T(N, B)`

Sea `M = Σ_i m_i` el número total de marginales de entrada. La implementación valida que los valores sean finitos y no negativos y que cada fila sea no creciente; esta validación recorre las `M` marginales. Luego construye la lista de primeras marginales y la lista de cantidades asignadas, operaciones de costo `O(N)`, y aplica `heapify`, también en `O(N)`. El análisis completo queda así:

1. **Validación:** `O(M)`.
2. **Inicialización del heap:** `O(N)`.
3. **Asignaciones:** se procesan como máximo `min(B, M)` unidades. Cada extracción y posible inserción cuesta `O(log N)`; para cubrir también `N ≤ 1`, se puede escribir `log(max(N, 2))`.
4. **Total:** `T(N, B, M) = O(M + N + min(B, M) · log(max(N, 2)))`. La cota más sencilla `O(M + N + B log(max(N, 2)))` también es válida.
5. **Espacio auxiliar:** el montículo y el vector de asignaciones ocupan `O(N)`, sin contar las marginales de entrada ni una traza opcional de hasta `min(B, M)` pasos.

**Nota sobre la representación.** En esta implementación, las `M` marginales se reciben explícitamente como listas. Como se procesan como máximo `min(B, M)` unidades y la validación recorre `M` valores, la cota es polinómica en el tamaño de esa representación. Si las marginales se describieran de forma compacta y `M` no formara parte explícita de la entrada, la dependencia de `B` tendría que analizarse de nuevo y podría dar lugar a una cota pseudo-polinomial.

## 4. Parte II: NP-dureza y aproximación

### 4.1 NP-dureza por reducción desde Maximum Coverage

Una instancia de Maximum Coverage contiene un universo `U`, una colección de subconjuntos `C_1, ..., C_N` y un entero `k`. Se busca seleccionar como máximo `k` subconjuntos que cubran el mayor número de elementos. Su versión de decisión pregunta si existe una selección de a lo sumo `k` subconjuntos cuya cobertura tenga tamaño al menos `q`.

**Transformación.** Dada una instancia de Maximum Coverage:

1. Crear un nodo `v_i` por cada subconjunto `C_i`.
2. Asociar al nodo `v_i` exactamente el conjunto `C_i`.
3. Mantener el mismo valor `k`.
4. Definir la utilidad como `f(S) = |⋃_{v_i ∈ S} C_i|`.
5. En la versión de decisión, mantener también el umbral `q`.

La transformación solo copia los conjuntos y sus índices. La instancia construida es una red con `N` nodos, sin aristas, donde el nodo `v_i` está etiquetado por `C_i`; se conservan `k` y `q`. Su tiempo es `O(N + Σ_i |C_i|)` y su tamaño es polinómico respecto de la entrada original.

**Ida (⇒).** Sea `I ⊆ {1, ..., N}` una solución de la instancia original con `|I| ≤ k` y cobertura `|⋃_{i∈I} C_i| ≥ q`. Se construye `S = {v_i : i ∈ I}`. Entonces `|S| = |I| ≤ k` y `f(S) = |⋃_{v_i∈S} C_i| = |⋃_{i∈I} C_i| ≥ q`. Así, toda solución de origen produce una solución destino del mismo valor.

**Vuelta (⇐).** Sea `S` una selección de nodos de la instancia construida con `|S| ≤ k` y `f(S) ≥ q`. Se define `I = {i : v_i ∈ S}`. Entonces `|I| = |S| ≤ k` y `|⋃_{i∈I} C_i| = f(S) ≥ q`. Así, toda solución destino produce una solución de origen del mismo valor.

**Preservación de la respuesta.** Las dos direcciones anteriores prueban que existe una solución de Maximum Coverage de valor al menos `q` si y solo si existe una selección de nodos de valor al menos `q`. La correspondencia no depende de un ejemplo concreto: vale para toda selección.

**Conclusión.** Si existiera un algoritmo polinomial que resolviera óptimamente la selección general, se podría resolver Maximum Coverage en tiempo polinomial, lo que implicaría `P = NP`. La NP-dureza se refiere a la familia general de instancias; una instancia fija no es NP-difícil. El reparto de la Parte I y la referencia exacta para `k` fijo son polinómicos; la dureza proviene del componente de selección. Además, la versión de decisión pertenece a NP: dado un conjunto de nodos se verifica en tiempo polinomial su tamaño y su cobertura. Por ello es NP-completa.

### 4.2 Algoritmo voraz y cota `1 - 1/e`

`greedy_select` comienza con `S = ∅`. En cada paso evalúa cada nodo no seleccionado, calcula su ganancia marginal y agrega el nodo de mayor ganancia. Para una función no negativa, monótona y submodular con restricción de cardinalidad, el teorema de Nemhauser, Wolsey y Fisher (1978) establece:

`f(S_greedy) ≥ (1 - 1/e) · f(S*) ≈ 0.632 · f(S*)`.

Para `k ≥ 1`, el análisis de Nemhauser, Wolsey y Fisher da la cota finita `1 - (1 - 1/k)^k`, que es al menos `1 - 1/e`; `k = 0` es el caso trivial de devolver el conjunto vacío. La cota es una garantía teórica, no una igualdad: las instancias concretas pueden producir una razón mayor. Para Maximum Coverage, Feige (1998) demuestra además que no existe una aproximación polinomial con factor estrictamente superior a `1 - 1/e` salvo que `P = NP`, en el sentido asintótico de su resultado. Esta es una cota de dureza del problema, no la demostración de la garantía del algoritmo implementado.

### 4.3 Deducción de `T(N, k)`

En cada uno de los `k` pasos se evalúan a lo sumo `N` nodos. Sea `c_f` el costo completo de construir y evaluar la utilidad de un conjunto candidato; el costo es `O(N · c_f)` por paso y `T(N, k) = O(N · k · c_f)`. Para Maximum Coverage, formar el conjunto candidato y recorrer las coberturas de hasta `k` nodos cuesta `O(k + Σ_{i∈S}|C_i|)`. Si cada cobertura tiene a lo sumo `d` elementos, entonces `c_f = O(k(d+1))` y `T(N,k) = O(N·k²(d+1))`. En los experimentos se fija `k = 10` y `d = 5`, de modo que este costo por evaluación es constante respecto de `N` y la pendiente esperada es 1; la afirmación `T(N,k) = O(N·k)` solo describe el número de evaluaciones cuando `k` y el costo de cada evaluación permanecen acotados.

### 4.4 Referencia exacta

`brute_force_select` enumera las `C(N, k)` combinaciones de `k` nodos y conserva la de mayor utilidad. Su costo es `O(C(N, k) · c_f)` y solo se usa en instancias pequeñas. Para `k = 0` devuelve el conjunto vacío.

## 5. Variantes obligatorias

### 5.1 Costos de participación (Budgeted Maximum Coverage)

En Budgeted Maximum Coverage se busca un subconjunto `S` de nodos que maximice `f(S) = |⋃_{i∈S} C_i|`, sujeto a `Σ_{i∈S} c_i ≤ L`, donde cada costo `c_i` es positivo y `L` es el presupuesto. No hay una restricción de cardinalidad fija. La función de cobertura es no negativa, monótona y submodular.

`greedy_budgeted_select` elige repetidamente el nodo factible con mayor cociente entre ganancia marginal y costo; al terminar, compara esa selección con el mejor nodo individual factible. Este procedimiento corresponde al algoritmo modificado de Khuller, Moss y Naor (1999), que garantiza `1/2 · (1 - 1/e) ≈ 0.316` (teorema 3). El informe cita ese resultado, pero no reproduce su demostración completa. El mismo trabajo presenta una mejora a `1 - 1/e` mediante enumeración de subconjuntos; esa enumeración no está implementada aquí, así que esa garantía más fuerte no se atribuye al código.

**Eficiencia.** En cada iteración se filtran hasta `N` candidatos y se calcula la ganancia marginal de los factibles. Hay como máximo `N` iteraciones. Si `c_f` es el costo de calcular una ganancia marginal por diferencia de conjuntos, el costo es `O(N² · (1 + c_f))`; validar costos y comparar los singletones requiere además examinar los `N` candidatos. En el experimento, cada cobertura tiene 10 elementos, por lo que `c_f` permanece acotado respecto de `N` y el modelo medido es cuadrático.

### 5.2 Fallos entre rondas

`select_over_rounds` ejecuta una selección voraz entre los nodos activos en cada ronda. Al final de cada ronda, cada nodo activo puede retirarse según una probabilidad de fallo independiente; la semilla permite reproducir esa secuencia. La utilidad total es la suma de las utilidades de las rondas. Cada ronda ordena los nodos activos y actualiza el conjunto, además de hacer las evaluaciones voraces; por ello, el costo es `O(T · (N log(max(N, 2)) + (N · k + 1) · c_f))`.

### 5.3 Externalidades de vecindad

Se ofrecen dos modelos:

- **Selección:** `neighborhood_utility` suma a la utilidad base una influencia por los vecinos afectados. Ese término de cobertura vecinal es monótono y submodular cuando `influence ≥ 0`; la suma conserva esas propiedades si también las tiene la utilidad base. La función acepta una utilidad base general y no verifica dichas hipótesis, por lo que la garantía del greedy no se aplica automáticamente.
- **Reparto:** `neighborhood_marginals` añade `influence · grado(i)` a cada marginal del nodo `i`. Si las marginales originales son no crecientes, sumar una constante por fila conserva la concavidad discreta. El ajuste y la validación de la adyacencia cuestan `O(M + E)`, donde `M = Σ_i m_i` y `E` es el número de incidencias de vecindad; el reparto validado cuesta `O(M + N + B log(max(N, 2)))`. Por tanto, el costo conjunto es `O(M + E + N + B log(max(N, 2)))`.

### 5.4 Escenario integrado

`run_scenario` integra selección y reparto en `T` rondas con fallos. En cada ronda ordena los nodos activos, selecciona con `greedy_select`, reparte entre los nodos elegidos con `greedy_allocate` y actualiza el conjunto activo. Si `M = Σ_i m_i` es el total de marginales de entrada, una cota superior del costo es `O(T · (N log(max(N, 2)) + N · k · c_f + M + B log(max(N, 2))))`; el término `M` cubre la validación de las filas entregadas al reparto.

### 5.5 Supuestos, límites y garantías

La siguiente tabla separa lo que se asume, lo que se demuestra y lo que solo se observa experimentalmente.

| Elemento | Tipo | Alcance |
|---|---|---|
| `Δ_i(j)` finitas, no negativas y no crecientes | Supuesto | Habilita la optimalidad del reparto por intercambio |
| Marginales representadas explícitamente | Modelo de entrada | `M` pertenece al tamaño de entrada; la cota implementada es polinómica en `M` y `N` |
| `f(S)` no negativa, monótona y submodular | Supuesto | La cota `1 - 1/e` requiere además restricción de cardinalidad |
| Costos positivos y presupuesto real | Supuesto | La cota aplicable es `1/2·(1 - 1/e)` |
| Fallos independientes con probabilidad `p` | Supuesto del escenario | No se demuestra optimalidad del escenario |
| Influencia aditiva de los vecinos | Supuesto del modelo | La variante de vecindad no hereda automáticamente la cota submodular |
| Instancias sintéticas y semillas deterministas | Límite operativo | Los tiempos dependen de la máquina y del intérprete |
| Fuerza bruta `O(C(N,k))` | Límite operativo | Solo se usa como referencia en instancias pequeñas |

## 6. Validación experimental

### 6.1 Metodología

Los experimentos generales de selección y reparto generan instancias sintéticas con semillas deterministas, miden el tiempo con `time.perf_counter` y repiten cada configuración 20 veces. Para contrastar el crecimiento se ajusta un factor de escala constante por mínimos cuadrados entre los tiempos medios y la función teórica. Cuando el modelo es una ley de potencia también se estima la pendiente empírica en escala log-log.

La campaña G2 se ejecutó por separado mediante `run_g2_experiment_v2`. Sus variantes de costos y rondas tienen 10 repeticiones por configuración. El experimento de grafo aditivo tiene 30 repeticiones por presupuesto y 30 mediciones de línea base con `B = 0`. En esta última variante se reutiliza, dentro de cada repetición, la misma instancia para todos los presupuestos y para su línea base; así, el incremento de tiempo se compara sobre instancias emparejadas.

Para cada variante se conserva el procedimiento de ajuste correspondiente a su modelo. Los valores de `R^2` describen qué tan bien las predicciones del ajuste representan las observaciones de esta campaña; no demuestran por sí solos una cota asintótica. Los tiempos dependen del equipo y de la carga del sistema.

En los resultados generales se reportan:

- la pendiente empírica en escala log-log cuando `T(n)` es una ley de potencia;
- el coeficiente de determinación `R^2` entre la medición y la curva teórica escalada;
- el error relativo medio y máximo.

### 6.2 Crecimiento medido frente a teoría

| Experimento | Tamaños | `T(n)` teórica | Pendiente empírica | Pendiente teórica | `R^2` |
|---|---|---|---|---|---|
| `selection_exact` | `n = 12..20`, `k = 5` | `C(n, k)` | 5.862 | 5 | 0.9996 |
| `selection_greedy` | `n = 100..1600`, `k = 10` | `n · k` | 0.994 | 1 | 0.9998 |
| `allocation_n` | `n = 100..1600`, `B = 20000` | `n + B log2 n` (modelo del heap) | no aplica | no aplica | 0.9625 |
| `allocation_b` | `B = 10000..160000`, `n = 200` | `n + B log2 n` (modelo del heap) | 1.048 | 1 | 0.9973 |

Los errores relativos absolutos medios fueron: 1.8% para `selection_exact`, 1.3% para `selection_greedy`, 3.2% para `allocation_n` y 7.4% para `allocation_b`. Los máximos fueron 3.4%, 2.4%, 4.1% y 14.2%, respectivamente.

La pendiente empírica de `selection_exact` es ligeramente superior a `k = 5` porque el rango es finito y hay términos de orden inferior; la curva `C(n, k)` escalada reproduce la medición con `R^2 = 0.9996`. En `allocation_n` la función no es una ley de potencia, por eso se reporta `R^2` frente a la fórmula explícita en lugar de una pendiente log-log. La expresión `n + B log₂(n)` de los ajustes generales describe el costo del heap; el tiempo medido por `greedy_allocate` también incluye la validación de las `M` marginales. La cota para la función completa es `O(M + N + min(B,M) log(max(N,2)))`, explicada en la sección 3.3. Los resultados y ajustes históricos de esta tabla se conservan sin recalcular. Estos experimentos generales son distintos de la campaña G2 que se presenta a continuación.

#### 6.2.1 Campaña oficial G2

La campaña oficial está identificada por la ruta `results/g2_experimentos_oficial_v2/`. El archivo `manifest.json` registra el estado `completed`, las fechas de inicio y finalización, el comando, los parámetros, el entorno de ejecución, el estado de Git, los hashes SHA-256 del código fuente y la lista de artefactos generados con sus tamaños y hashes. El manifiesto reporta Python 3.13.13, Matplotlib 3.11.2 y el commit `78b04d330c7277601b9573c4d56f403aa1b5e434`. El árbol de trabajo estaba modificado al iniciar la campaña; por tanto, el SHA identifica el commit de base, pero no significa que todo el código ejecutado estuviera en un árbol limpio. Los hashes de `red_project/cli.py` y `red_project/experiments.py` también quedan registrados para identificar las versiones locales utilizadas.

##### 6.2.1.1 Variante de costos

La variante mide la selección con costos para cinco tamaños de entrada. Se realizaron 10 repeticiones por tamaño. Cada nodo tiene 10 elementos de cobertura, los costos se generan en el intervalo entero `[1, 10]` y el presupuesto es `max(5, n // 10)`. El modelo de contraste fue cuadrático en `n`, con costo de evaluación de utilidad acotado en esta configuración experimental.

| `n` | Repeticiones | Tiempo medio (s) | Desviación estándar (s) |
|---:|---:|---:|---:|
| 100 | 10 | 0.000359 | 0.000027 |
| 200 | 10 | 0.001537 | 0.000153 |
| 400 | 10 | 0.006733 | 0.000816 |
| 800 | 10 | 0.028114 | 0.001890 |
| 1600 | 10 | 0.112369 | 0.003791 |

La pendiente empírica fue `2.076982`, frente a la pendiente teórica `2`, con `R^2 = 0.99998467`. En este rango, el ajuste cuadrático escalado sigue de cerca los tiempos observados. La pendiente y el coeficiente de determinación son evidencia experimental para estas instancias y parámetros, no una demostración de la complejidad.

##### 6.2.1.2 Variante por rondas

La cantidad de nodos, el cupo y el presupuesto total se mantuvieron en `N = 200`, `k = 10` y `B = 4000`; se varió el número de rondas `T`. Se hicieron 10 repeticiones por valor de `T`. La probabilidad de fallo fue `p = 0`, por lo que estas mediciones estudian el crecimiento del costo con el número de rondas y no el efecto experimental de los fallos.

| `T` | Repeticiones | Tiempo medio (s) | Desviación estándar (s) |
|---:|---:|---:|---:|
| 10 | 10 | 0.068828 | 0.003149 |
| 20 | 10 | 0.135947 | 0.003672 |
| 40 | 10 | 0.277822 | 0.016959 |
| 80 | 10 | 0.546328 | 0.018253 |
| 160 | 10 | 1.076182 | 0.029477 |

La pendiente empírica respecto de `T` fue `0.994029`, frente a la pendiente teórica `1`, y el ajuste reportó `R^2 = 0.99982592`. El modelo registrado en el CSV es `T · (N·k + N + B log₂(N))`; la implementación también ordena los nodos activos en cada ronda, con costo `O(N log N)`. Como `N = 200` se mantuvo fijo, ese trabajo también se repite proporcionalmente a `T`, aunque no aparezca en la expresión ajustada. Los valores concuerdan con un crecimiento aproximadamente lineal en `T` bajo los parámetros fijados; no permiten concluir cómo cambia el tiempo cuando `p > 0`.

##### 6.2.1.3 Variante de grafo aditivo

Se fijó `n = 200` y se procesaron 240 000 valores marginales en un grafo anillo de grado 2, con influencia vecinal `0.2`. Se midieron cinco presupuestos, con 30 repeticiones por presupuesto y 30 líneas base con `B = 0`. La línea base recorre las mismas etapas de preparación y validación que las mediciones con presupuesto positivo. El modelo ajustado fue:

`t(B) = t₀ + c · B · log₂(n)`.

`t₀` es la media de las 30 líneas base. Para cada medición con presupuesto positivo se define `x = B · log₂(n)` y el incremento emparejado `Δt = t_observado − t_base`. El coeficiente se obtiene por mínimos cuadrados a través del origen sobre esos incrementos: `c = Σ(x · Δt) / Σ(x²)`. El `R²` se calcula comparando los tiempos totales medios observados por presupuesto con las predicciones totales `t₀ + c · x`; no se impone un signo a `c` ni un valor mínimo de `R²`.

La línea base media fue `t₀ = 0.035581833 s`, con desviación estándar de `0.001692973 s`. El coeficiente estimado fue `c = 5.700330618 × 10⁻⁸` segundos por unidad de `B · log₂(n)`. El `R²` entre los tiempos totales medios observados y las predicciones totales fue `0.98642329`.

| Presupuesto `B` | Tiempo observado medio (s) | Desviación estándar (s) | Predicción (s) | Residuo medio (s) |
|---:|---:|---:|---:|---:|
| 5 000 | 0.037163 | 0.001817 | 0.037760 | −0.000597 |
| 10 000 | 0.039771 | 0.001757 | 0.039939 | −0.000168 |
| 20 000 | 0.042517 | 0.001639 | 0.044296 | −0.001780 |
| 40 000 | 0.050828 | 0.001937 | 0.053011 | −0.002183 |
| 80 000 | 0.072034 | 0.003363 | 0.070440 | 0.001595 |

El tiempo observado aumenta con el presupuesto en las configuraciones medidas. El modelo explica buena parte de esa variación y conserva residuos tanto negativos como positivos; el `R²` cuantifica el ajuste para estos cinco presupuestos y no constituye una prueba de complejidad. La separación entre `t₀` y el término incremental permite describir el costo medido de preparación y validación junto con el costo asociado al reparto.

##### 6.2.1.4 Gráficas oficiales

La primera figura reúne las mediciones de costos y rondas; la segunda muestra los tiempos del grafo aditivo junto con las predicciones del modelo.

![Tiempos medidos y ajustes de las variantes G2 de costos y rondas](../results/g2_experimentos_oficial_v2/g2_times.png)

![Tiempos medidos, desviación estándar y modelo del grafo aditivo](../results/g2_experimentos_oficial_v2/g2_grafo_aditivo_v2/g2_grafo_aditivo.png)

##### 6.2.1.5 Archivos y trazabilidad de la campaña

La carpeta `results/g2_experimentos_oficial_v2/` conserva los resultados de esta ejecución. En su raíz están `g2_times.csv`, `g2_summary.csv`, `g2_growth_fit.csv`, `g2_times.png` y `manifest.json`. La subcarpeta `g2_grafo_aditivo_v2/` contiene `g2_grafo_aditivo_baseline.csv`, `g2_grafo_aditivo_times.csv`, `g2_grafo_aditivo_summary.csv`, `g2_grafo_aditivo_fit.csv` y `g2_grafo_aditivo.png`. El CSV de mediciones conserva los registros individuales; los archivos de resumen y ajuste contienen las medias, desviaciones, predicciones, residuos y parámetros agregados.

El manifiesto permite relacionar los resultados con el comando, el entorno y las versiones de código registrados. Como el estado de Git era sucio, la campaña debe interpretarse junto con los hashes locales de código incluidos en el manifiesto y no solo con el commit de base.

### 6.3 Calidad de la aproximación

La razón `greedy / óptimo` en la selección exacta fue:

| `n` | 12 | 14 | 16 | 18 | 20 |
|---|---|---|---|---|---|
| Razón media | 0.971 | 0.955 | 0.977 | 0.952 | 0.960 |
| Desviación | 0.023 | 0.031 | 0.024 | 0.022 | 0.034 |

En estas instancias, las razones observadas superan `1 - 1/e ≈ 0.632`. Esto describe la muestra evaluada; no verifica por experimentación la garantía para todas las entradas. La validez general de la cota depende de las hipótesis de monotonía y submodularidad y de la restricción de cardinalidad. La gráfica `results/approximation.png` muestra las razones observadas y la línea de referencia.

### 6.4 Resultados generados

Los experimentos generales producen `results/times.csv`, `results/summary.csv`, `results/growth_fit.csv`, `results/times.png`, `results/allocation_times.png` y `results/approximation.png`. Las gráficas comparan la medición con la curva teórica escalada. La campaña G2 produce por separado los archivos enumerados en la sección 6.2.1.5.

### 6.5 Caso docente `entrada_G2`

El archivo original de la profesora no estaba disponible en el repositorio. Para no dejar el corte incompleto, se incluye `data/entrada_G2.txt`, una instancia de **15 nodos** con el contrato documentado en el Manual técnico. Si se obtiene el archivo original, basta reemplazarlo y ejecutar el mismo comando.

```powershell
python -m red_project.cli case --input data/entrada_G2.txt --output results/caso_docente
```

La instancia de ejemplo usa `n = 15`, `k = 4`, `B = 20`, presupuesto con costos `C = 12`, `3` rondas, probabilidad de fallo `0.15` y semilla `2026`. Los resultados obtenidos son:

| Resultado | Valor |
|---|---|
| Nodos seleccionados | `0, 2, 4, 6` |
| Utilidad de selección (greedy) | `20.0` |
| Utilidad exacta | `20.0` |
| Razón de aproximación | `1.0` |
| Selección con costos | `0, 2, 4, 6, 7, 10, 11` |
| Utilidad con costos | `28.0` |
| Costo usado | `11.0 ≤ 12` |
| Unidades repartidas | `20` |
| Utilidad del reparto | `74.2` |
| Utilidad total del escenario | `257.9` |
| Verificación | `RESULTADO: OK` |

Los tiempos medidos en la última ejecución fueron aproximadamente `0.08 ms` para la selección voraz, `1.11 ms` para la referencia exacta, `0.07 ms` para la selección con costos, `0.06 ms` para el reparto y `0.20 ms` para el escenario; `tiempo.csv` conserva los valores exactos. Son valores ilustrativos y dependen del equipo y de la ejecución.

La ejecución genera `results/caso_docente/resumen.csv`, `tiempo.csv` con la columna `input = entrada_G2`, `seleccion_traza.csv`, `ganancias_marginales.csv`, `reparto_traza.csv`, `escenario.csv`, `verificacion.txt` y `verificacion.csv`. El bloque `verificacion.txt` comprueba la cardinalidad, el presupuesto, los topes por nodo, la cobertura recalculada, la utilidad recalculada, la consistencia de las trazas, la cota de aproximación, la factibilidad del escenario y la finitud de los valores. El resultado final es `RESULTADO: OK`.

## Apéndice A. Pruebas automatizadas

Las pruebas se ejecutan con `python -m unittest discover -s tests -v`. La tabla incluye las pruebas principales de los algoritmos, el caso docente y la integración G2; son verificaciones de implementación y no sustituyen las demostraciones teóricas.

| Prueba | Qué verifica |
|---|---|
| `test_allocation_is_optimal` | Asignación óptima en el ejemplo base |
| `test_allocation_matches_brute_force_on_random_instances` | Coincidencia con fuerza bruta en 30 instancias |
| `test_allocation_boundary_and_validation` | Presupuesto cero, exceso de unidades y errores de entrada |
| `test_greedy_matches_exact_on_small_coverage` | Greedy y exacto coinciden en cobertura pequeña |
| `test_coverage_is_monotone_and_submodular` | Monotonía y submodularidad de `f` |
| `test_budgeted_selection_is_feasible` | Factibilidad y validaciones de la variante con costos |
| `test_budgeted_greedy_respects_cited_bound` | Cota `1/2·(1 - 1/e)` en 40 instancias |
| `test_zero_cardinality_selection` | Caso `k = 0` y cardinalidad inválida |
| `test_round_failures_and_reproducibility` | Fallos entre rondas y reproducibilidad por semilla |
| `test_neighborhood_influence_includes_selected_neighbors` | Externalidades de vecindad y validaciones |
| `test_neighborhood_marginals_preserve_concavity_and_optimality` | Concavidad y optimalidad del reparto con vecindad |
| `test_scenario_integrates_selection_and_allocation` | Integración del escenario y sus restricciones |
| `test_growth_helpers` | Pendiente log-log y `R^2` |
| `test_agg_plot_generation_does_not_require_tk` | Generación real de PNG con backend Agg y sin importar Tk |
| `test_g2_budgeted_trace_and_control` | Traza y control de la variante de costos |
| `test_g2_rounds_carryover_and_comparison` | Comparación de estrategias y comportamiento entre rondas |
| `test_g2_graph_additive_and_competition` | Grafo aditivo y competencia con presupuestos |
| `test_g2_graph_additive_zero_budget_baseline` | Línea base con presupuesto cero |
| `test_g2_graph_additive_uses_paired_seeds_and_instances` | Reutilización de semillas e instancias entre presupuestos |
| `test_g2_graph_additive_model_uses_measured_baseline` | Cálculo de `t₀`, `c`, predicciones, residuos y `R^2` |
| `test_g2_graph_additive_runner_writes_versioned_outputs` | Archivos versionados de resultados del grafo aditivo |
| `test_official_g2_runner_routes_graph_only_to_v2` | Despacho exclusivo del grafo aditivo al runner v2 |
| `test_official_g2_runner_refuses_existing_outputs_before_collecting` | Protección de carpetas que ya contienen resultados |
| `test_experiment_g2_cli_keeps_output_and_repetitions_options` | Argumentos `--output` y `--repetitions` de la CLI |
| `test_growth_fit_labels_rounds_as_T_without_changing_fit` | Etiqueta `T` y conservación del ajuste de rondas |
| `test_git_snapshot_records_commit_branch_and_dirty_paths` | Registro de commit, rama y rutas locales de Git |
| `test_g2_runner_marks_collector_failure_in_manifest` | Estado y error del manifiesto ante fallo de colector |
| `test_g2_runner_records_partial_artifacts_when_graph_fails` | Registro de artefactos parciales ante fallo del grafo |
| `test_g2_runner_reports_second_manifest_write_failure` | Reporte si también falla la actualización del manifiesto |
| `test_g2_runner_requires_matplotlib_before_creating_output` | Validación de Matplotlib antes de iniciar la campaña |
| `test_case_text_parser` | Parser de texto y validaciones del caso docente |
| `test_case_json_parser` | Parser JSON equivalente |
| `test_traces_match_algorithms` | Coincidencia de trazas con los algoritmos |
| `test_case_runner_generates_artifacts_and_verifies` | Artefactos, verificación y tiempo de `entrada_G2` |

## 7. Referencias

- G. L. Nemhauser, L. A. Wolsey y M. L. Fisher. “An analysis of approximations for maximizing submodular set functions—I”. Mathematical Programming, 14, 265–294, 1978.
- S. Khuller, A. Moss y J. Naor. The budgeted maximum coverage problem. Information Processing Letters, 70, 1999, 39-45.
- U. Feige. A threshold of ln n for approximating set cover. Journal of the ACM, 45(4), 1998, 634-652.
