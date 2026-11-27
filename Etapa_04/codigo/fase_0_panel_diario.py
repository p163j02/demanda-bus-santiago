#!/usr/bin/env python3
"""Fase 0: panel BUS expandido por fecha/comuna/franja, sin extraer los ZIP.

Admite CSV y CSV.gz y lee en bloques para limitar memoria. Las ausencias
no se rellenan con cero. Un error de lectura/validación detiene la fase
antes de reescribir el panel; no se sustituyen factores nulos por 1.
"""
from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
import csv
import gzip
import hashlib
import io
import unicodedata
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ETAPAS_DIR = ROOT / "Datos" / "Fuentes" / "Etapas" / "Utiles"
SALIDA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_raw.csv"

SECTORES = {
    "Oriente": ["LAS CONDES", "VITACURA", "LO BARNECHEA", "PROVIDENCIA", "LA REINA", "ÑUÑOA"],
    "Sur": ["LA CISTERNA", "EL BOSQUE", "SAN BERNARDO", "LA PINTANA", "SAN RAMÓN",
            "SAN MIGUEL", "LA GRANJA", "SAN JOAQUÍN", "PEDRO AGUIRRE CERDA", "LO ESPEJO"],
}
MAPA_SECTOR = {c: s for s, cs in SECTORES.items() for c in cs}
COMUNAS_OBJETIVO = set(MAPA_SECTOR)
CLAVES = ["fecha", "comuna", "media_hora"]
COLUMNAS = ["tipo_transporte", "tiempo_subida", "media_hora_subida",
            "fExpansionServicioPeriodoTS", "comuna_subida"]


def normalizar_comuna(valor: str) -> str:
    texto = unicodedata.normalize("NFC", str(valor or "").strip().upper())
    return {"NUNOA": "ÑUÑOA", "SAN RAMON": "SAN RAMÓN", "SAN JOAQUIN": "SAN JOAQUÍN"}.get(texto, texto)


def miembros_csv(z: zipfile.ZipFile) -> list[str]:
    return sorted(n for n in z.namelist() if n.lower().endswith((".csv", ".csv.gz")))


def leer_csv_desde_zip(zip_path: Path, member: str, chunksize: int = 150_000,
                       auditoria: dict | None = None):
    with ExitStack() as stack:
        z = stack.enter_context(zipfile.ZipFile(zip_path))
        stream = stack.enter_context(z.open(member))
        if member.lower().endswith(".gz"):
            stream = stack.enter_context(gzip.GzipFile(fileobj=stream))
        encabezado = stream.readline().decode("utf-8-sig")
        separador = ";" if encabezado.count(";") > encabezado.count("|") else "|"
        nombres = next(csv.reader([encabezado], delimiter=separador))
        aliases = {"mh_subida": "media_hora_subida",
                   "f_exp_servicioperiodots": "fExpansionServicioPeriodoTS"}
        seleccion = [n for n in nombres if aliases.get(n, n) in COLUMNAS]
        if {aliases.get(n, n) for n in seleccion} != set(COLUMNAS):
            raise ValueError(f"Faltan columnas requeridas: {zip_path}/{member}")
        indices = [nombres.index(n) for n in seleccion]
        text = stack.enter_context(io.TextIOWrapper(stream, encoding="utf-8"))
        reader = csv.reader(text, delimiter=separador, strict=True)
        filas = []
        while True:
            inicio = reader.line_num
            try:
                fila = next(reader)
            except StopIteration:
                break
            except csv.Error:
                if auditoria is None or reader.line_num <= inicio:
                    raise
                auditoria["filas_leidas"] += 1
                auditoria["errores_csv"] += 1
                auditoria["lineas_excluidas"] += reader.line_num - inicio
                continue
            if not fila:
                continue
            if auditoria is not None:
                auditoria["filas_leidas"] += 1
            if len(fila) != len(nombres):
                if auditoria is None:
                    raise ValueError(f"Fila desalineada: {zip_path}/{member}, línea {reader.line_num + 1}")
                auditoria["filas_desalineadas"] += 1
                auditoria["lineas_excluidas"] += reader.line_num - inicio
                continue
            filas.append([fila[i] for i in indices])
            if len(filas) == chunksize:
                yield pd.DataFrame(filas, columns=seleccion, dtype=str).rename(columns=aliases)
                filas = []
        if filas:
            yield pd.DataFrame(filas, columns=seleccion, dtype=str).rename(columns=aliases)


