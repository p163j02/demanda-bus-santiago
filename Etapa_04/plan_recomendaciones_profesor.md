# Plan de ejecución — Recomendaciones del profesor para Etapa IV

## 1. Alcance y regla de conservación

El complemento diario y la **Fase 4 bis de Subidas laborales están implementados y ejecutados**. Se completaron también el diagnóstico de errores y un inventario local preliminar de históricos. Los puntos que necesitan certificar nuevas fuentes, fechas de publicación, feriados o meses completos siguen pendientes.

**No modificar ninguna etapa anterior.** Etapas I, II y III, sus datos, código, pruebas, notebooks y resultados quedan intactos. Las fuentes originales de `Datos/Fuentes/` tampoco se sobrescriben.

Si se necesita adaptar un archivo de Etapa III —o un helper de otra etapa—, **primero copiarlo a `Etapa_04` y trabajar únicamente sobre la copia**:

- Código de continuidad predictiva: `Etapa_04/codigo/subidas/`.
- Pruebas adaptadas: `Etapa_04/codigo/tests/`.
- Paneles nuevos o copias de trabajo: `Etapa_04/datos/paneles/`.
- Resultados nuevos: `Etapa_04/resultados/modelos/subidas/`.
- Registrar en la auditoría el archivo de origen, su SHA-256, la copia de destino y los cambios realizados.
- Revisar en las copias **todos** los `ROOT`, `ENTRADA`, `SALIDA`, imports y rutas de las pruebas. Al agregar un nivel de carpeta, cambia el cálculo de `Path(__file__).resolve().parents[...]`. Ninguna salida debe apuntar a etapas anteriores.
- No ejecutar los `main()` de Etapas II/III para producir salidas nuevas. Los CSV anteriores pueden consultarse en solo lectura; si deben transformarse, generar otro archivo en IV. No generar cachés ni otros archivos en carpetas anteriores durante la validación.
- No duplicar ni extraer ZIP/XLSX enormes para este reentrenamiento: reutilizar primero los paneles auditados. Copiar código no significa copiar métricas antiguas como resultados nuevos.

Se copiaron y adaptaron los dos scripts principales de III, sus pruebas y los dos helpers de II. `resultados/modelos/subidas/copias.json` registra origen, SHA-256 y destino; la auditoría de ejecución registra los cambios y la preservación. Los helpers de IV conservan solo lo necesario, sin sus antiguos `main()`. El póster y la presentación quedan a cargo del usuario.

## 2. Recomendaciones y decisión metodológica vigente

### Origen

Indicaciones del profesor durante Etapa III, hoja «H3 Demanda de Pasajeros», filas 18–20:

| Fila | Texto original | Interpretación acordada |
|---|---|---|
| 18 | «Recomiendo que se haga de lunes a Vier, sabado y domingo.» | Trabajar solo con laborales/lunes a viernes; descartar sábado y domingo. |
| 19 | «Identificar los feriados renunciables e irrenunciables, mediante una dummy» | Construir dos dummies a partir de fechas individuales. |
| 20 | «Hacer la demanda mensual.» | Analizar cobertura y agregados mensuales, sin presentar semanas como meses completos. |

**Indicación oral adicional, comunicada por el usuario:** si gana la media histórica, el profesor propone Ridge porque la media es básica; idealmente espera que gane Gradient Boosting. Es una preferencia académica, no evidencia de superioridad. Deben informarse por separado el ganador por métricas y cualquier elección académica distinta.

Las capturas originales están en `recomendaciones/recomendaciones.jpeg` y `recomendaciones/modelo_tablas.jpeg`.

### Dos líneas de trabajo, sin mezclar objetivos

1. **Principal: continuidad predictiva con Subidas de Etapa III.** Mantener fuente, medida, sectores y franjas de 30 minutos; filtrar `tipo_dia == "LABORAL"` y reentrenar media histórica, último observado, Ridge y Gradient Boosting. Comparar versión anterior y nueva sobre las mismas filas laborales evaluables.
2. **Complementaria: datos diarios de Etapas ya implementados.** Mantener el panel BUS expandido y sus auditorías para estudiar fechas, cobertura, feriados y agregados observados. Eventualmente usar información histórica compatible como predictor del objetivo Subidas, no como filas adicionales del mismo objetivo.

