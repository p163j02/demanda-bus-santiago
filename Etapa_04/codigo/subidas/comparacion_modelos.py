"""Cuatro métodos laborales y comparación justa con III, adaptado de su Hito 2.

Parámetros y empate se fijan antes de evaluar. Sin tuning sobre abril de 2026.
Cada ejemplo usa baselines anteriores a su propio corte; objetivo residual log.
"""
import hashlib
import json
import sys

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

if __package__:
    from .base_reproducible import (ROOT, RESULTADOS, FUENTES, PERIODOS, CLAVES, SECTORES,
                                   cargar_base, pronosticar, metricas_grupo, sha256)
    from .analisis_sectores import etiquetar
else:
    from base_reproducible import (ROOT, RESULTADOS, FUENTES, PERIODOS, CLAVES, SECTORES,
                                 cargar_base, pronosticar, metricas_grupo, sha256)
    from analisis_sectores import etiquetar

SALIDA = RESULTADOS
ANTERIOR = ROOT / "Etapa_03/resultados/hito_2/predicciones_modelos.csv"
PRUEBAS = ["2025-11", "2026-04"]
N_COMUNAS = {s: len(c) for s, c in SECTORES.items()}
FEATURES = ["log_media", "log_ultimo", "hora_sin", "hora_cos", "temporada_nov", "sector_sur"]
METODOS = ["Media histórica", "Último observado", "Ridge (log)", "Gradient Boosting (log)"]
RIDGE_ALPHA = 10.0
GB_PARAMS = dict(max_iter=200, learning_rate=0.05, max_depth=3, min_samples_leaf=10,
                 l2_regularization=1.0, early_stopping=False, random_state=0)
TOLERANCIA_EMPATE_PP = 0.1  # puntos porcentuales de WAPE, no proporción


def construir_tabla(perfil=None):
    if perfil is None:
        _, _, perfil = cargar_base()
    assert perfil.tipo_dia.eq("LABORAL").all()
    pred = pd.concat([pronosticar(perfil, corte) for corte in PERIODOS], ignore_index=True)
    ancho = pred.pivot(index=CLAVES, columns="metodo", values="prediccion").reset_index()
    ancho = ancho.rename(columns={"Media histórica": "media", "Último observado": "ultimo"})
    info = pred[pred.metodo.eq("Media histórica")][CLAVES + ["observado", "cobertura_completa",
                      "n_antecedentes", "ultimo_antecedente", "q1", "q2"]]
    tabla = info.merge(ancho, on=CLAVES, validate="one_to_one")
    minutos = tabla.media_hora.str[:2].astype(int) * 60 + tabla.media_hora.str[3:].astype(int)
    tabla["hora_sin"] = np.sin(2 * np.pi * minutos / 1440)
    tabla["hora_cos"] = np.cos(2 * np.pi * minutos / 1440)
    tabla["log_media"] = np.log1p(tabla.media)
    tabla["log_ultimo"] = np.log1p(tabla.ultimo)
    tabla["temporada_nov"] = tabla.periodo.str.endswith("-11").astype(int)
    tabla["sector_sur"] = tabla.sector.eq("Sur").astype(int)
    return tabla.reset_index(drop=True)


def modelos():
    return {
        "Ridge (log)": lambda: make_pipeline(StandardScaler(), Ridge(alpha=RIDGE_ALPHA)),
        "Gradient Boosting (log)": lambda: HistGradientBoostingRegressor(**GB_PARAMS),
    }


def agregar_etiquetas(out):
    out = out.copy()
    divisor = out.sector.map(N_COMUNAS)
    out["etiqueta_real"] = [etiquetar(v, 0, a, b) if pd.notna(v) and pd.notna(a)
                            else "Sin dato completo" for v, a, b in zip(out.observado / divisor, out.q1, out.q2)]
    out["etiqueta_predicha"] = [etiquetar(v, 0, a, b) if pd.notna(v) and pd.notna(a)
                                else "Sin historial" for v, a, b in zip(out.prediccion / divisor, out.q1, out.q2)]
    return out


