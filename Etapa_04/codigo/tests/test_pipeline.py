import gzip
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
import pandas as pd

import fase_0_panel_diario as f0
from fase_2_dummies_feriados import agregar_dummies, feriados_chile
from fase_3_demanda_mensual import agregar_mensual, analizar_feriados
from validar_panel_diario import auditar_cobertura, cotejar_subidas, fechas_anunciadas, validar_panel
from fase_5_visualizaciones import construir_perfil_horario


def panel():
    df = pd.DataFrame({
        "fecha": pd.to_datetime(["2024-04-15", "2024-04-15", "2024-04-16"]),
        "periodo": "2024-04", "comuna": "LAS CONDES", "sector": "Oriente",
        "media_hora": ["07:00:00", "07:30:00", "07:00:00"], "subidas": [10., 20., 30.],
        "dia_semana": [0, 0, 1], "feriado_irrenunciable": [1, 1, 0],
        "feriado_renunciable": 0,
    })
    return df


class TestPipeline(unittest.TestCase):
    def test_zip_csv_y_gzip_por_bloques(self):
        contenido = ("|".join(f0.COLUMNAS) + "\n"
                     "BUS|2024-04-15 07:05:00|07:00:00|2.5|LAS CONDES\n"
                     "BUS|2024-04-15 07:10:00|07:00|1.5|LAS CONDES\n"
                     "METRO|2024-04-15 07:00:00|07:00:00|20|LAS CONDES\n"
                     "BUS|2024-04-15 07:00:00|07:00:00|20|SANTIAGO\n").encode()
        with tempfile.TemporaryDirectory() as carpeta:
            for nombre in ["etapas.csv", "etapas.csv.gz"]:
                ruta = Path(carpeta) / "fuente.zip"
                with zipfile.ZipFile(ruta, "w") as z:
                    z.writestr(nombre, gzip.compress(contenido) if nombre.endswith(".gz") else contenido)
                original = f0.leer_csv_desde_zip
                with patch.object(f0, "leer_csv_desde_zip", side_effect=lambda p, m, **kwargs: original(p, m, chunksize=1, **kwargs)):
                    resultado = f0.procesar_zip(ruta)
                self.assertEqual(len(resultado), 1)
                self.assertEqual(resultado["subidas"].iloc[0], 4.)

    def test_csv_historico_con_alias_y_bom(self):
        contenido = ('\ufeff"tipo_transporte";"tiempo_subida";"mh_subida";"f_exp_servicioperiodots";"comuna_subida"\n'
                     '"BUS";"2023-11-10 07:00:00";"07:00:00";"1.5";"NUNOA"\n')
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            resultado = f0.procesar_zip(ruta)
        self.assertEqual(resultado["comuna"].iloc[0], "ÑUÑOA")
        self.assertEqual(resultado["subidas"].iloc[0], 1.5)

    def test_factor_nulo_no_se_imputa(self):
        contenido = "|".join(f0.COLUMNAS) + "\nBUS|2024-04-15 07:00:00|07:00:00||LAS CONDES\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            with self.assertRaises(ValueError):
                f0.procesar_zip(ruta)

    def test_calendario_moviles_y_no_puentes_inventados(self):
        catalogo = {str(f["fecha"]): f["tipo"] for y in range(2022, 2027) for f in feriados_chile(y)}
        self.assertEqual(catalogo["2022-06-21"], "RE")
        self.assertEqual(catalogo["2026-06-21"], "RE")
        self.assertEqual(catalogo["2023-10-09"], "RE")
        self.assertEqual(catalogo["2023-10-27"], "RE")
        self.assertEqual(catalogo["2024-09-20"], "RE")
        self.assertEqual(catalogo["2024-09-19"], "IR")
        self.assertEqual(catalogo["2022-06-27"], "RE")
        self.assertNotIn("2025-05-02", catalogo)
        self.assertNotIn("2025-12-26", catalogo)
        self.assertNotIn("2023-10-12", catalogo)

    def test_dummies_y_fines_de_semana(self):
        df = pd.DataFrame({"fecha": pd.to_datetime(["2025-05-01", "2025-04-18", "2025-05-02"])})
        catalogo = pd.DataFrame(feriados_chile(2025))
        catalogo["fecha"] = pd.to_datetime(catalogo["fecha"])
        resultado = agregar_dummies(df, catalogo)
        self.assertEqual(resultado["feriado_irrenunciable"].tolist(), [1, 0, 0])
        self.assertEqual(resultado["feriado_renunciable"].tolist(), [0, 1, 0])
        with self.assertRaises(ValueError):
            agregar_dummies(pd.DataFrame({"fecha": pd.to_datetime(["2025-04-19"])}), catalogo)

    def test_mensual_cuenta_dias_no_franjas(self):
        resultado = agregar_mensual(panel()).iloc[0]
        self.assertEqual(resultado["n_dias"], 2)
        self.assertEqual(resultado["dias_feriado_ir"], 1)
        self.assertEqual(resultado["subidas_total"], 60.)
        self.assertEqual(resultado["subidas_promedio_dia"], 30.)
        self.assertEqual(resultado["dias_lun_vie_mes"], 22)
        self.assertTrue(np.isnan(resultado["subidas_mes_lun_vie"]))
        self.assertFalse(resultado["cobertura_mes_completa"])
        completo = panel().iloc[[0]].copy()
        fechas = pd.bdate_range("2024-04-01", "2024-04-30")
        completo = pd.concat([completo] * len(fechas), ignore_index=True)
        completo["fecha"] = fechas
        self.assertFalse(agregar_mensual(completo).iloc[0]["cobertura_mes_completa"])
        completo = pd.concat([completo.assign(media_hora=f"{h:02}:{m:02}:00")
                              for h in range(24) for m in [0, 30]], ignore_index=True)
        resultado = agregar_mensual(completo).iloc[0]
        self.assertTrue(resultado["cobertura_mes_completa"])
        self.assertEqual(resultado["subidas_mes_lun_vie"], 220. * 48)

    def test_feriado_ausente_no_efecto_cero(self):
        efecto = analizar_feriados(panel()).set_index("tipo_dia_etiqueta")
        self.assertEqual(efecto.loc["Feriado_IR", "n_dias"], 1)
        self.assertEqual(efecto.loc["Feriado_RE", "n_dias"], 0)
        self.assertTrue(np.isnan(efecto.loc["Feriado_RE", "variacion_pct"]))

    def test_auditoria_rechaza_duplicados_y_fechas(self):
        df = panel()
        validar_panel(df)
        with self.assertRaises(ValueError):
            validar_panel(pd.concat([df, df.iloc[[0]]]))
        df.loc[0, "dia_semana"] = 6
        with self.assertRaises(ValueError):
            validar_panel(df)

    def test_cobertura_detecta_dia_entero_ausente(self):
        df = panel()
        fuente = fechas_anunciadas("2024-04", ["2024-04-15.etapas.csv.gz", "2024-04-16.etapas.csv.gz"])
        completo = auditar_cobertura(df, {"2024-04": fuente})
        truncado = auditar_cobertura(df[df["fecha"].eq(pd.Timestamp("2024-04-15"))], {"2024-04": fuente})
        oriente = truncado[truncado["sector"].eq("Oriente")].iloc[0]
        self.assertEqual(oriente["n_fechas_anunciadas"], 2)
        self.assertEqual(oriente["fechas_anunciadas_ausentes"], "2024-04-16")
        self.assertEqual(oriente["celdas_esperadas"], completo[completo["sector"].eq("Oriente")]["celdas_esperadas"].iloc[0])
        self.assertEqual(len(fechas_anunciadas("2023-11", ["etapas_112023_6al12.csv"])), 7)

    def test_perfil_no_mezcla_denominadores_ni_comprime_huecos(self):
        filas = [{"fecha": fecha, "sector": "Oriente", "comuna": comuna,
                  "media_hora": hora, "subidas": 1., "es_feriado": 0}
                 for fecha in pd.to_datetime(["2024-04-15", "2024-04-16"])
                 for comuna in f0.SECTORES["Oriente"] for hora in ["07:00:00", "07:30:00"]]
        df = pd.DataFrame(filas).iloc[:-1]
        perfil = construir_perfil_horario(df).set_index("media_hora")
        self.assertEqual(len(perfil), 48)
        self.assertEqual(perfil.loc["07:00:00", "subidas_promedio"], 6.)
        self.assertTrue(np.isnan(perfil.loc["07:30:00", "subidas_promedio"]))
        self.assertEqual(perfil.loc["07:30:00", "n_dias_completos"], 1)
        self.assertEqual(perfil.index[14], "07:00:00")

    def test_error_fuente_conserva_panel_previo(self):
        with tempfile.TemporaryDirectory() as carpeta:
            fuente = Path(carpeta) / "fuentes/2024-04/fuente.zip"
            fuente.parent.mkdir(parents=True)
            with zipfile.ZipFile(fuente, "w") as z:
                z.writestr("etapas.csv", "cabecera_invalida\n")
            salida = Path(carpeta) / "panel.csv"
            salida.write_text("panel_previo\n")
            with patch.object(f0, "ETAPAS_DIR", fuente.parent.parent), patch.object(f0, "SALIDA", salida):
                with self.assertRaises(ValueError):
                    f0.main()
            self.assertEqual(salida.read_text(), "panel_previo\n")

    def test_cotejo_dia_entero_ausente_con_fuente_independiente(self):
        ref = pd.DataFrame({"periodo": ["2024-04"], "comuna": ["LAS CONDES"], "tipo_dia": ["LABORAL"],
                            "media_hora": ["07:00"], "subidas_promedio": [20.]})
        fuente = {"2024-04": set(pd.to_datetime(["2024-04-15", "2024-04-16", "2024-04-17"]))}
        resultado = cotejar_subidas(panel(), ref, fuente).set_index("media_hora")
        self.assertEqual(resultado.loc["07:00", "dias_disponibles"], 3)
        self.assertTrue(np.isnan(resultado.loc["07:00", "promedio_etapas"]))

    def test_cotejo_no_inventa_cero_ausente(self):
        ref = pd.DataFrame({"periodo": "2024-04", "comuna": "LAS CONDES", "tipo_dia": "LABORAL",
                            "media_hora": ["07:00", "07:30"], "subidas_promedio": [20., 10.]})
        resultado = cotejar_subidas(panel(), ref).set_index("media_hora")
        self.assertEqual(resultado.loc["07:00", "diferencia"], 0.)
        self.assertTrue(np.isnan(resultado.loc["07:30", "promedio_etapas"]))
        self.assertEqual(resultado.loc["07:30", "estado"], "sin_franja_etapas_completa")


if __name__ == "__main__":
    unittest.main()
