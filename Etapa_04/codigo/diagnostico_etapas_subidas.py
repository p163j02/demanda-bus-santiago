#!/usr/bin/env python3
"""Diagnóstico completo de un corte común: BUS/BUS+ZP, registros/expansión.

No cambia la medida BUS del panel ni certifica equivalencia entre fuentes.
Las cuatro variantes se evalúan también sobre la misma intersección de claves.
"""
import argparse
import json

import numpy as np
import pandas as pd

from fase_0_panel_diario import CLAVES, MAPA_SECTOR, SALIDA, completar_panel, extraer_corte, panel_bus
from validar_panel_diario import DIAGNOSTICOS as RESULTADOS, REFERENCIA, validar_panel


def construir_variantes(resumen: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for nombre, modos in [("BUS", ["BUS"]), ("BUS_ZP", ["BUS", "ZP"])]:
        grupo = resumen[resumen["tipo_transporte"].isin(modos)].groupby(CLAVES, as_index=False)[
            ["registros", "subidas", "factores_invalidos"]].sum()
        grupo["subidas"] = grupo["subidas"].where(grupo["factores_invalidos"].eq(0))
        for medida, columna in [("registros", "registros"), ("expandido", "subidas")]:
            filas.append(grupo[CLAVES].assign(variante=f"{nombre}_{medida}", valor=grupo[columna]))
    return pd.concat(filas, ignore_index=True)


def cotejar_variantes(variantes: pd.DataFrame, ref: pd.DataFrame, fechas_fuente: list) -> tuple[pd.DataFrame, pd.DataFrame]:
    fechas = pd.DatetimeIndex(fechas_fuente).normalize().unique()
    fechas = fechas[fechas.dayofweek < 5]
    if not len(fechas):
        raise ValueError("Sin fechas lun-vie para el diagnóstico.")
    periodo = fechas[0].strftime("%Y-%m")
    ref = ref[ref["periodo"].eq(periodo) & ref["tipo_dia"].eq("LABORAL") & ref["comuna"].isin(MAPA_SECTOR)]
    if ref.empty:
        raise ValueError(f"Sin referencia laboral Subidas para {periodo}.")
    claves = ["comuna", "media_hora"]
    lv = variantes[variantes["fecha"].isin(fechas)].copy()
    lv["media_hora"] = lv["media_hora"].str[:5]
    detalles = []
    for variante in sorted(variantes["variante"].unique()):
        grupo = lv[lv["variante"].eq(variante)].groupby(claves, as_index=False).agg(
            suma=("valor", "sum"), dias_con_franja=("fecha", "nunique"), valores_validos=("valor", "count"))
        grupo["promedio_etapas"] = (grupo["suma"] / len(fechas)).where(
            grupo["dias_con_franja"].eq(len(fechas)) & grupo["valores_validos"].eq(len(fechas)))
        detalle = grupo.merge(ref[claves + ["subidas_promedio"]], on=claves, how="outer", validate="one_to_one")
        detalle["variante"] = variante
        detalles.append(detalle)
    control = pd.concat(detalles, ignore_index=True)
    control["periodo"] = periodo
    control["sector"] = control["comuna"].map(MAPA_SECTOR)
    control["dias_fuente_lun_vie"] = len(fechas)
    control["estado"] = np.select(
        [control["subidas_promedio"].isna(), control["promedio_etapas"].isna()],
        ["sin_referencia_subidas", "sin_franja_etapas_completa_o_factor_valido"], default="comparable")
    control["clave_comun"] = control["estado"].eq("comparable").groupby(
        [control[c] for c in claves]).transform("all")
    control["diferencia"] = control["promedio_etapas"] - control["subidas_promedio"]
    filas = []
    for (sector, variante), grupo in control.groupby(["sector", "variante"]):
        fila = {"periodo": periodo, "sector": sector, "variante": variante, "celdas": len(grupo)}
        for sufijo, comun in [("", grupo[grupo["estado"].eq("comparable")]),
                              ("_comun", grupo[grupo["clave_comun"]])]:
            denominador = comun["subidas_promedio"].sum()
            fila[f"celdas_comparables{sufijo}"] = len(comun)
            fila[f"diferencia_abs_relativa_pct{sufijo}"] = float(100 * comun["diferencia"].abs().sum() / denominador) if denominador else np.nan
            fila[f"sesgo_relativo_pct{sufijo}"] = float(100 * comun["diferencia"].sum() / denominador) if denominador else np.nan
        filas.append(fila)
    return control.sort_values(["variante", *claves]), pd.DataFrame(filas)


def controlar_raw(reconstruido: pd.DataFrame, actual: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    control = reconstruido[CLAVES + ["subidas"]].merge(actual[CLAVES + ["subidas"]], on=CLAVES,
        how="outer", suffixes=("_reconstruido", "_raw"), indicator=True, validate="one_to_one")
    control["diferencia"] = control["subidas_reconstruido"] - control["subidas_raw"]
    comun = control[control["_merge"].eq("both")]
    denominador = comun["subidas_raw"].sum()
    iguales = control["_merge"].eq("both").all() and np.allclose(
        control["subidas_reconstruido"], control["subidas_raw"], rtol=1e-10, atol=1e-8)
    reporte = {"raw_coincide_con_relectura_bus": bool(iguales), "celdas_comunes": len(comun),
               "celdas_solo_reconstruidas": int(control["_merge"].eq("left_only").sum()),
               "celdas_solo_raw": int(control["_merge"].eq("right_only").sum()),
               "max_diferencia_absoluta": float(comun["diferencia"].abs().max()) if len(comun) else None,
               "diferencia_abs_relativa_pct": float(100 * comun["diferencia"].abs().sum() / denominador) if denominador else None}
    return control, reporte


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--periodo", default="2026-04", help="Corte con referencia en el panel observado de etapa II.")
    args = parser.parse_args()
    ref = pd.read_csv(REFERENCIA)
    if not ref["periodo"].eq(args.periodo).any():
        raise ValueError(f"Sin referencia Subidas para {args.periodo}")
    actual = pd.read_csv(SALIDA, parse_dates=["fecha"])
    validar_panel(actual)
    if not actual["periodo"].eq(args.periodo).any():
        raise ValueError(f"Sin corte raw para controlar {args.periodo}")
    resumen, auditoria = extraer_corte(args.periodo, ("BUS", "ZP"))
    reconstruido = completar_panel(panel_bus(resumen))
    validar_panel(reconstruido)
    control_raw, estado_raw = controlar_raw(reconstruido, actual[actual["periodo"].eq(args.periodo)])
    control, comparacion = cotejar_variantes(construir_variantes(resumen), ref, auditoria["fechas_reales"])
    auditoria.update(estado_raw)
    auditoria["periodo"] = args.periodo
    auditoria["factor"] = "fExpansionServicioPeriodoTS"
    auditoria["limite"] = ("No cambia la medida BUS. Conteos son registros, no pasajeros únicos. "
        "Factores inválidos anulan la variante expandida afectada, no se imputan. "
        "Diferencia descriptiva entre fuentes, no error de pronóstico ni equivalencia certificada. "
        "Las fechas de la semana Subidas no están certificadas por su panel de promedios.")
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    resumen.assign(periodo=args.periodo, sector=resumen["comuna"].map(MAPA_SECTOR)).to_csv(
        RESULTADOS / "diagnostico_bus_zp_diario.csv", index=False)
    control_raw.to_csv(RESULTADOS / "diagnostico_control_raw.csv", index=False)
    control.to_csv(RESULTADOS / "diagnostico_bus_zp_celdas.csv", index=False)
    comparacion.to_csv(RESULTADOS / "diagnostico_bus_zp_resumen.csv", index=False)
    (RESULTADOS / "diagnostico_bus_zp.json").write_text(json.dumps(auditoria, ensure_ascii=False, indent=2) + "\n")
    print(comparacion.to_string(index=False), flush=True)
    print(json.dumps(estado_raw, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
