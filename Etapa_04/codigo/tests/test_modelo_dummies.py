import unittest

import numpy as np
import pandas as pd

import fase_4_modelo_dummies as m


class TestModeloDummies(unittest.TestCase):
    def _df(self, rows):
        df = pd.DataFrame(rows)
        df["fecha"] = pd.to_datetime(df["fecha"])
        return df

    def test_sin_feriados(self):
        df = self._df([
            {"fecha": "2026-01-01", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 120},
            {"fecha": "2026-01-03", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 110},
        ])
        res = m.ajustar_modelo_dummies(df)
        self.assertAlmostEqual(res["coefs"]["intercepto"], 110.0, places=6)
        self.assertTrue(np.isnan(res["coefs"]["feriado_irrenunciable"]))
        self.assertTrue(np.isnan(res["coefs"]["feriado_renunciable"]))
        self.assertEqual(res["estados"]["feriado_irrenunciable"], "categoria_no_observada")
        self.assertEqual(res["estados"]["feriado_renunciable"], "categoria_no_observada")

    def test_dummy_ausente(self):
        df = self._df([
            {"fecha": "2026-01-01", "periodo": "2026-01", "sector": "Oriente", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Oriente", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-03", "periodo": "2026-01", "sector": "Oriente", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 80},
        ])
        res = m.ajustar_modelo_dummies(df)
        self.assertFalse(np.isnan(res["coefs"]["feriado_irrenunciable"]))
        self.assertTrue(np.isnan(res["coefs"]["feriado_renunciable"]))
        self.assertEqual(res["estados"]["feriado_renunciable"], "categoria_no_observada")

    def test_efecto_identificado(self):
        df = self._df([
            {"fecha": "2026-01-01", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-03", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 80},
            {"fecha": "2026-01-04", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 80},
            {"fecha": "2026-01-05", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 1, "subidas_dia": 90},
            {"fecha": "2026-01-06", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 1, "subidas_dia": 90},
        ])
        res = m.ajustar_modelo_dummies(df)
        self.assertAlmostEqual(res["coefs"]["intercepto"], 100.0, places=6)
        self.assertAlmostEqual(res["coefs"]["feriado_irrenunciable"], -20.0, places=6)
        self.assertAlmostEqual(res["coefs"]["feriado_renunciable"], -10.0, places=6)

    def test_ausencia_base_normal(self):
        df = self._df([
            {"fecha": "2026-01-01", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 80},
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 85},
            {"fecha": "2026-01-03", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 1, "subidas_dia": 70},
        ])
        res = m.ajustar_modelo_dummies(df)
        self.assertEqual(res["estado_global"], "sin_dias_normales")
        self.assertTrue(np.isnan(res["coefs"]["feriado_irrenunciable"]))
        self.assertTrue(np.isnan(res["coefs"]["feriado_renunciable"]))
        self.assertEqual(res["estados"]["feriado_irrenunciable"], "sin_dias_normales")
        self.assertTrue(np.isnan(res["coefs"]["intercepto"]))
        self.assertTrue(np.isnan(m._predict_row(res, 0, 0)))

    def test_no_fuga_temporal_en_tres_modelos(self):
        base_rows = [
            {"fecha": "2026-01-01", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 80},
            {"fecha": "2026-02-01", "periodo": "2026-02", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 102},
            {"fecha": "2026-02-02", "periodo": "2026-02", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas_dia": 79},
            {"fecha": "2026-03-01", "periodo": "2026-03", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 1000},
        ]
        df1 = self._df(base_rows)
        pred1, _ = m.validacion_temporal_expanding(df1)

        rows2 = [r.copy() for r in base_rows]
        rows2[-1]["subidas_dia"] = 999999
        rows2[2]["subidas_dia"] = 888888
        rows2[3]["subidas_dia"] = 777777
        df2 = self._df(rows2)
        pred2, _ = m.validacion_temporal_expanding(df2)

        feb1 = pred1[(pred1["periodo"] == "2026-02") & (pred1["sector"] == "Sur")].sort_values("fecha")
        feb2 = pred2[(pred2["periodo"] == "2026-02") & (pred2["sector"] == "Sur")].sort_values("fecha")

        for col in ["pred_dummy", "pred_media_historica", "pred_ultimo_corte"]:
            np.testing.assert_allclose(
                feb1[col].to_numpy(dtype=float),
                feb2[col].to_numpy(dtype=float),
                equal_nan=True,
            )
        self.assertTrue((feb1["periodo_train_hasta"] == "2026-01").all())

    def test_categoria_nueva_en_test_exige_claves_comunes(self):
        df = self._df([
            {"fecha": "2026-01-02", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-02-02", "periodo": "2026-02", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 1, "subidas_dia": 80},
        ])
        pred, valid = m.validacion_temporal_expanding(df)

        fila = pred[pred["periodo"].eq("2026-02")].iloc[0]
        self.assertTrue(np.isnan(fila["pred_dummy"]))
        self.assertEqual(fila["pred_media_historica"], 100.0)
        self.assertEqual(fila["pred_ultimo_corte"], 100.0)
        self.assertFalse(bool(fila["clave_comun"]))

        v = valid[valid["periodo"].eq("2026-02")].iloc[0]
        self.assertEqual(v["cobertura_comun"], 0.0)
        self.assertTrue(np.isnan(v["mae_dummy_comun"]))
        self.assertTrue(np.isnan(v["mae_media_historica_comun"]))
        self.assertTrue(np.isnan(v["mae_ultimo_corte_comun"]))

    def test_ultimo_corte_vs_media_historica(self):
        df = self._df([
            {"fecha": "2026-01-05", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
            {"fecha": "2026-02-05", "periodo": "2026-02", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 300},
            {"fecha": "2026-03-05", "periodo": "2026-03", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 250},
        ])
        pred, valid = m.validacion_temporal_expanding(df)

        mar = pred[pred["periodo"].eq("2026-03")].iloc[0]
        self.assertEqual(mar["pred_media_historica"], 200.0)
        self.assertEqual(mar["pred_ultimo_corte"], 300.0)

        ene = pred[pred["periodo"].eq("2026-01")].iloc[0]
        self.assertTrue(np.isnan(ene["pred_dummy"]))
        self.assertTrue(np.isnan(ene["pred_media_historica"]))
        self.assertTrue(np.isnan(ene["pred_ultimo_corte"]))

        mar_v = valid[valid["periodo"].eq("2026-03")].iloc[0]
        self.assertEqual(mar_v["cobertura_ultimo_corte"], 1.0)
        self.assertEqual(mar_v["cobertura_comun"], 1.0)

    def test_agregacion_rechaza_dummies_distintas_misma_fecha(self):
        df = self._df([
            {"fecha": "2026-01-05", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas": 10},
            {"fecha": "2026-01-05", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 1, "feriado_renunciable": 0, "subidas": 20},
        ])
        with self.assertRaises(ValueError):
            m.agregar_diario_sector(df)
        df["feriado_irrenunciable"] = 0
        self.assertEqual(m.agregar_diario_sector(df)["subidas_dia"].iloc[0], 30)

    def test_periodo_incoherente_rechazado(self):
        df = self._df([
            {"fecha": "2026-02-05", "periodo": "2026-01", "sector": "Sur", "feriado_irrenunciable": 0, "feriado_renunciable": 0, "subidas_dia": 100},
        ])
        with self.assertRaises(ValueError):
            m.validacion_temporal_expanding(df)

    def test_wape_sin_volumen_no_evaluable(self):
        self.assertTrue(np.isnan(m._safe_wape(np.array([0.]), np.array([1.]))))


if __name__ == "__main__":
    unittest.main()