**Esta decisión sustituye el diseño anterior de Fase 4 bis que proponía Ridge/GB sobre demanda diaria de Etapas como continuación de III.** La implementación diaria existente se conserva. No se cambia automáticamente su medida a BUS+ZP ni se comparan sus MAE/WAPE directamente con III.

El filtro laboral de Subidas es viable sin reconstruir Etapas. Los promedios `LABORAL` no identifican fechas concretas: no permiten asignarles dummies de feriados individuales ni el día exacto de semana. Para R2 se necesitan fechas reales y categorías observadas; para R3, cobertura mensual suficiente. Cambiar algoritmo no resuelve esas carencias.

## 3. Entradas, referencias y resultados de partida

### Subidas: las mismas entradas de III

III reutilizó el panel construido en II a partir de cuatro libros de Subidas, **no los ZIP diarios de Etapas**:

| Corte | Fuente original, bajo `Datos/Fuentes/Subidas/` |
|---|---|
| 2024-11 | `Subida_Paradero_Estacion_2024.11.xlsb` |
| 2025-04 | `Subida_Paradero_Estacion_2025_04_v2.xlsb` |
| 2025-11 | `Subidas_Paradero_Estacion_2025.11.xlsx` |
| 2026-04 | `Subidas_Paradero_Estacion_2026.04_v3(1).xlsx` |

Punto de entrada recomendado: `Etapa_02/resultados/panel_demanda_bus_modelo.csv`, cotejado contra `Etapa_02/resultados/panel_demanda_bus.csv`, ambos en solo lectura. Son los archivos que valida `Etapa_03/codigo/base_reproducible.py`.

- Mantener BUS, normalización geográfica/horaria y las mismas seis comunas de Oriente y diez del Sur.
- Objetivo principal: `subidas_sector`, suma sectorial de promedios de Subidas por **corte × sector × tipo de día laboral × franja**. No es demanda diaria fechada, total mensual, pasajeros únicos ni demanda corregida por evasión.
- El panel de modelado de II contiene ceros de relleno con `relleno_cero`. Conservar y auditar esa marca; no reinterpretarlos como ceros observados ni trasladar esa regla al panel diario de IV. Mantener la evaluación sobre objetivos de cobertura completa.
- Cuatro cortes no forman una serie temporal continua. Más filas horarias no equivalen a más cortes independientes.

### Código copiado/adaptado, conservado en origen

| Referencia en solo lectura | Uso de la copia en IV |
|---|---|
| `Etapa_03/codigo/base_reproducible.py` | Validación, perfil sectorial, baselines históricos y cobertura; adaptar al filtro laboral. |
| `Etapa_03/codigo/comparacion_modelos.py` | Ridge, `HistGradientBoostingRegressor`, corrección de baselines en logaritmos y origen móvil. |
| `Etapa_03/codigo/test_base_reproducible.py` | Adaptar pruebas de cobertura/temporalidad, sin reemplazar las de III. |
| `Etapa_02/codigo/pronostico_sectorial_simple.py` y `Etapa_02/codigo/analisis_sectores.py` | Helpers usados por III; copiar también si requieren cambios. Revisar dependencias transitivas e impedir escritura en origen. |
| `Etapa_03/resultados/hito_2/predicciones_modelos.csv` y `Etapa_03/resultados/hito_2/metricas_por_tipo_dia.csv` | Referencia congelada para comparar predicciones antiguas filtradas a laborales. |
| `Etapa_04/codigo/tests/` | Mantener todas las pruebas del complemento diario. |

### Métricas anteriores de III (referencia congelada)

En III ganó la media histórica por WAPE conjunto de 2025-11 + 2026-04, considerando **todos los tipos de día**:

