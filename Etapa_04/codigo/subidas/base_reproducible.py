"""Preparación laboral de Subidas, adaptada de III. Solo escribe en IV."""
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
import pandas as pd

if __package__:
    from .pronostico_sectorial_simple import METODOS, pronosticar
    from .analisis_sectores import CLASES, CLAVES, SECTORES, etiquetar
else:
    from pronostico_sectorial_simple import METODOS, pronosticar
    from analisis_sectores import CLASES, CLAVES, SECTORES, etiquetar

ROOT = Path(__file__).resolve().parents[3]
PERIODOS = ["2024-11", "2025-04", "2025-11", "2026-04"]
DIAS = ["DOMINGO", "LABORAL", "SABADO"]
CLAVES_COMUNA = ["periodo", "comuna", "tipo_dia", "media_hora"]
RESULTADOS = ROOT / "Etapa_04/resultados/modelos/subidas"
SALIDA = RESULTADOS / "preparacion"
PANEL_LABORAL = ROOT / "Etapa_04/datos/paneles/panel_subidas_laboral.csv"
FUENTES = [ROOT / "Etapa_02/resultados" / n for n in
           ["panel_demanda_bus_modelo.csv", "panel_demanda_bus.csv"]]


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cargar_base():
    panel, observado = [pd.read_csv(p) for p in FUENTES]
    assert not panel.isna().any().any(), "El panel contiene valores ausentes"
    for tabla in [panel, observado]:
        assert not tabla.duplicated(CLAVES_COMUNA).any(), "Claves comunales duplicadas"
        assert np.isfinite(tabla.subidas_promedio).all() and tabla.subidas_promedio.ge(0).all()
    assert panel.relleno_cero.isin([0, 1]).all(), "Marca de ausencia inválida"
    franjas = [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 30)]
    rejilla = pd.MultiIndex.from_product(
        [PERIODOS, sorted(panel.comuna.unique()), DIAS, franjas], names=CLAVES_COMUNA)
    assert panel.comuna.nunique() == 36 and "SIN_COMUNA" not in set(panel.comuna)
    assert pd.MultiIndex.from_frame(panel[CLAVES_COMUNA]).sort_values().equals(rejilla.sort_values())
    assert observado.periodo.isin(PERIODOS).all() and observado.tipo_dia.isin(DIAS).all()
    assert observado.media_hora.isin(franjas).all()
    # II excluyó comunas periféricas y SIN_COMUNA del modelado, no del observado.
    incluido = observado[observado.comuna.isin(panel.comuna)]
    assert pd.MultiIndex.from_frame(incluido[CLAVES_COMUNA]).isin(rejilla).all()
    cotejo = panel.merge(observado, on=CLAVES_COMUNA, how="left", validate="one_to_one",
                         suffixes=("", "_fuente"), indicator=True)
    assert cotejo.relleno_cero.eq(1).equals(cotejo._merge.eq("left_only")), "Ausencias mal marcadas"
    presentes = cotejo.relleno_cero.eq(0)
    np.testing.assert_allclose(cotejo.loc[presentes, "subidas_promedio"],
                               cotejo.loc[presentes, "subidas_promedio_fuente"], rtol=1e-9)
    assert cotejo.loc[~presentes, "subidas_promedio"].eq(0).all()
    mapa = {c: s for s, comunas in SECTORES.items() for c in comunas}
    assert len(mapa) == 16 and set(mapa) <= set(panel.comuna)
    # Filtrar antes de agregados, antecedentes y umbrales.
    sectorial = panel[panel.comuna.isin(mapa) & panel.tipo_dia.eq("LABORAL")].copy()
    sectorial["sector"] = sectorial.comuna.map(mapa)
    perfil = sectorial.groupby(CLAVES, as_index=False).agg(
        subidas_sector=("subidas_promedio", "sum"),
        promedio_por_comuna=("subidas_promedio", "mean"),
        comunas_ausentes=("relleno_cero", "sum"), n_comunas=("comuna", "size"))
    assert len(perfil) == 2 * 4 * 48
    assert perfil.n_comunas.eq(perfil.sector.map({s: len(cs) for s, cs in SECTORES.items()})).all()
    perfil["cobertura_completa"] = perfil.comunas_ausentes.eq(0)
    return panel, sectorial, perfil


