# Etapa IV — Recomendaciones del profesor

Este directorio contiene el **complemento diario de Etapas** y la **continuidad predictiva principal con Subidas laborales**, con las mismas seis comunas de Oriente y diez del Sur. La Fase 4 bis del [plan](plan_recomendaciones_profesor.md) está ejecutada; los ajustes posteriores y la incorporación de nuevas fuentes siguen sujetos a sus controles de compatibilidad y temporalidad.

**Ninguna etapa anterior se modifica.** Los scripts necesarios de III y los helpers de II se copiaron antes de adaptarlos. Las copias escriben solo en IV, sin imports de código de etapas anteriores ni ejecución de sus `main()`. Las fuentes originales se conservan.

## Qué está hecho y qué falta

| Frente | Estado |
|---|---|
| Lectura de Etapas | CSV/CSV.gz en bloques, `;`/`\|`, BOM y alias históricos. Lectura completa de los cuatro ZIP históricos y de abril de 2026; se preservan los otros cuatro cortes. Fecha ISO y franja observada se validan por separado; no se imputa el reloj truncado de algunos registros históricos. |
| Inventario/auditoría | Fuentes, cobertura, claves, fechas, sectores, valores finitos/no negativos y cotejo con Subidas. |
| Lunes a viernes | Filtro aplicado, con estadísticas antes/después. Se conservan los feriados si caen lun-vie. |
| Dummies | Calendario nacional Chile 2022–2026 con `holidays`; IR = cinco feriados obligatorios del comercio de Ley 19.973, RE = demás feriados del catálogo. No hay feriados observados en el panel. |
| Demanda mensual | Agregados por mes de fecha con cobertura explícita. **No hay totales mensuales completos** ni extrapolación. |
| Modelo diario complementario | OLS con las dummies identificables y validación temporal contra media histórica y último corte observado, sobre las mismas fechas diarias sectoriales. Los efectos IR/RE no son estimables. |
| Modelado principal con Subidas | Ejecutado: media histórica, último observado, Ridge y GB laborales; comparación con III sobre 172 claves idénticas, parámetros fijos y etiquetas con umbrales comunes. Gana Último observado. Diagnóstico de errores e inventario preliminar de 37 candidatos/fuentes locales; sin nuevos cortes integrados. **Modelo final: Gradient Boosting con historial 2023** (ver abajo). |
| Diagnóstico de medida | Abril de 2026 completo: BUS/BUS+ZP, registros/expansión y control contra el raw. No cambia automáticamente la definición de demanda. |
| Reproducción | [Notebook diario](notebooks/etapa_iv_reproducible.ipynb) y [notebook principal de Subidas](notebooks/subidas_laborales_reproducible.ipynb), con 54 pruebas de IV. El póster queda fuera de este trabajo, a cargo del usuario. |

## API y frontend

La [demo web](web/README.md) permite explorar perfiles horarios, comparar III/IV, revisar WAPE por corte y comprobar cobertura. FastAPI sirve el frontend y la API desde las salidas de Subidas, sin entrenar ni escribir datos. Los dos pipelines científicos quedan separados y sus resultados no cambian.

Desde la raíz:

```bash
uv run --with-requirements Etapa_04/web/requirements.txt \
  python -B -m uvicorn Etapa_04.web.app:app --host 127.0.0.1 --port 8000
```

Abrir **http://127.0.0.1:8000**; API interactiva en `/docs`. Dependencias y pruebas web separadas: 13 pruebas de API y un smoke test de navegador escritorio/móvil. Es una evaluación retrospectiva local, no un servicio de pronóstico operativo. Ver [instrucciones y endpoints](web/README.md).

## Reproducir

Los comandos siguientes reproducen **el complemento diario**. `pipeline_completo.py` no incorpora el entrenamiento de Subidas ni sobrescribe sus resultados. Desde la raíz, con `uv`:

