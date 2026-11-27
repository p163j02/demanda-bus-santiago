#!/usr/bin/env python3
"""Fase 4 — Modelo OLS con dummies de feriados y validación temporal expanding.

Entrada:  Etapa_04/datos/paneles/panel_diario_con_dummies.csv
Salidas:  Etapa_04/resultados/modelos/diario/modelo_dummies_metricas.csv
          Etapa_04/resultados/modelos/diario/modelo_dummies_coeficientes.csv
          Etapa_04/resultados/modelos/diario/modelo_dummies_predicciones.csv
          Etapa_04/resultados/modelos/diario/modelo_dummies_validacion.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as t_dist

ROOT = Path(__file__).resolve().parents[2]
ENTRADA = ROOT / "Etapa_04" / "datos" / "paneles" / "panel_diario_con_dummies.csv"
SALIDA_METRICAS = ROOT / "Etapa_04" / "resultados" / "modelos" / "diario" / "modelo_dummies_metricas.csv"
SALIDA_COEF = ROOT / "Etapa_04" / "resultados" / "modelos" / "diario" / "modelo_dummies_coeficientes.csv"
SALIDA_PRED = ROOT / "Etapa_04" / "resultados" / "modelos" / "diario" / "modelo_dummies_predicciones.csv"
SALIDA_VALID = ROOT / "Etapa_04" / "resultados" / "modelos" / "diario" / "modelo_dummies_validacion.csv"

DUMMIES = ["feriado_irrenunciable", "feriado_renunciable"]
VARIABLES = ["intercepto", *DUMMIES]


def agregar_diario_sector(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega a granularidad diaria sectorial manteniendo periodo y dummies."""
    if not df[DUMMIES].isin([0, 1]).all().all() or not df[DUMMIES].sum(axis=1).le(1).all():
        raise ValueError("Dummies no binarias o no excluyentes.")
    if not df.groupby("fecha")[DUMMIES].nunique().le(1).all().all():
        raise ValueError("Dummies inconsistentes para una misma fecha.")
    por_dia = (
        df.groupby(["fecha", "periodo", "sector", *DUMMIES], as_index=False)["subidas"]
        .sum()
        .rename(columns={"subidas": "subidas_dia"})
    )
    return por_dia.sort_values(["sector", "fecha"]).reset_index(drop=True)


def _safe_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true).sum()
    if denom == 0:
        return float("nan")
    return float(np.abs(y_true - y_pred).sum() / denom)


def _predict_row(modelo: dict, ir: float, re: float) -> float:
    intercepto = modelo["coefs"]["intercepto"]
    if np.isnan(intercepto):
        return float("nan")

    pred = intercepto
    if ir == 1:
        b = modelo["coefs"]["feriado_irrenunciable"]
        if np.isnan(b):
            return float("nan")
        pred += b
    if re == 1:
        b = modelo["coefs"]["feriado_renunciable"]
        if np.isnan(b):
            return float("nan")
        pred += b
    return float(pred)


