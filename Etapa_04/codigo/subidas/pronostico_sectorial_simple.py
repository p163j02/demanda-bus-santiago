"""Baselines de II adaptados a laborales; antecedentes anteriores al propio corte."""
import numpy as np
import pandas as pd

if __package__:
    from .analisis_sectores import etiquetar
else:
    from analisis_sectores import etiquetar

METODOS = ["Media histórica", "Último observado"]


def pronosticar(perfil, corte):
    assert perfil.tipo_dia.eq("LABORAL").all()
    historia = perfil[(perfil.periodo < corte) & perfil.cobertura_completa]
    positivos = historia.loc[historia.promedio_por_comuna.gt(0), "promedio_por_comuna"]
    q1, q2 = positivos.quantile([1 / 3, 2 / 3]).tolist()
    filas = []
    for _, actual in perfil[perfil.periodo.eq(corte)].iterrows():
        anteriores = historia[(historia.sector == actual.sector) &
                              (historia.media_hora == actual.media_hora)].sort_values("periodo")
        for metodo in METODOS:
            valor = (anteriores.subidas_sector.mean() if metodo == METODOS[0]
                     else anteriores.subidas_sector.iloc[-1]) if len(anteriores) else np.nan
            real = (etiquetar(actual.promedio_por_comuna, actual.comunas_ausentes, q1, q2)
                    if pd.notna(q1) else "Sin umbrales")
            predicha = (etiquetar(valor / actual.n_comunas, 0, q1, q2)
                        if pd.notna(valor) and pd.notna(q1) else "Sin historial")
            filas.append(dict(periodo=corte, sector=actual.sector, tipo_dia=actual.tipo_dia,
                              media_hora=actual.media_hora, metodo=metodo,
                              observado=actual.subidas_sector if actual.cobertura_completa else np.nan,
                              prediccion=valor, etiqueta_real=real, etiqueta_predicha=predicha,
                              cobertura_completa=bool(actual.cobertura_completa),
                              n_antecedentes=len(anteriores),
                              ultimo_antecedente=anteriores.periodo.iloc[-1] if len(anteriores) else None,
                              q1=q1, q2=q2))
    return pd.DataFrame(filas)