```bash
# Reutiliza explícitamente el panel raw incluido, lo audita y ejecuta fases 1–5.
uv run --with-requirements Etapa_04/requirements.txt \
  python Etapa_04/codigo/pipeline_completo.py --desde-panel

# Diagnóstico del corte común + integración completa de los cuatro históricos.
# Conserva los cortes existentes; un solapamiento discrepante detiene la fase.
uv run --with-requirements Etapa_04/requirements.txt \
  python Etapa_04/codigo/pipeline_completo.py --integrar-historicos

# Solo diagnóstico, sin cambiar el raw (por defecto abril de 2026).
uv run --with-requirements Etapa_04/requirements.txt \
  python Etapa_04/codigo/diagnostico_etapas_subidas.py --periodo 2026-04

# Pruebas sintéticas: no necesitan los ZIP originales.
uv run --with-requirements Etapa_04/requirements.txt \
  python -m unittest discover -s Etapa_04/codigo/tests -t Etapa_04/codigo -p 'test_*.py' -v

# Reconstrucción completa desde los nueve ZIP locales; puede tardar mucho.
# Relee también 2024–2025. Es estricta: se detiene ante filas desalineadas.
# El ZIP de noviembre de 2023 contiene esas filas; para usar sus registros
# válidos con exclusiones auditadas, ejecutar --integrar-historicos.
uv run --with-requirements Etapa_04/requirements.txt \
  python Etapa_04/codigo/pipeline_completo.py
```

Alternativa: instalar `requirements.txt` en un entorno virtual y ejecutar los mismos comandos Python. Se usa el intérprete activo; ya no hay rutas privadas a cachés ni sustitución de `PYTHONPATH`. Las dependencias están fijadas a las versiones utilizadas (Python 3.14).

El notebook usa ese mismo intérprete y ejecuta scripts y pruebas. Puede abrirse desde la raíz o desde `Etapa_04/notebooks/`. Para una ejecución automática, añadir las herramientas de notebook al entorno:

```bash
uv run --with-requirements Etapa_04/requirements.txt --with nbconvert --with ipykernel \
  jupyter nbconvert --to notebook --execute \
  --output etapa_iv_ejecutado --output-dir tmp \
  Etapa_04/notebooks/etapa_iv_reproducible.ipynb
```

Estas ejecuciones reescriben las salidas derivadas en `Etapa_04/datos/` y `Etapa_04/resultados/`. La corrida completa reescribe además `panel_diario_raw.csv` **solo después de procesar todas las fuentes con éxito**. `--integrar-historicos` lee los cuatro cortes en paralelo, valida el número de campos y excluye explícitamente segmentos CSV malformados, filas desalineadas y claves no asignables, contándolos en el reporte. Una comilla dañada puede consumir varias líneas: también se informa ese número, sin asumir cuántos registros originales representaban. No inventa sus claves ni garantiza recuperar su población. Solo incorpora los registros válidos cuando todos los cortes pasan la validación restante; preserva las filas anteriores, rechaza discrepancias y evita duplicarlas en una repetición. Si no hay datos nuevos, conserva también los bytes y la fecha de modificación del raw y su informe de integración vigente; un informe ausente/desactualizado se genera sin reescribir el raw. No extrae ZIP al disco ni toca las fuentes. Las fuentes y el raw integrado quedan identificados por SHA-256 en los reportes. `--desde-panel` no relee ni certifica fuentes.

El lector rechaza fechas compartidas entre miembros de un ZIP: antes de admitir archivos que particionan un mismo día hay que verificar que sus registros no se solapen.

## Reproducir el modelado principal de Subidas

Desde la raíz, por separado del pipeline diario:

```bash
uv run --with-requirements Etapa_04/requirements.txt \
  python -B Etapa_04/codigo/subidas/base_reproducible.py
uv run --with-requirements Etapa_04/requirements.txt \
  python -B Etapa_04/codigo/subidas/comparacion_modelos.py
uv run --with-requirements Etapa_04/requirements.txt \
  python -B Etapa_04/codigo/subidas/diagnostico_errores.py

# Notebook principal: ejecuta esos scripts, todas las pruebas y hashes antes/después.
uv run --with-requirements Etapa_04/requirements.txt --with nbconvert --with ipykernel \
  jupyter nbconvert --to notebook --execute \
  --output subidas_laborales_ejecutado --output-dir tmp \
  Etapa_04/notebooks/subidas_laborales_reproducible.ipynb
```

`-B` evita nuevas cachés de módulos. El notebook usa además `PYTHONDONTWRITEBYTECODE=1` y un hilo numérico, compara SHA-256 de archivos de I–III (excluye cachés del intérprete) y comprueba inventario/tamaño/mtime de fuentes. El modelado lee los dos paneles de II y las predicciones congeladas de III en solo lectura; no reconstruye libros ni ZIP.

### Resultado laboral

| Método | WAPE conjunto común | MAE | WAPE de III filtrada, mismas claves |
|---|---:|---:|---:|
| Último observado | 4,131 % | 456,348 | 4,131 % |
| Media histórica | 4,788 % | 528,918 | 4,788 % |
| Gradient Boosting (log) | 5,079 % | 561,013 | 4,377 % |
| Ridge (log) | 6,385 % | 705,323 | 4,516 % |

Se evalúan 172 claves comunes de 192 nominales (89,58 %), en noviembre de 2025 y abril de 2026. Hay 174 objetivos completos; dos carecen de historia. Oriente aporta 92 claves y Sur 80. Los modelos entrenan con 87 filas objetivo del corte 2025-04 para noviembre, y 173 de 2025-04 + 2025-11 para abril; los antecedentes de cada fila usan cortes anteriores a ella.

Con estos cuatro cortes gana **Último observado** en el conjunto. GB gana abril de 2026 (2,817 %) pero no noviembre de 2025 (7,390 %). El empate práctico se fijó en 0,1 puntos porcentuales; Ridge no cumple esa tolerancia, por lo que no se elige por preferencia académica. El reentrenamiento laboral no mejora Ridge/GB respecto a III sobre estas claves. También cambiaron parámetros/escalado: no se atribuye esa diferencia exclusivamente al filtro.

### Modelo final: Gradient Boosting con historial 2023

`codigo/subidas/sensibilidad_historial_2023.py` repite exactamente este modelado (mismo código, parámetros y 172 claves) agregando las Subidas laborales de 2023-04, 2023-08 y 2023-11. Con el historial original reproduce el WAPE publicado.

| Método | Historial | WAPE conjunto | 2025-11 | 2026-04 |
|---|---|---:|---:|---:|
| **Gradient Boosting (log)** | + 2023 | **3,220 %** | **3,062 %** | **3,374 %** |
| Ridge (log) | + 2023 | 4,109 % | 4,831 % | 3,402 % |
| Último observado | original | 4,131 % | 3,698 % | 4,555 % |

Gradient Boosting + 2023 frente a Último observado: −0,91 pp, IC 95 % bootstrap [−1,34; −0,45]; gana en ambos cortes. Por la regla registrada en `seleccion.json` (`modelo_final.regla`), es el **modelo final**: `eleccion_academica` = Gradient Boosting y `ganador_numerico` sigue siendo Último observado, que es el resultado con cuatro cortes. Límites: filtro BUS de 2023 por código de servicio (sin columna de modo) y menor cobertura del Sur en 2023 (40–42 de 48 franjas). Para reproducirlo hacen falta los ZIP de 2023 (`--subidas-dir`) y `pyxlsb`.

Ridge predice una corrección residual en logaritmos sobre la media histórica, con `StandardScaler` ajustado solo en entrenamiento y alpha fijo 10. GB conserva ese objetivo residual, con 200 iteraciones, aprendizaje 0,05, profundidad 3, hoja mínima 10, L2=1, semilla 0 y `early_stopping=False`. No hay división aleatoria ni tuning sobre prueba. Las dummies constantes de tipo de día se eliminaron. Las predicciones se revierten a la escala original y se validan finitas/no negativas.

