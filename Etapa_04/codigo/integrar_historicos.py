#!/usr/bin/env python3
"""Integra los cuatro ZIP históricos completos sin reemplazar cortes existentes.

Un solapamiento debe coincidir en claves y demanda; no se suma dos veces.
Errores de extracción o discrepancias detienen la fase antes de reemplazar el raw.
"""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import io
import json

import numpy as np
import pandas as pd

from fase_0_panel_diario import CLAVES, SALIDA, completar_panel, extraer_corte, panel_bus
from validar_panel_diario import RESULTADOS, validar_panel

HISTORICOS = ["2022-08", "2023-04", "2023-08", "2023-11"]


def integrar_panel(actual: pd.DataFrame, nuevos: pd.DataFrame) -> pd.DataFrame:
    validar_panel(actual)
    validar_panel(nuevos)
    comunes = set(actual["periodo"]) & set(nuevos["periodo"])
    for periodo in comunes:
        control = actual[actual["periodo"].eq(periodo)].merge(nuevos[nuevos["periodo"].eq(periodo)],
            on=CLAVES, how="outer", suffixes=("_actual", "_nuevo"), indicator=True, validate="one_to_one")
        if not control["_merge"].eq("both").all() or not np.allclose(
            control["subidas_actual"], control["subidas_nuevo"], rtol=1e-10, atol=1e-8):
            raise ValueError(f"El corte {periodo} ya existe y no coincide; no se reemplazará ni sumará.")
    incorporados = nuevos[~nuevos["periodo"].isin(actual["periodo"].unique())]
    panel = pd.concat([actual, incorporados], ignore_index=True).sort_values(
        ["periodo", "fecha", "sector", "comuna", "media_hora"])
    validar_panel(panel)
    return panel


def main():
    contenido = SALIDA.read_bytes()
    sha_antes = hashlib.sha256(contenido).hexdigest()
    actual = pd.read_csv(io.BytesIO(contenido), parse_dates=["fecha"])
    validar_panel(actual)
    frames, auditorias = [], {}
    # shortcut: filas dañadas no se reconstruyen, reemplazar el ZIP para certificar su población.
    with ProcessPoolExecutor(max_workers=len(HISTORICOS)) as pool:
        extracciones = pool.map(partial(extraer_corte, omitir_invalidas=True), HISTORICOS)
        for periodo, (resumen, auditoria) in zip(HISTORICOS, extracciones):
            bus = completar_panel(panel_bus(resumen))
            validar_panel(bus)
            frames.append(bus)
            auditorias[periodo] = auditoria
            print(f"✓ {periodo}: {len(bus):,} celdas BUS; {bus.fecha.nunique()} fechas reales; "
                  f"{auditoria['filas_desalineadas_excluidas']} filas desalineadas y "
                  f"{auditoria['errores_csv_excluidos']} errores CSV excluidos", flush=True)
    panel = integrar_panel(actual, pd.concat(frames, ignore_index=True))
    # La extracción no puede sobrescribir una edición concurrente del panel.
    if hashlib.sha256(SALIDA.read_bytes()).hexdigest() != sha_antes:
        raise ValueError("El raw cambió durante la extracción; no se reemplazará.")
    sin_cambios = len(panel) == len(actual)
    informe = RESULTADOS / "extraccion_historicos.json"
    if sin_cambios and informe.exists() and json.loads(informe.read_text()).get("sha256_raw_integrado") == sha_antes:
        print("✓ Sin datos nuevos: raw y auditoría de integración intactos.", flush=True)
        return
    temporal = SALIDA.with_suffix(".csv.tmp")
    sha_despues = sha_antes
    if not sin_cambios:
        panel.to_csv(temporal, index=False)
        sha_despues = hashlib.sha256(temporal.read_bytes()).hexdigest()
    reporte = {"sha256_raw_antes": sha_antes, "sha256_raw_integrado": sha_despues,
               "cortes_previos_preservados": sorted(actual["periodo"].unique().tolist()),
               "cortes_incorporados": sorted(set(panel["periodo"]) - set(actual["periodo"])),
               "filas_antes": len(actual), "filas_despues": len(panel), "fuentes": auditorias,
               "limite": "Relectura completa de los cuatro históricos, con exclusión explícita y contada de segmentos CSV malformados, filas desalineadas y claves no asignables, sin imputar fechas/franjas/factores. Totales de registros válidos observados; la población de las filas dañadas no es recuperable. No certifica los otros cortes preservados ni equivalencia con Subidas."}
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    reporte_tmp = RESULTADOS / "extraccion_historicos.json.tmp"
    reporte_tmp.write_text(json.dumps(reporte, ensure_ascii=False, indent=2) + "\n")
    if not sin_cambios:
        temporal.replace(SALIDA)
    reporte_tmp.replace(informe)
    print(f"✓ Panel integrado: {len(panel):,} celdas; {panel.fecha.nunique()} fechas; cortes previos intactos.", flush=True)


if __name__ == "__main__":
    main()
