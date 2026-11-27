#!/usr/bin/env python3
"""Ejecuta el complemento diario (fases 0–5), no el modelado futuro de Subidas.

Usa el intérprete activo y no depende de rutas privadas.

--desde-panel audita y reutiliza el raw sin releer fuentes.
--integrar-historicos diagnostica un corte común e incorpora los cuatro
ZIP históricos completos, conservando los cortes actuales.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODIGO = ROOT / "Etapa_04/codigo"
FASES = [
    ("Fase 0", "fase_0_panel_diario.py"),
    ("Auditoría y cotejo", "validar_panel_diario.py"),
    ("Fase 1", "fase_1_filtro_lun_vie.py"),
    ("Fase 2", "fase_2_dummies_feriados.py"),
    ("Fase 3", "fase_3_demanda_mensual.py"),
    ("Fase 4", "fase_4_modelo_dummies.py"),
    ("Fase 5", "fase_5_visualizaciones.py"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    opciones = parser.add_mutually_exclusive_group()
    opciones.add_argument("--desde-panel", action="store_true", help="No releer ZIP; auditar y usar el panel raw existente.")
    opciones.add_argument("--integrar-historicos", action="store_true", help="Diagnóstico BUS/ZP y extracción completa 2022–2023 sin reemplazar cortes previos.")
    args = parser.parse_args()
    fases = FASES
    if args.integrar_historicos:
        fases = [("Diagnóstico BUS/ZP y expansión", "diagnostico_etapas_subidas.py"),
                 ("Integración histórica", "integrar_historicos.py"), *FASES[1:]]
    elif args.desde_panel:
        print("Se reutiliza el panel raw; no se releen ni certifican fuentes en esta corrida.", flush=True)
        fases = FASES[1:]
    for nombre, script in fases:
        print(f"\n{nombre}: {script}", flush=True)
        subprocess.run([sys.executable, str(CODIGO / script)], cwd=ROOT,
                       env={**os.environ, "MPLBACKEND": "Agg"}, check=True)
    print("✓ Pipeline finalizado. Revisar auditoría, cobertura y estados no estimables.")


if __name__ == "__main__":
    main()