Los CSV principales guardan `WAPE_pct`, `sesgo_pct` y `cobertura_pct` en **porcentaje**, a diferencia del WAPE diario en proporción. `n_total` es el soporte nominal, `n_completas` los objetivos completos y `n` las filas evaluadas; las métricas comunes usan la intersección y mantienen la cobertura respecto al nominal. Las métricas sin soporte quedan vacías. Las etiquetas de III se recalculan con los mismos umbrales laborales anteriores usados por IV; son etiquetas de intensidad, no un clasificador nuevo.

Las salidas están en `resultados/modelos/subidas/`: preparación y cobertura en `preparacion/`, predicciones, métricas individuales/comunes por corte/sector/franja y conjunto, comparación de ocho series (versiones III/IV por cuatro métodos), claves comunes y `seleccion.json`. Este último registra parámetros, variables, ajustes por corte, versiones, hashes, soporte, ganador numérico y elección académica. `copias.json`, `preservacion_antes.json` y `auditoria_ejecucion.json` documentan copia y conservación.

`diagnostico/` conserva residuos, errores por sector y bandas 06:00–09:00, 16:00–20:00 y resto, además del inventario local con hashes. Ridge subestima Oriente (sesgo −4,66 %) y GB sobreestima Sur (+4,55 %). No se añadieron interacciones ni modelos sectoriales: falta más historia para una validación interna estable y otro corte independiente. Los 37 candidatos/fuentes inventariados no están certificados ni integrados. Etapas no se añade como predictor sin verificar compatibilidad y fecha real de publicación.

## Cobertura de la reproducción diaria

| Corte | Fechas raw | Fechas lun-vie usadas | Días lun-vie del mes | Cobertura de fechas |
|---|---|---|---:|---:|
| 2022-08 | 9–14 agosto | 9–12 agosto | 23 | 17,39 % |
| 2023-04 | 17–23 abril | 17–21 abril | 20 | 25,00 % |
| 2023-08 | 7–11 agosto | 7–11 agosto | 23 | 21,74 % |
| 2023-11 | 6–10 noviembre | 6–10 noviembre | 22 | 22,73 % |
| 2024-04 | 15–21 abril | 15–19 abril | 22 | 22,73 % |
| 2024-11 | 18–24 noviembre | 18–22 noviembre | 21 | 23,81 % |
| 2025-04 | 21–27 abril | 21–25 abril | 22 | 22,73 % |
| 2025-11 | 8–14 noviembre | 10–14 noviembre | 20 | 25,00 % |
| 2026-04 | 11–17 abril | 13–17 abril | 22 | 22,73 % |

- Raw: **40.745 celdas, 58 fechas, nueve cortes y 16 comunas**. Tras el filtro: **30.644 celdas y 44 fechas**. Se descartan 10.101 celdas (24,79 %).
- Hay **7.639 celdas ausentes**, según fecha anunciada × comuna × 48 franjas. Un día completo ausente no reduce las celdas esperadas. No quedan cortes sin incorporar, pero eso no certifica la extracción de los cuatro cortes preservados aún no re-leídos. No se rellenan ausencias como cero.
- Los cuatro ZIP históricos se leyeron íntegramente. **Falta el lunes 8 de agosto de 2022**; agosto y noviembre de 2023 tampoco contienen los fines de semana anunciados. Las fechas reales, no el nombre del archivo, determinan las observaciones del modelo.
- **Noviembre de 2023 tiene datos dañados:** se excluyeron 7.416 filas de anchura incorrecta y 2.070 segmentos con errores CSV, que consumieron 9.556 líneas físicas. Entre los registros objetivo restantes se excluyó una fecha y una franja no asignables. El reporte distingue estas cantidades: no son pasajeros perdidos conocidos ni se reconstruye su población. Los otros tres históricos no tienen esas exclusiones.
- Se preservaron las filas de los cinco cortes anteriores; se comprobó su igualdad con la copia previa y la idempotencia con los datos reales. Los cuatro históricos aportan **19 fechas lun-vie**, pero ningún feriado observado ni mes completo.