def predecir_ml(tabla):
    assert tabla.tipo_dia.eq("LABORAL").all()
    filas, ajustes = [], []
    antecedentes = np.isfinite(tabla[FEATURES]).all(axis=1)
    for corte in PRUEBAS:
        entreno = tabla[tabla.periodo.lt(corte) & antecedentes & tabla.observado.notna()
                       & tabla.cobertura_completa]
        prueba = tabla[tabla.periodo.eq(corte)].copy()
        aptas = np.isfinite(prueba[FEATURES]).all(axis=1)
        assert entreno.empty or entreno.periodo.max() < corte, "Fuga temporal"
        y = np.log1p(entreno.observado) - entreno.log_media
        for nombre, fabrica in modelos().items():
            p = pd.Series(np.nan, index=prueba.index)
            ajuste = dict(periodo=corte, metodo=nombre, n_entreno=len(entreno),
                          cortes_entreno=sorted(entreno.periodo.unique().tolist()),
                          estado="sin_entrenamiento")
            if len(entreno):
                modelo = fabrica().fit(entreno[FEATURES], y)
                if aptas.any():
                    p.loc[aptas] = np.maximum(0, np.expm1(prueba.loc[aptas, "log_media"].to_numpy()
                                                      + modelo.predict(prueba.loc[aptas, FEATURES])))
                ajuste["estado"] = "ajustado"
                # Huella de X/y: objetivos de prueba/futuros no pueden alterar el ajuste.
                ajuste["entrenamiento_sha256"] = hashlib.sha256(
                    pd.util.hash_pandas_object(entreno[CLAVES + FEATURES + ["observado"]],
                                              index=False).to_numpy().tobytes()).hexdigest()
                if nombre == "Ridge (log)":
                    ajuste.update(coeficientes=modelo[-1].coef_.tolist(),
                                  intercepto=float(modelo[-1].intercept_),
                                  media_escalado=modelo[0].mean_.tolist(), escala=modelo[0].scale_.tolist())
                else:
                    ajuste["n_iter"] = int(modelo.n_iter_)
            ajustes.append(ajuste)
            filas.append(prueba.assign(metodo=nombre, prediccion=p, n_entreno=len(entreno)))
        for nombre, col in [(METODOS[0], "media"), (METODOS[1], "ultimo")]:
            filas.append(prueba.assign(metodo=nombre, prediccion=prueba[col], n_entreno=len(entreno)))
    out = pd.concat(filas, ignore_index=True)
    valores = out.prediccion.dropna()
    assert np.isfinite(valores).all() and valores.ge(0).all()
    return agregar_etiquetas(out), ajustes


def evaluables(pred):
    return pred[pred.cobertura_completa & pred.observado.notna() & pred.prediccion.notna()].copy()


def claves_comunes(pred, columnas_modelo):
    validas = evaluables(pred)
    n_modelos = pred[columnas_modelo].drop_duplicates().shape[0]
    conteo = validas.groupby(CLAVES).size()
    return conteo[conteo.eq(n_modelos)].reset_index()[CLAVES]


def resumir(pred, soporte, claves):
    """Conservar grupos sin soporte: n=0, errores vacíos; denominador nominal fijo."""
    filas = []
    for valores, nominal in soporte.groupby(claves, sort=False):
        valores = valores if isinstance(valores, tuple) else (valores,)
        grupo = pred
        for k, v in zip(claves, valores):
            grupo = grupo[grupo[k].eq(v)]
        n_total = len(nominal)
        filas.append(dict(zip(claves, valores), **metricas_grupo(grupo), n_total=n_total,
                          n_completas=int(nominal.cobertura_completa.sum()),
                          cobertura_pct=100 * len(grupo) / n_total if n_total else np.nan))
    return pd.DataFrame(filas)