def resumir_zip(zip_path: Path, modos: tuple[str, ...] = ("BUS",),
                omitir_invalidas: bool = False) -> tuple[pd.DataFrame, dict]:
    """Lee todos los registros; conserva conteos y señala factores inválidos, sin imputar."""
    with zipfile.ZipFile(zip_path) as z:
        members = miembros_csv(z)
    if not members:
        raise ValueError(f"ZIP sin CSV de Etapas: {zip_path}")
    frames, miembros = [], []
    conteos, fechas = Counter(), set()
    marcas_fuera_formato, fechas_no_asignables = 0, 0
    claves_excluidas = Counter()
    claves = [*CLAVES, "tipo_transporte"]
    for member in members:
        print(f"  Leyendo {zip_path.parent.name}/{member} ...", flush=True)
        filas_miembro, fechas_miembro = 0, set()
        estructura = {"filas_leidas": 0, "filas_desalineadas": 0, "errores_csv": 0, "lineas_excluidas": 0}
        for df in leer_csv_desde_zip(zip_path, member, auditoria=estructura if omitir_invalidas else None):
            filas_miembro += len(df)
            df["tipo_transporte"] = df["tipo_transporte"].fillna("SIN_MODO").str.strip().str.upper()
            modo_fuente = df["tipo_transporte"].where(df["tipo_transporte"].isin(["BUS", "ZP", "METRO", "METROTREN"]), "OTRO_O_INVALIDO")
            conteos.update(modo_fuente.value_counts().to_dict())
            texto_fecha = df["tiempo_subida"].str[:10]
            canonica = texto_fecha.str.fullmatch(r"\d{4}-\d{2}-\d{2}").fillna(False)
            # Solo se usa la fecha; la franja observada viene en su propia columna.
            df["fecha"] = pd.to_datetime(texto_fecha.where(canonica), format="%Y-%m-%d", errors="coerce")
            fechas_no_asignables += int(df["fecha"].isna().sum())
            if df["fecha"].isna().any() and not omitir_invalidas:
                raise ValueError(f"Fecha ausente o inválida: {zip_path}/{member}")
            marcas_fuera_formato += int((~df["tiempo_subida"].str.fullmatch(
                r"\d{4}-\d{2}-\d{2}[ T](?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?").fillna(False)).sum())
            fechas_miembro.update(df["fecha"].dropna().unique())
            df = df[df["tipo_transporte"].isin(modos)].copy()
            comunas = df["comuna_subida"].fillna("")
            df["comuna"] = comunas.map({c: normalizar_comuna(c) for c in comunas.unique()})
            df = df[df["comuna"].isin(COMUNAS_OBJETIVO)].copy()
            claves_excluidas["fecha_no_asignable"] += int(df["fecha"].isna().sum())
            df = df[df["fecha"].notna()].copy()
            if df.empty:
                continue
            df["subidas"] = pd.to_numeric(df["fExpansionServicioPeriodoTS"], errors="coerce")
            df["factores_invalidos"] = (~np.isfinite(df["subidas"]) | df["subidas"].lt(0)).astype(int)
            df["subidas"] = df["subidas"].where(df["factores_invalidos"].eq(0))
            df["registros"] = 1
            df["media_hora"] = df["media_hora_subida"].str.strip()
            franja_valida = df["media_hora"].str.fullmatch(r"(?:[01]\d|2[0-3]):(?:00|30)(?::00)?").fillna(False)
            if not franja_valida.all() and not omitir_invalidas:
                raise ValueError(f"Franja ausente o inválida: {zip_path}/{member}")
            claves_excluidas["franja_no_asignable"] += int((~franja_valida).sum())
            df = df[franja_valida].copy()
            if df.empty:
                continue
            df["media_hora"] = df["media_hora"].str[:5] + ":00"
            frames.append(df.groupby(claves, as_index=False)[["subidas", "registros", "factores_invalidos"]].sum())
        # shortcut: un miembro por fecha, verificar IDs/particiones antes de admitir fechas compartidas.
        if fechas & fechas_miembro:
            raise ValueError(f"Miembros con fechas solapadas; resolver partición/duplicación antes de sumar: {zip_path}")
        fechas.update(fechas_miembro)
        miembros.append({"miembro": member,
                         "filas_leidas": estructura["filas_leidas"] if omitir_invalidas else filas_miembro,
                         "filas_desalineadas_excluidas": estructura["filas_desalineadas"],
                         "errores_csv_excluidos": estructura["errores_csv"],
                         "lineas_csv_excluidas": estructura["lineas_excluidas"],
                         "fechas_reales": [str(pd.Timestamp(f).date()) for f in sorted(fechas_miembro)]})
    if not frames:
        raise ValueError(f"Sin registros {modos} de las comunas objetivo: {zip_path}")
    resumen = pd.concat(frames, ignore_index=True).groupby(claves, as_index=False)[
        ["subidas", "registros", "factores_invalidos"]].sum()
    resumen["subidas"] = resumen["subidas"].where(resumen["factores_invalidos"].eq(0))
    auditoria = {"lectura_completa": True, "filas_por_modo_fuente": dict(conteos), "miembros": miembros,
                 "filas_desalineadas_excluidas": sum(m["filas_desalineadas_excluidas"] for m in miembros),
                 "errores_csv_excluidos": sum(m["errores_csv_excluidos"] for m in miembros),
                 "lineas_csv_excluidas": sum(m["lineas_csv_excluidas"] for m in miembros),
                 "fechas_no_asignables_fuente": fechas_no_asignables,
                 "registros_objetivo_clave_invalida_excluidos": dict(claves_excluidas),
                 "criterio_estructura": "Integración histórica: se cuentan y excluyen segmentos CSV malformados, filas de anchura incorrecta y claves no asignables. Errores de comillas pueden consumir varias líneas; su población no se reconstruye. No se imputan claves ni factores. El modo predeterminado es estricto.",
                 "marcas_tiempo_fuera_formato_completo": marcas_fuera_formato,
                 "criterio_fecha": "Fecha ISO completa de tiempo_subida; reloj no imputado ni usado para crear la franja, que se valida desde media_hora_subida.",
                 "fechas_reales": [str(pd.Timestamp(f).date()) for f in sorted(fechas)],
                 "registros_objetivo_por_modo": resumen.groupby("tipo_transporte")["registros"].sum().to_dict(),
                 "factores_invalidos_objetivo_por_modo": resumen.groupby("tipo_transporte")["factores_invalidos"].sum().to_dict()}
    return resumen, auditoria


