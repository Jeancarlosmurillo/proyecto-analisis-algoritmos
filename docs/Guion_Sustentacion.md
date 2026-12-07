# Guion de sustentación (15–20 minutos)

Este guion apoya la sustentación grupal e individual. No sustituye la defensa
oral: cada integrante debe poder explicar sin notas la reducción de NP-dureza y
la deducción de `T(n)`.

## 1. Reparto sugerido del tiempo

| Minutos | Bloque | Idea central |
|---|---|---|
| 0–2 | Introducción y formalización | Definir `n`, entrada, salida y objetivo de cada parte |
| 2–6 | NP-dureza | Reducción desde Maximum Coverage paso a paso |
| 6–10 | Reparto exacto | Voraz con montículo, intercambio y `T(N,B)=O(N+B log N)` |
| 10–13 | Aproximación | Voraz submodular, `T(N,k)=O(N·k²·d)` y cota `1-1/e` |
| 13–16 | Validación experimental y caso docente | Medido vs. teoría, `R^2`, pendientes, razón y `entrada_G2` |
| 16–19 | Variantes | Costos (`1/2(1-1/e)`), fallos por rondas y vecindad |
| 19–20 | Conclusiones | Qué se demostró y qué se validó empíricamente |

## 2. Formalización que hay que decir de memoria

- **Parte I:** `n = N` nodos; entrada `B`, `Δ_i(j)`; salida `(x_1..x_N)` y
  utilidad; objetivo maximizar `Σ u_i(x_i)` con `0 ≤ x_i ≤ m_i`, `Σ x_i ≤ B` y
  marginales no crecientes.
- **Parte II:** `n = N` nodos y cupo `k`; entrada `C_i ⊆ U`; salida `S` con
  `|S| ≤ k`; objetivo maximizar `f(S)=|⋃ C_i|`; `f` es no negativa, monótona y
  submodular.

## 3. Reducción de NP-dureza (defensa sin notas)

1. Partir de una instancia de Maximum Coverage: universo `U`, conjuntos
   `C_1..C_N`, entero `k`.
2. Crear un nodo `v_i` por cada `C_i` y asignarle exactamente `C_i`.
3. Mantener el mismo `k` y definir `f(S)=|⋃_{v_i∈S} C_i|`.
4. Verificar que `|⋃_{i∈I} C_i| = f({v_i : i∈I})` para todo `I`.
5. Conclusión: una solución de Maximum Coverage de valor `≥ q` existe si y solo
   si existe una selección de nodos de valor `≥ q`. La transformación es
   polinómica, así que la selección general es NP-difícil. La versión de
   decisión está en NP y por tanto es NP-completa.

## 4. Deducción de `T(N,B)` (defensa sin notas)

1. Inicialización con `heapify`: `O(N)`.
2. Como máximo `B` extracciones, cada una `O(log N)`.
3. Cada extracción puede insertar la siguiente marginal: otro `O(log N)`.
4. Total: `O(N) + B·O(log N) = O(N + B log N)`.
5. Espacio: `O(N)` entradas en el montículo.

## 5. Cotas y variantes

- Cardinalidad: `f(S_greedy) ≥ (1-1/e)·f(S*) ≈ 0.632·f(S*)` (Nemhauser,
  Wolsey y Fisher, 1978). Se verifica en los datos: razones entre 0.95 y 0.98.
- Costos: el greedy modificado de Khuller, Moss y Naor (1999) garantiza
  `1/2·(1-1/e) ≈ 0.316`. La cota `1-1/e` requiere enumeración parcial.
- Fallos por rondas: `T·O(N·k·c_f)`.
- Vecindad: modelo experimental; no recibe automáticamente la cota submodular.
  En reparto, cada unidad del nodo `i` aporta `influence` a sus vecinos y
  conserva la concavidad.

## 6. Validación experimental: qué mostrar

