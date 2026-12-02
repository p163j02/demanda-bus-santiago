import csv
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient
from Etapa_04.web.app import METODOS, RESULTADOS, VERSIONES, crear_app, evaluar, leer_resultados


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.antes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in RESULTADOS.glob('*') if p.is_file()}
        cls.client = TestClient(crear_app())
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        despues = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in RESULTADOS.glob('*') if p.is_file()}
        assert cls.antes == despues, "La API debe ser de solo lectura"

    def test_metadata_publica_y_documentacion(self):
        r = self.client.get('/api/cortes')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d['cortes'], ['2025-11', '2026-04'])
        self.assertEqual(len(d['fuentes']), 4)
        self.assertEqual(d['metodos'][0], 'Gradient Boosting + 2023 (modelo final)')
        self.assertEqual(d['ganador_numerico'], 'Último observado')
        self.assertEqual(d['eleccion_academica'], 'Gradient Boosting (log)')
        self.assertEqual(d['modelo_final']['metodo'], 'Gradient Boosting (log)')
        self.assertLess(d['modelo_final']['dif_IC95'][1], 0)
        self.assertNotIn('/home/', r.text)
        self.assertEqual(self.client.get('/docs').status_code, 200)
        self.assertIn('/api/perfil', self.client.get('/openapi.json').json()['paths'])

    def test_perfil_conserva_rejilla_huecos_y_versiones(self):
        for periodo in ['2025-11', '2026-04']:
            for sector in ['Oriente', 'Sur']:
                with self.subTest(periodo=periodo, sector=sector):
                    r = self.client.get('/api/perfil', params=dict(periodo=periodo, sector=sector))
                    self.assertEqual(r.status_code, 200)
                    franjas = r.json()['franjas']
                    self.assertEqual(len(franjas), 48)
                    self.assertEqual(franjas[0]['media_hora'], '00:00')
                    self.assertEqual(franjas[-1]['media_hora'], '23:30')
                    for f in franjas:
                        self.assertEqual(f['observado'] is not None, f['cobertura_completa'])
                        self.assertEqual(set(f['predicciones']), set(VERSIONES))
                        if not f['cobertura_completa']:
                            self.assertIsNone(f['observado'])
                            self.assertFalse(f['clave_comun'])
                    json.dumps(r.json(), allow_nan=False)

    def test_metricas_coinciden_con_resultados_auditados(self):
        e = self.client.get('/api/evaluacion').json()
        self.assertEqual(e['cobertura']['n_total'], 192)
        self.assertEqual(e['cobertura']['n_completas'], 174)
        self.assertEqual(e['cobertura']['n_evaluadas'], 172)
        self.assertEqual(e['cobertura']['n_completas_sin_historia'], 2)
        self.assertAlmostEqual(e['cobertura']['cobertura_pct'], 89.58333333333333)
        with (RESULTADOS / 'metricas_anterior_nueva.csv').open(encoding='utf-8') as archivo:
            for esperado in csv.DictReader(archivo):
                actual = next(m for m in e['metricas'] if (m['version'], m['metodo']) == (esperado['version'], esperado['metodo']))
                for campo in ['WAPE_pct', 'MAE', 'sesgo_pct']:
                    self.assertAlmostEqual(actual[campo], float(esperado[campo]), places=9)
                self.assertEqual(actual['n'], int(esperado['n']))

    def test_filtros_recalculan_desde_filas_y_mismo_soporte(self):
        datos = leer_resultados(RESULTADOS)
        for filtros in [dict(sector='Sur'), dict(periodo='2026-04'), dict(periodo='2025-11', sector='Oriente')]:
            with self.subTest(filtros=filtros):
                e = self.client.get('/api/evaluacion', params=filtros).json()
                filas = [f for f in datos['filas'] if all(f[k] == v for k, v in filtros.items())]
                self.assertEqual(e['metricas'], evaluar(filas)['metricas'])
                self.assertEqual(e['cobertura'], evaluar(filas)['cobertura'])
                self.assertEqual(len({m['n'] for m in e['metricas'] if m['WAPE_pct'] is not None}), 1)

    def test_filtros_invalidos_y_lectura_solamente(self):
        for path in ['/api/perfil', '/api/perfil?periodo=2030-01&sector=Sur',
                     '/api/evaluacion?sector=METRO', '/api/evaluacion?periodo=../../Etapa_01']:
            self.assertEqual(self.client.get(path).status_code, 422)
        self.assertEqual(self.client.post('/api/evaluacion', json={}).status_code, 405)
        self.assertEqual(self.client.get('/static/%2e%2e/app.py').status_code, 404)
        self.assertEqual(self.client.get('/resultados/modelos/subidas/seleccion.json').status_code, 404)

    def test_frontend_y_assets_locales(self):
        self.assertIn('lang="es"', self.client.get('/').text)
        self.assertEqual(self.client.get('/static/app.js').status_code, 200)
        self.assertEqual(self.client.get('/static/styles.css').status_code, 200)