def extraer_corte(periodo: str, modos: tuple[str, ...] = ("BUS",),
                  omitir_invalidas: bool = False) -> tuple[pd.DataFrame, dict]:
    zips = list((ETAPAS_DIR / periodo).glob("*.zip"))
    if len(zips) != 1:
        raise ValueError(f"Se requiere exactamente un ZIP para {periodo}; encontrados: {len(zips)}")
    resumen, auditoria = resumir_zip(zips[0], modos, omitir_invalidas)
    if not all(f.startswith(periodo + "-") for f in auditoria["fechas_reales"]):
        raise ValueError(f"Fechas fuente fuera del período {periodo}")
    with zips[0].open("rb") as stream:
        auditoria["sha256_zip"] = hashlib.file_digest(stream, "sha256").hexdigest()
    auditoria["zip"] = str(zips[0].relative_to(ROOT))
    return resumen, auditoria


def panel_bus(resumen: pd.DataFrame) -> pd.DataFrame:
    bus = resumen[resumen["tipo_transporte"].eq("BUS")]
    if bus.empty or bus["factores_invalidos"].gt(0).any():
        raise ValueError("Sin registros BUS válidos o con factores ausentes, no finitos o negativos.")
    return bus[CLAVES + ["subidas"]].copy()


def procesar_zip(zip_path: Path) -> pd.DataFrame:
    resumen, _ = resumir_zip(zip_path)
    return panel_bus(resumen)


def completar_panel(panel: pd.DataFrame) -> pd.DataFrame:
    panel = panel.copy()
    panel["periodo"] = panel["fecha"].dt.strftime("%Y-%m")
    panel["dia_semana"] = panel["fecha"].dt.dayofweek
    panel["nombre_dia"] = panel["dia_semana"].map(dict(enumerate(
        ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"])))
    panel["sector"] = panel["comuna"].map(MAPA_SECTOR)
    return panel.sort_values(["periodo", "fecha", "sector", "comuna", "media_hora"])


def main():
    zips = sorted(ETAPAS_DIR.glob("*/*.zip"))
    if not zips:
        raise ValueError(f"No hay ZIP en {ETAPAS_DIR}")
    # Un ZIP por corte: sumar paquetes solapados duplicaría las subidas.
    if len({p.parent.name for p in zips}) != len(zips):
        raise ValueError("Hay varios ZIP por corte; resolver el solapamiento antes de sumar.")
    frames = []
    for zp in zips:
        df = procesar_zip(zp)
        df["periodo"] = df["fecha"].dt.strftime("%Y-%m")
        if not df["periodo"].eq(zp.parent.name).all():
            raise ValueError(f"Fechas fuera del período de la carpeta: {zp}")
        frames.append(df)
    panel = completar_panel(pd.concat(frames, ignore_index=True))
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    temporal = SALIDA.with_suffix(".csv.tmp")
    panel.to_csv(temporal, index=False)
    temporal.replace(SALIDA)
    print(f"✓ {SALIDA}: {len(panel):,} filas; {panel.fecha.nunique()} fechas")


if __name__ == "__main__":
    main()
