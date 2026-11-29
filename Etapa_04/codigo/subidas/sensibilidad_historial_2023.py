"""Sensibilidad: el modelado laboral de IV con el historial ampliado de Subidas 2023.

Reutiliza SIN cambios `construir_tabla`, `predecir_ml` y los parámetros fijos de
`comparacion_modelos.py` (Ridge alpha=10 con escalado, GB de 200 iteraciones). Solo agrega
al perfil laboral los cortes 2023-04, 2023-08 y 2023-11 y evalúa sobre las MISMAS claves
comunes que IV publicó (`claves_comunes.csv`). Escribe en `resultados/modelos/subidas/sensibilidad_2023/` y, si el resultado es
concluyente, registra el modelo final en `seleccion.json` (`aplicar_modelo_final`).

Los libros de 2023 solo traen promedio LABORAL y no tienen columna de modo. Filtro BUS
(provisional, documentado en Etapa_03/revision_datos_2023.md): filas con paradero de bus
o con servicio Sonda que empieza por T/F/B, excluyendo líneas de Metro (L*) y Metrotren.
Una comuna sin ningún valor en una franja queda AUSENTE (relleno 0, marcada), igual que
en el panel 2024-2026: esa franja sectorial queda incompleta.

Uso (los ZIP de 2023 están en Datos/, ignorado por git):
    python -B Etapa_04/codigo/subidas/sensibilidad_historial_2023.py --subidas-dir <carpeta con los ZIP>
"""
import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import comparacion_modelos as cm
    from .base_reproducible import ROOT, CLAVES, SECTORES, cargar_base, sha256
else:
    import comparacion_modelos as cm
    from base_reproducible import ROOT, CLAVES, SECTORES, cargar_base, sha256

ZIPS_2023 = {
    "2023-04": "Tablas de Subidas y Bajadas_abr2023.zip",
    "2023-08": "Tablas de subidas y bajadas ago23.zip",
    "2023-11": "Tablas de subidas y bajadas nov23.zip",
}
CANON = {"NUNOA": "ÑUÑOA", "SAN JOAQUIN": "SAN JOAQUÍN", "SAN RAMON": "SAN RAMÓN"}
MAPA = {c: s for s, cs in SECTORES.items() for c in cs}
FRANJAS = [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 30)]
SALIDA = cm.RESULTADOS / "sensibilidad_2023"
PERIODOS_IV = ["2024-11", "2025-04", "2025-11", "2026-04"]


def leer_2023(ruta_zip, periodo):
    """Perfil sectorial laboral de un libro 2023, con las columnas del perfil de IV."""
    with zipfile.ZipFile(ruta_zip) as z:
        miembro = next(n for n in z.namelist() if "Matriz_sub" in n and n.endswith(".xlsb"))
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "sub.xlsb"
            ruta.write_bytes(z.read(miembro))
            d = pd.read_excel(ruta, sheet_name="subidas_prom_laboral", engine="pyxlsb", header=1)
    servicio = d["servicio Sonda"].astype("string")
    es_bus = (d.paradero.notna() | servicio.str.match(r"^[TFB]", na=False)) & \
        ~servicio.str.match(r"^(L\d|METROTREN)", na=False)
    d = d[es_bus].copy()
    d["comuna"] = d.Comuna.astype("string").str.strip().str.upper().replace(CANON)
    d = d[d.comuna.isin(MAPA)]
    horas = [c for c in d.columns if isinstance(c, str) and c.count(":") == 2]
    assert len(horas) == 48, horas
    largo = d.melt(id_vars="comuna", value_vars=horas, var_name="h", value_name="v")
    largo["media_hora"] = largo.h.map(lambda h: f"{int(h.split(':')[0]):02d}:{h.split(':')[1]}")
    largo["v"] = pd.to_numeric(largo.v, errors="coerce")
    assert largo.v.dropna().ge(0).all() and np.isfinite(largo.v.dropna()).all()
    agg = largo.groupby(["comuna", "media_hora"]).v.agg(lambda s: s.sum() if s.notna().any() else np.nan)
    rejilla = pd.MultiIndex.from_product([sorted(MAPA), FRANJAS], names=["comuna", "media_hora"])
    com = agg.reindex(rejilla).reset_index(name="v")
    com["relleno_cero"] = com.v.isna().astype(int)
    com["subidas_promedio"] = com.v.fillna(0.0)
    com["sector"] = com.comuna.map(MAPA)
    perfil = com.groupby(["sector", "media_hora"], as_index=False).agg(
        subidas_sector=("subidas_promedio", "sum"), promedio_por_comuna=("subidas_promedio", "mean"),
        comunas_ausentes=("relleno_cero", "sum"), n_comunas=("comuna", "size"))
    perfil.insert(0, "periodo", periodo)
    perfil.insert(2, "tipo_dia", "LABORAL")
    perfil["cobertura_completa"] = perfil.comunas_ausentes.eq(0)
    return perfil[["periodo", "sector", "tipo_dia", "media_hora", "subidas_sector",
                   "promedio_por_comuna", "comunas_ausentes", "n_comunas", "cobertura_completa"]], int(es_bus.sum())


def correr(perfil, periodos, claves):
    """Mismo código de IV; solo cambia la lista de cortes del perfil."""
    original = cm.PERIODOS
    try:
        cm.PERIODOS = periodos
        tabla = cm.construir_tabla(perfil)
    finally:
        cm.PERIODOS = original
    pred, ajustes = cm.predecir_ml(tabla)
    comun = cm.evaluables(pred).merge(claves, on=CLAVES, validate="many_to_one")
    return comun, ajustes