| Método | WAPE conjunto | MAE |
|---|---:|---:|
| Media histórica | 6,954 % | 472,009 |
| Ridge (log) | 7,052 % | 478,650 |
| Gradient Boosting (log) | 7,831 % | 531,507 |
| Último observado | 9,176 % | 622,792 |

Fuente: `Etapa_03/resultados/hito_2/seleccion.json`. Gradient Boosting no ganó en ambos cortes.

La desagregación laboral de esos modelos ya entrenados muestra:

| Corte | Media histórica | Ridge | Gradient Boosting |
|---|---:|---:|---:|
| 2025-11 | 4,19 % | 3,88 % | 5,93 % |
| 2026-04 | 5,37 % | 5,14 % | 2,86 % |

**Esos modelos se entrenaron incluyendo otros tipos de día.** Esta tabla no demuestra el resultado de entrenar solo con laborales. GB sí mejoró algunas evaluaciones anteriores; el problema es su estabilidad, no una imposibilidad de mejorar.

## 4. Estado del complemento diario implementado

Se completaron el diagnóstico de abril de 2026 y la integración histórica. Auditoría, fases 1–5 y notebook se ejecutaron desde el panel ampliado. `--desde-panel` reproduce las salidas sin releer/certificar registros fuente.

- Raw: **40.745 celdas, 58 fechas, nueve cortes y 16 comunas**. Lun-vie: **30.644 celdas y 44 fechas**; 10.101 descartadas (24,79 %).
- Se leyeron completos los históricos `2022-08`, `2023-04`, `2023-08`, `2023-11`, conservando cinco cortes previos. Abril de 2026 se releyó para diagnóstico. Falta certificar los cuatro cortes 2024–2025 preservados.
- Noviembre de 2023: **7.416 filas desalineadas, 2.070 segmentos CSV malformados y 9.556 líneas físicas consumidas excluidas**; además una fecha y una franja no asignables de registros objetivo. No se reconstruyen sus claves ni su población. La fecha aparente 2023-11-01 del lector anterior no aparece en la lectura estructural válida.
- **7.639 celdas nominales ausentes**, sin rellenar como cero ni reducir el denominador ante días completos faltantes. Falta el lunes 2022-08-08 y los fines de semana anunciados de agosto/noviembre de 2023.
- BUS expandido difiere de Subidas **18,77–29,72 %** en cuatro cortes comunes. En abril de 2026 BUS+ZP sin expansión fue más cercano: **0,73 % Oriente / 0,57 % Sur** sobre las mismas claves. Es diagnóstico, no equivalencia certificada ni cambio de objetivo.
- **Cero feriados IR/RE observados**, incluso antes del filtro semanal. Las semanas no incluyen, por ejemplo, 2022-08-15, 2023-11-01 o 2025-04-18. No observado no significa efecto cero.
- Los cortes tienen cuatro o cinco días lun-vie: **17,39–25 %** de las fechas hábiles del mes. Ningún mes tiene fechas y celdas completas; `subidas_mes_lun_vie` permanece vacío. No extrapolar `subidas_total` a demanda mensual real.
- OLS coincide con media histórica porque solo identifica intercepto. En abril de 2026, WAPE OLS/media **17,65 % / 23,60 %**, último corte **0,99 % / 3,52 %** (Oriente/Sur), con 39 días anteriores y cinco evaluados por sector. El último corte no gana siempre. Agosto de 2023 tiene volumen muy bajo cuya representatividad no se certificó.

IR significa los cinco feriados obligatorios del comercio de Ley 19.973: 1 de enero, 1 de mayo, 18–19 de septiembre y 25 de diciembre. RE representa los demás feriados nacionales del catálogo `holidays.Chile` 2022–2026, incluidos traslados/adicionales. No se modelan todas las excepciones individuales, electorales o regionales; no se supone un efecto domingo ni cierre universal de todo trabajo.

### Fase 0: preparación y auditoría diaria

