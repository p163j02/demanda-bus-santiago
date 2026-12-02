"""API y dashboard de lectura: solo resultados auditados, nunca entrenamiento."""
from contextlib import asynccontextmanager
import csv
from datetime import date
import hashlib
import json
import math
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

WEB = Path(__file__).resolve().parent
RESULTADOS = WEB.parent / "resultados/modelos/subidas"
METODOS = ["Último observado", "Media histórica", "Gradient Boosting (log)", "Ridge (log)"]
# Modelo final (seleccion.json › modelo_final): GB con historial 2023, se muestra primero.
# No entra en la validación del experimento de cuatro cortes ni en su ganador numérico.
FINAL = "Gradient Boosting + 2023 (modelo final)"
SERIE_FINAL = "IV + 2023 (2023-04 →) | Gradient Boosting (log)"
METODOS_UI = [FINAL] + METODOS
VERSIONES = ["IV laboral", "III filtrada"]
FRANJAS = [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 30)]
UNIDAD = "Suma sectorial de promedios Subidas laborales por franja de 30 minutos"


def numero(texto):
    if texto == "":
        return None
    valor = float(texto)
    if not math.isfinite(valor) or valor < 0:
        raise ValueError("Demanda/predicción no finita o negativa")
    return valor


def leer_resultados(carpeta):
    filas, vistas, fuentes = {}, set(), []
    for nombre in ["predicciones_modelos.csv", "comparacion_anterior_nueva.csv"]:
        path = carpeta / nombre
        contenido = path.read_bytes()
        fuentes.append({"archivo": nombre, "sha256": hashlib.sha256(contenido).hexdigest()})
        for raw in csv.DictReader(contenido.decode("utf-8").splitlines()):
            date.fromisoformat(raw["periodo"] + "-01")
            clave = (raw["periodo"], raw["sector"], raw["media_hora"])
            version = raw.get("version", VERSIONES[0])
            metodo = raw["metodo"]
            if (raw["tipo_dia"] != "LABORAL" or raw["media_hora"] not in FRANJAS
                    or raw["sector"] not in {"Oriente", "Sur"}
                    or version not in VERSIONES or metodo not in METODOS):
                raise ValueError("Claves o modelos fuera del alcance laboral")
            identidad = (nombre, clave, version, metodo)
            if identidad in vistas:
                raise ValueError("Predicciones duplicadas")
            vistas.add(identidad)
            if raw["cobertura_completa"] not in {"True", "False"}:
                raise ValueError("Marca de cobertura inválida")
            completa = raw["cobertura_completa"] == "True"
            observado = numero(raw["observado"])
            prediccion = numero(raw["prediccion"])
            antecedentes = int(raw["n_antecedentes"])
            if (completa != (observado is not None) or antecedentes < 0
                    or (antecedentes == 0 and prediccion is not None)):
                raise ValueError("Objetivo/predicción incompatible con cobertura/historia")
            if nombre == "predicciones_modelos.csv":
                fila = filas.setdefault(clave, dict(periodo=clave[0], sector=clave[1], media_hora=clave[2],
                    observado=observado, cobertura_completa=completa, n_antecedentes=antecedentes,
                    predicciones={v: {m: None for m in METODOS_UI} for v in VERSIONES}))
                if (fila["observado"], fila["cobertura_completa"], fila["n_antecedentes"]) != (observado, completa, antecedentes):
                    raise ValueError("Contexto inconsistente entre modelos")
                fila["predicciones"][version][metodo] = prediccion
            else:
                if clave not in filas or observado is None or prediccion is None:
                    raise ValueError("Comparación fuera de la rejilla evaluable")
                fila = filas[clave]
                if (not fila["cobertura_completa"] or fila["n_antecedentes"] != antecedentes
                        or not math.isclose(fila["observado"], observado, rel_tol=1e-9)):
                    raise ValueError("Objetivos/historia distintos entre III/IV")
                if version == VERSIONES[0]:
                    actual = fila["predicciones"][version][metodo]
                    if actual is None or not math.isclose(actual, prediccion, rel_tol=1e-9):
                        raise ValueError("Resultados IV y comparación desactualizados")
                fila["predicciones"][version][metodo] = prediccion
    if not filas:
        raise ValueError("No hay resultados")
    soportes = [{k for nombre, k, v, m in vistas if nombre == "comparacion_anterior_nueva.csv"
                 and v == version and m == metodo} for version in VERSIONES for metodo in METODOS]
    if any(s != soportes[0] for s in soportes):
        raise ValueError("Comparación III/IV con soportes distintos")
    for clave in filas:
        for metodo in METODOS:
            if ("predicciones_modelos.csv", clave, VERSIONES[0], metodo) not in vistas:
                raise ValueError("Falta un método en la rejilla nominal")
    cortes = sorted({k[0] for k in filas})
    sectores = sorted({k[1] for k in filas})
    esperadas = {(c, s, h) for c in cortes for s in sectores for h in FRANJAS}
    if set(filas) != esperadas:
        raise ValueError("Rejilla nominal incompleta: no reducir el denominador")
    seleccion_path = carpeta / "seleccion.json"
    seleccion_bytes = seleccion_path.read_bytes()
    seleccion = json.loads(seleccion_bytes)
    ranking = sorted((m for m in evaluar(list(filas.values()), versiones=VERSIONES[:1])["metricas"]
                      if m["WAPE_pct"] is not None and m["metodo"] in METODOS),
                     key=lambda m: (m["WAPE_pct"], m["MAE"]))
    ganador = ranking[0]["metodo"] if ranking else None
    tolerancia = float(seleccion["tolerancia_empate_pp"])
    if not math.isfinite(tolerancia) or tolerancia < 0:
        raise ValueError("Tolerancia de selección inválida")
    empatados = [m["metodo"] for m in ranking if m["WAPE_pct"] <= ranking[0]["WAPE_pct"] + tolerancia]
    eleccion = "Ridge (log)" if "Ridge (log)" in empatados else ganador
    # La elección final puede venir de la sensibilidad con historial 2023 (bloque modelo_final),
    # siempre que sea un método conocido; el ganador numérico de IV se sigue verificando.
    final = seleccion.get("modelo_final")
    eleccion_valida = (seleccion["eleccion_academica"] == eleccion
                       or (final is not None and final.get("metodo") == seleccion["eleccion_academica"]
                           and final["metodo"] in METODOS))
    if (seleccion["ganador_numerico"] != ganador or not eleccion_valida
            or sorted(seleccion["pruebas"]) != cortes):
        raise ValueError("seleccion.json desactualizado respecto a las predicciones IV")
    fuentes.append({"archivo": seleccion_path.name, "sha256": hashlib.sha256(seleccion_bytes).hexdigest()})
    sensibilidad = carpeta / "sensibilidad_2023" / "predicciones.csv"
    if final is not None and sensibilidad.exists():
        contenido = sensibilidad.read_bytes()
        n_final = 0
        for raw in csv.DictReader(contenido.decode("utf-8").splitlines()):
            if raw["serie"] != SERIE_FINAL:
                continue
            fila = filas.get((raw["periodo"], raw["sector"], raw["media_hora"]))
            observado, prediccion = numero(raw["observado"]), numero(raw["prediccion"])
            if (fila is None or not fila["cobertura_completa"] or prediccion is None
                    or not math.isclose(fila["observado"], observado, rel_tol=1e-9)):
                raise ValueError("Modelo final fuera de la rejilla evaluable de IV")
            fila["predicciones"][VERSIONES[0]][FINAL] = prediccion
            n_final += 1
        if n_final != final["n_claves"]:
            raise ValueError("Modelo final con soporte distinto al registrado")
        fuentes.append({"archivo": "sensibilidad_2023/predicciones.csv",
                        "sha256": hashlib.sha256(contenido).hexdigest()})
    modelo_final = None if final is None else {k: final[k] for k in
                   ["metodo", "historial", "WAPE_pct", "WAPE_por_corte", "dif_vs_ganador_numerico_pp", "dif_IC95", "n_claves"]}
    return dict(filas=list(filas.values()), cortes=cortes, sectores=sectores, fuentes=fuentes,
                ganador_numerico=seleccion["ganador_numerico"], criterio=seleccion["criterio"],
                eleccion_academica=seleccion["eleccion_academica"], modelo_final=modelo_final)