def wape(g):
    return 100 * (g.prediccion - g.observado).abs().sum() / g.observado.sum()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subidas-dir", type=Path, default=ROOT / "Datos/Fuentes/Subidas")
    args = ap.parse_args()
    claves = pd.read_csv(cm.RESULTADOS / "claves_comunes.csv")
    publicado = pd.read_csv(cm.RESULTADOS / "metricas_conjuntas_comunes.csv").set_index("metodo").WAPE_pct
    _, _, perfil_iv = cargar_base()
    leidos = [leer_2023(args.subidas_dir / z, p) for p, z in ZIPS_2023.items()]
    perfil_amp = pd.concat([l[0] for l in leidos] + [perfil_iv], ignore_index=True)

    orig, aj_orig = correr(perfil_iv, PERIODOS_IV, claves)
    amp, aj_amp = correr(perfil_amp, list(ZIPS_2023) + PERIODOS_IV, claves)
    # Control: el historial original reproduce exactamente el resultado publicado de IV.
    for m, g in orig.groupby("metodo"):
        np.testing.assert_allclose(wape(g), publicado[m], rtol=1e-9, err_msg=m)
    assert len(orig) == len(amp) == 4 * len(claves)
    pd.testing.assert_frame_equal(orig[CLAVES + ["observado"]].drop_duplicates().reset_index(drop=True),
                                  amp[CLAVES + ["observado"]].drop_duplicates().reset_index(drop=True))

    res = pd.concat([orig.assign(historial="IV original (2024-11 →)"),
                     amp.assign(historial="IV + 2023 (2023-04 →)")], ignore_index=True)
    res["serie"] = res.historial + " | " + res.metodo
    ancho = res.pivot_table(index=CLAVES, columns="serie", values="prediccion")
    obs = res.drop_duplicates(CLAVES).set_index(CLAVES).observado.reindex(ancho.index).to_numpy()
    ref = "IV original (2024-11 →) | Último observado"  # elección vigente de IV
    rng = np.random.default_rng(42)
    grupos = [np.flatnonzero(ancho.index.get_level_values("periodo") == p) for p in cm.PRUEBAS]
    idx = np.stack([np.concatenate([rng.choice(g, len(g)) for g in grupos]) for _ in range(2000)])
    o = obs[idx]
    W = {c: 100 * np.abs(ancho[c].to_numpy()[idx] - o).sum(1) / o.sum(1) for c in ancho}
    filas = []
    for serie, g in res.groupby("serie"):
        h, m = serie.split(" | ")
        d = W[serie] - W[ref]
        n_ent = [a["n_entreno"] for a in (aj_amp if h.startswith("IV +") else aj_orig)
                 if a["metodo"] == m] or [None]
        filas.append(dict(historial=h, metodo=m, n=len(g), WAPE_pct=wape(g),
                          **{f"WAPE_{p}": wape(g[g.periodo.eq(p)]) for p in cm.PRUEBAS},
                          sesgo_pct=100 * (g.prediccion - g.observado).sum() / g.observado.sum(),
                          dif_vs_ultimo_obs_pp=float(np.mean(d)),
                          dif_IC95_inf=float(np.percentile(d, 2.5)), dif_IC95_sup=float(np.percentile(d, 97.5)),
                          n_entreno_abril=n_ent[-1]))
    tabla = pd.DataFrame(filas).sort_values("WAPE_pct")
    cobertura = pd.concat([l[0] for l in leidos]).groupby(["periodo", "sector"]).cobertura_completa.sum()

    SALIDA.mkdir(parents=True, exist_ok=True)
    res.to_csv(SALIDA / "predicciones.csv", index=False)
    tabla.to_csv(SALIDA / "comparacion_historial.csv", index=False)
    resumen = dict(
        pregunta="¿Cambia la elección de IV si se agrega el historial laboral de Subidas 2023?",
        claves_evaluadas=len(claves), pruebas=cm.PRUEBAS,
        referencia=ref, reproduce_iv_publicado=True,
        filas_bus_2023=dict(zip(ZIPS_2023, [l[1] for l in leidos])),
        franjas_completas_2023=cobertura.astype(int).unstack().to_dict(),
        ranking=tabla.round(4).to_dict("records"),
        fuentes_sha256={z: sha256(args.subidas_dir / z) for z in ZIPS_2023.values()},
        parametros=dict(ridge_alpha=cm.RIDGE_ALPHA, gb=cm.GB_PARAMS, variables=cm.FEATURES),
        limites=["Filtro BUS 2023 por código de servicio; los libros no traen columna de modo.",
                 "Cobertura 2023 menor en Sur (40–42 de 48 franjas completas).",
                 "La elección final se registra en seleccion.json (bloque modelo_final)."])
    (SALIDA / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    # Registrar la elección final en seleccion.json, sin tocar el ganador numérico de IV.
    ruta_sel = cm.RESULTADOS / "seleccion.json"
    seleccion = cm.aplicar_modelo_final(json.loads(ruta_sel.read_text(encoding="utf-8")))
    ruta_sel.write_text(json.dumps(seleccion, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    pd.set_option("display.width", 220)
    print(tabla.round(3).to_string(index=False))
    print("Elección final:", seleccion["eleccion_academica"], "| ganador numérico IV:", seleccion["ganador_numerico"])


if __name__ == "__main__":
    main()