- [x] **0.1** Inventariar ZIP/miembros y fechas anunciadas en `Datos/Fuentes/Etapas/Utiles/`.
- [x] **0.2** Leer CSV/CSV.gz, separadores, BOM y alias históricos; validar estructura, claves, factores BUS, fechas ISO y franjas observadas sin imputarlas.
- [x] **0.3** Construir el panel diario BUS expandido con fecha/comuna/sector/franja, conservando ausencias como ausencias.
- [x] **0.4** Cotejar contra Subidas con denominadores independientes; equivalencia no confirmada. Ver `resultados/diagnosticos/validacion_con_subidas_resumen.csv`.
- [ ] **0.5** Releer/certificar los cuatro cortes 2024–2025 preservados y ampliar el contraste de definición/representatividad.
- [x] **0.6** Diagnosticar BUS/BUS+ZP y registros/expansión en abril de 2026, controlando el raw. Ver `resultados/diagnosticos/diagnostico_bus_zp*` y `resultados/diagnosticos/diagnostico_control_raw.csv`.
- [x] **0.7** Integrar históricos transaccionalmente, con exclusiones contadas, hashes, preservación e idempotencia. Ver `resultados/auditoria/extraccion_historicos.json`.

El modo predeterminado es estricto. La integración histórica usa cuarentena explícita: cuenta segmentos, filas, líneas y claves excluidas, sin recuperar población ni imputar factores. Una comilla dañada puede consumir líneas posteriores. Una repetición sin datos nuevos conserva bytes/mtime del raw y el informe vigente; un informe faltante o desactualizado puede regenerarse sin reescribir raw. La guardia de concurrencia rechaza una edición del raw detectada durante la extracción. Fechas compartidas entre miembros ZIP se rechazan hasta certificar particiones sin solapamiento.

### Fase 1: filtro lunes a viernes del complemento (R1)

- [x] **1.1** Conservar `dia_semana` en `{0,1,2,3,4}`, incluidos feriados que caigan lun-vie.
- [x] **1.2** Documentar filas descartadas y distribución de fechas.
- [x] **1.3** Publicar el impacto antes/después en `resultados/auditoria/impacto_filtro_lun_vie.csv`.

El reentrenamiento laboral de **Subidas** es una tarea distinta, completada en 4 bis.

### Fase 2: dummies de feriados (R2)

- [x] **2.1** Incorporar `holidays` con versión fijada en `requirements.txt`.
- [x] **2.2** Generar calendario nacional 2022–2026 con traslados y feriados adicionales.
- [x] **2.3** Clasificar IR/RE con el alcance legal anterior.
- [x] **2.4** Crear `feriado_irrenunciable`, `feriado_renunciable` y `es_feriado` por fecha real.
- [x] **2.5** Verificar dummies binarias/excluyentes y filtro lun-vie.
- [ ] **2.6** Conseguir feriados observados y días normales comparables para estimar diferencias; hoy las categorías feriadas tienen cero días.

### Fase 3: agregados mensuales y cobertura (R3)

- [x] **3.1** Agregar por mes de fecha/sector/comuna; `subidas_total` es suma observada, no total mensual.
- [x] **3.2** Publicar días y cobertura de fechas/celdas, dejando el total mensual vacío sin cobertura íntegra.
- [ ] **3.3** Conseguir meses con cobertura suficiente para estudiar tendencia/estacionalidad. La figura actual es promedio diario por mes de referencia, no tendencia mensual certificada.
- [x] **3.4** Evaluar viabilidad de pronóstico mensual: no viable con la muestra actual; no entrenado.

Ponderar promedios de Subidas por días del mes sería una estimación bajo supuestos, no un total mensual observado. No implementarla ni presentarla como medición real dentro de este plan.

### Fase 4: análisis diario complementario con dummies

- [x] **4.1** Implementar OLS con intercepto y dummies identificables.
- [ ] **4.2** Estimar efectos/significancia IR/RE cuando existan categorías observadas; hoy coeficientes y p-valores no identificables quedan vacíos.
- [ ] **4.3** Interpretar diferencias observadas, sin causalidad ni efecto cero por falta de datos.
- [x] **4.4** Evaluar OLS, media histórica y último corte sobre fechas comunes, entrenando con cortes anteriores. Mantener resultados en `resultados/modelos/diario/`.