def metricas_grupo(grupo):
    error = grupo.prediccion - grupo.observado
    total = grupo.observado.sum()
    altos = grupo.etiqueta_real.eq("Alto")
    return dict(n=len(grupo), n_cortes=grupo.periodo.nunique() if "periodo" in grupo else 0,
                MAE=float(error.abs().mean()),
                WAPE_pct=float(100 * error.abs().sum() / total) if total > 0 else np.nan,
                sesgo_pct=float(100 * error.sum() / total) if total > 0 else np.nan,
                acierto_etiqueta_pct=float(100 * grupo.etiqueta_real.eq(grupo.etiqueta_predicha).mean()),
                altos_reales=int(altos.sum()),
                altos_detectados=int((altos & grupo.etiqueta_predicha.eq("Alto")).sum()))


def cobertura_predicciones(pred, claves):
    filas = []
    for valores, grupo in pred.groupby(claves, sort=False):
        completa = grupo.cobertura_completa
        historial = grupo.n_antecedentes.gt(0)
        fila = dict(zip(claves, valores), n_total=len(grupo),
                    n_evaluadas=int((completa & historial).sum()),
                    n_incompletas=int((~completa).sum()),
                    n_sin_historial=int((completa & ~historial).sum()))
        assert fila["n_total"] == sum(fila[k] for k in ["n_evaluadas", "n_incompletas", "n_sin_historial"])
        for nombre in ["evaluadas", "incompletas", "sin_historial"]:
            fila[f"pct_{nombre}"] = 100 * fila[f"n_{nombre}"] / fila["n_total"]
        filas.append(fila)
    return pd.DataFrame(filas)


def perfil_para_interpretar(perfil):
    salida = perfil.copy()
    salida.loc[~salida.cobertura_completa, ["subidas_sector", "promedio_por_comuna"]] = np.nan
    claves_dia = ["periodo", "sector", "tipo_dia"]
    completa = salida.groupby(claves_dia).cobertura_completa.transform("all")
    total = salida.groupby(claves_dia).subidas_sector.transform("sum")
    salida["participacion_diaria_pct"] = (100 * salida.subidas_sector / total.where(total.gt(0))).where(completa)
    return salida


def comprobar_temporalidad(perfil, pred):
    columnas = ["prediccion", "q1", "q2", "n_antecedentes", "ultimo_antecedente"]
    for corte in PERIODOS:
        alterado = perfil.copy()
        futuro = alterado.periodo.ge(corte)
        alterado.loc[futuro, ["subidas_sector", "promedio_por_comuna"]] *= 10
        alterado.loc[futuro, "cobertura_completa"] = ~alterado.loc[futuro, "cobertura_completa"]
        pd.testing.assert_frame_equal(pronosticar(perfil, corte)[columnas],
                                      pronosticar(alterado, corte)[columnas])
    anteriores = pred.ultimo_antecedente.notna()
    assert pred.loc[anteriores, "ultimo_antecedente"].lt(pred.loc[anteriores, "periodo"]).all()


def main():
    panel, sectorial, perfil = cargar_base()
    pred = pd.concat([pronosticar(perfil, corte) for corte in PERIODOS], ignore_index=True)
    comprobar_temporalidad(perfil, pred)
    cobertura = cobertura_predicciones(pred[pred.metodo.eq(METODOS[0])], ["periodo", "sector"])
    reporte = dict(n_panel=len(panel), n_laborales_sectoriales=len(sectorial), n_perfil=len(perfil),
                   n_descartadas_tipo_dia=int((panel.comuna.isin(sectorial.comuna) &
                                               ~panel.tipo_dia.eq("LABORAL")).sum()),
                   ceros_relleno=int(sectorial.relleno_cero.sum()),
                   sectores=SECTORES, periodos=PERIODOS,
                   fuentes_sha256={str(p.relative_to(ROOT)): sha256(p) for p in FUENTES},
                   entorno=dict(python=sys.version.split()[0], pandas=pd.__version__, numpy=np.__version__),
                   alcance="Cotejo entre paneles auditados de II; libros no releídos. Rellenos no observados.")
    SALIDA.mkdir(parents=True, exist_ok=True)
    PANEL_LABORAL.parent.mkdir(parents=True, exist_ok=True)
    sectorial.to_csv(PANEL_LABORAL, index=False)
    for nombre, frame in [("perfil_sectorial.csv", perfil_para_interpretar(perfil)),
                          ("predicciones.csv", pred), ("cobertura.csv", cobertura)]:
        frame.to_csv(SALIDA / nombre, index=False)
    (SALIDA / "auditoria_panel.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=2), encoding="utf-8")
    print(cobertura.to_string(index=False))


if __name__ == "__main__":
    main()
