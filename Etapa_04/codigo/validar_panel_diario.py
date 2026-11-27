#!/usr/bin/env python3
"""Audita el panel existente, inventaría ZIP y coteja BUS expandido vs. Subidas.

No relee los registros fuente: presencia de un corte no certifica su extracción.
Las franjas ausentes no se convierten en cero ni en una demanda comparable.
"""
import hashlib
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from fase_0_panel_diario import ETAPAS_DIR, MAPA_SECTOR, ROOT, SECTORES, miembros_csv

ENTRADA = ROOT / "Etapa_04/datos/paneles/panel_diario_raw.csv"
REFERENCIA = ROOT / "Etapa_02/resultados/panel_demanda_bus.csv"
RESULTADOS = ROOT / "Etapa_04/resultados/auditoria"
DIAGNOSTICOS = ROOT / "Etapa_04/resultados/diagnosticos"
CLAVES = ["periodo", "fecha", "comuna", "media_hora"]


def validar_panel(df: pd.DataFrame) -> None:
    requeridas = CLAVES + ["sector", "dia_semana", "subidas"]
    if df.empty or not set(requeridas).issubset(df.columns):
        raise ValueError("Panel vacío o faltan columnas.")
    if df[requeridas].isna().any().any() or df.duplicated(CLAVES).any():
        raise ValueError("Claves duplicadas o valores ausentes.")
    if not np.isfinite(df["subidas"]).all() or df["subidas"].lt(0).any():
        raise ValueError("Subidas no finitas o negativas.")
    if not df["periodo"].eq(df["fecha"].dt.strftime("%Y-%m")).all():
        raise ValueError("Período distinto al mes de fecha.")
    if not df["dia_semana"].eq(df["fecha"].dt.dayofweek).all():
        raise ValueError("Día de semana inconsistente.")
    if not df["comuna"].isin(MAPA_SECTOR).all() or not df["sector"].eq(df["comuna"].map(MAPA_SECTOR)).all():
        raise ValueError("Comuna/sector fuera de la delimitación.")
    if not df["media_hora"].str.fullmatch(r"(?:[01]\d|2[0-3]):(?:00|30):00").all():
        raise ValueError("Franja inválida.")


def cotejar_subidas(df: pd.DataFrame, ref: pd.DataFrame, fechas_fuente: dict | None = None) -> pd.DataFrame:
    lv = df[df["fecha"].dt.dayofweek.lt(5)].copy()
    dias_fuente = {}
    if fechas_fuente:
        grupos = []
        for periodo, grupo in lv.groupby("periodo"):
            fechas = pd.DatetimeIndex(list(fechas_fuente.get(periodo, []))).normalize().unique()
            if len(fechas):
                fechas = fechas[fechas.dayofweek < 5]
                dias_fuente[periodo] = len(fechas)
                grupo = grupo[grupo["fecha"].isin(fechas)]
            grupos.append(grupo)
        if grupos:
            lv = pd.concat(grupos, ignore_index=True)
    lv["media_hora"] = lv["media_hora"].str[:5]
    claves = ["periodo", "comuna", "media_hora"]
    reconstruido = lv.groupby(claves, as_index=False).agg(
        suma_etapas=("subidas", "sum"), dias_con_franja=("fecha", "nunique"))
    dias = lv.groupby("periodo")["fecha"].nunique()
    dias.update(pd.Series(dias_fuente, dtype=int))
    reconstruido["dias_disponibles"] = reconstruido["periodo"].map(dias)
    reconstruido["promedio_etapas"] = (reconstruido["suma_etapas"] / reconstruido["dias_disponibles"]).where(
        reconstruido["dias_con_franja"].eq(reconstruido["dias_disponibles"]))
    ref = ref[ref["tipo_dia"].eq("LABORAL") & ref["comuna"].isin(MAPA_SECTOR)]
    control = reconstruido.merge(ref[claves + ["subidas_promedio"]], on=claves,
                                how="outer", validate="one_to_one")
    control["sector"] = control["comuna"].map(MAPA_SECTOR)
    control["estado"] = np.select(
        [control["subidas_promedio"].isna(), control["promedio_etapas"].isna()],
        ["sin_referencia_subidas", "sin_franja_etapas_completa"], default="comparable")
    control["diferencia"] = control["promedio_etapas"] - control["subidas_promedio"]
    control["diferencia_pct"] = 100 * control["diferencia"] / control["subidas_promedio"].replace(0, np.nan)
    return control.sort_values(claves)


def fechas_anunciadas(periodo: str, miembros: list[str]) -> list[pd.Timestamp]:
    fechas = set()
    for miembro in miembros:
        fecha = re.search(r"20\d{2}-\d{2}-\d{2}", miembro)
        rango = re.search(r"(\d{1,2})al(\d{1,2})", miembro)
        if fecha:
            fechas.add(pd.Timestamp(fecha.group()))
        elif rango:
            inicio, fin = map(int, rango.groups())
            fechas.update(pd.date_range(f"{periodo}-{inicio:02}", f"{periodo}-{fin:02}"))
    return sorted(fechas)