WAPE/cobertura diarios están en **proporción**. `pred_ultimo_corte` es la media diaria sectorial del corte inmediatamente anterior, no último día. No mezclar métricas individuales con comunes ni ajuste dentro de muestra con pronóstico. El perfil horario exige comunas/fechas normales completas y conserva 48 franjas con huecos vacíos.

## 5. Fase 4 bis: continuidad con Subidas y reentrenamiento laboral (completada)

Se conserva el objetivo de III y se comparan cuatro métodos, sin releer ZIP diarios. Las reglas siguientes se aplicaron en las copias de IV. Ridge usa `StandardScaler` y alpha fijo 10; GB usa 200 iteraciones, aprendizaje 0,05, profundidad 3, hoja mínima 10, regularización L2=1, semilla 0 y sin parada temprana. `scikit-learn==1.9.1` se verificó en el entorno de IV.

Resultado sobre **172 claves comunes de 192 nominales** (89,58 %), en 2025-11 y 2026-04:

| Método IV laboral | WAPE_pct | MAE | WAPE_pct III filtrada, mismas claves |
|---|---:|---:|---:|
| Último observado | 4,131 | 456,348 | 4,131 |
| Media histórica | 4,788 | 528,918 | 4,788 |
| Gradient Boosting (log) | 5,079 | 561,013 | 4,377 |
| Ridge (log) | 6,385 | 705,323 | 4,516 |

El ganador numérico y la selección vigente son **Último observado**. La tolerancia de empate se fijó en 0,1 puntos porcentuales de WAPE antes de ejecutar; Ridge no entra en ese empate. GB gana abril de 2026 (2,817 %) pero no noviembre de 2025 (7,390 %). No se demostró una mejora por reentrenar solo laborales. También cambiaron regularización/escalado respecto a III: la comparación no aísla causalmente el efecto del filtro.

Los modelos entrenan con 87 filas objetivo de 2025-04 para 2025-11, y 173 filas de 2025-04 + 2025-11 para 2026-04. Cada fila construye historia anterior a su propio corte. El primer corte queda sin predicciones ni umbrales. Las etiquetas de ambas versiones se recalculan con umbrales laborales idénticos y se usan solo para interpretar intensidad.