- `results/times.png`: selección exacta y voraz, medido vs. `C(n,k)` y `n·k`.
- `results/allocation_times.png`: reparto variando `n` y variando `B`, medido
  vs. `n + B log2 n`.
- `results/growth_fit.csv`: pendientes empíricas y `R^2`.
- `results/approximation.png`: razón Greedy/óptimo y línea `1-1/e`.
- `results/caso_docente/`: resumen, tiempos, trazas y verificación del caso de
  15 nodos; `verificacion.txt` termina en `RESULTADO: OK`.

Mensaje clave: las pendientes empíricas coinciden con las teóricas y `R^2` es
alto; los errores relativos medios están entre 1% y 8%. En el caso docente, la
selección voraz y el exacto coinciden, el reparto respeta el presupuesto y la
verificación automática pasa.

## 7. Preguntas probables y respuestas breves

- **¿Por qué el reparto es polinomial y la selección no?** Porque el reparto
  tiene estructura separable y cóncava; la selección contiene Maximum Coverage.
- **¿Por qué no usar fuerza bruta en el reparto?** Porque el voraz con
  montículo es exacto y mucho más eficiente.
- **¿La cota `1-1/e` aplica a las variantes?** No automáticamente. En costos se
  usa `1/2(1-1/e)`; en vecindad es un modelo experimental.
- **¿Qué pasa si `k=0`?** Se devuelve el conjunto vacío y utilidad cero.
- **¿Qué pasa si `B` supera las unidades disponibles?** Se asignan todas las
  disponibles; el montículo se vacía y el algoritmo termina.
- **¿Cómo se garantiza la reproducibilidad?** Todas las instancias usan
  semillas deterministas derivadas del tamaño y la repetición.
- **¿Dónde está el caso de 15 nodos?** En `data/entrada_G2.txt`, con salida en
  `results/caso_docente/`; el bloque `verificacion.txt` resume los chequeos.
- **¿Por qué `T(N,k)` no es siempre `O(Nk)`?** Porque evaluar `f` cuesta
  `c_f=O(Σ|C_i|)`; con `d` elementos por conjunto, `T=O(N·k²·d)`. Con `k` y `d`
  fijos, se recupera `O(N)`.

## 8. Lista de verificación individual

- Explicar la reducción sin leer.
- Deducir `T(N,B)` contando operaciones.
- Justificar la optimalidad por intercambio.
- Explicar por qué `c_f` afecta la cota de la fuerza bruta.
- Interpretar una gráfica medida vs. teoría y su `R^2`.
- Distinguir la cota de cardinalidad de la cota con presupuesto.


## 9. Demostración de los archivos JSON G2

Desde la raíz del repositorio, ejecutar:

```powershell
python -m red_project.cli g2-variants --input-dir data/g2 --output results/g2_variantes
```

Explicar los resultados:

- **Costos:** el algoritmo selecciona N01, N02, N05 y N08; gasta 12 de 12 y
  cubre los 12 elementos. La referencia exacta confirma el mismo valor óptimo.
- **Rondas:** las fallas son fijas y acumulativas. Se comparan los presupuestos
  uniforme (5, 5, 5) y concentrado (8, 5, 2). El saldo no gastado por capacidad
  pasa a la siguiente ronda.
- **Grafo aditivo:** la tabla h(x) aporta externalidad según el grado del nodo:
  u_i(x_i) + gamma * grado(i) * h(x_i). Con B=8, la utilidad total es 118 y
  coincide con la enumeración exacta.
- **Competencia:** el voraz marginal obtiene 19, igual que el óptimo exacto.
  La estrategia de concentrar todo el presupuesto en un nodo obtiene 18. No
  se debe afirmar que el voraz marginal falla en estos datos.

Los archivos `*_verificacion.txt` y `verificacion_global.json` muestran los
chequeos. En Windows PowerShell 5.1, repetir suite y ejecución con
`.\scripts\probar_variantes_g2.ps1`.