def comparar_anterior(pred, anterior=None):
    old = pd.read_csv(ANTERIOR) if anterior is None else anterior.copy()
    old = old[old.tipo_dia.eq("LABORAL") & old.periodo.isin(PRUEBAS) & old.metodo.isin(METODOS)].copy()
    assert not old.duplicated(CLAVES + ["metodo"]).any()
    valores = old.prediccion.dropna()
    assert np.isfinite(valores).all() and valores.ge(0).all(), "Predicciones de III inválidas"
    cotejo_claves = old[CLAVES + ["metodo"]].merge(
        pred[CLAVES + ["metodo"]], on=CLAVES + ["metodo"], how="left", indicator=True,
        validate="one_to_one")
    assert cotejo_claves._merge.eq("both").all(), "III tiene claves fuera de la rejilla laboral de IV"
    contexto = pred[pred.metodo.eq(METODOS[0])][CLAVES + ["observado", "cobertura_completa", "q1", "q2"]]
    old = old.merge(contexto, on=CLAVES, validate="many_to_one", suffixes=("_iii", ""))
    np.testing.assert_allclose(old.observado_iii, old.observado, equal_nan=True, rtol=1e-9)
    # Igual denominador nominal: III solo archivó filas evaluables. Sus ausencias
    # se conservan vacías al alinearlas a la rejilla de IV, no como ceros.
    old = pred.drop(columns=["prediccion", "etiqueta_real", "etiqueta_predicha"]).merge(
        old[CLAVES + ["metodo", "prediccion"]], on=CLAVES + ["metodo"],
        how="left", validate="one_to_one")
    # Reetiquetar ambas versiones con los mismos umbrales laborales, nunca los de III.
    old = agregar_etiquetas(old)
    ambos = pd.concat([pred.assign(version="IV laboral"), old.assign(version="III filtrada")], ignore_index=True)
    comunes = claves_comunes(ambos, ["version", "metodo"])
    comparables = evaluables(ambos).merge(comunes, on=CLAVES, validate="many_to_one")
    return comparables, resumir(comparables, ambos, ["version", "metodo"]), comunes


SENSIBILIDAD_2023 = RESULTADOS / "sensibilidad_2023" / "resumen.json"
REGLA_MODELO_FINAL = ("Si un método con historial ampliado 2023 supera al ganador numérico de IV sobre las "
                      "mismas claves y el IC 95 % bootstrap de la diferencia excluye 0, es el modelo final.")


def aplicar_modelo_final(seleccion, ruta=SENSIBILIDAD_2023):
    """Elección final con la sensibilidad al historial 2023, si existe y es concluyente.

    `ganador_numerico` conserva el resultado del experimento con cuatro cortes; solo
    `eleccion_academica` y `modelo_final` reflejan la evidencia ampliada.
    """
    if not ruta.exists():
        return seleccion
    resumen = json.loads(ruta.read_text(encoding="utf-8"))
    referencia = f"IV original (2024-11 →) | {seleccion['ganador_numerico']}"
    mejor = resumen["ranking"][0]
    if (resumen.get("referencia") != referencia or not mejor["historial"].startswith("IV + 2023")
            or not mejor["dif_IC95_sup"] < 0 or resumen["claves_evaluadas"] != seleccion["n_claves_comunes"]):
        return seleccion
    seleccion = dict(seleccion, eleccion_academica=mejor["metodo"])
    seleccion["modelo_final"] = dict(
        metodo=mejor["metodo"], historial="Subidas laborales 2023-04 → 2026-04 (7 cortes)",
        WAPE_pct=mejor["WAPE_pct"], WAPE_por_corte={p: mejor[f"WAPE_{p}"] for p in PRUEBAS},
        dif_vs_ganador_numerico_pp=mejor["dif_vs_ultimo_obs_pp"],
        dif_IC95=[mejor["dif_IC95_inf"], mejor["dif_IC95_sup"]], n_claves=resumen["claves_evaluadas"],
        parametros=resumen["parametros"], regla=REGLA_MODELO_FINAL,
        fuente=str(ruta.relative_to(ROOT)).replace("\\", "/"), fuente_sha256=sha256(ruta),
        limites=resumen["limites"])
    return seleccion