def filtrar(datos, periodo=None, sector=None):
    if periodo is not None and periodo not in datos["cortes"]:
        raise HTTPException(422, "Corte no disponible; consulte /api/cortes")
    if sector is not None and sector not in datos["sectores"]:
        raise HTTPException(422, "Sector no disponible; consulte /api/cortes")
    return [f for f in datos["filas"] if (periodo is None or f["periodo"] == periodo)
            and (sector is None or f["sector"] == sector)]


def es_comun(fila, versiones=VERSIONES):
    return fila["cobertura_completa"] and all(
        fila["predicciones"][v][m] is not None for v in versiones for m in METODOS)


def evaluar(filas, versiones=VERSIONES):
    comunes = [f for f in filas if es_comun(f, versiones)]
    total = math.fsum(f["observado"] for f in comunes)
    metricas = []
    # El modelo final se evalúa solo si hay predicciones suyas (resultados reales de IV).
    con_final = any(f["predicciones"][v].get(FINAL) is not None for f in filas for v in versiones)
    for version in versiones:
        for metodo in (METODOS_UI if con_final else METODOS):
            if any(f["predicciones"][version].get(metodo) is None for f in comunes):
                # El modelo final solo existe en IV: sin soporte completo, métricas vacías.
                metricas.append(dict(version=version, metodo=metodo, n=0, n_cortes=0,
                                     MAE=None, WAPE_pct=None, sesgo_pct=None))
                continue
            errores = [f["predicciones"][version][metodo] - f["observado"] for f in comunes]
            absoluto = math.fsum(abs(e) for e in errores)
            metricas.append(dict(version=version, metodo=metodo, n=len(comunes),
                n_cortes=len({f["periodo"] for f in comunes}),
                MAE=absoluto / len(comunes) if comunes else None,
                WAPE_pct=100 * absoluto / total if total > 0 else None,
                sesgo_pct=100 * math.fsum(errores) / total if total > 0 else None))
    return dict(metricas=metricas, cobertura=dict(n_total=len(filas),
        n_completas=sum(f["cobertura_completa"] for f in filas), n_evaluadas=len(comunes),
        n_incompletas=sum(not f["cobertura_completa"] for f in filas),
        n_completas_sin_historia=sum(f["cobertura_completa"] and f["n_antecedentes"] == 0 for f in filas),
        n_completas_fuera_comparacion=sum(f["cobertura_completa"] and not es_comun(f, versiones) for f in filas),
        cobertura_pct=100 * len(comunes) / len(filas) if filas else None))