- [x] **4.5 Copias, entrada y filtro.** Copiar los archivos necesarios de III y helpers que se deban adaptar a las carpetas indicadas en §1. Redirigir salidas/imports/rutas antes de ejecutar. Validar los dos paneles de II y producir en IV un panel laboral, por ejemplo `datos/paneles/panel_subidas_laboral.csv`, con sus marcas de cobertura. Filtrar laborales **antes** de construir ejemplos de entrenamiento, baselines y umbrales. Mantener claves, medida y 16 comunas, sin rellenar ausencias nuevas ni alterar II/III. Revisar las aserciones heredadas de tres tipos de día y sus fixtures.
- [x] **4.6 Variables y antecedentes.** Empezar con las variables de III compatibles con el objetivo: media histórica y último observado anteriores, hora seno/coseno, mes/temporada y sector. Al quedar solo `LABORAL`, quitar dummies constantes de tipo de día. Mantener inicialmente el esquema conjunto con indicador de sector; no dividir modelos sin una razón del diagnóstico. Para cada fila, incluso de entrenamiento, calcular antecedentes usando cortes estrictamente anteriores a **su propio corte**. Nunca incorporar datos del corte objetivo a media/último/umbrales ni fingir fechas individuales de sus promedios. Conservar las transformaciones en logaritmos y revertirlas antes de medir errores; validar finitud y no negatividad.
- [x] **4.7 Cuatro métodos y parámetros.** Reentrenar media histórica, último observado, Ridge y `HistGradientBoostingRegressor` exclusivamente con ejemplos laborales. Usar regularización y árboles conservadores; fijar semilla y parámetros. Codificación/escalado se ajustan solo dentro del entrenamiento. No copiar automáticamente el ajuste de `RidgeCV` de III: elegir alpha con validación por cortes completos dentro del entrenamiento o fijarlo de antemano si no hay cortes suficientes. Lo mismo para GB. Agregar únicamente una versión compatible y fijada de `scikit-learn` a `Etapa_04/requirements.txt`; III usa 1.7.2, pero eso no certifica compatibilidad con el entorno actual de IV.
- [x] **4.8 Evaluación y comparación justa.** Mantener origen móvil: prueba 2025-11 con objetivos de entrenamiento 2025-04; prueba 2026-04 con objetivos 2025-04 y 2025-11, cuyos predictores ya usan historia anterior. No dividir aleatoriamente franjas/días ni tratar todas las filas como cortes independientes. Publicar MAE, WAPE, sesgo, número de filas/cortes y cobertura por sector, franja, corte y conjunto. Comparar los cuatro métodos individualmente y sobre intersección común de claves completas; sin soporte, métricas vacías. Comparar además predicciones antiguas de III filtradas a `LABORAL` contra las nuevas sobre **exactamente las mismas claves**; recalcular métricas de ambos lados allí. Documentar si WAPE se guarda como proporción o porcentaje: III usa `WAPE_pct`, IV diario usa proporción. No cruzarlos sin conversión ni comparar diferentes objetivos.
- [x] **4.9 Pruebas y etiquetas.** Adaptar y mantener pruebas: cambiar objetivos del corte evaluado o futuros no altera sus predicciones ni parámetros; primer corte sin historia no inventa pronóstico; la media/último de una fila no usa su propio corte; cuatro modelos comparten claves comunes; filas incompletas no se convierten en observadas; solo hay laborales en entrenamiento y prueba. Si se conservan etiquetas Bajo/Medio/Alto, recalcular umbrales con antecedentes laborales positivos, sin fuga, y usar idénticos umbrales para comparar versiones. No presentar etiquetas históricas distintas como una comparación justa ni llamarlo un clasificador nuevo. Verificar hashes de etapas anteriores antes/después y ejecutar todas las pruebas de IV.
- [x] **4.10 Entrega y selección.** Trabajar sobre las copias `codigo/subidas/base_reproducible.py` y `codigo/subidas/comparacion_modelos.py`, con pruebas en `codigo/tests/`. Guardar predicciones, métricas individuales/comunes, comparación anterior/nueva, cobertura y auditoría en `resultados/modelos/subidas/`; separar preparación/baselines y comparación si ambos scripts generan archivos de igual nombre. `seleccion.json` debe registrar variables, parámetros, versiones, fuentes/hash, cortes, soporte y criterio. Fijar criterio y tolerancia de empate **antes** de evaluar: WAPE conjunto común como principal, MAE/sesgo/estabilidad como contexto. Si se prefiere Ridge por empate práctico o encargo académico, declararlo por separado del ganador numérico. No forzar que gane GB. Documentar comandos desde la raíz, añadir la reproducción del modelado principal al notebook o a un notebook propio de IV y aclarar que `pipeline_completo.py` sigue ejecutando el complemento diario. No incorporar entrenamiento pendiente a ese pipeline silenciosamente ni sobrescribir sus resultados OLS.

**Cierre de 4 bis:** cuatro métodos laborales ejecutados; referencia anterior comparada sobre las mismas 172 claves; parámetros fijos sin fuga; cobertura y ganador publicados; notebook propio y comandos documentados; 54 pruebas de IV aprobadas. La comparación por versiones conserva el mismo denominador nominal y rechaza claves antiguas fuera de la rejilla. `n_total` cuenta claves nominales, `n_completas` objetivos completos y `n` filas evaluadas; los errores comunes se calculan solo sobre la intersección. La auditoría de ejecución verifica hashes de I–III antes/después.

## 6. Fase 4 ter: mejoras posteriores, en este orden (pendiente)

4 bis se ejecutó sin variables nuevas. Los siguientes experimentos deberán cambiar una cosa por vez bajo el mismo protocolo, sin optimizar repetidamente sobre abril de 2026. No se retocó el experimento cerrado.