def main():
    tabla = construir_tabla()
    pred, ajustes = predecir_ml(tabla)
    comunes = claves_comunes(pred, ["metodo"])
    comun = evaluables(pred).merge(comunes, on=CLAVES, validate="many_to_one")
    comparacion, metricas_versiones, claves_versiones = comparar_anterior(pred)
    salidas = {"predicciones_modelos.csv": pred, "claves_comunes.csv": comunes,
               "comparacion_anterior_nueva.csv": comparacion,
               "metricas_anterior_nueva.csv": metricas_versiones,
               "claves_comparacion_anterior_nueva.csv": claves_versiones}
    for muestra, datos in [("individuales", evaluables(pred)), ("comunes", comun)]:
        for nombre, claves in [("conjuntas", ["metodo"]), ("por_corte", ["periodo", "metodo"]),
                               ("por_sector", ["periodo", "sector", "metodo"]),
                               ("por_franja", ["periodo", "sector", "media_hora", "metodo"])]:
            salidas[f"metricas_{nombre}_{muestra}.csv"] = resumir(datos, pred, claves)
    ranking = salidas["metricas_conjuntas_comunes.csv"].sort_values(["WAPE_pct", "MAE"], na_position="last")
    validos = ranking[ranking.WAPE_pct.notna()]
    ganador = validos.iloc[0].metodo if len(validos) else None
    empatados = validos[validos.WAPE_pct.le(validos.WAPE_pct.min() + TOLERANCIA_EMPATE_PP)].metodo.tolist()
    eleccion = "Ridge (log)" if "Ridge (log)" in empatados else ganador
    seleccion = dict(criterio="Menor WAPE_pct conjunto sobre claves completas comunes de 2025-11 + 2026-04",
                     tolerancia_empate_pp=TOLERANCIA_EMPATE_PP, ganador_numerico=ganador,
                     eleccion_academica=eleccion, empatados_practicos=empatados,
                     regla_academica="Preferir Ridge solo dentro de 0.1 pp del mejor WAPE; no forzar GB.",
                     variables=FEATURES, ridge_alpha=RIDGE_ALPHA, ridge_escalado="StandardScaler solo entrenamiento",
                     gb_parametros=GB_PARAMS, tuning="Parámetros fijos a priori; sin validación aleatoria ni tuning externo",
                     pruebas=PRUEBAS, ajustes=ajustes, n_claves_comunes=len(comunes),
                     n_claves_comparacion_versiones=len(claves_versiones),
                     ranking=ranking.replace({np.nan: None}).to_dict("records"),
                     wape_por_corte=salidas["metricas_por_corte_comunes.csv"].replace({np.nan: None}).to_dict("records"),
                     fuentes_sha256={str(p.relative_to(ROOT)): sha256(p) for p in FUENTES + [ANTERIOR]},
                     versiones=dict(python=sys.version.split()[0], sklearn=sklearn.__version__,
                                    pandas=pd.__version__, numpy=np.__version__),
                     unidad="Suma sectorial de promedios Subidas laborales por corte y franja; no total diario fechado/mensual",
                     limites=["Cuatro cortes discontinuos; solo uno/dos cortes objetivo para entrenar.",
                              "Evaluación retrospectiva no ciega; no prueba de mejora operativa.",
                              "Sin feriados, nuevos históricos ni predictores Etapas."])
    seleccion = aplicar_modelo_final(seleccion)
    SALIDA.mkdir(parents=True, exist_ok=True)
    for nombre, frame in salidas.items():
        frame.to_csv(SALIDA / nombre, index=False)
    (SALIDA / "seleccion.json").write_text(json.dumps(seleccion, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(ranking.to_string(index=False))
    print("Ganador numérico:", ganador, "| elección académica:", seleccion["eleccion_academica"])


if __name__ == "__main__":
    main()
