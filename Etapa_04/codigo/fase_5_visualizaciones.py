#!/usr/bin/env python3
"""Fase 5 — Preparar visualizaciones y resultados para la feria de Data Science.

Genera los gráficos del análisis:
  1. Evolución mensual de subidas lun-vie por sector y periodo
  2. Comparación de subidas: días normales vs. feriados IR vs. RE
  3. Perfil horario (media_hora) de días normales lun-vie
  4. Tabla resumen de coeficientes del modelo con dummies

Entrada:
  Etapa_04/datos/paneles/panel_diario_con_dummies.csv
  Etapa_04/datos/agregados/demanda_mensual_sector.csv
  Etapa_04/resultados/modelos/diario/analisis_efecto_feriados.csv
  Etapa_04/resultados/modelos/diario/modelo_dummies_coeficientes.csv

Salidas:
  Etapa_04/resultados/figuras/fig_demanda_mensual.png
  Etapa_04/resultados/figuras/fig_efecto_feriados.png
  Etapa_04/resultados/figuras/fig_perfil_horario.png
  Etapa_04/resultados/figuras/fig_coeficientes.png
  Etapa_04/resultados/auditoria/perfil_horario_cobertura.csv
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

from fase_0_panel_diario import SECTORES

ROOT = Path(__file__).resolve().parents[2]
DATOS = ROOT / "Etapa_04" / "datos"
RESULTADOS = ROOT / "Etapa_04/resultados/figuras"
MODELOS = ROOT / "Etapa_04/resultados/modelos/diario"
AUDITORIA = ROOT / "Etapa_04/resultados/auditoria"

COLORES_SECTOR = {"Oriente": "#1976D2", "Sur": "#388E3C"}
COLORES_TIPO = {"Normal": "#455A64", "Feriado_IR": "#D32F2F", "Feriado_RE": "#F57C00"}


def fig_demanda_mensual():
    """Promedio diario observado por corte: no es el total de un mes."""
    ruta = DATOS / "agregados" / "demanda_mensual_sector.csv"
    if not ruta.exists():
        print(f"  ⚠ No encontrado: {ruta.name}")
        return

    df = pd.read_csv(ruta)
    sectores = sorted(df["sector"].unique())

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=False)
    fig.suptitle("Demanda diaria observada por mes de referencia — lunes a viernes\n"
                 "Cobertura parcial: no representa totales mensuales",
                 fontsize=13, fontweight="bold")

    for ax, sector in zip(axes, sectores):
        sub = df[df["sector"] == sector].sort_values("periodo")
        bars = ax.bar(sub["periodo"], sub["subidas_promedio_dia"] / 1_000,
                      color=COLORES_SECTOR.get(sector, "#607D8B"), width=0.6, alpha=0.85, edgecolor="white")
        ax.bar_label(bars, fmt="{:.0f}K", padding=3, fontsize=9)
        ax.set_title(f"Sector {sector}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Período", fontsize=10)
        ax.set_ylabel("Subidas expandidas/día observado (miles)", fontsize=10)
        ax.tick_params(axis="x", rotation=30)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:.0f}K"))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_ylim(0, max(sub["subidas_promedio_dia"].max() / 1_000 * 1.2, 1))

    plt.tight_layout()
    salida = RESULTADOS / "fig_demanda_mensual.png"
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  ✓ {salida.name}")


def fig_efecto_feriados():
    """Gráfico de barras: comparación días normales vs feriados."""
    ruta = MODELOS / "analisis_efecto_feriados.csv"
    if not ruta.exists():
        print(f"  ⚠ No encontrado: {ruta.name}")
        return

    df = pd.read_csv(ruta)
    if df.empty:
        print("  ⚠ No hay datos de efecto feriados (posiblemente sin feriados en el panel)")
        return

    sectores = sorted(df["sector"].unique())
    tipos = ["Normal", "Feriado_IR", "Feriado_RE"]
    tipos_presentes = tipos
    if not df.loc[df["tipo_dia_etiqueta"].ne("Normal"), "n_dias"].gt(0).any():
        fig, ax = plt.subplots(figsize=(10, 3))
        ax.axis("off")
        ax.text(0.5, 0.5, "Sin feriados observados en los días lunes a viernes disponibles.\n"
                "Las dummies están construidas, pero su efecto no es estimable.\n"
                "Ausencia de observaciones no significa efecto cero.",
                ha="center", va="center", transform=ax.transAxes, fontsize=12)
        fig.savefig(RESULTADOS / "fig_efecto_feriados.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print("  ✓ fig_efecto_feriados.png (limitación de la muestra)")
        return

    fig, axes = plt.subplots(1, len(sectores), figsize=(6 * len(sectores), 5), sharey=False)
    if len(sectores) == 1:
        axes = [axes]

    fig.suptitle(
        "Efecto de feriados sobre subidas de buses (días lun-vie)\n"
        "(Recomendación R2: dummies irrenunciable y renunciable)",
        fontsize=13, fontweight="bold"
    )

    for ax, sector in zip(axes, sectores):
        sub = df[df["sector"] == sector]
        sub = sub[sub["tipo_dia_etiqueta"].isin(tipos_presentes)]
        sub = sub.set_index("tipo_dia_etiqueta").reindex(tipos_presentes)

        vals = sub["promedio_subidas_dia"].values / 1_000
        colores = [COLORES_TIPO.get(t, "#607D8B") for t in tipos_presentes]
        bars = ax.bar(tipos_presentes, vals, color=colores, width=0.5, alpha=0.85, edgecolor="white")

        for bar, row_tipo in zip(bars, tipos_presentes):
            if pd.isna(sub.loc[row_tipo, "promedio_subidas_dia"]):
                ax.text(bar.get_x() + bar.get_width() / 2, 0, "Sin datos", ha="center", fontsize=9)
                continue
            pct_row = sub.loc[row_tipo, "variacion_pct"] if row_tipo != "Normal" else 0
            label = f"{bar.get_height():.1f}K"
            if row_tipo != "Normal" and not np.isnan(pct_row):
                label += f"\n({pct_row:+.1f}%)"
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                    label, ha="center", va="bottom", fontsize=9)

        ax.set_title(f"Sector {sector}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Tipo de día", fontsize=10)
        ax.set_ylabel("Prom. subidas/día (miles)", fontsize=10)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.set_ylim(0, (sub["promedio_subidas_dia"].max() / 1_000) * 1.3)

    plt.tight_layout()
    salida = RESULTADOS / "fig_efecto_feriados.png"
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  ✓ {salida.name}")


def construir_perfil_horario(df: pd.DataFrame) -> pd.DataFrame:
    normales = df[df["es_feriado"].eq(0)]
    diario = normales.groupby(["fecha", "sector", "media_hora"], as_index=False).agg(
        subidas=("subidas", "sum"), n_comunas=("comuna", "nunique"))
    diario["subidas"] = diario["subidas"].where(diario["n_comunas"].eq(
        diario["sector"].map({s: len(cs) for s, cs in SECTORES.items()})))
    franjas = [f"{h:02}:{m:02}:00" for h in range(24) for m in [0, 30]]
    rejilla = pd.MultiIndex.from_product([sorted(df["sector"].unique()), franjas],
                                        names=["sector", "media_hora"])
    perfil = diario.groupby(["sector", "media_hora"]).agg(
        subidas_promedio=("subidas", "mean"), n_dias_completos=("subidas", "count")).reindex(rejilla).reset_index()
    perfil["n_dias_completos"] = perfil["n_dias_completos"].fillna(0).astype(int)
    perfil["n_dias_esperados"] = normales["fecha"].nunique()
    perfil["subidas_promedio"] = perfil["subidas_promedio"].where(
        perfil["n_dias_completos"].eq(perfil["n_dias_esperados"]))
    return perfil


def fig_perfil_horario():
    """Perfil horario (media_hora) promedio para días normales lun-vie."""
    ruta = DATOS / "paneles" / "panel_diario_con_dummies.csv"
    if not ruta.exists():
        print(f"  ⚠ No encontrado: {ruta.name}")
        return

    df = pd.read_csv(ruta, parse_dates=["fecha"])
    perfil = construir_perfil_horario(df)
    perfil.to_csv(AUDITORIA / "perfil_horario_cobertura.csv", index=False)

    sectores = sorted(perfil["sector"].unique())
    fig, axes = plt.subplots(len(sectores), 1, figsize=(14, 5 * len(sectores)), sharex=False)
    if len(sectores) == 1:
        axes = [axes]

    fig.suptitle(
        "Perfil horario sectorial — días normales lun-vie\n"
        "Sumas diarias; cada franja requiere todas las comunas y todas las fechas normales",
        fontsize=13, fontweight="bold"
    )

    for ax, sector in zip(axes, sectores):
        sub = perfil[perfil["sector"] == sector].copy()
        ticks = np.arange(48) / 2
        ax.fill_between(ticks, sub["subidas_promedio"], alpha=0.3,
                        color=COLORES_SECTOR.get(sector, "#607D8B"))
        ax.plot(ticks, sub["subidas_promedio"], color=COLORES_SECTOR.get(sector, "#607D8B"),
                linewidth=2)
        # Marcar picos de mañana y tarde
        ax.set_title(f"Sector {sector}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Franja horaria", fontsize=10)
        ax.set_ylabel("Subidas promedio/franja", fontsize=10)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        # Etiquetas de hora cada 4 franjas
        ax.set_xticks(ticks[::4])
        ax.set_xticklabels(sub["media_hora"].iloc[::4].str[:5], rotation=45, fontsize=8)

    plt.tight_layout()
    salida = RESULTADOS / "fig_perfil_horario.png"
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  ✓ {salida.name}")


def fig_coeficientes():
    """Tabla visual de coeficientes del modelo con dummies."""
    ruta = MODELOS / "modelo_dummies_coeficientes.csv"
    ruta_m = MODELOS / "modelo_dummies_metricas.csv"
    if not ruta.exists():
        print(f"  ⚠ No encontrado: {ruta.name}")
        return

    coef = pd.read_csv(ruta)
    metr = pd.read_csv(ruta_m) if ruta_m.exists() else pd.DataFrame()

    fig, ax = plt.subplots(figsize=(14, 5))
    ax.axis("off")
    fig.suptitle(
        "Modelo con variables dummy de feriados\n(Recomendación R2: irrenunciable y renunciable)",
        fontsize=13, fontweight="bold"
    )

    # Preparar tabla
    rows = []
    for _, r in coef.iterrows():
        p_str = f"{r['p_valor']:.3f}" if not pd.isna(r.get("p_valor")) else "—"
        sig = ""
        if not pd.isna(r.get("p_valor")):
            if r["p_valor"] < 0.01:
                sig = "***"
            elif r["p_valor"] < 0.05:
                sig = "**"
            elif r["p_valor"] < 0.10:
                sig = "*"
        coef_str = f"{r['coeficiente']:,.0f}" if not pd.isna(r.get("coeficiente")) else "—"
        estado = r.get("estado", "estimado")
        rows.append([r["sector"], r["variable"], coef_str + sig, p_str,
                     "Sin categoría observada" if estado == "categoria_no_observada" else estado])

    if rows:
        col_labels = ["Sector", "Variable", "Coeficiente", "p-valor", "Estado"]
        table = ax.table(
            cellText=rows,
            colLabels=col_labels,
            loc="center",
            cellLoc="center",
        )
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.scale(1.4, 1.8)

        # Colorear encabezado
        for j in range(len(col_labels)):
            table[0, j].set_facecolor("#37474F")
            table[0, j].set_text_props(color="white", fontweight="bold")

    # Agregar nota de significancia
    ax.text(0.5, 0.02, "— = no estimable. p-valores OLS exploratorios, no efecto causal.\n"
            "* p<0.10  ** p<0.05  *** p<0.01", 
            ha="center", va="bottom", transform=ax.transAxes, fontsize=9, style="italic")

    # Agregar métricas R² si disponibles
    if not metr.empty and "r2" in metr.columns:
        nota = "  ".join(
            f"R²({r['sector']})={r['r2']:.4f}" for _, r in metr.iterrows() if not pd.isna(r["r2"])
        )
        ax.text(0.5, 0.95, nota, ha="center", va="top", transform=ax.transAxes, fontsize=9)

    plt.tight_layout()
    salida = RESULTADOS / "fig_coeficientes.png"
    plt.savefig(salida, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  ✓ {salida.name}")


def main():
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    AUDITORIA.mkdir(parents=True, exist_ok=True)
    print("Generando visualizaciones para la feria ...\n")

    fig_demanda_mensual()
    fig_efecto_feriados()
    fig_perfil_horario()
    fig_coeficientes()

    print(f"\n✓ Todas las figuras guardadas en {RESULTADOS}")


if __name__ == "__main__":
    main()
