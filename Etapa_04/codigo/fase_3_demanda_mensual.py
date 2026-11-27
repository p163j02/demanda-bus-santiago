#!/usr/bin/env python3
"""Fase 3: agregado por mes de fecha, conservando la cobertura observada.

subidas_total suma únicamente días disponibles. subidas_mes_lun_vie solo
se publica con todas las fechas lun-vie y celdas comuna/franja del mes; no se extrapolan feriados
sin observaciones. El análisis de feriados cuenta días, no filas/franjas.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from fase_0_panel_diario import SECTORES

ROOT = Path(__file__).resolve().parents[2]
ENTRADA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_con_dummies.csv"
SALIDA_MENSUAL = ROOT / "Etapa_04" / "datos" / "agregados" / "demanda_mensual.csv"
SALIDA_SECTOR = ROOT / "Etapa_04" / "datos" / "agregados" / "demanda_mensual_sector.csv"
SALIDA_FERIADOS = ROOT / "Etapa_04" / "resultados" / "modelos" / "diario" / "analisis_efecto_feriados.csv"
TIPOS = ["Normal", "Feriado_IR", "Feriado_RE"]


def agregar_mensual(df: pd.DataFrame, por_comuna: bool = True) -> pd.DataFrame:
    df = df.copy()
    df["periodo"] = df["fecha"].dt.strftime("%Y-%m")
    claves = ["periodo", "sector"] + (["comuna"] if por_comuna else [])
    diario = df.groupby(claves + ["fecha"], as_index=False).agg(
        subidas=("subidas", "sum"), filas_observadas=("subidas", "size"),
        feriado_irrenunciable=("feriado_irrenunciable", "max"),
        feriado_renunciable=("feriado_renunciable", "max"),
    )
    esperadas = 48 if por_comuna else diario["sector"].map({s: 48 * len(cs) for s, cs in SECTORES.items()})
    diario["celdas_completas"] = diario["filas_observadas"].eq(esperadas)
    mensual = diario.groupby(claves, as_index=False).agg(
        subidas_total=("subidas", "sum"), n_dias=("fecha", "nunique"),
        dias_feriado_ir=("feriado_irrenunciable", "sum"),
        dias_feriado_re=("feriado_renunciable", "sum"),
        cobertura_celdas_completa=("celdas_completas", "all"),
    )
    mensual["n_dias_lv"] = mensual["n_dias"]
    mensual["dias_lun_vie_mes"] = mensual["periodo"].map(lambda mes: int(
        (pd.date_range(pd.Period(mes).start_time, pd.Period(mes).end_time).dayofweek < 5).sum()))
    mensual["cobertura_dias_pct"] = 100 * mensual["n_dias"] / mensual["dias_lun_vie_mes"]
    mensual["cobertura_mes_completa"] = (mensual["n_dias"].eq(mensual["dias_lun_vie_mes"])
                                         & mensual["cobertura_celdas_completa"])
    mensual["subidas_promedio_dia"] = mensual["subidas_total"] / mensual["n_dias"]
    mensual["subidas_mes_lun_vie"] = mensual["subidas_total"].where(mensual["cobertura_mes_completa"])
    return mensual


def analizar_feriados(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["tipo_dia_etiqueta"] = np.select(
        [df["feriado_irrenunciable"].eq(1), df["feriado_renunciable"].eq(1)],
        ["Feriado_IR", "Feriado_RE"], default="Normal")
    diario = df.groupby(["fecha", "sector", "tipo_dia_etiqueta"], as_index=False)["subidas"].sum()
    efecto = diario.groupby(["sector", "tipo_dia_etiqueta"]).agg(
        promedio_subidas_dia=("subidas", "mean"), n_dias=("fecha", "nunique"),
        min_subidas=("subidas", "min"), max_subidas=("subidas", "max"),
    ).reindex(pd.MultiIndex.from_product([sorted(df["sector"].unique()), TIPOS],
                                        names=["sector", "tipo_dia_etiqueta"])).reset_index()
    efecto["n_dias"] = efecto["n_dias"].fillna(0).astype(int)
    base = efecto[efecto["tipo_dia_etiqueta"].eq("Normal")].set_index("sector")["promedio_subidas_dia"]
    denominador = efecto["sector"].map(base).replace(0, np.nan)
    efecto["variacion_pct"] = 100 * (efecto["promedio_subidas_dia"] / denominador - 1)
    efecto["estado"] = np.where(efecto["n_dias"].eq(0), "sin_observaciones", "descriptivo_no_causal")
    return efecto


def main():
    df = pd.read_csv(ENTRADA, parse_dates=["fecha"])
    if df.empty or not df["fecha"].dt.dayofweek.lt(5).all():
        raise ValueError("Se requieren observaciones lunes a viernes.")
    SALIDA_MENSUAL.parent.mkdir(parents=True, exist_ok=True)
    SALIDA_FERIADOS.parent.mkdir(parents=True, exist_ok=True)
    agregar_mensual(df).to_csv(SALIDA_MENSUAL, index=False)
    sector = agregar_mensual(df, por_comuna=False)
    sector.to_csv(SALIDA_SECTOR, index=False)
    analizar_feriados(df).to_csv(SALIDA_FERIADOS, index=False)
    print(sector.to_string(index=False))
    print("✓ Agregados por mes: los totales mensuales con cobertura parcial quedan vacíos.")


if __name__ == "__main__":
    main()