def auditar_cobertura(df: pd.DataFrame, fuentes: dict) -> pd.DataFrame:
    filas = []
    for periodo in sorted(set(df["periodo"]) | set(fuentes)):
        esperadas = fuentes.get(periodo, [])
        for sector, comunas in SECTORES.items():
            grupo = df[df["periodo"].eq(periodo) & df["sector"].eq(sector)]
            presentes = set(grupo["fecha"])
            filas.append({
                "periodo": periodo, "sector": sector, "desde": grupo["fecha"].min(),
                "hasta": grupo["fecha"].max(), "n_fechas": len(presentes),
                "n_fechas_anunciadas": len(esperadas) if esperadas else None,
                "fechas_anunciadas_ausentes": ";".join(str(f.date()) for f in esperadas if f not in presentes),
                "fechas_fuera_de_lo_anunciado": ";".join(str(f.date()) for f in sorted(presentes - set(esperadas))) if esperadas else "",
                "n_comunas": grupo["comuna"].nunique(), "filas": len(grupo),
                "corte_presente_en_panel": bool(len(grupo)),
                "celdas_esperadas": len(esperadas) * len(comunas) * 48 if esperadas else None,
                "celdas_ausentes": len(esperadas) * len(comunas) * 48 - int(grupo["fecha"].isin(esperadas).sum()) if esperadas else None,
                "base_cobertura": "fechas_anunciadas_por_miembros_no_certificadas" if esperadas else "sin_fechas_fuente",
            })
    return pd.DataFrame(filas)


def main():
    df = pd.read_csv(ENTRADA, parse_dates=["fecha"])
    validar_panel(df)
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    DIAGNOSTICOS.mkdir(parents=True, exist_ok=True)
    inventario = []
    fuentes = {}
    for zp in sorted(ETAPAS_DIR.glob("*/*.zip")):
        with zipfile.ZipFile(zp) as z:
            miembros = miembros_csv(z)
            fuentes.setdefault(zp.parent.name, set()).update(fechas_anunciadas(zp.parent.name, miembros))
            for nombre in miembros:
                inventario.append({"periodo": zp.parent.name, "zip": str(zp.relative_to(ROOT)),
                                   "miembro": nombre, "bytes_miembro": z.getinfo(nombre).file_size,
                                   "formato": "csv.gz" if nombre.endswith(".gz") else "csv",
                                   "corte_presente_en_panel": bool(df["periodo"].eq(zp.parent.name).any())})
    pd.DataFrame(inventario).to_csv(RESULTADOS / "inventario_etapas.csv", index=False)
    cobertura = auditar_cobertura(df, {p: sorted(fs) for p, fs in fuentes.items()})
    cobertura.to_csv(RESULTADOS / "cobertura_panel_diario.csv", index=False)
    control = cotejar_subidas(df, pd.read_csv(REFERENCIA), fuentes)
    control.to_csv(DIAGNOSTICOS / "validacion_con_subidas.csv", index=False)
    resumen = []
    for (periodo, sector), grupo in control.groupby(["periodo", "sector"]):
        comun = grupo[grupo["estado"].eq("comparable")]
        denominador = comun["subidas_promedio"].sum()
        resumen.append({"periodo": periodo, "sector": sector, "celdas": len(grupo),
                        "celdas_comparables": len(comun),
                        "diferencia_abs_relativa_pct": float(100 * comun["diferencia"].abs().sum() / denominador) if denominador else None,
                        "sesgo_relativo_pct": float(100 * comun["diferencia"].sum() / denominador) if denominador else None})
    pd.DataFrame(resumen).to_csv(DIAGNOSTICOS / "validacion_con_subidas_resumen.csv", index=False)
    reporte = {
        "entradas_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [ENTRADA, REFERENCIA]},
        "filas_raw": len(df), "fechas_raw": int(df["fecha"].nunique()),
        "filas_lun_vie": int(df["dia_semana"].lt(5).sum()),
        "cortes_en_panel": sorted(df["periodo"].unique().tolist()),
        "cortes_fuente_sin_procesar": sorted({r["periodo"] for r in inventario} - set(df["periodo"])),
        "celdas_ausentes_no_rellenadas": int(cobertura.loc[cobertura["corte_presente_en_panel"], "celdas_ausentes"].sum()),
        "celdas_ausentes_incluyendo_cortes_no_procesados": int(cobertura["celdas_ausentes"].sum()),
        "base_cobertura": "Fechas anunciadas por los nombres de miembros ZIP; no certifican la cobertura real de los registros. Un día entero ausente no reduce el denominador.",
        "limite": "Cotejo descriptivo, no equivalencia certificada: BUS expandido de Etapas vs. Subidas. Denominador independiente basado en fechas anunciadas; ver resultados/auditoria/extraccion_historicos.json y resultados/diagnosticos/diagnostico_bus_zp.json para las fuentes re-leídas y variantes. No es una métrica predictiva.",
    }
    (RESULTADOS / "auditoria_panel_diario.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(reporte, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
