import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
import pandas as pd

import fase_0_panel_diario as f0
import integrar_historicos as h
from diagnostico_etapas_subidas import construir_variantes, controlar_raw, cotejar_variantes


def resumen():
    return pd.DataFrame([
        {"fecha": pd.Timestamp(fecha), "comuna": "LAS CONDES", "media_hora": "07:00:00",
         "tipo_transporte": modo, "subidas": 4., "registros": n, "factores_invalidos": 0}
        for fecha in ["2023-04-17", "2023-04-18"] for modo, n in [("BUS", 2), ("ZP", 1)]])


def referencia():
    return pd.DataFrame([{"periodo": "2023-04", "tipo_dia": "LABORAL", "comuna": "LAS CONDES",
                          "media_hora": "07:00", "subidas_promedio": 8.}])


class TestIntegracionDiagnostico(unittest.TestCase):
    def test_cuatro_variantes_y_claves_comunes(self):
        datos = resumen()
        control, metricas = cotejar_variantes(construir_variantes(datos), referencia(), datos["fecha"].unique())
        control = control.set_index("variante")
        self.assertEqual(control.loc["BUS_registros", "promedio_etapas"], 2.)
        self.assertEqual(control.loc["BUS_expandido", "promedio_etapas"], 4.)
        self.assertEqual(control.loc["BUS_ZP_registros", "promedio_etapas"], 3.)
        self.assertEqual(control.loc["BUS_ZP_expandido", "promedio_etapas"], 8.)
        self.assertTrue(control["clave_comun"].all())
        mejor = metricas.set_index("variante").loc["BUS_ZP_expandido"]
        self.assertEqual(mejor["diferencia_abs_relativa_pct_comun"], 0.)

    def test_factor_zp_invalido_no_se_imputa_ni_omite(self):
        datos = resumen()
        datos.loc[1, ["subidas", "factores_invalidos"]] = [np.nan, 1]
        control, metricas = cotejar_variantes(construir_variantes(datos), referencia(), datos["fecha"].unique())
        self.assertTrue(np.isnan(control.set_index("variante").loc["BUS_ZP_expandido", "promedio_etapas"]))
        self.assertFalse(control["clave_comun"].any())
        self.assertTrue(metricas["celdas_comparables_comun"].eq(0).all())

    def test_dia_fuente_entero_ausente_no_reduce_denominador(self):
        datos = resumen()
        fechas = pd.to_datetime(["2023-04-17", "2023-04-18", "2023-04-19"])
        control, _ = cotejar_variantes(construir_variantes(datos), referencia(), fechas)
        self.assertTrue(control["promedio_etapas"].isna().all())
        self.assertTrue(control["dias_fuente_lun_vie"].eq(3).all())

    def test_relectura_audita_modos_y_factores(self):
        contenido = "|".join(f0.COLUMNAS) + ("\nBUS|2023-04-17 07:00:00|07:00|2|LAS CONDES\n"
            "ZP|2023-04-18 07:00:00|07:00||LAS CONDES\n"
            "METRO|2023-04-19 07:00:00|07:00|10|LAS CONDES\n")
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            datos, auditoria = f0.resumir_zip(ruta, ("BUS", "ZP"))
        self.assertTrue(auditoria["lectura_completa"])
        self.assertEqual(auditoria["miembros"][0]["filas_leidas"], 3)
        self.assertEqual(auditoria["fechas_reales"], ["2023-04-17", "2023-04-18", "2023-04-19"])
        self.assertEqual(auditoria["factores_invalidos_objetivo_por_modo"]["ZP"], 1)
        self.assertEqual(len(f0.panel_bus(datos)), 1)
        self.assertTrue(np.isnan(datos.set_index("tipo_transporte").loc["ZP", "subidas"]))
        json.dumps(auditoria)

    def test_estructura_no_interpreta_campos_desplazados(self):
        contenido = "|".join(f0.COLUMNAS) + "\nBUS|2023-11-07 07:00:00|07:00|2|LAS CONDES\nBUS|2413.0|-33.432716|266.0\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            with self.assertRaises(ValueError):
                f0.resumir_zip(ruta)
            datos, auditoria = f0.resumir_zip(ruta, omitir_invalidas=True)
            self.assertEqual(datos["registros"].sum(), 1)
            self.assertEqual(auditoria["filas_desalineadas_excluidas"], 1)
            self.assertEqual(auditoria["miembros"][0]["filas_leidas"], 2)
            self.assertEqual(datos["subidas"].sum(), 2)

    def test_cuarentena_comillas_no_pierde_fila_siguiente(self):
        valido = "BUS|2023-11-07 07:00:00|07:00|2|LAS CONDES\n"
        roto = 'BUS|"2023-11-07 07:00:00"x|07:00|2|LAS CONDES\n'
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", "|".join(f0.COLUMNAS) + "\n" + valido + roto + valido)
            with self.assertRaises(f0.csv.Error):
                f0.resumir_zip(ruta)
            datos, auditoria = f0.resumir_zip(ruta, omitir_invalidas=True)
            self.assertEqual(datos["registros"].sum(), 2)
            self.assertEqual(auditoria["errores_csv_excluidos"], 1)
            self.assertEqual(auditoria["lineas_csv_excluidas"], 1)
            self.assertEqual(auditoria["miembros"][0]["filas_leidas"], 3)

    def test_comilla_sin_cierre_expone_lineas_consumidas(self):
        valido = "BUS|2023-11-07 07:00:00|07:00|2|LAS CONDES\n"
        roto = 'BUS|"2023-11-07 07:00:00|07:00|2|LAS CONDES\n'
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", "|".join(f0.COLUMNAS) + "\n" + valido + roto + valido)
            datos, auditoria = f0.resumir_zip(ruta, omitir_invalidas=True)
            self.assertEqual(datos["registros"].sum(), 1)
            self.assertEqual(auditoria["errores_csv_excluidos"], 1)
            self.assertEqual(auditoria["lineas_csv_excluidas"], 2)

    def test_cuarentena_claves_invalidas_no_inventa_fecha_franja_factor(self):
        filas = "BUS||07:00|2|LAS CONDES\nBUS|2023-11-07 07:00:00|07:15|2|LAS CONDES\nBUS|2023-11-07 07:00:00|07:00|2|LAS CONDES\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", "|".join(f0.COLUMNAS) + "\n" + filas)
            datos, auditoria = f0.resumir_zip(ruta, omitir_invalidas=True)
            self.assertEqual(datos["registros"].sum(), 1)
            self.assertEqual(auditoria["registros_objetivo_clave_invalida_excluidos"],
                             {"fecha_no_asignable": 1, "franja_no_asignable": 1})
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", "|".join(f0.COLUMNAS) + "\n" + "BUS|2023-11-07 07:00:00|07:00||LAS CONDES\n")
            datos, _ = f0.resumir_zip(ruta, omitir_invalidas=True)
            with self.assertRaises(ValueError):
                f0.panel_bus(datos)

    def test_fecha_completa_reloj_truncado_no_se_imputa(self):
        contenido = "|".join(f0.COLUMNAS) + "\nBUS|2023-11-07 14:48:|14:30|2|LAS CONDES\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            datos, auditoria = f0.resumir_zip(ruta)
            self.assertEqual(datos["fecha"].iloc[0], pd.Timestamp("2023-11-07"))
            self.assertEqual(datos["media_hora"].iloc[0], "14:30:00")
            self.assertEqual(auditoria["marcas_tiempo_fuera_formato_completo"], 1)
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido.replace("2023-11-07", "2023-02-30"))
            with self.assertRaises(ValueError):
                f0.resumir_zip(ruta)

    def test_zip_rechaza_miembros_con_fechas_solapadas(self):
        contenido = "|".join(f0.COLUMNAS) + "\nBUS|2023-04-17 07:00:00|07:00|2|LAS CONDES\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas_a.csv", contenido)
                z.writestr("etapas_b.csv", contenido)
            with self.assertRaises(ValueError):
                f0.procesar_zip(ruta)

    def test_franja_ausente_no_se_descarta_silenciosamente(self):
        contenido = "|".join(f0.COLUMNAS) + "\nBUS|2023-04-17 07:00:00||2|LAS CONDES\n"
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "fuente.zip"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("etapas.csv", contenido)
            with self.assertRaises(ValueError):
                f0.procesar_zip(ruta)

    def test_integracion_idempotente_preserva_previos(self):
        nuevo = f0.completar_panel(f0.panel_bus(resumen()))
        previo = nuevo.assign(fecha=nuevo["fecha"] + pd.DateOffset(years=1))
        previo = f0.completar_panel(previo)
        integrado = h.integrar_panel(previo, nuevo)
        self.assertEqual(len(integrado), 4)
        repetido = h.integrar_panel(integrado, nuevo)
        pd.testing.assert_frame_equal(integrado.reset_index(drop=True), repetido.reset_index(drop=True))
        pd.testing.assert_frame_equal(previo.reset_index(drop=True),
            integrado[integrado["periodo"].eq("2024-04")].reset_index(drop=True))

    def test_integracion_rechaza_solapamiento_discrepante(self):
        actual = f0.completar_panel(f0.panel_bus(resumen()))
        with self.assertRaises(ValueError):
            h.integrar_panel(actual, actual.assign(subidas=99.))
        with self.assertRaises(ValueError):
            h.integrar_panel(actual, actual.iloc[:1])

    def test_main_incorpora_corte_y_luego_no_reescribe(self):
        nuevo = f0.completar_panel(f0.panel_bus(resumen()))
        previo = f0.completar_panel(nuevo.assign(fecha=nuevo.fecha + pd.DateOffset(years=1)))
        auditoria = {"filas_desalineadas_excluidas": 0, "errores_csv_excluidos": 0}
        with tempfile.TemporaryDirectory() as carpeta:
            salida = Path(carpeta) / "raw.csv"
            informe = Path(carpeta) / "extraccion_historicos.json"
            previo.to_csv(salida, index=False)
            sha_antes = hashlib.sha256(salida.read_bytes()).hexdigest()
            with patch.object(h, "SALIDA", salida), patch.object(h, "RESULTADOS", Path(carpeta)), \
                 patch.object(h, "HISTORICOS", ["2023-04"]), patch.object(h, "ProcessPoolExecutor") as pool:
                pool.return_value.__enter__.return_value.map.return_value = [(resumen(), auditoria)]
                h.main()
                estado = json.loads(informe.read_text())
                self.assertEqual(estado["sha256_raw_antes"], sha_antes)
                self.assertEqual(estado["sha256_raw_integrado"], hashlib.sha256(salida.read_bytes()).hexdigest())
                self.assertEqual(estado["cortes_incorporados"], ["2023-04"])
                self.assertEqual(estado["filas_despues"], 4)
                raw_antes, informe_antes = salida.read_bytes(), informe.read_bytes()
                mtime = salida.stat().st_mtime_ns
                h.main()
                self.assertEqual(salida.read_bytes(), raw_antes)
                self.assertEqual(salida.stat().st_mtime_ns, mtime)
                self.assertEqual(informe.read_bytes(), informe_antes)

    def test_main_sin_cambios_preserva_raw_y_procedencia(self):
        actual = f0.completar_panel(f0.panel_bus(resumen()))
        auditoria = {"filas_desalineadas_excluidas": 0, "errores_csv_excluidos": 0}
        for estado in ["vigente", "ausente", "desactualizado"]:
            with self.subTest(estado=estado), tempfile.TemporaryDirectory() as carpeta:
                salida = Path(carpeta) / "raw.csv"
                informe = Path(carpeta) / "extraccion_historicos.json"
                actual.to_csv(salida, index=False)
                antes, mtime = salida.read_bytes(), salida.stat().st_mtime_ns
                sha = hashlib.sha256(antes).hexdigest()
                if estado != "ausente":
                    informe.write_text(json.dumps({"sha256_raw_integrado": sha if estado == "vigente" else "otro", "procedencia": "original"}))
                informe_antes = informe.read_bytes() if informe.exists() else None
                with patch.object(h, "SALIDA", salida), patch.object(h, "RESULTADOS", Path(carpeta)), \
                     patch.object(h, "HISTORICOS", ["2023-04"]), patch.object(h, "ProcessPoolExecutor") as pool:
                    pool.return_value.__enter__.return_value.map.return_value = [(resumen(), auditoria)]
                    h.main()
                self.assertEqual(salida.read_bytes(), antes)
                self.assertEqual(salida.stat().st_mtime_ns, mtime)
                self.assertEqual(json.loads(informe.read_text())["sha256_raw_integrado"], sha)
                if estado == "vigente":
                    self.assertEqual(informe.read_bytes(), informe_antes)
                self.assertFalse(salida.with_suffix(".csv.tmp").exists())

    def test_edicion_durante_lectura_no_se_sobrescribe(self):
        actual = f0.completar_panel(f0.panel_bus(resumen()))
        auditoria = {"filas_desalineadas_excluidas": 0, "errores_csv_excluidos": 0}
        lector = pd.read_csv
        with tempfile.TemporaryDirectory() as carpeta:
            salida = Path(carpeta) / "raw.csv"
            actual.to_csv(salida, index=False)
            # Bytes exactos: en Windows to_csv() usa CRLF y write_text() lo duplicaría a CR CR LF.
            editado = actual.assign(subidas=99.).to_csv(index=False).encode("utf-8")
            def leer_y_editar(*args, **kwargs):
                datos = lector(*args, **kwargs)
                salida.write_bytes(editado)
                return datos
            with patch.object(h, "SALIDA", salida), patch.object(h, "RESULTADOS", Path(carpeta)), \
                 patch.object(h, "HISTORICOS", ["2023-04"]), patch.object(h.pd, "read_csv", side_effect=leer_y_editar), \
                 patch.object(h, "ProcessPoolExecutor") as pool:
                pool.return_value.__enter__.return_value.map.return_value = [(resumen(), auditoria)]
                with self.assertRaisesRegex(ValueError, "raw cambió"):
                    h.main()
            self.assertEqual(salida.read_bytes(), editado)

    def test_error_extraccion_preserva_raw(self):
        actual = f0.completar_panel(f0.panel_bus(resumen()))
        with tempfile.TemporaryDirectory() as carpeta:
            salida = Path(carpeta) / "raw.csv"
            actual.to_csv(salida, index=False)
            antes = salida.read_bytes()
            with patch.object(h, "SALIDA", salida), patch.object(h, "ProcessPoolExecutor") as pool:
                pool.return_value.__enter__.return_value.map.side_effect = ValueError("Fuente inválida")
                with self.assertRaises(ValueError):
                    h.main()
            self.assertEqual(salida.read_bytes(), antes)

    def test_control_raw_detecta_valores_y_claves_distintos(self):
        datos = f0.panel_bus(resumen())
        _, estado = controlar_raw(datos, datos.copy())
        self.assertTrue(estado["raw_coincide_con_relectura_bus"])
        _, estado = controlar_raw(datos, datos.assign(subidas=3.))
        self.assertFalse(estado["raw_coincide_con_relectura_bus"])
        _, estado = controlar_raw(datos, datos.iloc[:1])
        self.assertEqual(estado["celdas_solo_reconstruidas"], 1)
        self.assertFalse(estado["raw_coincide_con_relectura_bus"])


if __name__ == "__main__":
    unittest.main()