## Cómo leer las medidas y resultados

`subidas` es la **suma de `fExpansionServicioPeriodoTS` de registros BUS seleccionados**. No es un conteo de tarjetas, pasajeros únicos ni pasajeros reales corregidos por evasión. Se excluyen METRO, METROTREN y ZP, y se mantiene la delimitación sectorial previa. El lector no imputa factores nulos como 1: los rechaza para construir el panel BUS. El diagnóstico conserva sus conteos y deja vacía la variante expandida afectada. En abril de 2026, la relectura completa BUS reproduce las 4.987 celdas del raw previo, con diferencia máxima de aproximadamente 9,1 × 10⁻¹³ (redondeo numérico). Los otros cuatro cortes preservados todavía no se han re-leído íntegramente con esta regla.

### Cotejo con Subidas

Se normalizan las franjas a `HH:MM` y se comparan solo combinaciones comuna/franja presentes en **todos los días lun-vie anunciados en la fuente** y con referencia laboral en el panel observado de etapa II. No se rellenan las ausencias de ninguna base.

En los cuatro cortes comunes, la diferencia absoluta relativa es **24,15–29,72 % en Oriente** y **18,77–19,60 % en Sur**, sobre las celdas comparables. El sesgo es mayormente negativo. Abril de 2024 no tiene referencia en ese panel.

Esto **no confirma equivalencia**. El diagnóstico de abril de 2026 permite separar la exclusión de ZP del uso de factores:

| Variante | Diferencia absoluta relativa Oriente | Sur |
|---|---:|---:|
| BUS expandido (medida actual) | 29,72 % | 18,88 % |
| BUS, conteo de registros | 28,43 % | 17,43 % |
| BUS+ZP expandido | 2,91 % | 2,69 % |
| BUS+ZP, conteo de registros | **0,73 %** | **0,57 %** |

Las cuatro variantes usan exactamente las mismas **268 celdas de Oriente y 406 de Sur**, con todas las fechas lun-vie de la fuente. Incluir ZP explica la mayor parte de la discrepancia en ese corte; contar registros en lugar de aplicar `fExpansionServicioPeriodoTS` la reduce más. No se prueba equivalencia exacta ni se generaliza a otros cortes. Las fechas concretas de la semana de Subidas no están certificadas por su panel de promedios.

**La medida del panel sigue siendo BUS expandido.** Las variantes se guardan separadas, sin combinar fuentes ni alterar etapas II/III. Es una comparación descriptiva, no WAPE de pronóstico.

### Feriados y modelo

El catálogo corrige traslados y feriados adicionales; no inventa puentes después de cualquier irrenunciable. Incluye, por ejemplo, San Pedro y San Pablo, el traslado de octubre de 2023 y el 20 de septiembre de 2024 como RE. La clasificación IR se refiere al comercio y no modela excepciones laborales individuales ni todos los casos electorales/regionales.

Las dos dummies son binarias y mutuamente excluyentes. **Ningún feriado está observado** en las 44 fechas laborales actuales. Los CSV dejan coeficientes IR/RE, errores estándar y p-valores vacíos, con `estado=categoria_no_observada`. No se interpretan como efecto cero ni ausencia de significancia.

La validación temporal entrena solo con cortes anteriores, sin utilizar días del mismo corte objetivo. OLS se reduce al intercepto y coincide con media histórica. Para **abril de 2026**, se evalúan cinco días por sector, con 39 días anteriores disponibles y cobertura común del 100 %:

| Sector | MAE OLS / media histórica | WAPE OLS / media histórica | MAE último corte | WAPE último corte |
|---|---:|---:|---:|---:|
| Oriente | 76.014,27 | 17,65 % | 4.261,20 | 0,99 % |
| Sur | 67.166,43 | 23,60 % | 10.014,71 | 3,52 % |

**Ampliar la historia no mejoró la media histórica.** Agosto de 2023 tiene un promedio diario observado de 82.550,38 en Oriente y 53.492,18 en Sur, muy inferior a los demás cortes. No se atribuye esta diferencia a demanda real sin comprobar representatividad y definición de la fuente; no se elimina el corte a posteriori ni se corrige su volumen.

El último corte tampoco gana siempre: para noviembre de 2023 su WAPE ronda el 70 % en ambos sectores, frente a 9,27 % / 17,10 % de la media histórica. Son resultados retrospectivos de cortes dispersos, no evidencia de superioridad general ni mejora respecto al pronóstico por franjas de etapa III.

En `resultados/modelos/diario/modelo_dummies_validacion.csv`, WAPE y cobertura están en **proporción**, no porcentaje. Las columnas `*_comun` comparan la intersección de fechas disponibles de los **tres modelos**; `pred_ultimo_corte` es la media diaria sectorial del corte inmediatamente anterior (no del último día ni del corte objetivo). El primer corte no tiene historia y deja las tres predicciones vacías. Se informa además `cobertura_ultimo_corte`, MAE y WAPE; las métricas individuales no deben mezclarse con las de claves comunes. Si una categoría no se observa en entrenamiento, el predictor dummy no inventa su efecto y se registra la cobertura perdida. Los MAE/RMSE de `resultados/modelos/diario/modelo_dummies_metricas.csv` describen **ajuste dentro de muestra**, no pronóstico. Los p-valores OLS suponen errores independientes y son exploratorios, no causales.

### Meses y figuras

- `subidas_total`: suma **observada** de los registros válidos de los días lun-vie disponibles; no total mensual ni recuperación de registros dañados.
- `subidas_promedio_dia`: total observado dividido por días realmente presentes en ese grupo.
- `dias_feriado_ir/re`: días únicos, no número de franjas.
- `cobertura_dias_pct`: fechas presentes / fechas lun-vie del mes.
- `subidas_mes_lun_vie`: vacío salvo cobertura íntegra de fechas y celdas comuna/franja. Actualmente todos los meses son incompletos.

`resultados/figuras/fig_demanda_mensual.png` muestra el **promedio diario por mes de referencia**, no totales mensuales. El perfil horario suma comunas por fecha antes de promediar y exige todas las comunas en todas las fechas normales disponibles para cada franja. Conserva las 48 posiciones horarias y deja interrupciones si falta cobertura, sin comprimir huecos ni mezclar denominadores. La figura de feriados muestra la limitación de la muestra. No se estiman estacionalidad ni pronóstico mensual con estos cortes dispersos.

## Organización

```text
Etapa_04/
├── codigo/                  # fases diarias, auditoría, diagnóstico y pipeline
│   ├── tests/               # pruebas diarias y de Subidas
│   └── subidas/             # preparación, modelos y diagnóstico principal
├── datos/
│   ├── paneles/             # raw, lun-vie y dummies
│   ├── agregados/           # agregados mensuales observados
│   └── calendario/          # feriados nacionales
├── resultados/
│   ├── auditoria/           # inventario, integración, cobertura e impacto del filtro
│   ├── diagnosticos/        # variantes BUS/ZP, control raw y cotejo con Subidas
│   ├── modelos/diario/      # OLS y baselines diarios
│   ├── modelos/subidas/     # cuatro métodos laborales y comparación con III
│   └── figuras/             # PNG del complemento diario
├── notebooks/
├── web/                     # API FastAPI, frontend local y sus pruebas
├── recomendaciones/         # capturas originales del profesor
├── requirements.txt
├── plan_recomendaciones_profesor.md
└── README.md
```

