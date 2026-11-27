#!/usr/bin/env python3
"""Fase 2: catálogo nacional Chile 2022–2026 y dummies IR/RE.

holidays resuelve feriados móviles/adicionales. IR corresponde a los cinco
feriados obligatorios del comercio de Ley 19.973; RE a los demás del catálogo.
No es una clasificación de las excepciones laborales de cada persona.
"""
from pathlib import Path

import holidays
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ENTRADA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_lun_vie.csv"
SALIDA_PANEL = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_con_dummies.csv"
SALIDA_FERIADOS = ROOT / "Etapa_04" / "datos" / "calendario" / "feriados_chile.csv"
IRRENUNCIABLES = {(1, 1), (5, 1), (9, 18), (9, 19), (12, 25)}


def feriados_chile(year: int) -> list[dict]:
    calendario = holidays.Chile(years=[int(year)], language="es")
    return [{"fecha": fecha, "nombre": nombre,
             "tipo": "IR" if (fecha.month, fecha.day) in IRRENUNCIABLES else "RE"}
            for fecha, nombre in sorted(calendario.items()) if fecha.year == year]


def agregar_dummies(df: pd.DataFrame, catalogo: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if df.empty or df["fecha"].isna().any() or not df["fecha"].dt.dayofweek.lt(5).all():
        raise ValueError("Se requiere un panel no vacío con fechas lunes a viernes.")
    if catalogo["fecha"].duplicated().any() or not catalogo["tipo"].isin(["IR", "RE"]).all():
        raise ValueError("Catálogo con fechas duplicadas o tipo inválido.")
    for tipo, columna in [("IR", "feriado_irrenunciable"), ("RE", "feriado_renunciable")]:
        df[columna] = df["fecha"].isin(catalogo.loc[catalogo["tipo"].eq(tipo), "fecha"]).astype(int)
    df["es_feriado"] = df["feriado_irrenunciable"] + df["feriado_renunciable"]
    assert df["es_feriado"].le(1).all()
    return df


def main():
    df = pd.read_csv(ENTRADA, parse_dates=["fecha"])
    years = sorted(set(range(2022, 2027)) | set(df["fecha"].dt.year))
    catalogo = pd.DataFrame([f for year in years for f in feriados_chile(year)])
    catalogo["fecha"] = pd.to_datetime(catalogo["fecha"])
    df = agregar_dummies(df, catalogo)
    SALIDA_FERIADOS.parent.mkdir(parents=True, exist_ok=True)
    catalogo.to_csv(SALIDA_FERIADOS, index=False)
    df.to_csv(SALIDA_PANEL, index=False)
    fechas = df.drop_duplicates("fecha")
    print(f"✓ Catálogo: {len(catalogo)} feriados; holidays {holidays.__version__}")
    print(f"✓ Panel: {len(df):,} filas; {len(fechas)} fechas lun-vie")
    print(fechas[["feriado_irrenunciable", "feriado_renunciable"]].sum().to_string())
    if not fechas["es_feriado"].any():
        print("Sin feriados observados: sus efectos no son estimables, no equivalen a cero.")


if __name__ == "__main__":
    main()
