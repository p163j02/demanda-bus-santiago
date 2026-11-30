"""Genera el póster A0 de la feria desde la plantilla oficial de Data Science.

Uso: python generar_poster.py <plantilla_A0.pptx> <carpeta con logo_proyecto.png, grafico_resultados.png, qr_repo.png>
Escribe Poster_Data_Science_Grupo3_A0.pptx en esta carpeta.
"""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

NB = " "  # espacio que no se corta: une cifra y unidad
PCT = NB + "%"

TEXTOS = {
    0: ["Pronóstico de subidas de buses en Santiago"],
    12: ["Predecimos cuántas personas suben al bus cada media hora en días laborales"],
    13: ["felipe.farfan1@mail.udp.cl"],
    14: ["cristobal.collado@mail.udp.cl"],
    15: ["bastian.seguin@mail.udp.cl"],
    17: ["Profesor: Jorge Rozas"],
    18: ["Mesa N° ___"],
    20: ["Los operadores de buses y el DTPM deciden cuántos buses salen en cada franja. Si subestiman la punta, "
         "los buses van llenos y la gente espera; si la sobreestiman, circulan vacíos.",
         "Pronosticamos las subidas por media hora de un día laboral en Oriente (6 comunas) y Sur (10 comunas)."],
    21: [f"+24{PCT}"],
    22: [f"Crecimiento de las subidas laborales en Oriente, 2023 a 2026 (Sur: +27{PCT}). "
         "Fuente: Subidas por paradero, DTPM."],
    23: ["Validaciones BUS del DTPM (promedio de día laboral): 7 cortes semestrales, 2023 a 2026.",
         "16 comunas × 48 franjas de 30 min."],
    24: ["Solo buses, sin Metro ni tren. Una comuna sin registro es ausencia, no cero.",
         "Partición temporal: cada corte se entrena solo con los anteriores. Prueba: nov-2025 y abr-2026, 172 franjas."],
    25: ["Gradient Boosting que corrige la media histórica según la hora, el último valor observado, el sector y la temporada.",
         "Comparado con media histórica, último observado y Ridge."],
    26: ["WAPE = error total / subidas totales.",
         "Validación de origen móvil, sin datos del futuro.",
         "Referencia simple: último observado.",
         "Intervalo de confianza: bootstrap, 2.000 remuestreos."],
    28: [f"Gradient Boosting baja el error a 3,22{PCT} frente a 4,13{PCT} del último observado "
         f"(IC 95{PCT} de la diferencia: [−1,34; −0,45]) y gana en ambos cortes.",
         "Gana porque aprende el crecimiento de la demanda."],
    29: ["Son validaciones BUS, no pasajeros reales (no corrige evasión). Solo días laborales, sin feriados ni "
         "meses completos. No indica cuántos buses asignar: falta la oferta."],
    31: [f"Repetir lo último observado o promediar años anteriores es la alternativa hoy. El modelo reduce el "
         f"error en 22{PCT} frente a esa referencia (4,13{PCT} → 3,22{PCT}).",
         "Anticipa las puntas de 07:00 y 18:00. Evaluación reproducible y panel web para explorarla."],
    33: ["Incorporar feriados y meses completos (los datos diarios ya están procesados), corregir por evasión "
         "y cruzar con la oferta de buses.",
         "Podrían usarlo el DTPM o los operadores para programar frecuencias por media hora."],
    35: [f"Con historial de 2023 a 2026, Gradient Boosting pronostica las subidas laborales con 3,2{PCT} de error "
         "y supera a la referencia simple en ambos cortes.",
         f"La demanda creció 24{PCT} en Oriente y 27{PCT} en Sur: ampliar la historia cambió el modelo ganador "
         "(con 4 cortes ganaba la referencia simple)."],
}
TAMANOS = {0: 60, 12: 34, 28: 36}  # pt: título en dos líneas, frase en una, hallazgo dentro de su recuadro
IMAGENES = {11: "logo_proyecto.png", 27: "grafico_resultados.png", 36: "qr_repo.png"}


def main(plantilla, imagenes):
    p = Presentation(plantilla)
    ph = {x.placeholder_format.idx: x for x in p.slides[0].placeholders}
    for i, parrafos in TEXTOS.items():
        tf = ph[i].text_frame
        tf.text = parrafos[0]
        for t in parrafos[1:]:
            tf.add_paragraph().text = t
        if i in TAMANOS:
            for r in (r for par in tf.paragraphs for r in par.runs):
                r.font.size = Pt(TAMANOS[i])
    e = ph[16]._element  # 3 integrantes: se elimina el cuarto correo
    e.getparent().remove(e)
    for i, nombre in IMAGENES.items():
        ph[i].insert_picture(str(Path(imagenes) / nombre))
    salida = Path(__file__).with_name("Poster_Data_Science_Grupo3_A0.pptx")
    p.save(salida)
    texto = "".join(s.text_frame.text for s in p.slides[0].shapes if s.has_text_frame)
    assert "\x01" not in texto and "[" not in texto.replace("[−", ""), "Texto con restos"
    print("Escrito", salida)


if __name__ == "__main__":
    main(*sys.argv[1:3])