def ajustar_modelo_dummies(sub: pd.DataFrame) -> dict:
    """Ajusta OLS con intercepto y solo dummies identificables."""
    y = sub["subidas_dia"].to_numpy(dtype=float)
    n = len(sub)
    if n == 0 or not np.isfinite(y).all() or (y < 0).any():
        raise ValueError("Se requieren subidas diarias finitas, no negativas y no vacías.")
    dummies = sub[DUMMIES]
    if not dummies.isin([0, 1]).all().all() or not dummies.sum(axis=1).le(1).all():
        raise ValueError("Dummies no binarias o no excluyentes.")
    n_ir = int(sub["feriado_irrenunciable"].sum())
    n_re = int(sub["feriado_renunciable"].sum())
    n_normal = int(((sub["feriado_irrenunciable"] == 0) & (sub["feriado_renunciable"] == 0)).sum())

    estados = {
        "intercepto": "estimado" if n > 0 else "sin_datos",
        "feriado_irrenunciable": "no_estimado",
        "feriado_renunciable": "no_estimado",
    }

    activas: list[str] = []
    if n_normal == 0:
        estados["feriado_irrenunciable"] = "sin_dias_normales"
        estados["feriado_renunciable"] = "sin_dias_normales"
    else:
        if n_ir > 0:
            activas.append("feriado_irrenunciable")
            estados["feriado_irrenunciable"] = "estimado"
        else:
            estados["feriado_irrenunciable"] = "categoria_no_observada"
        if n_re > 0:
            activas.append("feriado_renunciable")
            estados["feriado_renunciable"] = "estimado"
        else:
            estados["feriado_renunciable"] = "categoria_no_observada"

    cols = ["intercepto", *activas]
    X_cols = [np.ones(n)]
    if "feriado_irrenunciable" in activas:
        X_cols.append(sub["feriado_irrenunciable"].to_numpy(dtype=float))
    if "feriado_renunciable" in activas:
        X_cols.append(sub["feriado_renunciable"].to_numpy(dtype=float))
    X = np.column_stack(X_cols)

    beta, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    y_hat = X @ beta
    resid = y - y_hat
    ss_res = float(resid @ resid)
    ss_tot = float(((y - y.mean()) ** 2).sum())

    dof = n - rank
    if dof > 0:
        sigma2 = ss_res / dof
        cov = sigma2 * np.linalg.pinv(X.T @ X)
        se_active = np.sqrt(np.diag(cov))
        t_active = np.divide(beta, se_active, out=np.full_like(beta, np.nan), where=se_active > 0)
        p_active = 2 * t_dist.sf(np.abs(t_active), df=dof)
    else:
        se_active = np.full(len(cols), np.nan)
        t_active = np.full(len(cols), np.nan)
        p_active = np.full(len(cols), np.nan)

    coefs = {k: float("nan") for k in VARIABLES}
    se = {k: float("nan") for k in VARIABLES}
    t_stat = {k: float("nan") for k in VARIABLES}
    p_valor = {k: float("nan") for k in VARIABLES}
    for i, c in enumerate(cols):
        coefs[c] = float(beta[i])
        se[c] = float(se_active[i])
        t_stat[c] = float(t_active[i])
        p_valor[c] = float(p_active[i])

    estado_global = "ok"
    if n_normal == 0:
        # Sin la categoría base no existe un intercepto interpretable como día normal.
        coefs["intercepto"] = se["intercepto"] = t_stat["intercepto"] = p_valor["intercepto"] = float("nan")
        estados["intercepto"] = "sin_dias_normales"
        estado_global = "sin_dias_normales"
    elif not activas:
        estado_global = "sin_dummies_identificables"

    mae = float(np.abs(resid).mean())
    rmse = float(np.sqrt(ss_res / n)) if n > 0 else float("nan")
    r2 = float(1 - ss_res / ss_tot) if ss_tot > 0 else float("nan")

    return {
        "n_obs": n,
        "n_normal": n_normal,
        "n_feriados_ir": n_ir,
        "n_feriados_re": n_re,
        "estado_global": estado_global,
        "estados": estados,
        "activas": activas,
        "coefs": coefs,
        "se": se,
        "t_stat": t_stat,
        "p_valor": p_valor,
        "r2": r2 if n_normal else float("nan"),
        "rmse": rmse if n_normal else float("nan"),
        "mae": mae if n_normal else float("nan"),
    }


def _periodos_ordenados_consistentes(sub_sector: pd.DataFrame) -> list[str]:
    periodo_str = sub_sector["periodo"].astype(str)
    periodo_ts = pd.to_datetime(periodo_str, format="%Y-%m", errors="coerce")
    if periodo_ts.isna().any():
        raise ValueError("Periodo inválido: se espera formato YYYY-MM.")

    periodo_canon = periodo_ts.dt.strftime("%Y-%m")
    if not periodo_canon.eq(periodo_str).all():
        raise ValueError("Periodo inválido: se espera formato canónico YYYY-MM.")

    periodo_fecha = sub_sector["fecha"].dt.strftime("%Y-%m")
    if not periodo_canon.eq(periodo_fecha).all():
        raise ValueError("Fecha y periodo incoherentes para validación temporal.")

    return sorted(periodo_canon.unique())


