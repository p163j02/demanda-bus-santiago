# Póster de la Feria de Proyectos

Póster A0 (84,1 × 118,9 cm) de la Feria de Proyectos EIT del 2 de diciembre de 2026, hecho sobre la plantilla oficial de Data Science.

| Archivo | Contenido |
|---|---|
| `Poster_Data_Science_Grupo3_A0.pdf` | Versión para imprimir y entregar |
| `Poster_Data_Science_Grupo3_A0.pptx` | Versión editable en PowerPoint |
| `grafico_resultados.png` | Gráfico principal: error de cada modelo en las 172 franjas laborales de prueba y curva real contra pronóstico (Oriente, abril 2026) |
| `logo_proyecto.png` | Logo del proyecto |
| `qr_repo.png` | Código QR a este repositorio |
| `generar_poster.py` | Llena la plantilla con los textos e imágenes |

Las cifras salen de `Etapa_04/resultados/modelos/subidas/sensibilidad_2023/` y de `seleccion.json` (modelo final: Gradient Boosting con historial 2023, WAPE 3,22 %).

Para regenerar el PowerPoint hace falta la plantilla oficial `Poster_Data_Science_PowerPoint_A0.pptx`, que entrega la organización de la feria y no está en el repositorio:

```bash
python Poster/generar_poster.py <ruta a la plantilla A0> Poster
```

El PDF se exporta desde PowerPoint (Archivo › Exportar › PDF).