`codigo/subidas/` contiene las copias adaptadas y `resultados/modelos/subidas/` sus resultados, separados del complemento diario. Se conservaron los nombres y ubicación de los módulos actuales para no cambiar sus imports. Las rutas anteriores de datos/resultados y de pruebas fueron sustituidas por las siguientes; los scripts y el notebook ya usan esta estructura.

## Archivos principales

| Salida | Contenido |
|---|---|
| `resultados/auditoria/extraccion_historicos.json` | Lectura completa de los cuatro históricos, errores/filas/líneas excluidos y claves no asignables, fechas reales, SHA-256 y preservación del raw anterior. |
| `resultados/diagnosticos/diagnostico_bus_zp*.csv/json` y `resultados/diagnosticos/diagnostico_control_raw.csv` | Variantes de medida, soporte común, control contra el raw y evidencia de lectura completa de abril de 2026. |
| `resultados/auditoria/inventario_etapas.csv` | ZIP, miembros, formato, tamaño y presencia del corte en el panel. |
| `resultados/auditoria/auditoria_panel_diario.json` | SHA-256 de entradas, cobertura, cortes faltantes y límites. |
| `resultados/auditoria/cobertura_panel_diario.csv` | Fechas, comunas y celdas ausentes por corte/sector. |
| `resultados/diagnosticos/validacion_con_subidas*.csv` | Cotejo por comuna/franja y resumen de diferencias/cobertura. |
| `resultados/auditoria/impacto_filtro_lun_vie.csv` | Totales, días, filas y medias antes/después. |
| `datos/calendario/feriados_chile.csv` | Catálogo nacional 2022–2026 IR/RE. |
| `datos/paneles/panel_diario_raw.csv` y `datos/paneles/panel_diario_lun_vie.csv` | Panel observado integrado y versión filtrada, sin rellenar ausencias. |
| `datos/paneles/panel_diario_con_dummies.csv` | Panel filtrado con calendario. |
| `datos/agregados/demanda_mensual*.csv` | Agregados por mes con cobertura; totales mensuales no estimables vacíos. |
| `resultados/modelos/diario/analisis_efecto_feriados.csv` | Medias/conteos y categorías sin observaciones explícitas. |
| `resultados/modelos/diario/modelo_dummies_*.csv` | Ajuste, estados, predicciones y evaluación temporal. |
| `resultados/figuras/fig_*.png` | Cuatro figuras de resultados y cobertura. |
| `resultados/auditoria/perfil_horario_cobertura.csv` | Soporte de días completos por franja y promedio solo con denominador común. |

## Interpretación y límites pendientes

En el complemento de Etapas se trabajó con fechas individuales, filtro real lun-vie, calendario legal y cobertura de cada mes. Esto no sustituye el objetivo principal de promedios laborales de Subidas. La muestra no permite medir efectos de feriados ni demanda mensual real. Esos límites son parte del resultado, no evidencia de efectos nulos.

**Siguiente trabajo de modelado:** auditar la estructura, unidad, cobertura y revisiones de los históricos locales de Subidas inventariados, integrar solo los compatibles y reservar otro corte de evaluación. El diagnóstico de 4.11 está hecho; nuevos ajustes y la ablación con Etapas siguen pendientes. La Fase 4 bis está cerrada: Último observado gana con cuatro cortes y Gradient Boosting con historial 2023 es el modelo final.

**Pendientes del complemento diario:** certificar los otros cuatro cortes preservados, contrastar la definición BUS+ZP sin expansión en más cortes y conseguir días feriados y meses completos. Las filas dañadas de la fuente histórica no se reconstruyeron; el reporte permite cuantificar la exclusión, no conocer su demanda perdida. Después se podrán completar 2.6, 3.3, 4.2–4.3 del plan. El póster/presentación (5.2) queda fuera del alcance del asistente, a cargo del usuario.

No se certificó la clasificación de todos los feriados especiales. No usar estos resultados para decisiones de flota/frecuencias ni como mejora demostrada sobre etapa III.