def _safe_mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    if len(y_true) == 0:
        return float("nan")
    return float(np.abs(y_true - y_pred).mean())


def validacion_temporal_expanding(por_dia: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Validación temporal por periodo (train solo en cortes anteriores)."""
    pred_rows: list[dict] = []
    val_rows: list[dict] = []

    for sector in sorted(por_dia["sector"].unique()):
        sub_sector = por_dia[por_dia["sector"] == sector].copy()
        periodos = _periodos_ordenados_consistentes(sub_sector)

        for i, periodo_obj in enumerate(periodos):
            mask_test = sub_sector["periodo"].astype(str).eq(periodo_obj)
            test = sub_sector[mask_test].copy()
            train = sub_sector[sub_sector["periodo"].astype(str).isin(periodos[:i])].copy()
            corte_anterior = periodos[i - 1] if i > 0 else None

            test_pred = test.copy()
            if train.empty:
                test_pred["pred_dummy"] = np.nan
                test_pred["pred_media_historica"] = np.nan
                test_pred["pred_ultimo_corte"] = np.nan
                test_pred["estado_modelo"] = "sin_historia"
                test_pred["n_feriados_train"] = 0
                test_pred["periodo_train_hasta"] = pd.NA
            else:
                modelo = ajustar_modelo_dummies(train)
                baseline_historica = float(train["subidas_dia"].mean())
                train_ultimo_corte = train[train["periodo"].astype(str).eq(corte_anterior)]
                if train_ultimo_corte.empty:
                    raise ValueError("No existe corte inmediatamente anterior para baseline de último corte.")
                baseline_ultimo_corte = float(train_ultimo_corte["subidas_dia"].mean())

                test_pred["pred_dummy"] = test_pred.apply(
                    lambda r: _predict_row(modelo, r["feriado_irrenunciable"], r["feriado_renunciable"]),
                    axis=1,
                )
                test_pred["pred_media_historica"] = baseline_historica
                test_pred["pred_ultimo_corte"] = baseline_ultimo_corte
                test_pred["estado_modelo"] = modelo["estado_global"]
                test_pred["n_feriados_train"] = int(
                    (train["feriado_irrenunciable"] + train["feriado_renunciable"] > 0).sum()
                )
                test_pred["periodo_train_hasta"] = corte_anterior

            test_pred["pred_dummy_disponible"] = test_pred["pred_dummy"].notna()
            test_pred["pred_ultimo_corte_disponible"] = test_pred["pred_ultimo_corte"].notna()
            test_pred["clave_comun"] = (
                test_pred["pred_dummy"].notna()
                & test_pred["pred_media_historica"].notna()
                & test_pred["pred_ultimo_corte"].notna()
            )
            pred_rows.append(test_pred)

            y = test_pred["subidas_dia"].to_numpy(dtype=float)
            m_dummy = test_pred["pred_dummy"].notna().to_numpy()
            m_base = test_pred["pred_media_historica"].notna().to_numpy()
            m_corte = test_pred["pred_ultimo_corte"].notna().to_numpy()
            m_comun = (m_dummy & m_base & m_corte)

            y_dummy = y[m_dummy]
            p_dummy = test_pred.loc[m_dummy, "pred_dummy"].to_numpy(dtype=float)
            y_base = y[m_base]
            p_base = test_pred.loc[m_base, "pred_media_historica"].to_numpy(dtype=float)
            y_corte = y[m_corte]
            p_corte = test_pred.loc[m_corte, "pred_ultimo_corte"].to_numpy(dtype=float)
            y_comun = y[m_comun]
            p_dummy_comun = test_pred.loc[m_comun, "pred_dummy"].to_numpy(dtype=float)
            p_base_comun = test_pred.loc[m_comun, "pred_media_historica"].to_numpy(dtype=float)
            p_corte_comun = test_pred.loc[m_comun, "pred_ultimo_corte"].to_numpy(dtype=float)

            val_rows.append({
                "sector": sector,
                "periodo": periodo_obj,
                "n_train": int(len(train)),
                "n_test": int(len(test)),
                "n_feriados_train": int(test_pred["n_feriados_train"].iloc[0]),
                "estado_modelo": str(test_pred["estado_modelo"].iloc[0]),
                "cobertura_dummy": float(m_dummy.mean()) if len(m_dummy) > 0 else float("nan"),
                "cobertura_ultimo_corte": float(m_corte.mean()) if len(m_corte) > 0 else float("nan"),
                "cobertura_comun": float(m_comun.mean()) if len(m_comun) > 0 else float("nan"),
                "mae_dummy": _safe_mae(y_dummy, p_dummy),
                "wape_dummy": _safe_wape(y_dummy, p_dummy),
                "mae_media_historica": _safe_mae(y_base, p_base),
                "wape_media_historica": _safe_wape(y_base, p_base),
                "mae_ultimo_corte": _safe_mae(y_corte, p_corte),
                "wape_ultimo_corte": _safe_wape(y_corte, p_corte),
                "mae_dummy_comun": _safe_mae(y_comun, p_dummy_comun),
                "wape_dummy_comun": _safe_wape(y_comun, p_dummy_comun),
                "mae_media_historica_comun": _safe_mae(y_comun, p_base_comun),
                "wape_media_historica_comun": _safe_wape(y_comun, p_base_comun),
                "mae_ultimo_corte_comun": _safe_mae(y_comun, p_corte_comun),
                "wape_ultimo_corte_comun": _safe_wape(y_comun, p_corte_comun),
            })

    pred = pd.concat(pred_rows, ignore_index=True) if pred_rows else pd.DataFrame()
    valid = pd.DataFrame(val_rows)
    return pred, valid


def main():
    print("Cargando panel con dummies ...", flush=True)
    df = pd.read_csv(ENTRADA, parse_dates=["fecha"])
    from validar_panel_diario import validar_panel
    validar_panel(df)
    if not df["fecha"].dt.dayofweek.lt(5).all():
        raise ValueError("El modelo requiere días lunes a viernes.")
    por_dia = agregar_diario_sector(df)

    metricas_rows: list[dict] = []
    coef_rows: list[dict] = []

    for sector in sorted(por_dia["sector"].unique()):
        sub = por_dia[por_dia["sector"] == sector].copy()
        res = ajustar_modelo_dummies(sub)

        metricas_rows.append({
            "sector": sector,
            "modelo": "OLS con dummies IR/RE" if res["activas"] else "Solo intercepto (dummies no estimables)",
            "n_obs": res["n_obs"],
            "n_feriados_ir": res["n_feriados_ir"],
            "n_feriados_re": res["n_feriados_re"],
            "r2": res["r2"],
            "rmse": res["rmse"],
            "mae": res["mae"],
            "intercepto": res["coefs"]["intercepto"],
            "coef_irrenunciable": res["coefs"]["feriado_irrenunciable"],
            "coef_renunciable": res["coefs"]["feriado_renunciable"],
            "estado_modelo": res["estado_global"],
        })

        for var in VARIABLES:
            coef_rows.append({
                "sector": sector,
                "variable": var,
                "coeficiente": res["coefs"][var],
                "se": res["se"][var],
                "t_stat": res["t_stat"][var],
                "p_valor": res["p_valor"][var],
                "estado": res["estados"][var],
            })

    pred, valid = validacion_temporal_expanding(por_dia)

    SALIDA_METRICAS.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(metricas_rows).to_csv(SALIDA_METRICAS, index=False)
    pd.DataFrame(coef_rows).to_csv(SALIDA_COEF, index=False)
    pred.to_csv(SALIDA_PRED, index=False)
    valid.to_csv(SALIDA_VALID, index=False)

    print(f"✓ Métricas del modelo: {SALIDA_METRICAS}")
    print(f"✓ Coeficientes: {SALIDA_COEF}")
    print(f"✓ Predicciones validación: {SALIDA_PRED}")
    print(f"✓ Resumen validación: {SALIDA_VALID}")


if __name__ == "__main__":
    main()
