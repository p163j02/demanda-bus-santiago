"""Temporalidad, soporte y comparación justa del reentrenamiento laboral."""
import unittest

import numpy as np
import pandas as pd

from subidas import base_reproducible as b
from subidas import comparacion_modelos as m
from subidas.diagnostico_errores import bandas_horarias, diagnosticar


class SubidasModelosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.panel, cls.perfil = b.cargar_base()
        cls.tabla = m.construir_tabla(cls.perfil)
        cls.pred, cls.ajustes = m.predecir_ml(cls.tabla)

    def test_solo_laborales_y_rutas_solo_iv(self):
        for datos in [self.panel, self.perfil, self.tabla, self.pred]:
            self.assertTrue(datos.tipo_dia.eq("LABORAL").all())
        self.assertEqual(set(self.panel.comuna), {c for cs in b.SECTORES.values() for c in cs})
        for ruta in [b.SALIDA, b.PANEL_LABORAL, m.SALIDA]:
            self.assertTrue(ruta.is_relative_to(b.ROOT / "Etapa_04"))
        self.assertFalse(any(f.startswith("dia_") for f in m.FEATURES))
        self.assertFalse(m.GB_PARAMS["early_stopping"])
        for ajuste in self.ajustes:
            esperados = ["2025-04"] if ajuste["periodo"] == "2025-11" else ["2025-04", "2025-11"]
            self.assertEqual(ajuste["cortes_entreno"], esperados)

    def test_objetivos_actuales_y_futuros_no_alteran_predicciones_ni_ajustes(self):
        columnas = b.CLAVES + ["metodo", "prediccion", "q1", "q2", "n_entreno"]
        for corte in m.PRUEBAS:
            perfil = self.perfil.copy()
            futuro = perfil.periodo.ge(corte)
            perfil.loc[futuro, ["subidas_sector", "promedio_por_comuna"]] *= 7
            perfil.loc[futuro, "cobertura_completa"] = ~perfil.loc[futuro, "cobertura_completa"]
            pred, ajustes = m.predecir_ml(m.construir_tabla(perfil))
            pd.testing.assert_frame_equal(self.pred[self.pred.periodo.eq(corte)][columnas].reset_index(drop=True),
                                          pred[pred.periodo.eq(corte)][columnas].reset_index(drop=True))
            self.assertEqual([a for a in self.ajustes if a["periodo"] == corte],
                             [a for a in ajustes if a["periodo"] == corte])

    def test_cada_fila_usa_historia_propia_y_primer_corte_vacio(self):
        primero = self.tabla[self.tabla.periodo.eq(b.PERIODOS[0])]
        self.assertTrue(primero[["media", "ultimo", "q1", "q2"]].isna().all().all())
        self.assertTrue(primero.n_antecedentes.eq(0).all())
        for _, fila in self.tabla.iterrows():
            historia = self.perfil[(self.perfil.periodo < fila.periodo) &
                                   self.perfil.sector.eq(fila.sector) &
                                   self.perfil.media_hora.eq(fila.media_hora) & self.perfil.cobertura_completa]
            self.assertEqual(fila.n_antecedentes, len(historia))
            if len(historia):
                self.assertAlmostEqual(fila.media, historia.subidas_sector.mean())
                self.assertAlmostEqual(fila.ultimo, historia.sort_values("periodo").subidas_sector.iloc[-1])
                self.assertLess(fila.ultimo_antecedente, fila.periodo)

    def test_cuatro_metodos_y_ausencias_no_observadas(self):
        comunes = m.claves_comunes(self.pred, ["metodo"])
        validas = m.evaluables(self.pred).merge(comunes, on=b.CLAVES)
        grupos = validas.groupby("metodo")
        self.assertEqual(set(grupos.groups), set(m.METODOS))
        for _, grupo in grupos:
            pd.testing.assert_frame_equal(grupo[b.CLAVES].reset_index(drop=True), comunes,
                                          check_column_type=False, check_names=False)
        self.assertTrue(self.pred.loc[~self.pred.cobertura_completa, "observado"].isna().all())
        valores = self.pred.prediccion.dropna()
        self.assertTrue(np.isfinite(valores).all() and valores.ge(0).all())
        self.assertTrue(self.panel.relleno_cero.isin([0, 1]).all())
        self.assertGreater(self.panel.relleno_cero.sum(), 0)

    def test_interseccion_ocho_series_y_umbrales_identicos(self):
        comparables, metricas, comunes = m.comparar_anterior(self.pred)
        self.assertEqual(len(comparables), len(comunes) * 8)
        for col in ["observado", "q1", "q2", "etiqueta_real"]:
            self.assertTrue(comparables.groupby(b.CLAVES)[col].nunique(dropna=False).eq(1).all())
        self.assertTrue(metricas.n_total.eq(192).all())
        self.assertTrue(metricas.n.eq(len(comunes)).all())
        viejo = pd.read_csv(m.ANTERIOR)
        eliminar = viejo.tipo_dia.eq("LABORAL") & viejo.metodo.eq(m.METODOS[0])
        viejo = viejo.drop(index=viejo[eliminar].index[0])
        reducido, _, claves = m.comparar_anterior(self.pred, viejo)
        self.assertEqual(len(claves), len(comunes) - 1)
        self.assertEqual(len(reducido), len(claves) * 8)

    def test_diagnostico_no_cambia_predicciones_y_respeta_bandas(self):
        antes = self.pred.copy(deep=True)
        comunes = m.claves_comunes(self.pred, ["metodo"])
        residuos, bandas, sectores = diagnosticar(self.pred, comunes)
        pd.testing.assert_frame_equal(antes, self.pred)
        np.testing.assert_allclose(residuos.residuo, residuos.prediccion - residuos.observado)
        self.assertEqual(len(residuos), len(comunes) * 4)
        self.assertEqual(set(sectores.sector), {"Oriente", "Sur"})
        self.assertEqual(set(bandas.banda), {"punta_manana_06_09", "punta_tarde_16_20", "resto"})
        self.assertEqual(bandas_horarias(pd.Series(["05:30", "06:00", "08:30", "09:00", "16:00", "20:00"])).tolist(),
                         ["resto", "punta_manana_06_09", "punta_manana_06_09", "resto", "punta_tarde_16_20", "resto"])

    def test_rechaza_referencia_con_claves_fuera_de_rejilla(self):
        viejo = pd.read_csv(m.ANTERIOR)
        idx = viejo[viejo.tipo_dia.eq("LABORAL")].index[0]
        viejo.loc[idx, "media_hora"] = "06:15"
        with self.assertRaisesRegex(AssertionError, "fuera de la rejilla"):
            m.comparar_anterior(self.pred, viejo)

    def test_sin_soporte_metricas_vacias_y_no_inventa_entrenamiento(self):
        tabla = self.tabla.copy()
        tabla.loc[tabla.periodo.lt(m.PRUEBAS[0]), "observado"] = np.nan
        pred, ajustes = m.predecir_ml(tabla)
        ml = pred[pred.periodo.eq(m.PRUEBAS[0]) & pred.metodo.isin(m.modelos())]
        self.assertTrue(ml.prediccion.isna().all())
        self.assertTrue(all(a["estado"] == "sin_entrenamiento" for a in ajustes if a["periodo"] == m.PRUEBAS[0]))
        vacio = m.resumir(ml.iloc[:0], ml, ["metodo"])
        self.assertTrue(vacio.n.eq(0).all())
        self.assertTrue(vacio[["MAE", "WAPE_pct", "sesgo_pct"]].isna().all().all())


if __name__ == "__main__":
    unittest.main()