- [ ] **4.11 Diagnóstico de errores y ajustes justificados.** Diagnóstico completado en `resultados/modelos/subidas/diagnostico/`: residuos por clave y métricas por sector, corte y bandas 06:00–09:00, 16:00–20:00 y resto. Ridge subestima Oriente (sesgo −4,66 %) y GB sobreestima Sur (+4,55 %). No se añadieron interacciones ni se volvió a ajustar: solo hay uno/dos cortes objetivo de entrenamiento y falta una evaluación independiente. La parte de nuevos ajustes queda pendiente. Examinar residuos/sesgo por sector, franja, punta/valle y corte. Probar interacciones hora × sector o temporada × perfil si el diagnóstico lo justifica; revisar regularización, profundidad, hojas y aprendizaje con validación temporal interna. Contrastar un modelo conjunto con uno por sector solo si la historia lo permite. Registrar qué cambio aporta mejora estable frente a baselines, no solo una mejor cifra en un corte.
- [ ] **4.12 Más históricos compatibles de Subidas.** Inventario local preliminar completado: 37 candidatos/fuentes, con ruta, tamaño y SHA-256 en `diagnostico/inventario_subidas.csv`. No se extrajeron archivos ni se certificó estructura/unidad/disponibilidad; no hay cortes nuevos integrados. Revisar primero candidatos de 2023 y la revisión de abril de 2025, sin asumir que son fuentes independientes. Inventariar los libros locales y, si hace falta, consultar el portal DTPM; auditar estructura, modo, comunas, franjas, tipo de día, unidad y revisiones de versión antes de integrarlos. No asumir que todos los históricos son compatibles ni que los nueve ZIP actuales agotan publicaciones. Abril 2024 no tiene referencia válida en el panel actual: el enlace revisado entregaba abril 2025. Integrar nuevos cortes solo en IV, con procedencia/cobertura, y conservar un experimento sobre los mismos objetivos de evaluación para medir el aporte de más historia. Más cortes pueden ayudar, no garantizan mejora.
- [ ] **4.13 Etapas como predictor histórico: ablación con/sin.** Mantener Subidas como objetivo. Antes de combinar, comprobar medida, cobertura, sectores/franjas y **fecha real de publicación/disponibilidad** de Etapas. Probar solo información de cortes anteriores realmente disponible en el momento del pronóstico: nivel/tendencia de actividad o perfil horario histórico, según compatibilidad. No concatenar Subidas y BUS expandido como una sola demanda; no sustituir el objetivo por la variante más cercana ni usar Etapas del corte pronosticado si se publica después. Comparar el **mismo modelo**, mismos cortes y claves comunes, con y sin esos predictores; reportar cobertura perdida y si aportan mejora consistente. Las ausencias de predictores no se rellenan con cero; cualquier tratamiento futuro se aprende solo en entrenamiento y se documenta.

No usar ZIP de Viajes como reemplazo automático: miden otra unidad. Para feriados y mensual, buscar observaciones reales de esas fechas y meses completos en una línea complementaria, no solucionar la carencia cambiando modelo.

## 7. Fase 5: documentación y entrega

- [x] **5.1** Figuras de demanda observada, perfil, coeficientes y falta de feriados, sin efectos inventados.
- [ ] **5.2** Póster/presentación: a cargo del usuario, fuera del alcance del asistente.
- [x] **5.3** Documentar metodología, diagnóstico y límites, sin afirmar mejora respecto a III.
- [x] **5.4** Notebook reproducible del complemento diario y pruebas; por defecto reutiliza el raw ampliado.
- [x] **5.5** Reorganizar archivos actuales en subcarpetas, actualizar rutas/documentación y dejar este plan de continuidad sin modificar etapas anteriores.

**Entrega adicional solicitada después del modelado:** API y frontend de evaluación retrospectiva en [`web/`](web/README.md), con perfiles horarios III/IV, métricas sobre claves comunes, cobertura y estabilidad entre cortes. Implementados y probados sin entrenamiento ni escritura de datos. No sustituyen el póster/presentación de 5.2 ni cierran los pendientes de nuevas fuentes o evaluación independiente.

## 8. Organización vigente