def crear_app(carpeta=RESULTADOS):
    @asynccontextmanager
    async def lifespan(app):
        # Snapshot consistente al iniciar; reiniciar después de regenerar resultados.
        app.state.datos = leer_resultados(carpeta)
        yield

    app = FastAPI(title="Demanda BUS Santiago", version="1.0.0", lifespan=lifespan,
                  description="Evaluación retrospectiva de Subidas laborales. Solo lectura; porcentajes en WAPE_pct.")
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")

    @app.get("/", include_in_schema=False)
    def inicio():
        return FileResponse(WEB / "static/index.html")

    @app.get("/api/cortes")
    def cortes(request: Request):
        datos = request.app.state.datos
        return dict(cortes=datos["cortes"], sectores=datos["sectores"], metodos=METODOS_UI, versiones=VERSIONES,
                    unidad=UNIDAD, ganador_numerico=datos["ganador_numerico"], criterio=datos["criterio"],
                    eleccion_academica=datos["eleccion_academica"], modelo_final=datos["modelo_final"],
                    fuentes=datos["fuentes"],
                    alcance="Dos cortes de evaluación retrospectiva; no demanda en tiempo real ni pasajeros únicos.")

    @app.get("/api/perfil")
    def perfil(request: Request, periodo: str, sector: str):
        filas = sorted(filtrar(request.app.state.datos, periodo, sector), key=lambda f: f["media_hora"])
        return dict(periodo=periodo, sector=sector, unidad=UNIDAD,
                    franjas=[dict(f, clave_comun=es_comun(f)) for f in filas])

    @app.get("/api/evaluacion")
    def evaluacion(request: Request, periodo: str | None = None, sector: str | None = None):
        filas = filtrar(request.app.state.datos, periodo, sector)
        return dict(periodo=periodo, sector=sector, **evaluar(filas),
                    soporte="Mismas claves completas para las ocho series III/IV; cobertura respecto a la rejilla nominal.",
                    unidad_error=UNIDAD, unidad_wape="porcentaje")

    return app


app = crear_app()
