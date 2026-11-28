"""Diagnóstico 4.11 e inventario preliminar 4.12; sin retocar el experimento 4 bis."""
import json

import numpy as np
import pandas as pd

if __package__:
    from .comparacion_modelos import SALIDA, ROOT, CLAVES, evaluables, resumir
    from .base_reproducible import sha256
else:
    from comparacion_modelos import SALIDA, ROOT, CLAVES, evaluables, resumir
    from base_reproducible import sha256


def bandas_horarias(horas):
    # Definición descriptiva fijada, no aprendida de los residuos.
    return np.select([horas.ge("06:00") & horas.lt("09:00"),
                      horas.ge("16:00") & horas.lt("20:00")],
                     ["punta_manana_06_09", "punta_tarde_16_20"], default="resto")


def diagnosticar(pred, comunes):
    nominal = pred.copy()
    nominal["banda"] = bandas_horarias(nominal.media_hora)
    validas = evaluables(nominal).merge(comunes, on=CLAVES, validate="many_to_one")
    validas["residuo"] = validas.prediccion - validas.observado
    validas["error_absoluto"] = validas.residuo.abs()
    detalle = resumir(validas, nominal, ["periodo", "sector", "banda", "metodo"])
    sector = resumir(validas, nominal, ["sector", "metodo"])
    return validas, detalle, sector


def inventariar():
    """Solo metadatos y hash. No extrae archivos ni certifica la medida por nombre."""
    fuente = ROOT / "Datos/Fuentes/Subidas"
    filas = []
    for p in sorted(fuente.rglob("*")):
        if not p.is_file():
            continue
        candidato = p.suffix.lower() in {".zip", ".rar", ".xlsb"} or "subid" in p.name.lower()
        if not candidato:
            continue
        vigente = p.name in {"Subida_Paradero_Estacion_2024.11.xlsb", "Subida_Paradero_Estacion_2025_04_v2.xlsb",
                             "Subidas_Paradero_Estacion_2025.11.xlsx", "Subidas_Paradero_Estacion_2026.04_v3(1).xlsx"}
        filas.append(dict(archivo=str(p.relative_to(ROOT)), bytes=p.stat().st_size, sha256=sha256(p),
                          estado="fuente_del_panel_II" if vigente else "candidato_sin_certificar",
                          estructura_modo_unidad_cobertura="no_releidos",
                          publicacion_disponibilidad="no_certificada", integrado_en_IV=False))
    return pd.DataFrame(filas)


def main():
    pred = pd.read_csv(SALIDA / "predicciones_modelos.csv")
    comunes = pd.read_csv(SALIDA / "claves_comunes.csv")
    residuos, bandas, sectores = diagnosticar(pred, comunes)
    inventario = inventariar()
    diagnosticos = SALIDA / "diagnostico"
    diagnosticos.mkdir(parents=True, exist_ok=True)
    for nombre, frame in [("residuos.csv", residuos), ("metricas_por_banda.csv", bandas),
                          ("metricas_por_sector.csv", sectores), ("inventario_subidas.csv", inventario)]:
        frame.to_csv(diagnosticos / nombre, index=False)
    reporte = dict(estado_4_11="diagnostico_completado_sin_nuevo_ajuste",
                   estado_4_12="inventario_local_completado_compatibilidad_pendiente",
                   estado_4_13="bloqueado_por_compatibilidad_y_disponibilidad_no_certificadas",
                   motivos=["Con cuatro cortes, 2025-11 tiene solo un corte objetivo de entrenamiento: no hay validación temporal interna.",
                            "2026-04 permite una sola partición interna; su resultado ya fue examinado. No se optimiza repetidamente sobre él.",
                            "El filtro y los parámetros conservadores se evaluaron juntos: no atribuir causalmente su diferencia solo al filtro.",
                            "No se separan modelos por sector ni se añaden interacciones sin más historia y un corte independiente.",
                            "Inventario no equivale a estructura/unidad revisada ni integración. No se extrajeron ZIP/XLSX.",
                            "Etapas no entra como predictor: no hay fecha real de publicación certificada ni equivalencia de medida."],
                   siguiente="Auditar candidatos Subidas 2023 (estructura, modo, comunas, tipo_dia, unidad y revisiones); integrar solo en IV y reservar otro corte.")
    (diagnosticos / "decisiones.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=2), encoding="utf-8")
    print(sectores.to_string(index=False))
    print("Candidatos inventariados:", len(inventario), "| sin integración ni tuning adicional")


if __name__ == "__main__":
    main()