Rutas relativas a `Etapa_04/`:

```text
Etapa_04/
├── README.md
├── plan_recomendaciones_profesor.md
├── requirements.txt
├── codigo/
│   ├── fase_0_panel_diario.py … fase_5_visualizaciones.py
│   ├── validar_panel_diario.py
│   ├── diagnostico_etapas_subidas.py
│   ├── integrar_historicos.py
│   ├── pipeline_completo.py          # complemento diario actual
│   ├── tests/                        # pruebas actuales y futuras
│   └── subidas/                      # copias adaptadas de III y diagnóstico
├── datos/
│   ├── paneles/                      # raw, lun-vie, dummies y panel Subidas laboral
│   ├── agregados/                    # demanda mensual observada y cobertura
│   └── calendario/                   # feriados_chile.csv
├── resultados/
│   ├── auditoria/                    # inventario, cobertura, integración, filtro
│   ├── diagnosticos/                 # BUS/ZP, control raw y cotejo con Subidas
│   ├── modelos/
│   │   ├── diario/                   # OLS y baselines diarios vigentes
│   │   └── subidas/                  # preparación, cuatro modelos, comparación y diagnóstico
│   └── figuras/                      # cuatro PNG diarios
├── notebooks/
│   ├── etapa_iv_reproducible.ipynb    # complemento diario
│   └── subidas_laborales_reproducible.ipynb # principal laboral
└── recomendaciones/
    ├── recomendaciones.jpeg
    └── modelo_tablas.jpeg
```

Las carpetas de Subidas ya contienen código y resultados. Los módulos productivos actuales conservan sus nombres y ubicación en `codigo/` para no cambiar su mecanismo de imports; las pruebas se separaron en `codigo/tests/`. Los comandos vigentes están en [README.md](README.md).

## 9. Prioridad, riesgos y decisiones que no deben ocultarse

1. **4 bis cerrada:** conservar el experimento laboral y su ranking, sin forzar Ridge/GB.
2. Continuar 4.12 con auditoría estructural de los candidatos locales; usar más historia compatible y otro corte independiente para justificar los ajustes pendientes de 4.11.
3. Solo con compatibilidad/disponibilidad verificadas, hacer ablación histórica de Etapas (4.13).
4. En paralelo, certificar fuentes pendientes y buscar feriados/meses completos para 0.5, 2.6, 3.3, 4.2–4.3. No sustituir el objetivo predictivo principal para resolver esos límites.

| Riesgo | Regla |
|---|---|
| Pocos cortes independientes y tuning inestable | Parámetros conservadores/fijos o validación temporal interna; más franjas no resuelven la escasez de cortes. |
| Fuga por antecedentes, transformaciones o publicación tardía | Cada fila usa información anterior; ajustes/tuning solo en entrenamiento; verificar disponibilidad real. |
| Mezclar fuentes, unidades o soporte | Subidas sigue siendo el objetivo principal; medidas y métricas diarias van separadas; comparar sobre claves comunes. |
| Corrupción noviembre 2023 y volumen bajo agosto 2023 | Exclusiones contadas y representatividad pendiente; no imputar ni eliminar cortes para favorecer el ranking. |
| Cero feriados y meses incompletos | Efectos/totales no estimables; conseguir observaciones, no fabricar ceros ni extrapolar. |
| Preferencia por Ridge/GB | Separar elección académica de ganador por métricas; informar si gana un baseline. |
| Repetir pruebas sobre abril 2026 | Evaluación retrospectiva, no ciega; reservar otro corte futuro si se busca una prueba final independiente. |
| Adaptaciones que escriban en III/II | Copiar antes de editar; redirigir rutas/imports; verificar hashes de las etapas anteriores al cerrar. |

No se consultó nuevamente el portal ni se certificó compatibilidad de históricos adicionales o aporte de Etapas. El reentrenamiento laboral no mejoró Ridge/GB frente a III en las mismas claves; Último observado ganó el conjunto. No usar estos resultados como certificación de pasajeros reales ni para decisiones operativas de flota/frecuencias.