class CalculoYLecturaTests(unittest.TestCase):
    def fila(self, observado, prediccion):
        return dict(periodo='2026-04', cobertura_completa=True, observado=observado,
                    n_antecedentes=1, predicciones={v: {m: prediccion for m in METODOS} for v in VERSIONES})

    def test_wape_no_promedia_porcentajes_de_franjas(self):
        e = evaluar([self.fila(1, 2), self.fila(100, 100)])
        self.assertAlmostEqual(e['metricas'][0]['WAPE_pct'], 100 / 101)
        self.assertAlmostEqual(e['metricas'][0]['MAE'], .5)

    def test_objetivo_cero_y_sin_soporte_son_json_validos(self):
        e = evaluar([self.fila(0, 1)])
        self.assertIsNone(e['metricas'][0]['WAPE_pct'])
        self.assertEqual(e['metricas'][0]['MAE'], 1)
        vacio = evaluar([])
        self.assertIsNone(vacio['metricas'][0]['MAE'])
        json.dumps(vacio, allow_nan=False)
        json.dumps(e, allow_nan=False)

    def test_interseccion_ocho_series_y_nominal_intacto(self):
        buena = self.fila(10, 11)
        sin_iii = deepcopy(buena)
        sin_iii['predicciones']['III filtrada'][METODOS[0]] = None
        incompleta = deepcopy(buena)
        incompleta.update(cobertura_completa=False, observado=None)
        e = evaluar([buena, sin_iii, incompleta])
        self.assertEqual(e['cobertura']['n_total'], 3)
        self.assertEqual(e['cobertura']['n_evaluadas'], 1)
        self.assertEqual({m['n'] for m in e['metricas']}, {1})

    def test_fuentes_ausentes_detienen_inicio(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                with TestClient(crear_app(Path(tmp))):
                    pass

    def test_rechaza_fuentes_corruptas_o_desactualizadas(self):
        casos = [('predicciones_modelos.csv', 'prediccion', 'nan'),
                 ('predicciones_modelos.csv', 'prediccion', '-1'),
                 ('predicciones_modelos.csv', 'cobertura_completa', 'False'),
                 ('predicciones_modelos.csv', 'media_hora', '00:01'),
                 ('comparacion_anterior_nueva.csv', 'prediccion', '999999')]
        for nombre, campo, valor in casos:
            with self.subTest(campo=campo, valor=valor), tempfile.TemporaryDirectory() as tmp:
                carpeta = Path(tmp)
                for fuente in ['predicciones_modelos.csv', 'comparacion_anterior_nueva.csv', 'seleccion.json']:
                    shutil.copyfile(RESULTADOS / fuente, carpeta / fuente)
                path = carpeta / nombre
                with path.open(encoding='utf-8') as archivo:
                    reader = csv.DictReader(archivo)
                    columnas = reader.fieldnames
                    filas = list(reader)
                filas[0][campo] = valor
                with path.open('w', newline='', encoding='utf-8') as archivo:
                    writer = csv.DictWriter(archivo, fieldnames=columnas)
                    writer.writeheader()
                    writer.writerows(filas)
                with self.assertRaises(ValueError):
                    leer_resultados(carpeta)

    def test_rechaza_seleccion_desactualizada(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            for fuente in ['predicciones_modelos.csv', 'comparacion_anterior_nueva.csv', 'seleccion.json']:
                shutil.copyfile(RESULTADOS / fuente, carpeta / fuente)
            path = carpeta / 'seleccion.json'
            seleccion = json.loads(path.read_text(encoding='utf-8'))
            seleccion['ganador_numerico'] = 'Ridge (log)'
            path.write_text(json.dumps(seleccion), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'desactualizado'):
                leer_resultados(carpeta)

    def test_rechaza_duplicados_y_rejilla_nominal_recortada(self):
        for accion in ['duplicar', 'recortar', 'comparacion_recortada']:
            with self.subTest(accion=accion), tempfile.TemporaryDirectory() as tmp:
                carpeta = Path(tmp)
                for fuente in ['predicciones_modelos.csv', 'comparacion_anterior_nueva.csv', 'seleccion.json']:
                    shutil.copyfile(RESULTADOS / fuente, carpeta / fuente)
                path = carpeta / ('comparacion_anterior_nueva.csv' if accion == 'comparacion_recortada' else 'predicciones_modelos.csv')
                with path.open(encoding='utf-8') as archivo:
                    reader = csv.DictReader(archivo)
                    columnas = reader.fieldnames
                    filas = list(reader)
                if accion == 'duplicar':
                    filas.append(filas[0])
                elif accion == 'comparacion_recortada':
                    filas = filas[1:]
                else:
                    filas = [f for f in filas if not (f['periodo'] == '2025-11' and f['sector'] == 'Oriente' and f['media_hora'] == '00:00')]
                with path.open('w', newline='', encoding='utf-8') as archivo:
                    writer = csv.DictWriter(archivo, fieldnames=columnas)
                    writer.writeheader()
                    writer.writerows(filas)
                with self.assertRaises(ValueError):
                    leer_resultados(carpeta)


if __name__ == '__main__':
    unittest.main()


class ModeloFinalTests(unittest.TestCase):
    def test_modelo_final_primero_y_con_su_wape(self):
        with TestClient(crear_app()) as client:
            e = client.get('/api/evaluacion').json()
        iv = {m['metodo']: m for m in e['metricas'] if m['version'] == 'IV laboral'}
        final = iv['Gradient Boosting + 2023 (modelo final)']
        self.assertAlmostEqual(final['WAPE_pct'], 3.2202, places=3)
        self.assertEqual(final['n'], 172)
        self.assertEqual(min(iv.values(), key=lambda m: m['WAPE_pct'] if m['WAPE_pct'] is not None else 1e9)['metodo'],
                         'Gradient Boosting + 2023 (modelo final)')
        iii = [m for m in e['metricas'] if m['version'] == 'III filtrada' and m['metodo'].endswith('(modelo final)')]
        self.assertIsNone(iii[0]['WAPE_pct'])

