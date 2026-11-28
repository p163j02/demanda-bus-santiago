"""Smoke test real del dashboard; necesita Playwright y Chromium (ver README)."""
from pathlib import Path
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]


def main():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    with tempfile.TemporaryFile() as log:
        proceso = subprocess.Popen([sys.executable, '-B', '-m', 'uvicorn', 'Etapa_04.web.app:app',
                                    '--host', '127.0.0.1', '--port', str(port)], cwd=ROOT,
                                   env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, stdout=log, stderr=log)
        try:
            for _ in range(100):
                if proceso.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(log.read().decode())
                try:
                    with urlopen(url + '/api/cortes', timeout=1):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError('La API no inició a tiempo')
            with sync_playwright() as p:
                chromium = shutil.which('chromium') or shutil.which('chromium-browser')
                browser = p.chromium.launch(executable_path=chromium, headless=True)
                page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                errores = []
                peticiones = []
                page.on('pageerror', lambda error: errores.append(str(error)))
                page.on('request', lambda request: peticiones.append(request.url))
                page.goto(url)
                expect(page.locator('#dashboard')).to_be_visible()
                expect(page.locator('#soporte')).to_have_text('172 de 192 claves nominales')
                expect(page.locator('#mejor-metodo')).to_have_text('Último observado')
                expect(page.locator('#metricas-body tr')).to_have_count(4)
                expect(page.locator('#estabilidad-body tr')).to_have_count(2)
                expect(page.locator('#franjas-body tr')).to_have_count(48)
                expect(page.locator('#leyenda li')).to_have_count(5)
                patrones = page.locator('#perfil-grafico path').evaluate_all('(paths) => paths.map(p => p.getAttribute("stroke-dasharray"))')
                assert len(set(patrones)) == 5, 'Cada serie debe tener un patrón distinto'
                page.locator('.detail-table summary').click()
                expect(page.locator('#franjas-body')).to_be_visible()
                salida = ROOT / 'tmp'
                salida.mkdir(exist_ok=True)
                page.screenshot(path=str(salida / 'dashboard_desktop.png'), full_page=True)

                page.select_option('#periodo', '2025-11')
                page.select_option('#sector', 'Sur')
                expect(page.locator('#perfil-nota')).to_contain_text('2025-11 · Sur · IV laboral')
                expect(page.locator('#dashboard')).to_have_attribute('aria-busy', 'false')
                page.select_option('#version', 'III filtrada')
                expect(page.locator('#perfil-nota')).to_contain_text('III filtrada')
                page.uncheck('#conjunto')
                expect(page.locator('#alcance-metricas')).to_contain_text('2025-11 · Sur')
                expect(page.locator('#dashboard')).to_have_attribute('aria-busy', 'false')
                datos = page.request.get(url + '/api/perfil?periodo=2025-11&sector=Sur').json()['franjas']
                segmentos = sum(f['observado'] is not None and (i == 0 or datos[i-1]['observado'] is None)
                               for i, f in enumerate(datos))
                ruta = page.locator('path[data-serie="Observado"]').get_attribute('d')
                assert ruta.count('M') == segmentos, 'El gráfico no debe unir huecos'
                expect(page.locator('#franjas-body tr')).to_have_count(48)

                page.set_viewport_size({'width': 390, 'height': 844})
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Overflow en móvil'
                page.screenshot(path=str(salida / 'dashboard_mobile.png'), full_page=True)
                page.route('**/api/evaluacion*', lambda route: route.fulfill(status=503, content_type='application/json', body='{}'))
                page.reload()
                expect(page.locator('#error')).to_be_visible()
                expect(page.locator('#dashboard')).to_be_hidden()
                page.unroute('**/api/evaluacion*')
                page.locator('#reintentar').click()
                expect(page.locator('#dashboard')).to_be_visible()
                expect(page.locator('#error')).to_be_hidden()
                page.route('**/api/evaluacion?periodo=2025-11', lambda route: route.fulfill(status=503, content_type='application/json', body='{}'))
                page.reload()
                expect(page.locator('#dashboard')).to_be_visible()
                expect(page.locator('#estabilidad-estado')).to_contain_text('2025-11')
                expect(page.locator('#soporte')).to_have_text('172 de 192 claves nominales')
                expect(page.locator('#error')).to_be_hidden()
                assert not errores, errores
                assert all(r.startswith(url + '/') for r in peticiones), 'El dashboard no debe depender de CDN'
                browser.close()
            print('Browser OK: carga, filtros, versiones, métricas, huecos, móvil y recuperación de errores.')
        finally:
            proceso.terminate()
            try:
                proceso.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait()


if __name__ == '__main__':
    main()
