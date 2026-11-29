# API y dashboard — Demanda BUS Santiago

Demo académica de **evaluación retrospectiva de Subidas laborales**. Una aplicación FastAPI sirve la API y el frontend HTML/CSS/JavaScript; el gráfico SVG no necesita librerías externas, Node, compilación ni CDN. No entrena modelos, no escribe resultados ni expone registros individuales. El complemento diario de Etapas permanece separado.

## Iniciar

Desde la raíz del repositorio, con `uv` y Python 3.11 o superior:

```bash
uv run --with-requirements Etapa_04/web/requirements.txt \
  python -B -m uvicorn Etapa_04.web.app:app --host 127.0.0.1 --port 8000
```

- **Dashboard:** http://127.0.0.1:8000
- **API interactiva:** http://127.0.0.1:8000/docs
- **Contrato OpenAPI:** http://127.0.0.1:8000/openapi.json
- Detener: `Ctrl+C`.

También se pueden instalar `web/requirements.txt` en un entorno virtual y ejecutar el mismo comando Python. Las dependencias web están separadas de las científicas: no hace falta instalar scikit-learn ni releer ZIP. La instalación inicial necesita internet; el dashboard después usa solo recursos locales. Swagger UI en `/docs` usa los recursos CDN predeterminados de FastAPI.

La demo escucha **solo en localhost**. No incorpora autenticación ni configuración de despliegue público; no abrirla a internet sin revisar ese despliegue.

## Qué muestra

1. **Perfil horario:** corte, sector y versión III/IV; observado y cuatro predicciones. Se conservan las 48 franjas y las interrupciones por ausencia. La tabla desplegable muestra valores, cobertura, antecedentes y soporte común. Cada curva tiene color y patrón de trazo propios.
2. **Comparación:** WAPE, MAE y sesgo; diferencias III/IV en las mismas claves. Por defecto muestra el conjunto de ambos cortes y sectores. Desmarcar «Ambos cortes y sectores» evalúa el corte/sector seleccionado. El selector de versión cambia el gráfico, no esta tabla pareada.
3. **Estabilidad:** WAPE por corte, con ambos sectores y soporte común dentro de cada corte. Un fallo al cargar esta sección no oculta el resto.
4. **Cobertura y límites:** objetivos incompletos, completos fuera de comparación, historia insuficiente y limitaciones del complemento diario. No muestra totales mensuales ni efectos de feriados inexistentes.
5. **Procedencia:** nombres y SHA-256 de los tres archivos derivados utilizados, sin rutas privadas de las fuentes.

## API

| GET | Parámetros | Respuesta |
|---|---|---|
| `/api/cortes` | Ninguno | Cortes, sectores, métodos, versiones, unidad, selección académica conjunta y hashes. |
| `/api/perfil` | `periodo` y `sector`, obligatorios | 48 `franjas`, con observado, cobertura, antecedentes, predicciones por versión/método y `clave_comun`. |
| `/api/evaluacion` | `periodo` y `sector`, opcionales | Ocho filas de `metricas` y resumen de `cobertura`. Sin filtros usa todo el soporte nominal. |

```bash
curl 'http://127.0.0.1:8000/api/perfil?periodo=2026-04&sector=Oriente'
curl 'http://127.0.0.1:8000/api/evaluacion?periodo=2025-11&sector=Sur'
```

- Los filtros desconocidos o requeridos ausentes responden **422**. No se admite una fecha futura arbitraria.
- `WAPE_pct` y `sesgo_pct` son **porcentajes**; MAE conserva la unidad del objetivo. WAPE = 100 × suma de errores absolutos / suma de observados. No se promedian los WAPE de franjas o grupos.
- Todas las métricas III/IV usan la intersección completa de las ocho series; el denominador de cobertura conserva la rejilla nominal. Actualmente son **172 / 192 claves (89,58 %)**, con 174 objetivos completos y dos completos sin historia.
- Una ausencia se serializa como **`null`**, nunca como cero ni `NaN`. Si no hay soporte, MAE es `null`; si la suma de observados es cero, WAPE y sesgo porcentual son `null`.
- La selección académica registrada se valida contra los cuatro métodos IV, sobre su soporte común, con la tolerancia del experimento. No se vuelve a elegir académicamente al cambiar un filtro.

## Datos y actualización

Se cargan en memoria al iniciar, desde `Etapa_04/resultados/modelos/subidas/`:

- `predicciones_modelos.csv`: rejilla nominal y predicciones IV.
- `comparacion_anterior_nueva.csv`: predicciones III/IV sobre claves comparables.
- `seleccion.json`: criterio y elección conjunta del experimento.

Se rechazan valores no finitos/negativos, duplicados, rejillas recortadas, objetivos discordantes, soportes desalineados y resúmenes de selección desactualizados. Un archivo ausente o inválido **detiene el arranque**: no se sirve un tablero vacío como si fuera válido.

Detenga la API antes de regenerar resultados mediante el pipeline independiente de Subidas y vuelva a iniciarla cuando los tres archivos estén completos. No hay recarga automática durante el entrenamiento. I–III y las fuentes originales se conservan; la API lee solo estas salidas de IV.

## Pruebas

Desde la raíz:

```bash
# 13 pruebas de API/cálculo/validación; cotejan las métricas auditadas y ausencia de escrituras.
uv run --with-requirements Etapa_04/web/requirements-test.txt \
  python -B -m unittest discover -s Etapa_04/web/tests -v

# Smoke test real: inicia/detiene su propio servidor y usa Chromium del sistema.
uv run --with-requirements Etapa_04/web/requirements.txt --with playwright==1.65.2 \
  python -B Etapa_04/web/test_browser.py
```

Si no tiene Chromium instalado, Playwright puede instalar su navegador:

```bash
uv run --with playwright==1.65.2 python -B -m playwright install chromium
```

El smoke test revisa carga, filtros, versiones, métricas, trazos distintos, interrupciones en el gráfico, ancho móvil, fallo total y parcial de API, y reintentos. Guarda capturas en `tmp/dashboard_desktop.png` y `tmp/dashboard_mobile.png`. Estas pruebas están separadas de las 54 pruebas científicas de IV y no ejecutan entrenamiento.

## Interpretación

Con los cuatro cortes de IV, el menor WAPE conjunto es **Último observado (4,13 %)**. El **modelo final** registrado en `seleccion.json` es **Gradient Boosting con historial 2023** (3,22 %, IC 95 % de la diferencia [−1,34; −0,45]); el panel lo indica en el texto del hallazgo, mientras la tabla sigue mostrando el experimento con cuatro cortes. GB gana abril de 2026, pero no noviembre de 2025. La diferencia respecto a III no aísla el efecto del filtro laboral porque cambiaron parámetros y escalado. Dos cortes no permiten garantizar desempeño futuro ni recomendar flota/frecuencias. Un frontend comunica estos resultados; no amplía la evidencia disponible.
