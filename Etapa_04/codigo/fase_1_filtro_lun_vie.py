#!/usr/bin/env python3
"""Fase 1 — Filtrar solo días lunes a viernes.

Lee el panel diario raw y conserva únicamente los registros donde
dia_semana ∈ {0,1,2,3,4} (lunes a viernes). Descarta sábado (5) y domingo (6).

Entrada:  Etapa_04/datos/paneles/panel_diario_raw.csv
Salida:   Etapa_04/datos/paneles/panel_diario_lun_vie.csv
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from validar_panel_diario import validar_panel

ROOT = Path(__file__).resolve().parents[2]
ENTRADA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_raw.csv"
SALIDA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_lun_vie.csv"


def main():
    print("Cargando panel diario raw ...", flush=True)
    df = pd.read_csv(ENTRADA, parse_dates=["fecha"])
    validar_panel(df)

    total = len(df)
    dias_antes = df["dia_semana"].value_counts().sort_index()
    print(f"Total registros antes del filtro: {total:,}")
    print("Distribución dia_semana (0=Lun, 6=Dom):")
    print(dias_antes.to_string())

    # Filtro: solo lunes a viernes
    df_lv = df[df["dia_semana"] < 5].copy()

    descartados = total - len(df_lv)
    print(f"\nRegistros descartados (sáb+dom): {descartados:,} ({100*descartados/total:.1f}%)")
    print(f"Registros conservados (lun-vie): {len(df_lv):,} ({100*len(df_lv)/total:.1f}%)")

    # Distribución final
    print("\nDistribución por dia_semana tras filtro:")
    print(df_lv["dia_semana"].value_counts().sort_index().to_string())

    print("\nFechas disponibles por periodo:")
    for periodo, grp in df_lv.groupby("periodo"):
        fechas = sorted(grp["fecha"].dt.date.unique())
        print(f"  {periodo}: {fechas}")

    df_lv = df_lv.sort_values(["periodo", "fecha", "sector", "comuna", "media_hora"]).reset_index(drop=True)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df_lv.to_csv(SALIDA, index=False)
    print(f"\n✓ Panel lun-vie guardado: {SALIDA}")
    print(f"  Filas: {len(df_lv):,}")

    estadisticas = []
    for muestra, panel in [("todos", df), ("lun_vie", df_lv)]:
        diario = panel.groupby(["periodo", "sector", "fecha"], as_index=False)["subidas"].sum()
        resumen = diario.groupby(["periodo", "sector"], as_index=False).agg(
            n_dias=("fecha", "nunique"), subidas_total=("subidas", "sum"),
            promedio_subidas_dia=("subidas", "mean"))
        resumen["filas"] = panel.groupby(["periodo", "sector"]).size().reindex(
            pd.MultiIndex.from_frame(resumen[["periodo", "sector"]])).to_numpy()
        resumen["muestra"] = muestra
        estadisticas.append(resumen)
    salida_estadisticas = ROOT / "Etapa_04/resultados/auditoria/impacto_filtro_lun_vie.csv"
    salida_estadisticas.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(estadisticas, ignore_index=True).to_csv(salida_estadisticas, index=False)


if __name__ == "__main__":
    main()
