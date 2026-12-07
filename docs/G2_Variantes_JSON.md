# Ejecución de los casos JSON G2

Este documento describe cómo ejecutar los tres archivos JSON proporcionados para la segunda entrega. Los archivos de entrada están en `data/g2/` y se conservan con los nombres `variante_1.json`, `variante_2.json` y `variante_3.json`.

## Comando

Desde la raíz del proyecto:

```powershell
python -m red_project.cli g2-variants --input-dir data/g2 --output results/g2_variantes
```

El comando valida las estructuras de entrada, ejecuta cada escenario y escribe CSV de resumen, trazas y archivos de verificación. El estado global queda en `results/g2_variantes/verificacion_global.json`. La carpeta final se construye desde una ubicación temporal y solo se publica cuando las verificaciones pasan. Si la carpeta de salida ya contiene archivos, el comando se detiene para evitar sobrescribir resultados anteriores. Para repetir la ejecución, se recomienda indicar otra carpeta de salida.

También se puede lanzar la secuencia de pruebas y la ejecución desde Windows PowerShell 5.1:

```powershell
.\scripts\probar_variantes_g2.ps1
```

## Variante 1: costos de participación

Se construye `f(S)` como la cantidad de elementos distintos de la unión de los campos `cubre` de los nodos seleccionados. El algoritmo de aproximación usa densidad de ganancia marginal/costo y compara su resultado con el mejor nodo individual factible. Para esta instancia pequeña también se enumera el óptimo exacto entre todos los subconjuntos cuyo costo no supere `W`.

Resultados del caso suministrado:

- Selección voraz: `N01 N02 N05 N08`.
- Costo total: `12` de `W = 12`.
- Cobertura: `12` elementos distintos.
- Óptimo exacto: cobertura `12`, con la misma selección.
- Razón voraz/óptimo: `1.0`.

Salidas: `costos_resumen.csv`, `costos_traza.csv` y `costos_verificacion.txt` dentro de `variante_1_costos/`.

## Variante 2: rondas con fallas fijadas

Las fallas se aplican al inicio de la ronda indicada y son permanentes desde ese momento. No se sortean ni se usa una semilla aleatoria. La selección de hasta `k` nodos se realiza sobre los nodos que siguen activos. El reparto de ruido usa únicamente los nodos seleccionados y las diferencias sucesivas de la tabla `utilidad` como marginales. La parte del presupuesto que no se puede gastar por capacidad se transfiere a la ronda siguiente.

Se comparan dos políticas de planificación del presupuesto total `B = 15`:

- **Uniforme:** `[5, 5, 5]`.
- **Concentrada al inicio:** `[8, 5, 2]`, proporcional a los pesos `[3, 2, 1]`.

En la primera ronda las fallas dejan activos `N01` a `N08`; la selección voraz por cobertura elige `N01` a `N04`. Cada uno solo puede recibir una unidad, por lo que se gastan `4`: la política uniforme transfiere `1` y la concentrada transfiere `4` a la siguiente ronda.

| Política | Planificado | Gastado | Saldo final | Utilidad total por ronda |
|---|---:|---:|---:|---:|
| Uniforme | 15 | 15 | 0 | 355 |
| Concentrada al inicio | 15 | 15 | 0 | 334 |

La utilidad por ronda suma la cobertura obtenida en esa ronda y la utilidad del reparto. Por ello, la cobertura de un mismo grupo activo se vuelve a contar como recompensa de una ronda posterior. Las salidas están en `variante_2_rondas/`: `rondas_comparacion.csv`, `rondas_resumen.csv` y `rondas_verificacion.txt`.

## Variante 3: grafos

El grafo se interpreta como no dirigido. La validación rechaza nodos desconocidos, lazos y aristas duplicadas.

### Aditivo

Los campos `utilidad` representan la utilidad base acumulada `u_i(x)` y el arreglo `h` representa una tabla discreta de externalidad por nivel de asignación. Bajo esta interpretación, la utilidad total es:

[
F(x)=sum_i u_i(x_i)+gammasum_i d_i h(x_i),
]

donde `d_i` es el grado del nodo. Es equivalente a sumar `h(x_u)+h(x_v)` por cada arista no dirigida. Por tanto, la marginal efectiva del nodo `i` es `Δu_i(j) + γ d_i Δh(j)`. Esta interpretación generaliza el ajuste ya implementado para influencia vecinal constante; se documenta explícitamente porque el JSON proporciona `h`, pero no una ecuación separada para definir su aplicación.

Con `h = [0, 3, 5, 6]`, `B = 8` y `γ = 1`:

- Asignación: `N01:0 N02:1 N03:1 N04:1 N05:2 N06:0 N07:1 N08:1 N09:1 N10:0`.
- Utilidad base: `44`.
- Contribución aditiva del grafo: `74`.
- Utilidad total: `118`.
- La enumeración exacta también obtiene `118` y la misma asignación.

Salidas: `grafo_aditivo_resumen.csv`, `grafo_aditivo_traza.csv` y `grafo_aditivo_verificacion.txt`.

### Competencia

La función objetivo implementada es:

[
F(x)=sum_i u_i(x_i)-4gammasum_{(i,j)in E}x_i x_j,
qquad sum_i x_ile B.
]

Se comparan el voraz marginal, la enumeración exacta y un baseline de ganancia total concentrada (asigna todo el presupuesto factible a un solo nodo, eligiendo el mejor resultado total entre los nodos).

Para `B = 2` y `γ = 1`:

- **Voraz marginal:** asigna una unidad a `N09` y una a `N10`; utilidad `19`.
- **Óptimo exacto:** la misma asignación; utilidad `19`.
- **Ganancia total concentrada:** asigna dos unidades a `N09`; utilidad `18`.

Así se reproduce el contraejemplo para la política concentrada por ganancia total: obtiene `18`, frente al óptimo `19`. Es importante distinguirla del voraz marginal, que sí alcanza el óptimo en esta instancia. Las salidas son `grafo_competencia_resumen.csv`, `grafo_competencia_traza.csv`, `grafo_competencia_ganancia_total.csv` y `grafo_competencia_verificacion.txt`.

## Validaciones

Las pruebas verifican, entre otros puntos:

- que los costos y montos no superen sus presupuestos;
- que la cobertura reportada corresponda a la unión de los elementos;
- que las fallas fijadas retiren nodos antes de su ronda y no se permita asignarles recursos;
- que gasto más saldo final sea igual al presupuesto total;
- que las tablas de utilidad sean finitas, no decrecientes y discretamente cóncavas;
- que la función `h` comience en cero y sea no decreciente y discretamente cóncava;
- que el reparto aditivo concuerde con la enumeración exacta;
- que, en competencia, la utilidad exacta no sea menor que la de cada heurística.

Para ejecutar toda la suite:

```powershell
python -m unittest discover -s tests -v
```

La suite contiene 42 pruebas automatizadas. El comando imprime los resultados por variante y termina con código distinto de cero si alguna verificación falla.
