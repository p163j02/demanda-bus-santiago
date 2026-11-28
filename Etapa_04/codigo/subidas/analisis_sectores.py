"""Constantes y etiquetas copiadas de II; sin su análisis ni salidas antiguas."""
SECTORES = {
    "Oriente": ["LAS CONDES", "VITACURA", "LO BARNECHEA", "PROVIDENCIA", "LA REINA", "ÑUÑOA"],
    "Sur": ["LA CISTERNA", "EL BOSQUE", "SAN BERNARDO", "LA PINTANA", "SAN RAMÓN",
            "SAN MIGUEL", "LA GRANJA", "SAN JOAQUÍN", "PEDRO AGUIRRE CERDA", "LO ESPEJO"],
}
CLASES = ["Nulo", "Bajo", "Medio", "Alto"]
CLAVES = ["periodo", "sector", "tipo_dia", "media_hora"]


def etiquetar(valor, faltantes, q1, q2):
    if faltantes:
        return "Sin dato completo"
    if valor == 0:
        return "Nulo"
    if valor <= q1:
        return "Bajo"
    if valor <= q2:
        return "Medio"
    return "Alto"
